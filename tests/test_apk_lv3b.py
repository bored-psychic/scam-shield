"""Lv3b: static APK signature verification (docs/plans/apk_lv3b_design.md section 12.2, tests B1-B27).

Synthetic ZIPs signed in memory by tests/apk_signing.py with THROWAWAY keys generated per session. No real APK, key or
certificate; nothing is installed, run, written or fetched.
"""
import asyncio
import ast
import hashlib
import importlib.util
import io
import random
import re
import struct
import sys
import zipfile
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa as crypto_rsa
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

import apk_signing as S
from apk_signing import MAX_SDK, V2, V3, V31, Signer, certificate, rezip, sign_block, sign_v1, spki, tamper
from dex_helpers import MINIMAL_DEX
from test_apk import archive, facts, ids, local_lists, manifest, save_list   # noqa: F401  (local_lists: autouse fixture)
from test_apk_lv1b import CASE, READABLE
from test_apk_lv1c import BANNED
from test_apk_lv3d import pair, prefix, signing_block, with_block
from test_apk_lv3e1 import bundle
from shield.apps import apk, apk_format, apk_signature as sig, apk_summary as summary, catalog, evidence
from shield.apps import threat_labels
from shield.contracts import Effect, Level

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'src'
TEXT = b'synthetic text used by the Lv3b signature tests'
PADDING = 0x42726577
STRIP = (0xbeeff00d, struct.pack('<I', 3))
UNSUPPORTED_CLAIM = re.compile(r'official app.s signature|file is read|verified official', re.I)   # frontend/e2e/apps.mjs


def base(**kw):
    return archive(extras=[('assets/notes.txt', TEXT), ('res/raw/blob.bin', b'\x00\x01synthetic binary\x02')], **kw)


def outcome(data):
    return apk_format.read_apk(data)[0].signature


def row(analysis):
    return next(r for r in analysis.coverage if r.part == 'signature_verification')


def fact(report, key):
    return next(f for f in report.details.facts if f.key == key)


def sha(der):
    return hashlib.sha256(der).hexdigest()


def local_header(data, name):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return z.getinfo(name).header_offset


def member_data(data, name):
    """Offset of the first data byte of one member (from its local header)."""
    p = local_header(data, name)
    name_len, extra_len = struct.unpack_from('<HH', data, p + 26)
    return p + 30 + name_len + extra_len


def v1_signed(key=None, **kw):
    key = key or S.rsa_key()
    return sign_v1(base(), key, certificate(key), **kw)


def assert_not_supported(data, reason, baseline=None):
    result = outcome(data)
    assert (result.outcome, result.status, result.reason, result.schemes_failed) == ('not_supported', 'partial', reason, 0)
    analysis = apk.analyse_apk(data)
    assert analysis.report.level == (baseline or apk.analyse_apk(base()).report.level)
    assert 'apps.signature_invalid' not in ids(analysis.report)
    assert fact(analysis.report, 'coverage_signature_verification').value == summary.COV_SIG_U.format(reason=summary.REASONS[reason])
    assert fact(analysis.report, 'signer').why == apk.CERTIFICATE_NOTE
    return result


def assert_fails(data, kind, schemes=None, **kw):
    result = outcome(data)
    assert (result.outcome, result.failure) == ('does_not_verify', kind)
    if schemes is not None:
        assert sig.scheme_names(result.schemes_failed) == schemes
    analysis = apk.analyse_apk(data, **kw)
    report = analysis.report
    assert report.level == Level.LIKELY_SCAM
    assert report.reasons[0] == apk.SIGNATURE_TITLE
    finding = report.evidence[0]
    assert (finding.id, finding.effect, finding.tag, finding.source, finding.detail) == (
        'apps.signature_invalid', Effect.DANGER, 'APK warning', apk.SIGNATURE_SOURCE, apk.SIGNATURE_DETAIL)
    assert fact(report, 'coverage_signature_verification').value == summary.COV_SIG_F.format(
        schemes=summary.schemes_text(result.schemes_failed))
    assert fact(report, 'signer').why == apk.CERTIFICATE_NOTE_FAILED
    record = next(r for r in analysis.records if r.id == 'apps.signature_invalid')
    assert (record.tier, record.category, record.source, record.scope, record.coverage, record.counts) == (
        'likely', None, 'signature', 'unknown', row(analysis).status, ())
    return analysis


# ---- B1-B4 verified ----------------------------------------------------------------------------------------------

def test_v2_rsa_pkcs1_verifies():                                                                    # B1
    key = S.rsa_key()
    cert = certificate(key)
    data = sign_block(base(), [V2], {V2: [Signer(key, cert)]})
    analysis = apk.analyse_apk(data)
    unsigned = apk.analyse_apk(base())
    result = outcome(data)
    assert (result.outcome, result.status, result.schemes_verified, result.signers_checked) == ('verified', 'complete', sig.V2, 1)
    assert (row(analysis).status, row(analysis).reason) == ('complete', None)
    assert fact(analysis.report, 'coverage_signature_verification').value == (
        'Verified (v2). The signed contents are unchanged. This does not identify the publisher.')
    assert analysis.report.level == unsigned.report.level == Level.NO_WARNING_SIGNS
    assert [r.id for r in analysis.records] == [r.id for r in unsigned.records]
    signer = fact(analysis.report, 'signer')
    assert (signer.value, signer.why) == (f'{sha(cert)} (v2)', apk.CERTIFICATE_NOTE_VERIFIED)


@pytest.mark.parametrize('algorithm', [0x0101, 0x0102, 0x0103, 0x0104, 0x0201, 0x0202, 0x0301], ids=hex)
def test_each_block_algorithm_verifies(algorithm):                                                  # B2
    key = {'rsa': S.rsa_key(), 'ec': S.ec_key('p384' if algorithm == 0x0202 else 'p256'), 'dsa': S.dsa_key()}[
        S.ALGORITHMS[algorithm][0]]
    data = sign_block(base(), [V2], {V2: [Signer(key, algorithms=(algorithm,))]})
    assert outcome(data).outcome == 'verified'


def test_strongest_block_algorithm_is_chosen():                                                      # B2
    key = S.rsa_key()
    bad = b'\x01' * 256   # well formed for RSA-2048, never valid

    def result(algorithms, override):
        return outcome(sign_block(base(), [V2], {V2: [Signer(key, algorithms=algorithms, signature_override=override)]}))

    assert result((0x0103, 0x0104), {0x0103: bad}).outcome == 'verified'          # SHA-512 ranks above SHA-256
    assert result((0x0103, 0x0104), {0x0104: bad}).failure == 'signature'
    assert result((0x0103, 0x0101), {0x0101: bad}).outcome == 'verified'          # a tie: the first in list order
    assert result((0x0999, 0x0421, 0x0103), {}).outcome == 'verified'             # unknown and verity ids are skipped


