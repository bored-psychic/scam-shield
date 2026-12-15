"""Lv6a comparison and bounded reference regression cases."""

import json
import os
from pathlib import Path

import pytest

from fixtures_apk_lv6a import GROUPS, HDFC, LENDERS, SBI, SBI_PACKAGE, seed_brands
from shield.apps import brand_identity as brand
from shield.core import fold


@pytest.fixture
def paths(monkeypatch, tmp_path):
    return seed_brands(monkeypatch, tmp_path, GROUPS)


@pytest.mark.parametrize(('label', 'package', 'mismatched_ids'), [
    ('SBI Rewards KYC', 'in.pavora.forms', ('sbi',)),
    ('ЅВІ Rewards', 'in.pavora.forms', ('sbi',)),
    ('SBI Rewards', 'in.example.phonepe.pay', ('sbi',)),
    ('SBI Rewards', 'in.example.sbix.update', ('sbi',)),
    ('Guide for YONO SBI', 'in.example.sbi.guide', ('sbi',)),
    ('Guide for YONO SBI', SBI_PACKAGE, ()),
    ('SBI SBI Rewards', 'in.pavora.forms', ('sbi',)),
    ('SBI and HDFC Payments', SBI_PACKAGE, ('hdfc',)),
    ('HDFC Payments and SBI', SBI_PACKAGE, ('hdfc',)),
    ('HDFC Payments and SBI', 'in.pavora.forms', ('hdfc', 'sbi')),
    ('YONO SBI', 'in.example.sbi.second', ()),
    ('HDFC Rewards', 'in.example.hdfc.main', ()),
    ('Paytm Rewards', 'in.pavora.forms', ('paytm',)),
    ('KreditBee Rewards', 'in.pavora.forms', ('kreditbee',)),
    ('KreditBee', 'in.example.kreditbee.main', ()),
    ('PhonePe Merchant', 'in.example.phonepe.merchant', ()),
    ('Union Rewards', 'in.pavora.forms', ()),
    ('Mobile UPI Pay Wallet', 'in.pavora.forms', ()),
    ('SBInternet', 'in.pavora.forms', ()),
    ('S B I Rewards', 'in.pavora.forms', ()),
    ('SB1 Rewards', 'in.pavora.forms', ()),
    ('Orvila Wallet', 'in.pavora.forms', ()),
    ('PayFast', 'in.pavora.forms', ()),
    ('PNB ONE', 'in.example.Version1', ()),
    ('PNB ONE', 'in.example.version1', ('pnb',)),
])
def test_exact_membership(paths, monkeypatch, label, package, mismatched_ids):
    def fail_word_rules():
        pytest.fail('APK comparison must not load the message lexicon')

    monkeypatch.setattr(fold, '_words', fail_word_rules)
    result = brand.compare(label, package, brand.load_index(LENDERS))
    assert result.coverage == brand.Coverage.COMPLETE
    assert tuple(group for group, _ in result.mismatches) == mismatched_ids


@pytest.mark.parametrize(('label', 'package'), [
    ('', SBI_PACKAGE), ('★', SBI_PACKAGE), ('SBI' + 'x' * 510, SBI_PACKAGE), ('SBI', 'invalid-package'),
])
def test_unavailable_metadata(paths, label, package):
    assert brand.compare(label, package, brand.load_index(LENDERS)) == brand.Comparison(brand.Coverage.NO_METADATA)


def test_provisional_groups_do_not_suppress_ready_groups(monkeypatch, tmp_path):
    seed_brands(monkeypatch, tmp_path, [SBI, HDFC], provisional=['in.example.hdfc.main'])
    index = brand.load_index(LENDERS)
    assert brand.compare('HDFC Rewards', 'in.pavora.forms', index) == brand.Comparison(brand.Coverage.INCOMPLETE)
    assert brand.compare('SBI and HDFC', SBI_PACKAGE, index) == brand.Comparison(brand.Coverage.PARTIAL, (), ('sbi',))
    assert brand.compare('SBI and HDFC', 'in.example.hdfc.main', index) == brand.Comparison(
        brand.Coverage.PARTIAL, (('sbi', 'SBI'),))


def test_missing_rbi_pair_defers_its_group(paths):
    index = brand.load_index([{'package': 'in.example.other', 'label': 'Other lender'}])
    assert brand.compare('KreditBee', SBI_PACKAGE, index) == brand.Comparison(brand.Coverage.INCOMPLETE)
    assert brand.compare('PhonePe and SBI', 'in.pavora.forms', index) == brand.Comparison(
        brand.Coverage.PARTIAL, (('sbi', 'SBI'),))


