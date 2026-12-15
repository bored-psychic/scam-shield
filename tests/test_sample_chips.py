"""Lock the audited sample set used by the frontend."""
import hashlib
import json
import re
import socket
from copy import deepcopy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from shield import config
from shield.api.main import app

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / 'docs/demo'
FIXTURE = json.loads((DEMO / 'samples_by_level.json').read_text())
V2 = json.loads((DEMO / 'samples_by_level_v2.json').read_text())
V2_CANDIDATES = json.loads((DEMO / 'samples_by_level_candidates_v2.json').read_text())
CANDIDATES = json.loads((DEMO / 'samples_by_level_candidates.json').read_text())
OVERLAY = json.loads((DEMO / 'samples_by_level_overlay.json').read_text())
FRONTEND = json.loads((ROOT / 'frontend/src/lib/__fixtures__/samples_by_level.json').read_text())
# D37 (2026-11-21): the frontend fixture is now the v3 set. The UI set it replaced (v2 + the owner overlay) is archived byte for byte as
# samples_by_level_ui_v2.json, and the historical assertions that read the frontend fixture now read that archive.
PREVIOUS_UI = json.loads((DEMO / 'samples_by_level_ui_v2.json').read_text())
V3 = json.loads((DEMO / 'samples_by_level_v3.json').read_text())
V3_CANDIDATES = json.loads((DEMO / 'samples_by_level_candidates_v3.json').read_text())
V3_LEAKAGE = json.loads((DEMO / 'samples_by_level_leakage_v3.json').read_text())
# The locks follow the head this process loaded (config.text_head_choice), not the word "default" or the environment variable: since D51 an unset
# SHIELD_TEXT_HEAD loads RoBERTa. The chip files were recorded when MuRIL was the default, so their 'default' key holds MuRIL's values and 'baseline'
# the TF-IDF head's; both stay byte-locked. RoBERTa's measured values (level, score, risk_score, reasons) live in
# tests/fixtures/sample_chips_roberta.json, written by tests/capture_roberta_chips.py after reading every level against MuRIL's (D46, D49).
# Head-independent parts (RBI lines, QR codes) are still compared with the chip files' 'default' entries.
LOADED = config.text_head_choice()[0]
HEAD = {config.MURIL_KIND: 'default', config.ROBERTA_KIND: 'default', config.TEXT_MODEL_KIND: 'baseline'}[LOADED]
ROBERTA = LOADED == config.ROBERTA_KIND
ROBERTA_LOCKS_PATH = ROOT / 'tests/fixtures/sample_chips_roberta.json'


def locked(key, shipped):
    """The expected text-dependent result: the shipped head's from the chip files, or RoBERTa's recorded one."""
    return json.loads(ROBERTA_LOCKS_PATH.read_text())[key] if ROBERTA else shipped


def overlaid_fixture():
    expected = deepcopy(V2)
    next(c for c in expected['chips'] if c['id'] == OVERLAY['chip_id'])['request'].update(OVERLAY['request'])
    return expected


@pytest.fixture(scope='module')
def sample_client():
    from unittest.mock import patch

    def deny(*args, **kwargs):
        raise AssertionError('Sample regression checks must not use the network')

    with (patch.object(socket.socket, 'connect', deny),
          patch.object(socket.socket, 'connect_ex', deny),
          patch.object(socket.socket, 'sendto', deny),
          patch.object(socket, 'getaddrinfo', deny), TestClient(app) as client):
        yield client