def test_v3_and_v31_verify_and_name_schemes():                                                       # B3
    key, other = S.rsa_key(), S.ec_key()
    cases = [
        ([V3], {}, 'v3'),
        ([V3, V31], {V3: [Signer(key, sdk=(28, 32))], V31: [Signer(key, sdk=(33, MAX_SDK))]}, 'v3 and v3.1'),
        ([V2, V3, V31], {V2: [Signer(key, attributes=(STRIP,))], V3: [Signer(key, sdk=(28, 32))],
                         V31: [Signer(key, sdk=(33, MAX_SDK))]}, 'v2, v3 and v3.1'),
    ]
    for schemes, signers, names in cases:
        data = sign_block(base(), schemes, signers)
        assert outcome(data).outcome == 'verified'
        assert fact(apk.check_apk(data), 'coverage_signature_verification').value == (
            f'Verified ({names}). The signed contents are unchanged. This does not identify the publisher.')
    # Every v3 signer is checked, whatever its SDK range.
    two = {V3: [Signer(key, sdk=(28, 32)), Signer(other, algorithms=(0x0201,), sdk=(33, MAX_SDK))]}
    assert (outcome(sign_block(base(), [V3], two)).signers_checked, outcome(sign_block(base(), [V3], two)).outcome) == (2, 'verified')
    two[V3][1].flip_signature = True
    assert outcome(sign_block(base(), [V3], two)).failure == 'signature'


@pytest.mark.parametrize('case', ['rsa-sha256', 'rsa-sha256-attrs', 'ec-sha256', 'dsa-sha1', 'rsa-sha1-manifest-sections'])
def test_v1_verifies(case):                                                                          # B4
    key = {'rsa': S.rsa_key(), 'ec': S.ec_key(), 'dsa': S.dsa_key()}[case.split('-')[0]]
    kw = {'rsa-sha256': {}, 'rsa-sha256-attrs': {'signed_attributes': True}, 'ec-sha256': {},
          'dsa-sha1': {'digest': 'sha1'}, 'rsa-sha1-manifest-sections': {'digest': 'sha1', 'whole_manifest': False}}[case]
    cert = certificate(key)
    data = sign_v1(base(), key, cert, **kw).data
    result = outcome(data)
    assert (result.outcome, result.status, result.schemes_verified) == ('verified', 'complete', sig.V1)
    report = apk.check_apk(data)
    assert report.level == Level.NO_WARNING_SIGNS
    assert fact(report, 'coverage_signature_verification').value.startswith('Verified (v1).')
    assert fact(report, 'signer').value == f'{sha(cert)} (v1)'


def test_v1_whole_manifest_mismatch_falls_back_to_sections():                                        # B4
    key = S.rsa_key()
    v1 = sign_v1(base(), key, certificate(key), main_attributes=True)
    # A section for a name that is not in the ZIP changes the whole-manifest digest; the .SF sections still match.
    manifest_bytes = v1.manifest + b'Name: not/in/zip.txt\r\nSHA-256-Digest: AAAA\r\n\r\n'
    assert outcome(rezip(v1.data, replace={'META-INF/MANIFEST.MF': manifest_bytes})).outcome == 'verified'


# ---- B5-B9 does not verify ---------------------------------------------------------------------------------------

@pytest.mark.parametrize('where', ['entry', 'local_header', 'central_directory', 'eocd_comment'])
def test_block_digest_failure(where):                                                                # B5
    source = rezip(base(), comment=b'synthetic archive comment') if where == 'eocd_comment' else base()
    data = sign_block(source, [V2])
    offset = {'entry': member_data(data, 'res/raw/blob.bin') + 4, 'local_header': 10,
              'central_directory': S.cd_offset(data) + 12, 'eocd_comment': len(data) - 3}[where]
    data = tamper(data, offset)   # entry: a binary member that no parser reads; CD: an entry's modification time
    analysis = assert_fails(data, 'digest', ['v2'])
    assert [f.key for f in analysis.report.details.facts if f.key.startswith('category_')] == ['category_none']


@pytest.mark.parametrize('algorithm', ['pkcs1', 'pss', 'ecdsa', 'dsa'])
def test_block_signature_failure(algorithm):                                                         # B6
    key, identifier = {'pkcs1': (S.rsa_key(), 0x0103), 'pss': (S.rsa_key(), 0x0101), 'ecdsa': (S.ec_key(), 0x0201),
                       'dsa': (S.dsa_key(), 0x0301)}[algorithm]
    signer = Signer(key, algorithms=(identifier,), flip_signature=True)   # same length, still DER
    data = sign_block(base(), [V2], {V2: [signer]})
    assert_fails(data, 'signature', ['v2'])
    # A wrong signature and a wrong digest: the digest is never compared before its covering signature verified.
    assert outcome(tamper(data, 10)).failure == 'signature'


def test_certificate_key_mismatch_is_forged():                                                        # B7
    signing, other = S.rsa_key(), S.rsa_key(1024)
    data = sign_block(base(), [V2], {V2: [Signer(signing, cert=certificate(other))]})
    assert_fails(data, 'key', ['v2'])


@pytest.mark.parametrize('case', ['sf_signature', 'signed_attr_digest', 'main_attributes', 'manifest_and_section', 'entry_digest'])
def test_v1_failures(case):                                                                          # B8
    key = S.rsa_key()
    v1 = sign_v1(base(), key, certificate(key), signed_attributes=case == 'signed_attr_digest',
                 main_attributes=case == 'main_attributes')
    if case == 'sf_signature':
        data = rezip(v1.data, replace={'META-INF/CERT.SF': v1.sf.replace(b'Signature-Version: 1.0', b'Signature-Version: 1.1')})
    elif case == 'signed_attr_digest':
        data = rezip(v1.data, replace={'META-INF/CERT.SF': v1.sf + b'Name: extra.txt\r\nSHA-256-Digest: AAAA\r\n\r\n'})
    elif case == 'main_attributes':
        data = rezip(v1.data, replace={'META-INF/MANIFEST.MF': v1.manifest.replace(b'Manifest-Version: 1.0', b'Manifest-Version: 1.1')})
    elif case == 'manifest_and_section':
        data = rezip(v1.data, replace={'META-INF/MANIFEST.MF': v1.manifest.replace(
            b'Name: assets/notes.txt\r\n', b'Name: assets/notes.txt\r\nX-Synthetic: 1\r\n')})
    else:
        data = rezip(v1.data, replace={'assets/notes.txt': TEXT.upper()})
    assert_fails(data, 'signature' if case == 'sf_signature' else 'digest', ['v1'])


