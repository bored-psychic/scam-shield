"""Lv1c: category summary, coverage facts, permission order and the new small print (docs/plans/apk_lv1c_copy.md).

Synthetic fixtures only; no APK file, no network, nothing written. L18-L24 follow the copy sheet's Phase B outline.
"""
import hashlib
import importlib.util
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from dex_helpers import code_dex
from test_apk import archive, local_lists, manifest   # noqa: F401  (local_lists: autouse fixture)
from test_apk_lv1b import CASE, IDS_OF_CASES, READABLE, corpus, readable, run
from test_apk_lv3c import APP, LOADER_STRING, SDK, analyse as code_analyse, loaders
from test_apk_lv3e1 import bundle
from shield.apps import apk, apk_summary as summary, evidence, threat_labels
from shield.contracts import Effect, Level, Report

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / 'frontend/src/lib/__fixtures__/apk.json'
# The small print before Lv1c (512 characters), kept here only to prove what changed.
PRE_LV1C_NOTE = ('Supported static checks examine declared manifest details, bounded DEX string tables and readable v1 certificate '
                 'metadata in memory. Permissions and string matches do not establish observed behaviour. Only supported default '
                 'resource labels and bounded resource/bundled text are examined. Executable instructions and v2/v3 signatures '
                 'are not analysed. Certificate metadata does not verify the APK signature or contents. '
                 'This check cannot establish ownership, lending authorisation or absence of harmful behaviour.')
LV1C_KEY = re.compile(r'(category|coverage)_[a-z_]+')
RAISING = (Level.SUSPICIOUS, Level.LIKELY_SCAM)


def without_lv1c(report):
    """The Report as it was before Lv1c: no category_* or coverage_* facts, the old note, permissions sorted. Every other byte is
    kept, so comparing this with an older pin proves that Lv1c changed nothing else."""
    data = report.model_dump(mode='json')
    facts = []
    for fact in data['details']['facts']:
        if LV1C_KEY.fullmatch(fact['key']):
            continue
        if fact['key'] == 'permissions' and fact['value'] != 'None declared':
            fact = {**fact, 'value': '\n'.join(sorted(fact['value'].split('\n')))}
        facts.append(fact)
    data['details']['facts'] = facts
    if data['details']['note'] == apk.LIMITATION:
        data['details']['note'] = PRE_LV1C_NOTE
    return Report.model_validate(data)


def lv1c_facts(report, prefix):
    return [f for f in report.details.facts if f.key.startswith(prefix)]


def record(source, scope='unknown', shown_source=None, tier='suspicious', category='sms_otp_theft', id='apps.sms'):
    return SimpleNamespace(source=source, scope=scope, shown_source=shown_source, tier=tier, category=category, id=id)


def failed_with_name(**kw):
    """The _failed() path: a bundle with no identifiable main app, named as a PDF."""
    return apk.analyse_apk(bundle(('first.apk', b'x'), ('config.en.apk', b'y')), declared_type='pdf', **kw)


# ---- L18 category facts -----------------------------------------------------------------------------------------

@corpus
def test_category_facts_follow_the_summary(name):                                                   # L18
    res = run(name)
    facts = lv1c_facts(res.report, 'category_')
    if res.report.level not in RAISING:
        assert facts == []
        return
    if not res.categories:
        assert [(f.key, f.label, f.value, f.effect) for f in facts] == [
            ('category_none', summary.CAT_F_L, summary.CAT_F, Effect.NEUTRAL)]
        return
    assert [f.key for f in facts] == ['category_' + c for c in res.categories]
    for fact, category in zip(facts, res.categories):
        raising = [r for r in res.records if r.category == category and r.tier in ('suspicious', 'likely')]
        assert fact.label == threat_labels.name_of(category)
        assert fact.effect == (Effect.DANGER if any(r.tier == 'likely' for r in raising) else Effect.CAUTION)
        assert (fact.status, fact.why, fact.source) == ('ok', None, None)
        assert fact.value == summary.basis(raising)


def test_category_facts_sit_before_coverage_facts():                                                # L18
    keys = [f.key for f in run('C3-likely').report.details.facts]
    first_coverage = keys.index('coverage_manifest')
    assert all(i < first_coverage for i, k in enumerate(keys) if k.startswith('category_'))
    assert all(k.startswith('coverage_') for k in keys[first_coverage:])


