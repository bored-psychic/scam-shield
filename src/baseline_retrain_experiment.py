"""Exclusive-create, offline development-pool experiment. Never imports baseline.py.

The audit hook is a boundary for trusted installed libraries, not an OS sandbox.
All data-dependent work runs with both native output descriptors discarded.
Only source-defined aggregate progress records use the saved terminal descriptor.
"""
import os
import sys
sys.dont_write_bytecode = True
for _key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS',
             'VECLIB_MAXIMUM_THREADS', 'NUMEXPR_NUM_THREADS', 'BLIS_NUM_THREADS',
             'LOKY_MAX_CPU_COUNT'):
    os.environ[_key] = '1'
os.environ.update(PYTHONDONTWRITEBYTECODE='1', HF_HUB_OFFLINE='1',
                  TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1',
                  DO_NOT_TRACK='1', TOKENIZERS_PARALLELISM='false', TLDEXTRACT_CACHE='')
import ast
import builtins
import csv
csv.field_size_limit(100_000_000)
import hashlib
import json
import math
import re
import subprocess
import time
import warnings
from collections import Counter, defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data/collected/phones/experiments/baseline_retrain_v1'
REPORT = ROOT / 'reports/baseline_retrain_experiment_v1.md'
POOL = ROOT / 'data/collected/phones/pool.csv'
CACHE = ROOT / 'data/collected/phones/pool_scored_v1.csv'
SEEDS = [20261106, 20261107, 20261108]
CAND = ['V2-w1', 'V2-w3', 'V3']
HEADS = ['V0', 'V1', *CAND, 'MuRIL']
CAPTION = 'Development-pool results obtained after the real-test evaluation.'
CATS = {'kw_bucket': {'investment', 'task', 'loan', 'kyc-bank', 'delivery', 'other'},
        'sender_kind': {'dlt_header', 'short_code', 'mobile_number', 'other', 'n/a'},
        'language': {'en', 'hi', 'kn', 'hinglish', 'mixed', 'unknown'},
        'label_priority': {'1', '2', '3', '4'}}
LEVELS = {'no_warning_signs', 'suspicious', 'likely_scam', 'cant_judge', 'promotional'}
SOURCE = ['AGENTS.md', 'CLAUDE.md', 'src/baseline.py', 'src/textprep.py', 'src/pii.py',
          'src/neardup.py', 'src/shield/messages/text_head.py', 'src/shield/core/router.py',
          'src/shield/core/report.py', 'src/shield/config.py', 'src/pool_diagnosis.py',
          'src/pool_counterfactual.py', 'reports/pool_diagnosis_v1.md',
          'reports/pool_counterfactual_v1.md']
INPUTS = ['data/collected/phones/pool.csv', 'data/collected/phones/pool_scored_v1.csv',
          'data/final/messages.csv', 'data/final/split_map.csv', 'models/text_baseline.joblib']
STAGE = 'startup'
TERMINAL = None
ERRORS = {k for k, v in vars(builtins).items() if isinstance(v, type) and issubclass(v, BaseException)} | {"Error"}


def progress(stage, **counts):
    assert stage in {'startup', 'self_test', 'preflight', 'cache', 'recipe', 'grouping',
                     'public', 'fit', 'bootstrap', 'regression', 'verify', 'run', 'report'}
    assert set(counts) <= {'completed', 'seconds', 'rows', 'mismatches', 'error'}
    for k, v in counts.items():
        assert (k == 'error' and v in ERRORS) or (k != 'error' and type(v) in (int, float) and math.isfinite(v))
    os.write(TERMINAL, (json.dumps(dict(stage=stage, **counts)) + '\n').encode())


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def git(*args):
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, check=False)


def ignore_check():
    paths = [str(OUT.relative_to(ROOT)) + '/',
             str(OUT.relative_to(ROOT)) + '/plan.json',
             str(OUT.relative_to(ROOT)) + '/candidate.joblib']
    for p in paths:
        assert git('check-ignore', '-q', p).returncode == 0
    assert not git('ls-files', '--', str(OUT.relative_to(ROOT)),
                   str(REPORT.relative_to(ROOT)), 'src/baseline_retrain_experiment.py').stdout


def guard():
    global TERMINAL
    TERMINAL = os.dup(1)
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    os.dup2(null, 2)
    os.close(null)
    os.umask(0o077)
    warnings.filterwarnings('ignore')
    import tempfile
    tempfile.tempdir = str(OUT)
    os.environ.update(TMPDIR=str(OUT), JOBLIB_TEMP_FOLDER=str(OUT),
                      XDG_CACHE_HOME=str(OUT), MPLCONFIGDIR=str(OUT))

    def pathof(p):
        if isinstance(p, int):
            return None
        return Path(os.path.abspath(os.fsdecode(p)))

    def protected(p):
        if p is None:
            return False
        def forbidden(q):
            return (('data', 'real') in tuple(zip(q.parts, q.parts[1:])) or
                    q.name in {'real_test_v1.csv', 'eval_real.py', 'intake_real.py', 'messages_adv_test.csv'})
        # Reject lexical protected paths before resolving any symlink component.
        if forbidden(p):
            return True
        return forbidden(p.resolve())

    def writable(p):
        return p is not None and (p == REPORT or OUT == p or OUT in p.parents) and not p.is_symlink()

    def audit(event, args):
        if event == 'import' and any(x in args[0].split('.') for x in
                                    ('baseline', 'eval_real', 'intake_real', 'build_text', 'finetune', 'augment')):
            raise PermissionError()
        if event.startswith(('socket.', 'http.client.')) or event == 'urllib.Request':
            raise PermissionError()
        if event in {'subprocess.Popen', 'os.system', 'os.posix_spawn', 'os.fork', 'os.forkpty'}:
            raise PermissionError()
        if event in {'open', 'os.listdir', 'os.scandir', 'os.chdir'}:
            p = pathof(args[0])
            if protected(p):
                raise PermissionError()
            if event == 'open' and p:
                resolved = p.resolve()
                if ROOT/'data' in resolved.parents and resolved not in [ROOT/n for n in INPUTS] and OUT not in resolved.parents:
                    raise PermissionError()
                if ROOT/'models' in resolved.parents and resolved != ROOT/'models/text_baseline.joblib':
                    raise PermissionError()
            # Prevent accidental enumeration of any data directory.
            if event in {'os.listdir', 'os.scandir'} and p and ROOT / 'data' in (p, *p.parents) and p != OUT:
                raise PermissionError()
            if event == 'open':
                mode, flags = args[1:3]
                write = (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
                if write and not writable(p):
                    raise PermissionError()
                if write and p and p.exists() and flags & os.O_TRUNC:
                    raise FileExistsError()
        if event in {'os.mkdir', 'os.remove', 'os.rename', 'os.rmdir', 'os.link', 'os.symlink', 'os.truncate', 'os.chmod', 'os.chown', 'os.utime'}:
            if not (writable(pathof(args[0])) or (event == 'os.mkdir' and pathof(args[0]) == OUT.parent)) or event in {'os.rename', 'os.link', 'os.symlink'}:
                raise PermissionError()
    sys.addaudithook(audit)


def dump(name, value, immutable=False):
    p = OUT / name
    with p.open('x', encoding='utf8') as f:
        json.dump(value, f, allow_nan=False, sort_keys=True)
    if immutable:
        p.chmod(0o400)


def read(name):
    return json.loads((OUT / name).read_text())


def libraries():
    global np, model_text, normalise, SGKF, TfidfVectorizer, LogisticRegression
    import numpy as np
    from textprep import model_text
    from neardup import normalise
    from sklearn.model_selection import StratifiedGroupKFold as SGKF
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression


def constructors():
    return (TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 4), min_df=3,
                            max_features=200000, sublinear_tf=True),
            LogisticRegression(max_iter=2000, class_weight='balanced'))