@pytest.mark.parametrize('where', ['outside', 'inside_meta_inf'])
def test_v1_unlisted_entry(where):                                                                   # B9
    v1 = v1_signed()
    if where == 'outside':
        assert_fails(rezip(v1.data, add=[('classes2.dex', MINIMAL_DEX)]), 'unlisted', ['v1'])
    else:
        assert outcome(rezip(v1.data, add=[('META-INF/extra.txt', b'not listed')])).outcome == 'verified'


# ---- B10-B12 not supported and no signature ------------------------------------------------------------------------

def _raw_v2(signed, signatures, public_key):
    return pair(0x7109871a, prefix(prefix(prefix(signed) + signatures + prefix(public_key))))


def _records(*items):
    return prefix(b''.join(prefix(struct.pack('<I', i) + prefix(v)) for i, v in items))


def _malformed_cases():
    key = S.rsa_key()
    cert = certificate(key)
    good = sign_block(base(), [V2])
    eocd_cd = S.cd_offset(good)
    digests = {d: S.content_digest(base(), d) for d in ('sha256', 'sha512')}
    signed = _records((0x0103, digests['sha256'])) + prefix(prefix(cert)) + prefix(b'')
    sig_ok = _records((0x0103, S.sign_raw(key, signed)))
    trailing = _records((0x0103, digests['sha256'])) + prefix(prefix(cert)) + prefix(b'') + b'\x00'
    ec_point = bytearray(spki(S.ec_key()))
    ec_point[-5] ^= 0xff   # no longer a point on P-256
    no_null = S.seq(S.seq(S.oid('rsaEncryption')) + S.der(3, b'\0' + key.public_key().public_bytes(
        Encoding.DER, PublicFormat.PKCS1)))   # the same RSA key, encoded without the NULL parameters
    v1 = v1_signed()
    entries = {
        'U1-empty-signer-list': lambda: with_block(signing_block(pair(0x7109871a, prefix(b''))), base()),
        'U1-field-past-parent': lambda: with_block(signing_block(pair(0x7109871a, prefix(prefix(b'\xff\xff\xff\x7f'))), ), base()),
        'U1-trailing-bytes': lambda: with_block(signing_block(_raw_v2(trailing, sig_ok, spki(key))), base()),
        'U3-footer-magic': lambda: tamper(good, eocd_cd - 1),
        'U3-footer-magic-v1-ignored': lambda: tamper(sign_block(v1.data, [V2]), S.cd_offset(sign_block(v1.data, [V2])) - 1),
        'U5-key-not-spki': lambda: sign_block(base(), [V2], {V2: [Signer(key, public_key=b'not a public key')]}),
        'U5-invalid-point': lambda: sign_block(base(), [V2], {V2: [Signer(S.ec_key(), algorithms=(0x0201,),
                                                                          public_key=bytes(ec_point))]}),
        'U6-rsa-length': lambda: sign_block(base(), [V2], {V2: [Signer(key, signature_override={0x0103: b'\x01' * 255})]}),
        'U6-ecdsa-not-der': lambda: sign_block(base(), [V2], {V2: [Signer(S.ec_key(), algorithms=(0x0201,),
                                                                          signature_override={0x0201: b'\x30\x06\x02\x01\x00\x02\x01\x01'})]}),
        'U7-digest-list': lambda: sign_block(base(), [V2], {V2: [Signer(key, digest_ids=(0x0104,))]}),
        'U7-digest-length': lambda: sign_block(base(), [V2], {V2: [Signer(key, digest_override={0x0103: b'\0' * 31})]}),
        'U7-sdk-differs': lambda: sign_block(base(), [V3], {V3: [Signer(key, sdk=(28, MAX_SDK), outer_sdk=(29, MAX_SDK))]}),
        'U7-sdk-min-above-max': lambda: sign_block(base(), [V3], {V3: [Signer(key, sdk=(30, 28))]}),
        'U7-same-key-other-bytes': lambda: sign_block(base(), [V2], {V2: [Signer(key, public_key=no_null)]}),
        'U7-certificate-unparseable': lambda: sign_block(base(), [V2], {V2: [Signer(key, cert=S.seq(S.integer(1)))]}),
        'U8-no-block-file': lambda: rezip(v1.data, drop=(v1.block_name,)),
        'U8-no-manifest': lambda: rezip(v1.data, drop=('META-INF/MANIFEST.MF',)),
        'U8-bad-utf8': lambda: rezip(v1.data, replace={'META-INF/MANIFEST.MF': v1.manifest.replace(b'1.0', b'1.\xff')}),
        'U8-bad-header': lambda: rezip(v1.data, replace={'META-INF/MANIFEST.MF': v1.manifest.replace(b'Manifest-Version: ', b'Manifest-Version:')}),
        'U8-bad-continuation': lambda: rezip(v1.data, replace={'META-INF/MANIFEST.MF': v1.manifest.replace(b'\r\n\r\nName', b'\r\n\r\n Name')}),
        'U8-duplicate-name': lambda: rezip(v1.data, replace={'META-INF/MANIFEST.MF': v1.manifest + v1.manifest[v1.manifest.index(b'Name: '):]}),
        'U8-section-without-name': lambda: rezip(v1.data, replace={'META-INF/MANIFEST.MF': v1.manifest + b'X-Synthetic: 1\r\n\r\n'}),
        'U8-pkcs7-shape': lambda: rezip(v1.data, replace={v1.block_name: S.seq(S.oid('signedData'))}),
        'U10-crc-mismatch': lambda: tamper(v1.data, member_data(v1.data, 'res/raw/blob.bin') + 3),
        'U10-local-header': lambda: tamper(v1.data, local_header(v1.data, 'res/raw/blob.bin') + 14),   # local CRC field
    }
    return entries


