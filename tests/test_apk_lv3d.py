"""Synthetic ZIPs exercise metadata reads without any APK signature verification."""
import hashlib
import struct
import zipfile

import pytest

from shield.apps import apk, apk_format, catalog
from shield.contracts import Effect, Level
from test_apk import archive, facts, ids, local_lists, save_list
from test_apk_l1a import name, signed_block


V2 = 0x7109871a
V3 = 0xf05368c0
V31 = 0x1b93ad61
MAGIC = b'APK Sig Block 42'
CERT_NOTE = ('Certificate metadata was read from the v1 signature files and the APK Signing Block. '
             'The signature itself was not verified.')


def prefix(data):
    return struct.pack('<I', len(data)) + data


def pair(block_id, value):
    return struct.pack('<QI', len(value) + 4, block_id) + value


def signing_block(*pairs):
    body = b''.join(pairs)
    size = struct.pack('<Q', len(body) + 24)
    return size + body + size + MAGIC


def with_block(block, source=None):
    source = archive() if source is None else source
    eocd = source.rindex(b'PK\x05\x06')
    cd_start = struct.unpack_from('<I', source, eocd + 16)[0]
    return (source[:cd_start] + block + source[cd_start:eocd + 16]
            + struct.pack('<I', cd_start + len(block)) + source[eocd + 20:])


def signer(block_id, *certs, v2_empty_tail=False):
    sdk = struct.pack('<II', 28, 35) if block_id != V2 else b''
    # Framed but intentionally fake digests, signatures and public key.
    record = prefix(struct.pack('<I', 0x0103) + prefix(b'synthetic'))
    attribute = prefix(struct.pack('<I', 0xabcdef12) + b'opaque')
    signed = prefix(record) + prefix(b''.join(map(prefix, certs))) + sdk + prefix(attribute)
    if v2_empty_tail:
        signed += prefix(b'')
    return prefix(signed) + sdk + prefix(record) + prefix(b'not a public key')


def scheme(block_id, *signers):
    return pair(block_id, prefix(b''.join(map(prefix, signers))))


def cert(serial=1):
    return signed_block(serial=serial, subject=name((('Release Test', 12),)))


def sha(der):
    return hashlib.sha256(der).hexdigest()


def row(analysis, part='certificate'):
    return next(row for row in analysis.coverage if row.part == part)


@pytest.mark.parametrize(('block_id', 'label', 'v2_empty_tail'), [
    (V2, 'v2', False), (V2, 'v2', True), (V3, 'v3', False), (V31, 'v3.1', False),
])
def test_modern_scheme_only(block_id, label, v2_empty_tail):
    _, der = cert()
    entry = scheme(block_id, signer(block_id, der, v2_empty_tail=v2_empty_tail))
    result = apk.analyse_apk(with_block(signing_block(entry)))
    assert result.report.schema_version == '6'
    assert result.report.level == Level.NO_WARNING_SIGNS
    fact = next(f for f in result.report.details.facts if f.key == 'signer')
    assert (fact.value, fact.why, fact.status) == (f'{sha(der)} ({label})', CERT_NOTE, 'ok')
    assert row(result).status == 'complete' and dict(row(result).counts) == {'certificates': 1}
    # Lv3b (design 12.3.5, U5): the fixture's key is b'not a public key', so the signature is not supported (malformed).
    # Before Lv3b: row(result, 'signature_verification').status == 'not_assessed'
    signature = row(result, 'signature_verification')
    assert (signature.status, signature.reason) == ('partial', 'malformed')