@pytest.mark.parametrize('case', [
    'missing', 'oversize', 'invalid_encoding', 'bad_quote', 'duplicate_package', 'invalid_id',
    'invalid_date', 'invalid_method', 'symlink', 'fifo', 'missing_alias', 'duplicate_key', 'duplicate_alias',
    'cross_group', 'empty_rbi', 'bad_rbi',
])
def test_invalid_reference_disables_comparison(paths, tmp_path, case):
    owner, aliases = paths
    lender = LENDERS
    contents = owner.read_text(encoding='utf-8')
    if case == 'missing':
        owner.unlink()
    elif case == 'oversize':
        owner.write_bytes(b'a' * (brand.MAX_REFERENCE_BYTES + 1))
    elif case == 'invalid_encoding':
        owner.write_bytes(b'\xff')
    elif case == 'bad_quote':
        owner.write_text(contents + '"unfinished', encoding='utf-8')
    elif case == 'duplicate_package':
        owner.write_text(contents + contents.splitlines()[1] + '\n', encoding='utf-8')
    elif case == 'invalid_id':
        owner.write_text(contents.replace('?id=in.example.sbi.main', '?id=in.example.sbi.bad'), encoding='utf-8')
    elif case == 'invalid_date':
        owner.write_text(contents.replace('2026-11-29', '2026-02-30'), encoding='utf-8')
    elif case == 'invalid_method':
        owner.write_text(contents.replace('page_fetched', 'approved'), encoding='utf-8')
    elif case == 'symlink':
        target = tmp_path / 'elsewhere.csv'
        owner.rename(target)
        owner.symlink_to(target)
    elif case == 'fifo':
        owner.unlink()
        os.mkfifo(owner)
    elif case == 'missing_alias':
        aliases.unlink()
    elif case == 'duplicate_key':
        aliases.write_text('{"version":1,' + aliases.read_text()[1:], encoding='utf-8')
    elif case in {'duplicate_alias', 'cross_group'}:
        data = json.loads(aliases.read_text())
        if case == 'duplicate_alias':
            data['groups'][1]['aliases'].append('ЅВІ')
        else:
            data['groups'][1]['rbi_pairs'].append({'package': SBI_PACKAGE, 'label': 'Other lender'})
        aliases.write_text(json.dumps(data), encoding='utf-8')
    elif case == 'empty_rbi':
        lender = []
    elif case == 'bad_rbi':
        lender = [{'package': 'bad', 'label': 'Other lender'}]
    assert brand.load_index(lender) is None
    assert brand.compare('SBI Rewards', SBI_PACKAGE, None) == brand.Comparison(brand.Coverage.NO_REFERENCE)


def test_checked_in_owner_reference_and_curated_groups():
    groups = json.loads(Path(brand.ALIASES_PATH).read_text())['groups']
    lender = [pair for group in groups for pair in group['rbi_pairs']]
    index = brand.load_index(lender)
    assert index is not None
    assert len(index) == 29 and all(group.ready for group in index)
    assert len({package for group in index for package in group.packages}) == 36
    assert len(brand._owner_rows(brand.OWNER_PATH.read_text())) == 30
    for group in index:
        if group.ready:
            for alias in group.aliases:
                label = ' '.join(alias)
                for package in group.packages:
                    result = brand.compare(label, package, index)
                    assert group.id in result.exact_hits
                    assert group.id not in {id_ for id_, _ in result.mismatches}
                assert group.id in {id_ for id_, _ in brand.compare(label, 'in.example.outside', index).mismatches}


@pytest.fixture
def isolated_brand_upload(tmp_path, monkeypatch, paths):
    from fixtures_apk_india import LISTED
    from shield.apps import apk, catalog
    from test_apk import save_list

    monkeypatch.setattr(apk, 'RBI_PATH', tmp_path / 'rbi.json')
    monkeypatch.setattr(catalog, 'CATALOG_PATH', tmp_path / 'catalog.json')
    save_list(apk.RBI_PATH, [LISTED, *LENDERS])
    return paths


