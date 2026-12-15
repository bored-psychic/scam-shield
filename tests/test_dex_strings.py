"""L2a: synthetic DEX/ZIP bytes only. Never download, store or execute an APK."""
import builtins
import io
import json
import os
import struct
import subprocess
import tempfile
from types import SimpleNamespace
import zipfile
import zlib

import pytest
from fastapi.testclient import TestClient

from test_apk import archive, facts, ids, local_lists
from test_apk_l1a import xml
from test_api import network_gate
from dex_helpers import dex, mutf, uleb
from shield.api import main as api
from shield.apps import apk, apk_format as fmt, dex_strings as ds
from shield.apps.context import Answers
from shield.contracts import Level, Report


def scan(payload, budget=None):
    result = ds.StringHits()
    ds.scan(payload, budget or ds.Budget(), result)
    return result


def changed(payload, at, value):
    result = bytearray(payload)
    struct.pack_into('<I', result, at, value)
    return bytes(result)


def check(payload, **kwargs):
    return apk.check_apk(archive(xml(), extras=[('classes.dex', payload)]), **kwargs)


@pytest.mark.parametrize('version', [b'035', b'037', b'038', b'039', b'040'])
@pytest.mark.parametrize('compression', [zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED])
def test_supported_standalone_versions_and_compression(version, compression):
    payload = archive(xml(), extras=[('classes.dex', dex(['SmsManager', 'Example'], version=version))], compression=compression)
    parsed, _ = fmt.read_apk(payload)
    assert parsed.dex.files == 1 and parsed.dex.strings == 2
    assert parsed.dex.counts == {'SmsManager': 1} and parsed.dex.examples == ('SmsManager',)
    r = apk.check_apk(payload)
    assert r.level == Level.NO_WARNING_SIGNS and r.reasons == ['No warning signs found']
    assert '2 string(s) examined' in facts(r)['dex_strings']
    assert Report.model_validate_json(r.model_dump_json()) == r
    assert r.schema_version == '6' and r.score is r.risk_score is None


@pytest.mark.parametrize('value', ['', 'ASCII', 'a\0b', 'é', 'हिन्दी', 'ಕನ್ನಡ', '😀', '\ud800', '\udfff', '\udfff\ud800'])
def test_modified_utf8_and_utf16_unit_lengths(value):
    raw = mutf(value)
    prefix, truncated = ds._string(raw, 0, len(raw), ds.Budget())
    assert prefix == value and not truncated
    assert scan(dex([value])).strings == 1


@pytest.mark.parametrize('name,read', [
    ('classes.dex', True), ('classes2.dex', True), ('classes8.dex', True), ('classes10.dex', True),
    ('classes99.dex', True), ('classes1.dex', False), ('classes01.dex', False), ('classes0.dex', False),
    ('classes.dex.bak', False), ('classes.DEX', False), ('nested/classes.dex', False),
    ('/classes.dex', False), ('../classes.dex', False), ('classes-2.dex', False), ('resources.arsc', False),
])
def test_only_supported_root_names_are_read(name, read):
    payload = dex(['Example']) if read else b'not read as DEX'
    parsed, _ = fmt.read_apk(archive(xml(), extras=[(name, payload)], dex=None))
    assert parsed.dex.files == int(read) and parsed.dex.strings == int(read)


@pytest.mark.parametrize('count', [0, 1, 8, 9])
def test_multidex_file_limit_and_absent_dex(count):
    files = [('classes.dex' if i == 1 else f'classes{i}.dex', dex(['SmsManager'])) for i in range(1, count + 1)]
    payload = archive(xml(), extras=files, dex=None)
    if count == 9:
        assert apk.check_apk(payload) == apk.unreadable()
    else:
        parsed, _ = fmt.read_apk(payload)
        assert parsed.dex.files == count and parsed.dex.strings == count
        assert parsed.dex.counts == ({'SmsManager': count} if count else {})
        expected = Level.NO_WARNING_SIGNS if count else Level.CANT_JUDGE
        assert apk.check_apk(payload).level == expected