@pytest.mark.parametrize('same_cert', [True, False])
def test_v1_and_v2_merge_for_the_fact_and_catalogue(same_cert):
    v1, first = cert()
    second = first if same_cert else cert(2)[1]
    data = with_block(signing_block(scheme(V2, signer(V2, second))),
                      archive(extras=[('META-INF/CERT.RSA', v1)]))
    hashes = sorted({sha(first), sha(second)})
    expected = ([f'{sha(first)} (v1, v2)'] if same_cert
                else [f'{digest} ({schemes})' for digest, schemes in
                      sorted([(sha(first), 'v1'), (sha(second), 'v2')])])
    catalogue = {'package': 'com.example.client', 'label': 'Example Client'}
    save_list(catalog.CATALOG_PATH, [dict(catalogue, signers_sha256=hashes)])
    result = apk.analyse_apk(data)
    assert facts(result.report)['signer'].splitlines() == expected
    assert dict(row(result).counts) == {'certificates': len(hashes)}
    assert facts(result.report)['signer_comparison'] == (
        'Certificate fingerprint matches the local catalogue; APK identity is not verified.')
    assert 'apps.signer_mismatch' not in ids(result.report)
    assert 'Matches the known app' not in result.report.model_dump_json()
    if not same_cert:
        save_list(catalog.CATALOG_PATH, [dict(catalogue, signers_sha256=[sha(first)])])
        assert 'apps.signer_mismatch' in ids(apk.check_apk(data))


def test_debug_subject_in_v2_uses_existing_finding():
    _, debug = signed_block()
    result = apk.analyse_apk(with_block(signing_block(scheme(V2, signer(V2, debug)))))
    assert result.report.level == Level.SUSPICIOUS
    finding = next(item for item in result.report.evidence if item.id == 'apps.debug_certificate')
    assert finding.source == 'Readable signer-certificate metadata'
    assert 'does not establish publisher identity' in finding.detail


def test_modern_signer_and_certificate_sequences_are_both_walked():
    _, first = cert()
    _, second = cert(2)
    _, third = cert(3)
    v2 = scheme(V2, signer(V2, first, second), signer(V2, third))
    v3 = scheme(V3, signer(V3, first))
    v31 = scheme(V31, signer(V31, first))
    result = apk.analyse_apk(with_block(signing_block(v2, v3, v31)))
    assert set(facts(result.report)['signer'].splitlines()) == {
        f'{sha(first)} (v2, v3, v3.1)', f'{sha(second)} (v2)', f'{sha(third)} (v2)'}
    assert dict(row(result).counts) == {'certificates': 3}


def test_unknown_ids_are_skipped_by_their_outer_length():
    _, der = cert()
    padding = pair(0x42726577, b'\0' * 18)
    unknown = pair(0x12345678, b'\xff' * 5)
    result = apk.analyse_apk(with_block(signing_block(padding, scheme(V2, signer(V2, der)), unknown)))
    assert facts(result.report)['signer'] == f'{sha(der)} (v2)'
    assert row(result).status == 'complete'
    result = apk.analyse_apk(with_block(signing_block(padding, unknown)))
    assert facts(result.report)['signer'] == 'Signer not readable here'
    assert row(result).status == 'not_assessed' and row(result).reason is None


@pytest.mark.parametrize('case', ['magic', 'size_mismatch', 'outside_file', 'undersized'])
def test_malformed_block_footer_is_partial(case):
    _, der = cert()
    block = signing_block(scheme(V2, signer(V2, der)))
    if case == 'magic':
        block = block[:-1] + b'!'
    elif case == 'size_mismatch':
        block = b'\x00' * 8 + block[8:]
    else:
        size = 2**64 - 1 if case == 'outside_file' else 23
        block = block[:-24] + struct.pack('<Q', size) + MAGIC
    result = apk.analyse_apk(with_block(block))
    assert result.report.level == Level.NO_WARNING_SIGNS
    assert facts(result.report)['signer'] == 'Signer not readable here'
    assert row(result).status == 'partial' and row(result).reason == 'malformed'


@pytest.mark.parametrize('kind', ['block', 'pairs', 'signers', 'certificates'])
@pytest.mark.parametrize('extra', [0, 1])
def test_signing_caps(kind, extra):
    _, der = cert()
    entries = [scheme(V2, signer(V2, der))]
    if kind == 'block':
        padding = 2 * 1024 * 1024 - len(signing_block(*entries)) - 12
        entries.append(pair(0x42726577, b'\0' * (padding + extra)))
    elif kind == 'pairs':
        entries.extend([pair(0x42726577, b'')] * (63 + extra))
    elif kind == 'signers':
        entries = [scheme(V2, *([signer(V2, der)] * (10 + extra)))]
    else:
        entries = [scheme(V2, signer(V2, *([der] * (10 + extra))))]
    result = apk.analyse_apk(with_block(signing_block(*entries)))
    assert result.report.level == Level.NO_WARNING_SIGNS
    if extra:
        assert row(result).status == 'partial' and row(result).reason == 'budget'
        assert facts(result.report)['signer'] == 'Signer not readable here'
    else:
        assert row(result).status == 'complete'
        assert facts(result.report)['signer'] == f'{sha(der)} (v2)'


