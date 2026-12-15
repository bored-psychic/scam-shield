"""Lv3b: static APK signature verification, v1 (JAR), v2, v3 and v3.1 (docs/plans/apk_lv3b_design.md).

verify() reads the upload in memory inside the Lv4a worker, after the Lv3d certificate metadata and before the DEX pass.
Nothing is installed, run, extracted, written or sent. Only four kinds of check produce "does not verify": a signature fails
(F1, F4), a digest differs after the signature that covers it verified (F2, F5, F6, F7), the certificate key differs from the
signing key (F3), or a v1 entry is not listed (F7). Every unparseable, truncated or unsupported value, every budget and the
deadline give "not supported" instead. verify() never raises, except MemoryError, which Lv4a reports as its memory outcome.

The cryptography package loads public keys and verifies RSA, ECDSA and DSA signatures only. Every digest uses hashlib.
"""
import base64
import hashlib
import math
import os
import re
import struct
import sys
import zlib
from dataclasses import dataclass
from time import monotonic
from typing import Literal

from shield.apps import apk_format, dex_strings
from shield.apps.apk_format import DerBudget, DerLimit, SigningBlockLimit, Unreadable, require

try:
    from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import dsa, ec, padding, rsa
    CRYPTO = True
except ImportError:   # OWNER DECISION OD10: every signer is then 'unsupported' (U13), never an import crash
    CRYPTO = None
    InvalidSignature = UnsupportedAlgorithm = type('CryptographyUnavailable', (Exception,), {})
    print('APK signature verification needs the cryptography package; signatures are reported as not supported.',
          file=sys.stderr)

Outcome = Literal['verified', 'does_not_verify', 'not_supported', 'no_signature']
Reason = Literal['malformed', 'unsupported', 'budget', 'deadline']

V1, V2, V3, V31 = 1, 2, 4, 8
SCHEME_NAMES = ((V1, 'v1'), (V2, 'v2'), (V3, 'v3'), (V31, 'v3.1'))
BLOCK_SCHEMES = {0x7109871a: V2, 0xf05368c0: V3, 0x1b93ad61: V31}
STRIPPING_ATTRIBUTE = 0xbeeff00d   # AOSP V2SchemeConstants.STRIPPING_PROTECTION_ATTR_ID, value 3 = v3
ROTATION_ATTRIBUTE = 0x3ba06f8c    # v3 proof-of-rotation: recognised, lineage not verified (section 14)

MAX_RECORDS = 16            # signature records and digest records per signer
MAX_ATTRIBUTES = 64         # additional attributes per signer
MAX_VERIFICATIONS = 32      # signature verifications per file
MAX_JAR_FILE = 4 * 1024 * 1024   # MANIFEST.MF and the .SF
MAX_SECTIONS = 10_001
MAX_HEADERS = 64            # headers per manifest section
MAX_LINE = 64 * 1024        # one logical manifest line, continuations joined
MAX_INFLATED = apk_format.MAX_TOTAL   # v1 bytes actually produced for entry digests
CHUNK = 1024 * 1024
DEFAULT_SECONDS = 5.0

# APK Signing Block signature algorithm id -> (key family, hash, RSA padding, content digest). Section 5.
BLOCK_ALGORITHMS = {
    0x0101: ('rsa', 'sha256', 'pss', 'sha256'),
    0x0102: ('rsa', 'sha512', 'pss', 'sha512'),
    0x0103: ('rsa', 'sha256', 'pkcs1', 'sha256'),
    0x0104: ('rsa', 'sha512', 'pkcs1', 'sha512'),
    0x0201: ('ec', 'sha256', None, 'sha256'),
    0x0202: ('ec', 'sha512', None, 'sha512'),
    0x0301: ('dsa', 'sha256', None, 'sha256'),
}
CONTENT_RANK = {'sha256': 1, 'sha512': 2}
DIGEST_SIZES = {'sha1': 20, 'sha256': 32, 'sha384': 48, 'sha512': 64}

_OID = bytes.fromhex
RSA_KEY, EC_KEY, DSA_KEY = _OID('2a864886f70d010101'), _OID('2a8648ce3d0201'), _OID('2a8648ce380401')
CURVES = {_OID('2a8648ce3d030107'): 'secp256r1', _OID('2b81040022'): 'secp384r1', _OID('2b81040023'): 'secp521r1'}
DSA_SIZES = frozenset(((1024, 160), (2048, 224), (2048, 256), (3072, 256)))
SIGNED_DATA, DATA = _OID('2a864886f70d010702'), _OID('2a864886f70d010701')
CONTENT_TYPE, MESSAGE_DIGEST = _OID('2a864886f70d010903'), _OID('2a864886f70d010904')
V1_DIGESTS = {_OID('2b0e03021a'): 'sha1', _OID('608648016503040201'): 'sha256',
              _OID('608648016503040202'): 'sha384', _OID('608648016503040203'): 'sha512'}