@pytest.mark.parametrize('at,value', [
    (32, 0), (32, 0xffffffff), (36, 120), (40, 0x78563412), (40, 0),
    (44, 1), (48, 112), (52, 0), (52, 113), (52, 0xffffffff),
    (56, 0xffffffff), (60, 0), (60, 113), (60, 0xffffffff),
    (64, 1), (68, 112), (72, 1), (76, 112), (80, 1), (84, 112),
    (88, 1), (92, 112), (96, 1), (100, 112), (104, 0), (104, 1),
    (104, 0xffffffff), (108, 0), (108, 113), (108, 0xffffffff),
])
def test_inconsistent_header_ranges_are_fixed_failures(at, value):
    payload = changed(dex(['Example']), at, value)
    with pytest.raises(ds.DexUnreadable, match=r'^Could not read this file\.$'):
        scan(payload)
    assert check(payload, deposit_to_play='yes', advance_fee='yes') == apk.unreadable()


@pytest.mark.parametrize('payload', [b'', b'dex', b'cdex001\0' + b'\0' * 120,
    b'\0' * 112, dex(['Example'])[:-1], b'bad\n039\0' + dex()[8:],
    dex(version=b'041'), dex(version=b'036'), dex(version=b'999')])
def test_truncated_unknown_and_container_formats(payload):
    assert check(payload) == apk.unreadable()


@pytest.mark.parametrize('case', ['zero_map', 'many_map', 'truncated_map', 'duplicate_map', 'map_unused',
    'bad_map_size', 'bad_map_offset', 'map_count_mismatch', 'ids_into_header', 'ids_into_map',
    'ids_past_end', 'string_crosses_map', 'missing_map_header', 'missing_map_self'])
def test_map_and_string_data_ranges(case):
    payload = bytearray(dex(['Example']))
    map_off = struct.unpack_from('<I', payload, 52)[0]
    data_off = struct.unpack_from('<I', payload, 108)[0]
    if case == 'zero_map': struct.pack_into('<I', payload, map_off, 0)
    elif case == 'many_map': struct.pack_into('<I', payload, map_off, 129)
    elif case == 'truncated_map': struct.pack_into('<I', payload, map_off, 5)
    elif case == 'duplicate_map': struct.pack_into('<H', payload, map_off + 16, 0)
    elif case == 'map_unused': struct.pack_into('<H', payload, map_off + 6, 1)
    elif case == 'bad_map_size': struct.pack_into('<I', payload, map_off + 8, 2)
    elif case == 'bad_map_offset': struct.pack_into('<I', payload, map_off + 12, 1)
    elif case == 'map_count_mismatch': struct.pack_into('<I', payload, map_off + 32, 2)
    elif case == 'ids_into_header': struct.pack_into('<I', payload, 112, 5)
    elif case == 'ids_into_map': struct.pack_into('<I', payload, 112, map_off)
    elif case == 'ids_past_end': struct.pack_into('<I', payload, 112, len(payload))
    elif case == 'string_crosses_map': payload[data_off + 8:map_off] = b'X' * (map_off - data_off - 8)
    elif case == 'missing_map_header': struct.pack_into('<H', payload, map_off + 4, 0x2001)
    elif case == 'missing_map_self': struct.pack_into('<H', payload, map_off + 40, 0x2001)
    assert check(bytes(payload)) == apk.unreadable()


@pytest.mark.parametrize('raw', [
    b'\x01\xc0\x81\0', b'\x01\xc1\x81\0', b'\x01\xc2\0', b'\x01\x80\0',
    b'\x01\xe0\x80\x81\0', b'\x01\xe2\x28\xa1\0', b'\x02\xf0\x9f\x98\x80\0',
    b'\x02A\0', b'\x00A\0', b'\x80\x80\x80\x80\x10\0', b'\x80\x80\x80\x80\x80\0',
])
def test_bad_mutf8_uleb_and_declared_unit_counts(raw):
    payload = dex(raw=[raw])
    assert check(payload) == apk.unreadable()


@pytest.mark.parametrize('length,truncated', [(4095, False), (4096, False), (4097, True), (100_000, True)])
def test_long_strings_truncate_without_failing(length, truncated):
    result = scan(dex(['a' * length]))
    assert result.strings == 1 and result.truncated == int(truncated) and result.counts == {}
    assert check(dex(['a' * length])).level == Level.NO_WARNING_SIGNS


@pytest.mark.parametrize('middle', ['é', '\0', '😀', '\ud800'])
def test_mutf8_sequences_cross_retained_prefix_boundary(middle):
    raw = mutf('a' * 4095 + middle + 'SmsManager')
    prefix, truncated = ds._string(raw, 0, len(raw), ds.Budget())
    assert prefix == 'a' * 4095 and truncated
    assert scan(dex(['a' * 4095 + middle + 'SmsManager'])).counts == {}


