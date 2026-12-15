"""Lv3a uses only synthetic, in-memory DEX metadata."""
import struct

import pytest

from dex_helpers import dex, id_dex
from shield.apps import apk, dex_structure as ds
from shield.contracts import Level
from test_apk import archive
from test_apk_l1a import xml


def analyse(*members):
    names = ('classes.dex', 'classes2.dex')
    return apk.analyse_apk(archive(xml(), extras=list(zip(names, members))))


def status(result):
    return next(row.status for row in result.coverage if row.part == 'dex_structure')


def test_framework_method_and_namespace_counts():
    result = analyse(id_dex(('loadUrl', 'loadUrlSuffix')), id_dex(owner='Lexample/WebView;'))
    s = result.dex_structure
    assert status(result) == 'complete'
    assert (s.classes, s.methods, s.inside, s.outside) == (4, 3, 2, 2)
    assert s.namespaces == {'com.example': 2, 'org.vendor': 2}
    assert s.references == {('Landroid/webkit/WebView;', 'loadUrl'): [('V', ('Ljava/lang/String;',))]}
    assert s.group_counts == {'dex_webview': 1}


@pytest.mark.parametrize('contacts', [False, True])
def test_contacts_query_requires_descriptor(contacts):
    result = analyse(id_dex(('query',), 'Landroid/content/ContentResolver;', contacts))
    assert result.dex_structure.group_counts['dex_contacts_network'] == int(contacts)


@pytest.mark.parametrize('at', [64, 72, 88, 96])
@pytest.mark.parametrize('damage', ['past_end', 'cap', 'overlap', 'index', 'missing_map'])
def test_invalid_tables(at, damage):
    raw = bytearray(id_dex())
    pos, = struct.unpack_from('<I', raw, at + 4)
    if damage == 'index':
        struct.pack_into('<I', raw, pos, 0xffffffff)
    elif damage == 'missing_map':
        mapoff, = struct.unpack_from('<I', raw, 52)
        kind = (at - 48) // 8
        for off in range(mapoff + 4, len(raw), 12):
            if struct.unpack_from('<H', raw, off)[0] == kind:
                struct.pack_into('<H', raw, off, 0xff)
                break
    elif damage == 'cap':
        struct.pack_into('<I', raw, at, 65537)
    else:
        struct.pack_into('<I', raw, at + 4, len(raw) + 4 if damage == 'past_end' else 112)
    assert status(analyse(bytes(raw))) == 'partial'


@pytest.mark.parametrize('limit', ['MAX_RESOLVED', 'MAX_LIST_TYPES', 'MAX_LISTS'])
def test_work_limits(monkeypatch, limit):
    monkeypatch.setattr(ds, limit, 0)
    assert status(analyse(id_dex())) == 'partial'


def test_shared_resolution_budget(monkeypatch):
    monkeypatch.setattr(ds, 'MAX_RESOLVED', 6)
    result = analyse(id_dex(), id_dex())
    assert status(result) == 'partial'
    assert result.dex_structure.files == 1


@pytest.mark.parametrize('offset,value', [(0, 999999), (4, 65535)])
def test_invalid_type_list(offset, value):
    raw = bytearray(id_dex())
    off, = struct.unpack_from('<I', raw, 108)
    struct.pack_into('<I' if offset == 0 else '<H', raw, off + offset, value)
    assert status(analyse(bytes(raw))) == 'partial'


def test_absent_truncated_and_empty():
    absent = apk.analyse_apk(archive(xml(), dex=None))
    assert status(absent) == 'not_assessed'
    assert absent.report.level == Level.CANT_JUDGE
    assert status(analyse(id_dex()[:-1])) == 'partial'
    assert status(analyse(dex())) == 'complete'


def test_structure_is_verdict_neutral(monkeypatch):
    raw = id_dex(('exec',), 'Ljava/lang/Runtime;')
    result = analyse(raw)
    record = next(r for r in result.records if r.id == 'apps.dex_shell')
    assert record.scope == 'unreferenced'
    assert dict(record.counts) == {'app_sites': 0, 'method_refs': 1, 'sdk_libraries': 0,
                                   'sdk_sites': 0, 'string_hits': 2}
    monkeypatch.setattr(ds, 'MAX_RESOLVED', 0)
    limited = analyse(raw)
    assert status(limited) == 'partial'
    assert next(r for r in limited.records if r.id == 'apps.dex_shell').scope == 'unknown'
    # Lv1c (owner-approved copy): the Report now states the walk's coverage and the DEX-only category basis, so exactly those
    # two facts differ; with the Lv1c facts removed the Reports stay byte-identical (verdict, reasons, evidence, other facts).
    from test_apk_lv1c import without_lv1c
    from shield.apps import apk_summary
    assert without_lv1c(limited.report).model_dump_json() == without_lv1c(result.report).model_dump_json()
    assert (limited.report.level, limited.report.reasons, limited.report.evidence) == (
        result.report.level, result.report.reasons, result.report.evidence)
    changed = {a.key: (a.value, b.value) for a, b in zip(result.report.details.facts, limited.report.details.facts)
               if a != b}
    assert [f.key for f in result.report.details.facts] == [f.key for f in limited.report.details.facts]
    assert changed == {
        'category_device_control': (apk_summary.CAT_W_UNREF, apk_summary.CAT_W_UNK),
        'coverage_dex_structure': (apk_summary.COV_DXT_C, apk_summary.COV_DXT_P.format(reason='a size limit was reached')),
    }


def test_overloads_and_sibling_failure():
    raw = id_dex(overload=True)
    result = analyse(raw, b'bad')
    assert status(result) == 'partial'
    assert result.dex_structure.classes == 2 and result.dex_structure.methods == 2
    assert result.dex_structure.references == {
        ('Landroid/webkit/WebView;', 'loadUrl'): [('V', ('Ljava/lang/String;',)), ('V', ())]}
    assert result.dex_structure.group_counts == {'dex_webview': 2}
    assert result.report == apk.unreadable()


@pytest.mark.parametrize('what', ['invalid_descriptor', 'truncated_descriptor', 'wrong_params_offset',
                                  'invalid_return', 'invalid_method_name'])
def test_invalid_metadata(what):
    if what in ('invalid_descriptor', 'truncated_descriptor'):
        owner = 'NotAType' if what == 'invalid_descriptor' else 'L' + 'a' * 4096 + ';'
        raw = id_dex(owner=owner)
    else:
        raw = bytearray(id_dex())
        proto, = struct.unpack_from('<I', raw, 76)
        method, = struct.unpack_from('<I', raw, 92)
        at = {'wrong_params_offset': proto + 8, 'invalid_return': proto + 4,
              'invalid_method_name': method + 4}[what]
        struct.pack_into('<I', raw, at, 0xffffffff)
    assert status(analyse(bytes(raw))) == 'partial'


def test_exact_table_cap(monkeypatch):
    raw = id_dex(tuple('abcde'))
    monkeypatch.setattr(ds, 'MAX_IDS', 5)
    assert status(analyse(raw)) == 'complete'
    monkeypatch.setattr(ds, 'MAX_IDS', 4)
    assert status(analyse(raw)) == 'partial'
