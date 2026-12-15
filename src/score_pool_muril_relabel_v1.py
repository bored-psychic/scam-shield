"""Offline, immutable development-pool comparison. No training or router imports.

Only main installs the audit boundary and suppresses Python/native output. This
is defense in depth for trusted local dependencies, not an OS security sandbox.
Importing this module for synthetic tests performs no dataset/model reads.
"""
import argparse
import ast
import builtins
import csv
import gc
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import warnings

ROOT = Path(__file__).absolute().parents[1]
OUT = ROOT / 'data/collected/phones/experiments/muril_relabel_pool_eval_v1'
POOL = ROOT / 'data/collected/phones/pool.csv'
PRIOR = ROOT / 'data/collected/phones/experiments/baseline_retrain_v1'
RELABEL = ROOT / 'data/collected/phones/experiments/relabel_retrain_v1'
UPLOAD = ROOT / 'data/kaggle_upload/relabel_v1'
BUNDLES = {
    'candidate': ROOT / 'models/finetune/muril_len128_20261106T224613Z',
    'shipped': ROOT / 'models/finetune/muril_len128_20261021T135255Z',
}
THRESHOLDS = {'candidate': 0.005240996591746827, 'shipped': 0.1031542739774774}
LIKELY = 0.5543430083990194
TEMPERATURE = 1.5065782143289785
SEEDS = [20261106, 20261107, 20261108]
METRICS = ('FPR90', 'recall', 'FPR', 'F1', 'AUROC')
CATS = {'kw_bucket': {'investment', 'task', 'loan', 'kyc-bank', 'delivery', 'other'},
        'sender_kind': {'dlt_header', 'short_code', 'mobile_number', 'other', 'n/a'},
        'language': {'en', 'hi', 'kn', 'hinglish', 'mixed', 'unknown'},
        'label_priority': {'1', '2', '3', '4'}}
SOURCES = ['AGENTS.md', 'CLAUDE.md', 'docs/kaggle_relabel_v1.md',
           'docs/decisions/README.md', 'reports/kaggle_relabel_prep_v1.md',
           'reports/relabel_retrain_v1.md', 'src/finetune.py', 'src/textprep.py',
           'src/pii.py', 'src/neardup.py', 'src/url_features.py',
           'src/shield/messages/text_head.py', 'src/baseline_retrain_experiment.py',
           'src/relabel_retrain_experiment.py', 'src/score_pool_muril_relabel_v1.py',
           'tests/test_score_pool_muril_relabel_v1.py']
PACKAGE_HASHES = {
    'messages.csv': 'd013e93cfc8058c36cf4e6617aa2e1a77b2dadd95c2b4e56b5275426711b5f07',
    'build_meta.json': '5c10bc7d911c6fbef485ce98bf6d2eaf6c05a8e3254888bec98b9f128e0e88e5',
}
MODEL_FILES = ('config.json', 'model.safetensors', 'tokenizer.json', 'tokenizer_config.json')
PRIOR_FILES = ('plan.json', 'cohorts.json', 'folds.json', 'run_started.json')
INPUTS = {POOL, *(UPLOAD / n for n in PACKAGE_HASHES),
          *(PRIOR / n for n in PRIOR_FILES), *(RELABEL / n for n in PRIOR_FILES),
          RELABEL / 'execution_amendment.json', RELABEL / 'corrected_run_started.json'}
INPUTS.update(ROOT / s for s in SOURCES)
for _bundle in BUNDLES.values():
    INPUTS.update(_bundle / n for n in ('shield_meta.json', 'predictions_val.csv', 'val_metrics.csv', 'train_log.txt'))
    INPUTS.update(_bundle / 'model' / n for n in MODEL_FILES)
TERMINAL = None
STAGE = 'startup'
DENIAL = 0


class CheckError(Exception):
    """Fixed-schema acceptance failure; no input text in the exception."""


def require(condition):
    if not condition:
        raise CheckError()


def forbidden(path):
    parts = Path(os.fsdecode(path)).parts
    return (any(a == 'data' and b == 'real' for a, b in zip(parts, parts[1:]))
            or any(p in {'real_test_v1.csv', 'eval_real.py', 'intake_real.py',
                         'intake_screens.py', 'realguard.py'} for p in parts))


def checked_path(path):
    """Reject lexical protected components BEFORE metadata or symlink resolution.

    Reject every symlink component, including one pointing into an allowed tree.
    /private/tmp must be used instead of the macOS /tmp symlink.
    """
    if forbidden(path):
        raise PermissionError()
    p = Path(os.path.abspath(os.fsdecode(path)))
    if forbidden(p):
        raise PermissionError()
    for component in reversed((p, *p.parents)):
        if component.is_symlink():
            raise PermissionError()
    return p