BRAND = 'apps.brand_package_mismatch'
UNRELATED = 'in.pavora.forms'
NEW_BANKS = (
    ('HDFC Bank App: Banking & Cards', 'com.hdfcbank.android.now', 'hdfc', 'НDFC Bank'),
    ('IRIS by YES BANK - Mobile App', 'in.irisbyyes.app', 'yes_bank', 'YЕS BANK'),
    ('IndusInd Bank: Savings A/C, FD', 'com.indusind.indie', 'indusind', 'ІndusІnd Bank'),
)


@pytest.fixture
def checked_in_brand_upload(tmp_path, monkeypatch):
    from shield.apps import apk, catalog
    from test_apk import save_list

    groups = json.loads(brand.ALIASES_PATH.read_text())['groups']
    monkeypatch.setattr(apk, 'RBI_PATH', tmp_path / 'rbi.json')
    monkeypatch.setattr(catalog, 'CATALOG_PATH', tmp_path / 'catalog.json')
    save_list(apk.RBI_PATH, [pair for group in groups for pair in group['rbi_pairs']])
    return brand.load_index(apk._local_entries(apk.RBI_PATH))


@pytest.mark.parametrize(('title', 'package', 'group_id', 'lookalike'), NEW_BANKS)
def test_activated_bank_aliases_and_questionnaire(checked_in_brand_upload, title, package, group_id, lookalike):
    from fixtures_apk_india import sample
    from shield.apps import apk
    from shield.contracts import Effect, Level

    index = checked_in_brand_upload
    assert brand.compare(lookalike, package, index) == brand.Comparison(brand.Coverage.COMPLETE, (), (group_id,))
    control = apk.check_apk(sample(title, package).data, loan_access='yes')
    assert control.level == Level.SUSPICIOUS
    assert all(item.id != BRAND for item in control.evidence)
    assert next(item for item in control.evidence if item.id == 'apps.loan_answer').effect == Effect.CAUTION
    for label in (title, lookalike):
        mismatch = apk.check_apk(sample(label, UNRELATED).data, loan_access='yes')
        assert mismatch.level == Level.LIKELY_SCAM
        assert sum(item.id == BRAND for item in mismatch.evidence) == 1
        assert next(item for item in mismatch.evidence if item.id == 'apps.loan_answer').effect == Effect.CAUTION


@pytest.mark.parametrize(('label', 'group_id'), [
    ('НDFC', 'hdfc'),
    ('IRIS by YЕS BANK', 'yes_bank'),
    ('YЕS BANK Limited', 'yes_bank'),
    ('ІndusІnd', 'indusind'),
    ('ІndusMobile', 'indusind'),
])
def test_other_activated_aliases_fold_lookalikes(checked_in_brand_upload, label, group_id):
    result = brand.compare(label, UNRELATED, checked_in_brand_upload)
    assert result.coverage == brand.Coverage.COMPLETE
    assert tuple(group for group, _ in result.mismatches) == (group_id,)


@pytest.mark.parametrize(('title', 'package', 'group_id'), [
    (title, other_package, group_id)
    for title, _, group_id, _ in NEW_BANKS
    for _, other_package, other_group, _ in NEW_BANKS
    if group_id != other_group
])
def test_activated_bank_warns_with_another_banks_package(checked_in_brand_upload, title, package, group_id):
    from fixtures_apk_india import sample
    from shield.apps import apk
    from shield.contracts import Level

    result = brand.compare(title, package, checked_in_brand_upload)
    assert tuple(group for group, _ in result.mismatches) == (group_id,)
    assert result.exact_hits == ()
    report = apk.check_apk(sample(title, package).data)
    assert report.level == Level.LIKELY_SCAM
    assert sum(item.id == BRAND for item in report.evidence) == 1


@pytest.mark.parametrize('label', ['Yes', 'Yes Mobile', 'YESBANK', 'HDFCards', 'IndusIndigo'])
def test_activated_bank_aliases_require_whole_tokens(checked_in_brand_upload, label):
    assert brand.compare(label, UNRELATED, checked_in_brand_upload) == brand.Comparison(brand.Coverage.COMPLETE)


@pytest.mark.parametrize(('title', 'package', 'group_id'), [
    ('HDFC Bank', 'com.snapwork.hdfc', 'hdfc'),
    ('YES BANK', 'com.atomyes', 'yes_bank'),
    ('IndusInd Bank', 'com.fss.indus', 'indusind'),
])
def test_unverified_legacy_packages_remain_outside_every_group(checked_in_brand_upload, title, package, group_id):
    index = checked_in_brand_upload
    assert package not in brand._owner_rows(brand.OWNER_PATH.read_text())
    assert all(package not in group.packages for group in index)
    result = brand.compare(title, package, index)
    assert result.coverage == brand.Coverage.COMPLETE and result.exact_hits == ()
    assert tuple(group for group, _ in result.mismatches) == (group_id,)


