"""Verify v2 public-row provenance and both train-leakage measures offline.

Run from the repository root: .venv/bin/python docs/demo/audit_samples_v2.py
Only the three explicitly named public final CSVs are opened. No directory walk.
The historical audit script is deliberately not imported: it executes on import.
"""
import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer

ROOT = Path(__file__).resolve().parents[2]


def normalise(text):
    text = unicodedata.normalize('NFKC', text).casefold().replace('hxxps://', 'https://').replace('hxxp://', 'http://').replace('[.]', '.')
    return ' '.join(re.findall(r'\w+', re.sub(r'\d+', '0', text)))


def grams(text):
    return list({text[i:i + 5] for i in range(max(1, len(text) - 4))})


def leakage(train, queries):
    # Added cosine gate: training-only vocabulary/IDF, raw unedited dataset text.
    vectorizer = TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 4), min_df=3,
                                max_features=200000, sublinear_tf=True, dtype=np.float32)
    matrix = vectorizer.fit_transform(train)
    cosine = (vectorizer.transform(queries) @ matrix.T).max(axis=1).toarray().ravel()
    del matrix, vectorizer
    # Same normalisation, 5-grams, short-string equality and length gate as v1.
    train = [normalise(text) for text in train]
    queries = [normalise(text) for text in queries]
    vectorizer = CountVectorizer(analyzer=grams, binary=True, dtype=np.int32)
    matrix = vectorizer.fit_transform(train)
    query_matrix = vectorizer.transform(queries)
    sizes = np.asarray(matrix.sum(axis=1)).ravel()
    result = []
    for i, query in enumerate(queries):
        shared = (query_matrix[i] @ matrix.T).toarray().ravel()
        denominator = sizes + len(grams(query)) - shared
        similarities = np.divide(shared, denominator, out=np.zeros(len(denominator)), where=denominator != 0)
        if query in train:
            maximum = 1.0
        elif len(query) < 10:
            maximum = 0.0
        else:
            eligible = np.array([len(t) >= 10 and min(len(t), len(query)) / max(len(t), len(query)) >= .75 for t in train])
            maximum = float(similarities[eligible].max(initial=0))
        result.append({'tfidf_max': float(cosine[i]), 'jaccard_max': maximum})
    return result


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--provenance-only', action='store_true', help='Check exact rows/splits/edits without repeating the expensive leakage calculation')
    args = parser.parse_args()
    audit = json.loads((ROOT / 'docs/demo/samples_by_level_candidates_v2.json').read_text())
    rows = [row for slot in audit['slots'] for row in slot['candidates']]
    split_map = pd.read_csv(ROOT / 'data/final/split_map.csv').set_index('text_hash').split
    all_train, all_originals, all_candidates = [], [], []
    for dataset, column in [('data/final/messages.csv', 'text'), ('data/final/urls.csv', 'url')]:
        frame = pd.read_csv(ROOT / dataset, low_memory=False).fillna('')
        all_train.extend(frame[frame.split.eq('train')][column].tolist())
        candidates = [r for r in rows if r['provenance']['dataset'] == dataset]
        if not candidates:
            continue
        originals = []
        for candidate in candidates:
            p = candidate['provenance']
            if column == 'text':
                found = frame[frame.text_hash.eq(p['row_id'])]
                assert len(found) == 1
                row = found.iloc[0]
                assert not row.is_synthetic and row.language == 'english'
                assert split_map[p['row_id']] == row.split
            else:
                row = frame.iloc[p['row_id'] - 2]  # CSV record number, header is record 1.
                assert not frame[frame.reg_domain.eq(row.reg_domain)].split.eq('train').any()
            assert row.split == p['split'] and row.split in {'test', 'val'}
            assert row.source == p['source']
            original = row[column]
            assert hashlib.sha256(original.encode()).hexdigest() == p['original_sha256']
            restored = candidate['request']['text'].replace('hxxps://', 'https://').replace('hxxp://', 'http://').replace('[.]', '.')
            assert restored == original  # Selected v2 rows need no additional PII edits.
            originals.append(original)
        if args.provenance_only:
            print(f'{dataset}: {len(candidates)} exact provenance checks passed')
            continue
        all_originals.extend(originals)
        all_candidates.extend(candidates)
    if not args.provenance_only:
        measured = leakage(all_train, all_originals)
        for candidate, result in zip(all_candidates, measured, strict=True):
            recorded = candidate['provenance']['leakage']
            assert result['tfidf_max'] < .8 and result['jaccard_max'] < .85
            assert all(abs(result[k] - recorded[k]) < 1e-6 for k in result)
        print(f'{len(all_candidates)} candidates: both leakage checks passed against {len(all_train)} combined train rows')


if __name__ == '__main__':
    run()