def safe_error(error):
    # Even arbitrary custom exception class names cannot become an output channel.
    name = type(error).__name__
    return name if name in {'CheckError', 'PermissionError', 'FileNotFoundError',
                           'FileExistsError', 'ImportError', 'ModuleNotFoundError',
                           'ValueError', 'KeyError', 'RuntimeError', 'MemoryError',
                           'AssertionError', 'KeyboardInterrupt', 'OSError'} else 'Exception'


def progress(stage, completed=0, error=None):
    require(stage in {'startup', 'libraries', 'models', 'validation', 'chain', 'cohort',
                      'preflight', 'candidate', 'shipped', 'bootstrap', 'run', 'verify'})
    require(type(completed) is int and completed >= 0)
    value = dict(stage=stage, completed=completed)
    if error is not None:
        value.update(decision='BLOCKED', error=safe_error(error))
    if TERMINAL is not None:
        os.write(TERMINAL, (json.dumps(value) + '\n').encode())


class Boundary:
    """Auditable Python boundary; trusted native libraries remain a limitation."""
    def __init__(self, inputs, out, startup_cache=None):
        self.inputs = set(inputs)
        self.out = out
        self.startup_cache = startup_cache
        self.startup = startup_cache is not None

    def cache_path(self, p):
        return self.startup and self.startup_cache is not None and (
            p == self.startup_cache or self.startup_cache in p.parents)

    def private_path(self, p):
        return p == self.out or self.out in p.parents

    def audit(self, event, args):
        global DENIAL
        if event == 'import' and any(x in args[0].split('.') for x in
                ('eval_real', 'intake_real', 'intake_screens', 'realguard', 'finetune',
                 'baseline_retrain_experiment', 'relabel_retrain_experiment')):
            raise PermissionError()
        if event.startswith(('socket.', 'http.client.')) or event == 'urllib.Request':
            DENIAL = 101
            raise PermissionError()
        if event in {'subprocess.Popen', 'os.system', 'os.posix_spawn', 'os.fork', 'os.forkpty', 'pty.spawn'}:
            DENIAL = 102
            raise PermissionError()
        if event in {'open', 'os.listdir', 'os.scandir', 'os.chdir'}:
            if isinstance(args[0], int):
                # Descriptor opens are not used for private inputs or outputs.
                if event == 'open':
                    raise PermissionError()
                return
            raw = args[0]
            if forbidden(raw):
                raise PermissionError()
            p = Path(os.path.abspath(os.fsdecode(raw)))
            sensitive = any(root == p or root in p.parents for root in (ROOT/'data', ROOT/'models', self.out))
            if sensitive:
                if self.startup:
                    raise PermissionError()
                checked_path(p)
                if event in {'os.listdir', 'os.scandir'}:
                    # No private directory enumeration. HF may enumerate its exact model folder.
                    if p not in {b/'model' for b in BUNDLES.values()}:
                        raise PermissionError()
                elif p not in self.inputs and not self.private_path(p):
                    raise PermissionError()
            if event == 'open':
                mode, flags = args[1:3]
                write = (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (
                    isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
                if write:
                    checked_path(p)
                    if not self.private_path(p) and not self.cache_path(p):
                        DENIAL = 103
                        raise PermissionError()
                    # Exclusive creation only; never append/truncate old artifacts.
                    if not flags & os.O_EXCL and not self.cache_path(p):
                        DENIAL = 104
                        raise PermissionError()
        if event in {'os.mkdir', 'os.remove', 'os.rename', 'os.rmdir', 'os.link', 'os.symlink',
                     'os.truncate', 'os.chmod', 'os.chown', 'os.utime'}:
            p = checked_path(args[0])
            if self.cache_path(p) and event in {'os.mkdir', 'os.remove', 'os.rmdir', 'os.chmod'}:
                return
            if not self.private_path(p) or event not in {'os.mkdir', 'os.chmod'}:
                DENIAL = 105
                raise PermissionError()


def install_boundary():
    global TERMINAL, BOUNDARY
    TERMINAL = os.dup(1)
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    os.dup2(null, 2)
    os.close(null)
    os.umask(0o077)
    warnings.filterwarnings('ignore')
    # gettempdir() otherwise probes writable directories during dependency
    # import. Selecting the authorized cache path does not authorize writes.
    import tempfile
    cache = checked_path(os.environ['TLDEXTRACT_CACHE']).parent
    require(cache.parent == Path('/private/tmp') and cache.is_dir())
    tempfile.tempdir = str(cache)
    os.environ['TMPDIR'] = str(cache)
    sys.dont_write_bytecode = True
    for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS',
                'VECLIB_MAXIMUM_THREADS', 'NUMEXPR_NUM_THREADS', 'BLIS_NUM_THREADS'):
        os.environ[key] = '1'
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
                      HF_HUB_DISABLE_TELEMETRY='1', CUDA_VISIBLE_DEVICES='',
                      PYTHONDONTWRITEBYTECODE='1', TOKENIZERS_PARALLELISM='false')
    csv.field_size_limit(100_000_000)
    BOUNDARY = Boundary(INPUTS, OUT, cache)
    sys.addaudithook(BOUNDARY.audit)