@pytest.mark.parametrize(('label', 'package', 'warn'), [
    ('SBI Rewards KYC', UNRELATED, True),
    ('HDFC Rewards', UNRELATED, True),
    ('ЅВІ Rewards', UNRELATED, True),
    ((1, 0x7f010000), UNRELATED, True),
    ('Paytm Rewards', UNRELATED, True),
    ('SBI Rewards', 'in.example.phonepe.pay', True),
    ('SBI Rewards', 'in.example.sbix.update', True),
    ('KreditBee Rewards', UNRELATED, True),
    ('SBI Rewards', SBI_PACKAGE, False),
    ('YONO SBI', 'in.example.sbi.second', False),
    ('HDFC Rewards', 'in.example.hdfc.main', False),
    ('PhonePe Merchant', 'in.example.phonepe.merchant', False),
    ('KreditBee', 'in.example.kreditbee.main', False),
    ('PNB ONE', 'in.example.Version1', False),
    ('SBI Corporate', 'in.example.sbi.corporate', True),
    ('HDFC Cards', 'in.example.hdfc.cards', True),
    ('Union Rewards', UNRELATED, False),
    ('Mobile UPI Pay Wallet', UNRELATED, False),
    ('SBInternet', UNRELATED, False),
    ('S B I Rewards', UNRELATED, False),
    ('Guide for YONO SBI', UNRELATED, True),
    ('SBI and HDFC Payments', SBI_PACKAGE, True),
    ('Orvila Wallet', UNRELATED, False),
    ('PayFast', UNRELATED, False),
], ids=[*(f'A{i:02}' for i in range(1, 9)), *(f'B{i:02}' for i in range(1, 17))])
def test_upload_brand_matrix(isolated_brand_upload, label, package, warn):
    from fixtures_apk_india import sample
    from shield.apps import apk, apk_summary
    from shield.contracts import Effect, Level
    from test_gambling_content import resources

    extras = (('resources.arsc', resources('My SBI Rewards')),) if isinstance(label, tuple) else ()
    permissions = ('CAMERA', 'INTERNET') if label == 'PayFast' else ('INTERNET',)
    result = apk.analyse_apk(sample(label, package, permissions, extras=extras).data)
    report = result.report
    warnings = [row for row in report.evidence if row.id == BRAND]
    assert len(warnings) == int(warn)
    assert (report.level == Level.LIKELY_SCAM) == warn
    assert report.details.facts[-1] == apk_summary.brand_coverage_fact(brand.Coverage.COMPLETE)
    if warn:
        assert warnings[0].effect == Effect.DANGER and warnings[0].source == apk.BRAND_SOURCE
        assert 'phishing_impersonation' in result.categories
    else:
        assert all(e.effect != Effect.REASSURING for e in report.evidence)


@pytest.mark.parametrize(('case', 'coverage'), [
    ('missing_owner', brand.Coverage.NO_REFERENCE),
    ('invalid_owner', brand.Coverage.NO_REFERENCE),
    ('missing_rbi', brand.Coverage.NO_REFERENCE),
    ('invalid_rbi', brand.Coverage.NO_REFERENCE),
    ('missing_alias', brand.Coverage.NO_REFERENCE),
    ('provisional', brand.Coverage.INCOMPLETE),
    ('no_label', brand.Coverage.NO_METADATA),
    ('long_label', brand.Coverage.NO_METADATA),
], ids=[f'B{i:02}' for i in range(17, 25)])
def test_upload_abstains(isolated_brand_upload, monkeypatch, tmp_path, case, coverage):
    from fixtures_apk_india import sample
    from shield.apps import apk, apk_summary
    from test_apk import ids

    owner, aliases = isolated_brand_upload
    label = 'SBI Rewards'
    if case == 'missing_owner':
        owner.unlink()
    elif case == 'invalid_owner':
        owner.write_bytes(b'invalid')
    elif case == 'missing_rbi':
        apk.RBI_PATH.unlink()
    elif case == 'invalid_rbi':
        apk.RBI_PATH.write_bytes(b'invalid')
    elif case == 'missing_alias':
        aliases.unlink()
    elif case == 'provisional':
        seed_brands(monkeypatch, tmp_path, GROUPS, provisional=['in.example.union.mobile'])
        label = 'Union Bank Rewards'
    elif case == 'no_label':
        label = ''
    elif case == 'long_label':
        label += ' ' + 'a' * 512
    report = apk.check_apk(sample(label, UNRELATED).data)
    assert BRAND not in ids(report)
    assert report.details.facts[-1] == apk_summary.brand_coverage_fact(coverage)