def load_data():
    with POOL.open(newline='', encoding='utf-8-sig') as f:
        rd = csv.DictReader(f)
        known = {'id', 'text', 'label', 'language', 'category', 'overlap', 'source_row_hash',
                 'source', 'source_type', 'sender_kind', 'group_id', 'group_size',
                 'label_priority', 'kw_bucket', 'provenance', 'is_synthetic'}
        assert set(rd.fieldnames) <= known and len(rd.fieldnames) == len(set(rd.fieldnames))
        rows = list(rd)
    assert len(rows) == 985
    mapping = {}
    for r in rows:
        assert r['label'] in {'0', '1'} and r['group_id']
        for k, allowed in CATS.items():
            assert r[k] in allowed
        mapping.setdefault(r['group_id'], len(mapping))
    y = np.array([int(r['label']) for r in rows])
    g = np.array([mapping[r['group_id']] for r in rows])
    with CACHE.open(newline='', encoding='utf-8-sig') as f:
        rd = csv.DictReader(f)
        expected = {'head', 'row_id', 'label', 'group_id', *CATS, 'level', 'text_score',
                    'evidence_ids', 'link_levels', 'lang_cap', 'status'}
        assert set(rd.fieldnames) == expected
        cache = list(rd)
    heads = {}
    for h in ('baseline', 'muril'):
        rs = [r for r in cache if r['head'] == h]
        assert len(rs) == 985 and sorted(int(r['row_id']) for r in rs) == list(range(985))
        rs.sort(key=lambda r: int(r['row_id']))
        for i, (r, raw) in enumerate(zip(rs, rows)):
            assert r['label'] == raw['label']
            assert int(r['group_id']) == g[i]
            for k in CATS:
                assert r[k] == raw[k] and r[k] in CATS[k]
            assert r['status'] == 'ok' or r['status'] in ERRORS
            assert r['level'] in LEVELS | {''}
            assert r['lang_cap'] in {'True', 'False', ''}
            if r['text_score']:
                assert r['status'] == 'ok' and math.isfinite(float(r['text_score'])) and 0 <= float(r['text_score']) <= 1
            if r['status'] != 'ok':
                assert not r['text_score'] and not r['level']
            assert set(json.loads(r['link_levels'])) <= LEVELS
            ev = json.loads(r['evidence_ids'])
            assert all(isinstance(v, str) and re.fullmatch(r'(?:rule|model|link|sender|lang|fold|tactic)\.[a-z_]+', v) for v in ev)
        heads[h] = np.array([float(r['text_score']) if r['text_score'] else np.nan for r in rs])
    assert len(cache) == 1970
    return rows, y, g, heads


def preprocess(texts, mask):
    return [model_text(t, mask_pii=True, mask_version=mask) for t in texts]


def rounded(s):
    # Same Python round used by router r3, rather than NumPy's halfway implementation.
    return np.array([round(float(v), 3) if np.isfinite(v) else np.nan for v in s])


def shingles(t):
    t = normalise(t)
    # Short nonempty strings match only themselves; empty strings never connect.
    return frozenset(sys.intern(t[i:i+5]) for i in range(len(t)-4)) if len(t) >= 5 else frozenset({t}) if t else frozenset()


def similar(a, b):
    if not a or not b or min(len(a), len(b)) < .70 * max(len(a), len(b)):
        return False
    inter = len(a & b)
    return 10 * inter >= 7 * (len(a) + len(b) - inter)