def sha(path):
    p = checked_path(path)
    h = hashlib.sha256()
    with p.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def read_json(path):
    return json.loads(checked_path(path).read_text())


def dump(name, value):
    p = checked_path(OUT / name)
    require(p.parent == OUT)
    with p.open('x', encoding='utf8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
    p.chmod(0o400)


def read_csv(path):
    with checked_path(path).open(newline='', encoding='utf-8-sig') as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames is not None and len(reader.fieldnames) == len(set(reader.fieldnames)))
        return list(reader)


def libraries():
    global np, torch, AutoTokenizer, AutoModel, normalise, model_text, SGKF
    import numpy as np
    progress('libraries', 10)
    import torch
    progress('libraries', 20)
    from transformers import AutoTokenizer, AutoModelForSequenceClassification as AutoModel
    progress('libraries', 30)
    from neardup import normalise
    progress('libraries', 40)
    from textprep import model_text
    progress('libraries', 50)
    from sklearn.model_selection import StratifiedGroupKFold as SGKF
    # Bundled suffix data only; turn off disk cache before preprocessing private text.
    import url_features
    require(url_features.tld_ext.suffix_list_urls == ())
    url_features.tld_ext._cache.enabled = False
    url_features.tld_ext('example.com')  # initialize only with invented text
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.manual_seed(42)
    torch.use_deterministic_algorithms(True)


def environment():
    from importlib.metadata import version
    return dict(python=sys.version, machine=os.uname().machine,
                libraries={p: version(p) for p in ('torch', 'transformers', 'tokenizers',
                   'numpy', 'scikit-learn', 'pandas', 'tldextract', 'safetensors')})


def validate_scores(y, s):
    y, s = np.asarray(y), np.asarray(s)
    require(y.ndim == s.ndim == 1 and len(y) == len(s) and len(y) > 0)
    require(np.isin(y, [0, 1]).all() and np.isfinite(s).all() and ((s >= 0) & (s <= 1)).all())
    return y, s


def metric(y, s, threshold, w=None):
    y, s = validate_scores(y, s)
    w = np.ones(len(y)) if w is None else np.asarray(w)
    require(w.shape == y.shape and np.isfinite(w).all() and (w >= 0).all())
    keep = w > 0
    yy, ss, ww = y[keep], s[keep], w[keep]
    pred = ss >= threshold
    tp, fp, tn, fn = [float(ww[m].sum()) for m in (
        (yy == 1) & pred, (yy == 0) & pred, (yy == 0) & ~pred, (yy == 1) & ~pred)]
    div = lambda a, b: float(a / b) if b else None
    pos, neg = tp + fn, fp + tn
    auc = f90 = None
    if pos and neg:
        order = np.argsort(-ss, kind='stable')
        sy, sw, st = yy[order], ww[order], ss[order]
        ends = np.r_[np.flatnonzero(np.diff(st)) + 1, len(st)]
        tpr = np.r_[0, np.cumsum(sw * (sy == 1))[ends - 1] / pos]
        fpr = np.r_[0, np.cumsum(sw * (sy == 0))[ends - 1] / neg]
        auc = float(np.sum(np.diff(fpr) * (tpr[1:] + tpr[:-1]) / 2))
        k = int(np.searchsorted(tpr, .90, side='left'))
        f90 = float(fpr[k] if tpr[k] == .90 else
                    fpr[k-1] + (.90-tpr[k-1]) * (fpr[k]-fpr[k-1]) / (tpr[k]-tpr[k-1]))
    return dict(FPR90=f90, recall=div(tp, pos), FPR=div(fp, neg),
                F1=div(2*tp, 2*tp+fp+fn), AUROC=auc, TP=tp, FP=fp, TN=tn, FN=fn)