def test_samples_frozen_selection():
    # Preserve the historical audit byte lock; allow only the independently locked overlay.
    assert hashlib.sha256((DEMO / 'samples_by_level.json').read_bytes()).hexdigest() == 'fab9ae6a2c20a476f0eed5e013921064edf998e875f8798328b243ebb87a2594'
    assert hashlib.sha256((DEMO / 'samples_by_level_ui_v2.json').read_bytes()).hexdigest() == '658df4b42a1c3d27f58adb7c1a656f75c8c8eed72d4633f4c862827c48459816'
    assert PREVIOUS_UI == overlaid_fixture()   # was FRONTEND == overlaid_fixture() until D37
    assert hashlib.sha256((DEMO / 'samples_by_level_candidates.json').read_bytes()).hexdigest() == FIXTURE['candidate_sha256']
    results = json.loads((DEMO / 'samples_by_level_default_results.json').read_text())
    chosen = {row['id']: row for row in FIXTURE['chips']}
    assert len(chosen) == len(FIXTURE['chips']) == 15
    empty = []
    for slot, measured in zip(CANDIDATES['slots'], results['slots'], strict=True):
        assert slot['id'] == measured['id']
        assert len(slot['candidates']) == len(measured['results']) == 2
        matches = [i for i, r in enumerate(measured['results']) if r['level'] == slot['intended_level']]
        if not matches:
            empty.append(slot['id'])
            assert slot['id'] not in chosen
            continue
        chip = chosen[slot['id']]
        assert chip['candidate_used'] == matches[0] + 1
        candidate = dict(slot['candidates'][matches[0]])
        assert chip['screenshot_fixture'] == candidate.pop('fixture', None)
        if slot['id'] == 'link_cant_judge':
            # Preserve the historical candidate and lock the owner's replacement independently.
            assert candidate == {'kind': 'auto', 'text': 'hxxps://bit[.]ly/DEMO1234'}
            candidate = {'kind': 'auto', 'text': 'hxxps://bit[.]ly/48Xn77a'}
        assert chip['request'] == candidate
        assert chip['expected']['default'] == measured['results'][matches[0]]
        assert not any(word in chip['label'].casefold() for word in ('safe', 'suspicious', 'likely scam', 'warning signs', 'judge'))
    assert empty == FIXTURE['empty_slots']


def test_samples_owner_overlay_scope():
    assert set(OVERLAY) == {'chip_id', 'request', 'authorized_by', 'date', 'results'}
    assert OVERLAY['chip_id'] == 'message_likely_scam_extra'
    assert OVERLAY['authorized_by'] == 'owner'
    assert OVERLAY['date'] == '2026-11-16'
    assert OVERLAY['request'] == {
        'display_name': 'Income Tax Department',
        'from_address': 'refund.itd.india@gmail.com',
        'attachment_names': ['Refund_Claim.html'],
    }
    assert set(OVERLAY['results']) == {'default', 'baseline'}
    changed = []
    assert {k: v for k, v in PREVIOUS_UI.items() if k != 'chips'} == {k: v for k, v in V2.items() if k != 'chips'}
    for original, actual in zip(V2['chips'], PREVIOUS_UI['chips'], strict=True):
        if original != actual:
            changed.append(original['id'])
            restored = deepcopy(actual)
            for field, value in OVERLAY['request'].items():
                assert field not in original['request']
                assert restored['request'].pop(field) == value
            assert restored == original
    assert changed == [OVERLAY['chip_id']]
    for result in OVERLAY['results'].values():
        assert set(result) == {'level', 'score', 'reasons'}
        assert result['level'] == 'likely_scam'


def test_samples_owner_overlay_measured_result(sample_client):
    chip = next(c for c in PREVIOUS_UI['chips'] if c['id'] == OVERLAY['chip_id'])   # D37 removed it from the page; kept from the archive
    response = sample_client.post('/api/check', json=chip['request'])
    assert response.status_code == 200
    report = response.json()
    reasons = [
        {'reason': reason, 'rule_ids': [e['id'] for e in report['evidence']
                                       if e['title'] == reason and e['id'].startswith('rule.')]}
        for reason in report['reasons']
    ]
    assert {k: report[k] for k in ('level', 'score')} | {'reasons': reasons} == locked('overlay', OVERLAY['results'][HEAD])
    evidence = {e['id']: e['title'] for e in report['evidence']}
    assert evidence['rule.email_freemail_brand'] == 'Says it is from Income Tax Department, but it was sent from a free gmail.com address.'
    assert evidence['rule.email_risky_attachment'] == 'An attachment has the .html extension. This type can carry a fake login page or malware.'
    assert {evidence['rule.email_freemail_brand'], evidence['rule.email_risky_attachment']} <= set(report['reasons'])


