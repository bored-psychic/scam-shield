"""Lv1b: threat categories, evidence records and coverage for the APK file check (docs/plans/apk_lv1b_design.md).

Synthetic fixtures only; no APK file, no network, nothing written. Not to be confused with test_apk_l1b.py (the 8 Nov slice).
"""
import ast
import dataclasses
import json
import struct
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from dex_helpers import dex
from test_apk import archive, certificate_block, ids, local_lists, manifest   # local_lists: autouse fixture
from test_apk_l1a import REF, TRUE, component, intent, launcher, service, xml   # noqa: F401
from test_gambling_content import many_members, resources
from shield import contracts
from shield.api import main as api
from shield.apps import apk, apk_format, behaviour_signals, engine, evidence, manifest_signals, threat_labels
from shield.apps.context import Answers
from shield.contracts import Effect, Evidence, Level

SRC = Path(apk.__file__).resolve().parent


def rdata(extra=(), strings=(), label='Example', package='com.example.client'):
    """test_gambling_content.result(), but returning the archive bytes."""
    return archive(xml(app={'label': label}, package=package), extras=[('classes.dex', dex(strings)), *extra])


CORPUS = [
    ('C1-no-warning', archive(), {}),
    ('C2-suspicious', archive(manifest(permissions=('READ_SMS',))), {}),
    ('C3-likely', archive(manifest(package='org.example.loan', permissions=('READ_CONTACTS', 'READ_SMS', 'CAMERA'))),
     {'loan_access': 'yes'}),
    ('C4-unreadable', b'synthetic unreadable input', {'loan_access': 'yes'}),
    ('C5-gambling', archive(manifest(label='Synthetic Casino', permissions=('INTERNET',)), extras=[
        ('classes.dex', dex(['WebView', 'loadUrl', 'https://example.invalid'], classes=1))]), {}),
    ('C6-hidden', archive(manifest(permissions=('READ_SMS', 'SYSTEM_ALERT_WINDOW'),
                                   components=(('service', 'BIND_ACCESSIBILITY_SERVICE'),))), {}),
    ('C7-packed', archive(extras=[('lib/arm64-v8a/libjiagu.so', b'synthetic directory clue only')]), {}),
    ('C8-code', archive(manifest(permissions=('READ_SMS',)), extras=[
        ('classes.dex', dex(['https://api.telegram.org/botSYNTHETIC_ONLY']))]), {}),
    ('C9-answers', archive(manifest(permissions=('READ_SMS',))),
     {'answers': Answers(delivery_source='whatsapp', context='kyc', file_name='invite.apk',
                         deposit_to_play='yes', advance_fee='yes')}),
    ('C10-unknown-source', archive(), {'answers': Answers(delivery_source='unknown', context='unknown')}),
    ('C11-v1-signature', archive(extras=[('META-INF/CERT.RSA', certificate_block()[0])]), {}),
    ('C12-bad-signature', archive(extras=[('META-INF/CERT.RSA', b'invalid')]), {}),
    ('C13-json-clue', rdata(extra=[('assets/a.json', b'casino minimum deposit')]), {}),
    ('C14-resource-clue', rdata(extra=[('resources.arsc', resources())], label=(1, 0x7f010000)), {}),
    ('C15-bad-table', rdata(extra=[('resources.arsc', b'bad'), ('assets/game.txt', b'place bet minimum deposit')]), {}),
    ('C16-bad-utf8', rdata(extra=[('assets/a.txt', b'a' * 4096 + b'\xff\xff')]), {}),
    ('C17-truncated-dex', archive(extras=[('classes.dex', dex(['a' * 5000]))]), {}),
    ('C18-unresolved-label', rdata(label=(1, 0x7f010000)), {}),
    ('C19-sdk-resource', archive(xml(sdk=REF)), {}),
    ('C20-packed-play', archive(extras=[('lib/arm64-v8a/libjiagu.so', b'x')]),
     {'answers': Answers(delivery_source='play_store', context='other')}),
]
CASE = {name: (data, kw) for name, data, kw in CORPUS}
IDS_OF_CASES = [name for name, _, _ in CORPUS]
corpus = pytest.mark.parametrize('name', IDS_OF_CASES)
READABLE = [n for n in IDS_OF_CASES if n != 'C4-unreadable']   # C4 is the only corpus case the parser refuses
readable_corpus = pytest.mark.parametrize('name', READABLE)


