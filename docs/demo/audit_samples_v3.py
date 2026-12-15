"""Leakage audit for the v3 sample candidates: exact and near-duplicate matches against training and pool data only.

Run from the repository root: .venv/bin/python docs/demo/audit_samples_v3.py   (writes docs/demo/samples_by_level_leakage_v3.json)
--check recomputes and compares with the file on disk instead of writing it.

Method: the v2 audit's own leakage() (docs/demo/audit_samples_v2.py: character 2-4-gram TF-IDF cosine fitted on the compared rows, and
normalised character 5-gram Jaccard with the v2 short-string and length-ratio rules; a candidate fails at cosine >= 0.80 or Jaccard >= 0.85),
plus raw and normalised exact matches. This script repeats the same computation with an argmax to name the nearest row (file and row id,
never its text) and asserts that its maxima equal leakage()'s.

Compared files (named explicitly, no directory walk; nothing under data/real is opened):
  data/final/messages.csv       text, split == train   (what both text heads were fitted on)
  data/final/messages_aug.csv   text, split == train   (augmented rows of train parents)
  data/final/urls.csv           url,  split == train   (what the URL head was fitted on)
  data/collected/phones/pool.csv text                  (the POOL half of the real-message freeze: training material, not the test set)
Validation and test rows are not compared. The QR candidates are compared by their decoded payload, read locally and kept in memory.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'docs/demo'))
from audit_samples_v2 import grams, leakage, normalise  # noqa: E402  (v2 runs nothing on import)

CANDIDATES = ROOT / 'docs/demo/samples_by_level_candidates_v3.json'
OUT = ROOT / 'docs/demo/samples_by_level_leakage_v3.json'
CORPORA = [  # (file, text column, id column or None for the CSV record number, train-only)
    ('data/final/messages.csv', 'text', 'text_hash', True),
    ('data/final/messages_aug.csv', 'text', 'orig_id', True),
    ('data/final/urls.csv', 'url', None, True),
    ('data/collected/phones/pool.csv', 'text', 'id', False),
]
TFIDF_MAX, JACCARD_MAX = .8, .85


def corpus():
    texts, ids = [], []
    files = []
    for path, column, key, train_only in CORPORA:
        assert 'data/real' not in path
        frame = pd.read_csv(ROOT / path, low_memory=False, dtype=str, keep_default_na=False)
        if train_only:
            frame = frame[frame.split.eq('train')]
        records = frame.index + 2 if key is None else frame[key]   # CSV record number: the header is record 1
        texts.extend(frame[column].tolist())
        ids.extend((path, str(r)) for r in records)
        files.append({'path': path, 'column': column, 'rows': int(len(frame)), 'filter': 'split == train' if train_only else 'all rows'})
    return texts, ids, files


def query_of(candidate):
    request = candidate['request']
    if request['kind'] == 'qr':
        from shield.qr.reader import read_qr
        payloads = read_qr((ROOT / candidate['screenshot_fixture']).read_bytes())['payloads']
        return payloads[0] or ''
    if request['kind'] == 'email':
        return request['subject'] + '\n\n' + request['body']   # what the API checks for kind email
    return request['text']


def nearest(train, ids, queries):
    vectorizer = TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 4), min_df=3, max_features=200000, sublinear_tf=True, dtype=np.float32)
    matrix = vectorizer.fit_transform(train)
    cosine = (vectorizer.transform(queries) @ matrix.T).toarray()
    del matrix, vectorizer
    normal_train = [normalise(t) for t in train]
    normal_queries = [normalise(q) for q in queries]
    vectorizer = CountVectorizer(analyzer=grams, binary=True, dtype=np.int32)
    matrix = vectorizer.fit_transform(normal_train)
    query_matrix = vectorizer.transform(normal_queries)
    sizes = np.asarray(matrix.sum(axis=1)).ravel()
    lengths = np.array([len(t) for t in normal_train])
    out = []
    for i, (query, normal) in enumerate(zip(queries, normal_queries)):
        shared = (query_matrix[i] @ matrix.T).toarray().ravel()
        denominator = sizes + len(grams(normal)) - shared
        similarity = np.divide(shared, denominator, out=np.zeros(len(denominator)), where=denominator != 0)
        exact_normal = [j for j, t in enumerate(normal_train) if t == normal]
        if exact_normal:
            jaccard, at = 1.0, exact_normal[0]
        elif len(normal) < 10:
            jaccard, at = 0.0, None
        else:
            eligible = (lengths >= 10) & (np.minimum(lengths, len(normal)) / np.maximum(lengths, len(normal)) >= .75)
            masked = np.where(eligible, similarity, -1.0)
            at = int(masked.argmax()) if eligible.any() else None
            jaccard = float(max(masked[at], 0.0)) if at is not None else 0.0
            if jaccard == 0.0:
                at = None
        best = int(cosine[i].argmax())
        raw_exact = [ids[j] for j, t in enumerate(train) if t == query]
        out.append({
            'tfidf_max': float(cosine[i][best]), 'tfidf_nearest': {'path': ids[best][0], 'row_id': ids[best][1]},
            'jaccard_max': jaccard, 'jaccard_nearest': None if at is None else {'path': ids[at][0], 'row_id': ids[at][1]},
            'exact_matches': len(raw_exact), 'normalised_exact_matches': len(exact_normal),
        })
    return out


def run():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    raw = CANDIDATES.read_bytes()
    slots = json.loads(raw)['slots']
    rows = [(slot['id'], n + 1, candidate) for slot in slots for n, candidate in enumerate(slot['candidates'])]
    queries = [query_of(c) for _, _, c in rows]
    train, ids, files = corpus()
    measured = nearest(train, ids, queries)
    reference = leakage(train, queries)
    for mine, theirs in zip(measured, reference, strict=True):
        assert abs(mine['tfidf_max'] - theirs['tfidf_max']) < 1e-6 and abs(mine['jaccard_max'] - theirs['jaccard_max']) < 1e-9, (mine, theirs)
    result = {
        'candidate_sha256': hashlib.sha256(raw).hexdigest(),
        'method': 'v2 leakage(): char 2-4-gram TF-IDF cosine (fit on the compared rows) and normalised char 5-gram Jaccard; raw and normalised exact matches. '
                  'Fail at cosine >= 0.80, Jaccard >= 0.85, or any exact match.',
        'compared': files, 'compared_rows': len(train), 'not_compared': 'validation and test splits; data/real (never opened)',
        'candidates': [{'slot': slot, 'candidate': n, 'label': c['label'], **m,
                        'pass': m['tfidf_max'] < TFIDF_MAX and m['jaccard_max'] < JACCARD_MAX and not m['exact_matches'] and not m['normalised_exact_matches']}
                       for (slot, n, c), m in zip(rows, measured, strict=True)],
    }
    text = json.dumps(result, indent=2) + '\n'
    if args.check:
        same = OUT.read_text() == text
        print(f'{OUT.name}: {"matches" if same else "DIFFERS"}')
        sys.exit(0 if same else 1)
    OUT.write_text(text)
    for c in result['candidates']:
        print(c['slot'], c['candidate'], 'pass' if c['pass'] else 'FAIL', round(c['tfidf_max'], 3), round(c['jaccard_max'], 3),
              c['exact_matches'], c['normalised_exact_matches'], c['tfidf_nearest'], c['jaccard_nearest'])


if __name__ == '__main__':
    run()