@pytest.mark.parametrize('case', [
    'pair_prefix', 'pair_past_parent', 'pair_id', 'scheme_prefix', 'signer_prefix', 'signed_data_prefix',
    'digest_prefix', 'digest_value_prefix', 'certificate_list_prefix', 'certificate_prefix', 'certificate_past_parent',
    'attribute_prefix', 'signature_prefix', 'public_key_prefix', 'short_v3_sdk', 'der', 'duplicate_scheme',
])
def test_truncated_or_invalid_lengths_discard_the_block(case):
    _, der = cert()
    good = scheme(V2, signer(V2, der))
    empty = prefix(b'')
    truncated = b'\xff' * 3
    certs = prefix(prefix(der))
    sdk = b'\0' * 8

    def v3_with_signed_data(value, block_id=V3):
        return scheme(block_id, prefix(value) + sdk + empty + empty)

    bad = {
        'pair_prefix': b'\xff' * 7,
        'pair_past_parent': b'\xff' * 8,
        'pair_id': struct.pack('<Q', 3) + b'\x00' * 3,
        'scheme_prefix': pair(V3, truncated),
        'signer_prefix': pair(V3, prefix(truncated)),
        'signed_data_prefix': scheme(V3, truncated),
        'digest_prefix': v3_with_signed_data(truncated),
        'digest_value_prefix': v3_with_signed_data(
            prefix(prefix(struct.pack('<I', 0x0103) + truncated)) + certs + sdk + empty, V31),
        'certificate_list_prefix': v3_with_signed_data(empty + truncated),
        'certificate_prefix': v3_with_signed_data(empty + prefix(truncated) + sdk + empty),
        'certificate_past_parent': v3_with_signed_data(empty + prefix(b'\xff' * 4) + sdk + empty),
        'attribute_prefix': v3_with_signed_data(empty + certs + sdk + truncated),
        'signature_prefix': scheme(V3, prefix(empty + certs + sdk + empty) + sdk + truncated),
        'public_key_prefix': scheme(V3, prefix(empty + certs + sdk + empty) + sdk + empty + truncated),
        'short_v3_sdk': v3_with_signed_data(empty + certs + sdk[:-1]),
        'der': scheme(V3, signer(V3, b'\x30\x81')),
        'duplicate_scheme': good,
    }[case]
    result = apk.analyse_apk(with_block(signing_block(good, bad)))
    assert result.report.level == Level.NO_WARNING_SIGNS
    assert facts(result.report)['signer'] == 'Signer not readable here'
    assert row(result).status == 'partial' and row(result).reason == 'malformed'


def test_bad_modern_block_keeps_readable_v1():
    v1, old = cert()
    _, debug = signed_block()
    source = archive(extras=[('META-INF/CERT.RSA', v1)])
    data = with_block(signing_block(scheme(V2, signer(V2, debug)), b'\xff' * 7), source)
    result = apk.analyse_apk(data)
    assert facts(result.report)['signer'] == f'{sha(old)} (v1)'
    assert row(result).status == 'partial' and row(result).reason == 'malformed'
    assert 'apps.debug_certificate' not in ids(result.report)


def test_unreadable_v1_keeps_readable_v2():
    _, der = cert()
    source = archive(extras=[('META-INF/CERT.RSA', b'invalid')])
    result = apk.analyse_apk(with_block(signing_block(scheme(V2, signer(V2, der))), source))
    assert facts(result.report)['signer'] == f'{sha(der)} (v2)'
    assert row(result).status == 'partial' and row(result).reason == 'malformed'


