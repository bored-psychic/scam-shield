"""Static attribution of synthetic DEX references and bounded reader failures."""
import hashlib
import json
import re
from urllib.parse import urlsplit

import pytest

from dex_helpers import code_dex, uleb
from shield.apps import apk, dex_opcodes, dex_structure as ds
from shield.contracts import Effect, Level
from test_apk import archive, local_lists  # noqa: F401
from test_apk_l1a import xml

SDK = 'Lcom/google/android/gms/example/Helper;'
APP = 'Lcom/example/app/Main;'
OBFUSCATED = 'La/b/c;'
LOADER = 'DexClassLoader'
LOADER_API = ('Ldalvik/system/DexClassLoader;', '<init>')
LOADER_STRING = (0x1a, LOADER)
GMS = 'Google Play services'
SUFFIX = ' (in a known library)'


def analyse(*members, label='Example Client', permissions=(), **answers):
    names = ['classes.dex', *(f'classes{i}.dex' for i in range(2, len(members) + 1))]
    manifest = xml(app={'label': label}, permissions=permissions)
    return apk.analyse_apk(archive(manifest, extras=list(zip(names, members))), **answers)


def loaders(classes, **options):
    return code_dex(classes, strings=(LOADER,), **options)


def finding(result, group='dex_loading'):
    return next(record for record in result.records if record.id == 'apps.' + group)


def structure_coverage(result):
    return next(row for row in result.coverage if row.part == 'dex_structure')


def assert_sites(record, app, sdk, libraries):
    counts = dict(record.counts)
    assert (counts['app_sites'], counts['sdk_sites'], counts['sdk_libraries']) == (app, sdk, libraries)


def test_sdk_loader_is_noted_with_library_in_report(local_lists):
    result = analyse(loaders({SDK: [[LOADER_STRING]]}))
    record = finding(result)
    assert (record.scope, record.tier, record.effect) == ('sdk_code', 'info', Effect.NEUTRAL)
    assert_sites(record, 0, 1, 1)
    assert result.report.schema_version == '6'
    assert result.report.level == Level.NO_WARNING_SIGNS
    assert 'dropper_loader' not in result.categories
    shown = next(e for e in result.report.evidence if e.id == record.id)
    assert shown.title == 'The code strings suggest loading code or native libraries later.' + SUFFIX
    assert shown.detail.endswith(
        f'These clues occur only in {GMS}, a widely used library; they are weaker evidence about this app.')
    fact = next(f for f in result.report.details.facts if f.key == 'dex_loading')
    assert (fact.value, fact.effect) == (shown.title + ' ' + shown.detail, Effect.NEUTRAL)


def test_mixed_sites_are_app_code_across_dex_members(local_lists):
    result = analyse(loaders({SDK: [[LOADER_STRING]]}), loaders({APP: [[LOADER_STRING]]}))
    record = finding(result)
    assert (record.scope, record.tier) == ('app_code', 'suspicious')
    assert_sites(record, 1, 1, 1)
    assert result.report.level == Level.SUSPICIOUS
    assert 'dropper_loader' in result.categories
    assert not record.title.endswith(SUFFIX)
    assert GMS not in record.detail


def test_library_names_are_distinct_and_ordered(local_lists):
    ads = 'Lcom/google/android/gms/ads/Helper;'
    result = analyse(loaders({SDK: [[LOADER_STRING, LOADER_STRING]], ads: [[LOADER_STRING]]}))
    record = finding(result)
    assert (record.scope, record.tier) == ('sdk_code', 'info')
    assert_sites(record, 0, 3, 2)
    assert 'only in Google Mobile Ads, Google Play services,' in record.detail


def test_own_method_reference_in_obfuscated_class(local_lists):
    result = analyse(code_dex({OBFUSCATED: [[(0x71, LOADER_API)]]}, external=(LOADER_API,)))
    record = finding(result)
    assert (record.scope, record.tier) == ('app_code', 'suspicious')
    assert_sites(record, 1, 0, 0)
    assert dict(record.counts)['method_refs'] == 1


