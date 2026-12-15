"""Build the v3 chip set from the frozen candidates, both heads' results and the leakage audit, and copy it to the frontend fixture.

Run from the repository root after score_samples_v3.py (both heads) and audit_samples_v3.py:
    .venv/bin/python docs/demo/build_samples_v3.py            # writes docs/demo/samples_by_level_v3.json and the frontend fixture
    .venv/bin/python docs/demo/build_samples_v3.py --check    # compares instead of writing
Rule: in each slot the first candidate (primary, then the stated fallback or the owner's replacement) that lands on a target level on BOTH heads
and passes the leakage audit is used; a slot with none is not added. The only exception to the leakage gate is listed in LEAKAGE_EXCEPTIONS,
decided by the owner after the audit; the audit's FAIL is kept in the chip's leakage record. Link and payment chips that this set does not change are copied from samples_by_level_v2.json.
D38 (2026-11-21): the App lookup chips are v3 slots, measured on both heads like the rest; "Unlisted app name" (app_cant_judge) moved from the
v2 copy into a slot, with the same request, so its result is re-measured and locked here.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / 'docs/demo'
OUT = DEMO / 'samples_by_level_v3.json'
FRONTEND = ROOT / 'frontend/src/lib/__fixtures__/samples_by_level.json'
KEPT_FROM_V2 = ['link_no_warning_signs', 'link_likely_scam', 'link_cant_judge',
                'payment_suspicious', 'payment_likely_scam', 'payment_cant_judge', 'payment_suspicious_extra']
LEAKAGE_EXCEPTIONS = {
    ('message_cant_judge', 2): ('Owner exception, 2026-11-21: "Ok" normalises to the same text as 4 training rows, but its Can\'t judge comes from the '
                                'too-little-text rule on both heads (no score); no trained model scores it.'),
}
EMPTY_LEVEL_SLOTS = ['message_cant_judge', 'link_suspicious', 'payment_no_warning_signs']
REMOVED = ['message_likely_scam_extra', 'app_no_warning_signs', 'app_suspicious', 'app_likely_scam']
SELECTION = ('Hand-picked by the owner on 2026-11-21 after trying candidates in the app. For demonstration only, not a performance sample: '
             'the Suspicious picks were made after seeing their scores.')


def score(value):
    return 'no score' if value is None else f'score {value}'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build():
    candidates = json.loads((DEMO / 'samples_by_level_candidates_v3.json').read_text())
    results = {h: json.loads((DEMO / f'samples_by_level_{h}_results_v3.json').read_text()) for h in ('default', 'baseline')}
    leakage = json.loads((DEMO / 'samples_by_level_leakage_v3.json').read_text())
    v2 = {c['id']: c for c in json.loads((DEMO / 'samples_by_level_v2.json').read_text())['chips']}
    candidate_sha = sha(DEMO / 'samples_by_level_candidates_v3.json')
    assert all(r['candidate_sha256'] == candidate_sha and r['network'] == 'blocked' for r in results.values())
    assert leakage['candidate_sha256'] == candidate_sha
    audit = {(c['slot'], c['candidate']): c for c in leakage['candidates']}
    chosen, not_added, fallbacks, replacements = {}, [], [], []
    for i, slot in enumerate(candidates['slots']):
        measured = {h: results[h]['slots'][i] for h in results}
        assert all(m['id'] == slot['id'] for m in measured.values())
        pick = None
        for n, candidate in enumerate(slot['candidates'], 1):
            levels = {h: measured[h]['results'][n - 1]['level'] for h in measured}
            if all(level in slot['targets'] for level in levels.values()) and (audit[(slot['id'], n)]['pass'] or (slot['id'], n) in LEAKAGE_EXCEPTIONS):
                pick = n
                break
        if pick is None:
            tried = '; '.join(
                f"{c['label']}: " + ', '.join(f"{h} {measured[h]['results'][n]['level']} ({score(measured[h]['results'][n]['score'])})" for h in measured)
                for n, c in enumerate(slot['candidates']))
            not_added.append({'id': slot['id'], 'targets': slot['targets'],
                              'reason': f"No candidate landed on a target level on both heads. {tried}." +
                                        ('' if len(slot['candidates']) > 1 else ' No fallback was stated.')})
            continue
        candidate = slot['candidates'][pick - 1]
        if candidate['role'] == 'fallback':
            fallbacks.append(slot['id'])
        if candidate['role'] == 'replacement':
            replacements.append(slot['id'])
        a = audit[(slot['id'], pick)]
        chip = {'id': slot['id'], 'tab': slot['tab']}
        if 'message_kind' in slot:
            chip['message_kind'] = slot['message_kind']
        chip |= {'label': candidate['label'], 'candidate_used': pick, 'request': candidate['request']}
        if 'box_text' in candidate:
            chip['box_text'] = candidate['box_text']
        chip['screenshot_fixture'] = candidate.get('screenshot_fixture')
        chip['expected'] = {h: measured[h]['results'][pick - 1] for h in measured}
        chip['leakage'] = {k: a[k] for k in ('tfidf_max', 'jaccard_max', 'exact_matches', 'normalised_exact_matches', 'pass')}
        if (slot['id'], pick) in LEAKAGE_EXCEPTIONS and not a['pass']:
            chip['leakage']['owner_exception'] = LEAKAGE_EXCEPTIONS[(slot['id'], pick)]
        if 'target_note' in slot:
            chip['target_note'] = slot['target_note']
        chosen[slot['id']] = chip
    order = ([s['id'] for s in candidates['slots'] if s.get('message_kind') == 'sms'] +
             [s['id'] for s in candidates['slots'] if s.get('message_kind') == 'email'] +
             KEPT_FROM_V2[:3] + KEPT_FROM_V2[3:7] + ['payment_qr_merchant', 'payment_qr_gambling'] +
             [s['id'] for s in candidates['slots'] if s['tab'] == 'app'])
    chips = [chosen.get(i) or v2.get(i) if i in chosen or i in KEPT_FROM_V2 else None for i in order]
    return {
        'schema_version': 3, 'status': 'connected_to_ui', 'date': '2026-11-21', 'selection': SELECTION,
        'candidate_sha256': candidate_sha,
        'results_sha256': {h: sha(DEMO / f'samples_by_level_{h}_results_v3.json') for h in ('default', 'baseline')},
        'leakage_sha256': sha(DEMO / 'samples_by_level_leakage_v3.json'),
        'chips': [c for c in chips if c is not None],
        'fallbacks_used': fallbacks, 'replacements_used': replacements, 'not_added': not_added,
        'removed': REMOVED, 'kept_from_v2': KEPT_FROM_V2,
        'empty_slots': [i for i in EMPTY_LEVEL_SLOTS if i not in chosen],
    }


def run():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    text = json.dumps(build(), indent=2, ensure_ascii=False) + '\n'
    if args.check:
        same = OUT.read_text() == text and FRONTEND.read_text() == text
        print('v3 chip set and frontend fixture:', 'match' if same else 'DIFFER')
        sys.exit(0 if same else 1)
    OUT.write_text(text)
    FRONTEND.write_text(text)
    data = json.loads(text)
    for chip in data['chips']:
        print(chip['tab'], chip.get('message_kind', ''), chip['id'], chip['label'], chip['expected']['default']['level'], chip['expected']['baseline']['level'])
    print('not added:', [n['id'] for n in data['not_added']], 'fallbacks:', data['fallbacks_used'])


if __name__ == '__main__':
    run()
