"""L1b: synthetic manifest bytes and supplied answers only; no real APKs."""
import itertools
import json
from typing import get_args

import pytest
from fastapi.testclient import TestClient

from test_apk import archive, ids, local_lists, save_list
from test_apk_l1a import REF, binary_tree, launcher, node, xml
from test_api import network_gate
from dex_helpers import dex
from shield.api import main as api
from shield.apps import advice, apk, gambling
from shield.apps.context import AppInputError, Answers, DeliverySource, INVALID_APP_FIELDS
from shield.apps.engine import lookup, questionnaire
from shield.contracts import Effect, Level, Report
from dex_helpers import MINIMAL_DEX


def sample(label='Example Client', package='com.example.client', permissions=(), *, dex=MINIMAL_DEX):
    return archive(binary_tree(node('manifest', {'package': package}, [
        node('uses-sdk', {'minSdkVersion': '23', 'targetSdkVersion': '35'}),
        *[node('uses-permission', {'name': 'android.permission.' + p}) for p in permissions],
        node('application', {'label': label, 'icon': REF}, [launcher()]),
    ])), dex=dex)


@pytest.mark.parametrize('text,warning', [
    ('Betting Club', True), ('com.example.bet', True), ('Bet365', True),
    ('Satta', True), ('MATKA', True), ('Teen Patti', True), ('teenpatti', True),
    ('com.example.teen_patti', True), ('Colour Prediction', True), ('colorPrediction', True),
    ('colourprediction', True), ('Rummy Cash', True), ('Rummy Earn', True),
    ('CashRummy', True), ('rummycash', True), ('Casino', True), ('Jackpot', True),
    ('Lottery', True), ('Aviator', True), ('Crash Game', True), ('crashgame', True),
    ('Ｂｅｔｔｉｎｇ Club', True), ('com.example.BetClub', True),
    ('Example Client', False), ('Alphabet', False), ('Beta Reader', False),
    ('Better Notes', False), ('Betty', False), ('com.example.alphabet', False),
    ('Rummy Culture book app', False), ('Rummy Rules', False), ('Cash Ledger', False),
    ('Earn Rewards', False), ('Colour Palette', False), ('Crash Reporter', False),
    ('Teen Notebook', False), ('Patti Notes', False), ('Casinoid', False),
    ('Jackpottery', False), ('Lotterybook', False), ('color predictable', False),
    ('ébet', False), ('beté', False),
])
def test_keyword_matrix_lookup_and_manifest(text, warning):
    with network_gate() as attempts:
        named = lookup(text)
        uploaded = apk.check_apk(sample(label=text))
    assert attempts == []
    assert named.level == (Level.SUSPICIOUS if warning else Level.CANT_JUDGE)
    assert uploaded.level == (Level.SUSPICIOUS if warning else Level.NO_WARNING_SIGNS)
    for report in (named, uploaded):
        assert ('apps.gambling_keywords' in ids(report)) == warning
        assert report.schema_version == '6' and report.score is report.risk_score is None
        assert Report.model_validate_json(report.model_dump_json()) == report
        if warning:
            finding = next(e for e in report.evidence if e.id == 'apps.gambling_keywords')
            assert finding.effect == Effect.CAUTION and 'not proof' in finding.detail


@pytest.mark.parametrize('package,label', [
    ('com.example.bet', 'Example Client'), ('com.example.client', 'Teen Patti'),
    ('com.example.rummy', 'Cash Club'),
])
def test_package_and_label_clues(package, label):
    assert apk.check_apk(sample(label, package)).level == Level.SUSPICIOUS


def test_resource_label_does_not_invent_a_keyword():
    assert 'apps.gambling_keywords' not in ids(apk.check_apk(archive(xml(app={'label': REF}))))
    # Keywords in a raw unrecognised URL/path or optional filename are not app identity.
    assert lookup('https://example.invalid/casino.apk').level == Level.CANT_JUDGE
    assert questionnaire('website', 'other', 'Casino.apk').level == Level.NO_WARNING_SIGNS
    assert not gambling.has_keywords('x' * 8192 + ' casino')