MALFORMED = ['U1-empty-signer-list', 'U1-field-past-parent', 'U1-trailing-bytes', 'U3-footer-magic', 'U3-footer-magic-v1-ignored',
             'U5-key-not-spki', 'U5-invalid-point', 'U6-rsa-length', 'U6-ecdsa-not-der', 'U7-digest-list', 'U7-digest-length',
             'U7-sdk-differs', 'U7-sdk-min-above-max', 'U7-same-key-other-bytes', 'U7-certificate-unparseable',
             'U8-no-block-file', 'U8-no-manifest', 'U8-bad-utf8', 'U8-bad-header', 'U8-bad-continuation', 'U8-duplicate-name',
             'U8-section-without-name', 'U8-pkcs7-shape', 'U10-crc-mismatch', 'U10-local-header']


@pytest.mark.parametrize('case', MALFORMED)
def test_malformed_is_not_a_failure(case):                                                           # B10
    data = _malformed_cases()[case]()
    assert_not_supported(data, 'malformed')


def _rsa_public(bits):
    n = random.Random(bits).getrandbits(bits) | (1 << (bits - 1)) | 1
    return spki(crypto_rsa.RSAPublicNumbers(65537, n).public_key())


UNSUPPORTED = ['verity-only', 'unknown-id', 'rsa-512', 'rsa-16384', 'secp256k1', 'rsa-id-ec-key', 'two-sf', 'v1-rsa-pss',
               'v1-sha224', 'v1-signtool', 'v1-md5-only-section']


@pytest.mark.parametrize('case', UNSUPPORTED)
def test_unsupported_is_not_a_failure(case):                                                         # B11
    key = S.rsa_key()
    if case == 'verity-only':
        data = sign_block(base(), [V2], {V2: [Signer(key, algorithms=(0x0421,))]})
    elif case == 'unknown-id':
        data = sign_block(base(), [V2], {V2: [Signer(key, algorithms=(0x0999,))]})
    elif case in ('rsa-512', 'rsa-16384'):
        data = sign_block(base(), [V2], {V2: [Signer(key, public_key=_rsa_public(int(case.split('-')[1])))]})
    elif case == 'secp256k1':
        data = sign_block(base(), [V2], {V2: [Signer(S.ec_key('k256'), algorithms=(0x0201,))]})
    elif case == 'rsa-id-ec-key':
        data = sign_block(base(), [V2], {V2: [Signer(S.ec_key(), algorithms=(0x0103,))]})
    elif case == 'two-sf':
        v1 = v1_signed()
        data = rezip(v1.data, add=[('META-INF/OTHER.SF', v1.sf), ('META-INF/OTHER.RSA', v1.block)])
    elif case == 'v1-rsa-pss':
        data = v1_signed(signature_oid='rsassaPss').data
    elif case == 'v1-sha224':
        v1 = v1_signed()
        data = rezip(v1.data, replace={v1.block_name: S.pkcs7(v1.sf, key, certificate(key), 'sha224')})
    elif case == 'v1-signtool':
        data = v1_signed(created_by='signtool (synthetic)').data
    else:
        data = v1_signed(entry_digest='md5').data
    assert_not_supported(data, 'unsupported')


@pytest.mark.parametrize('case', ['unsigned', 'manifest_only', 'orphan_block', 'padding_only_block'])
def test_no_signature(case):                                                                         # B12
    v1 = v1_signed()
    data = {'unsigned': base(), 'manifest_only': rezip(base(), add=[('META-INF/MANIFEST.MF', v1.manifest)]),
            'orphan_block': rezip(base(), add=[('META-INF/CERT.RSA', v1.block)]),
            'padding_only_block': with_block(signing_block(pair(PADDING, b'\0' * 18)), base())}[case]
    analysis = apk.analyse_apk(data)
    assert outcome(data).outcome == 'no_signature'
    assert (row(analysis).status, row(analysis).counts, row(analysis).reason) == ('not_assessed', (), None)
    coverage = fact(analysis.report, 'coverage_signature_verification')
    assert (coverage.value, coverage.status) == (summary.COV_SIG_N, 'skipped')
    assert analysis.report.level == apk.analyse_apk(base()).report.level


# ---- B13-B14 precedence and stripping ------------------------------------------------------------------------------

def test_scheme_precedence():                                                                        # B13
    key, other = S.rsa_key(), S.ec_key()
    v1 = v1_signed()
    broken = rezip(v1.data, replace={'META-INF/CERT.SF': v1.sf.replace(b'1.0', b'1.1', 1)})
    assert outcome(broken).failure == 'signature'
    # P1: a block scheme decides, so a v1 defect that was already there when v2 signed is not checked.
    result = outcome(sign_block(broken, [V2]))
    assert (result.outcome, result.schemes_verified) == ('verified', sig.V2)
    result = outcome(sign_block(broken, [V2], {V2: [Signer(key, algorithms=(0x0421,))]}))
    assert (result.outcome, result.reason, result.schemes_failed) == ('not_supported', 'unsupported', 0)
    # P2: any block scheme failure means does not verify, even when another scheme verifies.
    data = sign_block(base(), [V2, V3], {V2: [Signer(key, flip_signature=True, attributes=(STRIP,))],
                                        V3: [Signer(key, sdk=(28, MAX_SDK))]})
    result = assert_fails(data, 'signature', ['v2'])
    assert sig.scheme_names(outcome(data).schemes_verified) == ['v3']
    # P3: different v1 and v2 certificates, both readable: no failure and no extra copy.
    v1_cert = certificate(key)
    v2_cert = certificate(other)
    data = sign_block(sign_v1(base(), key, v1_cert).data, [V2], {V2: [Signer(other, v2_cert, algorithms=(0x0201,))]})
    report = apk.check_apk(data)
    assert outcome(data).outcome == 'verified' and report.level == Level.NO_WARNING_SIGNS
    assert sorted(fact(report, 'signer').value.splitlines()) == sorted([f'{sha(v1_cert)} (v1)', f'{sha(v2_cert)} (v2)'])
    # P4: v3 verifies and v2 is unsupported.
    data = sign_block(base(), [V2, V3], {V2: [Signer(key, algorithms=(0x0421,))], V3: [Signer(key, sdk=(28, MAX_SDK))]})
    result = outcome(data)
    assert (result.outcome, result.status, result.reason) == ('verified', 'partial', 'unsupported')
    assert fact(apk.check_apk(data), 'coverage_signature_verification').value == (
        'Verified (v3). The signed contents are unchanged. This does not identify the publisher. Not checked here: v2.')