def test_string_and_method_ids_without_users_are_unreferenced(local_lists):
    result = analyse(loaders({SDK: [[0x0e]]}, external=(LOADER_API,)))
    record = finding(result)
    assert (record.scope, record.tier) == ('unreferenced', 'suspicious')
    assert_sites(record, 0, 0, 0)
    assert dict(record.counts)['method_refs'] == 1


@pytest.mark.parametrize('opcode', [0x6e, 0x6f, 0x70, 0x71, 0x72, 0x74, 0x75, 0x76, 0x77, 0x78, 0xfa, 0xfb])
def test_invoke_formats_ignore_nonframework_ids(local_lists, opcode):
    other = ('Lexample/Utility;', 'ordinaryMethod')
    result = analyse(code_dex({APP: [[(opcode, LOADER_API), (opcode, other)]]},
                              external=(LOADER_API, other), fields=True))
    assert structure_coverage(result).status == 'complete'
    assert_sites(finding(result), 1, 0, 0)


@pytest.mark.parametrize('opcode', [0x1a, 0x1b])
def test_const_string_formats(local_lists, opcode):
    result = analyse(code_dex({APP: [[(opcode, LOADER), (opcode, 'ordinary')]]}, strings=(LOADER, 'ordinary')))
    assert structure_coverage(result).status == 'complete'
    assert_sites(finding(result), 1, 0, 0)


def test_jumbo_uses_high_index_bits(local_lists):
    fillers = tuple(f'A{i:05}' for i in range(65_536))
    raw = code_dex({APP: [[(0x1b, LOADER)]]}, strings=(*fillers, LOADER))
    assert_sites(finding(analyse(raw)), 1, 0, 0)


def test_invoke_custom_only_counts_call_sites(local_lists):
    result = analyse(loaders({SDK: [[0xfc, 0, 0, 0xfd, 0, 0]]}, external=(LOADER_API,), custom=True))
    assert structure_coverage(result).status == 'complete'
    assert result.dex_structure.custom_invokes == 2
    assert finding(result).scope == 'unreferenced'
    assert_sites(finding(result), 0, 0, 0)


@pytest.mark.parametrize('payload', [
    (0x0100, 1, 0x71, 0, 0, 0),
    (0x0200, 1, 0x71, 0, 0, 0),
    (0x0300, 1, 5, 0, 0x71, 0, 0),
])
def test_payload_data_is_skipped_without_attribution(local_lists, payload):
    raw = code_dex({APP: [[*payload, LOADER_STRING]]}, strings=(LOADER,), external=(LOADER_API,))
    result = analyse(raw)
    assert structure_coverage(result).status == 'complete'
    assert_sites(finding(result), 1, 0, 0)


@pytest.mark.parametrize('bad,reason', [
    ([0x3e], 'unsupported_opcode'),
    ([0x1a], 'malformed'),
    ([0x0300, 8, 0xffff, 0xffff], 'malformed'),
    ([0x71, 0xffff, 0], 'malformed'),
    ([0x1b, 0xffff, 0xffff], 'malformed'),
])
def test_bad_instruction_stops_one_method_only(local_lists, bad, reason):
    raw = loaders({SDK: [bad, [LOADER_STRING]]})
    result = analyse(raw)
    row = structure_coverage(result)
    assert (row.status, row.reason) == ('partial', reason)
    assert (finding(result).scope, finding(result).tier) == ('unknown', 'suspicious')
    assert_sites(finding(result), 0, 1, 1)
    assert result.report.level == Level.SUSPICIOUS
    assert SUFFIX not in finding(result).title


def test_new_opcodes_are_rejected_in_older_dex(local_lists):
    result = analyse(loaders({SDK: [[(0xfa, LOADER_API)]]}, external=(LOADER_API,), version=b'037'))
    assert structure_coverage(result).reason == 'unsupported_opcode'
    assert finding(result).scope == 'unknown'


def test_bad_code_offset_keeps_following_method(local_lists):
    result = analyse(loaders({SDK: [[0x0e], [LOADER_STRING]]}, code_offsets={(SDK, 0): 0xfffffffc}))
    assert structure_coverage(result).reason == 'malformed'
    assert (finding(result).scope, result.report.level) == ('unknown', Level.SUSPICIOUS)
    assert_sites(finding(result), 0, 1, 1)