def test_truncated_suffix_is_still_validated():
    payload = dex(raw=[uleb(5001) + b'a' * 5000 + b'\xff\0'])
    assert check(payload) == apk.unreadable()
    result = scan(dex(['SmsManager ' + 'a' * 5000 + ' DexClassLoader']))
    assert result.truncated == 1 and result.counts == {'SmsManager': 1}


def test_shared_string_count_budget(monkeypatch):
    monkeypatch.setattr(ds, 'MAX_STRINGS', 3)
    payload = archive(xml(), extras=[('classes.dex', dex(['a', 'b'])), ('classes2.dex', dex(['c', 'd']))])
    assert apk.check_apk(payload) == apk.unreadable()
    monkeypatch.setattr(ds, 'MAX_STRINGS', 4)
    parsed, _ = fmt.read_apk(payload)
    assert parsed.dex.strings == 4


def test_shared_work_counts_repeated_offsets_and_each_file(monkeypatch):
    payload = bytearray(dex(['SmsManager', 'SmsManager']))
    struct.pack_into('<I', payload, 116, struct.unpack_from('<I', payload, 112)[0])
    monkeypatch.setattr(ds, 'MAX_STRING_WORK', 24)
    assert scan(bytes(payload)).counts == {'SmsManager': 2}
    monkeypatch.setattr(ds, 'MAX_STRING_WORK', 23)
    assert check(bytes(payload)) == apk.unreadable()
    files = archive(xml(), extras=[('classes.dex', dex(['SmsManager'])), ('classes2.dex', dex(['SmsManager']))])
    assert apk.check_apk(files) == apk.unreadable()


def test_byte_budgets_exact_and_aggregate(monkeypatch):
    payload = dex(['Example'])
    monkeypatch.setattr(ds, 'MAX_FILE_BYTES', len(payload))
    assert check(payload).level == Level.NO_WARNING_SIGNS
    monkeypatch.setattr(ds, 'MAX_FILE_BYTES', len(payload) - 1)
    assert check(payload) == apk.unreadable()
    monkeypatch.setattr(ds, 'MAX_FILE_BYTES', len(payload))
    files = archive(xml(), extras=[('classes.dex', payload), ('classes2.dex', payload)])
    monkeypatch.setattr(ds, 'MAX_TOTAL_BYTES', 2 * len(payload))
    assert fmt.read_apk(files)[0].dex.files == 2
    monkeypatch.setattr(ds, 'MAX_TOTAL_BYTES', 2 * len(payload) - 1)
    assert apk.check_apk(files) == apk.unreadable()


def local_member(value, *, suffix=b'', compressed=True):
    encoder = zlib.compressobj(wbits=-15)
    encoded = encoder.compress(value) + encoder.flush() if compressed else value
    encoded += suffix
    crc = zlib.crc32(value)
    name = b'classes.dex'
    header = struct.pack('<I5H3I2H', 0x04034b50, 20, 0, 8 if compressed else 0, 0, 0,
                         crc, len(encoded), len(value), len(name), 0)
    raw = header + name + encoded
    info = SimpleNamespace(header_offset=0, file_size=len(value), compress_size=len(encoded), CRC=crc,
                           filename='classes.dex', flag_bits=0, compress_type=8 if compressed else 0)
    return raw, info


@pytest.mark.parametrize('compressed', [False, True])
def test_live_stream_limit_does_not_trust_declared_size(compressed, monkeypatch):
    raw, info = local_member(b'A' * 500, compressed=compressed)
    # Both local header and directory lie, with the CRC of the claimed prefix.
    info.file_size = 50; info.CRC = zlib.crc32(b'A' * 50)
    raw = changed(changed(raw, 14, info.CRC), 22, 50)
    monkeypatch.setattr(ds, 'MAX_FILE_BYTES', 100)
    budget = ds.Budget()
    with pytest.raises(ds.DexUnreadable):
        ds.read_member(raw, info, len(raw), budget)
    assert budget.bytes_read <= 100


@pytest.mark.parametrize('case', ['truncated_deflate', 'trailing_deflate', 'bad_crc', 'bad_name', 'local_size',
    'local_flags', 'compressed_extent', 'header_offset', 'bad_signature', 'unsupported_compression'])