def test_no_category_at_no_warning_or_cant_judge():                                                 # L18
    for data in (archive(), archive(extras=[('lib/arm64-v8a/libjiagu.so', b'x')]), archive(dex=None)):
        report = apk.check_apk(data)
        assert report.level in (Level.NO_WARNING_SIGNS, Level.CANT_JUDGE)
        assert lv1c_facts(report, 'category_') == []
    assert summary.category_facts([record('manifest')], Level.NO_WARNING_SIGNS, selected=()) == []
    assert summary.category_facts([record('manifest')], Level.CANT_JUDGE, selected=()) == []


def test_fallback_only_when_raised_without_category():                                              # L18
    from shield.apps.context import Answers
    res = apk.analyse_apk(archive(), Answers(delivery_source='whatsapp', context='other'))
    assert res.report.level == Level.SUSPICIOUS and res.categories == ()
    assert [f.key for f in lv1c_facts(res.report, 'category_')] == ['category_none']
    supporting = [record('answers', category=None, id='apps.delivery')]
    assert [f.key for f in summary.category_facts(supporting, Level.LIKELY_SCAM, selected=supporting)] == ['category_none']


def test_failed_path_has_category_facts_and_no_coverage(monkeypatch):                               # L18
    res = failed_with_name()
    assert res.report.level == Level.SUSPICIOUS and res.categories == ('phishing_impersonation',)
    facts = lv1c_facts(res.report, 'category_')
    assert [(f.key, f.value, f.effect) for f in facts] == [
        ('category_phishing_impersonation', 'Based on the file name.', Effect.CAUTION)]
    assert lv1c_facts(res.report, 'coverage_') == []
    monkeypatch.setattr(apk.hash_reputation, 'lookup', lambda data: ('malicious', True))
    hashed = apk.analyse_apk(bundle(('first.apk', b'x'), ('config.en.apk', b'y')), declared_type='xapk', hash_lookup=True)
    assert hashed.report.level == Level.LIKELY_SCAM and hashed.categories == ()
    assert [f.key for f in lv1c_facts(hashed.report, 'category_')] == ['category_none']


# ---- L19 basis sentence -----------------------------------------------------------------------------------------

def test_each_source_phrase():                                                                      # L19
    cases = [
        (record('manifest'), (summary.CAT_S1,)),
        (record('resources'), (summary.CAT_S3,)),
        (record('bundled_text'), (summary.CAT_S3,)),
        (record('dex_strings'), (summary.CAT_S4,)),
        (record('answers', shown_source='Browser file name metadata'), (summary.CAT_S8,)),
        (record('catalogue'), (summary.CAT_S5,)),
        (record('rbi_list'), (summary.CAT_S6,)),
        (record('brand_reference'), (summary.CAT_S1, summary.CAT_BRAND_REFERENCE)),
        (record('answers', shown_source='Supplied answers'), (summary.CAT_S7,)),
        (record('answers', shown_source='Declared manifest metadata and supplied answers'), (summary.CAT_S1, summary.CAT_S7)),
    ]
    for rec, phrases in cases:
        assert summary.phrases_of(rec) == phrases
    assert summary.basis([record('answers', shown_source='Browser file name metadata')]) == 'Based on the file name.'
    assert 'your answers' not in summary.basis([record('answers', shown_source='Browser file name metadata')])


def test_join_rule_and_order():                                                                     # L19
    assert summary.basis([record('rbi_list'), record('manifest')]) == "Based on the app's declared details and the local RBI list."
    three = [record('answers', shown_source='Supplied answers'), record('dex_strings'), record('manifest')]
    assert summary.basis(three) == "Based on the app's declared details, code text and your answers."
    every = [record(s) for s in ('manifest', 'resources', 'dex_strings', 'catalogue', 'rbi_list')] + [
        record('answers', shown_source='Browser file name metadata'), record('answers', shown_source='Supplied answers')]
    assert summary.basis(every) == ("Based on the app's declared details, text inside the file, code text, the file name, "
                                    'the local app catalogue, the local RBI list and your answers.')
    assert len(summary.basis(every)) == 146   # the copy sheet's "longest possible"
    assert summary.basis([record('brand_reference'), record('rbi_list'),
                          record('answers', shown_source='Supplied answers')]) == (
        "Based on the app's declared details, the local RBI list, the local brand reference lists and your answers.")
    assert summary.basis([record('manifest'), record('manifest')]) == "Based on the app's declared details."


