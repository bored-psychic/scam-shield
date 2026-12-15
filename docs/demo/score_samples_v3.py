"""Measure the frozen v3 sample candidates on one text head, offline, and write that head's results file.

Run from the repository root, once per head:
    SHIELD_TEXT_HEAD=muril .venv/bin/python docs/demo/score_samples_v3.py     # MuRIL -> samples_by_level_default_results_v3.json
    SHIELD_TEXT_HEAD=baseline .venv/bin/python docs/demo/score_samples_v3.py
The 'default' files hold MuRIL's values: they were recorded when MuRIL was the default head. Since D51 the default is RoBERTa, whose chip values
live in tests/fixtures/sample_chips_roberta.json (tests/capture_roberta_chips.py); with RoBERTa loaded this script refuses to run.
--check compares a fresh measurement with the results file on disk instead of writing it.

Text candidates go through POST /api/check exactly as the page sends them; QR candidates through POST /api/qr (the first decoded code is the
measured one); an App lookup also records its RBI line (D38). Sockets are blocked for the whole run: no link in a candidate or decoded from a QR is ever fetched, and no live check runs.
The QR payload is decoded locally by shield.qr.reader (the same reader the API uses) and recorded with the UPI ID's user part masked
(first two characters kept, the handle kept) and per-session transaction identifiers (tid, tr, tn) redacted.
"""
import argparse
import hashlib
import json
import re
import socket
import sys
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = ROOT / 'docs/demo/samples_by_level_candidates_v3.json'
REDACT = ('tid', 'tr', 'tn')


def deny(*args, **kwargs):
    raise AssertionError('Outbound network forbidden during the v3 sample measurement')


def mask_upi(value):
    return re.sub(r'([A-Za-z0-9._-]+)@([A-Za-z][A-Za-z0-9]*)',
                  lambda m: m.group(1)[:2] + '*' * max(len(m.group(1)) - 2, 0) + '@' + m.group(2), value)


def masked_payload(payload):
    """The decoded QR text with the UPI ID masked and transaction identifiers redacted; the query is kept in its raw, undecoded form otherwise."""
    if payload is None:
        return None
    if not payload.lower().startswith('upi:') or '?' not in payload:
        return mask_upi(payload)
    head, query = payload.split('?', 1)
    parts = []
    for pair in query.split('&'):
        key, _, value = pair.partition('=')
        if key in REDACT:
            value = '[redacted]'
        elif key == 'pa':
            value = mask_upi(unquote(value))
        parts.append(f'{key}={value}')
    return head + '?' + '&'.join(parts)


def measure(client, candidate):
    request = candidate['request']
    if request['kind'] == 'qr':
        from shield.qr.reader import read_qr
        data = (ROOT / candidate['screenshot_fixture']).read_bytes()
        assert hashlib.sha256(data).hexdigest() == candidate['fixture_sha256']
        decoded = read_qr(data)
        response = client.post('/api/qr', files={'image': ('qr-image', data, candidate['media_type'])})
        assert response.status_code == 200, response.status_code
        body = response.json()
        assert body['codes'], 'no QR code decoded'
        report = body['codes'][0]['report']
        return {k: report[k] for k in ('level', 'score', 'risk_score', 'reasons')} | {'qr': {
            'codes': len(body['codes']), 'kinds': [c['kind'] for c in body['codes']], 'coverage': body['coverage'],
            'payloads_masked': [masked_payload(p) for p in decoded['payloads']]}}
    response = client.post('/api/check', json=request)
    assert response.status_code == 200, response.status_code
    report = response.json()
    measured = {k: report[k] for k in ('level', 'score', 'risk_score', 'reasons')}
    if request['kind'] == 'app':   # D38: the App lookup's RBI line separates a listed name from a miss at the same level
        measured['rbi'] = next(f['value'] for f in report['details']['facts'] if f['key'] == 'rbi')
    return measured


def run():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true', help='compare with the results file instead of writing it')
    args = parser.parse_args()
    from shield import config
    kind = config.text_head_choice()[0]   # the head this process loads, not the environment variable
    if kind == config.ROBERTA_KIND:
        sys.exit('RoBERTa is loaded (the default since D51): set SHIELD_TEXT_HEAD=muril or baseline. RoBERTa chip values: tests/capture_roberta_chips.py')
    head = 'baseline' if kind == config.TEXT_MODEL_KIND else 'default'
    raw = CANDIDATES.read_bytes()
    source = json.loads(raw)
    with (patch.object(socket.socket, 'connect', deny), patch.object(socket.socket, 'connect_ex', deny),
          patch.object(socket.socket, 'sendto', deny), patch.object(socket, 'getaddrinfo', deny)):
        from fastapi.testclient import TestClient
        from shield.api.main import app
        with TestClient(app) as client:
            slots = [{'id': slot['id'], 'results': [measure(client, c) for c in slot['candidates']]} for slot in source['slots']]
    result = {'candidate_sha256': hashlib.sha256(raw).hexdigest(), 'head': head, 'network': 'blocked', 'slots': slots}
    path = ROOT / f'docs/demo/samples_by_level_{head}_results_v3.json'
    text = json.dumps(result, indent=2, ensure_ascii=False) + '\n'
    if args.check:
        same = path.read_text() == text
        print(f'{path.name}: {"matches" if same else "DIFFERS"}')
        sys.exit(0 if same else 1)
    path.write_text(text)
    for slot in slots:
        print(slot['id'], [(r['level'], r['score'], r['risk_score']) for r in slot['results']])


if __name__ == '__main__':
    run()