@pytest.mark.parametrize('chip', FIXTURE['chips'], ids=lambda chip: chip['id'])
def test_samples_measured_levels(sample_client, chip):
    payload = dict(chip['request'])
    if chip['screenshot_fixture']:
        image = ROOT / chip['screenshot_fixture']
        response = sample_client.post('/api/ocr?extract=upi', files={'image': ('synthetic.png', image.read_bytes(), 'image/png')})
        assert response.status_code == 200
        assert response.json()['upi_ids'] == [payload['text']]
    response = sample_client.post('/api/check', json=payload)
    assert response.status_code == 200
    assert {k: response.json()[k] for k in ('level', 'score')} == locked(f"v1:{chip['id']}", {k: chip['expected'][HEAD][k] for k in ('level', 'score')})


def test_v2_selection_and_preserved_scope():
    assert hashlib.sha256((DEMO / 'samples_by_level_v2.json').read_bytes()).hexdigest() == '6f9c97c93a47e3f8184a5e44ecea129979aaec743f231a977d4606d01bf63d80'
    assert hashlib.sha256((DEMO / 'samples_by_level_candidates_v2.json').read_bytes()).hexdigest() == V2['candidate_sha256']
    old = {c['id']: c for c in FIXTURE['chips']}
    assert [c['id'] for c in V2['chips']] == list(old)
    assert V2['empty_slots'] == FIXTURE['empty_slots']
    changed = set(V2_CANDIDATES['selected'])
    assert changed <= {'message_no_warning_signs', 'message_likely_scam', 'message_cant_judge', 'link_no_warning_signs', 'link_likely_scam'}
    for chip in V2['chips']:
        if chip['id'] not in changed:
            assert chip == old[chip['id']]
            continue
        slot = next(s for s in V2_CANDIDATES['slots'] if s['id'] == chip['id'])
        assert 3 <= len(slot['candidates']) <= 5
        candidate = slot['candidates'][chip['candidate_used'] - 1]
        assert chip['request'] == candidate['request']
        assert chip['provenance'] == candidate['provenance']
        assert chip['expected'] == candidate['expected']
        for row in slot['candidates']:
            assert row['provenance']['source'] in {'uci_sms_spam', 'tranco', 'ealvaradob'}
            assert row['provenance']['split'] in {'test', 'val'}
            assert row['provenance']['leakage']['tfidf_max'] < 0.8
            assert row['provenance']['leakage']['jaccard_max'] < 0.85
            assert all(r['level'] == slot['intended_level'] for r in row['expected'].values())
            assert 'http://' not in row['request']['text'].lower()
            assert 'https://' not in row['request']['text'].lower()
    assert {c['id'] for c in V2['chips'] if c != old[c['id']]} == changed


@pytest.mark.parametrize('chip', V2['chips'], ids=lambda chip: 'v2-' + chip['id'])
def test_v2_measured_levels(sample_client, chip):
    response = sample_client.post('/api/check', json=chip['request'])
    assert response.status_code == 200
    report = response.json()
    expected = locked(f"v2:{chip['id']}", chip['expected'][HEAD])
    assert report['level'] == expected['level']
    if 'provenance' in chip:
        assert {k: report[k] for k in ('level', 'score', 'risk_score', 'reasons')} == expected