def neighbor_rows(queries, targets):
    # Exact prefix filter, not LSH. With Jaccard >= .70, intersection is at
    # least ceil(.70 * max(lengths)). Under one global token order, the first
    # shared token must occur in both prefixes of length n-ceil(.70*n)+1.
    # Every qualifying pair therefore survives; each survivor is checked exactly.
    frequency = Counter(token for sh in queries+targets for token in sh)
    token_ids = {t:i for i,t in enumerate(frequency)}
    nbytes = (len(token_ids)+7)//8
    def bits(sh):
        data = bytearray(nbytes)
        for token in sh:
            k = token_ids[token]
            data[k//8] |= 1 << (k%8)
        return int.from_bytes(data, 'little')
    target_bits = [bits(sh) for sh in targets]
    def exact(a, abit, j):
        b = targets[j]
        if not a or not b or 10*min(len(a),len(b)) < 7*max(len(a),len(b)):
            return False
        intersection = (abit & target_bits[j]).bit_count()
        return 10*intersection >= 7*(len(a)+len(b)-intersection)
    def prefix(sh):
        n = len(sh)
        return sorted(sh, key=lambda t: (frequency[t], t))[:n-(7*n+9)//10+1] if n else []
    index = defaultdict(int)
    lengths = defaultdict(int)
    for j, sh in enumerate(targets):
        bit = 1 << j
        lengths[len(sh)] |= bit
        for token in prefix(sh):
            index[token] |= bit
    size_masks = {}
    def size_mask(n):
        if n not in size_masks:
            mask = 0
            for m, rowmask in lengths.items():
                if 10*min(n,m) >= 7*max(n,m):
                    mask |= rowmask
            size_masks[n] = mask
        return size_masks[n]
    result = set()
    for i, sh in enumerate(queries):
        bits_for_query = bits(sh)
        candidates = 0
        for token in prefix(sh):
            candidates |= index.get(token, 0)
        candidates &= size_mask(len(sh))
        while candidates:
            first = candidates & -candidates
            j = first.bit_length()-1
            candidates ^= first
            if exact(sh, bits_for_query, j):
                result.add(i)
                break
        if (i+1) % 5000 == 0:
            progress('public', rows=i+1)

    return result


def merge_groups(g, sh):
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
    for i in range(len(sh)):
        for j in range(i):
            if similar(sh[i], sh[j]):
                pairs.append([j, i])
                union(i, j)
    ids = {}
    return np.array([ids.setdefault(root(i), len(ids)) for i in range(len(g))]), pairs


def folds(y, g):
    result = []
    for seed in SEEDS:
        assignment = np.full(len(y), -1)
        for k, (tr, te) in enumerate(SGKF(5, shuffle=True, random_state=seed).split(y, y, g)):
            assert set(g[tr]).isdisjoint(g[te])
            assert len(np.unique(y[tr])) == len(np.unique(y[te])) == 2
            assignment[te] = k
        assert (assignment >= 0).all()
        result.append(assignment.tolist())
    return result


def group_stats(y, g):
    sizes = np.bincount(g)
    return dict(groups=len(sizes), min_size=int(sizes.min()), max_size=int(sizes.max()),
                median_size=float(np.median(sizes)), largest_share=float(sizes.max()/len(y)),
                mixed=sum(len(np.unique(y[g == x])) == 2 for x in np.unique(g)),
                scam_groups=len(np.unique(g[y == 1])))


def public_cohorts(pooltexts, poolsh, mask):
    with (ROOT / 'data/final/split_map.csv').open(newline='') as f:
        rd = csv.DictReader(f)
        membership = {r['text_hash']: r['split'] for r in rd}
    train, val = [], []
    with (ROOT / 'data/final/messages.csv').open(newline='') as f:
        for position, r in enumerate(csv.DictReader(f)):
            split = membership.get(r['text_hash'])
            if split not in {'train', 'val'}:
                continue  # Do not select, preprocess or analyse test text.
            assert r['split'] == split and r['label'] in {'0', '1'}
            item = (position, r['text'], int(r['label']))
            (train if split == 'train' else val).append(item)
    pt = preprocess([t[1] for t in train], mask)
    vt = preprocess([t[1] for t in val], mask)
    rawpool, modelpool = set(pooltexts), set(preprocess(pooltexts, mask))
    rawexact = {i for i, t in enumerate(train) if t[1] in rawpool}
    modelexact = {i for i, t in enumerate(pt) if t in modelpool}
    exact = rawexact | modelexact
    trainsh = [shingles(t[1]) for t in train]
    valsh = [shingles(t[1]) for t in val]
    near = neighbor_rows(trainsh, poolsh)
    progress('public', completed=1)
    keep = [i for i in range(len(train)) if i not in exact | near]
    # Dedicated regression refits exclude both model-exact and normalized neighbors.
    valmodels = set(vt)
    regpublicbad = neighbor_rows([trainsh[i] for i in keep], valsh)
    progress('public', completed=2)
    regpublicbad |= {j for j, i in enumerate(keep) if pt[i] in valmodels}
    regpoolbad = neighbor_rows(poolsh, valsh)
    regpoolbad |= {i for i, t in enumerate(preprocess(pooltexts, mask)) if t in valmodels}
    valpool = neighbor_rows(valsh, poolsh)
    valtrain = neighbor_rows(valsh, [trainsh[i] for i in keep])
    progress('public', completed=3)
    keptmodels = {pt[i] for i in keep}
    stats = dict(public_train_before=len(train), public_validation=len(val),
                 raw_exact=len(rawexact), model_exact=len(modelexact), exact_union=len(exact),
                 additional_near=len(near-exact), public_train_after=len(keep),
                 validation_pool_near=len(valpool), validation_train_near=len(valtrain),
                 validation_pool_exact=sum(t in modelpool for t in vt),
                 validation_train_exact=sum(t in keptmodels for t in vt),
                 regression_public_excluded=len(regpublicbad), regression_pool_excluded=len(regpoolbad))
    data = dict(public_ids=[train[i][0] for i in keep], public_text=[pt[i] for i in keep],
                public_y=[train[i][2] for i in keep], val_ids=[v[0] for v in val],
                val_text=vt, val_y=[v[2] for v in val],
                regression_public_keep=[j for j in range(len(keep)) if j not in regpublicbad],
                regression_pool_keep=[i for i in range(len(pooltexts)) if i not in regpoolbad])
    return data, stats


def preflight(initial):
    global STAGE
    assert not OUT.exists() and not REPORT.exists()
    OUT.mkdir(mode=0o700, parents=True, exist_ok=False)
    STAGE = 'preflight'
    libraries()
    fingerprints = {p: sha(ROOT/p) for p in SOURCE + INPUTS if (ROOT/p).is_file()}
    STAGE = 'cache'
    rows, y, original, cache = load_data()
    from shield.messages.text_head import load_baseline
    tm = load_baseline()
    vec, clf = constructors()
    STAGE = 'recipe'
    src = ast.parse((ROOT/'src/baseline.py').read_text())
    calls = [n for n in ast.walk(src) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    for name, expected in [('TfidfVectorizer', dict(analyzer='char_wb', ngram_range=(2,4), min_df=3, max_features=200000, sublinear_tf=True)),
                           ('LogisticRegression', dict(max_iter=2000, class_weight='balanced'))]:
        assert any(n.func.id == name and {k.arg: ast.literal_eval(k.value) for k in n.keywords} == expected for n in calls if n.func.id == name)
    assert tm.vec.get_params() == vec.get_params()
    assert tm.clf.get_params() == clf.get_params()
    texts = [r['text'] for r in rows]
    prepared = preprocess(texts, tm.mask_version)
    scores = tm.clf.predict_proba(tm.vec.transform(prepared))[:, 1]
    good = np.isfinite(cache['baseline'])
    mismatch = int(np.sum(rounded(scores)[good] != cache['baseline'][good]))
    progress('cache', rows=985, mismatches=mismatch)
    assert mismatch == 0
    STAGE = 'grouping'
    sh = [shingles(t) for t in texts]
    merged, pairs = merge_groups(original, sh)
    finalfolds = folds(y, merged)
    originalfolds = folds(y, original)
    leakage = []
    for a, b in zip(originalfolds, finalfolds):
        leakage.append([len({r for i, j in pairs if a[i] != a[j] for r in (i,j)}),
                        len({r for i, j in pairs if b[i] != b[j] for r in (i,j)})])
    assert all(v[1] == 0 for v in leakage)
    STAGE = 'public'
    progress('public', rows=len(texts))
    cohorts, publicstats = public_cohorts(texts, sh, tm.mask_version)
    import sklearn, scipy, joblib
    params = dict(vectorizer=vec.get_params(), classifier=clf.get_params())
    # All parameter strings are trusted constructor defaults, never estimator content.
    assert params['vectorizer']['dtype'] is np.float64
    params['vectorizer']['dtype'] = 'float64'
    assert all(not callable(v) for d in params.values() for v in d.values())
    frozen = dict(version=1, seeds=SEEDS, bootstrap_seed=20261109, replicates=2000,
                  candidates=CAND, selection='min_mean_FPR90_tie_1e-6_order',
                  criteria=dict(fpr_improvement=.15, recall=.85, regression_f1=.03),
                  fingerprints=fingerprints, initial_worktree=initial,
                  recipe=params, versions=dict(python=sys.version.split()[0], numpy=np.__version__,
                  sklearn=sklearn.__version__, scipy=scipy.__version__, joblib=joblib.__version__),
                  mask_version=tm.mask_version, thresholds=list(tm.thresholds),
                  implemented_thresholds=[round(float(t),3) for t in tm.thresholds],
                  muril_thresholds=[.103,.436], cache_mismatches=mismatch,
                  original=group_stats(y, original), merged=group_stats(y, merged),
                  labels=np.bincount(y).tolist(), leakage=leakage, public=publicstats,
                  preprocessing='model_text_mask_pii_true_shipped_mask',
                  grouping='normalise_first2000_char5_jaccard_0.70_exact_short_nonempty',
                  router='omitted_resource_scope', optional_unfiltered_control='omitted')
    dump('cohorts.json', cohorts, True)
    dump('folds.json', dict(y=y.tolist(), original=original.tolist(), merged=merged.tolist(),
                            assignments=finalfolds, pairs=pairs), True)
    dump('references.json', {h: [float(s) if np.isfinite(s) else None for s in ss]
                            for h, ss in dict(V0=scores, MuRIL=cache['muril']).items()}, True)
    frozen['private_input_fingerprints'] = {n: sha(OUT/n) for n in ('cohorts.json','folds.json','references.json')}
    dump('plan.json', frozen, True)
    progress('preflight', rows=len(rows), completed=1)


def metric(y, s, thresholds, w=None):
    if w is None:
        w = np.ones(len(y))
    good = np.isfinite(s) & (w > 0)
    yy, ss, ww = y[good], s[good], w[good]
    div = lambda a, b: float(a/b) if b else None
    p = ss >= thresholds[0]
    tp, fp, tn, fn = [float(ww[m].sum()) for m in ((yy==1)&p, (yy==0)&p, (yy==0)&~p, (yy==1)&~p)]
    order = np.argsort(-ss, kind='stable')
    sy, sw, st = yy[order], ww[order], ss[order]
    ends = np.r_[np.flatnonzero(np.diff(st)) + 1, len(st)] if len(st) else []
    pos, neg = float(ww[yy==1].sum()), float(ww[yy==0].sum())
    auc = f90 = f95 = None
    if pos and neg:
        tpr = np.r_[0, np.cumsum(sw*(sy==1))[np.array(ends)-1]/pos]
        fpr = np.r_[0, np.cumsum(sw*(sy==0))[np.array(ends)-1]/neg]
        auc = float(np.sum(np.diff(fpr)*(tpr[1:]+tpr[:-1])/2))
        def interp(target):
            k = int(np.searchsorted(tpr, target, side='left'))
            return float(fpr[k] if tpr[k] == target else fpr[k-1]+(target-tpr[k-1])*(fpr[k]-fpr[k-1])/(tpr[k]-tpr[k-1]))
        f90, f95 = interp(.90), interp(.95)
    return dict(AUROC=auc, FPR90=f90, FPR95=f95, precision=div(tp,tp+fp), recall=div(tp,tp+fn),
                F1=div(2*tp,2*tp+fp+fn), FPR=div(fp,fp+tn),
                likely_genuine=div(float(ww[(yy==0)&(ss>=thresholds[1])].sum()),neg),
                likely_scam=div(float(ww[(yy==1)&(ss>=thresholds[1])].sum()),pos),
                TP=tp, FP=fp, TN=tn, FN=fn)


METRICS = ['AUROC','FPR90','FPR95','precision','recall','F1','FPR','likely_genuine','likely_scam']


def sample_weights(npublic, npool, variant):
    assert variant in CAND + ['V1']
    return np.r_[np.ones(npublic), np.full(npool, 3. if variant == 'V2-w3' else 1.)]


def fit_one(name, texts, y, weights, predict, metadata, records):
    global STAGE
    STAGE = 'fit'
    start = time.monotonic()
    vec, clf = constructors()
    try:
        from sklearn.exceptions import ConvergenceWarning
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always', ConvergenceWarning)
            x = vec.fit_transform(texts)
            clf.fit(x, y, sample_weight=weights)
        converged = not any(issubclass(w.category, ConvergenceWarning) for w in caught)
        values = clf.predict_proba(vec.transform(predict))[:,1]
        assert np.isfinite(values).all()
        import joblib
        with (OUT/(name+'.joblib')).open('xb') as f:
            joblib.dump(dict(vectorizer=vec, model=clf), f)
        record = dict(metadata, seconds=time.monotonic()-start, vocabulary_size=len(vec.vocabulary_),
                      converged=converged, iterations=int(clf.n_iter_.max()), train_rows=len(y),
                      train_scam=int(np.sum(y)), status='ok')
        records.append(record)
        dump(name+'_fit.json', record)
        progress('fit', completed=len(records), seconds=record['seconds'])
        return values
    except BaseException as e:
        error = type(e).__name__ if type(e).__name__ in ERRORS else 'Exception'
        record = dict(metadata, seconds=time.monotonic()-start, status=error)
        records.append(record)
        dump(name+'_fit.json', record)
        progress('fit', completed=len(records), error=error)
        return np.full(len(predict), np.nan)


def matrices(plan, refs, pred):
    return {h: rounded(np.array(refs[h], dtype=float))[None,:].repeat(3,axis=0)
            if h in refs else rounded(np.array(pred[h], dtype=float).ravel()).reshape(3,-1) for h in HEADS}


def thresholds(plan, h):
    return plan['muril_thresholds'] if h == 'MuRIL' else plan['implemented_thresholds']


def paired_stats(plan, f, scores):
    global STAGE
    STAGE = 'bootstrap'
    y, g = np.array(f['y']), np.array(f['merged'])
    rng = np.random.default_rng(plan['bootstrap_seed'])
    ng = len(np.unique(g))
    base, draws = {}, {}
    perseed = {h:[metric(y,s,thresholds(plan,h)) for s in a] for h,a in scores.items()}
    for h in HEADS:
        for k in METRICS:
            v = [r[k] for r in perseed[h]]
            base[h,k] = float(np.mean(v)) if all(x is not None for x in v) else None
            draws[h,k] = []
    comparisons = [(h,r) for h in ['V1',*CAND] for r in ['V0','V1','MuRIL'] if h != r]
    diffs = {(h,r,k):[] for h,r in comparisons for k in METRICS}
    pairedpoint = {}
    for h,r in comparisons:
        mask = np.isfinite(scores[h]).all(axis=0)&np.isfinite(scores[r]).all(axis=0)
        for k in METRICS:
            a = [metric(y[mask],s[mask],thresholds(plan,h))[k] for s in scores[h]]
            b = [metric(y[mask],s[mask],thresholds(plan,r))[k] for s in scores[r]]
            pairedpoint[h,r,k] = float(np.mean(a)-np.mean(b)) if all(v is not None for v in a+b) else None
    for rep in range(plan['replicates']):
        w = np.bincount(rng.integers(ng,size=ng),minlength=ng)[g]
        for h in HEADS:
            mm = [metric(y,s,thresholds(plan,h),w) for s in scores[h]]
            for k in METRICS:
                v = [m[k] for m in mm]
                if all(x is not None for x in v):
                    draws[h,k].append(float(np.mean(v)))
        for h,r in comparisons:
            mask = np.isfinite(scores[h]).all(axis=0)&np.isfinite(scores[r]).all(axis=0)
            a = [metric(y[mask],s[mask],thresholds(plan,h),w[mask]) for s in scores[h]]
            b = [metric(y[mask],s[mask],thresholds(plan,r),w[mask]) for s in scores[r]]
            for k in METRICS:
                vals = [m[k] for m in a+b]
                if all(v is not None for v in vals):
                    diffs[h,r,k].append(float(np.mean([m[k] for m in a])-np.mean([m[k] for m in b])))
        if (rep+1) % 100 == 0:
            progress('bootstrap', completed=rep+1)
    def ci(values):
        return dict(interval=np.percentile(values,[2.5,97.5]).tolist() if values else [None,None], valid=len(values))
    estimates = {h:{k:dict(mean=base[h,k], minimum=min(m[k] for m in perseed[h]) if base[h,k] is not None else None,
                            maximum=max(m[k] for m in perseed[h]) if base[h,k] is not None else None,
                            **ci(draws[h,k])) for k in METRICS} for h in HEADS}
    paired = [dict(candidate=h, reference=r, metric=k, difference=pairedpoint[h,r,k],
                   matched_rows=int((np.isfinite(scores[h]).all(axis=0)&np.isfinite(scores[r]).all(axis=0)).sum()),
                   **ci(diffs[h,r,k])) for h,r in comparisons for k in METRICS]
    return perseed, estimates, paired


def select(estimates, complete):
    eligible = [h for h in CAND if complete[h]]
    if not eligible:
        return None
    best = min(estimates[h]['FPR90']['mean'] for h in eligible)
    return next(h for h in CAND if h in eligible and estimates[h]['FPR90']['mean'] <= best+1e-6)


def criteria(estimates, paired, complete, selected, regression):
    out = {}
    for h in CAND:
        if not complete[h]:
            out[h] = ['not evaluated']*3
            continue
        ds = [next(d for d in paired if d['candidate']==h and d['reference']==r and d['metric']=='FPR90') for r in ['V0','V1']]
        c1 = None if any(d['difference'] is None or d['interval'][1] is None for d in ds) else all(d['difference'] <= -.15+1e-12 and d['interval'][1] < 0 for d in ds)
        c2 = estimates[h]['recall']['mean'] >= .85
        c3 = None if h != selected or not regression or regression['candidate']['F1'] is None or regression['V0']['F1'] is None else abs(regression['candidate']['F1']-regression['V0']['F1']) <= .03+1e-12
        out[h] = ['not evaluated' if c1 is None else 'passed' if c1 else 'failed', 'passed' if c2 else 'failed',
                  'not evaluated' if c3 is None else 'passed' if c3 else 'failed']
    return out


def check_frozen(plan):
    for p, fingerprint in plan['fingerprints'].items():
        assert sha(ROOT/p) == fingerprint
    for p, fingerprint in plan['private_input_fingerprints'].items():
        assert sha(OUT/p) == fingerprint


def run():
    global STAGE
    start = time.monotonic()
    assert not REPORT.exists() and not (OUT/'run_started.json').exists()
    plan = read('plan.json')
    check_frozen(plan)
    libraries()
    dump('run_started.json', dict(started=True, script_sha=sha(Path(__file__))))
    f, c, refs = read('folds.json'), read('cohorts.json'), read('references.json')
    rows, y, original, cache = load_data()
    pooltext = preprocess([r['text'] for r in rows], plan['mask_version'])
    publictext, publicy = c['public_text'], np.array(c['public_y'])
    records, pred = [], {}
    v1 = fit_one('V1',publictext,publicy,np.ones(len(publicy)),pooltext+c['val_text'],dict(variant='V1'),records)
    pred['V1'] = np.tile(v1[:985],(3,1)).tolist()
    validation = dict(V1=metric(np.array(c['val_y']),rounded(v1[985:]),thresholds(plan,'V1')))
    from shield.messages.text_head import load_baseline
    tm = load_baseline()
    v0val = tm.clf.predict_proba(tm.vec.transform(c['val_text']))[:,1]
    validation['V0'] = metric(np.array(c['val_y']),rounded(v0val),thresholds(plan,'V0'))
    dump('initial_validation.json', validation)
    for h in CAND:
        pred[h] = np.full((3,985),np.nan)
    public_order_sha = hashlib.sha256(json.dumps([c['public_ids'],publictext]).encode()).hexdigest()
    for si, assignment in enumerate(f['assignments']):
        a = np.array(assignment)
        for k in range(5):
            tr, te = np.flatnonzero(a!=k), np.flatnonzero(a==k)
            assert set(np.array(f['merged'])[tr]).isdisjoint(np.array(f['merged'])[te])
            for h in CAND:
                include = h != 'V3'
                texts = (publictext if include else [])+[pooltext[i] for i in tr]
                yy = np.r_[publicy if include else np.array([],dtype=int),y[tr]]
                weights = sample_weights(len(publicy) if include else 0,len(tr),h)
                metadata = dict(variant=h, seed=SEEDS[si], fold=k, pool_train=len(tr), pool_test=len(te),
                                heldout_scam=int(y[te].sum()), train_groups=len(set(np.array(f['merged'])[tr])),
                                heldout_groups=len(set(np.array(f['merged'])[te])),
                                public_rows=len(publicy) if include else 0,
                                public_order_sha=public_order_sha if include else None,
                                small_scam_denominator=bool(y[te].sum()<20))
                name = h+'_'+str(SEEDS[si])+'_'+str(k)
                values = fit_one(name,texts,yy,weights,[pooltext[i] for i in te],metadata,records)
                pred[h][si,te] = values
                dump(name+'_predictions.json',dict(rows=te.tolist(),scores=[float(v) if np.isfinite(v) else None for v in values]))
    pred = {h:np.array(v).tolist() for h,v in pred.items()}
    # NaN-free private serialization; absence remains absence.
    pred = {h:[[float(v) if np.isfinite(v) else None for v in row] for row in a] for h,a in pred.items()}
    dump('predictions.json',pred,True)
    scores = matrices(plan,refs,pred)
    perseed, estimates, paired = paired_stats(plan,f,scores)
    complete = {h:bool(np.isfinite(scores[h]).all()) for h in CAND}
    selected = select(estimates,complete)
    regression = None
    if selected:
        STAGE = 'regression'
        pk, qk = c['regression_public_keep'], c['regression_pool_keep']
        rx, ry = [publictext[i] for i in pk], publicy[pk]
        usepublic = selected != 'V3'
        candx = (rx if usepublic else [])+[pooltext[i] for i in qk]
        candy = np.r_[ry if usepublic else np.array([],dtype=int), y[qk]]
        candval = fit_one('regression_candidate',candx,candy,sample_weights(len(ry) if usepublic else 0,len(qk),selected),c['val_text'],dict(variant=selected),records)
        controlval = fit_one('regression_control',rx,ry,np.ones(len(ry)),c['val_text'],dict(variant='V1'),records)
        regression = {h:metric(np.array(c['val_y']),rounded(s),thresholds(plan,'V0')) for h,s in [('candidate',candval),('V1',controlval),('V0',v0val)]}
        dump('regression_predictions.json',{h:[float(v) if np.isfinite(v) else None for v in s] for h,s in [('candidate',candval),('V1',controlval),('V0',v0val)]},True)
    coverage = {h:[dict(label=z, total=int((y==z).sum()), scored=int(np.isfinite(a[:,y==z]).all(axis=0).sum()),
                        missing=int((~np.isfinite(a[:,y==z]).all(axis=0)).sum())) for z in (0,1)] for h,a in scores.items()}
    groups = {h:[dict(false_alarm_groups=len(set(np.array(f['merged'])[(y==0)&(s>=thresholds(plan,h)[0])])),
                         missed_scam_groups=len(set(np.array(f['merged'])[(y==1)&np.isfinite(s)&(s<thresholds(plan,h)[0])]))) for s in a] for h,a in scores.items()}
    result = dict(perseed=perseed, estimates=estimates, paired=paired, coverage=coverage, error_groups=groups,
                  complete=complete, selected=selected, regression=regression, initial_validation=validation,
                  criteria=criteria(estimates,paired,complete,selected,regression), records=records,
                  public_order_sha=public_order_sha, seconds=time.monotonic()-start,
                  completed=all(complete.values()) and all(r['status']=='ok' for r in records))
    dump('aggregates.json',result,True)
    check_frozen(plan)
    write_report(plan,result)
    manifest = dict(files={p.name:sha(p) for p in OUT.iterdir() if p.is_file()}, report_sha256=sha(REPORT))
    dump('manifest.json',manifest,True)
    progress('run',completed=int(result['completed']),seconds=result['seconds'])
    assert result['completed']


def difference(a,b):
    return None if a is None or b is None else a-b


def fmt(v):
    return 'NA' if v is None else str(v) if isinstance(v,(str,bool,int)) else f'{v:.6f}'


def table(lines, title, columns, rows):
    lines.extend(['',title,'',CAPTION,'','| '+' | '.join(columns)+' |',
                  '| '+' | '.join(['---']*len(columns))+' |'])
    lines.extend('| '+' | '.join(fmt(v) for v in row)+' |' for row in rows)


def write_report(p,r):
    lines = ['# Baseline retraining experiment v1','',CAPTION,'',
             'Offline development-pool experiment. Nothing ships. No threshold is selected or recommended.',
             'The hypothesis that insufficient genuine Indian SMS caused false alarms is not established.',
             '', 'The immutable private plan records source/input fingerprints, initial working-tree state, installed versions, effective parameters, folds and fixed cohorts.',
             'Frozen plan: seeds 20261106, 20261107, 20261108; five StratifiedGroupKFold folds each; 2,000 whole-merged-group bootstrap replicates, seed 20261109. Exactly 45 sequential candidate fits.',
             'Primary comparisons use Python-rounded three-decimal scores and thresholds. Rounding creates ties and may change fixed-point classifications. Raw candidate predictions remain private.',
             'AUROC/ROC paired differences use matched scored rows; missing scores are excluded, never zero or ordinary negatives. Recall-target FPR is linearly interpolated between adjacent attainable ROC points, with tied scores entering together; it need not be a deployable deterministic threshold.',
             'Each seed is evaluated using its pooled OOF predictions; the primary estimate averages the three seed metrics. Predictions are not concatenated or replaced with an averaged-score ensemble.',
             'Paired bootstrap uses identical merged-group multiplicities for all heads and seeds, recalculates ROC interpolation, and averages seed metrics inside each replicate. Percentile intervals condition on fitted folds and omit some retraining/model-selection uncertainty.',
             'Recipe: char_wb TF-IDF, ngram_range=(2,4), min_df=3, max_features=200000, sublinear_tf=True; LogisticRegression(max_iter=2000, class_weight="balanced"). All remaining parameters equal installed constructor defaults and shipped estimator parameters, checked before fitting.',
             'Identical model_text(mask_pii=True, shipped mask version) is used at training and inference. Scores are uncalibrated logistic-regression outputs; no calibration or threshold refit was performed.',
             'V2 classifier sample weights multiply inverse-frequency balanced class weights computed on the combined training labels. TF-IDF sees each row once, including w3; no row replication or weighted document-frequency adjustment.',
             'Short normalized nonempty texts match only identical short strings; empty normalized strings never connect by similarity. Original groups are always retained. Complete pair checks merge groups transitively; public neighbors use a complete inverted index and exact Jaccard verification with safe size pruning.',
             'Public train/validation rows are selected by split_map membership before text preprocessing. Public test text is not analysed. One globally filtered, ordered public cohort is used by V1 and every V2 pool-CV fit.',
             'Optional unfiltered-public V1 diagnostic omitted as pre-specified. Optional router measurements omitted: report.to_report calls config.model_versions, which fingerprints the default MuRIL weight artifact. That artifact is outside the permitted local inputs and the read allowlist denies it. App settings were not changed to bypass this boundary. No partial router measurement substitutes for text metrics.',
             'MuRIL is the frozen cached reference, never reloaded or rescored. Metadata/position alignment cannot prove unchanged text; no trusted prior text fingerprint is available. V0 cached score agreement checks current baseline consistency only.',
             'V0 remains the splits-v1 fit; V1 is a current-public-only control, not a historical reproduction. Without the splits-v1 snapshot, overlap with current validation cannot be checked; V0 validation performance may be optimistic. This does not excuse any metric.']
    table(lines,'Recipe and verification',['item','value'],[
        ['mask version',p['mask_version']],['Suspicious threshold',p['implemented_thresholds'][0]],
        ['Likely threshold',p['implemented_thresholds'][1]],['cache baseline mismatches',p['cache_mismatches']],
        ['pool rows',sum(p['labels'])],['genuine',p['labels'][0]],['scam',p['labels'][1]],
        *[[k,v] for k,v in p['versions'].items()]])
    table(lines,'Effective installed estimator parameters',['estimator.parameter','value'],[[est+'.'+k,json.dumps(v)] for est,d in p['recipe'].items() for k,v in d.items()])
    table(lines,'Grouping statistics',['view','groups','min','median','max','mixed','scam-bearing','largest share'],
          [[k,d['groups'],d['min_size'],d['median_size'],d['max_size'],d['mixed'],d['scam_groups'],d['largest_share']] for k,d in [('original',p['original']),('merged',p['merged'])]])
    table(lines,'Held-out rows with a training near-duplicate',['seed','original groups','merged groups'],[[s,*v] for s,v in zip(SEEDS,p['leakage'])])
    table(lines,'Public exclusions and overlaps',['measure','rows'],list(p['public'].items()))
    table(lines,'Score coverage per head (same across seeds)',['head','label','total','scored','missing'],[[h,d['label'],d['total'],d['scored'],d['missing']] for h in HEADS for d in r['coverage'][h]])
    table(lines,'Per-seed text metrics',['head','seed',*METRICS],[[h,s,*[m[k] for k in METRICS]] for h in HEADS for s,m in zip(SEEDS,r['perseed'][h])])
    table(lines,'Mean text metrics, seed range and paired-group bootstrap intervals',['head','metric','mean','seed min','seed max','95% low','95% high','valid'],[[h,k,d['mean'],d['minimum'],d['maximum'],*d['interval'],d['valid']] for h in HEADS for k,d in r['estimates'][h].items()])
    table(lines,'Paired differences (candidate minus reference); matched scored rows',['candidate','reference','metric','difference','95% low','95% high','valid','matched rows'],[[d['candidate'],d['reference'],d['metric'],d['difference'],*d['interval'],d['valid'],d['matched_rows']] for d in r['paired']])
    table(lines,'Error-contributing merged groups',['head','seed','false alarms','missed scams'],[[h,s,d['false_alarm_groups'],d['missed_scam_groups']] for h in HEADS for s,d in zip(SEEDS,r['error_groups'][h])])
    table(lines,'V1 versus V0 on public validation',['head','F1','recall','FPR'],[[h,*[r['initial_validation'][h][k] for k in ['F1','recall','FPR']]] for h in ['V0','V1']])
    delta = difference(r['initial_validation']['V1']['F1'],r['initial_validation']['V0']['F1'])
    lines += ['',f'Public-validation V1 minus V0 F1: {fmt(delta)}. '+('recipe or split difference, interpret with caution' if delta is not None and abs(delta)>.05 else 'The 0.05 caution boundary was not exceeded.' if delta is not None else 'Incomplete V1 validation evaluation.'),
              '',f'Selected diagnostic candidate: {r["selected"]}. Selection uses lowest mean OOF interpolated FPR90; ties within 1e-6 follow V2-w1, V2-w3, V3. Incomplete candidates are ineligible. Selection does not authorize shipping.']
    if r['regression']:
        table(lines,'Dedicated clean public-validation regression refits',['model','F1','recall','FPR','F1 minus V0','recall minus V0','scored'],[[h,d['F1'],d['recall'],d['FPR'],difference(d['F1'],r['regression']['V0']['F1']),difference(d['recall'],r['regression']['V0']['recall']),sum(d[k] for k in ['TP','FP','TN','FN'])] for h,d in r['regression'].items()])
    table(lines,'Pre-registered criteria',['candidate','(1) FPR90 vs both controls','(2) recall >=0.85','(3) validation F1 within 0.03','earns separate switch decision'],[[h,*v,'yes' if v==['passed']*3 else 'no'] for h,v in r['criteria'].items()])
    table(lines,'Fit audit (small held-out scam denominators flagged below 20)',['variant','seed','fold','train rows','train scam','public rows','pool train','held out','held scam','train groups','held groups','small scam denominator','vocabulary size','iterations','converged','status','seconds'],[[d.get(k) for k in ['variant','seed','fold','train_rows','train_scam','public_rows','pool_train','pool_test','heldout_scam','train_groups','heldout_groups','small_scam_denominator','vocabulary_size','iterations','converged','status','seconds']] for d in r['records']])
    lines += ['',f'Total run seconds: {r["seconds"]:.3f}. Completed evaluation: {r["completed"]}. Preflight attempts were not timed; this runtime excludes them.',
              'Regression exclusions are separate from CV: both regression fits share the validation-clean public cohort; the candidate also excludes all validation-neighbor pool rows. V3 necessarily uses only that filtered pool cohort.',
              'Limitations: one annotator, selective pool sampling and limited scam groups; grouping is a heuristic, not proof of independence. Public-training filtering changes the training population. Repeated CV reuses rows; bootstrap conditions on these fitted folds. Selection optimism and multiple comparisons make nominal intervals exploratory evidence, not a clean final-test result.',
              'No clean new final-test result exists and the real test was not rerun. min_df=3 was used but does not anonymize a vocabulary. Vocabulary and coefficients derived from family SMS remain private; any future shipping requires a separate privacy review.',
              'Checks: synthetic self-test and preflight exited 0 before fitting. --verify independently checks frozen fingerprints, manifest, OOF coverage and fold isolation, public-cohort identity, saved metric arithmetic, bootstrap reproduction and criteria; its exit status is reported separately. Broad pytest and historical workflows were not run.',
              'Deviations: six unsuccessful preflight attempts preceded success (one PermissionError, one CSV Error reported as Exception, three KeyboardInterrupt interruptions, one AssertionError). Preflight startup first blocked an absent parent-directory creation (PermissionError), then the CSV default field limit (reported as Exception; reproduced with invented data as Error). Both stopped before fitting or plan/artifact writes. A third preflight was interrupted during slow exact public checks (KeyboardInterrupt). Only empty self-created directories were removed; no existing artifacts were overwritten. Exact prefix pruning and string interning were added and verified against exhaustive invented comparisons before retry. That attempt was also interrupted during public checks, before plan/artifact writes; exact bitset intersections were then verified on invented data and used for the next preflight. That attempt was interrupted before output writes; exact candidate-row bitmasks were then added and equivalence-tested before the final preflight. A subsequent preflight completed duplicate checks but failed before output writes because a callable NumPy dtype descriptor was incorrectly rejected by the safe-parameter serialization assertion; the already-validated dtype was then encoded as float64. System python3 was used for source-text edits and an invented CSV-limit probe; all experiment interfaces and computations used .venv. Initial synthetic protected-path denial tests resolved path metadata before rejecting access; the guard was corrected to reject lexical protected paths before resolution. No protected file contents or directory entries were read. An expanded invented-data report test caught an incorrect caption-counter assertion; separator lines are now counted once each. A process-status monitoring command was denied by the environment. No scientific-plan changes. Optional router measurement omitted for the resource-scope reason above. All source/model/data input fingerprints are checked against the preflight state.',
              'Only this script, this report and ignored private experiment artifacts are added. Features, tokens, vocabulary and coefficients were never displayed. Real-test files, shipped models, configuration and the default head remain unchanged.',
              'Nothing committed, nothing pushed.']
    with REPORT.open('x') as stream:
        stream.write('\n'.join(lines)+'\n')


def verify():
    global STAGE
    STAGE = 'verify'
    libraries()
    p,r,f,c,refs,pred = [read(n) for n in ['plan.json','aggregates.json','folds.json','cohorts.json','references.json','predictions.json']]
    check_frozen(p)
    assert sha(Path(__file__)) == read('run_started.json')['script_sha']
    assert sha(REPORT) == read('manifest.json')['report_sha256']
    for n,h in read('manifest.json')['files'].items():
        assert sha(OUT/n) == h
    assert r['completed'] and len(r['records']) == 48
    scores = matrices(p,refs,pred)
    assert all(np.isfinite(scores[h]).all() for h in ['V0','V1',*CAND])
    assert all(len(a)==985 for a in f['assignments'])
    for assignment in f['assignments']:
        a,g = np.array(assignment),np.array(f['merged'])
        for k in range(5):
            assert set(g[a==k]).isdisjoint(g[a!=k])
        assert all(a[i]==a[j] for i,j in f['pairs'])
    expectedsha = hashlib.sha256(json.dumps([c['public_ids'],c['public_text']]).encode()).hexdigest()
    for rec in r['records']:
        if rec.get('seed') and rec['variant']!='V3':
            assert rec['public_order_sha']==expectedsha and rec['public_rows']==len(c['public_ids'])
    for h in CAND:
        for si,seed in enumerate(SEEDS):
            covered=[]
            for k in range(5):
                d=read(h+'_'+str(seed)+'_'+str(k)+'_predictions.json')
                assert d['rows']==np.flatnonzero(np.array(f['assignments'][si])==k).tolist()
                assert d['scores']==[pred[h][si][i] for i in d['rows']]
                covered+=d['rows']
            assert sorted(covered)==list(range(985))
    ps,es,paired = paired_stats(p,f,scores)
    assert ps==r['perseed'] and es==r['estimates'] and paired==r['paired']
    assert select(es,r['complete'])==r['selected']
    assert criteria(es,paired,r['complete'],r['selected'],r['regression'])==r['criteria']
    y=np.array(f['y'])
    for h,a in scores.items():
        for d in r['coverage'][h]:
            assert d['scored']==int(np.isfinite(a[:,y==d['label']]).all(axis=0).sum())
    rp=read('regression_predictions.json')
    for h,s in rp.items():
        assert metric(np.array(c['val_y']),rounded(np.array(s,dtype=float)),thresholds(p,'V0'))==r['regression'][h]
    text=REPORT.read_text()
    assert sum(line.startswith('| ---') for line in text.splitlines())==text.count(CAPTION)-1
    assert 'Nothing committed, nothing pushed.' in text
    progress('verify',completed=1)


def self_test():
    libraries()
    assert not similar(shingles(''),shingles(''))
    assert similar(shingles('ab'),shingles('ab')) and not similar(shingles('ab'),shingles('ac'))
    sh=[frozenset('abcdefghij'),frozenset('abcdefghijklm'),frozenset('defghijklm')]
    g,pairs=merge_groups(np.arange(3),sh)
    assert len(set(g))==1 and [0,2] not in pairs
    assert neighbor_rows(sh[:1],sh[1:])=={0}
    rng = np.random.default_rng(17)
    invented = [frozenset(str(j) for j in range(18) if rng.random()<.65) for _ in range(80)]
    for nq in [1, 19, 40]:
        queries, targets = invented[:nq], invented[nq:]
        assert neighbor_rows(queries, targets) == {i for i,a in enumerate(queries) if any(similar(a,b) for b in targets)}
    assert neighbor_rows([shingles('tiny')],[shingles('tiny')])=={0}
    assert sample_weights(2,3,'V2-w3').tolist()==[1,1,3,3,3]
    assert sample_weights(0,2,'V3').tolist()==[1,1]
    m=metric(np.array([0,1]),np.array([.5,.5]),[.4,.6])
    assert m['AUROC']==.5 and m['FPR90']==.9 and m['FPR95']==.95
    assert metric(np.array([0,1]),np.array([np.nan,.6]),[.4,.5])['FPR'] is None
    assert metric(np.array([0,0]),np.array([.2,.6]),[.4,.5])['recall'] is None
    yy=np.tile([0,1],15); gg=np.arange(30)
    for a in folds(yy,gg):
        assert sorted(set(a))==list(range(5))
    rng=np.random.default_rng(20261109)
    w=np.bincount(rng.integers(3,size=3),minlength=3)[np.array([0,0,1,2])]
    assert w[0]==w[1]
    es={h:{'FPR90':{'mean':.1},'recall':{'mean':.85}} for h in CAND}
    comp={h:True for h in CAND}
    assert select(es,comp)=='V2-w1'
    pp=[dict(candidate=h,reference=rr,metric='FPR90',difference=-.15,interval=[-.2,-.01]) for h in CAND for rr in ['V0','V1']]
    cr=criteria(es,pp,comp,'V2-w1',{'candidate':{'F1':.53},'V0':{'F1':.5}})
    assert cr['V2-w1']==['passed','passed','passed'] and cr['V3'][2]=='not evaluated'
    assert all(v in LEVELS for v in ['suspicious','cant_judge'])
    try:
        progress('self_test',error='invented private text')
    except AssertionError:
        pass
    else:
        raise AssertionError()
    fakeplan = dict(bootstrap_seed=20261109, replicates=20,
                    implemented_thresholds=[.4,.7], muril_thresholds=[.4,.7])
    fakefold = dict(y=[0,0,1,1], merged=[0,0,1,2])
    fake_scores = {h:np.array([[.1,.6,.7,.9],[.2,.5,.8,.9],[.1,.4,.7,.8]]) for h in HEADS}
    ps, es, pd = paired_stats(fakeplan, fakefold, fake_scores)
    assert all(d['difference']==0 and d['interval']==[0.,0.] and 0<d['valid']<=20 for d in pd)
    assert all(ps[h]==ps['V0'] for h in HEADS)
    # Report rendering and its caption arithmetic use invented aggregates only.
    class Capture:
        text = ''
        def open(self, *args, **kwargs):
            return self
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def write(self, text):
            self.text += text
    fakep = dict(mask_version='v2', implemented_thresholds=[.4,.7], cache_mismatches=0,
                 labels=[2,2], versions={'synthetic':'invented'}, recipe={'classifier':{'max_iter':2000}},
                 original=group_stats(np.array(fakefold['y']),np.array(fakefold['merged'])),
                 merged=group_stats(np.array(fakefold['y']),np.array(fakefold['merged'])),
                 leakage=[[0,0]]*3, public={'public_train_after':4})
    fakem = metric(np.array(fakefold['y']),fake_scores['V0'][0],[.4,.7])
    faker = dict(perseed=ps, estimates=es, paired=pd,
                 coverage={h:[dict(label=z,total=2,scored=2,missing=0) for z in (0,1)] for h in HEADS},
                 error_groups={h:[dict(false_alarm_groups=1,missed_scam_groups=0)]*3 for h in HEADS},
                 initial_validation={'V0':fakem,'V1':fakem},selected='V2-w1',
                 regression={'candidate':fakem,'V1':fakem,'V0':fakem},
                 criteria={h:['failed','passed','not evaluated'] for h in CAND},
                 records=[],seconds=0.,completed=True)
    global REPORT
    actual_report, capture = REPORT, Capture()
    try:
        REPORT = capture
        write_report(fakep,faker)
    finally:
        REPORT = actual_report
    assert sum(line.startswith('| ---') for line in capture.text.splitlines())==capture.text.count(CAPTION)-1
    # Exercise actual audit denial, without accessing any real protected path.
    for action in [lambda: open(ROOT/'data/real/never_opened'),
                   lambda: open(ROOT/'models/never_written','x'),
                   lambda: __import__('baseline')]:
        try:
            action()
        except PermissionError:
            pass
        else:
            raise AssertionError()
    progress('self_test',completed=1)


def main():
    global STAGE
    assert Path.cwd()==ROOT
    mode=sys.argv[1:]
    assert mode in [['--self-test'],['--preflight'],['--run'],['--verify']]
    ignore_check()
    initial = git('status','--porcelain=v1','--untracked-files=no').stdout.decode()
    guard()
    try:
        STAGE=mode[0][2:].replace('-','_')
        if mode==['--self-test']:
            self_test()
        elif mode==['--preflight']:
            preflight(initial)
        elif mode==['--run']:
            run()
        else:
            verify()
        return 0
    except BaseException as e:
        progress(STAGE if STAGE in {'startup','self_test','preflight','cache','recipe','grouping','public','fit','bootstrap','regression','verify','run','report'} else 'startup',
                 error=type(e).__name__ if type(e).__name__ in ERRORS else 'Exception')
        return 1


if __name__=='__main__':
    try:
        code = main()
    except BaseException as exc:
        name = type(exc).__name__
        os.write(TERMINAL if TERMINAL is not None else 1,
                 (json.dumps({'stage':'startup','error':name if name in ERRORS else 'Exception'})+'\n').encode())
        code = 1
    sys.exit(code)
