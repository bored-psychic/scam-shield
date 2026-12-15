"""Invented data only. No model loading, private fixtures, or experiment imports."""
import ast
import copy
import importlib.util
import json
from pathlib import Path
import sys
import subprocess

import numpy as np
import pytest
from sklearn.model_selection import StratifiedGroupKFold

ROOT = Path(__file__).absolute().parents[1]
SPEC = importlib.util.spec_from_file_location('pool_eval', ROOT/'src/score_pool_muril_relabel_v1.py')
e = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(e)
e.np = np
e.SGKF = StratifiedGroupKFold


def test_perfect_roc():
    m = e.metric([1, 0], [.9, .1], .5)
    assert m == dict(FPR90=0., recall=1., FPR=0., F1=1., AUROC=1., TP=1., FP=0., TN=1., FN=0.)


def test_ties_interpolate_together():
    m = e.metric([1, 0], [.5, .5], .5)
    assert m['FPR90'] == .9 and m['AUROC'] == .5
    assert m['TP'] == m['FP'] == 1


def test_exact_target_first_attaining_point():
    # Nine positives, then a negative, then the tenth positive: first .90 TPR has FPR=0.
    y = [1]*9 + [0, 1, 0]
    s = np.arange(12, 0, -1)/12
    assert e.metric(y, s, .5)['FPR90'] == 0.


def test_nontrivial_interpolation():
    m = e.metric([1, 0, 1, 0], [.9, .5, .5, .1], .5)
    assert m['FPR90'] == pytest.approx(.4)
    assert m['AUROC'] == .875


@pytest.mark.parametrize('y,s,recall,fpr,f1', [([0, 0], [.1, .2], None, 0., None),
    ([0, 0], [.7, .8], None, 1., 0.), ([1, 1], [.1, .2], 0., None, 0.)])
def test_denominator_na(y, s, recall, fpr, f1):
    m = e.metric(y, s, .5)
    assert m['recall'] == recall and m['FPR'] == fpr and m['F1'] == f1
    assert m['AUROC'] is m['FPR90'] is None


def test_zero_weight_rows_do_not_make_roc_defined():
    m = e.metric([0, 1], [.2, .8], .5, [1, 0])
    assert m['FPR90'] is None and m['recall'] is None


@pytest.mark.parametrize('scores', [[.1, float('nan')], [.1, float('inf')], [-.1, .2], [.1, 1.1], [.1]])
def test_missing_or_invalid_scores_block(scores):
    with pytest.raises(e.CheckError):
        e.metric([0, 1], scores, .5)


def trainer_threshold_reference(y, s):
    # Read only the approved source; execute exactly its pure threshold function,
    # not its imports, realguard, model initialization, or entrypoint.
    from sklearn.metrics import f1_score, recall_score
    tree = ast.parse((ROOT/'src/finetune.py').read_text())
    function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'thresholds')
    ns = dict(np=np, f1_score=f1_score, recall_score=recall_score)
    exec(compile(ast.Module(body=[function], type_ignores=[]), '<synthetic-threshold-reference>', 'exec'), ns)
    return ns['thresholds'](y, s)


@pytest.mark.parametrize('dtype', [np.float32, np.float64])
def test_exact_grid_matches_trainer(dtype):
    rng = np.random.default_rng(7)
    y = rng.integers(2, size=101)
    s = rng.random(101).astype(dtype)
    got = e.thresholds(y, s)
    assert (got['suspicious'], got['likely']) == trainer_threshold_reference(y, s)
    grid = np.unique(np.quantile(s, np.linspace(.01, .99, 197)))
    assert got['likely'] in grid and got['suspicious'] in grid


def test_first_f1_maximum():
    y = np.array([0, 1])
    s = np.array([0., 1.])
    got = e.thresholds(y, s)
    assert got['likely'] == .01  # All thresholds have perfect F1; first wins.


def test_recall_constraint_highest_grid():
    y = np.array([1]*20 + [0]*20)
    s = np.r_[np.linspace(.1, 1., 20), np.zeros(20)]
    got = e.thresholds(y, s)
    grid = np.unique(np.quantile(s, np.linspace(.01, .99, 197)))
    allowed = [t for t in grid if ((s >= t) & (y == 1)).sum()/20 >= .95]
    assert got['uncapped'] == max(allowed)
    assert got['suspicious'] == min(max(allowed), got['likely'])


def test_threshold_fallback():
    got = e.thresholds([1, 0, 0], np.array([0., .5, 1.]))
    assert got['fallback'] and got['suspicious'] == .01