@pytest.mark.parametrize('bad,reason', [
    (b'\x80' * 5, 'malformed'),
    (b'\0\0' + uleb(262_145) + b'\0', 'budget'),
])
def test_bad_class_data_returns_the_rest_of_the_report(local_lists, bad, reason):
    result = analyse(loaders({APP: [[LOADER_STRING]], SDK: [[]]}, class_data={SDK: bad}))
    row = structure_coverage(result)
    assert (row.status, row.reason) == ('partial', reason)
    assert_sites(finding(result), 1, 0, 0)
    assert (finding(result).scope, result.report.level) == ('unknown', Level.SUSPICIOUS)


@pytest.mark.parametrize('limit', ['MAX_WALK_UNITS', 'MAX_METHOD_UNITS', 'MAX_REFERENCE_SITES', 'MAX_CODE_CLASSES'])
def test_limits_stop_walk_and_preserve_counts(local_lists, monkeypatch, limit):
    if limit == 'MAX_WALK_UNITS':
        members, cap = (loaders({SDK: [[LOADER_STRING]]}), loaders({APP: [[LOADER_STRING]]})), 2
    elif limit == 'MAX_METHOD_UNITS':
        members, cap = (loaders({SDK: [[LOADER_STRING], [LOADER_STRING, 0x0e]]}),), 2
    elif limit == 'MAX_REFERENCE_SITES':
        members, cap = (loaders({SDK: [[LOADER_STRING, LOADER_STRING]]}),), 1
    else:
        members, cap = (loaders({SDK: [[LOADER_STRING]], 'Lcom/zzz/Main;': [[LOADER_STRING]]}),), 1
    monkeypatch.setattr(ds, limit, cap)
    result = analyse(*members)
    row = structure_coverage(result)
    assert (row.status, row.reason) == ('partial', 'budget')
    assert (finding(result).scope, finding(result).tier) == ('unknown', 'suspicious')
    assert_sites(finding(result), 0, 1, 1)


def test_point_zero_one_second_deadline(local_lists, monkeypatch):
    ticks = iter((100.0, 100.0, 100.0, 100.011))
    monkeypatch.setattr(ds, 'monotonic', lambda: next(ticks))
    monkeypatch.setenv('SHIELD_APK_DEX_WALK_SECONDS', '0.01')
    result = analyse(loaders({SDK: [[LOADER_STRING], [LOADER_STRING]]}))
    row = structure_coverage(result)
    assert (row.status, row.reason) == ('partial', 'deadline')
    assert (finding(result).scope, finding(result).tier) == ('unknown', 'suspicious')
    assert_sites(finding(result), 0, 1, 1)
    assert next(row for row in result.coverage if row.part == 'bundled_text').status == 'complete'


@pytest.mark.parametrize('value', ['', 'invalid', '0', '-1', 'nan', 'inf'])
def test_invalid_deadline_configuration_uses_default(monkeypatch, value):
    monkeypatch.setenv('SHIELD_APK_DEX_WALK_SECONDS', value)
    assert ds.walk_seconds() == 15


def test_namespace_matches_and_longest_intended_prefix(local_lists):
    assert ds.library_of('Lcom/google/firebase/Foo;') == 'Firebase'
    assert ds.library_of('Lcom/google/firebaseX/Foo;') is None
    assert ds.library_of('Lcom/google/android/gms/ads/Foo;') == 'Google Mobile Ads'
    result = analyse(loaders({'Lcom/google/firebaseX/Foo;': [[LOADER_STRING]]}))
    assert finding(result).scope == 'app_code'