@pytest.mark.parametrize('case', ['s1_v2', 's1_v2_v3', 's2_v3'])
def test_stripping_is_a_fact_only(case):                                                             # B14
    key = S.rsa_key()
    if case == 's2_v3':
        data = sign_block(base(), [V2], {V2: [Signer(key, attributes=(STRIP,))]})
        expected, line = sig.V3, summary.COV_SIG_S1.format(schemes='v3')
    else:
        listed = '2' if case == 's1_v2' else '2, 3'
        data = sign_v1(base(), key, certificate(key), sf_header=(('X-Android-APK-Signed', listed),)).data
        expected = sig.V2 if case == 's1_v2' else sig.V2 | sig.V3
        line = (summary.COV_SIG_S1.format(schemes='v2') if case == 's1_v2'
                else summary.COV_SIG_S2.format(schemes='v2 and v3'))
    result = outcome(data)
    assert (result.outcome, result.schemes_stripped) == ('verified', expected)
    report = apk.check_apk(data)
    assert report.level == Level.NO_WARNING_SIGNS
    assert fact(report, 'coverage_signature_verification').value.endswith(' ' + line)
    assert [e.id for e in report.evidence] == [e.id for e in apk.check_apk(base()).evidence]
    # With a v2 block present, the header adds nothing (v1 is not checked).
    if case == 's1_v2':
        both = sign_block(data, [V2])
        assert outcome(both).schemes_stripped == 0
        assert fact(apk.check_apk(both), 'coverage_signature_verification').value == summary.COV_SIG_V.format(schemes='v2')


# ---- B15-B17 budgets, deadline, unexpected errors ------------------------------------------------------------------

@pytest.mark.parametrize('cap', ['records', 'attributes', 'verifications', 'manifest_size', 'sections', 'line', 'inflated'])
def test_budgets(cap, monkeypatch):                                                                  # B15
    key = S.rsa_key()
    if cap == 'records':
        monkeypatch.setattr(sig, 'MAX_RECORDS', 1)
        data = sign_block(base(), [V2], {V2: [Signer(key, algorithms=(0x0103, 0x0104))]})
    elif cap == 'attributes':
        monkeypatch.setattr(sig, 'MAX_ATTRIBUTES', 0)
        data = sign_block(base(), [V2], {V2: [Signer(key, attributes=((0x12345678, b'x'),))]})
    elif cap == 'verifications':
        # The v2 signer fails first; the stop at the second verification discards that failure.
        monkeypatch.setattr(sig, 'MAX_VERIFICATIONS', 1)
        data = sign_block(base(), [V2, V3], {V2: [Signer(key, flip_signature=True, attributes=(STRIP,))],
                                            V3: [Signer(key, sdk=(28, MAX_SDK))]})
    elif cap == 'manifest_size':
        monkeypatch.setattr(sig, 'MAX_JAR_FILE', 64)
        data = v1_signed().data
    elif cap == 'sections':
        monkeypatch.setattr(sig, 'MAX_SECTIONS', 2)
        data = v1_signed().data
    elif cap == 'line':
        monkeypatch.setattr(sig, 'MAX_LINE', 16)
        data = v1_signed(wrap=False).data
    else:
        # An entry digest mismatch is found first; the inflate cap on a later entry discards it.
        source = archive(extras=[('res/raw/a.bin', b'synthetic a'), ('res/raw/big.bin', b'z' * 4096)],
                         compression=zipfile.ZIP_DEFLATED)
        v1 = sign_v1(source, key, certificate(key))
        data = rezip(v1.data, replace={'res/raw/a.bin': b'synthetic A'})
        assert outcome(data).failure == 'digest'
        with zipfile.ZipFile(__import__('io').BytesIO(data)) as z:
            before = sum(i.file_size for i in z.infolist()[:3])
        monkeypatch.setattr(sig, 'MAX_INFLATED', before + 100)
    result = outcome(data)
    assert (result.outcome, result.reason, result.schemes_failed, result.failure) == ('not_supported', 'budget', 0, None)
    assert_not_supported(data, 'budget', baseline=apk.analyse_apk(base()).report.level)


def test_deadline_and_settings(monkeypatch):                                                         # B16
    key = S.rsa_key()
    signed = sign_block(base(), [V2])
    failing = tamper(signed, 10)
    v1 = v1_signed().data
    monkeypatch.setenv('SHIELD_APK_SIGNATURE_SECONDS', '1e-9')
    for data in (signed, failing, v1):
        result = outcome(data)
        assert (result.outcome, result.reason, result.schemes_failed) == ('not_supported', 'deadline', 0)
    assert apk.analyse_apk(failing).report.level == Level.NO_WARNING_SIGNS
    for value in ('abc', 'nan', 'inf', '-1', '0', ''):
        monkeypatch.setenv('SHIELD_APK_SIGNATURE_SECONDS', value)
        assert sig.signature_seconds() == 5.0
    monkeypatch.setenv('SHIELD_APK_SIGNATURE_SECONDS', '2.5')
    assert sig.signature_seconds() == 2.5
    monkeypatch.delenv('SHIELD_APK_SIGNATURE_SECONDS')
    assert sig.signature_seconds() == sig.DEFAULT_SECONDS == 5.0
    assert outcome(failing).failure == 'digest' and key.key_size == 2048


