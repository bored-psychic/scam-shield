"""Test-only APK signer for Lv3b (docs/plans/apk_lv3b_design.md section 12.1). THROWAWAY TEST KEYS ONLY.

Written from the public specifications (source.android.com APK Signature Scheme v2 / v3, the JAR file specification and
RFC 5652), independently of src/shield/apps/apk_signature.py, which this module must never import: a shared bug must not be
able to pass. Keys are generated once per test session in memory (functools.cache) and are never written or committed.
Certificates are self-signed with subject and issuer CN "Synthetic Release Test". No real APK, key or certificate is used.
"""
import base64
import hashlib
import io
import struct
import zipfile
from dataclasses import dataclass, field
from functools import cache

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import dsa, ec, padding, rsa
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from test_apk import der
from test_apk_lv3d import V2, V3, V31, pair, prefix, signing_block, with_block

CN = 'Synthetic Release Test'
MAX_SDK = 0x7fffffff
CHUNK = 1024 * 1024
ALGORITHMS = {   # APK Signing Block signature algorithm ids (v2 page)
    0x0101: ('rsa', 'sha256', 'pss'), 0x0102: ('rsa', 'sha512', 'pss'),
    0x0103: ('rsa', 'sha256', 'pkcs1'), 0x0104: ('rsa', 'sha512', 'pkcs1'),
    0x0201: ('ec', 'sha256', None), 0x0202: ('ec', 'sha512', None), 0x0301: ('dsa', 'sha256', None),
}
HASHES = {'sha1': hashes.SHA1, 'sha224': hashes.SHA224, 'sha256': hashes.SHA256, 'sha384': hashes.SHA384,
          'sha512': hashes.SHA512}
OIDS = {
    'rsaEncryption': '2a864886f70d010101', 'sha1WithRSA': '2a864886f70d010105', 'sha256WithRSA': '2a864886f70d01010b',
    'rsassaPss': '2a864886f70d01010a', 'ecPublicKey': '2a8648ce3d0201', 'ecdsaWithSHA256': '2a8648ce3d040302',
    'ecdsaWithSHA1': '2a8648ce3d0401', 'dsa': '2a8648ce380401', 'dsaWithSHA1': '2a8648ce380403',
    'dsaWithSHA256': '608648016503040302', 'sha1': '2b0e03021a', 'sha256': '608648016503040201',
    'sha384': '608648016503040202', 'sha512': '608648016503040203', 'sha224': '608648016503040204',
    'md5': '2a864886f70d0205', 'data': '2a864886f70d010701', 'signedData': '2a864886f70d010702',
    'contentType': '2a864886f70d010903', 'messageDigest': '2a864886f70d010904', 'commonName': '550403',
}
JAR_NAMES = {'sha1': 'SHA1', 'sha256': 'SHA-256', 'sha384': 'SHA-384', 'sha512': 'SHA-512', 'md5': 'MD5'}


def seq(body):
    return der(0x30, body)


def oid(name):
    return der(6, bytes.fromhex(OIDS[name]))