@pytest.mark.parametrize('source', ['certificate', 'model', 'hash_reputation', 'archive_layout', 'unknown_source'])
def test_unmapped_source_raises(source):                                                            # L19
    with pytest.raises(ValueError):
        summary.phrases_of(record(source))
    with pytest.raises(ValueError):
        summary.basis([record(source)])


def test_gambling_source_gives_two_phrases_in_a_report():                                           # L19
    from shield.apps.context import Answers
    data = archive(manifest(package='com.example.casino', label='Example Casino'))
    res = apk.analyse_apk(data, Answers(delivery_source='whatsapp', context='other'))
    assert 'apps.gambling_source' in {r.id for r in res.records}
    fact = next(f for f in res.report.details.facts if f.key == 'category_gambling_real_money')
    assert fact.value == "Based on the app's declared details and your answers."
    assert fact.effect == Effect.DANGER


# ---- L20 DEX-only wording ---------------------------------------------------------------------------------------

@pytest.mark.parametrize('scope, text', [('app_code', summary.CAT_W_APP), ('unknown', summary.CAT_W_UNK),
                                         ('sdk_code', summary.CAT_W_SDK), ('unreferenced', summary.CAT_W_UNREF)])
def test_dex_only_scope_sentence(scope, text):                                                      # L20
    assert summary.basis([record('dex_strings', scope=scope)]) == text


def test_scope_precedence_and_mixed_categories():                                                   # L20
    order = ['app_code', 'unknown', 'sdk_code', 'unreferenced']
    for i, scope in enumerate(order):
        records = [record('dex_strings', scope=s) for s in order[i:]][::-1]
        assert summary.basis(records) == summary.WEAKER[scope]
    mixed = [record('dex_strings', scope='unreferenced'), record('manifest')]
    assert summary.basis(mixed) == "Based on the app's declared details and code text."


def test_dex_only_categories_in_reports():                                                          # L20
    app = code_analyse(loaders({APP: [[LOADER_STRING]]}))
    assert app.report.level == Level.SUSPICIOUS
    assert next(f for f in app.report.details.facts if f.key == 'category_dropper_loader').value == summary.CAT_W_APP
    unref = run('C8-code')                                       # a Telegram string that no instruction loads
    assert next(f for f in unref.report.details.facts if f.key == 'category_spyware_data_theft').value == summary.CAT_W_UNREF
    sdk = code_analyse(loaders({SDK: [[LOADER_STRING]]}))        # lowered to Noted: never in the summary
    assert sdk.report.level == Level.NO_WARNING_SIGNS and lv1c_facts(sdk.report, 'category_') == []


def test_partial_walk_gives_unknown_sentence(monkeypatch):                                         # L20
    from dex_helpers import id_dex
    from shield.apps import dex_structure as ds
    raw = id_dex(('exec',), 'Ljava/lang/Runtime;')
    monkeypatch.setattr(ds, 'MAX_RESOLVED', 0)
    res = apk.analyse_apk(archive(extras=[('classes.dex', raw)]))
    assert next(r for r in res.records if r.id == 'apps.dex_shell').scope == 'unknown'
    assert next(f for f in res.report.details.facts if f.key == 'category_device_control').value == summary.CAT_W_UNK


# ---- L21 coverage facts -----------------------------------------------------------------------------------------

@pytest.mark.parametrize('name', READABLE)
def test_eight_coverage_facts_in_parts_order(name):                                                 # L21
    res = run(name)
    facts = lv1c_facts(res.report, 'coverage_')
    assert facts.pop() == summary.brand_coverage_fact(summary.Coverage.NO_REFERENCE)
    assert [f.key for f in facts] == ['coverage_' + p for p in evidence.PARTS if p != 'bundle']
    status = {r.part: r.status for r in res.coverage}
    for fact in facts:
        part = fact.key.removeprefix('coverage_')
        assert fact.label == summary.COV_LABELS[part]
        assert (fact.effect, fact.why, fact.source) == (Effect.NEUTRAL, None, 'Static APK metadata')
        assert fact.status == ('skipped' if status[part] == 'not_assessed' else 'ok')
        assert fact.value != summary.COV_ANY_N