def thresholds(y, s):
    """Exact finetune quantile-grid algorithm, including array/scalar dtype rules."""
    y, s = validate_scores(y, s)
    grid = np.unique(np.quantile(s, np.linspace(.01, .99, 197)))
    # sklearn zero_division=0 semantics without importing training entrypoint.
    f1, recalls = [], []
    for t in grid:
        p = s >= t
        tp, fp, fn = ((p & (y == 1)).sum(), (p & (y == 0)).sum(), (~p & (y == 1)).sum())
        f1.append(float(2*tp/(2*tp+fp+fn)) if 2*tp+fp+fn else 0.)
        recalls.append(float(tp/(tp+fn)) if tp+fn else 0.)
    likely = float(grid[int(np.argmax(f1))])
    ok = [t for t, r in zip(grid, recalls) if r >= .95]
    uncapped = float(max(ok)) if ok else float(grid[0])
    return dict(suspicious=min(uncapped, likely), likely=likely,
                fallback=not bool(ok), uncapped=uncapped, cap=uncapped > likely)


def threshold_tolerance(expected):
    # Fixed before pool access: at most two float32 ULPs at each metadata cut-off.
    # CSV shortest-decimal float32 export roundtrips to the originating float32;
    # reconstructing that dtype is primary, not widening tolerance after scoring.
    return float(2 * np.spacing(np.float32(expected)))


def validate_validation(upload, predictions, expected_rows=5267, expected_fraud=1061):
    val = [r for r in upload if r['split'] == 'val']
    ids = [r['text_hash'] for r in val]
    predids = [r['text_hash'] for r in predictions]
    require(len(ids) == expected_rows and len(set(ids)) == len(ids))
    require(len(predids) == len(set(predids)) == expected_rows and set(ids) == set(predids))
    require(all(r['split'] == 'val' and r['label'] in {'0', '1'} for r in predictions))
    lookup = {r['text_hash']: r for r in val}
    require(all(r['label'] == lookup[r['text_hash']]['label'] for r in predictions))
    y = np.array([int(r['label']) for r in predictions])
    decimal = np.array([float(r['score']) for r in predictions], dtype=np.float64)
    validate_scores(y, decimal)
    require(int(y.sum()) == expected_fraud)
    # The trainer exports float32 arrays through pandas. Restore their bit values.
    scores = decimal.astype(np.float32)
    require(np.all(np.abs(scores.astype(float) - decimal) <= np.spacing(scores).astype(float)))
    return y, scores, decimal


def diagnostic(y, s):
    y, s = validate_scores(y, np.asarray(s, dtype=np.float64))
    result = {}
    for t in (.0052, THRESHOLDS['candidate']):
        flagged = s >= t
        genuine = y == 0
        result[str(t)] = dict(total=len(y), flagged=int(flagged.sum()),
            flagged_percent=float(100 * flagged.mean()), genuine=int(genuine.sum()),
            genuine_flagged=int((flagged & genuine).sum()),
            genuine_flagged_percent=float(100*(flagged & genuine).sum()/genuine.sum()) if genuine.sum() else None)
    return result


def group_weights(groups, rng):
    unique, inverse = np.unique(groups, return_inverse=True)
    return np.bincount(rng.integers(len(unique), size=len(unique)), minlength=len(unique))[inverse]


def seed_metrics(y, s, threshold, assignments, w=None):
    # The three assignments organize identical public-only predictions. Each seed
    # assembles every held-out fold back in original order, never averages fold rates.
    result = []
    for assignment in assignments:
        a = np.asarray(assignment)
        require(a.shape == y.shape and set(a) == set(range(5)))
        indices = np.sort(np.concatenate([np.flatnonzero(a == k) for k in range(5)]))
        require(np.array_equal(indices, np.arange(len(y))))
        result.append(metric(y[indices], s[indices], threshold, None if w is None else w[indices]))
    return result


def mean_metrics(ms):
    return {k: float(np.mean([m[k] for m in ms])) if all(m[k] is not None for m in ms) else None
            for k in METRICS}