@pytest.mark.parametrize(('title', 'package', 'group_id'), [
    ('PNB One BIZ', 'com.pnbcorp.fn', 'pnb'),
    ('IPPB Merchant', 'com.fss.indiapostpaymentbank_mpos', 'ippb'),
    *((title, package, group_id) for title, package, group_id, _ in NEW_BANKS),
])
def test_verified_listed_title_requires_exact_package(checked_in_brand_upload, title, package, group_id):
    from fixtures_apk_india import sample
    from shield.apps import apk
    from shield.contracts import Level

    # Store title and package ID only; no APK bytes from the original app.
    result = brand.compare(title, package, checked_in_brand_upload)
    assert result.exact_hits == (group_id,) and result.mismatches == ()
    listed = apk.check_apk(sample(title, package).data)
    unrelated = apk.check_apk(sample(title, UNRELATED).data)
    assert listed.level == Level.NO_WARNING_SIGNS
    assert all(item.id != BRAND for item in listed.evidence)
    assert unrelated.level == Level.LIKELY_SCAM
    assert sum(item.id == BRAND for item in unrelated.evidence) == 1


def test_catalogue_controls_sample_500_without_filtering_out_matches():
    from scripts.check_apk_brand_controls import check

    groups = json.loads(brand.ALIASES_PATH.read_text())['groups']
    rbi = [pair for group in groups for pair in group['rbi_pairs']]
    packages = {
        f'in.example.utilities.number{i}': {'metadata': {'categories': ['Utilities'], 'name': {'en-US': f'Note {i}'}}}
        for i in range(499)
    }
    packages['in.example.outside'] = {'metadata': {'categories': ['Utilities'], 'name': {'en-US': 'SBI Guide'}}}
    packages['in.example.finance'] = {'metadata': {'categories': ['Money'], 'name': {'en-US': 'PhonePe Guide'}}}
    contents = json.dumps({'repo': {'timestamp': 1}, 'packages': packages}).encode()
    result = check(contents, rbi)
    assert result['titles_checked'] == 500
    assert result['matches'] == [{'package': 'in.example.outside', 'title': 'SBI Guide', 'matches': ['sbi']}]


@pytest.mark.parametrize(('case', 'required'), [
    ('sms', {'brand_package_mismatch', 'sms'}),
    ('accessibility_sms', {'brand_package_mismatch', 'accessibility_sensitive'}),
    ('three_permissions', {'brand_package_mismatch', 'accessibility_sensitive', 'hidden_sensitive'}),
    ('signer_on_hit', {'signer_mismatch'}),
    ('catalogue', {'brand_package_mismatch', 'copycat'}),
    ('rbi_miss', {'brand_package_mismatch', 'label_package_mismatch', 'rbi_unlisted'}),
    ('answer', {'brand_package_mismatch', 'loan_answer'}),
    ('no_code', {'brand_package_mismatch', 'code_visibility'}),
    ('unreadable', {'apk_unreadable'}),
], ids=[f'C{i:02}' for i in range(1, 10)])
def test_brand_finding_preserves_independent_evidence(isolated_brand_upload, case, required):
    from fixtures_apk_india import sample
    from shield.apps import apk, catalog
    from shield.contracts import Effect, Level
    from test_apk import certificate_block, ids, save_list
    from test_apk_l1a import service

    label, package = 'SBI Rewards', UNRELATED
    options = {}
    kwargs = {}
    if case in {'sms', 'accessibility_sms', 'three_permissions'}:
        kwargs['permissions'] = ['READ_SMS']
    if case in {'accessibility_sms', 'three_permissions'}:
        kwargs['components'] = [service('BIND_ACCESSIBILITY_SERVICE')]
    if case == 'three_permissions':
        kwargs['permissions'] += ['RECEIVE_SMS', 'SYSTEM_ALERT_WINDOW']
    if case == 'signer_on_hit':
        package = SBI_PACKAGE
        cert, _ = certificate_block(2)
        _, listed_signer = certificate_block(1)
        kwargs['extras'] = [('META-INF/CERT.RSA', cert)]
        save_list(catalog.CATALOG_PATH, [{'package': package, 'label': label, 'signers_sha256': [listed_signer]}])
    if case == 'catalogue':
        save_list(catalog.CATALOG_PATH, [{'package': SBI_PACKAGE, 'label': label}])
    if case == 'rbi_miss':
        label = 'SBI Credit'
    if case == 'answer':
        options['loan_access'] = 'yes'
    if case == 'no_code':
        kwargs['strings'] = None
    payload = b'unreadable' if case == 'unreadable' else sample(label, package, **kwargs).data

    report = apk.check_apk(payload, **options)
    assert required <= {key.removeprefix('apps.') for key in ids(report)}
    assert report.level == (Level.CANT_JUDGE if case == 'unreadable' else Level.LIKELY_SCAM)
    if case == 'unreadable':
        assert 'coverage_brand_package' not in {fact.key for fact in report.details.facts}
    else:
        assert sum(e.id == BRAND for e in report.evidence) == int(BRAND.removeprefix('apps.') in required)
    if case == 'answer':
        assert next(e for e in report.evidence if e.id == 'apps.loan_answer').effect == Effect.CAUTION
    if case == 'three_permissions':
        item = next(e for e in report.evidence if e.id == 'apps.accessibility_sensitive')
        assert 'read SMS, receive SMS, and draw over other apps' in item.detail