# PKCS#7 signatureAlgorithm -> (key family, the digest it names or None)
V1_SIGNATURES = {
    RSA_KEY: ('rsa', None), _OID('2a864886f70d010105'): ('rsa', 'sha1'), _OID('2a864886f70d01010b'): ('rsa', 'sha256'),
    _OID('2a864886f70d01010c'): ('rsa', 'sha384'), _OID('2a864886f70d01010d'): ('rsa', 'sha512'),
    EC_KEY: ('ec', None), _OID('2a8648ce3d0401'): ('ec', 'sha1'), _OID('2a8648ce3d040302'): ('ec', 'sha256'),
    _OID('2a8648ce3d040303'): ('ec', 'sha384'), _OID('2a8648ce3d040304'): ('ec', 'sha512'),
    DSA_KEY: ('dsa', None), _OID('2a8648ce380403'): ('dsa', 'sha1'), _OID('608648016503040302'): ('dsa', 'sha256'),
}
# JAR digest attribute prefixes in Android's preference order (strongest first). Any other spelling is absent.
JAR_DIGESTS = (('SHA-512', 'sha512'), ('SHA-384', 'sha384'), ('SHA-256', 'sha256'), ('SHA1', 'sha1'))
_HEADER_NAME = re.compile(r'[A-Za-z0-9_-]{1,70}')
_LINE = re.compile(rb'([^\r\n]*)(\r\n|\r|\n|\Z)')
_DIGITS = re.compile(r'[0-9]{1,9}')
_SF_NAME = re.compile(r'META-INF/([^/]+)\.SF', re.I)
_BLOCK_NAME = re.compile(r'META-INF/([^/]+)\.(RSA|DSA|EC)', re.I)
_REASON_ORDER = ('deadline', 'budget', 'malformed', 'unsupported')


@dataclass(frozen=True)
class SignatureResult:
    """Internal; only the coverage row and the evidence record reach the Report."""
    outcome: Outcome
    status: Literal['complete', 'partial', 'not_assessed']
    reason: Reason | None = None
    schemes_failed: int = 0
    schemes_verified: int = 0
    schemes_unchecked: int = 0
    schemes_stripped: int = 0
    signers_checked: int = 0
    failure: Literal['signature', 'digest', 'key', 'unlisted'] | None = None   # tests and the worklog only


NO_SIGNATURE = SignatureResult('no_signature', 'not_assessed')


def scheme_names(mask):
    return [name for bit, name in SCHEME_NAMES if mask & bit]


def signature_seconds():
    """SHIELD_APK_SIGNATURE_SECONDS: finite and positive, otherwise the 5 s default (OWNER DECISION OD11)."""
    try:
        seconds = float(os.environ.get('SHIELD_APK_SIGNATURE_SECONDS', DEFAULT_SECONDS))
    except ValueError:
        return DEFAULT_SECONDS
    return seconds if math.isfinite(seconds) and seconds > 0 else DEFAULT_SECONDS


class _Stop(Exception):
    """A budget or the deadline: the whole outcome is not supported, and any failure seen before it is discarded."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class _Unchecked(Exception):
    """One signer (or the v1 signature) cannot be decided: 'malformed' or 'unsupported'."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class _Clock:
    def __init__(self):
        self.deadline = monotonic() + signature_seconds()
        self.verifications = 0
        self.inflated = 0

    def check(self):
        if monotonic() >= self.deadline:
            raise _Stop('deadline')

    def verification(self):
        self.check()
        self.verifications += 1
        if self.verifications > MAX_VERIFICATIONS:
            raise _Stop('budget')

    def charge(self, produced):
        self.inflated += produced
        if self.inflated > MAX_INFLATED:
            raise _Stop('budget')


def verify(data, archive, cd_start) -> SignatureResult:
    """The signature outcome of one readable APK (archive and cd_start from apk_format.open_archive)."""
    try:
        return _verify(data, archive, cd_start)
    except MemoryError:
        raise
    except Exception:   # U14: any other error is 'malformed', never a failure
        return SignatureResult('not_supported', 'partial', 'malformed')


def _verify(data, archive, cd_start):
    clock = _Clock()
    start, footer, reason = apk_format.signing_block_range(data, cd_start)
    if reason is not None:   # U1-U3: damaged or oversized footer; v1 is not used
        return SignatureResult('not_supported', 'partial', reason)
    pairs = {}
    if start is not None:
        try:
            for value in apk_format._signing_items(memoryview(data)[start + 8:footer], apk_format.MAX_SIGNING_PAIRS, width=8):
                require(len(value) >= 4)
                bit = BLOCK_SCHEMES.get(apk_format.u32(value, 0))
                if bit is not None:
                    require(bit not in pairs)
                    pairs[bit] = value[4:]
        except SigningBlockLimit:
            return SignatureResult('not_supported', 'partial', 'budget')
        except Unreadable:
            return SignatureResult('not_supported', 'partial', 'malformed')
    if pairs:   # 4.1: v2, v3 or v3.1 decide; v1 is not checked (OWNER DECISION OD3)
        return _block(data, start, cd_start, pairs, clock)
    return _v1(data, archive, cd_start, clock)


# ---- shared key and signature checks --------------------------------------------------------------------------------