def test_local_header_crc_and_deflate_consistency(case):
    raw, info = local_member(dex(['Example']), suffix=b'x' if case == 'trailing_deflate' else b'')
    if case == 'truncated_deflate':
        raw = raw[:-2]; info.compress_size -= 2; raw = changed(raw, 18, info.compress_size)
    elif case == 'bad_crc':
        info.CRC ^= 1; raw = changed(raw, 14, info.CRC)
    elif case == 'bad_name': raw = raw[:30] + b'x' + raw[31:]
    elif case == 'local_size': raw = changed(raw, 22, 0)
    elif case == 'local_flags': info.flag_bits = 8
    elif case == 'compressed_extent': info.compress_size += 100
    elif case == 'header_offset': info.header_offset = -1
    elif case == 'bad_signature': raw = b'X' + raw[1:]
    elif case == 'unsupported_compression': info.compress_type = 99
    with pytest.raises(ds.DexUnreadable, match=r'^Could not read this file\.$'):
        ds.read_member(raw, info, len(raw), ds.Budget())


def test_zip_directory_lie_becomes_fixed_http_report():
    payload = archive(xml(), extras=[('classes.dex', dex(['SmsManager']))], compression=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        info = z.getinfo('classes.dex')
    raw = bytearray(payload)
    prefix_size = 50
    struct.pack_into('<I', raw, info.header_offset + 22, prefix_size)
    central = raw.find(b'PK\x01\x02')
    while raw[central+46:central+46+11] != b'classes.dex':
        n, extra, comment = struct.unpack_from('<HHH', raw, central + 28)
        central += 46 + n + extra + comment
    struct.pack_into('<I', raw, central + 24, prefix_size)
    response = TestClient(api.app).post('/api/check?kind=apk', files={'apk': ('synthetic.apk', bytes(raw))})
    assert response.status_code == 200 and Report.model_validate(response.json()) == apk.unreadable()


def test_hits_are_bounded_canonical_and_never_raw_secrets(caplog):
    private = 'PRIVATE_TOKEN_1234567890 abc@example.invalid person@upi'
    payload = dex(['https://api.telegram.org/bot' + private, 'SmsManager SmsManager ' + private,
                   'SmsManager', 'super result', 'su', 'Runtime.exec'])
    hits = scan(payload)
    assert hits.counts['SmsManager'] == 2 and hits.counts['api.telegram.org/bot'] == 1
    assert hits.counts['su'] == 1 and len(hits.examples) <= 3
    assert set(hits.counts) <= ds.HIT_KEYS
    assert private not in repr(hits) and 'PRIVATE_TOKEN' not in repr(hits.examples)
    response = TestClient(api.app).post('/api/check?kind=apk', files={'apk': ('synthetic.apk', archive(xml(), extras=[('classes.dex', payload)]))})
    assert response.status_code == 200 and response.json()['level'] == 'suspicious'
    for marker in ('PRIVATE_TOKEN', '1234567890', 'person@upi', 'abc@example.invalid', 'api.telegram.org'):
        assert marker not in response.text + caplog.text


def test_long_pattern_like_inputs_and_many_entries_are_bounded():
    values = ['a' * 128_000 + 'api.telegram.org/bot', '((((a+)+)+)+)' * 200] + [f'Ordinary{i}' for i in range(1000)]
    result = scan(dex(values))
    assert result.strings == 1002 and result.truncated == 1 and result.counts == {}


def test_string_ids_need_not_follow_physical_data_order():
    payload = bytearray(dex(['SmsManager', 'DexClassLoader']))
    first, second = struct.unpack_from('<II', payload, 112)
    struct.pack_into('<II', payload, 112, second, first)
    result = scan(bytes(payload))
    assert result.counts == {'SmsManager': 1, 'DexClassLoader': 1}


def test_empty_table_and_live_aggregate_limit(monkeypatch):
    assert scan(dex()).strings == 0 and check(dex()).level == Level.NO_WARNING_SIGNS
    monkeypatch.setattr(ds, 'MAX_TOTAL_BYTES', 200)
    raw, info = local_member(b'A' * 100)
    budget = ds.Budget()
    assert len(ds.read_member(raw, info, len(raw), budget)) == 100
    raw, info = local_member(b'B' * 150)
    info.file_size = 50
    raw = changed(raw, 22, 50)
    with pytest.raises(ds.DexUnreadable):
        ds.read_member(raw, info, len(raw), budget)
    assert 200 < budget.bytes_read <= 201


def test_data_descriptor_header_and_runtime_size_check():
    raw, info = local_member(dex(['Example']))
    info.flag_bits = 8
    raw = bytearray(raw)
    struct.pack_into('<H', raw, 6, 8)
    struct.pack_into('<III', raw, 14, 0, 0, 0)
    assert bytes(ds.read_member(raw, info, len(raw), ds.Budget())) == dex(['Example'])


@pytest.mark.parametrize('flag', [1, 32, 64, 8192])
def test_encryption_patching_and_masked_header_flags_are_unsupported(flag):
    raw, info = local_member(dex(['Example']))
    raw = bytearray(raw)
    struct.pack_into('<H', raw, 6, flag)
    info.flag_bits = flag
    with pytest.raises(ds.DexUnreadable):
        ds.read_member(raw, info, len(raw), ds.Budget())


@pytest.mark.parametrize('length', [65535, 65536, 65537, 131072, 1048576])
@pytest.mark.parametrize('compressed', [False, True])
def test_inflater_output_boundaries_reach_end_of_stream(length, compressed):
    value = b'A' * length
    raw, info = local_member(value, compressed=compressed)
    budget = ds.Budget()
    assert ds.read_member(raw, info, len(raw), budget) == value
    assert budget.bytes_read == length


def test_many_claimed_strings_abort_before_reading_items(monkeypatch):
    monkeypatch.setattr(ds, 'MAX_STRINGS', 1)
    def forbidden(*args, **kwargs): raise AssertionError('String contents were read')
    monkeypatch.setattr(ds, '_string', forbidden)
    assert check(dex(['a', 'b'])) == apk.unreadable()


def test_no_network_disk_writes_execution_or_extra_archive_reads(monkeypatch):
    payload = archive(xml(), extras=[('classes.dex', dex(['SmsManager'])), ('classes2.dex', dex(['DexClassLoader'])),
        ('assets/private.bin', b'not read'), ('nested/classes.dex', b'not read'), ('../../payload.py', b'not run')])
    def forbidden(*args, **kwargs): raise AssertionError('Forbidden I/O')
    for name in ('extract', 'extractall'):
        monkeypatch.setattr(zipfile.ZipFile, name, forbidden)
    for name in ('run', 'Popen', 'call', 'check_call', 'check_output'):
        monkeypatch.setattr(subprocess, name, forbidden)
    monkeypatch.setattr(os, 'system', forbidden)
    for name in ('mkstemp', 'mkdtemp', 'TemporaryFile', 'NamedTemporaryFile', 'SpooledTemporaryFile'):
        monkeypatch.setattr(tempfile, name, forbidden)
    original_os_open = os.open
    def os_open(path, flags, *args, **kwargs):
        assert not flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
        return original_os_open(path, flags, *args, **kwargs)
    monkeypatch.setattr(os, 'open', os_open)
    def guard(original):
        def opened(path, mode='r', *args, **kwargs):
            assert not any(c in mode for c in 'wax+')
            return original(path, mode, *args, **kwargs)
        return opened
    monkeypatch.setattr(builtins, 'open', guard(builtins.open))
    monkeypatch.setattr(io, 'open', guard(io.open))
    original_member = ds.read_member; read_names = []
    def member(data, info, directory, budget, **limits):
        read_names.append(info.filename)
        return original_member(data, info, directory, budget, **limits)
    monkeypatch.setattr(ds, 'read_member', member)
    original_zip = zipfile.ZipFile.open
    def zip_open(self, info, *args, **kwargs):
        assert info.filename == 'AndroidManifest.xml'
        return original_zip(self, info, *args, **kwargs)
    monkeypatch.setattr(zipfile.ZipFile, 'open', zip_open)
    with network_gate() as attempts:
        response = TestClient(api.app).post('/api/check?kind=apk', files={'apk': ('synthetic.apk', payload),
            'metadata': (None, json.dumps({'deposit_to_play': 'yes'}), 'application/json')})
    assert response.status_code == 200 and response.json()['level'] == 'likely_scam'
    assert attempts == [] and read_names == ['classes.dex', 'classes2.dex', 'AndroidManifest.xml', '../../payload.py']