@pytest.mark.parametrize('source', get_args(DeliverySource))
@pytest.mark.parametrize('gambling_label', [False, True])
def test_source_combination_only_with_gambling(source, gambling_label):
    data = sample('Casino' if gambling_label else 'Example Client')
    r = apk.check_apk(data, Answers(delivery_source=source, context='other'))
    combined = gambling_label and source in ('whatsapp', 'telegram', 'external_link')
    expected = (Level.LIKELY_SCAM if combined else Level.SUSPICIOUS
                if gambling_label or source in ('message', 'whatsapp', 'telegram', 'external_link')
                else Level.NO_WARNING_SIGNS)
    assert r.level == expected
    assert ('apps.gambling_source' in ids(r)) == combined
    assert ('apps.delivery' in ids(r)) == (source in ('message', 'whatsapp', 'telegram', 'external_link'))


CHOICES = (None, 'no', 'not_sure', 'yes')


@pytest.mark.parametrize('values', list(itertools.product(CHOICES, repeat=3)))
@pytest.mark.parametrize('base', ['benign', 'suspicious', 'likely', 'non-app'])
def test_optional_answers_raise_combined_upload_once_each(base, values):
    loan, deposit, fee = values
    permissions = () if base == 'benign' else ('READ_SMS',)
    data = b'not an apk' if base == 'non-app' else sample(permissions=permissions)
    context = 'kyc' if base == 'likely' else 'other'
    answers = Answers(delivery_source='play_store', context=context,
                      loan_access=loan, deposit_to_play=deposit, advance_fee=fee)
    r = apk.check_apk(data, answers)
    if base == 'non-app':
        assert r == apk.unreadable(apk.NOT_APP)
        return
    levels = (Level.NO_WARNING_SIGNS, Level.SUSPICIOUS, Level.LIKELY_SCAM)
    start = {'benign': 0, 'suspicious': 1, 'likely': 2}[base]
    assert r.level == levels[min(2, start + values.count('yes'))]
    for value, key in zip(values, ('loan_answer', 'deposit_answer', 'advance_fee_answer')):
        assert ('apps.' + key in ids(r)) == (value == 'yes')
        assert sum(e.id == 'apps.' + key for e in r.evidence) == int(value == 'yes')


@pytest.mark.parametrize('values', list(itertools.product(CHOICES, repeat=3)))
def test_answer_only_questionnaire_stacking_and_omission(values):
    r = questionnaire('play_store', 'other', loan_access=values[0],
                      deposit_to_play=values[1], advance_fee=values[2])
    assert r.level == (Level.NO_WARNING_SIGNS, Level.SUSPICIOUS, Level.LIKELY_SCAM)[min(2, values.count('yes'))]
    if 'yes' not in values:
        assert r == questionnaire('play_store', 'other')


@pytest.mark.parametrize('field', ['deposit_to_play', 'advance_fee'])
@pytest.mark.parametrize('value', ['yes', 'no', 'not_sure'])
def test_json_and_answer_only_multipart_fields(field, value):
    c = TestClient(api.app)
    fields = {field: value}
    with network_gate() as attempts:
        responses = [
            c.post('/api/check', json={'kind': 'apk', 'delivery_source': 'play_store', 'context': 'other', **fields}),
            c.post('/api/check?kind=apk', files={'apk': ('synthetic.apk', sample()),
                   'metadata': (None, json.dumps(fields), 'application/json')}),
            c.post('/api/check?kind=apk', files={'apk': ('synthetic.apk', sample()),
                   'metadata': (None, json.dumps({'delivery_source': 'play_store', 'context': 'other', **fields}), 'application/json')}),
        ]
    assert attempts == []
    for response in responses:
        assert response.status_code == 200
        assert response.json()['level'] == ('suspicious' if value == 'yes' else 'no_warning_signs')
        assert response.json()['schema_version'] == '6'


@pytest.mark.parametrize('field', ['deposit_to_play', 'advance_fee'])
@pytest.mark.parametrize('value', [None, True, False, 1, [], {}, '', 'YES', 'PRIVATE_MARKER'])
def test_invalid_answers_have_fixed_errors(field, value):
    c = TestClient(api.app)
    fields = {field: value}
    responses = [
        c.post('/api/check', json={'kind': 'apk', 'delivery_source': 'play_store', 'context': 'other', **fields}),
        c.post('/api/check?kind=apk', files={'apk': ('synthetic.apk', sample()),
               'metadata': (None, json.dumps(fields), 'application/json')}),
    ]
    for response in responses:
        assert (response.status_code, response.json()) == (422, {'detail': INVALID_APP_FIELDS})
    if value is not None:
        with pytest.raises(AppInputError, match=INVALID_APP_FIELDS):
            questionnaire('play_store', 'other', **fields)