@pytest.mark.parametrize('head', ['default', 'baseline'])
def test_v2_result_files_match_candidates(head):
    measured = json.loads((DEMO / f'samples_by_level_{head}_results_v2.json').read_text())
    assert measured == {'head': head, 'network': 'blocked', 'slots': [
        {'id': slot['id'], 'results': [row['expected'][head] for row in slot['candidates']]}
        for slot in V2_CANDIDATES['slots']]}


# ---- v3 (D37, 2026-11-21): hand-picked demo chips, one email box, SMS and Email rows, the QR sample ----
V3_TEXTS = {   # byte-for-byte copies of the owner's picks (and the fallback actually used)
    'message_no_warning_signs': {'kind': 'message', 'text': 'Rs 1,249.00 debited from A/c XX4821 on 18-11-26 to VPA zomato@icici (UPI Ref 633012874455). If this was not done by you, call the number printed on your debit card. -HDFC Bank'},
    'message_suspicious': {'kind': 'message', 'text': 'Please share the OTP you just received so I can confirm your delivery slot.'},
    'message_likely_scam': {'kind': 'message', 'text': 'SBI ALERT: Your YONO account is suspended. Update your PAN card now to avoid permanent block: https://sbi-yono-pan-update.top/login'},
    'message_cant_judge': {'kind': 'message', 'text': 'Ok'},   # the owner's replacement for "Thanks, will call you later." (No warning signs on both heads)
    'email_no_warning_signs': {'kind': 'email', 'subject': 'Your Swiggy order receipt', 'body': 'Thank you for ordering with Swiggy. Order #4821 from Meghana Foods, Rs 412.00 paid by UPI. Delivered at 8:42 PM.'},
    'email_suspicious': {'kind': 'email', 'subject': 'Confirm your order', 'body': 'Hi, please share the OTP you received so we can confirm your order delivery today.'},
    'email_likely_scam': {'kind': 'email', 'subject': 'Action required: Your SBI account will be suspended', 'body': 'Dear Customer, We detected unusual activity on your account. Verify your details within 24 hours to avoid suspension: https://sbi-secure-verify.top/login SBI Security Team'},
    'email_cant_judge': {'kind': 'message', 'text': 'Thanks!'},   # the stated fallback: subject "", body "Thanks!" takes the no-subject path
    # D38 (2026-11-21): the App lookup chips
    'app_listed_kreditbee': {'kind': 'app', 'text': 'KreditBee'},
    'app_listed_gocredit': {'kind': 'app', 'text': 'GoCredit'},
    'app_listed_stashfin': {'kind': 'app', 'text': 'Stashfin: Personal Loan, Bonds'},   # its Play Store title
    'app_unlisted_ganesh': {'kind': 'app', 'text': 'com.ganeshfast.personal.loan.app'},   # I4C takedown notice, May 2026 (The Week); not fetched
    'app_cant_judge': {'kind': 'app', 'text': 'Example Local Services'},   # unchanged from v2, now re-measured as a v3 slot
}
LEAKAGE_EXCEPTION = ('message_cant_judge', 2)   # the owner's one exception to the leakage gate (build_samples_v3.LEAKAGE_EXCEPTIONS)
V3_LABELS = {
    'message': {'sms': ['Bank debit alert', 'Delivery slot request', 'Account suspension alert', 'Short reply'],
                'email': ['Food order receipt', 'Order confirmation request', 'Account verification email', 'One-word reply']},
    'link': ['LIC website', 'Amazon account link', 'Shortened address'],
    'payment': ['Refund desk UPI ID', 'Refund PIN request', 'Personal UPI ID', 'UPI ID from a screenshot', 'Online store checkout QR', 'Betting site deposit QR'],
    'app': ['Loan app: KreditBee', 'Loan app: GoCredit', 'Loan app: Stashfin', 'Loan app: Ganesh Fast Personal Loan', 'Unlisted app name'],   # was ['Unlisted app name'] until D38
}
BANNED_LABEL = re.compile(r'\bsafe\b|suspicious|likely scam|warning signs|judge', re.I)