def _crypto_hash(name):
    return {'sha1': hashes.SHA1, 'sha256': hashes.SHA256, 'sha384': hashes.SHA384, 'sha512': hashes.SHA512}[name]()


def _algorithm(content, budget):
    rows = apk_format._der(content, budget)
    require(1 <= len(rows) <= 2 and rows[0][0] == 6)
    return bytes(rows[0][1]), (rows[1] if len(rows) == 2 else None)


def _null_or_absent(params):
    return params is None or (params[0] == 5 and len(params[1]) == 0)


def _public_key(spki, budget, family=None):
    """B2 / U5: SubjectPublicKeyInfo DER (our walker) -> a loaded key of a supported family, size and curve."""
    fields = apk_format._sequence(spki, budget)
    require(len(fields) == 2 and fields[0][0] == 0x30 and fields[1][0] == 3)
    oid, params = _algorithm(fields[0][1], budget)
    require(len(fields[1][1]) >= 2 and fields[1][1][0] == 0)
    curve = None
    if oid == RSA_KEY:
        kind = 'rsa'
        require(_null_or_absent(params))
    elif oid == EC_KEY:
        kind = 'ec'
        require(params is not None and params[0] == 6)   # explicit curve parameters are malformed
        curve = CURVES.get(bytes(params[1]))
        if curve is None:
            raise _Unchecked('unsupported')
    elif oid == DSA_KEY:
        kind = 'dsa'
        require(params is None or params[0] == 0x30)
    else:
        raise _Unchecked('unsupported')
    if family is not None and kind != family:
        raise _Unchecked('unsupported')
    try:
        key = serialization.load_der_public_key(bytes(spki))
    except UnsupportedAlgorithm:
        raise _Unchecked('unsupported') from None
    except (ValueError, TypeError):
        raise _Unchecked('malformed') from None
    if kind == 'rsa':
        if not isinstance(key, rsa.RSAPublicKey):
            raise _Unchecked('unsupported')
        numbers = key.public_numbers()
        if numbers.n % 2 == 0 or numbers.n < 3:
            raise _Unchecked('malformed')
        if not 1024 <= key.key_size <= 8192 or numbers.e % 2 == 0 or not 3 <= numbers.e < 2 ** 64:
            raise _Unchecked('unsupported')
    elif kind == 'ec':
        if not isinstance(key, ec.EllipticCurvePublicKey) or key.curve.name != curve:
            raise _Unchecked('unsupported')
    else:
        if not isinstance(key, dsa.DSAPublicKey):
            raise _Unchecked('unsupported')
        parameters = key.public_numbers().parameter_numbers
        if (parameters.p.bit_length(), parameters.q.bit_length()) not in DSA_SIZES:
            raise _Unchecked('unsupported')
    return kind, key


def _positive_integer(content):
    require(len(content) >= 1 and content[0] < 0x80)
    require(not (content[0] == 0 and (len(content) == 1 or content[1] < 0x80)))