def test_unreadable_reports_have_no_coverage_facts():                                               # L21
    for res in (run('C4-unreadable'), failed_with_name(), apk.analyse_apk(b'x' * 11)):
        assert not readable(res) or res.report.level != Level.NO_WARNING_SIGNS
        assert lv1c_facts(res.report, 'coverage_') == []


def row(part, status, reason=None, **counts):
    return evidence.CoverageRow(part, status, tuple(sorted(counts.items())), reason)


def value(r, no_code=False):
    return summary.coverage_value(r, no_code=no_code)


def test_coverage_values_per_status_and_reason():                                                   # L21
    assert value(row('manifest', 'complete', permissions=1, components=1)) == 'Read in full. It requests 1 permission and declares 1 component.'
    assert value(row('manifest', 'complete', permissions=9, components=0)) == 'Read in full. It requests 9 permissions and declares 0 components.'
    assert value(row('manifest', 'partial', permissions=1, components=1)) == summary.COV_MAN_P
    # Lv3b (OWNER DECISION OD12) dropped the last sentence of the three certificate values. Before Lv3b they were
    # 'Read: 1 signer certificate. The signature was not verified.', 'Read: 2 signer certificates. The signature was not
    # verified.' and 'Read in part: part of the data could not be parsed. The signature was not verified.'
    assert value(row('certificate', 'complete', certificates=1)) == 'Read: 1 signer certificate.'
    assert value(row('certificate', 'complete', certificates=2)) == 'Read: 2 signer certificates.'
    assert value(row('certificate', 'partial', 'malformed', certificates=0)) == (
        'Read in part: part of the data could not be parsed.')
    assert value(row('certificate', 'not_assessed', certificates=0)) == summary.COV_CRT_N
    assert value(row('dex_strings', 'complete', files=1, strings=1, truncated=0)) == 'Read the string tables of 1 code file: 1 string.'
    assert value(row('dex_strings', 'partial', files=2, strings=9, truncated=1)) == (
        'Read the string tables of 2 code files: 9 strings. Some long strings were read only in their first 4 KiB.')
    assert value(row('dex_strings', 'not_assessed', files=0, strings=0, truncated=0), True) == summary.COV_NOCODE_S
    assert [value(row('resources', s, tables=1)) for s in ('complete', 'partial', 'not_assessed')] == [
        summary.COV_RES_C, summary.COV_RES_P, summary.COV_RES_N]
    bundled = lambda s, **c: value(row('bundled_text', s, **{'binary': 0, 'eligible': 0, 'scanned': 0, 'unclassified': 0, **c}))
    assert bundled('complete', eligible=1, scanned=1) == 'Read 1 supported text file.'
    assert bundled('complete', eligible=3, scanned=3, binary=1) == 'Read 3 supported text files. 1 file in a binary format was not read.'
    assert bundled('complete', binary=2) == 'No supported text files were found. 2 files in binary formats were not read.'
    assert bundled('partial', eligible=5, scanned=4) == 'Read 4 of 5 supported text files. Some files could not be read within the limits.'
    assert value(row('bundled_text', 'not_assessed')) == summary.COV_BUN_N
    native = lambda s, files, reason=None: value(row('native_libraries', s, reason, abis=1, distinct_names=files,
                                                      files=files, total_bytes=files))
    assert native('complete', 0) == summary.COV_NAT_C0
    assert native('complete', 1) == 'Names and sizes of 1 library file was listed. Their contents were not read.'
    assert native('complete', 4) == 'Names and sizes of 4 library files were listed. Their contents were not read.'
    assert native('partial', 9, 'budget') == summary.COV_NAT_P
    assert value(row('signature_verification', 'not_assessed')) == summary.COV_SIG_N
    assert value(row('dex_structure', 'complete')) == summary.COV_DXT_C
    for reason, phrase in summary.REASONS.items():
        assert value(row('dex_structure', 'partial', reason)) == summary.COV_DXT_P.format(reason=phrase)
    assert value(row('dex_structure', 'not_assessed'), True) == summary.COV_NOCODE_T
    assert value(row('dex_structure', 'not_assessed')) == summary.COV_ANY_N      # only for a file with code: unreachable today
    assert value(row('manifest', 'not_assessed')) == summary.COV_ANY_N