def v3_measure(client, request, fixture=None, media_type=None):
    if request['kind'] == 'qr':
        response = client.post('/api/qr', files={'image': ('qr-image', (ROOT / fixture).read_bytes(), media_type)})
        assert response.status_code == 200
        body = response.json()
        report = body['codes'][0]['report']
        return {k: report[k] for k in ('level', 'score', 'risk_score', 'reasons')}, body
    response = client.post('/api/check', json=request)
    assert response.status_code == 200
    report = response.json()
    return {k: report[k] for k in ('level', 'score', 'risk_score', 'reasons')}, report


def test_v3_frozen_files_and_frontend_fixture():
    sha = lambda name: hashlib.sha256((DEMO / name).read_bytes()).hexdigest()
    # D38 (2026-11-21) added the App lookup slots; the D37 hashes were 59a868eb... / bd3e3ba2... / 9a5b8c22... / e8eae55e... / 79a92bd9...
    # D49 (2026-12-10) dropped 'Asks for money or payment details' from the message_suspicious and email_suspicious chips (an OTP request is not a
    # payment ask), changing the two results files and the v3 set; the D38 hashes were 8e1bb50f... / da23a7e3... / 00a5e3e7...
    assert sha('samples_by_level_candidates_v3.json') == '3736f04299835b2d8aca0d0044e65ee4353a1fd62fd68aa6b18b00c669def840' == V3['candidate_sha256']
    assert sha('samples_by_level_default_results_v3.json') == 'e0dbd3c1d7ade634571728e415a89fd6f34151127830ed5b308727157489b335' == V3['results_sha256']['default']
    assert sha('samples_by_level_baseline_results_v3.json') == '3163d3cee35d00f23571d42a59853bd141e615b58f7fabc6f44e3f5085fa930a' == V3['results_sha256']['baseline']
    assert sha('samples_by_level_leakage_v3.json') == '07e7191946b0bac59569b95ff968076b7456544f60103edc45443f81781b908d' == V3['leakage_sha256']
    assert sha('samples_by_level_v3.json') == '5b606b5c994ac9b92700caa34a96d306bf1b51457470e17ceb4712ca9fc47a90'
    assert (ROOT / 'frontend/src/lib/__fixtures__/samples_by_level.json').read_bytes() == (DEMO / 'samples_by_level_v3.json').read_bytes()
    assert FRONTEND == V3
    for candidate in (c for slot in V3_CANDIDATES['slots'] for c in slot['candidates'] if 'fixture_sha256' in c):
        path = ROOT / candidate['screenshot_fixture']
        assert path.is_relative_to(ROOT / 'frontend')   # both QR chips' images ship with the page, copied byte for byte
        assert hashlib.sha256(path.read_bytes()).hexdigest() == candidate['fixture_sha256']
    assert 'hand-picked' in V3['selection'].lower() and 'not a performance sample' in V3['selection'] and 'after seeing their scores' in V3['selection']