def bootstrap(y, groups, scores, assignments, replicates=2000, seed=20261110, operating=None):
    operating = THRESHOLDS if operating is None else operating
    def evaluate(w=None):
        return {h: mean_metrics(seed_metrics(y, np.asarray(s), operating[h], assignments, w))
                for h, s in scores.items()}
    points = evaluate()
    draws = {h: {k: [] for k in METRICS} for h in scores}
    differences = {k: [] for k in METRICS}
    rng = np.random.default_rng(seed)
    for i in range(replicates):
        w = group_weights(groups, rng)
        ms = evaluate(w)
        for h in scores:
            for k in METRICS:
                if ms[h][k] is not None:
                    draws[h][k].append(ms[h][k])
        for k in METRICS:
            if all(ms[h][k] is not None for h in scores):
                differences[k].append(ms['candidate'][k] - ms['shipped'][k])
        if replicates == 2000 and (i+1) % 250 == 0:
            progress('bootstrap', i+1)
    def interval(values):
        return dict(ci=np.percentile(values, [2.5, 97.5]).tolist() if values else [None, None], valid=len(values))
    return dict(estimates={h: {k: dict(value=points[h][k], **interval(draws[h][k])) for k in METRICS} for h in scores},
                differences={k: dict(value=points['candidate'][k]-points['shipped'][k]
                    if all(points[h][k] is not None for h in scores) else None,
                    **interval(differences[k])) for k in METRICS})


def decision(stats, complete=True):
    if not complete:
        return 'BLOCKED'
    c, s = (stats['estimates'][h] for h in ('candidate', 'shipped'))
    d = stats['differences']['FPR90']
    required = (c['FPR90']['value'], s['FPR90']['value'], c['recall']['value'], *d['ci'])
    if any(v is None or not math.isfinite(v) for v in required) or d['valid'] == 0:
        return 'BLOCKED'
    return 'PASS' if c['FPR90']['value'] < s['FPR90']['value'] and d['ci'][1] < 0 and c['recall']['value'] >= .85 else 'FAIL'


def calibrated(logit_difference, temperature=TEMPERATURE):
    # float32 logit subtraction followed by Python float64 sigmoid, matching
    # MurilScorer; stable branch avoids overflow, no probability clipping.
    x = float(logit_difference) / temperature
    return 1/(1+math.exp(-x)) if x >= 0 else math.exp(x)/(1+math.exp(x))


def shingles(text):
    t = normalise(text)
    return frozenset(t[i:i+5] for i in range(len(t)-4)) if len(t) >= 5 else frozenset({t}) if t else frozenset()


def merge_groups(g, sh):
    # Preserve the prior union order and first-encounter integer IDs exactly.
    parent = list(range(len(g)))
    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    def union(i, j):
        parent[root(j)] = root(i)
    first = {}
    for i, group in enumerate(g):
        if int(group) in first:
            union(i, first[int(group)])
        first[int(group)] = i
    pairs = []
    for i, a in enumerate(sh):
        for j in range(i):
            b = sh[j]
            if a and b and min(len(a), len(b)) >= .70 * max(len(a), len(b)):
                inter = len(a & b)
                if 10*inter >= 7*(len(a)+len(b)-inter):
                    pairs.append([j, i])
                    union(i, j)
    ids = {}
    return [ids.setdefault(root(i), len(ids)) for i in range(len(g))], pairs


def folds(y, g):
    result = []
    for seed in SEEDS:
        a = np.full(len(y), -1)
        for k, (tr, te) in enumerate(SGKF(5, shuffle=True, random_state=seed).split(y, y, g)):
            require(set(g[tr]).isdisjoint(g[te]) and len(np.unique(y[tr])) == len(np.unique(y[te])) == 2)
            a[te] = k
        require((a >= 0).all())
        result.append(a.tolist())
    return result


def check_folds(y, original, merged, pairs, frozen):
    require(y.tolist() == frozen['y'] and original == frozen['original'])
    require(merged == frozen['merged'] and pairs == frozen['pairs'])
    require(folds(y, np.asarray(merged)) == frozen['assignments'])


def fingerprint_chain():
    bp, rp = read_json(PRIOR/'plan.json'), read_json(RELABEL/'plan.json')
    for n in ('cohorts.json', 'folds.json'):
        require(sha(PRIOR/n) == bp['private_input_fingerprints'][n])
        require(sha(PRIOR/n) == rp['fingerprints'][str((PRIOR/n).relative_to(ROOT))])
        require(read_json(PRIOR/n) == read_json(RELABEL/n))
    bs = read_json(PRIOR/'run_started.json')
    require(sha(ROOT/'src/baseline_retrain_experiment.py') == bs['script_sha'])
    require(sha(PRIOR/'run_started.json') == rp['fingerprints'][str((PRIOR/'run_started.json').relative_to(ROOT))])
    require(sha(PRIOR/'plan.json') == rp['fingerprints'][str((PRIOR/'plan.json').relative_to(ROOT))])
    amendment = read_json(RELABEL/'execution_amendment.json')
    require(amendment['plan_sha256'] == sha(RELABEL/'plan.json'))
    require(amendment['old_script_sha256'] == rp['fingerprints']['src/relabel_retrain_experiment.py'])
    require(amendment['corrected_script_sha256'] == sha(ROOT/'src/relabel_retrain_experiment.py'))
    require(read_json(RELABEL/'run_started.json')['started'] is True)
    corrected = read_json(RELABEL/'corrected_run_started.json')
    require(corrected['started'] is True and corrected['no_prior_fits'] is True)
    for n in ('src/textprep.py', 'src/pii.py', 'src/neardup.py', 'data/collected/phones/pool.csv'):
        require(sha(ROOT/n) == bp['fingerprints'][n] == rp['fingerprints'][n])
    require(bp['seeds'] == rp['seeds'] == SEEDS and bp['mask_version'] == rp['mask_version'] == 'v2')
    require(rp['replicates'] == 2000 and rp['bootstrap_seed'] == 20261110)
    return read_json(PRIOR/'folds.json')