def integer(value):
    raw = value.to_bytes(max(1, (value.bit_length() + 8) // 8), 'big')
    return der(2, raw)


def algorithm_identifier(name, null=True):
    return seq(oid(name) + (der(5, b'') if null else b''))


# ---- keys and certificates ------------------------------------------------------------------------------------------

@cache
def rsa_key(bits=2048):
    return rsa.generate_private_key(65537, bits)


@cache
def ec_key(curve='p256'):
    return ec.generate_private_key({'p256': ec.SECP256R1(), 'p384': ec.SECP384R1(), 'k256': ec.SECP256K1()}[curve])


@cache
def dsa_key(bits=2048):
    return dsa.generate_private_key(bits)


def spki(key):
    public = key.public_key() if hasattr(key, 'public_key') else key
    return public.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)


def family(key):
    if isinstance(key, rsa.RSAPrivateKey):
        return 'rsa'
    if isinstance(key, ec.EllipticCurvePrivateKey):
        return 'ec'
    return 'dsa'


def sign_raw(key, data, digest='sha256', rsa_padding='pkcs1'):
    h = HASHES[digest]()
    kind = family(key)
    if kind == 'rsa':
        scheme = (padding.PKCS1v15() if rsa_padding == 'pkcs1'
                  else padding.PSS(mgf=padding.MGF1(HASHES[digest]()), salt_length=h.digest_size))
        return key.sign(data, scheme, h)
    if kind == 'ec':
        return key.sign(data, ec.ECDSA(h))
    return key.sign(data, h)


def name(cn=CN):
    return seq(der(0x31, seq(oid('commonName') + der(12, cn.encode()))))


def certificate(key, serial=1, cn=CN, subject_key=None):
    """A self-signed X.509 v3 certificate. subject_key: put another key's SPKI in it (still signed by key)."""
    kind = family(key)
    alg = {'rsa': algorithm_identifier('sha256WithRSA'), 'ec': algorithm_identifier('ecdsaWithSHA256', null=False),
           'dsa': algorithm_identifier('dsaWithSHA256', null=False)}[kind]
    validity = seq(der(23, b'260101000000Z') + der(23, b'360101000000Z'))
    tbs = seq(der(0xa0, integer(2)) + integer(serial) + alg + name(cn) + validity + name(cn)
              + spki(subject_key if subject_key is not None else key))
    return seq(tbs + alg + der(3, b'\0' + sign_raw(key, tbs)))


# ---- ZIP helpers ----------------------------------------------------------------------------------------------------

def members(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return [(info, z.read(info)) for info in z.infolist()], z.comment


def rezip(data, replace=None, add=(), drop=(), comment=None):
    """Rebuild a ZIP in memory, keeping each ZipInfo (name, time, method). Nothing is written to disk."""
    replace = replace or {}
    entries, old_comment = members(data)
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        for info, value in entries:
            if info.filename in drop:
                continue
            z.writestr(info, replace.get(info.filename, value))
        for item, value in add:
            z.writestr(item, value)
        z.comment = old_comment if comment is None else comment
    return out.getvalue()


def tamper(data, offset, mask=0x01):
    """Flip bits of one byte."""
    out = bytearray(data)
    out[offset] ^= mask
    return bytes(out)


def eocd_offset(data):
    return data.rindex(b'PK\x05\x06')


def cd_offset(data):
    return struct.unpack_from('<I', data, eocd_offset(data) + 16)[0]


# ---- v1 (JAR) -------------------------------------------------------------------------------------------------------

def _wrap(line, wrap):
    raw = line.encode()
    if not wrap or len(raw) <= 72:
        return raw + b'\r\n'
    out = raw[:72] + b'\r\n'
    raw = raw[72:]
    while raw:
        out += b' ' + raw[:71] + b'\r\n'
        raw = raw[71:]
    return out


def jar_section(headers, wrap=True):
    return b''.join(_wrap(f'{k}: {v}', wrap) for k, v in headers) + b'\r\n'


def b64(value):
    return base64.b64encode(value).decode()


@dataclass
class V1:
    """What sign_v1 built, for tests that tamper with one part."""
    data: bytes
    manifest: bytes
    sf: bytes
    block: bytes
    block_name: str


def sign_v1(data, key, cert, digest='sha256', signed_attributes=False, sf_header=(), *, signature_oid=None,
            digest_null=True, whole_manifest=True, main_attributes=False, wrap=True, entry_digest=None,
            sf_entry_digest=None, base='CERT', created_by='Synthetic test signer'):
    """Rebuild the ZIP with META-INF/MANIFEST.MF, <base>.SF and <base>.RSA|EC|DSA (JAR signing, one signer)."""
    entry_digest = entry_digest or digest
    sf_entry_digest = sf_entry_digest or digest
    entries, _ = members(data)
    main = jar_section([('Manifest-Version', '1.0'), ('Created-By', created_by)], wrap)
    sections = []
    for info, value in entries:
        if info.filename.endswith('/') or info.filename.startswith('META-INF/'):
            continue
        sections.append((info.filename, jar_section(
            [('Name', info.filename), (f'{JAR_NAMES[entry_digest]}-Digest', b64(hashlib.new(entry_digest, value).digest()))],
            wrap)))
    manifest = main + b''.join(body for _, body in sections)
    sf_main = [('Signature-Version', '1.0'), ('Created-By', created_by)]
    if whole_manifest:
        sf_main.append((f'{JAR_NAMES[digest]}-Digest-Manifest', b64(hashlib.new(digest, manifest).digest())))
    if main_attributes:
        sf_main.append((f'{JAR_NAMES[digest]}-Digest-Manifest-Main-Attributes', b64(hashlib.new(digest, main).digest())))
    sf_main.extend(sf_header)
    sf = jar_section(sf_main, wrap) + b''.join(
        jar_section([('Name', entry), (f'{JAR_NAMES[sf_entry_digest]}-Digest',
                                       b64(hashlib.new(sf_entry_digest, body).digest()))], wrap)
        for entry, body in sections)
    block = pkcs7(sf, key, cert, digest, signed_attributes, signature_oid=signature_oid, digest_null=digest_null)
    suffix = {'rsa': 'RSA', 'ec': 'EC', 'dsa': 'DSA'}[family(key)]
    block_name = f'META-INF/{base}.{suffix}'
    signed = rezip(data, add=[('META-INF/MANIFEST.MF', manifest), (f'META-INF/{base}.SF', sf), (block_name, block)])
    return V1(signed, manifest, sf, block, block_name)


def pkcs7(content, key, cert, digest='sha256', signed_attributes=False, *, signature_oid=None, digest_null=True,
          version=1, signature=None, signers=1):
    """A detached PKCS#7 SignedData over `content` (RFC 5652), one SignerInfo by issuer and serial."""
    kind = family(key)
    signature_oid = signature_oid or {'rsa': 'rsaEncryption', 'ec': 'ecdsaWithSHA256' if digest == 'sha256' else 'ecPublicKey',
                                      'dsa': 'dsaWithSHA1' if digest == 'sha1' else 'dsa'}[kind]
    digest_algorithm = algorithm_identifier(digest, null=digest_null)
    attributes = b''
    to_sign = content
    if signed_attributes:
        content_type = seq(oid('contentType') + der(0x31, oid('data')))
        message_digest = seq(oid('messageDigest') + der(0x31, der(4, hashlib.new(digest, content).digest())))
        body = b''.join(sorted((content_type, message_digest)))
        attributes = der(0xa0, body)
        to_sign = der(0x31, body)
    value = signature if signature is not None else sign_raw(key, to_sign, digest)
    tbs = _tbs_fields(cert)
    issuer_serial = seq(tbs['issuer'] + tbs['serial'])
    info = seq(integer(version) + issuer_serial + digest_algorithm + attributes
               + algorithm_identifier(signature_oid, null=kind == 'rsa') + der(4, value))
    signed = seq(integer(1) + der(0x31, digest_algorithm) + seq(oid('data')) + der(0xa0, cert) + der(0x31, info * signers))
    return seq(oid('signedData') + der(0xa0, signed))


def _read_tlv(data, p):
    tag = data[p]
    size = data[p + 1]
    head = 2
    if size & 0x80:
        n = size & 0x7f
        size = int.from_bytes(data[p + 2:p + 2 + n], 'big')
        head = 2 + n
    return tag, data[p:p + head + size], p + head + size, data[p + head:p + head + size]


def _tbs_fields(cert):
    """Issuer and serial TLVs of our own certificates (fixed layout written by certificate())."""
    _, _, _, body = _read_tlv(cert, 0)              # Certificate
    _, _, _, tbs = _read_tlv(body, 0)               # TBSCertificate
    p = 0
    tag, version, p, _ = _read_tlv(tbs, p)
    assert tag == 0xa0
    _, serial, p, _ = _read_tlv(tbs, p)
    _, _, p, _ = _read_tlv(tbs, p)                  # signature algorithm
    _, issuer, p, _ = _read_tlv(tbs, p)
    return {'serial': serial, 'issuer': issuer}


# ---- v2, v3, v3.1 ---------------------------------------------------------------------------------------------------

def content_digest(data, digest, block_start=None):
    """CHUNKED_SHA256 / CHUNKED_SHA512 of an APK whose signing block starts at block_start (default: the current CD offset,
    for a file that is about to get a block inserted there)."""
    eocd = eocd_offset(data)
    cd = cd_offset(data)
    start = cd if block_start is None else block_start
    tail = bytearray(data[eocd:])
    struct.pack_into('<I', tail, 16, start)
    chunks = []
    for section in (data[:start], data[cd:eocd], bytes(tail)):
        for offset in range(0, len(section), CHUNK):
            piece = section[offset:offset + CHUNK]
            chunks.append(hashlib.new(digest, b'\xa5' + struct.pack('<I', len(piece)) + piece).digest())
    return hashlib.new(digest, b'\x5a' + struct.pack('<I', len(chunks)) + b''.join(chunks)).digest()


@dataclass
class Signer:
    key: object
    cert: bytes = None
    algorithms: tuple = (0x0103,)
    attributes: tuple = ()                 # (id, value bytes)
    sdk: tuple = (24, MAX_SDK)
    outer_sdk: tuple = None                # default: equal to sdk
    public_key: bytes = None               # default: spki(key)
    certificates: tuple = None             # default: (cert,)
    digest_override: dict = field(default_factory=dict)   # algorithm id -> digest value written into signed data
    digest_ids: tuple = None               # default: algorithms
    signature_override: dict = field(default_factory=dict)  # algorithm id -> signature value
    flip_signature: bool = False
    v2_empty_tail: bool = False

    def __post_init__(self):
        if self.cert is None:
            self.cert = certificate(self.key)


def _records(items):
    return prefix(b''.join(prefix(struct.pack('<I', i) + prefix(v)) for i, v in items))


def signer_bytes(scheme, s, digests):
    ids = s.digest_ids if s.digest_ids is not None else s.algorithms
    digest_records = [(i, s.digest_override.get(i, digests[ALGORITHMS[i][1]] if i in ALGORITHMS else b'\0' * 32))
                      for i in ids]
    certs = s.certificates if s.certificates is not None else (s.cert,)
    sdk = struct.pack('<II', *s.sdk) if scheme != V2 else b''
    attributes = prefix(b''.join(prefix(struct.pack('<I', i) + v) for i, v in s.attributes))
    signed = _records(digest_records) + prefix(b''.join(prefix(c) for c in certs)) + sdk + attributes
    if s.v2_empty_tail:
        signed += prefix(b'')
    signatures = []
    for i in s.algorithms:
        if i in s.signature_override:
            value = s.signature_override[i]
        elif i in ALGORITHMS:
            _, digest, rsa_padding = ALGORITHMS[i]
            value = sign_raw(s.key, signed, digest, rsa_padding)
        else:
            value = b'\x01' * 64
        if s.flip_signature:
            value = value[:-1] + bytes([value[-1] ^ 1])
        signatures.append((i, value))
    outer = struct.pack('<II', *(s.outer_sdk or s.sdk)) if scheme != V2 else b''
    public = s.public_key if s.public_key is not None else spki(s.key)
    return prefix(signed) + outer + _records(signatures) + prefix(public)


def scheme_pair(scheme, signers, digests):
    block_id = {V2: 0x7109871a, V3: 0xf05368c0, V31: 0x1b93ad61}[scheme]
    return pair(block_id, prefix(b''.join(prefix(signer_bytes(scheme, s, digests)) for s in signers)))


def sign_block(data, schemes, signers=None, extra_pairs=()):
    """Insert a real APK Signing Block before the central directory and patch the EOCD offset.
    schemes: an iterable of V2 / V3 / V31; signers: {scheme: [Signer, ...]} (default: one RSA-2048 PKCS#1 signer each)."""
    signers = signers or {}
    digests = {d: content_digest(data, d) for d in ('sha256', 'sha512')}
    pairs = list(extra_pairs)
    for scheme in schemes:
        chosen = signers.get(scheme) or [Signer(rsa_key(), sdk=(24, MAX_SDK) if scheme == V2 else
                                                  (28, MAX_SDK) if scheme == V3 else (33, MAX_SDK))]
        pairs.append(scheme_pair(scheme, chosen, digests))
    return with_block(signing_block(*pairs), data)