def test_v3_chip_texts_labels_and_order():
    chips = {c['id']: c for c in V3['chips']}
    for chip_id, request in V3_TEXTS.items():
        assert chips[chip_id]['request'] == request
        assert json.dumps(chips[chip_id]['request'], ensure_ascii=False) == json.dumps(request, ensure_ascii=False)
    assert chips['email_cant_judge']['candidate_used'] == 2 and V3['fallbacks_used'] == ['email_cant_judge']
    assert chips['message_cant_judge']['candidate_used'] == 2 and V3['replacements_used'] == ['message_cant_judge']
    for chip in V3['chips']:
        assert not BANNED_LABEL.search(chip['label']), chip['label']
        if chip.get('message_kind') == 'email':
            r = chip['request']
            assert chip['box_text'] == (f"Subject: {r['subject']}\n\n{r['body']}" if r['kind'] == 'email' else r['text'])
    for tab, want in V3_LABELS.items():
        if tab == 'message':
            for kind, labels in want.items():
                assert [c['label'] for c in V3['chips'] if c['tab'] == tab and c['message_kind'] == kind] == labels
        else:
            assert [c['label'] for c in V3['chips'] if c['tab'] == tab] == want
    assert {c['id'] for c in V3['chips']}.isdisjoint(V3['removed'])
    assert V3['removed'] == ['message_likely_scam_extra', 'app_no_warning_signs', 'app_suspicious', 'app_likely_scam']
    assert V3['not_added'] == [] and V3['empty_slots'] == ['link_suspicious', 'payment_no_warning_signs']
    v2 = {c['id']: c for c in V2['chips']}
    for chip_id in V3['kept_from_v2']:
        assert chips[chip_id] == v2[chip_id]
    assert not [c for c in V3['chips'] if c['request']['kind'] == 'apk']
    shipped = [d for d in (ROOT / 'frontend').iterdir() if d.name not in ('node_modules', 'dist')]
    assert not [p for d in shipped for p in ([d] if d.is_file() else d.rglob('*')) if p.suffix.lower() == '.apk']


def test_v3_selection_rule_and_leakage():
    results = {h: json.loads((DEMO / f'samples_by_level_{h}_results_v3.json').read_text()) for h in ('default', 'baseline')}
    audit = {(c['slot'], c['candidate']): c for c in V3_LEAKAGE['candidates']}
    assert V3_LEAKAGE['candidate_sha256'] == V3['candidate_sha256']
    assert not any('data/real' in f['path'] for f in V3_LEAKAGE['compared'])
    assert [f['path'] for f in V3_LEAKAGE['compared']] == ['data/final/messages.csv', 'data/final/messages_aug.csv', 'data/final/urls.csv', 'data/collected/phones/pool.csv']
    chips = {c['id']: c for c in V3['chips']}
    for i, slot in enumerate(V3_CANDIDATES['slots']):
        measured = {h: results[h]['slots'][i]['results'] for h in results}
        assert all(results[h]['slots'][i]['id'] == slot['id'] for h in results)
        eligible = [n for n in range(1, len(slot['candidates']) + 1)
                    if all(measured[h][n - 1]['level'] in slot['targets'] for h in measured)
                    and (audit[(slot['id'], n)]['pass'] or (slot['id'], n) == LEAKAGE_EXCEPTION)]
        if not eligible:
            assert slot['id'] not in chips and slot['id'] in {n['id'] for n in V3['not_added']}
            continue
        chip, used = chips[slot['id']], eligible[0]
        candidate = slot['candidates'][used - 1]
        assert chip['candidate_used'] == used and chip['label'] == candidate['label'] and chip['request'] == candidate['request']
        assert chip['expected'] == {h: measured[h][used - 1] for h in measured}
        if (slot['id'], used) == LEAKAGE_EXCEPTION:
            # The one owner exception: "Ok" fails the audit (it normalises to training rows), and its Can't judge comes from the too-little-text rule
            # on both heads, with no score: no trained model scores it. The FAIL stays on record.
            assert not chip['leakage']['pass'] and chip['leakage']['normalised_exact_matches'] > 0 and 'owner_exception' in chip['leakage']
            assert all(chip['expected'][h] == {'level': 'cant_judge', 'score': None, 'risk_score': None, 'reasons': ['Too little text to judge']}
                       for h in ('default', 'baseline'))
            continue
        assert 'owner_exception' not in chip['leakage']
        assert chip['leakage']['pass'] and chip['leakage']['tfidf_max'] < .8 and chip['leakage']['jaccard_max'] < .85
        assert chip['leakage']['exact_matches'] == chip['leakage']['normalised_exact_matches'] == 0
        assert all(m[used - 1]['level'] in slot['targets'] for m in measured.values())
    assert [c['id'] for c in V3['chips'] if 'owner_exception' in c.get('leakage', {})] == [LEAKAGE_EXCEPTION[0]]
    # the misses and replacements, as measured
    for h in results:
        assert [r['level'] for r in results[h]['slots'][3]['results']] == ['no_warning_signs', 'cant_judge']   # SMS "Thanks, will call you later." -> "Ok"
        assert [r['level'] for r in results[h]['slots'][8]['results']] == ['cant_judge']                 # betting site deposit QR, target now cant_judge
        assert [r['level'] for r in results[h]['slots'][7]['results']] == ['no_warning_signs', 'cant_judge']   # email Brief reply -> fallback
    assert V3_CANDIDATES['slots'][8]['targets'] == ['cant_judge'] and 'must be flagged' in V3_CANDIDATES['slots'][8]['target_note']
    qr = chips['payment_qr_merchant']['expected']['default']['qr']
    assert qr['payloads_masked'][0].startswith('upi://pay?pa=am****@rapl&') and 'amazon@' not in json.dumps(V3)
    assert '[redacted]' in qr['payloads_masked'][0]
    bet = chips['payment_qr_gambling']['expected']['default']['qr']
    assert bet['payloads_masked'] == ['upi://pay?pa=70********@mairtel&pn=PG&tn=[redacted]&am=499.09&cu=INR']
    for chip_id in ('payment_qr_merchant', 'payment_qr_gambling'):   # the UPI user part is masked after its first two characters, on both heads
        for h in ('default', 'baseline'):
            assert re.match(r'upi://pay\?pa=[^&@*]{2}\*+@[A-Za-z]+&', chips[chip_id]['expected'][h]['qr']['payloads_masked'][0])