def load_cohort(frozen):
    rows = read_csv(POOL)
    require(len(rows) == 985)
    mapping = {}
    for r in rows:
        require(r['label'] in {'0', '1'} and bool(r['group_id']))
        for k, allowed in CATS.items():
            require(r[k] in allowed)
        mapping.setdefault(r['group_id'], len(mapping))
    y = np.asarray([int(r['label']) for r in rows])
    original = [mapping[r['group_id']] for r in rows]
    require(int(y.sum()) == 87 and len(mapping) == 580)
    merged, pairs = merge_groups(original, [shingles(r['text']) for r in rows])
    require(len(set(merged)) == 579)
    check_folds(y, original, merged, pairs, frozen)
    return rows, y


def model_checks():
    metas = {}
    recipe = dict(epochs=3, batch=16, lr=2e-5, max_len=128, seed=42, warmup=.06,
                  weight_decay=.01, grad_clip=1., optimizer='AdamW',
                  schedule='linear warmup + linear decay', aug=False, smoke=False, limit=None)
    for head, bundle in BUNDLES.items():
        for n in MODEL_FILES:
            require(checked_path(bundle/'model'/n).is_file())
        meta = read_json(bundle/'shield_meta.json')
        require(meta['model_name'] == 'google/muril-base-cased' and not meta.get('loso', False))
        require(meta['textprep'] == dict(url_token='<URL>', max_chars=2000))
        require(meta.get('mask_version', 'v2') == 'v2')
        require(all(meta['settings'][k] == v for k, v in recipe.items()))
        config = read_json(bundle/'model/config.json')
        require(config['architectures'] == ['BertForSequenceClassification'])
        require(all(config[k] == v for k, v in dict(model_type='bert', hidden_size=768,
            num_hidden_layers=12, num_attention_heads=12, vocab_size=197285, dtype='float32').items()))
        metas[head] = meta
    c, s = metas['candidate'], metas['shipped']
    require(c['git_commit'] == '3bd7004a1fe2d8f2efbbf0f8e7b673c9b525619f' and c['git_dirty'] is False)
    require(c['best_epoch'] == 3 and c['selected_by'] == 'val F1 at 0.5')
    require(c['mask_version'] == 'v2' and c['settings']['score_held_out'] is False)
    require(c['rows']['test'] is None and c['rows']['adv_test'] is None)
    require(c['threshold_suspicious'] == THRESHOLDS['candidate'] and c['threshold_likely'] == LIKELY)
    require(c['data_sha256'] == PACKAGE_HASHES)
    require(c['split_map_sha256'] == '8263df1c304de7154290f57f648387ddc396cab303630753aa40200619bd4e6c')
    cal = s['calibration']
    require(cal['fit_on'] == 'val' and cal['temperature'] == TEMPERATURE)
    require(cal['threshold_suspicious'] == THRESHOLDS['shipped'] and cal['threshold_likely'] == .43649304384109705)
    # No held-out artifact reads; only test presence at exact declared candidate paths.
    for name in ('predictions_test.csv', 'predictions_adv_test.csv', 'predictions_loso.csv'):
        require(not checked_path(BUNDLES['candidate']/name).exists())
    # Full tokenizer equality is stronger than model-name assumptions.
    tokenizers = [AutoTokenizer.from_pretrained(b/'model', local_files_only=True,
                  trust_remote_code=False) for b in BUNDLES.values()]
    a, b = tokenizers
    require(a.get_vocab() == b.get_vocab() and a.special_tokens_map == b.special_tokens_map)
    require(a.backend_tokenizer.to_str() == b.backend_tokenizer.to_str())
    require(a.padding_side == b.padding_side and a.truncation_side == b.truncation_side)
    return metas