def test_no_code_file_says_so():                                                                    # L21
    res = apk.analyse_apk(archive(manifest(permissions=('READ_SMS',)), dex=None))
    values = {f.key: (f.value, f.status) for f in lv1c_facts(res.report, 'coverage_')}
    assert values['coverage_dex_strings'] == (summary.COV_NOCODE_S, 'skipped')
    assert values['coverage_dex_structure'] == (summary.COV_NOCODE_T, 'skipped')
    assert values['coverage_signature_verification'] == (summary.COV_SIG_N, 'skipped')


def test_any_n_never_appears_on_fixtures():                                                         # L21
    reports = [run(n).report for n in IDS_OF_CASES] + [r['report'] for r in json.loads(FIXTURE.read_text())]
    for report in reports:
        facts = report.details.facts if isinstance(report, Report) else [SimpleNamespace(**f) for f in report['details']['facts']]
        assert all(f.value != summary.COV_ANY_N for f in facts)


# ---- L22 note and copy hygiene ----------------------------------------------------------------------------------

# The Lv1c small print (808 characters), kept as history: Lv3b replaced one sentence with two (design section 10, NOTE-3B).
LV1C_NOTE = ('This check reads the file in memory. It does not install or run the app. It reads the declared manifest, '
             'signer-certificate details, the supported default resource text, supported bundled text files and the list of '
             'native libraries. In code files (DEX) it reads the string tables, the class and method lists, and the instructions '
             'that call methods or load text, within fixed limits; no instruction is run. Other instructions, native library '
             'contents, images and content loaded while the app runs are not read. For an app bundle, only the main app is read. '
             "The signature is not verified, so the file's integrity and publisher are not confirmed. Permissions and text "
             'matches do not establish how the app behaves. This check cannot establish ownership, lending authorisation or the '
             'absence of harmful behaviour.')
OLD_SENTENCE = "The signature is not verified, so the file's integrity and publisher are not confirmed."
NEW_SENTENCES = ('It checks the v1, v2, v3 and v3.1 signatures where it supports their format and algorithms. A signature that '
                 'verifies shows only that the signed contents are unchanged, not who published the app.')


def test_note_on_every_app_file_report():                                                           # L22
    assert len(LV1C_NOTE) == 808
    assert apk.LIMITATION == LV1C_NOTE.replace(OLD_SENTENCE, NEW_SENTENCES)
    assert len(apk.LIMITATION) == 916   # was 808 before Lv3b
    for res in (run('C1-no-warning'), run('C4-unreadable'), failed_with_name(), apk.analyse_apk(b'x' * 11)):
        assert res.report.details.note == apk.LIMITATION
    assert apk.unreadable().details.note == apk.LIMITATION


BANNED = re.compile(r"\b(safe|genuine|approved|malware-free|detects malware|examined|code examined)\b|n't|'re\b|'ll\b|'ve\b|'d\b",
                    re.IGNORECASE)


def _strings():
    names = [n for n in dir(summary) if re.fullmatch(r'(CAT|COV)_[A-Z0-9_]+', n) and isinstance(getattr(summary, n), str)]
    return [getattr(summary, n) for n in names] + list(summary.COV_LABELS.values()) + list(
        summary.REASONS.values()) + [apk.LIMITATION]


def test_copy_hygiene():                                                                            # L22
    strings = _strings()
    assert len(strings) >= 50
    for text in strings:
        assert not BANNED.search(text), text
    for label in [*summary.COV_LABELS.values(), summary.CAT_F_L, *(name for _, name in threat_labels.names())]:
        assert 1 <= len(label) <= 40


def _template_rx(template):
    """A copy template as a regex: every {placeholder} is a number or an approved phrase; nothing else may vary."""
    parts = re.split(r'(\{[a-z]+\})', template)
    reason = '|'.join(re.escape(p) for p in summary.REASONS.values())
    phrase = '|'.join(re.escape(p) for p in summary.PHRASE_ORDER)
    fill = {'{reason}': f'(?:{reason})', '{sources}': f'(?:{phrase})(?:, (?:{phrase}))*(?: and (?:{phrase}))?'}
    return ''.join(fill.get(p, '[0-9]+') if p.startswith('{') else re.escape(p) for p in parts)