@pytest.mark.parametrize('head', ['default', 'baseline'])
def test_v3_result_files_shape(head):
    measured = json.loads((DEMO / f'samples_by_level_{head}_results_v3.json').read_text())
    assert measured['head'] == head and measured['network'] == 'blocked' and measured['candidate_sha256'] == V3['candidate_sha256']
    assert [s['id'] for s in measured['slots']] == [s['id'] for s in V3_CANDIDATES['slots']]
    assert [len(s['results']) for s in measured['slots']] == [len(s['candidates']) for s in V3_CANDIDATES['slots']]


V3_MEASURABLE = [(slot['id'], n, c) for slot in V3_CANDIDATES['slots'] for n, c in enumerate(slot['candidates'], 1)
                 if c['request']['kind'] != 'qr' or c['screenshot_fixture'].startswith('frontend/')]


@pytest.mark.parametrize('slot_id, n, candidate', V3_MEASURABLE, ids=lambda v: v if isinstance(v, str) else None)
def test_v3_candidates_measured_offline(sample_client, slot_id, n, candidate):
    """Every v3 candidate with a tracked input is re-measured, network blocked: text through /api/check, the QR chip through /api/qr."""
    measured, _ = v3_measure(sample_client, candidate['request'], candidate.get('screenshot_fixture'), candidate.get('media_type'))
    results = json.loads((DEMO / f'samples_by_level_{HEAD}_results_v3.json').read_text())
    recorded = next(s for s in results['slots'] if s['id'] == slot_id)['results'][n - 1]
    assert measured == locked(f'v3c:{slot_id}:{n}', {k: recorded[k] for k in ('level', 'score', 'risk_score', 'reasons')})


@pytest.mark.parametrize('chip', [c for c in V3['chips'] if 'leakage' in c], ids=lambda chip: 'v3-' + chip['id'])
def test_v3_measured_levels(sample_client, chip):
    fixture = chip['screenshot_fixture']
    measured, body = v3_measure(sample_client, chip['request'], fixture,
                                None if not fixture else 'image/jpeg' if fixture.endswith('.jpg') else 'image/png')
    expected = chip['expected'][HEAD]
    assert measured == locked(f"v3:{chip['id']}", {k: expected[k] for k in ('level', 'score', 'risk_score', 'reasons')})
    if chip['request']['kind'] == 'qr':
        assert len(body['codes']) == expected['qr']['codes'] == 1
        assert [c['kind'] for c in body['codes']] == expected['qr']['kinds'] and body['coverage'] == expected['qr']['coverage']