def test_upload_partial_coverage_checks_ready_brands(isolated_brand_upload, monkeypatch, tmp_path):
    from fixtures_apk_india import sample
    from shield.apps import apk, apk_summary
    from shield.contracts import Level

    seed_brands(monkeypatch, tmp_path, GROUPS, provisional=['in.example.hdfc.main'])
    title = 'SBI and HDFC Rewards'
    exact_hit = apk.check_apk(sample(title, SBI_PACKAGE).data)
    mismatch = apk.check_apk(sample(title, 'in.example.hdfc.main').data)
    for report in (exact_hit, mismatch):
        coverage = report.details.facts[-1]
        assert coverage.key == 'coverage_brand_package' and coverage.status == 'ok'
        assert coverage.value == apk_summary.COV_BRAND_PARTIAL
    assert all(item.id != BRAND for item in exact_hit.evidence)
    assert mismatch.level == Level.LIKELY_SCAM
    assert sum(item.id == BRAND for item in mismatch.evidence) == 1


@pytest.mark.parametrize(('label', 'package', 'warn'), [
    ('SBI Corporate', UNRELATED, True),
    ('SBI Rewards', 'in.example.sbix.update', True),
    ('Union Rewards', UNRELATED, False),
    ('SB1 Rewards', UNRELATED, False),
    ('PNB ONE', 'in.example.version1', True),
], ids=['S01', 'S02', 'S03', 'S04', 'S05'])
def test_preregistered_limits(isolated_brand_upload, label, package, warn):
    from fixtures_apk_india import sample
    from shield.apps import apk
    from shield.contracts import Level

    report = apk.check_apk(sample(label, package).data)
    assert sum(item.id == BRAND for item in report.evidence) == int(warn)
    assert (report.level == Level.LIKELY_SCAM) == warn


def test_one_warning_preserves_support_for_every_ready_miss(isolated_brand_upload, monkeypatch):
    from fixtures_apk_india import sample
    from shield.apps import apk
    from shield.apps.apk_assessment import observations
    from shield.contracts import Level

    assessments = []
    combine = apk.combine_apk_assessment

    def record(*args, **kwargs):
        result = combine(*args, **kwargs)
        assessments.append(result)
        return result

    monkeypatch.setattr(apk, 'combine_apk_assessment', record)
    for title in ('SBI and HDFC Rewards', 'HDFC Rewards and SBI'):
        report = apk.check_apk(sample(title, UNRELATED).data)
        assert report.level == Level.LIKELY_SCAM
        finding, = [item for item in assessments[-1].ordered_findings if item.record.id == BRAND]
        assert finding.support == (
            observations('brand_label_claim', 'hdfc', 'sbi') | observations('brand_package_miss', 'hdfc', 'sbi')
        )
        assert finding.record.title == 'The app uses listed brand names with a package missing from their local references.'