def test_threshold_cap():
    # With identical all-fraud predictions, F1 ties across every grid threshold;
    # first maximum is below the highest recall-qualified threshold.
    y = np.array([1, 1, 0, 0])
    s = np.array([1., 1., 0., 0.])
    got = e.thresholds(y, s)
    assert got['cap'] and got['suspicious'] == got['likely'] < got['uncapped']


def test_float32_export_restoration_and_fixed_tolerance():
    orig = np.array([.005240996, .554343], dtype=np.float32)
    restored = np.array([float(str(x)) for x in orig], dtype=np.float32)
    assert np.array_equal(orig, restored)
    assert e.threshold_tolerance(e.LIKELY) == 2*np.spacing(np.float32(e.LIKELY))


def test_score_spaces_and_stability():
    d = -3.
    raw = 1/(1+np.exp(-d))
    cal = e.calibrated(d)
    assert cal == pytest.approx(1/(1+np.exp(-d/e.TEMPERATURE)))
    assert raw < cal
    assert e.calibrated(-10000.) == 0 and e.calibrated(10000.) == 1
    # Calibration also transforms the threshold; mixing raw/calibrated spaces changes decisions.
    assert (raw >= .08) is np.False_
    assert cal >= .08


def test_whole_group_multiplicity():
    class Draw:
        def integers(self, high, size):
            assert high == size == 3
            return np.array([1, 1, 0])
    assert e.group_weights([10, 10, 20, 20, 20, 30], Draw()).tolist() == [1, 1, 2, 2, 2, 0]


def synthetic_bootstrap(replicates=30):
    y = np.array([0, 1]*5)
    scores = {'candidate': np.linspace(.1, .9, 10), 'shipped': np.linspace(.1, .9, 10)}
    assignments = [list(range(5))*2]*3
    return e.bootstrap(y, np.arange(10), scores, assignments, replicates=replicates,
                       operating={'candidate': .5, 'shipped': .5})


def test_shared_paired_draws_and_determinism():
    first = synthetic_bootstrap()
    assert first == synthetic_bootstrap()
    for k in e.METRICS:
        assert first['differences'][k]['ci'] == [0., 0.]
        assert first['estimates']['candidate'][k] == first['estimates']['shipped'][k]


def test_bootstrap_na_valid_counts():
    y = np.array([0]*5 + [1]*5)
    s = np.linspace(.1, .9, 10)
    r = e.bootstrap(y, y, {'candidate': s, 'shipped': s}, [list(range(5))*2]*3,
                    replicates=100, operating={'candidate': .5, 'shipped': .5})
    assert 0 < r['differences']['FPR90']['valid'] < 100
    assert r['estimates']['candidate']['F1']['valid'] < 100  # all-negative, no flags is undefined
    assert r['estimates']['candidate']['recall']['valid'] < 100


def test_seed_metrics_not_fold_mean():
    y = np.array([0, 1]*5)
    s = np.linspace(.1, .9, 10)
    ms = e.seed_metrics(y, s, .5, [list(range(5))*2]*3)
    assert ms == [e.metric(y, s, .5)]*3


def gate_fixture():
    return {'estimates': {'candidate': {'FPR90': {'value': .3}, 'recall': {'value': .85}},
                          'shipped': {'FPR90': {'value': .4}}},
            'differences': {'FPR90': {'ci': [-.2, -.001], 'valid': 2000}}}


def test_gate_pass_includes_recall_boundary():
    assert e.decision(gate_fixture()) == 'PASS'


@pytest.mark.parametrize('which', ['zero_upper', 'low_recall', 'not_lower'])
def test_completed_gate_fail(which):
    s = gate_fixture()
    if which == 'zero_upper':
        s['differences']['FPR90']['ci'][1] = 0.
    elif which == 'low_recall':
        s['estimates']['candidate']['recall']['value'] = .849999999
    else:
        s['estimates']['candidate']['FPR90']['value'] = .4
    assert e.decision(s) == 'FAIL'


def test_blocked_distinct_from_fail():
    s = gate_fixture()
    assert e.decision(s, complete=False) == 'BLOCKED'
    s['differences']['FPR90']['ci'] = [None, None]
    assert e.decision(s) == 'BLOCKED'


def validation_fixture():
    rows = [dict(text_hash='invented-a', split='val', label='0'),
            dict(text_hash='invented-b', split='val', label='1')]
    pred = [dict(r, score=str(s)) for r, s in zip(rows, [.1, .9])]
    return rows, pred


def test_validation_identity_coverage():
    r, p = validation_fixture()
    y, s, _ = e.validate_validation(r, p, 2, 1)
    assert y.tolist() == [0, 1] and s.dtype == np.float32