def validation_checks():
    for name, expected in PACKAGE_HASHES.items():
        require(sha(UPLOAD/name) == expected)
    build = read_json(UPLOAD/'build_meta.json')
    require(build['mask_version'] == 'v2' and build['pool_rows'] == 0 and build['rows'] == 49931)
    upload = read_csv(UPLOAD/'messages.csv')
    pred = read_csv(BUNDLES['candidate']/'predictions_val.csv')
    y, scores, decimal = validate_validation(upload, pred)
    got = thresholds(y, scores)
    differences = {k: got[k] - t for k, t in [('suspicious', THRESHOLDS['candidate']), ('likely', LIKELY)]}
    for k, expected in [('suspicious', THRESHOLDS['candidate']), ('likely', LIKELY)]:
        require(abs(differences[k]) <= threshold_tolerance(expected))
    # Validate the saved rounded public summary against restored float32 scores.
    saved = [r for r in read_csv(BUNDLES['candidate']/'val_metrics.csv') if r['slice'] == 'overall']
    require(len(saved) == 1 and int(saved[0]['n']) == 5267 and int(saved[0]['scam']) == 1061)
    recall = metric(y, scores.astype(float), THRESHOLDS['candidate'])['recall']
    require(abs(float(saved[0]['recall_at_suspicious']) - recall) <= .00005)
    return dict(rows=len(y), fraud=int(y.sum()), genuine=int((y == 0).sum()),
                reconstructed=got, precision_difference=differences,
                tolerances={k: threshold_tolerance(t) for k, t in [('suspicious', THRESHOLDS['candidate']), ('likely', LIKELY)]},
                decimal_reconstruction_max_error=float(np.max(np.abs(scores.astype(float)-decimal))),
                recall_at_locked=recall, diagnostic=diagnostic(y, scores))


def manifest():
    return {str(p.relative_to(ROOT)): sha(p) for p in sorted(INPUTS)}


def frozen(plan):
    require(manifest() == plan['fingerprints'])
    require(environment() == plan['environment'])
    require(plan['protocol'] == protocol())


def protocol():
    return dict(seeds=SEEDS, bootstrap_seed=20261110, replicates=2000,
                thresholds=THRESHOLDS, candidate_likely=LIKELY, temperature=TEMPERATURE,
                candidate_score='float32 softmax P(fraud), unrounded',
                shipped_score='float32 fraud-minus-genuine logits; float64 sigmoid(difference/T)',
                max_len=128, batch=32, threads=1, inference_seed=42, device='cpu', dtype='float32',
                padding='dynamic', truncation=True, mask_version='v2', mask_pii=True,
                rerun_tolerance=0, threshold_tolerance='two float32 ULPs at each metadata threshold',
                roc='ties together; first exact target; linear interpolation',
                bootstrap='paired whole merged groups; per-seed metrics averaged within each draw',
                real_test_hash='NOT CHECKED: reading is forbidden')


def preflight():
    global STAGE
    if checked_path(OUT).exists():
        raise FileExistsError()
    STAGE = 'models'
    metas = model_checks()
    progress(STAGE, 1)
    STAGE = 'validation'
    val = validation_checks()
    progress(STAGE, 1)
    STAGE = 'chain'
    ff = fingerprint_chain()
    progress(STAGE, 1)
    STAGE = 'cohort'
    rows, y = load_cohort(ff)
    progress(STAGE, len(rows))
    initial = manifest()
    plan = dict(protocol=protocol(), fingerprints=initial, environment=environment(),
                training_environments={h: m['versions'] for h, m in metas.items()}, validation=val,
                cohort=dict(rows=len(rows), fraud=int(y.sum()), genuine=int((y == 0).sum()), merged_groups=579),
                boundary='Python audit + lexical/symlink guards, native output suppression; not an OS guarantee')
    require(manifest() == initial)
    checked_path(OUT).mkdir(mode=0o700, exist_ok=False)
    dump('plan.json', plan)
    dump('preflight_success.json', dict(plan_sha256=sha(OUT/'plan.json'), success=True))
    progress('preflight', 1)


def load_plan():
    p = read_json(OUT/'plan.json')
    marker = read_json(OUT/'preflight_success.json')
    require(marker['success'] is True and marker['plan_sha256'] == sha(OUT/'plan.json'))
    frozen(p)
    return p