SINGULAR = {'code file': 'code files', 'string': 'strings', 'signer certificate': 'signer certificates',
            'permission': 'permissions', 'component': 'components', 'supported text file': 'supported text files',
            'library file was': 'library files were'}


def test_values_match_a_template():                                                                 # L22
    templates = [getattr(summary, n) for n in dir(summary) if re.fullmatch(r'(CAT|COV)_[A-Z0-9_]+', n)
                 and isinstance(getattr(summary, n), str)]
    one = '|'.join(f'(?:{_template_rx(t)})' for t in templates)
    allowed = re.compile(f'(?:{one})(?: (?:{one}))?')     # COV-BUN-X is appended to another bundled-text sentence
    singular = re.compile(r'\b1 (' + '|'.join(SINGULAR) + r')\b')
    for name in IDS_OF_CASES:
        report = run(name).report
        for fact in lv1c_facts(report, 'coverage_') + lv1c_facts(report, 'category_'):
            # With the singular forms written back as the template's plural, every value must be a copy template.
            text = singular.sub(lambda m: '1 ' + SINGULAR[m.group(1)], fact.value)
            text = text.replace(summary.COV_BUN_X1, summary.COV_BUN_X.format(b=1))
            assert allowed.fullmatch(text), fact.value


def test_values_hold_no_file_text():                                                                # L22
    marker = 'privatemarkerlvonec'
    data = archive(manifest(package=f'com.{marker}.bet', label=f'{marker} Casino', permissions=('READ_SMS',)),
                   extras=[('assets/x.json', f'{marker} casino minimum deposit'.encode())])
    report = apk.check_apk(data)
    for fact in lv1c_facts(report, 'category_') + lv1c_facts(report, 'coverage_'):
        assert marker not in fact.value.casefold() and marker not in fact.label.casefold()


# ---- L23 permission order ---------------------------------------------------------------------------------------

def test_reason_permissions_come_first():                                                           # L23
    perms = ('ACCESS_FINE_LOCATION', 'CAMERA', 'INTERNET', 'SYSTEM_ALERT_WINDOW', 'WAKE_LOCK')
    data = archive(manifest(permissions=perms, components=(('service', 'BIND_ACCESSIBILITY_SERVICE'),)))
    res = apk.analyse_apk(data)
    assert res.report.reasons == [
        'Accessibility and sensitive permissions are declared together.',
        'No launcher is combined with sensitive declared capabilities.',
    ]
    lines = next(f for f in res.report.details.facts if f.key == 'permissions').value.split('\n')
    assert lines[0] == 'android.permission.SYSTEM_ALERT_WINDOW'
    assert sorted(lines) == sorted('android.permission.' + p for p in perms)
    assert 'android.permission.BIND_ACCESSIBILITY_SERVICE' not in lines


def test_order_rule_steps():                                                                        # L23
    full = lambda *names: ['android.permission.' + n for n in names]
    requested = set(full('CAMERA', 'INTERNET', 'READ_CONTACTS', 'READ_SMS', 'REQUEST_INSTALL_PACKAGES', 'WAKE_LOCK'))
    recs = [SimpleNamespace(id='apps.install', tier='suspicious'), SimpleNamespace(id='apps.no_launcher', tier='info'),
            SimpleNamespace(id='apps.sms', tier='suspicious'), SimpleNamespace(id='apps.dex_webview', tier='info'),
            SimpleNamespace(id='apps.contacts_sms', tier='suspicious')]
    # Selected records contribute first, then other raising records, then remaining permissions alphabetically.
    assert apk.permission_order(requested, recs, selected=(recs[0], recs[2])) == full(
        'REQUEST_INSTALL_PACKAGES', 'READ_SMS', 'READ_CONTACTS', 'CAMERA', 'INTERNET', 'WAKE_LOCK')
    assert apk.permission_order(requested, recs, selected=(recs[3],)) == full(
        'INTERNET', 'REQUEST_INSTALL_PACKAGES', 'READ_SMS', 'READ_CONTACTS', 'CAMERA', 'WAKE_LOCK')
    assert apk.permission_order(requested, [], selected=()) == sorted(requested)
    assert apk.permission_order(set(), recs, selected=(recs[0], recs[2])) == []