def run(name):
    data, kw = CASE[name]
    return apk.analyse_apk(data, **kw)


def rows(res):
    return {r.part: r for r in res.coverage}


def readable(res):
    return not (len(res.records) == 1 and res.records[0].id == 'apps.apk_unreadable')


def content_of(data):
    return apk_format.read_apk(data)[0].gambling_content


def manifest_of(data):
    return apk_format.read_apk(data)[0]


# ---- categories and mapping -------------------------------------------------------------------------------------

def test_category_list_is_the_approved_table():                                                      # L1
    expected = [
        ('loan_predatory', 'Predatory loan app signs', 'Loan app that is unlisted, asks for invasive access, or asks for fees first'),
        ('gambling_real_money', 'Real-money gambling signs', 'Betting, satta, colour prediction or real-money rummy, with deposit or withdrawal'),
        ('phishing_impersonation', 'Impersonation signs', "Copies a known app's name or identity"),
        ('sms_otp_theft', 'SMS or OTP interception signs', 'Reads, intercepts or forwards SMS or notifications'),
        ('spyware_data_theft', 'Personal-data collection signs', 'Collects contacts, call logs or media and has an outbound channel'),
        ('banking_overlay', 'Screen-control signs', 'Accessibility or overlay abuse that can read or cover other apps'),
        ('dropper_loader', 'Hidden-installer signs', 'Loads or installs code after installation'),
        ('device_control', 'Device-control signs', 'Hides itself, persists, administers the device, or uses root or a shell'),
        ('adware_riskware', 'Adware or riskware (model only)', 'Dataset category only; no runtime rule'),
        ('code_not_visible', 'Code could not be inspected', 'Protected or opaque code'),
    ]
    assert [(c.id, c.name, c.definition) for c in threat_labels.CATEGORIES] == expected
    assert all(c.stage == 'indicator' for c in threat_labels.CATEGORIES)
    assert threat_labels.IDS == tuple(i for i, _, _ in expected)
    assert threat_labels.names() == tuple((i, n) for i, n, _ in expected)
    assert threat_labels.name_of('sms_otp_theft') == 'SMS or OTP interception signs'
    with pytest.raises(KeyError):
        threat_labels.name_of('not_a_category')