def test_v2_obeys_shared_der_budget(monkeypatch):
    v1, der = cert()
    budget = apk_format.DerBudget()
    assert apk_format.signer_metadata(v1, budget)[0] == [sha(der)]
    monkeypatch.setattr(apk_format, 'MAX_DER_NODES', budget.nodes)
    source = archive(extras=[('META-INF/CERT.RSA', v1)])
    result = apk.analyse_apk(with_block(signing_block(scheme(V2, signer(V2, der))), source))
    assert facts(result.report)['signer'] == f'{sha(der)} (v1)'
    assert row(result).status == 'partial' and row(result).reason == 'budget'


def test_native_libraries_use_only_directory_names_and_sizes(monkeypatch):
    data = archive(extras=[
        ('lib/arm64-v8a/libSyntheticAlpha.so', b'a' * 64),
        ('lib/armeabi-v7a/libSyntheticAlpha.so', b'b' * 96),
        ('lib/armeabi-v7a/libSyntheticBeta.so', b'c' * 128),
        ('lib/arm64-v8a/nested/not-counted.so', b'x'),
        ('lib/arm64-v8a/not-counted.so/', b''),
        ('assets/not-counted.so', b'y'),
    ], compression=zipfile.ZIP_DEFLATED, dex=None)
    original_open = zipfile.ZipFile.open
    original_read = apk_format.dex_strings.read_member

    def open_member(self, info, *args, **kwargs):
        assert info.filename == 'AndroidManifest.xml'
        return original_open(self, info, *args, **kwargs)

    def read_member(data, info, *args, **kwargs):
        assert info.filename == 'AndroidManifest.xml'
        return original_read(data, info, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, 'open', open_member)
    monkeypatch.setattr(apk_format.dex_strings, 'read_member', read_member)
    manifest, _ = apk_format.read_apk(data)
    assert manifest.native_libraries.by_abi == {
        'arm64-v8a': [('libSyntheticAlpha.so', 64)],
        'armeabi-v7a': [('libSyntheticAlpha.so', 96), ('libSyntheticBeta.so', 128)],
    }
    result = apk.analyse_apk(data)
    fact = next(f for f in result.report.details.facts if f.key == 'native_libraries')
    assert (fact.label, fact.value, fact.effect) == (
        'Native libraries', '3 files for 2 processor types (arm64-v8a, armeabi-v7a)', Effect.NEUTRAL)
    assert 'libSynthetic' not in result.report.model_dump_json()
    coverage = row(result, 'native_libraries')
    assert coverage.status == 'complete'
    assert dict(coverage.counts) == {'abis': 2, 'distinct_names': 2, 'files': 3, 'total_bytes': 288}


def test_native_libraries_none():
    result = apk.analyse_apk(archive())
    assert facts(result.report)['native_libraries'] == 'None'
    coverage = row(result, 'native_libraries')
    assert coverage.status == 'complete'
    assert dict(coverage.counts) == {'abis': 0, 'distinct_names': 0, 'files': 0, 'total_bytes': 0}


def test_native_library_summary_uses_only_known_abi_names():
    result = apk.analyse_apk(archive(extras=[('lib/9876543210/libSyntheticAlpha.so', b'x')]))
    assert facts(result.report)['native_libraries'] == '1 file for 1 processor type (1 unrecognized)'
    assert '9876543210' not in result.report.model_dump_json()


@pytest.mark.parametrize('overflow', [False, True])
def test_native_library_entry_cap_keeps_the_existing_packer_check(overflow):
    extras = [(f'lib/x86/libSynthetic{i}.so', b'x') for i in range(1024)]
    if overflow:
        extras.append(('lib/arm64-v8a/libjiagu.so', b'x'))
    result = apk.analyse_apk(archive(extras=extras))
    coverage = row(result, 'native_libraries')
    assert dict(coverage.counts) == {'abis': 1, 'distinct_names': 1024, 'files': 1024, 'total_bytes': 1024}
    assert (coverage.status, coverage.reason) == (('partial', 'budget') if overflow else ('complete', None))
    assert ('apps.packed_library' in ids(result.report)) == overflow
    assert result.report.level == (Level.CANT_JUDGE if overflow else Level.NO_WARNING_SIGNS)


def test_packer_check_still_covers_basenames_outside_lib():
    result = apk.analyse_apk(archive(extras=[('assets/libjiagu.so', b'x')]))
    assert 'apps.packed_library' in ids(result.report)
    assert facts(result.report)['native_libraries'] == 'None'
