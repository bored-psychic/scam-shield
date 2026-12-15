"""No-DEX verdicts and coverage using in-memory APK and bundle fixtures."""
import pytest

from shield.apps import apk
from shield.contracts import Effect, Level
from test_apk import archive, facts, ids, local_lists
from test_apk_l1a import xml
from test_apk_lv3e1 import bundle, bundle_fact, coverage


NO_APP_CODE = 'This file contains no app code to inspect, so the absence of warning signs cannot be confirmed.'


def assert_dex_coverage(analysis, status, count):
    strings = coverage(analysis, 'dex_strings')
    assert strings.status == status
    assert dict(strings.counts) == {'files': count, 'strings': 0, 'truncated': 0}
    assert coverage(analysis, 'dex_structure').status == status


def test_clean_apk_without_dex_cannot_be_judged():
    analysis = apk.analyse_apk(archive(xml(), dex=None))
    assert analysis.report.level == Level.CANT_JUDGE
    assert analysis.report.reasons == [NO_APP_CODE]
    assert analysis.report.evidence[0].effect == Effect.NEUTRAL
    assert ids(analysis.report) == {'apps.code_visibility'}
    assert 'dex_strings' not in facts(analysis.report)
    assert analysis.report.schema_version == '6'
    assert_dex_coverage(analysis, 'not_assessed', 0)


@pytest.mark.parametrize('answers, level', [
    ({}, Level.SUSPICIOUS),
    ({'loan_access': 'yes'}, Level.LIKELY_SCAM),
])
def test_no_dex_keeps_warnings_and_adds_noted_information(answers, level):
    manifest = xml(permissions=('READ_SMS',))
    reference = apk.check_apk(archive(manifest), **answers)
    analysis = apk.analyse_apk(archive(manifest, dex=None), **answers)
    assert analysis.report.level == reference.level == level
    assert analysis.report.evidence[:-1] == reference.evidence
    noted = analysis.report.evidence[-1]
    assert (noted.id, noted.title, noted.effect) == ('apps.code_visibility', NO_APP_CODE, Effect.NEUTRAL)
    assert analysis.records[-1].tier == 'info'
    assert_dex_coverage(analysis, 'not_assessed', 0)


def test_bundle_checks_dex_presence_in_base_only():
    split = archive(xml())
    base = archive(xml(), dex=None)
    analysis = apk.analyse_apk(bundle(('base.apk', base), ('config.en.apk', split)), declared_type='apks')
    assert analysis.report.level == Level.CANT_JUDGE
    assert analysis.report.reasons == [NO_APP_CODE]
    assert 'The main app was checked' in bundle_fact(analysis.report).value
    assert coverage(analysis).status == 'complete'
    assert_dex_coverage(analysis, 'not_assessed', 0)


def test_minimal_dex_keeps_clean_verdict():
    analysis = apk.analyse_apk(archive(xml()))
    assert analysis.report.level == Level.NO_WARNING_SIGNS
    assert ids(analysis.report) == {'apps.apk_no_signals'}
    assert facts(analysis.report)['dex_strings'].startswith('1 file(s), 0 string(s) examined;')
    assert_dex_coverage(analysis, 'complete', 1)


def test_protected_no_dex_uses_existing_protection_reason():
    analysis = apk.analyse_apk(archive(xml(), extras=[('lib/arm64-v8a/libjiagu.so', b'fixture')], dex=None))
    assert analysis.report.level == Level.CANT_JUDGE
    assert analysis.report.reasons[0] == 'The code in this file appears protected; the check cannot see inside it.'
    assert all(item.title != NO_APP_CODE for item in analysis.report.evidence)
    assert_dex_coverage(analysis, 'not_assessed', 0)
