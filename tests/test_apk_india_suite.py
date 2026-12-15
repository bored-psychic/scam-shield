"""Lv2d regressions for the public verdict and the Lv1b category summary."""
import pytest

from fixtures_apk_india import CASES, LISTED
from fixtures_apk_lv6a import SBI, seed_brands
from test_apk import facts, ids, local_lists, save_list
from shield.apps import apk, catalog
from shield.contracts import LEVEL_RANK, Level


def case_name(case):
    if case.status == 'pass':
        return case.id
    return f"{case.id}-{case.status.replace(' ', '_')}-documents_current_behaviour"


@pytest.mark.parametrize('case', CASES, ids=case_name)
def test_india_fixture(case, local_lists, monkeypatch, tmp_path):
    sample = case.build()
    seed_brands(monkeypatch, tmp_path, [SBI])
    save_list(apk.RBI_PATH, [LISTED])
    save_list(catalog.CATALOG_PATH, sample.catalogue)

    report = apk.check_apk(sample.data, **sample.options)
    assert report.level.value == case.current
    assert apk.analyse_apk(sample.data, **sample.options).categories == case.categories
    evidence = ids(report)
    assert {'apps.' + key for key in case.required.split()} == evidence
    assert evidence.isdisjoint('apps.' + key for key in case.forbidden.split())
    if case.id == 'L1':
        assert facts(report)['rbi'] == apk.advice.RBI_RECOGNISED

    if case.id == 'G4':
        assert facts(report)['label'] == 'Rummy Rules Guide'
    if case.id == 'P1':
        assert len(report.reasons) == 1 and report.reasons[0].startswith('The app uses the SBI name')

    target = Level(case.policy_level)
    meets_policy = (report.level == target if case.policy_kind == 'exactly'
                    else LEVEL_RANK[report.level] >= LEVEL_RANK[target])
    assert meets_policy == (case.status == 'pass')