@pytest.mark.parametrize('kind', ['app', 'auto', 'message', 'link', 'email', 'upi_id', 'payment_request', 'payment_proof', 'qr'])
@pytest.mark.parametrize('field', ['deposit_to_play', 'advance_fee'])
def test_app_fields_rejected_on_other_kinds(kind, field):
    response = TestClient(api.app).post('/api/check', json={'kind': kind, 'text': 'Example', field: 'yes'})
    assert (response.status_code, response.json()) == (422, {'detail': INVALID_APP_FIELDS})


def test_partial_questionnaires_and_query_fields_stay_rejected():
    c = TestClient(api.app)
    for metadata in ({'delivery_source': 'telegram', 'deposit_to_play': 'yes'},
                     {'file_name': 'Example.apk', 'advance_fee': 'yes'}, {'deposit_to_play': 'yes', 'extra': 'PRIVATE_MARKER'}):
        r = c.post('/api/check?kind=apk', files={'apk': ('synthetic.apk', sample()),
                   'metadata': (None, json.dumps(metadata), 'application/json')})
        assert (r.status_code, r.json()) == (422, {'detail': INVALID_APP_FIELDS})
    for suffix in ('&deposit_to_play=yes', '&advance_fee=yes'):
        r = c.post('/api/check?kind=apk' + suffix, files={'apk': ('synthetic.apk', sample())})
        assert (r.status_code, r.json()) == (422, {'detail': INVALID_APP_FIELDS})


def test_rbi_recognition_never_cancels_gambling_or_answers():
    save_list(apk.RBI_PATH, [{'package': 'com.example.casino', 'label': 'Casino'}])
    for query in ('com.example.casino', 'Casino', 'https://play.google.com/store/apps/details?id=com.example.casino'):
        r = lookup(query)
        assert r.level == Level.SUSPICIOUS and 'apps.gambling_keywords' in ids(r)
        assert next(f.value for f in r.details.facts if f.key == 'rbi') == advice.RBI_RECOGNISED
        assert all(e.title != 'No warning signs found' for e in r.evidence)
    r = apk.check_apk(sample('Casino', 'com.example.casino'), deposit_to_play='yes')
    assert r.level == Level.LIKELY_SCAM
    assert next(f.value for f in r.details.facts if f.key == 'rbi') == advice.RBI_RECOGNISED


def test_non_app_http_and_all_answers_remain_cant_judge():
    response = TestClient(api.app).post('/api/check?kind=apk', files={'apk': ('synthetic.apk', b'bad'),
        'metadata': (None, json.dumps({'delivery_source': 'telegram', 'context': 'kyc', 'loan_access': 'yes',
                                      'deposit_to_play': 'yes', 'advance_fee': 'yes'}), 'application/json')})
    assert response.status_code == 200 and Report.model_validate(response.json()) == apk.unreadable(apk.NOT_APP)


def test_keywords_do_not_read_code_and_do_not_expose_matching_text(monkeypatch, caplog):
    data = archive(xml(app={'label': 'Casino PRIVATE_MARKER'}),
                   extras=[('classes.dex', dex(['synthetic string'])), ('assets/casino.bin', b'not read')])
    import zipfile
    original = zipfile.ZipFile.open
    opened = []
    def member(self, info, *args, **kwargs):
        opened.append(info.filename)
        assert info.filename == 'AndroidManifest.xml'
        return original(self, info, *args, **kwargs)
    monkeypatch.setattr(zipfile.ZipFile, 'open', member)
    with network_gate() as attempts:
        r = apk.check_apk(data, deposit_to_play='yes')
    assert attempts == [] and opened == ['AndroidManifest.xml']
    assert r.level == Level.LIKELY_SCAM
    assert all('PRIVATE_MARKER' not in e.model_dump_json() for e in r.evidence)
    assert 'PRIVATE_MARKER' not in caplog.text
    assert 'apps.gambling_keywords' in ids(r) and 'apps.deposit_answer' in ids(r)