def test_crypto_missing_and_unexpected_errors(monkeypatch, capsys):                                  # B17
    signed = sign_block(base(), [V2])
    failing = tamper(signed, 10)
    v1 = v1_signed().data
    with monkeypatch.context() as m:
        m.setattr(sig, 'CRYPTO', None)
        for data in (signed, failing, v1):
            result = outcome(data)
            assert (result.outcome, result.reason, result.schemes_failed) == ('not_supported', 'unsupported', 0)
        assert apk.analyse_apk(failing).report.level == Level.NO_WARNING_SIGNS
    # A fresh import with cryptography blocked: one stderr line naming the package, no crash.
    with monkeypatch.context() as m:
        for name in [n for n in sys.modules if n == 'cryptography' or n.startswith('cryptography.')]:
            m.setitem(sys.modules, name, None)
        capsys.readouterr()
        spec = importlib.util.spec_from_file_location('apk_signature_without_crypto', SRC / 'shield/apps/apk_signature.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        err = capsys.readouterr().err
        assert module.CRYPTO is None and err.count('\n') == 1 and 'cryptography' in err
        archive_, cd = apk_format.open_archive(failing)
        with archive_:
            assert module.verify(failing, archive_, cd).reason == 'unsupported'

    def boom(*_):
        raise ValueError('synthetic')

    def out_of_memory(*_):
        raise MemoryError

    with monkeypatch.context() as m:
        m.setattr(sig, '_block', boom)
        result = outcome(failing)
        assert (result.outcome, result.reason, result.schemes_failed) == ('not_supported', 'malformed', 0)
        assert apk.analyse_apk(failing).report.level == Level.NO_WARNING_SIGNS
        m.setattr(sig, '_block', out_of_memory)
        archive_, cd = apk_format.open_archive(failing)
        with archive_, pytest.raises(MemoryError):
            sig.verify(failing, archive_, cd)


# ---- B18-B22 interplay ---------------------------------------------------------------------------------------------

def test_verified_never_lowers_or_reassures():                                                       # B18
    key = S.rsa_key()
    cert = certificate(key)
    cases = [(archive(manifest(permissions=('READ_SMS',))), {}, Level.SUSPICIOUS),
             (archive(manifest(package='org.example.loan', permissions=('READ_CONTACTS', 'READ_SMS', 'CAMERA'))),
              {'loan_access': 'yes'}, Level.LIKELY_SCAM),
             (archive(dex=None), {}, Level.CANT_JUDGE)]
    for unsigned, kw, level in cases:
        before = apk.check_apk(unsigned, **kw)
        for data in (sign_block(unsigned, [V2], {V2: [Signer(key, cert)]}), sign_v1(unsigned, key, cert).data):
            after = apk.check_apk(data, **kw)
            assert after.level == before.level == level
            assert after.reasons == before.reasons
            assert all(e.effect != Effect.REASSURING for e in after.evidence)
            assert all(f.effect != Effect.REASSURING for f in after.details.facts)
            assert 'Matches the known app' not in after.model_dump_json()
    data = sign_block(base(), [V2], {V2: [Signer(key, cert)]})
    catalogue = {'package': 'com.example.client', 'label': 'Example Client'}
    save_list(catalog.CATALOG_PATH, [dict(catalogue, signers_sha256=[sha(cert)])])
    report = apk.check_apk(data)
    assert facts(report)['signer_comparison'] == 'Certificate fingerprint matches the local catalogue; APK identity is not verified.'
    assert report.level == Level.NO_WARNING_SIGNS and 'Matches the known app' not in report.model_dump_json()
    save_list(catalog.CATALOG_PATH, [dict(catalogue, signers_sha256=['0' * 64])])
    report = apk.check_apk(data)
    assert 'apps.signer_mismatch' in ids(report) and report.level == Level.LIKELY_SCAM
    assert facts(report)['coverage_signature_verification'].startswith('Verified (v2).')
    # A failure precedes signer_mismatch.
    report = apk.check_apk(tamper(data, 10))
    assert [e.id for e in report.evidence[:2]] == ['apps.signature_invalid', 'apps.signer_mismatch']


@pytest.mark.parametrize('name', READABLE)
def test_corpus_signed_and_tampered(name):                                                           # B19
    unsigned, kw = CASE[name]
    before = apk.analyse_apk(unsigned, **kw).report
    signed = sign_block(unsigned, [V2])
    after = apk.analyse_apk(signed, **kw).report
    assert (after.level, after.reasons, [e.id for e in after.evidence]) == (before.level, before.reasons, [e.id for e in before.evidence])
    changed = {'signer', 'coverage_certificate', 'coverage_signature_verification'}
    assert [f for f in after.details.facts if f.key not in changed] == [f for f in before.details.facts if f.key not in changed]
    assert [f.key for f in after.details.facts] == [f.key for f in before.details.facts]
    tampered = apk.analyse_apk(tamper(signed, 10), **kw).report   # the first local header's modification time
    assert tampered.level == Level.LIKELY_SCAM
    new, old = {e.id for e in tampered.evidence}, {e.id for e in before.evidence}
    assert new - old == {'apps.signature_invalid'}
    assert old - new <= {'apps.apk_no_signals', 'apps.code_visibility'}


def test_bundle_base_is_verified():                                                                  # B20
    signed = sign_block(base(), [V2])
    for inner, expected in ((signed, 'verified'), (tamper(signed, 10), 'does_not_verify')):
        data = bundle(('base.apk', inner), ('config.en.apk', b'synthetic split'))
        analysis = apk.analyse_apk(data, declared_type='apks')
        direct = apk.analyse_apk(inner, declared_type='apk')
        assert analysis.records == direct.records and row(analysis) == row(direct)
        assert row(analysis).status == 'complete'
        assert analysis.report.level == (Level.NO_WARNING_SIGNS if expected == 'verified' else Level.LIKELY_SCAM)
        assert ('apps.signature_invalid' in ids(analysis.report)) == (expected == 'does_not_verify')


def test_failure_on_no_code_file():                                                                  # B21
    data = tamper(sign_block(archive(dex=None), [V2]), 10)
    analysis = assert_fails(data, 'digest', ['v2'])
    no_code = next(e for e in analysis.report.evidence if e.id == 'apps.code_visibility')
    assert (no_code.title, no_code.effect) == (apk.NO_APP_CODE, Effect.NEUTRAL)
    assert analysis.report.evidence[-1].id == 'apps.code_visibility'


def test_failure_with_answers():                                                                     # B22
    data = tamper(sign_block(base(), [V2]), 10)
    analysis = assert_fails(data, 'digest', loan_access='yes')
    answer = next(e for e in analysis.report.evidence if e.id == 'apps.loan_answer')
    assert answer.effect == Effect.DANGER
    plain = apk.analyse_apk(base(), loan_access='yes').report   # without the failure the answer alone is a caution
    assert next(e for e in plain.evidence if e.id == 'apps.loan_answer').effect == Effect.CAUTION


# ---- B23 fuzz --------------------------------------------------------------------------------------------------------

def _length_prefixes(data, start):
    """Offsets of every u32 length prefix in the v2 pair value at `start` (an independent walk of the v2 layout)."""
    out = []

    def field(p):
        out.append(p)
        return p + 4, p + 4 + struct.unpack_from('<I', data, p)[0]

    def items(p, end, each):
        while p < end:
            body, p = field(p)
            each(body, p)

    def record(body, end):   # u32 id, prefixed value
        field(body + 4)

    def signer(body, end):
        signed, after_signed = field(body)
        digests, p = field(signed)
        items(digests, p, record)
        certificates, p = field(p)
        items(certificates, p, lambda b, e: None)
        field(p)                                   # additional attributes (empty)
        signatures, p = field(after_signed)
        items(signatures, p, record)
        field(p)                                   # public key

    signers, end = field(start)
    items(signers, end, signer)
    return out

def test_byte_flip_fuzz():                                                                           # B23
    # The v1 signature declares the v2 block, as apksigner writes it.
    v1 = v1_signed(sf_header=(('X-Android-APK-Signed', '2'),)).data
    padding_value = b'\0' * 32
    data = sign_block(v1, [V2], extra_pairs=[pair(PADDING, padding_value)])
    block_start = S.cd_offset(v1)
    padding = range(block_start + 16, block_start + 16 + 4 + len(padding_value))   # the padding pair's id and value
    v2_id = range(padding.stop + 8, padding.stop + 12)   # a flip here makes the v2 pair unknown: v1 decides (4.1)
    # A flip in either high byte of a length prefix makes that field run past its parent (every field here is < 64 KiB):
    # malformed, so it can never count as a failure.
    lengths = {p + k for p in _length_prefixes(data, v2_id.stop) for k in (2, 3)}
    rank = {Level.NO_WARNING_SIGNS: 0, Level.CANT_JUDGE: 0, Level.SUSPICIOUS: 1, Level.LIKELY_SCAM: 2}
    baseline = apk.analyse_apk(base()).report.level
    rng = random.Random(20261124)
    seen = {'verified': 0, 'does_not_verify': 0, 'not_supported': 0, 'unreadable': 0}
    # 300 seeded random flips, plus one flip of every byte where a verified outcome is expected (random flips rarely land there).
    flips = [(rng.randrange(len(data)), rng.randrange(1, 256)) for _ in range(300)]
    flips += [(offset, 0x5a) for offset in (*padding, *v2_id, *sorted(lengths))]
    for offset, mask in flips:
        flipped = tamper(data, offset, mask)
        analysis = apk.analyse_apk(flipped)
        if len(analysis.records) == 1 and analysis.records[0].id == 'apps.apk_unreadable':
            seen['unreadable'] += 1
            continue
        result = outcome(flipped)
        seen[result.outcome if result.outcome != 'no_signature' else 'not_supported'] += 1
        assert rank[analysis.report.level] >= rank[baseline]
        assert (result.outcome == 'verified') == (offset in padding or offset in v2_id), offset
        if offset in v2_id:   # rollback to v1: shown only as the stripping fact (OWNER DECISION OD6)
            assert (result.schemes_verified, result.schemes_stripped) == (sig.V1, sig.V2)
        if result.outcome == 'does_not_verify':
            assert analysis.report.level == Level.LIKELY_SCAM
        if offset in lengths:
            assert (result.outcome, result.reason) == ('not_supported', 'malformed'), offset
    assert seen['verified'] == len(padding) + len(v2_id) and seen['does_not_verify'] >= 50 and len(lengths) == 26   # 13 prefixes in one signer with one certificate


# ---- B24-B27 copy, contract, pool, scope -----------------------------------------------------------------------------

def _row(status, reason=None, failed=0, verified=0, unchecked=0, stripped=0, checked=1):
    return evidence.CoverageRow('signature_verification', status, (
        ('schemes_failed', failed), ('schemes_stripped', stripped), ('schemes_unchecked', unchecked),
        ('schemes_verified', verified), ('signers_checked', checked)), reason)


def test_coverage_rows_and_copy():                                                                   # B24
    value = lambda r: summary.coverage_value(r, no_code=False)
    assert summary.schemes_text(1) == 'v1' and summary.schemes_text(2 | 4) == 'v2 and v3'
    assert summary.schemes_text(2 | 4 | 8) == 'v2, v3 and v3.1' and summary.schemes_text(15) == 'v1, v2, v3 and v3.1'
    with pytest.raises(ValueError):
        summary.schemes_text(0)
    assert value(_row('complete', verified=2)) == 'Verified (v2). The signed contents are unchanged. This does not identify the publisher.'
    assert value(_row('partial', 'unsupported', verified=4, unchecked=2)) == (
        'Verified (v3). The signed contents are unchanged. This does not identify the publisher. Not checked here: v2.')
    assert value(_row('complete', verified=1, stripped=2)).endswith(summary.COV_SIG_S1.format(schemes='v2'))
    assert value(_row('complete', verified=1, stripped=6)).endswith(summary.COV_SIG_S2.format(schemes='v2 and v3'))
    assert value(_row('complete', failed=2, verified=4)) == (
        'Does not verify (v2). The file was changed after it was signed, or the signature is forged.')
    for reason in ('malformed', 'unsupported', 'budget', 'deadline'):
        assert value(_row('partial', reason, unchecked=2)) == summary.COV_SIG_U.format(reason=summary.REASONS[reason])
    assert value(evidence.CoverageRow('signature_verification', 'not_assessed')) == summary.COV_SIG_N
    with pytest.raises(ValueError):
        evidence.CoverageRow('signature_verification', 'complete', reason='unsupported')
    # Section 10 lengths (Python len()).
    lengths = {apk.LIMITATION: 916, apk.SIGNATURE_TITLE: 100, apk.SIGNATURE_DETAIL: 144, apk.SIGNATURE_SOURCE: 19,
               apk.CERTIFICATE_NOTE_VERIFIED: 159, apk.CERTIFICATE_NOTE_FAILED: 115, summary.COV_SIG_V: 94,
               summary.COV_SIG_X: 28, summary.COV_SIG_S1: 152, summary.COV_SIG_S2: 155, summary.COV_SIG_F: 98,
               summary.COV_SIG_U: 100, summary.COV_SIG_N: 89, summary.REASONS['unsupported']: 57, summary.COV_CRT_C: 30,
               summary.COV_CRT_P: 23, summary.COV_CRT_N: 41, apk.CERTIFICATE_NOTE: 123}
    for text, n in lengths.items():
        assert len(text) == n, text[:40]
    assert len(summary.COV_SIG_V) + len(summary.COV_SIG_X) == 122   # the design's "longest value" arithmetic
    assert len(summary.COV_SIG_U.format(reason=summary.REASONS['unsupported'])) == 149
    for text in lengths:
        assert not BANNED.search(text), text
        assert not UNSUPPORTED_CLAIM.search(text), text
    # Counts: integers only, the five keys, and () for no signature.
    analysis = apk.analyse_apk(sign_block(base(), [V2, V3], {V2: [Signer(S.rsa_key(), attributes=(STRIP,))],
                                                            V3: [Signer(S.rsa_key(), sdk=(28, MAX_SDK))]}))
    assert dict(row(analysis).counts) == {'schemes_failed': 0, 'schemes_stripped': 0, 'schemes_unchecked': 0,
                                          'schemes_verified': 6, 'signers_checked': 2}
    assert row(apk.analyse_apk(base())).counts == ()


def test_schema_and_fact_keys_unchanged():                                                           # B25
    signed = sign_block(base(), [V2])
    keys = lambda data: [f.key for f in apk.check_apk(data).details.facts]
    unsigned = keys(base())
    for data in (signed, tamper(signed, 10), sign_block(base(), [V2], {V2: [Signer(S.rsa_key(), algorithms=(0x0421,))]}),
                 v1_signed().data):
        report = apk.check_apk(data)
        assert report.schema_version == '6'
        assert report.details.note == apk.LIMITATION
        # Lv3b adds no fact key. A failure raises the level to Likely scam, where Lv1c adds its category fact as for any
        # raised file (category_none: the signature finding maps to no category).
        expected = unsigned
        if report.level == Level.LIKELY_SCAM:
            position = unsigned.index('coverage_manifest')
            expected = unsigned[:position] + ['category_none'] + unsigned[position:]
        assert keys(data) == expected


def test_pool_matches_in_process_for_signed_files(monkeypatch):                                      # B26
    from shield.apps.pool import ApkPool, PoolConfig
    monkeypatch.setenv('SHIELD_HASH_LOOKUP_ENABLED', '0')
    signed = sign_block(base(), [V2, V3, V31], {V2: [Signer(S.rsa_key(), attributes=(STRIP,))],
                                               V3: [Signer(S.rsa_key(), sdk=(28, 32))], V31: [Signer(S.ec_key(), algorithms=(0x0201,), sdk=(33, MAX_SDK))]})
    v1 = v1_signed().data
    fixtures = [signed, tamper(signed, 10), v1, rezip(v1, replace={'assets/notes.txt': TEXT.upper()}),
                rezip(v1, add=[('assets/late.bin', b'unlisted')])]

    async def scenario():
        pool = ApkPool(PoolConfig(workers=1), 'shield.apps.apk.check_apk')
        try:
            for data in fixtures:
                expected = apk.check_apk(data).model_dump_json().encode()
                report = await asyncio.wait_for(pool.submit(data, {}), timeout=30)
                assert report.model_dump_json().encode() == expected
        finally:
            await pool.close()

    asyncio.run(scenario())
    assert [apk.check_apk(d).level for d in fixtures] == [Level.NO_WARNING_SIGNS, Level.LIKELY_SCAM, Level.NO_WARNING_SIGNS,
                                                          Level.LIKELY_SCAM, Level.LIKELY_SCAM]


ALLOWED_IMPORTS = {('cryptography.exceptions', ('InvalidSignature', 'UnsupportedAlgorithm')),
                   ('cryptography.hazmat.primitives', ('hashes', 'serialization')),
                   ('cryptography.hazmat.primitives.asymmetric', ('dsa', 'ec', 'padding', 'rsa'))}
ALLOWED_ATTRIBUTES = {'hashes': {'SHA1', 'SHA256', 'SHA384', 'SHA512'}, 'serialization': {'load_der_public_key'},
                      'padding': {'PKCS1v15', 'PSS', 'MGF1'}, 'ec': {'ECDSA', 'EllipticCurvePublicKey'},
                      'rsa': {'RSAPublicKey'}, 'dsa': {'DSAPublicKey'}}
FORBIDDEN_ATTRIBUTES = {'sign', 'generate_private_key', 'private_bytes', 'public_bytes', 'encrypt', 'decrypt', 'Prehashed',
                        'load_pem_public_key', 'load_der_private_key', 'load_pem_private_key', 'x509', 'pkcs7', 'extract',
                        'extractall', 'system', 'popen', 'spawn', 'write', 'write_bytes', 'write_text', 'remove', 'unlink'}
STANDARD = {'base64', 'hashlib', 'math', 'os', 're', 'struct', 'sys', 'zlib', 'dataclasses', 'time', 'typing'}


def test_scope_and_crypto_allowlist():                                                               # B27
    for path in sorted(SRC.rglob('*.py')):
        tree = ast.parse(path.read_text(encoding='utf-8'))
        modules = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module} | {
            a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        if any(m == 'cryptography' or m.startswith('cryptography.') for m in modules):
            assert path == SRC / 'shield/apps/apk_signature.py', path
    module = SRC / 'shield/apps/apk_signature.py'
    tree = ast.parse(module.read_text(encoding='utf-8'))
    crypto = {(n.module, tuple(sorted(a.name for a in n.names))) for n in ast.walk(tree)
              if isinstance(n, ast.ImportFrom) and n.module.startswith('cryptography')}
    assert crypto == ALLOWED_IMPORTS
    plain = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    froms = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert plain <= STANDARD and not any(m.startswith('cryptography') for m in plain)
    assert froms - {m for m, _ in ALLOWED_IMPORTS} <= {'dataclasses', 'time', 'typing', 'shield.apps', 'shield.apps.apk_format'}
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name) and node.value.id in ALLOWED_ATTRIBUTES:
                assert node.attr in ALLOWED_ATTRIBUTES[node.value.id], (node.value.id, node.attr)
            if isinstance(node.value, ast.Name) and node.value.id == 'os':
                assert node.attr == 'environ'
            assert node.attr not in FORBIDDEN_ATTRIBUTES, node.attr
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in {'open', 'eval', 'exec', 'compile', '__import__'}, node.func.id
    # The test signer is independent: it never imports the module it checks.
    signer_tree = ast.parse((ROOT / 'tests/apk_signing.py').read_text(encoding='utf-8'))
    imported = {n.module for n in ast.walk(signer_tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(signer_tree) if isinstance(n, ast.Import) for a in n.names}
    assert not any('apk_signature' in m or m.startswith('shield') for m in imported if m)
    # The evidence id is mapped as supporting information with its own record source.
    assert threat_labels.MAPPING['apps.signature_invalid'] is None
    assert evidence.ID_SOURCES['apps.signature_invalid'] == frozenset(('signature',))
    assert evidence.SOURCE_PART['signature'] == 'signature_verification'
    assert evidence.SHOWN_SOURCES[apk.SIGNATURE_SOURCE] == 'signature'
    from shield.apps import apk_assessment
    assert apk_assessment._SLOTS[:2] == ('apps.signature_invalid', 'apps.hash_malicious')