# ---- D38 (2026-11-21): the App lookup chips lock their RBI line too (a listed name and a non-lending miss are both Can't judge) ----
RBI_LISTED_LINE = "Recognised: listed in RBI's directory of lending apps deployed by regulated entities."
RBI_MISSING_LINE = "Not found in the supplied RBI copy. RBI's directory lists digital lending apps only; an unlisted loan app is a major warning sign."
D38_REASON = "Not found in RBI's directory of digital lending apps."
D38_DETAIL = "RBI asks borrowers to check this directory before using a loan app; an unlisted loan app is a major warning sign."
APP_CHIPS = [c for c in V3['chips'] if c['tab'] == 'app']
LISTED = {'level': 'cant_judge', 'score': None, 'risk_score': None, 'reasons': ['Not in our list yet'], 'rbi': RBI_LISTED_LINE}
APP_EXPECTED = {   # per chip, the same on both heads
    'app_listed_kreditbee': LISTED, 'app_listed_gocredit': LISTED, 'app_listed_stashfin': LISTED,
    'app_unlisted_ganesh': {'level': 'likely_scam', 'score': None, 'risk_score': None, 'reasons': [D38_REASON], 'rbi': RBI_MISSING_LINE},
    'app_cant_judge': {'level': 'cant_judge', 'score': None, 'risk_score': None, 'reasons': ['Not in our list yet'], 'rbi': RBI_MISSING_LINE},
}


def test_v3_app_chips_rbi_status_locked():
    assert [c['id'] for c in APP_CHIPS] == list(APP_EXPECTED)
    assert 'app_cant_judge' not in V3['kept_from_v2']   # moved into a measured v3 slot, same request as v2
    assert next(c for c in V2['chips'] if c['id'] == 'app_cant_judge')['request'] == V3_TEXTS['app_cant_judge']
    for chip in APP_CHIPS:
        assert chip['request']['kind'] == 'app' and chip['leakage']['pass']
        for head in ('default', 'baseline'):
            assert chip['expected'][head] == APP_EXPECTED[chip['id']]


def test_v3_ganesh_candidate_source_recorded_not_fetched():
    slot = next(s for s in V3_CANDIDATES['slots'] if s['id'] == 'app_unlisted_ganesh')
    candidate = slot['candidates'][0]
    assert slot['targets'] == ['likely_scam'] and candidate['label'] == 'Loan app: Ganesh Fast Personal Loan'
    assert candidate['source'] == {'note': 'I4C takedown notice, May 2026, as reported by The Week',
                                   'url': 'https://www.theweek.in/news/biz-tech/2026/05/12/digital-loan-app-scams-crackdown.amp.html',
                                   'fetched': False}
    assert 'GANESH LEASFIN' in candidate['description'] and 'LoanVestra' in candidate['description'] and 'not fetched' in candidate['description']


@pytest.mark.parametrize('chip', APP_CHIPS, ids=lambda chip: 'rbi-' + chip['id'])
def test_v3_app_chips_rbi_measured(sample_client, chip):
    response = sample_client.post('/api/check', json=chip['request'])
    assert response.status_code == 200
    report = response.json()
    assert next(f['value'] for f in report['details']['facts'] if f['key'] == 'rbi') == chip['expected'][HEAD]['rbi']
    d38 = [e for e in report['evidence'] if e['id'] == 'apps.rbi_unlisted_lending']
    if chip['id'] == 'app_unlisted_ganesh':
        assert [(e['effect'], e['title'], e['detail']) for e in d38] == [('danger', D38_REASON, D38_DETAIL)]
        assert next(f['value'] for f in report['details']['facts'] if f['key'] == 'lending_words') == 'loan'
    else:
        assert d38 == []