@pytest.mark.parametrize('mutation', ['duplicate', 'missing', 'wrong_split', 'wrong_label', 'wrong_id', 'nonfinite'])
def test_validation_failures(mutation):
    r, p = validation_fixture()
    if mutation == 'duplicate':
        p[1] = p[0]
    elif mutation == 'missing':
        p.pop()
    else:
        key, value = {'wrong_split': ('split', 'train'), 'wrong_label': ('label', '0'),
                      'wrong_id': ('text_hash', 'invented-c'), 'nonfinite': ('score', 'nan')}[mutation]
        p[1][key] = value
    with pytest.raises(e.CheckError):
        e.validate_validation(r, p, 2, 1)


def test_fold_mismatch():
    y = np.array([0, 1]*20)
    g = np.arange(40)
    f = dict(y=y.tolist(), original=g.tolist(), merged=g.tolist(), pairs=[], assignments=e.folds(y, g))
    e.check_folds(y, g.tolist(), g.tolist(), [], f)
    f['assignments'][0][0] = (f['assignments'][0][0]+1) % 5
    with pytest.raises(e.CheckError):
        e.check_folds(y, g.tolist(), g.tolist(), [], f)


def test_transitive_merges_original_groups_short_and_empty():
    sh = [set('abcdefg'), set('abcdefghij'), set('defghij'), {'x'}, {'x'}, set(), set()]
    g, pairs = e.merge_groups(list(range(7)), sh)
    assert g[0] == g[1] == g[2] and [0, 2] not in pairs
    assert g[3] == g[4] and g[5] != g[6]
    g, _ = e.merge_groups([0, 0], [set(), set()])
    assert g == [0, 0]


@pytest.mark.parametrize('path', ['data/real/real_test_v1.csv', 'data/real/../other',
                                  '/invented/eval_real.py', '/invented/real_test_v1.csv'])
def test_lexical_protection_precedes_metadata(path, monkeypatch):
    def never(*args, **kwargs):
        raise AssertionError('Metadata must not be touched')
    monkeypatch.setattr(Path, 'is_symlink', never)
    monkeypatch.setattr(Path, 'resolve', never)
    with pytest.raises(PermissionError):
        e.checked_path(path)


def test_symlink_rejection(tmp_path):
    tmp_path = tmp_path.resolve()
    target = tmp_path/'invented-target'
    target.write_text('synthetic')
    link = tmp_path/'invented-link'
    link.symlink_to(target)
    with pytest.raises(PermissionError):
        e.checked_path(link)


@pytest.mark.parametrize('event,args', [('socket.connect', ()), ('socket.bind', ()),
    ('socket.__new__', ()), ('subprocess.Popen', ()), ('os.system', ()),
    ('import', ('eval_real',)), ('import', ('realguard',))])
def test_boundary_denies_channels(event, args):
    boundary = e.Boundary(set(), Path('/private/tmp/invented-output'))
    with pytest.raises(PermissionError):
        boundary.audit(event, args)


def test_boundary_exact_allowlist_and_write_refusal(tmp_path):
    tmp_path = tmp_path.resolve()
    boundary = e.Boundary(set(), tmp_path)
    with pytest.raises(PermissionError):
        boundary.audit('open', (str(ROOT/'data/invented-unapproved.csv'), 'r', 0))
    with pytest.raises(PermissionError):
        boundary.audit('open', (str(tmp_path/'invented.json'), 'w', 0))


def test_literal_diagnostic_distinct_from_exact_operating():
    r = e.diagnostic([0, 1, 0], [.00521, .8, .001])
    assert r['0.0052']['flagged'] == 2
    assert r[str(e.THRESHOLDS['candidate'])]['flagged'] == 1
    assert r['0.0052']['genuine_flagged'] == 1
    assert r[str(e.THRESHOLDS['candidate'])]['genuine_flagged'] == 0


def test_safe_errors_do_not_print_dynamic_messages():
    assert e.safe_error(ValueError('invented secret')) == 'ValueError'
    class InventedSecret(Exception):
        pass
    assert e.safe_error(InventedSecret('invented')) == 'Exception'


def test_immutable_outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(e, 'OUT', tmp_path.resolve())
    e.dump('synthetic.json', {'value': 1})
    p = e.OUT/'synthetic.json'
    assert p.stat().st_mode & 0o777 == 0o400
    with pytest.raises(FileExistsError):
        e.dump('synthetic.json', {'value': 2})
    assert json.loads(p.read_text()) == {'value': 1}


def test_import_does_not_import_old_entrypoints():
    subprocess.run([sys.executable, '-c', """
import score_pool_muril_relabel_v1
import sys
assert not {'eval_real', 'realguard', 'finetune', 'baseline_retrain_experiment',
            'relabel_retrain_experiment'} & set(sys.modules)
"""], cwd=ROOT / 'src', check=True, capture_output=True, text=True)