def _literals():
    out = set()

    def first_constant(call):
        if call.args and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str):
            out.add('apps.' + call.args[0].value)

    apk_tree = ast.parse((SRC / 'apk.py').read_text())
    non_constant = []
    for node in ast.walk(apk_tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'signal':
            if node.args and isinstance(node.args[0], ast.Constant):
                first_constant(node)
            else:
                non_constant.append(node.args[0])
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'direct'
                and isinstance(node.func.value, ast.Name) and node.func.value.id == 'evidence'):
            first_constant(node)

    def loop_constants(tree):
        for node in ast.walk(tree):
            if (isinstance(node, ast.For) and isinstance(node.target, ast.Tuple) and isinstance(node.iter, ast.Tuple)
                    and all(isinstance(e, ast.Tuple) for e in node.iter.elts)):
                names = [e.id if isinstance(e, ast.Name) else None for e in node.target.elts]
                if 'key' in names:
                    position = names.index('key')
                    for row in node.iter.elts:
                        if isinstance(row.elts[position], ast.Constant):
                            out.add('apps.' + row.elts[position].value)

    loop_constants(apk_tree)
    combiner_tree = ast.parse((SRC / 'apk_assessment.py').read_text())
    for node in ast.walk(combiner_tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name) and node.func.value.id == 'evidence'
                and node.func.attr in {'direct', 'from_signal'}):
            first_constant(node)

    def calls_in(tree, function_names, callee):
        for fn in ast.walk(tree):
            if isinstance(fn, ast.FunctionDef) and fn.name in function_names:
                for node in ast.walk(fn):
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == callee:
                        first_constant(node)

    for name in ('manifest_signals.py', 'behaviour_signals.py'):
        calls_in(ast.parse((SRC / name).read_text()), {'findings'}, 'item')
    engine_tree = ast.parse((SRC / 'engine.py').read_text())
    calls_in(engine_tree, {'questionnaire', 'payment_answers', 'context_evidence',
                           'unknown_source_evidence', 'loan_access_evidence'}, '_evidence')
    for fn in ast.walk(engine_tree):
        if isinstance(fn, ast.FunctionDef) and fn.name == 'payment_answers':
            loop_constants(fn)
    evidence_calls = [n for n in ast.walk(apk_tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'Evidence']
    return out, non_constant, evidence_calls


def test_mapping_covers_exactly_the_emitted_literals():                                             # L2
    collected, non_constant, evidence_calls = _literals()
    assert 'apps.answers_only' in collected
    assert collected - {'apps.answers_only'} == set(threat_labels.MAPPING) == set(evidence.ID_SOURCES)
    # The three loops that pass a variable id: manifest findings, permission table, behaviour findings.
    assert len(non_constant) == 3 and all(isinstance(n, ast.Name) and n.id == 'key' for n in non_constant)
    assert evidence_calls == []


def test_mapping_values():                                                                          # L3
    by_category = {
        'loan_predatory': {'loan_profile', 'rbi_unlisted', 'dex_contacts_network', 'loan_answer', 'advance_fee_answer', 'loan_disguised'},
        'gambling_real_money': {'gambling_keywords', 'gambling_source', 'deposit_answer', 'dex_webview', 'gambling_disguised',
                                'gambling_name_weak', 'gambling_content', 'gambling_content_partial', 'gambling_code_strings'},
        'phishing_impersonation': {'brand_package_mismatch', 'copycat', 'signer_mismatch', 'unusual_label', 'disguised_name'},
        'sms_otp_theft': {'sms', 'sms_interception', 'notification_listener', 'notification_sms', 'dex_sms'},
        'spyware_data_theft': {'contacts_sms', 'dex_telegram', 'dex_destination', 'dex_clipboard_upi'},
        'banking_overlay': {'accessibility', 'overlay', 'accessibility_sensitive', 'dex_accessibility_overlay', 'accessibility_packages'},
        'dropper_loader': {'install', 'privileged_install', 'dex_loading', 'package_management'},
        'device_control': {'no_launcher', 'hidden_sensitive', 'device_admin', 'admin_hidden', 'boot_service', 'dex_control', 'dex_shell'},
        'adware_riskware': set(),
        'code_not_visible': {'packed_library', 'packed_assets', 'code_visibility'},
    }
    supporting = {'debuggable', 'debug_certificate', 'cleartext', 'exported_unguarded', 'old_target_sdk', 'old_target_dangerous',
                  'icon_label_metadata', 'launcher_unknown', 'export_unknown', 'debug_configuration_unknown',
                  'label_package_mismatch', 'delivery', 'ap11_context', 'ap11_filename', 'source_unknown', 'permission_profile',
                  'hash_malicious', 'apk_no_signals', 'apk_unreadable', 'unexpected_name',
                  'signature_invalid', 'permission_flood'}
    # Before Lv3b (OD4): 67 ids, 20 supporting. Lv5b (OD11); before Lv5b: 68 ids, 21 supporting.
    expected = {f'apps.{key}': category for category, keys in by_category.items() for key in keys}
    expected.update({f'apps.{key}': None for key in supporting})
    assert dict(threat_labels.MAPPING) == expected
    assert len(threat_labels.MAPPING) == 70 and len(supporting) == 22 and sum(map(len, by_category.values())) == 48
    assert {k: dict(v) for k, v in threat_labels.TIER_RULES.items()} == {
        'apps.brand_package_mismatch': {'likely': 'phishing_impersonation'},
        'apps.dex_webview': {'likely': 'gambling_real_money', 'suspicious': 'gambling_real_money', 'info': None}}
    assert threat_labels.supporting_ids() == frozenset(f'apps.{k}' for k in supporting)
    assert 'apps.dex_webview' not in threat_labels.supporting_ids()


def test_unknown_id_and_tier_raise():                                                               # L4
    with pytest.raises(threat_labels.UnknownEvidenceId):
        threat_labels.category_of('apps.not_a_finding', 'info')
    with pytest.raises(threat_labels.UnknownEvidenceId):
        threat_labels.category_of('apps.dex_webview', 'clean')
    with pytest.raises(threat_labels.UnknownEvidenceId):
        evidence.from_signal('not_a_finding', 'T', '', strong=False, info=False, shown_source=None)


def test_dex_webview_category_follows_tier():                                                       # L5
    gambling = [r for r in run('C5-gambling').records if r.id == 'apps.dex_webview']
    assert len(gambling) == 1 and gambling[0].tier == 'likely' and gambling[0].category == 'gambling_real_money'
    data = archive(manifest(permissions=('INTERNET',)), extras=[
        ('classes.dex', dex(['WebView', 'loadUrl', 'https://example.invalid'], classes=1))])
    res = apk.analyse_apk(data)
    plain = [r for r in res.records if r.id == 'apps.dex_webview']
    assert len(plain) == 1 and plain[0].tier == 'info' and plain[0].category is None
    assert 'gambling_real_money' not in res.categories


# ---- the Report is built from the records -----------------------------------------------------------------------

RANKED_REASONS = {
    'C1-no-warning': ('apk_no_signals', 'no_launcher', 'icon_label_metadata'),
    'C2-suspicious': ('sms',),
    'C3-likely': ('loan_answer', 'loan_profile', 'contacts_sms'),
    'C4-unreadable': ('apk_unreadable',),
    'C5-gambling': ('dex_webview', 'gambling_disguised'),
    'C6-hidden': ('accessibility_sensitive', 'hidden_sensitive'),
    'C7-packed': ('code_visibility', 'no_launcher', 'packed_library'),
    'C8-code': ('dex_telegram', 'sms'),
    'C9-answers': ('advance_fee_answer', 'deposit_answer', 'ap11_context'),
    'C10-unknown-source': ('apk_no_signals', 'no_launcher', 'icon_label_metadata'),
    'C11-v1-signature': ('apk_no_signals', 'no_launcher', 'icon_label_metadata'),
    'C12-bad-signature': ('apk_no_signals', 'no_launcher', 'icon_label_metadata'),
    'C13-json-clue': ('gambling_content',),
    'C14-resource-clue': ('gambling_content', 'gambling_disguised'),
    'C15-bad-table': ('gambling_content',),
    'C16-bad-utf8': ('apk_no_signals',),
    'C17-truncated-dex': ('apk_no_signals', 'no_launcher', 'icon_label_metadata'),
    'C18-unresolved-label': ('apk_no_signals',),
    'C19-sdk-resource': ('apk_no_signals',),
    'C20-packed-play': ('code_visibility', 'no_launcher', 'packed_library'),
}


@corpus
def test_report_is_built_from_records(name):                                                        # L6
    data, kw = CASE[name]
    res = run(name)
    assert [r.to_evidence() for r in res.records] == res.report.evidence
    by_title = {record.title: record.id.removeprefix('apps.') for record in res.records}
    assert len(by_title) == len(res.records)
    assert tuple(by_title[title] for title in res.report.reasons) == RANKED_REASONS[name]
    assert [by_title[title] for title in res.report.reasons] == [
        record.id.removeprefix('apps.') for record in res.records[:len(res.report.reasons)]]
    if name == 'C14-resource-clue':
        assert tuple(record.id for record in res.records[2:]) == (
            'apps.gambling_keywords', 'apps.label_package_mismatch')
    assert apk.check_apk(data, **kw).model_dump_json() == res.report.model_dump_json()
    assert res.report.schema_version == '6'


@corpus
def test_records_follow_the_mapping(name):                                                          # L7
    for r in run(name).records:
        assert r.category == threat_labels.category_of(r.id, r.tier)
        assert r.source in evidence.ID_SOURCES[r.id]
        assert r.tier == evidence.TIER_OF_EFFECT[r.effect]
        assert r.coverage in evidence.COVERAGE_STATUSES
        expected_attribution = {
            'apps.dex_webview': ('unknown', (('app_sites', 0), ('method_refs', 0), ('sdk_libraries', 0),
                                            ('sdk_sites', 0), ('string_hits', 3))),
            'apps.dex_telegram': ('unreferenced', (('app_sites', 0), ('method_refs', 0), ('sdk_libraries', 0),
                                                  ('sdk_sites', 0), ('string_hits', 1))),
        }
        assert (r.scope, r.counts) == expected_attribution.get(r.id, ('unknown', ()))


def _marker_case(marker):
    return (archive(manifest(package=f'com.{marker}.bet', label=f'{marker} Casino', permissions=('READ_SMS', marker)),
                    extras=[('classes.dex', dex([f'{marker} https://api.telegram.org/bot{marker}', f'casino {marker}'])),
                            ('assets/x.json', f'{marker} casino minimum deposit'.encode())]),
            Answers(delivery_source='whatsapp', context='other', file_name=f'{marker}-invite.apk'))


def test_records_hold_no_input_text():                                                              # L8
    results = []
    for marker in ('privatemarkera', 'privatemarkerb'):
        data, answers = _marker_case(marker)
        results.append(apk.analyse_apk(data, answers))
    a, b = results
    assert [f.name for f in dataclasses.fields(evidence.EvidenceRecord)] == [
        'id', 'category', 'tier', 'source', 'title', 'detail', 'tag', 'effect', 'shown_source', 'scope', 'coverage', 'counts']
    for res in results:
        assert len(res.records) > 3
        for r in res.records:
            for f in dataclasses.fields(r):
                value = getattr(r, f.name)
                if isinstance(value, str):
                    assert 'privatemarker' not in value.casefold()
            assert all(isinstance(k, str) and type(v) is int for k, v in r.counts)
        for row in res.coverage:
            assert 'privatemarker' not in (row.part + row.status).casefold()
            assert all(isinstance(k, str) and type(v) is int for k, v in row.counts)
    assert [r.id for r in a.records] == [r.id for r in b.records]
    assert [(r.title, r.detail, r.tag, r.shown_source) for r in a.records] == [(r.title, r.detail, r.tag, r.shown_source) for r in b.records]
    assert a.coverage == b.coverage


def _base(**over):
    fields = dict(id='apps.sms', category='sms_otp_theft', tier='suspicious', source='manifest', title='T', detail='',
                  tag='APK warning', effect=Effect.CAUTION, shown_source='Declared manifest metadata')
    fields.update(over)
    return evidence.EvidenceRecord(**fields)


def test_record_validation_rejects():                                                               # L9
    assert _base().to_evidence().id == 'apps.sms'
    bad = [dict(tier='likely'), dict(effect=Effect.REASSURING), dict(source='bogus'), dict(source='answers'),
           dict(category='banking_overlay'), dict(counts=(('a', True),)), dict(counts=(('a', -1),)),
           dict(counts=(('a', '1'),)), dict(counts=(('b', 1), ('a', 2))), dict(counts=(('a', 1), ('a', 2))),
           dict(counts=(('A', 1),)), dict(counts=tuple((f'k{chr(97 + i)}', 1) for i in range(9))),
           dict(id='sms'), dict(title='x' * 121), dict(title=''), dict(tag='x' * 25), dict(scope='nowhere'),
           dict(coverage='done')]
    for over in bad:
        with pytest.raises(ValueError):
            _base(**over)
    with pytest.raises(ValueError):
        evidence.from_signal('gambling_content', 'T', '', strong=False, info=False, shown_source='Supported APK content')
    ok = evidence.from_signal('gambling_content', 'T', '', strong=False, info=False, shown_source='Supported APK content', origin='resources')
    assert ok.source == 'resources'
    with pytest.raises(ValueError):
        evidence.from_signal('gambling_content', 'T', '', strong=False, info=False, shown_source='Supported APK content', origin='manifest')
    with pytest.raises(ValueError):
        evidence.CoverageRow('manifest', 'done')
    with pytest.raises(ValueError):
        evidence.CoverageRow('elsewhere', 'complete')


def test_from_answer_rejects_quoted_evidence():                                                     # L10
    base = dict(id='apps.delivery', module='apps', effect=Effect.CAUTION, title='T', tag='File delivery')
    assert evidence.from_answer(Evidence(**base)).category is None
    for over in (dict(quote='x', span=(0, 1)), dict(sent='domain'), dict(module='messages')):
        with pytest.raises(ValueError):
            evidence.from_answer(Evidence(**{**base, **over}))


@corpus
def test_shown_sources_are_known(name):                                                             # L11
    for r in run(name).records:
        assert r.shown_source in evidence.SHOWN_SOURCES
        assert r.source == evidence.SHOWN_SOURCES[r.shown_source] or r.id in evidence.SOURCE_OVERRIDES


# ---- coverage ---------------------------------------------------------------------------------------------------

def test_coverage_manifest():                                                                       # L12a
    assert rows(run('C1-no-warning'))['manifest'].status == 'complete'
    assert rows(run('C19-sdk-resource'))['manifest'].status == 'partial'
    alias = component('activity-alias', {'name': '.Alias', 'targetActivity': '.Main'}, [intent([manifest_signals.MAIN], [manifest_signals.LAUNCHER])])
    ambiguous = apk.analyse_apk(archive(xml(components=[component(), component(), alias, service('BIND_DEVICE_ADMIN')])))
    assert 'apps.launcher_unknown' in {r.id for r in ambiguous.records}
    assert rows(ambiguous)['manifest'].status == 'partial'
    debug = apk.analyse_apk(archive(xml(app={'debuggable': TRUE, 'testOnly': REF})))
    assert 'apps.debug_configuration_unknown' in {r.id for r in debug.records}
    assert rows(debug)['manifest'].status == 'partial'
    counted = apk.analyse_apk(archive(xml(permissions=('READ_SMS', 'INTERNET'))))
    assert rows(counted)['manifest'].status == 'complete'
    assert dict(rows(counted)['manifest'].counts) == {'components': 1, 'permissions': 2}
    assert rows(counted)['manifest'].counts == tuple(sorted(rows(counted)['manifest'].counts))


def test_coverage_certificate():                                                                    # L12b
    signed = rows(run('C11-v1-signature'))['certificate']
    assert signed.status == 'complete' and dict(signed.counts)['certificates'] == 1
    assert rows(run('C1-no-warning'))['certificate'].status == 'not_assessed'
    assert rows(run('C12-bad-signature'))['certificate'].status == 'not_assessed'


def test_coverage_dex_strings():                                                                    # L12c
    none = rows(apk.analyse_apk(archive(dex=None)))['dex_strings']
    assert none.status == 'not_assessed' and dict(none.counts)['files'] == 0
    one = rows(run('C5-gambling'))['dex_strings']
    assert one.status == 'complete' and dict(one.counts)['files'] == 1
    cut = rows(run('C17-truncated-dex'))['dex_strings']
    assert cut.status == 'partial' and dict(cut.counts)['truncated'] == 1


def _arsc_variants():
    raw = bytearray(resources())
    at = raw.find(struct.pack('<HH', 0x201, 24))
    raw[at + 9] = 1
    return [b'', b'bad', resources()[:-1], b'\0' * 24, bytes(raw)]


def test_coverage_resources():                                                                      # L12d
    assert rows(run('C1-no-warning'))['resources'].status == 'not_assessed'
    assert rows(run('C18-unresolved-label'))['resources'].status == 'not_assessed'
    assert content_of(CASE['C18-unresolved-label'][0]).resource_status == 'absent'
    ok = run('C14-resource-clue')
    assert rows(ok)['resources'].status == 'complete' and dict(rows(ok)['resources'].counts)['tables'] == 1
    assert content_of(CASE['C14-resource-clue'][0]).resource_status == 'complete'
    for variant in _arsc_variants():
        data = rdata(extra=[('resources.arsc', variant)], label=(1, 0x7f010000))
        res = apk.analyse_apk(data)
        assert rows(res)['resources'].status == 'partial', variant[:8]
        assert content_of(data).resource_status == 'partial'


def test_coverage_bundled_text():                                                                   # L12e
    empty = rows(run('C1-no-warning'))['bundled_text']
    assert empty.status == 'complete' and dict(empty.counts)['eligible'] == 0 and dict(empty.counts)['scanned'] == 0
    one = rows(run('C13-json-clue'))['bundled_text']
    assert one.status == 'complete' and (dict(one.counts)['scanned'], dict(one.counts)['eligible']) == (1, 1)
    cut = rows(run('C16-bad-utf8'))['bundled_text']
    assert cut.status == 'partial' and dict(cut.counts)['scanned'] < dict(cut.counts)['eligible']
    many = apk.analyse_apk(rdata(extra=many_members()))
    coverage_text = {f.key: f.value for f in many.report.details.facts}['gambling_coverage']
    assert rows(many)['bundled_text'].status == ('partial' if 'Partial' in coverage_text else 'complete')
    # The two parts are separate: a damaged table does not make the readable asset partial.
    mixed = rows(run('C15-bad-table'))
    assert mixed['resources'].status == 'partial' and mixed['bundled_text'].status == 'complete'


def test_coverage_bundled_text_time_limit(monkeypatch):                                             # L12e (deadline)
    from itertools import count
    from shield.apps import gambling_content
    monkeypatch.setenv('SHIELD_APK_SCAN_SECONDS', '0.01')
    ticks = count()
    monkeypatch.setattr(gambling_content, 'time', SimpleNamespace(monotonic=lambda: next(ticks) * 0.00005))
    res = apk.analyse_apk(rdata(extra=[('first.js', b'casino minimum deposit'), *many_members()]))
    assert rows(res)['bundled_text'].status == 'partial'


def test_level3_coverage():                                                                         # L12f
    for name, native_counts in (
        ('C11-v1-signature', {'abis': 0, 'distinct_names': 0, 'files': 0, 'total_bytes': 0}),
        ('C20-packed-play', {'abis': 1, 'distinct_names': 1, 'files': 1, 'total_bytes': 1}),
    ):
        r = rows(run(name))
        assert r['native_libraries'].status == 'complete'
        assert dict(r['native_libraries'].counts) == native_counts
        assert r['signature_verification'].status == 'not_assessed' and r['signature_verification'].counts == ()
    assert tuple(row.part for row in run('C1-no-warning').coverage) == evidence.PARTS


def _budget_data():
    return archive(extras=[('game.js', b'x' * (2 * 1024 * 1024))], compression=zipfile.ZIP_DEFLATED)


def test_unreadable_paths(monkeypatch):                                                             # L12g
    def expect(res, reason, budget=False):
        assert len(res.records) == 1
        (record,) = res.records
        assert record.id == 'apps.apk_unreadable' and record.coverage == 'not_assessed' and record.source == 'archive_layout'
        assert record.title == reason
        assert [(r.part, r.status, r.counts) for r in res.coverage] == [(p, 'not_assessed', ()) for p in evidence.PARTS]
        reference = apk.unreadable(reason)
        if budget:
            reference.details.facts.append(apk._fact('gambling_coverage', 'Content coverage',
                'Partial. Text members scanned: 0. Eligible count unknown. Binary members skipped: 0. Reason: budget.', status='failed'))
        assert res.report.model_dump_json() == reference.model_dump_json()
        assert res.report.level == Level.CANT_JUDGE

    expect(apk.analyse_apk(b'not a zip'), apk.NOT_APP)
    expect(apk.analyse_apk(archive(b'invalid manifest')), apk.READ_ERROR)
    expect(apk.analyse_apk(_budget_data()), apk.READ_ERROR, budget=True)
    monkeypatch.setattr(apk, 'MAX_BYTES', 10)
    expect(apk.analyse_apk(b'x' * 11), apk.SIZE_ERROR)


@corpus
def test_record_coverage_follows_source_part(name):                                                 # L13
    res = run(name)
    status = {r.part: r.status for r in res.coverage}
    for r in res.records:
        part = evidence.SOURCE_PART[r.source]
        assert r.coverage == (status[part] if part else 'complete') or (not readable(res) and r.coverage == 'not_assessed')


def test_only_c4_is_unreadable():
    assert [n for n in IDS_OF_CASES if not readable(run(n))] == ['C4-unreadable']


@readable_corpus
def test_content_partial_is_explained_by_parts(name):                                               # L14
    res = run(name)
    data = CASE[name][0]
    parsed = manifest_of(data)
    r = rows(res)
    label_unresolved = parsed.application.label.kind == 'resource' and not parsed.resolved_label
    explained = (r['resources'].status == 'partial' or r['bundled_text'].status == 'partial'
                 or r['dex_strings'].status == 'partial' or label_unresolved)
    assert parsed.gambling_content.partial == explained


@corpus
def test_no_warning_requires_visible_code(name):                                                    # L15
    res = run(name)
    if res.report.level != Level.NO_WARNING_SIGNS:
        return
    r = rows(res)
    assert r['manifest'].status in ('complete', 'partial') and r['dex_strings'].status in ('complete', 'partial')
    assert not any(x.category == 'code_not_visible' for x in res.records)


def test_categories_found():                                                                        # L16
    rec = lambda category, tier: SimpleNamespace(category=category, tier=tier)
    assert threat_labels.categories_found([]) == ()
    assert threat_labels.categories_found([rec('sms_otp_theft', 'info'), rec('code_not_visible', 'info')]) == ()
    assert threat_labels.categories_found([rec(None, 'suspicious'), rec(None, 'likely')]) == ()
    assert threat_labels.categories_found([rec('sms_otp_theft', 'suspicious')] * 3) == ('sms_otp_theft',)
    forward = [rec('loan_predatory', 'likely'), rec('device_control', 'suspicious'), rec('sms_otp_theft', 'suspicious')]
    assert threat_labels.categories_found(forward) == threat_labels.categories_found(forward[::-1]) == (
        'loan_predatory', 'sms_otp_theft', 'device_control')
    # Supporting records that raise the level (certificate, permission model) never give a category.
    supporting = [evidence.from_signal('debug_certificate', 'T', '', strong=False, info=False, shown_source='x'),
                  evidence.from_signal('permission_profile', 'T', '', strong=False, info=False, shown_source='x')]
    assert all(r.tier == 'suspicious' and r.category is None for r in supporting)
    assert threat_labels.categories_found(supporting) == ()
    expected = {
        'C1-no-warning': (), 'C2-suspicious': ('sms_otp_theft',),
        'C3-likely': ('loan_predatory', 'sms_otp_theft', 'spyware_data_theft'), 'C4-unreadable': (),
        'C5-gambling': ('gambling_real_money',), 'C6-hidden': ('sms_otp_theft', 'banking_overlay', 'device_control'),
        'C7-packed': (), 'C8-code': ('sms_otp_theft', 'spyware_data_theft'),
    }
    for name, categories in expected.items():
        assert run(name).categories == categories, name


def test_api_upload_unchanged():                                                                    # L17
    data, kw = CASE['C2-suspicious']
    response = TestClient(api.app).post('/api/check?kind=apk', files={
        'apk': ('synthetic.apk', data, 'application/octet-stream'),
        'metadata': (None, json.dumps({}), 'application/json')})
    assert response.status_code == 200
    assert response.json() == apk.check_apk(data, **kw).model_dump(mode='json')
    assert contracts.SCHEMA_VERSION == '6'