def infer(rows):
    texts = [model_text(r['text'], mask_pii=True, mask_version='v2') for r in rows]
    scores = {}
    for h, bundle in BUNDLES.items():
        tok = AutoTokenizer.from_pretrained(bundle/'model', local_files_only=True, trust_remote_code=False)
        model = AutoModel.from_pretrained(bundle/'model', local_files_only=True,
                    trust_remote_code=False, dtype=torch.float32).to('cpu').eval()
        require(all(p.dtype == torch.float32 and p.device.type == 'cpu' for p in model.parameters()))
        values = []
        with torch.inference_mode():
            for start in range(0, len(texts), 32):
                enc = tok(texts[start:start+32], truncation=True, max_length=128, padding=True, return_tensors='pt')
                logits = model(**enc).logits.float()
                require(logits.shape == (min(32, len(texts)-start), 2))
                if h == 'candidate':
                    values.extend(torch.softmax(logits, dim=-1)[:, 1].cpu().numpy().astype(float).tolist())
                else:
                    values.extend(calibrated(v) for v in (logits[:, 1]-logits[:, 0]).cpu().numpy())
                if start % 160 == 0 or start+32 >= len(texts):
                    progress(h, min(start+32, len(texts)))
        validate_scores(np.zeros(len(rows)), values)
        scores[h] = np.asarray(values, dtype=np.float64)
        del model, tok, enc, logits
        gc.collect()
    return scores


def aggregate(rows, y, ff, scores, val):
    assignments = ff['assignments']
    stats = bootstrap(y, np.asarray(ff['merged']), scores, assignments)
    result = dict(decision=decision(stats), overall=stats,
                  per_seed={h: seed_metrics(y, s, THRESHOLDS[h], assignments) for h, s in scores.items()},
                  coverage={h: len(s) for h, s in scores.items()},
                  validation=val, pool_diagnostic=diagnostic(y, scores['candidate']), subgroups=[])
    for column, allowed in CATS.items():
        for value in sorted(allowed):
            keep = np.asarray([r[column] == value for r in rows])
            if not keep.any():
                continue
            result['subgroups'].append(dict(column=column, value=value, rows=int(keep.sum()),
                fraud=int(y[keep].sum()), genuine=int((y[keep] == 0).sum()),
                groups=len(set(np.asarray(ff['merged'])[keep])),
                metrics={h: metric(y[keep], s[keep], THRESHOLDS[h]) for h, s in scores.items()}))
    return result


def run(verify=False):
    global STAGE
    p = load_plan()
    # Lock the attempt before expensive work. A failed attempt is never resumed
    # by overwriting artifacts, nor mistaken for successful preflight/results.
    prefix = 'verify' if verify else 'run'
    if verify:
        old_manifest = read_json(OUT/'run_success.json')
        require(old_manifest['plan_sha256'] == sha(OUT/'plan.json'))
        for n, h in old_manifest['outputs'].items():
            require(n in {'predictions.json', 'aggregates.json'} and sha(OUT/n) == h)
    else:
        for n in ('predictions.json', 'aggregates.json', 'run_success.json'):
            require(not checked_path(OUT/n).exists())
    dump(prefix+'_started.json', dict(plan_sha256=sha(OUT/'plan.json')))
    STAGE = 'chain'
    ff = fingerprint_chain()
    STAGE = 'cohort'
    rows, y = load_cohort(ff)
    STAGE = 'run'
    scores = infer(rows)
    STAGE = 'bootstrap'
    results = aggregate(rows, y, ff, scores, p['validation'])
    require(results['decision'] in {'PASS', 'FAIL'})
    predictions = dict(y=y.tolist(), original=ff['original'], merged=ff['merged'],
                       assignments=ff['assignments'], scores={h: s.tolist() for h, s in scores.items()})
    frozen(p)
    if verify:
        require(predictions == read_json(OUT/'predictions.json'))
        require(results == read_json(OUT/'aggregates.json'))
        dump('verify_success.json', dict(plan_sha256=sha(OUT/'plan.json'), exact_numeric_equality=True,
             outputs=old_manifest['outputs'], input_hashes_unchanged=True))
    else:
        dump('predictions.json', predictions)
        dump('aggregates.json', results)
        dump('run_success.json', dict(plan_sha256=sha(OUT/'plan.json'),
             outputs={n: sha(OUT/n) for n in ('predictions.json', 'aggregates.json')}))
    progress(prefix, 1)


def main():
    global STAGE
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for option in ('preflight', 'run', 'verify'):
        mode.add_argument('--'+option, action='store_true')
    args = parser.parse_args()
    install_boundary()
    try:
        STAGE = 'libraries'
        libraries()
        BOUNDARY.startup = False
        progress(STAGE, 1)
        if args.preflight:
            preflight()
        else:
            run(args.verify)
    except BaseException as error:
        progress(STAGE, completed=DENIAL, error=error)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