def _signature_value(kind, key, value, budget):
    """B3 / U6: an RSA value as long as the modulus; an ECDSA or DSA value as strict DER SEQUENCE of two positive INTEGERs."""
    if kind == 'rsa':
        require(len(value) == (key.key_size + 7) // 8)
        return
    rows = apk_format._sequence(value, budget)
    require(len(rows) == 2 and rows[0][0] == 2 and rows[1][0] == 2)
    _positive_integer(rows[0][1])
    _positive_integer(rows[1][1])


def _signature_holds(kind, key, signature, signed, digest, rsa_padding, clock):
    """B4: True when the signature verifies, False on InvalidSignature. Nothing else counts as a failure."""
    if kind == 'rsa' and rsa_padding == 'pss':
        size = DIGEST_SIZES[digest]
        if math.ceil((key.key_size - 1) / 8) < 2 * size + 2:   # a PSS salt as long as the hash cannot fit this modulus
            raise _Unchecked('unsupported')
    clock.verification()
    algorithm = _crypto_hash(digest)
    try:
        if kind == 'rsa':
            scheme = (padding.PKCS1v15() if rsa_padding != 'pss'
                      else padding.PSS(mgf=padding.MGF1(_crypto_hash(digest)), salt_length=DIGEST_SIZES[digest]))
            key.verify(bytes(signature), bytes(signed), scheme, algorithm)
        elif kind == 'ec':
            key.verify(bytes(signature), bytes(signed), ec.ECDSA(algorithm))
        else:
            key.verify(bytes(signature), bytes(signed), algorithm)
    except InvalidSignature:
        return False
    except UnsupportedAlgorithm:
        raise _Unchecked('unsupported') from None
    except (ValueError, TypeError):
        raise _Unchecked('malformed') from None
    return True


def _certificate_key(certificate, budget):
    """The SubjectPublicKeyInfo TLV of a certificate (TBS field 6)."""
    tbs = apk_format._certificate_tbs(bytes(certificate), budget)
    require(tbs[5][0] == 0x30)
    return bytes(tbs[5][2])


def _guard(step):
    """Run one signer step and map parser errors: budgets stop everything, any other parse error is 'malformed'."""
    try:
        return step()
    except (DerLimit, SigningBlockLimit):
        raise _Stop('budget') from None
    except (Unreadable, dex_strings.DexUnreadable, struct.error, IndexError, KeyError, ValueError, UnicodeError):
        raise _Unchecked('malformed') from None


# ---- v2, v3 and v3.1 ----------------------------------------------------------------------------------------------

@dataclass
class _BlockSigner:
    scheme: int
    signed: bytes = b''
    digests: tuple = ()
    certificates: tuple = ()
    attributes: tuple = ()
    signatures: tuple = ()
    public_key: bytes = b''
    sdk: tuple = ()
    status: str = 'pending'       # pending | digest | verified | failed | malformed | unsupported
    content: str | None = None    # the content digest to compare in phase C
    expected: bytes = b''


def _records(raw, limit, *, value_length):
    fields = apk_format._SigningFields(raw)
    out = []
    while fields:
        if len(out) == limit:
            raise _Stop('budget')
        record = apk_format._SigningFields(fields.prefixed())
        identifier = int.from_bytes(record.take(4), 'little')
        if value_length:
            value = bytes(record.prefixed())
            require(not record)
        else:
            value = bytes(record.take(len(record.data) - record.offset))
        out.append((identifier, value))
    return tuple(out)


def _parse_signer(raw, scheme):
    """4.3 A2 (v2) and 4.4 (v3, v3.1): the exact field layout, values kept."""
    signer = apk_format._SigningFields(raw)
    signed_raw = signer.prefixed()
    outer_sdk = struct.unpack('<II', signer.take(8)) if scheme != V2 else ()
    signatures_raw = signer.prefixed()
    public_key = signer.prefixed()
    require(not signer)
    signed = apk_format._SigningFields(signed_raw)
    digests_raw = signed.prefixed()
    certificates_raw = signed.prefixed()
    require(certificates_raw)
    inner_sdk = struct.unpack('<II', signed.take(8)) if scheme != V2 else ()
    attributes_raw = signed.prefixed()
    if scheme == V2 and signed:
        require(not signed.prefixed())   # the one empty trailing field Lv3d also accepts
    require(not signed)
    certificates = tuple(bytes(c) for c in apk_format._signing_items(certificates_raw, apk_format.MAX_CERTIFICATES_PER_SIGNER))
    require(certificates)
    return _BlockSigner(scheme, bytes(signed_raw), _records(digests_raw, MAX_RECORDS, value_length=True), certificates,
                        _records(attributes_raw, MAX_ATTRIBUTES, value_length=False),
                        _records(signatures_raw, MAX_RECORDS, value_length=True), bytes(public_key), (outer_sdk, inner_sdk))


def _parse_scheme(value, scheme):
    fields = apk_format._SigningFields(value)
    signers = fields.prefixed()
    require(signers and not fields)
    return list(apk_format._signing_items(signers, apk_format.MAX_SIGNERS_PER_SCHEME))


def _check_block_signer(s, clock, failures):
    """Phase B for one signer: B1-B7 up to the content digest, which phase C compares."""
    if CRYPTO is None:
        raise _Unchecked('unsupported')
    budget = DerBudget()
    if not s.signatures:
        raise _Unchecked('malformed')
    chosen = None
    for identifier, value in s.signatures:   # B1: the strongest supported algorithm, first in list order on a tie
        spec = BLOCK_ALGORITHMS.get(identifier)
        if spec is not None and (chosen is None or CONTENT_RANK[spec[3]] > CONTENT_RANK[chosen[1][3]]):
            chosen = (identifier, spec, value)
    if chosen is None:
        raise _Unchecked('unsupported')   # U4: verity-only or unknown ids
    identifier, (family, digest, rsa_padding, content), value = chosen
    kind, key = _guard(lambda: _public_key(s.public_key, budget, family))   # B2
    _guard(lambda: _signature_value(kind, key, value, budget))               # B3
    if not _signature_holds(kind, key, value, s.signed, digest, rsa_padding, clock):   # B4
        s.status = 'failed'
        failures.append('signature')   # F1
        return
    ids = [i for i, _ in s.signatures]
    if [i for i, _ in s.digests] != ids or len(set(ids)) != len(ids):   # B5 (OWNER DECISION OD6)
        raise _Unchecked('malformed')
    if s.scheme != V2:
        outer, inner = s.sdk
        if outer != inner or outer[0] > outer[1]:
            raise _Unchecked('malformed')
    certificate_key = _guard(lambda: _certificate_key(s.certificates[0], budget))   # B6
    if certificate_key != s.public_key:
        _, other = _guard(lambda: _public_key(certificate_key, budget))
        if other.public_numbers() == key.public_numbers():
            raise _Unchecked('malformed')
        s.status = 'failed'
        failures.append('key')   # F3 (OWNER DECISION OD7)
        return
    expected = dict(s.digests)[identifier]   # B7
    if len(expected) != DIGEST_SIZES[content]:
        raise _Unchecked('malformed')
    s.status, s.content, s.expected = 'digest', content, expected


def _content_digest(data, block_start, cd_start, algorithm, clock):
    """CHUNKED_SHA256 / CHUNKED_SHA512 over [0, block start), the central directory and the EOCD (offset patched)."""
    eocd = data.rfind(b'PK\x05\x06', max(0, len(data) - 65557))
    require(eocd >= 0 and eocd == cd_start + apk_format.u32(data, eocd + 12) and apk_format.u32(data, eocd + 16) == cd_start)
    view = memoryview(data)
    tail = bytearray(view[eocd:])
    struct.pack_into('<I', tail, 16, block_start)
    sections = (view[:block_start], view[cd_start:eocd], memoryview(tail))
    count = sum(math.ceil(len(section) / CHUNK) for section in sections)
    top = hashlib.new(algorithm)
    top.update(b'\x5a' + struct.pack('<I', count))
    for section in sections:
        for offset in range(0, len(section), CHUNK):
            clock.check()
            chunk = section[offset:offset + CHUNK]
            inner = hashlib.new(algorithm)
            inner.update(b'\xa5' + struct.pack('<I', len(chunk)))
            inner.update(chunk)
            top.update(inner.digest())
    return top.digest()


def _block(data, start, cd_start, pairs, clock):
    signers = []
    failures = []    # failure kinds in the order they were found
    unchecked = {}   # scheme bit -> reasons of a scheme that could not be parsed at all
    try:
        for scheme in (V2, V3, V31):   # phase A: parse the whole deciding set
            if scheme not in pairs:
                continue
            try:
                raws = _guard(lambda: _parse_scheme(pairs[scheme], scheme))
            except _Unchecked as exc:
                unchecked[scheme] = {exc.reason}
                continue
            for raw in raws:
                try:
                    signers.append(_guard(lambda: _parse_signer(raw, scheme)))
                except _Unchecked as exc:
                    signers.append(_BlockSigner(scheme, status=exc.reason))
        for s in signers:   # phase B: every signature, no content hashing yet
            if s.status == 'pending':
                try:
                    _check_block_signer(s, clock, failures)
                except _Unchecked as exc:
                    s.status = exc.reason
        computed = {}
        for s in signers:   # phase C: each content digest once, compared only after its covering signature verified
            if s.status == 'digest':
                if s.content not in computed:
                    computed[s.content] = _guard(lambda: _content_digest(data, start, cd_start, s.content, clock))
                if computed[s.content] == s.expected:
                    s.status = 'verified'
                else:
                    s.status = 'failed'
                    failures.append('digest')   # F2
    except _Stop as stop:
        return _stopped(stop.reason, sum(pairs), clock)
    except _Unchecked as exc:   # a content digest that could not be computed
        return SignatureResult('not_supported', 'partial', exc.reason, schemes_unchecked=sum(pairs),
                               signers_checked=clock.verifications)
    stripped = 0
    if V3 not in pairs and any(s.scheme == V2 and s.status == 'verified'
                               and (STRIPPING_ATTRIBUTE, struct.pack('<I', 3)) in s.attributes for s in signers):
        stripped = V3   # S2: a fact only (OWNER DECISION OD6)
    for scheme in pairs:
        if not any(s.scheme == scheme for s in signers) and scheme not in unchecked:
            unchecked[scheme] = {'malformed'}
    states = {}
    for scheme in sorted(pairs):
        mine = [s for s in signers if s.scheme == scheme]
        if scheme in unchecked:
            states[scheme] = ('unchecked', unchecked[scheme])
        elif any(s.status == 'failed' for s in mine):
            states[scheme] = ('failed', set())
        elif all(s.status == 'verified' for s in mine):
            states[scheme] = ('verified', set())
        else:
            states[scheme] = ('unchecked', {s.status for s in mine if s.status in ('malformed', 'unsupported')})
    return _combine(states, stripped, clock.verifications, failures[0] if failures else None)


def _stopped(reason, deciding, clock):
    return SignatureResult('not_supported', 'partial', reason, schemes_unchecked=deciding, signers_checked=clock.verifications)


def _combine(states, stripped, checked, failure):
    """4.2 and 4.7: a failure counts only when nothing in the deciding set was malformed."""
    malformed = any('malformed' in reasons for _, reasons in states.values())
    if malformed:
        states = {scheme: ('unchecked', reasons | {'malformed'}) if state == 'failed' else (state, reasons)
                  for scheme, (state, reasons) in states.items()}
        failure = None
    failed = sum(scheme for scheme, (state, _) in states.items() if state == 'failed')
    verified = sum(scheme for scheme, (state, _) in states.items() if state == 'verified')
    unchecked = sum(scheme for scheme, (state, _) in states.items() if state == 'unchecked')
    reasons = set().union(*(reasons for state, reasons in states.values() if state == 'unchecked'))
    reason = next((r for r in _REASON_ORDER if r in reasons), 'malformed') if unchecked else None
    status = 'partial' if unchecked else 'complete'
    if failed:
        outcome = 'does_not_verify'
    elif verified:
        outcome = 'verified'
    else:
        outcome, status = 'not_supported', 'partial'
        reason = reason or 'malformed'
    return SignatureResult(outcome, status, reason, failed, verified, unchecked,
                           stripped if outcome == 'verified' else 0, checked, failure if failed else None)


# ---- v1 (JAR signing) -----------------------------------------------------------------------------------------------

@dataclass
class _Section:
    headers: dict      # lower-case header name -> value
    start: int         # byte offsets in the file: the section bytes for a digest are data[start:end]
    end: int


def _manifest(raw):
    """4.6 A4: JAR manifest rules. Returns (main section, {name: section}). Raises Unreadable (malformed) or _Stop (budget)."""
    require(raw[:1] not in (b'\r', b'\n'))
    lines = []   # (content, start offset, end offset after the line end), in bytes
    position = 0
    while position < len(raw):
        match = _LINE.match(raw, position)
        lines.append((match.group(1), position, match.end()))
        position = match.end()
    sections = []
    current = None
    for content, line_start, line_end in lines:
        if not content:
            if current is not None:
                current['end'] = line_end
                sections.append(current)
                current = None
            continue
        if content[:1] == b' ':
            require(current is not None and current['lines'])
            current['lines'][-1] += content[1:]
            if len(current['lines'][-1]) > MAX_LINE:
                raise _Stop('budget')
            current['end'] = line_end
            continue
        if current is None:
            current = {'lines': [], 'start': line_start, 'end': line_end}
            if len(sections) + 1 > MAX_SECTIONS:
                raise _Stop('budget')
        if len(content) > MAX_LINE:
            raise _Stop('budget')
        current['lines'].append(bytes(content))
        current['end'] = line_end
        if len(current['lines']) > MAX_HEADERS:
            raise _Stop('budget')
    if current is not None:
        sections.append(current)
    require(sections)
    parsed = []
    for section in sections:
        headers = {}
        order = []
        for line in section['lines']:
            name, separator, value = line.decode('utf-8', errors='strict').partition(': ')
            require(separator and _HEADER_NAME.fullmatch(name))
            key = name.lower()
            require(key not in headers)
            headers[key] = value
            order.append(key)
        parsed.append((_Section(headers, section['start'], section['end']), order))
    main = parsed[0][0]
    named = {}
    for section, order in parsed[1:]:
        require(order[0] == 'name')
        name = section.headers['name']
        require(name not in named)
        named[name] = section
    return main, named


def _jar_digest(headers, suffix):
    """The strongest digest attribute '<ALG><suffix>' present: (hash name, decoded value) or None."""
    for prefix, algorithm in JAR_DIGESTS:
        value = headers.get((prefix + suffix).lower())
        if value is not None:
            decoded = base64.b64decode(value, validate=True)
            require(len(decoded) == DIGEST_SIZES[algorithm])
            return algorithm, decoded
    return None


def _member(data, info, cd_start, cap, budget):
    if info.file_size > cap:
        raise _Stop('budget')
    return bytes(dex_strings.read_member(data, info, cd_start, budget, file_limit=cap))


def _pkcs7(block, budget):
    """4.6 A3: detached SignedData with one SignerInfo. Returns its parts as DER slices."""
    outer = apk_format._sequence(block, budget)
    require(len(outer) == 2 and outer[0][0] == 6 and bytes(outer[0][1]) == SIGNED_DATA and outer[1][0] == 0xa0)
    explicit = apk_format._der(outer[1][1], budget)
    require(len(explicit) == 1 and explicit[0][0] == 0x30)
    signed = apk_format._der(explicit[0][1], budget)
    require(len(signed) in (5, 6) and [row[0] for row in signed[:4]] == [2, 0x31, 0x30, 0xa0] and signed[-1][0] == 0x31)
    require(len(signed) == 5 or signed[4][0] == 0xa1)
    encapsulated = apk_format._der(signed[2][1], budget)
    require(1 <= len(encapsulated) <= 2 and encapsulated[0][0] == 6 and bytes(encapsulated[0][1]) == DATA)
    if len(encapsulated) == 2:
        require(encapsulated[1][0] == 0xa0)
        raise _Unchecked('unsupported')   # encapsulated content: not a detached JAR signature
    certificates = apk_format._der(signed[3][1], budget)
    require(1 <= len(certificates) <= 16 and all(row[0] == 0x30 for row in certificates))
    infos = apk_format._der(signed[-1][1], budget)
    require(len(infos) == 1 and infos[0][0] == 0x30)
    fields = apk_format._der(infos[0][1], budget)
    require(len(fields) >= 5 and fields[0][0] == 2)
    if bytes(fields[0][1]) != b'\x01':
        raise _Unchecked('unsupported')   # SignerInfo version other than 1
    require(fields[1][0] == 0x30 and fields[2][0] == 0x30)
    identity = apk_format._der(fields[1][1], budget)
    require(len(identity) == 2 and identity[0][0] == 0x30 and identity[1][0] == 2)
    position = 3
    attributes = None
    if fields[position][0] == 0xa0:
        attributes = fields[position]
        position += 1
    require(position + 2 <= len(fields) and fields[position][0] == 0x30 and fields[position + 1][0] == 4)
    signature_algorithm, signature = fields[position], fields[position + 1]
    position += 2
    if position < len(fields) and fields[position][0] == 0xa1:
        position += 1
    require(position == len(fields))
    return certificates, (bytes(identity[0][2]), bytes(identity[1][1])), fields[2], attributes, signature_algorithm, signature


def _signed_attributes(attributes, budget):
    """4.6 B3: exactly one contentType equal to data and exactly one messageDigest. Returns the messageDigest value."""
    content_types, digests = [], []
    for attribute in apk_format._der(attributes[1], budget):
        require(attribute[0] == 0x30)
        pair = apk_format._der(attribute[1], budget)
        require(len(pair) == 2 and pair[0][0] == 6 and pair[1][0] == 0x31)
        if bytes(pair[0][1]) == CONTENT_TYPE:
            content_types.append(apk_format._der(pair[1][1], budget))
        elif bytes(pair[0][1]) == MESSAGE_DIGEST:
            digests.append(apk_format._der(pair[1][1], budget))
    require(len(content_types) == 1 and len(digests) == 1)
    require(len(content_types[0]) == 1 and content_types[0][0][0] == 6 and bytes(content_types[0][0][1]) == DATA)
    require(len(digests[0]) == 1 and digests[0][0][0] == 4)
    return bytes(digests[0][0][1])


def _entry_name(info):
    """The UTF-8 name Android compares with the manifest (the central directory bytes when no UTF-8 flag is set)."""
    if info.flag_bits & 0x800:
        return info.orig_filename
    raw = info.orig_filename.encode('cp437')
    try:
        return raw.decode('utf-8', errors='strict')
    except UnicodeError:
        return None


def _entry_digest(data, info, cd_start, algorithm, clock):
    """C1: stream one member through the local-header checks and a bounded inflater (exact size, CRC, complete stream)."""
    start, end = dex_strings.local_extent(data, info, cd_start)
    view = memoryview(data)
    digest = hashlib.new(algorithm)
    crc = produced = since = 0

    def take(value):
        nonlocal crc, produced, since
        produced += len(value)
        require(produced <= info.file_size)
        clock.charge(len(value))
        digest.update(value)
        crc = zlib.crc32(value, crc)
        since += len(value)
        if since >= CHUNK:
            since = 0
            clock.check()

    if info.compress_type == 0:
        for offset in range(start, end, dex_strings.BLOCK):
            take(view[offset:min(end, offset + dex_strings.BLOCK)])
    else:
        inflater = zlib.decompressobj(-15)
        try:
            for offset in range(start, end, dex_strings.BLOCK):
                pending = view[offset:min(end, offset + dex_strings.BLOCK)]
                while pending:
                    take(inflater.decompress(pending, dex_strings.BLOCK))
                    pending = inflater.unconsumed_tail
                    require(not inflater.unused_data)
            while not inflater.eof:
                value = inflater.decompress(b'', dex_strings.BLOCK)
                if not value:
                    break
                take(value)
        except zlib.error:
            raise _Unchecked('malformed') from None
        require(inflater.eof and not inflater.unconsumed_tail and not inflater.unused_data)
    require(produced == info.file_size and crc == info.CRC)
    return digest.digest()


def _v1(data, archive, cd_start, clock):
    infos = archive.infolist()
    sf_files = [info for info in infos if _SF_NAME.fullmatch(info.filename)]
    if not sf_files:
        return NO_SIGNATURE   # N1-N3 (OWNER DECISION OD9)
    try:
        return _v1_checked(data, infos, sf_files, cd_start, clock)
    except _Stop as stop:
        return _stopped(stop.reason, V1, clock)
    except _Unchecked as exc:
        return SignatureResult('not_supported', 'partial', exc.reason, schemes_unchecked=V1, signers_checked=clock.verifications)


def _v1_checked(data, infos, sf_files, cd_start, clock):
    # A1: files
    if len(sf_files) > 1:
        raise _Unchecked('unsupported')   # one v1 signer only (OWNER DECISION OD8)
    sf_info = sf_files[0]
    base = _SF_NAME.fullmatch(sf_info.filename).group(1).upper()
    manifests = [info for info in infos if info.filename.upper() == 'META-INF/MANIFEST.MF']
    blocks = [info for info in infos if (m := _BLOCK_NAME.fullmatch(info.filename)) and m.group(1).upper() == base]
    if len(manifests) != 1 or len(blocks) != 1:
        raise _Unchecked('malformed')
    if not all(info.filename.startswith('META-INF/') for info in (sf_info, manifests[0], blocks[0])):
        raise _Unchecked('unsupported')   # Android looks for signature files under the exact META-INF/ prefix
    # A2: strict reads (exact size, CRC)
    budget = dex_strings.Budget()
    manifest_bytes = _guard(lambda: _member(data, manifests[0], cd_start, MAX_JAR_FILE, budget))
    sf_bytes = _guard(lambda: _member(data, sf_info, cd_start, MAX_JAR_FILE, budget))
    block = _guard(lambda: _member(data, blocks[0], cd_start, apk_format.MAX_SIGNATURE, budget))
    # A3, A4: PKCS#7 and both manifests, parsed before any signature is checked
    der = DerBudget()
    certificates, identity, digest_algorithm, attributes, signature_algorithm, signature = _guard(lambda: _pkcs7(block, der))
    message_digest = _guard(lambda: _signed_attributes(attributes, der)) if attributes is not None else None
    manifest_main, manifest_sections = _guard(lambda: _manifest(manifest_bytes))
    sf_main, sf_sections = _guard(lambda: _manifest(sf_bytes))
    if CRYPTO is None:
        raise _Unchecked('unsupported')
    # B1: the signer certificate by issuer and serial, then the algorithms and the key
    indexed = {}
    for certificate in certificates:
        tbs = _guard(lambda: apk_format._certificate_tbs(bytes(certificate[2]), der))
        key = (bytes(tbs[2][2]), bytes(tbs[0][1]))
        if key in indexed:
            raise _Unchecked('malformed')
        indexed[key] = tbs
    if identity not in indexed:
        raise _Unchecked('malformed')
    tbs = indexed[identity]
    if tbs[5][0] != 0x30:
        raise _Unchecked('malformed')
    digest_oid, digest_params = _guard(lambda: _algorithm(digest_algorithm[1], der))
    signature_oid, signature_params = _guard(lambda: _algorithm(signature_algorithm[1], der))
    digest = V1_DIGESTS.get(digest_oid)
    family, named = V1_SIGNATURES.get(signature_oid, (None, None))
    if (digest is None or family is None or (named is not None and named != digest)
            or not _null_or_absent(digest_params) or not _null_or_absent(signature_params)):
        raise _Unchecked('unsupported')   # RSA-PSS, SHA-224, MD5 and any other OID; a digest that does not match
    kind, key = _guard(lambda: _public_key(bytes(tbs[5][2]), der, family))
    _guard(lambda: _signature_value(kind, key, bytes(signature[1]), der))
    if 'signtool' in sf_main.headers.get('created-by', ''):
        raise _Unchecked('unsupported')
    # B2: the signature over the .SF or over the signed attributes
    signed = sf_bytes if attributes is None else b'\x31' + bytes(attributes[2][1:])
    if not _signature_holds(kind, key, bytes(signature[1]), signed, digest, 'pkcs1', clock):
        return _v1_failed('signature', clock)   # F4
    # B3: messageDigest
    if message_digest is not None:
        if len(message_digest) != DIGEST_SIZES[digest]:
            raise _Unchecked('malformed')
        if message_digest != hashlib.new(digest, sf_bytes).digest():
            return _v1_failed('digest', clock)   # F5
    # B4: the .SF against MANIFEST.MF
    main_digest = _guard(lambda: _jar_digest(sf_main.headers, '-Digest-Manifest-Main-Attributes'))
    if main_digest is not None:
        algorithm, value = main_digest
        if hashlib.new(algorithm, manifest_bytes[manifest_main.start:manifest_main.end]).digest() != value:
            return _v1_failed('digest', clock)   # F6
    whole = _guard(lambda: _jar_digest(sf_main.headers, '-Digest-Manifest'))
    if whole is None or hashlib.new(whole[0], manifest_bytes).digest() != whole[1]:
        mismatch = unsupported = False
        for name, section in sf_sections.items():
            if name not in manifest_sections:
                raise _Unchecked('malformed')
            listed = _guard(lambda: _jar_digest(section.headers, '-Digest'))
            if listed is None:
                unsupported = True
                continue
            target = manifest_sections[name]
            mismatch |= hashlib.new(listed[0], manifest_bytes[target.start:target.end]).digest() != listed[1]
        if mismatch:
            return _v1_failed('digest', clock)   # F6
        if unsupported:
            raise _Unchecked('unsupported')
    # B5: stripping S1, a fact only
    stripped = 0
    for token in sf_main.headers.get('x-android-apk-signed', '').split(','):
        token = token.strip()
        if _DIGITS.fullmatch(token):
            stripped |= {2: V2, 3: V3}.get(int(token), 0)
    # C1: the entry pass, in central-directory order
    failure = None
    unsupported = False
    for info in infos:
        clock.check()
        name = _entry_name(info)
        if name is None:
            unsupported = True
            continue
        if name.endswith('/') or name.startswith('META-INF/'):
            continue
        section = manifest_sections.get(name)
        if section is None or name not in sf_sections:
            failure = failure or 'unlisted'   # F7 (OWNER DECISION OD5)
            continue
        listed = _guard(lambda: _jar_digest(section.headers, '-Digest'))
        if listed is None:
            unsupported = True
            continue
        if _guard(lambda: _entry_digest(data, info, cd_start, listed[0], clock)) != listed[1]:
            failure = failure or 'digest'   # F7
    if failure is not None:
        return _v1_failed(failure, clock)
    if unsupported:
        raise _Unchecked('unsupported')
    return SignatureResult('verified', 'complete', None, 0, V1, 0, stripped, clock.verifications)


def _v1_failed(kind, clock):
    return SignatureResult('does_not_verify', 'complete', None, V1, 0, 0, 0, clock.verifications, kind)
