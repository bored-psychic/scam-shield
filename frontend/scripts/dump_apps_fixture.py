"""Regenerate frontend/src/lib/__fixtures__/apps.json: synthetic App lookup and questionnaire Reports, pure engine output, no model, no network.

Run from the repository root: .venv/bin/python frontend/scripts/dump_apps_fixture.py   (--check compares instead of writing)
The RBI copy is a synthetic two-line list in a temporary directory (never data/reference); tests/test_apps.py
test_lookup_frontend_fixtures_match_engine rebuilds each lookup fixture from the same list and compares it with this file.
"""
import argparse
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
from shield import apps                      # noqa: E402
from shield.apps import apk                  # noqa: E402

OUT = ROOT / 'frontend/src/lib/__fixtures__/apps.json'
# The synthetic RBI copy. "names" (D38) is every DLA name of the export; here the one listed app.
RBI_LIST = {'version': 1, 'apps': [{'package': 'org.example.lender', 'label': 'Example Lender'}], 'names': ['Example Lender']}
RBI_META = {'built_utc': '2026-11-07T12:00:00+00:00'}
ENGINE = 'Synthetic inputs; B1a pure engine output, no model inference'
RBI = 'Synthetic local RBI copy; pure engine output'
# (label, provenance, request, RBI copy: None = no file, 'list' = RBI_LIST, 'dated' = RBI_LIST + RBI_META)
CASES = [
    ('miss', ENGINE, {'kind': 'app', 'text': 'com.example.synthetic'}, None),
    ('suspicious', ENGINE, {'kind': 'apk', 'delivery_source': 'whatsapp', 'context': 'other'}, None),
    ('likely', ENGINE, {'kind': 'apk', 'delivery_source': 'whatsapp', 'context': 'kyc', 'file_name': 'Example KYC.apk'}, None),
    ('no-warning', ENGINE, {'kind': 'apk', 'delivery_source': 'play_store', 'context': 'other'}, None),
    ('unknown', ENGINE, {'kind': 'apk', 'delivery_source': 'unknown', 'context': 'unknown'}, None),
    ('rbi-listed', RBI, {'kind': 'app', 'text': 'Example Lender'}, 'list'),
    ('rbi-unlisted', RBI, {'kind': 'app', 'text': 'Other Example'}, 'list'),
    ('rbi-unlisted-lending', RBI, {'kind': 'app', 'text': 'Example Instant Loan'}, 'list'),   # D38: Likely scam
    ('rbi-package', RBI, {'kind': 'app', 'text': 'org.example.lender'}, 'list'),
    ('rbi-dated', RBI, {'kind': 'app', 'text': 'Example Lender'}, 'dated'),
]


def report(request, copy, folder):
    path = Path(folder) / f'rbi_{copy or "none"}.json'
    if copy:
        path.write_text(json.dumps(RBI_LIST))
    if copy == 'dated':
        path.with_suffix('.meta.json').write_text(json.dumps(RBI_META))
    with patch.object(apk, 'RBI_PATH', path):
        if request['kind'] == 'app':
            return apps.lookup(request['text'])
        return apps.questionnaire(request['delivery_source'], request['context'], request.get('file_name'))


def build():
    with tempfile.TemporaryDirectory() as folder:
        rows = [{'label': label, 'provenance': provenance, 'request': request,
                 'report': report(request, copy, folder).model_dump(mode='json')} for label, provenance, request, copy in CASES]
    return json.dumps(rows, indent=2, ensure_ascii=False) + '\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true')
    text = build()
    if parser.parse_args().check:
        same = OUT.read_text() == text
        print('apps.json:', 'matches' if same else 'DIFFERS')
        sys.exit(0 if same else 1)
    OUT.write_text(text)
    print(f'{len(CASES)} synthetic App fixtures written to {OUT.relative_to(ROOT)}')