@corpus
def test_only_the_order_changes(name):                                                              # L23
    data, _ = CASE[name]
    res = run(name)
    if not readable(res):
        return
    from shield.apps import apk_format
    parsed = apk_format.read_apk(data)[0]
    lines = next(f for f in res.report.details.facts if f.key == 'permissions').value.split('\n')
    assert sorted(lines) == sorted([apk._display(p) for p in parsed.permissions] or ['None declared'])


def test_permission_map_names_known_ids():                                                          # L23
    assert set(apk.PERMISSIONS_BEHIND) <= set(threat_labels.MAPPING)
    assert all(names and all(re.fullmatch('[A-Z_]+', n) for n in names) for names in apk.PERMISSIONS_BEHIND.values())


# ---- L24 apk.json lock ------------------------------------------------------------------------------------------

def _generator():
    spec = importlib.util.spec_from_file_location('dump_apk_fixture', ROOT / 'frontend/scripts/dump_apk_fixture.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_apk_frontend_fixture_matches_engine():                                                     # L24
    assert _generator().build_reports() == json.loads(FIXTURE.read_text())


def test_apk_fixture_levels_and_reasons_are_unchanged_by_lv1c():                                    # L24
    # Levels and reasons of the eight pre-Lv1c fixtures, as regenerated before any Lv1c change (2026-11-23, Lv1a drift only).
    before = {
        'apk-no-warning': ('no_warning_signs', ['No warning signs found', 'No enabled home-screen launcher is declared.',
                                                'Some launcher identity metadata is missing or an alias is disabled.']),
        'apk-unreadable': ('cant_judge', ['This file is not an Android app, so the App file check cannot assess it.']),
    }
    fixtures = {f['label']: f['report'] for f in json.loads(FIXTURE.read_text())}
    for label, (level, reasons) in before.items():
        assert (fixtures[label]['level'], fixtures[label]['reasons']) == (level, reasons)
    assert {'apk-no-code', 'apk-fallback', 'apk-no-code-cant-judge'} <= set(fixtures)
    assert fixtures['apk-no-code-cant-judge']['level'] == 'cant_judge'
    assert next(e for e in fixtures['apk-no-code-cant-judge']['evidence'] if e['id'] == 'apps.code_visibility')['effect'] == 'neutral'
    assert fixtures['apk-fallback']['level'] == 'suspicious'
    assert [f['key'] for f in fixtures['apk-fallback']['details']['facts'] if f['key'].startswith('category_')] == ['category_none']


def test_without_lv1c_removes_exactly_the_lv1c_changes():                                           # L24 (helper used by Lv3a/Lv3c pins)
    report = run('C3-likely').report
    stripped = without_lv1c(report)
    assert stripped.level == report.level and stripped.reasons == report.reasons and stripped.evidence == report.evidence
    assert stripped.details.note == PRE_LV1C_NOTE
    removed = {f.key for f in report.details.facts} - {f.key for f in stripped.details.facts}
    assert removed and all(LV1C_KEY.fullmatch(k) for k in removed)
    assert hashlib.sha256(stripped.model_dump_json().encode()).hexdigest() != hashlib.sha256(
        report.model_dump_json().encode()).hexdigest()


def test_frontend_copy_matches_backend():                                                           # L22 (frontend copy)
    source = (ROOT / 'frontend/src/lib/apkCopy.ts').read_text()
    ts = dict(re.findall(r'export const ([A-Z_]+) = "([^"]*)";', source))
    assert {k: ts[k] for k in ('CAT_H', 'CAT_I', 'COV_H', 'COV_I')} == {
        'CAT_H': summary.CAT_H, 'CAT_I': summary.CAT_I, 'COV_H': summary.COV_H, 'COV_I': summary.COV_I}
    assert ts['V_NOCODE'] == 'This file contains no app code. Only its declared details could be assessed.'   # copy sheet V-NOCODE, 76
    assert len(ts['V_NOCODE']) == 76
    for text in ts.values():
        assert not BANNED.search(text), text