def test_sdk_catalogue_rows_and_deliberate_overlaps():
    rows = json.loads(ds.SDK_NAMESPACES.read_text(encoding='utf-8'))
    assert 0 < len(rows) <= 80
    prefixes = {row['prefix'] for row in rows}
    assert len(prefixes) == len(rows)
    for row in rows:
        assert set(row) == {'prefix', 'library', 'vendor', 'kind', 'source'}
        assert re.fullmatch(r'L(?:[a-zA-Z0-9_]+/)+', row['prefix'])
        assert row['kind'] in {'ads', 'analytics', 'payments', 'framework', 'engine', 'networking'}
        assert row['library'].strip() and row['vendor'].strip()
        source = urlsplit(row['source'])
        assert source.scheme == 'https' and source.hostname
    assert {(outer, inner) for outer in prefixes for inner in prefixes
            if outer != inner and inner.startswith(outer)} == {
        ('Lcom/google/android/gms/', 'Lcom/google/android/gms/ads/'),
    }


def test_no_dex_finding_report_matches_expected_bytes(local_lists):
    result = apk.analyse_apk(archive())
    assert all(not record.id.startswith('apps.dex_') for record in result.records)
    # C1-no-warning from Lv3a, with the Lv3d certificate explanation and native library fact. Lv1c added only the coverage facts
    # and the new note: without them the bytes are the pre-Lv1c pin; with them, the Lv1c pin.
    # Lv3b (docs/plans/apk_lv3b_design.md 12.3.1) changed only the note and the coverage fact values, so the pre-Lv1c pin is
    # unchanged and the full pin moved. Lv1c pin, before Lv3b: 529fc992d6ad420b8289d1d3c6fff28e93b6400c8c9d6b0b47c8761f6a667f94
    from test_apk_lv1c import without_lv1c
    assert hashlib.sha256(without_lv1c(result.report).model_dump_json().encode()).hexdigest() == (
        'a378d072cf4123decedc91014a1cad4901afc1d903a741abb69ca6965a8aedea')
    assert hashlib.sha256(result.report.model_dump_json().encode()).hexdigest() == (
        'c902a91db48072819136e0be7e3300ea0339b99e36db769c8b33fb1ff644d0a7')
    from shield.apps.apk_summary import Coverage, brand_coverage_fact
    facts = result.report.details.facts
    assert facts[-1] == brand_coverage_fact(Coverage.NO_REFERENCE)
    before = result.report.model_copy(update={'details': result.report.details.model_copy(update={'facts': facts[:-1]})})
    assert hashlib.sha256(before.model_dump_json().encode()).hexdigest() == (
        '14a00d7d7a51251b8ad21929e407edab308dd4edd40132467ee881705da78388')


@pytest.mark.parametrize('answer', ['loan_access', 'deposit_to_play', 'advance_fee'])
def test_answers_raise_from_the_downgraded_level(local_lists, answer):
    result = analyse(loaders({SDK: [[LOADER_STRING]]}), **{answer: 'yes'})
    assert result.report.level == Level.SUSPICIOUS
    assert finding(result).tier == 'info'
    assert next(r for r in result.records if r.id.endswith('_answer')).tier == 'suspicious'


@pytest.mark.parametrize('label,tier', [('Example Client', 'info'), ('Casino', 'suspicious')])
def test_sdk_webview_at_floor_and_gambling_category(local_lists, label, tier):
    strings = ('WebView', 'loadUrl', 'https://example.invalid')
    result = analyse(code_dex({SDK: [[(0x1a, s) for s in strings]]}, strings=strings),
                     label=label, permissions=('INTERNET',))
    record = finding(result, 'dex_webview')
    assert (record.scope, record.tier) == ('sdk_code', tier)
    assert record.title.endswith(SUFFIX)
    has_gambling_evidence = tier == 'suspicious'
    assert ('gambling_real_money' in result.categories) == has_gambling_evidence
    assert any(r.id == 'apps.gambling_keywords' for r in result.records) == has_gambling_evidence
    assert_sites(record, 0, 3, 1)


def test_opcode_table_has_a_width_or_invalid_for_every_byte():
    assert len(dex_opcodes.WIDTHS) == 256
    assert set(dex_opcodes.WIDTHS) == set(range(6))
    assert {opcode for opcode, width in enumerate(dex_opcodes.WIDTHS)
            if width == dex_opcodes.INVALID} == {
        *range(0x3e, 0x44), 0x73, 0x79, 0x7a, *range(0xe3, 0xfa),
    }
