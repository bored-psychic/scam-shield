"""Train/evaluate only the explicitly approved public permission feature table.

No APK files, private messages, extra dependencies, networking or test-set reuse.
"""
from collections import Counter
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import GroupShuffleSplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from shield.apps.permission_classifier import ELIGIBILITY

SOURCE = ROOT / 'data/reference/apk_classifier/TUANDROMD.csv'
MODEL = ROOT / 'models/apk/permission_classifier_v1.json'
REPORT = ROOT / 'reports/apk_classifier_v1.md'
# These dataset columns use non-android.permission namespaces or ambiguous
# legacy names. Exclude them rather than misaligning live manifest features.
EXCLUDED = {'READ_HISTORY_BOOKMARKS', 'WRITE_HISTORY_BOOKMARKS', 'SET_ALARM', 'INSTALL_SHORTCUT', 'UNINSTALL_SHORTCUT'}


def metrics(y, scores, weights, threshold):
    predicted = scores >= threshold
    positive, negative = y == 1, y == 0
    return {'roc_auc': float(roc_auc_score(y, scores, sample_weight=weights)),
        'pr_auc_ap': float(average_precision_score(y, scores, sample_weight=weights)),
        'recall': float(np.average(predicted[positive], weights=weights[positive])),
        'false_positive_rate': float(np.average(predicted[negative], weights=weights[negative])),
        'positive_prevalence': float(np.average(y, weights=weights))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rebuild-model-only', action='store_true', help='Reproduce the frozen model from the report; never rescore held-out data.')
    rebuild = parser.parse_args().rebuild_model_only
    if MODEL.exists() or (REPORT.exists() and not rebuild):
        raise SystemExit('A classifier evaluation already exists. Use --rebuild-model-only only when the model is missing; it never repeats evaluation.')
    if rebuild and not REPORT.exists():
        raise SystemExit('The frozen evaluation report is required to rebuild a model.')
    with SOURCE.open(newline='') as stream:
        reader = csv.reader(stream); header = next(reader); raw = list(reader)
    if len(header) != 242 or header[-1] != 'Label' or not all(';' not in n for n in header[:214]):
        raise SystemExit('Unexpected public dataset schema.')
    indices = [i for i, name in enumerate(header[:214]) if name not in EXCLUDED]
    features = [header[i] for i in indices]
    missing = 0; counts = Counter(); profiles = {}
    for row in raw:
        if len(row) != len(header): raise SystemExit('Unexpected row width.')
        if all(not x for x in row):
            missing += 1; continue
        if any(value not in ('0', '1') for value in row): raise SystemExit('Unexpected non-binary feature or label.')
        values = tuple(int(row[i]) for i in indices); label = int(row[-1])
        counts[label] += 1
        profiles.setdefault((values, label), 0); profiles[values, label] += 1
    pairs = sorted(profiles)
    X = np.array([p[0] for p in pairs], dtype=np.float64)
    y = np.array([p[1] for p in pairs], dtype=np.int64)
    keys = [hashlib.sha256(bytes(p[0])).hexdigest() for p in pairs]
    group_count = Counter(keys)
    groups = np.array(keys)
    weights = np.array([1 / group_count[k] for k in keys])
    train, remainder = next(GroupShuffleSplit(n_splits=1, test_size=.30, random_state=42).split(X, y, groups))
    v, t = next(GroupShuffleSplit(n_splits=1, test_size=.50, random_state=43).split(X[remainder], y[remainder], groups[remainder]))
    val, test = remainder[v], remainder[t]
    assert not (set(groups[train]) & set(groups[val]) or set(groups[train]) & set(groups[test]) or set(groups[val]) & set(groups[test]))
    assert all(len(set(y[idx])) == 2 for idx in (train, val, test))
    if rebuild:
        record = json.loads(REPORT.read_text().split('```json\n', 1)[1].split('\n```', 1)[0])
        if (record.get('accepted') is not True or record['source_sha256'] != hashlib.sha256(SOURCE.read_bytes()).hexdigest()
                or record['features'] != len(features)):
            raise SystemExit('Frozen recipe does not match the approved source/features.')
        model = LogisticRegression(C=record['chosen_C'], solver='liblinear', class_weight='balanced', random_state=42, max_iter=2000)
        model.fit(X[train], y[train], sample_weight=weights[train])
        MODEL.parent.mkdir(parents=True, exist_ok=True)
        MODEL.write_text(json.dumps({'version': 1, 'accepted': True, 'eligibility': ELIGIBILITY,
            'features': features, 'coefficients': model.coef_[0].tolist(), 'intercept': float(model.intercept_[0]),
            'threshold': record['operating_threshold']}, indent=2) + '\n')
        MODEL.with_suffix('.meta.json').write_text(json.dumps(record, indent=2) + '\n')
        print('Frozen permission model rebuilt from training rows only; no validation or held-out scores computed.')
        return
    eligible = X.sum(axis=1) >= 2
    best = None
    for strength in (.1, 1., 10.):
        model = LogisticRegression(C=strength, solver='liblinear', class_weight='balanced', random_state=42, max_iter=2000)
        model.fit(X[train], y[train], sample_weight=weights[train])
        p = model.predict_proba(X[val])[:, 1]; p[~eligible[val]] = 0
        ap = average_precision_score(y[val], p, sample_weight=weights[val])
        if best is None or ap > best[0]: best = (ap, strength, model)
    _, strength, model = best
    vp = model.predict_proba(X[val])[:, 1]; vp[~eligible[val]] = 0
    candidates = []
    for threshold in sorted(set(vp) | {1.0}):
        if threshold <= 0: continue
        result = metrics(y[val], vp, weights[val], threshold)
        if result['false_positive_rate'] <= .05:
            candidates.append((result['recall'], -result['false_positive_rate'], threshold))
    if not candidates: raise SystemExit('No validation threshold satisfied the registered false-positive ceiling.')
    threshold = max(candidates)[2]
    tp = model.predict_proba(X[test])[:, 1]; tp[~eligible[test]] = 0
    result = metrics(y[test], tp, weights[test], threshold)
    rng = np.random.default_rng(20261108)
    test_groups = sorted(set(groups[test])); members = {g: np.where(groups[test] == g)[0] for g in test_groups}
    boot = []
    for _ in range(1000):
        picked = rng.choice(test_groups, size=len(test_groups), replace=True)
        ix = np.concatenate([members[g] for g in picked])
        if len(set(y[test][ix])) != 2: continue
        m = metrics(y[test][ix], tp[ix], weights[test][ix], threshold)
        boot.append([m['roc_auc'], m['pr_auc_ap'], m['pr_auc_ap'] - m['positive_prevalence']])
    ci = np.quantile(np.array(boot), [.025, .975], axis=0)
    accepted = bool(ci[0, 0] > .5 and ci[0, 2] > 0 and result['recall'] > 0)
    provenance = {'dataset': 'UCI TUNADROMD / TUANDROMD.csv',
        'source': 'https://www.archive.ics.uci.edu/dataset/813/tunadromd', 'licence': 'CC BY 4.0',
        'source_sha256': hashlib.sha256(SOURCE.read_bytes()).hexdigest(), 'raw_rows': len(raw),
        'empty_rows_dropped': missing, 'raw_labels': dict(counts), 'deduplicated_feature_label_pairs': len(pairs),
        'unique_permission_profiles': len(set(keys)), 'conflicting_profiles': sum(n > 1 for n in group_count.values()),
        'duplicate_feature_label_rows_removed': sum(counts.values()) - len(pairs),
        'features': len(features), 'api_features_excluded': 27, 'ambiguous_permission_features_excluded': sorted(EXCLUDED),
        'split_rows': {name: len(ix) for name, ix in [('train', train), ('validation', val), ('test', test)]},
        'operating_threshold': threshold, 'chosen_C': strength, 'heldout': result,
        'confidence_intervals': {'roc_auc': ci[:, 0].tolist(), 'pr_auc_ap': ci[:, 1].tolist(), 'ap_minus_prior': ci[:, 2].tolist()},
        'accepted': accepted, 'built_utc': datetime.now(timezone.utc).isoformat()}
    if accepted:
        MODEL.parent.mkdir(parents=True, exist_ok=True)
        MODEL.write_text(json.dumps({'version': 1, 'accepted': True, 'eligibility': ELIGIBILITY,
            'features': features, 'coefficients': model.coef_[0].tolist(), 'intercept': float(model.intercept_[0]),
            'threshold': threshold}, indent=2) + '\n')
        MODEL.with_suffix('.meta.json').write_text(json.dumps(provenance, indent=2) + '\n')
    text = ('# APK permission classifier v1\n\n' + ('Accepted' if accepted else 'NOT SHIPPED') +
        ': permission-only logistic regression; local public feature data only.\n\n' +
        'Source: [UCI TUNADROMD](https://www.archive.ics.uci.edu/dataset/813/tunadromd), CC BY 4.0. '+
        'User approved this CSV download and local training in the current chat. No APKs or private messages were used.\n\n'+
        'All exact permission profiles stay in one partition (70/15/15 by groups). Identical feature/label rows are collapsed; '+
        'conflicting labels stay together. Evaluation weights each profile equally. C is selected by validation average precision; '+
        'the operating threshold maximises validation recall at FPR <= 5%. The held-out partition is used once for the following report. '+
        'Acceptance requires the group-bootstrap lower bounds of ROC AUC > 0.5 and AP minus prior > 0, with nonzero operating recall.\n\n'+
        '```json\n' + json.dumps(provenance, indent=2) + '\n```\n\n'+
        'Global malware labels do not measure Indian loan, betting or KYC-scam accuracy. No malware-family IDs are available; '+
        'profile grouping prevents exact-feature leakage but cannot establish family separation. Feature extraction uses requested '+
        'android.permission names only, with ambiguous namespaces excluded; API features are excluded. At least two aligned permissions '+
        'are required for assessment. Runtime output is one Suspicious signal at most, never a downgrade or a probability verdict.\n')
    REPORT.write_text(text)
    print(json.dumps({'accepted': accepted, 'features': len(features), 'profiles': len(set(keys)), 'heldout': result}))


if __name__ == '__main__': main()
