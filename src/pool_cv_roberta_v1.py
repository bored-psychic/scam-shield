"""Report-only experiment: RoBERTa on the real phone pool, three arms, out-of-fold.

Pre-registration: reports/pool_cv_roberta_v1_prereg.md (committed before the pool was opened). Nothing here ships.
  A0  the shipped RoBERTa, unchanged, shipped Suspicious cut-off
  A1  the same weights and scores, Suspicious cut-off re-chosen on the pool training folds
  A2  the shipped RoBERTa fine-tuned per fold on pool training rows + an equal-sized random public TRAIN sample,
      cut-off chosen on an inner validation split of the training folds

Run once:  .venv/bin/python src/pool_cv_roberta_v1.py --run      (resumable by fold; never refits a scored fold)
Rows, scores and group ids stay in the git-ignored private folder OUT; the report holds numbers only.
No network, no fold model is written to disk. The pipeline (run_experiment, analyse, render) takes plain arrays so the
tests drive it with invented rows.
"""
import argparse
import csv
import gc
import hashlib
import json
import math
import os
import random
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false")

import numpy as np

ROOT = Path(__file__).absolute().parents[1]
sys.path[:0] = [str(ROOT / "src")]

OUT = ROOT / "data/collected/phones/experiments/pool_cv_roberta_v1"
POOL = ROOT / "data/collected/phones/pool.csv"
POOL_SHA = "6738b16b5c5220dc24ee36a085a61e40cd38b7fbf26fecdb87e59770c3425ff9"
FROZEN_FOLDS = ROOT / "data/collected/phones/experiments/baseline_retrain_v1/folds.json"
FROZEN_FOLDS_SHA = "eadb01e4571f0c05aeb7fe0f2da0d93fbd1b80e2be8659dfe4330329016f982e"
BUNDLE = ROOT / "models/finetune/roberta_len128_b64_20261117T121457883495Z"
PUBLIC = ROOT / "data/kaggle_upload/relabel_v1/messages.csv"
PUBLIC_SHA = "d013e93cfc8058c36cf4e6617aa2e1a77b2dadd95c2b4e56b5275426711b5f07"
SPLIT_MAP = ROOT / "data/final/split_map.csv"
SPLIT_SHA = "8263df1c304de7154290f57f648387ddc396cab303630753aa40200619bd4e6c"
PREREG = "reports/pool_cv_roberta_v1_prereg.md"
PREREG_COMMIT = "e41bc20"
SELF = ["src/pool_cv_roberta_v1.py", "tests/test_pool_cv_roberta_v1.py"]
REPORT = ROOT / "reports/pool_cv_roberta_v1.md"

TEMPERATURE = 1.5221619148695178          # shipped calibration T (shield_meta.json)
SHIPPED_CUT = 0.4162737537764253          # shipped calibrated Suspicious cut-off
FOLD_SEED = 20261106
BOOT_SEED = 20261110
REPS = 2000
N_FOLDS = 5
BAND = dict(recall=(0.39, 0.15), fa=(0.13, 0.06))   # harness-error check only (prereg section 8)
RECIPE = dict(lr=1e-5, epochs=2, batch=16, max_len=128, seed=42, warmup=0.06, weight_decay=0.01, clip=1.0)
METRICS = ("AUROC", "R10", "R5", "recall", "FA", "F1")
ARMS = ("A0", "A1", "A2")


class CheckError(Exception):
    """A pre-registered assertion failed. The message never holds message text."""


def require(cond, why="check failed"):
    if not cond:
        raise CheckError(why)


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ------------------------------------------------------------------ cut-off rule (the app's Suspicious rule)
def cutoff_rule(y, s):
    """finetune.thresholds, re-implemented: quantile grid (197 points, 1%..99%); likely = F1-max; uncapped = highest point with
    scam recall >= 0.95 (lowest point if none); Suspicious = min(uncapped, likely). Receives training-side arrays only."""
    y, s = np.asarray(y), np.asarray(s, dtype=float)
    grid = np.unique(np.quantile(s, np.linspace(0.01, 0.99, 197)))
    f1, rec = [], []
    for t in grid:
        p = s >= t
        tp, fp, fn = (p & (y == 1)).sum(), (p & (y == 0)).sum(), (~p & (y == 1)).sum()
        f1.append(float(2 * tp / (2 * tp + fp + fn)) if 2 * tp + fp + fn else 0.0)
        rec.append(float(tp / (tp + fn)) if tp + fn else 0.0)
    likely = float(grid[int(np.argmax(f1))])
    ok = [t for t, r in zip(grid, rec) if r >= 0.95]
    uncapped = float(max(ok)) if ok else float(grid[0])
    return dict(suspicious=min(uncapped, likely), likely=likely, uncapped=uncapped, fallback=not ok)


# ------------------------------------------------------------------ metrics (Run A's conventions, weighted)
class Ranker:
    """Fixed scores; ROC pieces recomputed for any non-negative row weights. Tied scores enter together."""

    def __init__(self, y, s):
        self.y = np.asarray(y)
        s = np.asarray(s, dtype=float)
        self.order = np.argsort(-s, kind="stable")
        st = s[self.order]
        self.ends = np.r_[np.flatnonzero(np.diff(st)) + 1, len(st)]
        self.ys = self.y[self.order]

    def curve(self, w):
        ws = np.asarray(w, dtype=float)[self.order]
        pos, neg = ws * (self.ys == 1), ws * (self.ys == 0)
        P, N = pos.sum(), neg.sum()
        if P <= 0 or N <= 0:
            return None
        tpr = np.r_[0.0, np.cumsum(pos)[self.ends - 1] / P]
        fpr = np.r_[0.0, np.cumsum(neg)[self.ends - 1] / N]
        return tpr, fpr


def auroc(tpr, fpr):
    return float(np.sum(np.diff(fpr) * (tpr[1:] + tpr[:-1]) / 2))


def recall_at_fpr(tpr, fpr, target):
    """Highest recall reachable at false-alarm rate <= target; linear interpolation between ROC vertices."""
    i = int(np.searchsorted(fpr, target, side="right"))      # first vertex with fpr > target
    if i >= len(fpr):
        return float(tpr[-1])
    j = i - 1                                                 # fpr[j] <= target; tpr is non-decreasing so tpr[j] is the best of ties
    return float(tpr[j] + (target - fpr[j]) * (tpr[i] - tpr[j]) / (fpr[i] - fpr[j]))


def counts(y, flags, w):
    y, flags, w = np.asarray(y), np.asarray(flags, dtype=bool), np.asarray(w, dtype=float)
    return [float(w[m].sum()) for m in ((y == 1) & flags, (y == 0) & flags, (y == 0) & ~flags, (y == 1) & ~flags)]


def arm_stats(ranker, y, flags, w):
    out = dict.fromkeys(METRICS)
    c = ranker.curve(w)
    if c is not None:
        tpr, fpr = c
        out.update(AUROC=auroc(tpr, fpr), R10=recall_at_fpr(tpr, fpr, 0.10), R5=recall_at_fpr(tpr, fpr, 0.05))
    tp, fp, tn, fn = counts(y, flags, w)
    div = lambda a, b: float(a / b) if b > 0 else None
    out.update(recall=div(tp, tp + fn), FA=div(fp, fp + tn), F1=div(2 * tp, 2 * tp + fp + fn))
    return out


def group_weights(groups, rng):
    unique, inverse = np.unique(groups, return_inverse=True)
    return np.bincount(rng.integers(len(unique), size=len(unique)), minlength=len(unique))[inverse].astype(float)


def interval(values):
    return dict(ci=np.percentile(values, [2.5, 97.5]).tolist() if values else [None, None], valid=len(values))


def bootstrap(y, groups, scores, flags, reps=REPS, seed=BOOT_SEED):
    """Paired whole-group bootstrap on the pooled out-of-fold predictions. Models and cut-offs are not refitted in a draw."""
    y = np.asarray(y)
    rankers = {a: Ranker(y, scores[a]) for a in ARMS}
    point = {a: arm_stats(rankers[a], y, flags[a], np.ones(len(y))) for a in ARMS}
    draws = {a: {m: [] for m in METRICS} for a in ARMS}
    diffs = {a: {m: [] for m in METRICS} for a in ("A1", "A2")}
    rng = np.random.default_rng(seed)
    for _ in range(reps):
        w = group_weights(groups, rng)
        st = {a: arm_stats(rankers[a], y, flags[a], w) for a in ARMS}
        for a in ARMS:
            for m in METRICS:
                if st[a][m] is not None:
                    draws[a][m].append(st[a][m])
        for a in diffs:
            for m in METRICS:
                if st[a][m] is not None and st["A0"][m] is not None:
                    diffs[a][m].append(st[a][m] - st["A0"][m])
    return dict(
        point=point,
        arm_ci={a: {m: interval(draws[a][m]) for m in METRICS} for a in ARMS},
        diff={a: {m: dict(value=(point[a][m] - point["A0"][m]) if point[a][m] is not None and point["A0"][m] is not None else None,
                          **interval(diffs[a][m])) for m in METRICS} for a in diffs},
        reps=reps, seed=seed)


# ------------------------------------------------------------------ groups and folds (Run A's merge rule)
def shingles(text):
    from neardup import normalise
    t = normalise(text)
    return frozenset(t[i:i + 5] for i in range(len(t) - 4)) if len(t) >= 5 else frozenset({t}) if t else frozenset()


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
    for i, a in enumerate(sh):
        for j in range(i):
            b = sh[j]
            if a and b and min(len(a), len(b)) >= .70 * max(len(a), len(b)):
                inter = len(a & b)
                if 10 * inter >= 7 * (len(a) + len(b) - inter):
                    pairs.append([j, i])
                    union(i, j)
    ids = {}
    return [ids.setdefault(root(i), len(ids)) for i in range(len(g))], pairs


def sgkf_assignment(y, groups, seed=FOLD_SEED):
    from sklearn.model_selection import StratifiedGroupKFold
    a = np.full(len(y), -1)
    for k, (tr, te) in enumerate(StratifiedGroupKFold(N_FOLDS, shuffle=True, random_state=seed).split(y, y, groups)):
        a[te] = k
    require((a >= 0).all(), "fold assignment incomplete")
    return a


def check_fold_integrity(y, groups, assign):
    """Prereg section 3: no merged group in both parts; both classes in both parts."""
    for k in range(N_FOLDS):
        tr, te = assign != k, assign == k
        require(set(groups[tr]).isdisjoint(groups[te]), "a group straddles train and held-out")
        require(len(np.unique(y[tr])) == 2 and len(np.unique(y[te])) == 2, "a fold part lacks a class")


def inner_split(tr_idx, y, groups, k):
    """Prereg section 3: first held-out quarter of StratifiedGroupKFold(4, seed 20261106 + k) inside the training part."""
    from sklearn.model_selection import StratifiedGroupKFold
    fit_rel, val_rel = next(iter(StratifiedGroupKFold(4, shuffle=True, random_state=FOLD_SEED + k)
                                 .split(tr_idx, y[tr_idx], groups[tr_idx])))
    fit, val = tr_idx[fit_rel], tr_idx[val_rel]
    require(set(groups[fit]).isdisjoint(groups[val]), "inner split shares a group")
    require(len(np.unique(y[val])) == 2 and len(np.unique(y[fit])) == 2, "inner split lacks a class")
    return fit, val


def sample_public(public_idx, n, k):
    """Uniform, without replacement, rng seed 42 + k (prereg section 5)."""
    require(n <= len(public_idx), "public sample larger than the public train set")
    return np.sort(np.random.default_rng(42 + k).choice(public_idx, size=n, replace=False))


# ------------------------------------------------------------------ model scoring and fine-tuning
def calibrated(diff):
    x = np.asarray(diff, dtype=np.float64) / TEMPERATURE
    return 0.5 * (1.0 + np.tanh(x / 2.0))


def load_model(path=None):
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    path = (path or BUNDLE) / "model"
    tok = AutoTokenizer.from_pretrained(path, local_files_only=True, trust_remote_code=False)
    model = AutoModelForSequenceClassification.from_pretrained(path, local_files_only=True, trust_remote_code=False,
                                                               dtype=torch.float32)
    return model, tok


def score_texts(model, tok, texts, device="cpu", batch=32):
    """sigmoid((logit_scam - logit_benign) / T), fp32 forward, eval mode, max 128 tokens, dynamic padding."""
    import torch
    model = model.to(device).eval()
    out = []
    with torch.inference_mode():
        for i in range(0, len(texts), batch):
            enc = tok(list(texts[i:i + batch]), truncation=True, max_length=RECIPE["max_len"], padding=True,
                      return_tensors="pt").to(device)
            lg = model(**enc).logits.float()
            out.append((lg[:, 1] - lg[:, 0]).cpu().numpy().astype(np.float64))
    return calibrated(np.concatenate(out)) if out else np.zeros(0)


def finetune(texts, labels, device):
    """Prereg section 5: shipped weights, class-weighted CE (n / (2 n_c)), AdamW lr 1e-5 wd 0.01, 2 epochs, batch 16, 6% warmup
    + linear decay, clip 1.0, seed 42, fp32, final-epoch weights. Returns (model on CPU, eval mode, tokenizer)."""
    import torch
    from transformers import get_linear_schedule_with_warmup
    r = RECIPE
    random.seed(r["seed"]); np.random.seed(r["seed"]); torch.manual_seed(r["seed"])
    model, tok = load_model()
    model.to(device).train()
    y = np.asarray(labels)
    cnt = np.bincount(y, minlength=2)
    weights = len(y) / (2 * np.maximum(cnt, 1))
    loss_fn = torch.nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float, device=device))
    steps_per_epoch = math.ceil(len(y) / r["batch"])
    steps = r["epochs"] * steps_per_epoch
    opt = torch.optim.AdamW(model.parameters(), lr=r["lr"], weight_decay=r["weight_decay"])
    sched = get_linear_schedule_with_warmup(opt, int(r["warmup"] * steps), steps)
    gen = torch.Generator()
    gen.manual_seed(r["seed"])
    for _ in range(r["epochs"]):
        model.train()
        perm = torch.randperm(len(y), generator=gen).tolist()
        for i in range(0, len(perm), r["batch"]):
            idx = perm[i:i + r["batch"]]
            enc = tok([texts[j] for j in idx], truncation=True, max_length=r["max_len"], padding=True, return_tensors="pt").to(device)
            lab = torch.tensor([int(y[j]) for j in idx], dtype=torch.long, device=device)
            loss = loss_fn(model(**enc).logits.float(), lab)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), r["clip"])
            opt.step()
            sched.step()
    model = model.to("cpu").eval()
    del opt, sched
    gc.collect()
    if device == "mps":
        torch.mps.empty_cache()
    return model, tok


# ------------------------------------------------------------------ private artefacts
def dump(out, name, value):
    p = out / name
    with p.open("x", encoding="utf8") as f:
        json.dump(value, f, sort_keys=True, allow_nan=False)
    p.chmod(0o400)


def load_or(out, name, make):
    p = out / name
    if p.exists():
        return json.loads(p.read_text())
    value = make()
    dump(out, name, value)
    return value


# ------------------------------------------------------------------ the experiment (plain arrays in, numbers out)
def run_experiment(pool_texts, y, merged, assign, public_texts, public_labels, out, hooks, log=print):
    """pool_texts: model-ready strings. hooks: score(texts)->scores (A0 model), fit_score(fit_texts, fit_y, [score_texts...])
    -> [scores...] (A2: fine-tune, then score each list). Everything chosen on training-side data only."""
    y, merged, assign = np.asarray(y), np.asarray(merged), np.asarray(assign)
    check_fold_integrity(y, merged, assign)
    n = len(y)
    a0 = np.asarray(load_or(out, "a0_scores.json", lambda: hooks["score"](pool_texts).tolist()), dtype=float)
    require(a0.shape == (n,) and np.isfinite(a0).all() and ((a0 >= 0) & (a0 <= 1)).all(), "A0 scores invalid")
    a0_flags = a0 >= SHIPPED_CUT
    tp, fp, tn, fn = counts(y, a0_flags, np.ones(n))
    a0_recall, a0_fa = tp / (tp + fn), fp / (fp + tn)
    band = dict(recall=a0_recall, fa=a0_fa,
                ok=bool(abs(a0_recall - BAND["recall"][0]) <= BAND["recall"][1] and abs(a0_fa - BAND["fa"][0]) <= BAND["fa"][1]))
    log(f"A0 at the shipped cut-off: recall {a0_recall:.3f}, false alarms {a0_fa:.3f}; band check {'inside' if band['ok'] else 'OUTSIDE'}")
    if not band["ok"]:
        return dict(stopped="A0 outside the registered harness band", band=band)
    a1_cut, a1_flags = np.zeros(n), np.zeros(n, dtype=bool)
    a2_scores, a2_cut, a2_flags = np.zeros(n), np.zeros(n), np.zeros(n, dtype=bool)
    pub_idx = np.arange(len(public_texts))
    folds_info, seconds = [], 0.0
    for k in range(N_FOLDS):
        tr, te = np.flatnonzero(assign != k), np.flatnonzero(assign == k)
        require(set(merged[tr]).isdisjoint(merged[te]), "a group straddles train and held-out")
        cut1 = cutoff_rule(y[tr], a0[tr])                       # A1: training part only, A0 scores
        a1_cut[te] = cut1["suspicious"]
        a1_flags[te] = a0[te] >= cut1["suspicious"]

        def fold_work():
            fit, val = inner_split(tr, y, merged, k)
            pub = sample_public(pub_idx, len(fit), k)
            require(set(fit).isdisjoint(te) and set(val).isdisjoint(te), "held-out row in training")
            texts = [pool_texts[i] for i in fit] + [public_texts[i] for i in pub]
            labels = np.r_[y[fit], np.asarray(public_labels)[pub]].astype(int)
            t0 = time.time()
            s_val, s_te = hooks["fit_score"](texts, labels, [[pool_texts[i] for i in val], [pool_texts[i] for i in te]])
            c2 = cutoff_rule(y[val], s_val)                     # A2: inner validation rows only
            return dict(fold=k, held_out=te.tolist(), scores=np.asarray(s_te).tolist(), cutoff=c2["suspicious"],
                        cutoff_info=c2, n_fit=int(len(fit)), n_public=int(len(pub)), n_inner=int(len(val)),
                        inner_scam=int(y[val].sum()), fit_scam=int(y[fit].sum()), seconds=time.time() - t0)
        rec = load_or(out, f"a2_fold{k}.json", fold_work)
        require(rec["held_out"] == te.tolist(), "stored fold does not match")
        s_te = np.asarray(rec["scores"], dtype=float)
        a2_scores[te] = s_te
        a2_cut[te] = rec["cutoff"]
        a2_flags[te] = s_te >= rec["cutoff"]
        seconds += rec["seconds"]
        folds_info.append(dict(fold=k, n_held=int(len(te)), scam_held=int(y[te].sum()), n_train=int(len(tr)), scam_train=int(y[tr].sum()),
                               a1_cutoff=cut1["suspicious"], a1_fallback=cut1["fallback"], a2_cutoff=rec["cutoff"],
                               a2_fallback=rec["cutoff_info"]["fallback"], a2_n_fit=rec["n_fit"], a2_n_public=rec["n_public"],
                               a2_n_inner=rec["n_inner"], a2_inner_scam=rec["inner_scam"]))
        log(f"fold {k}: A1 cut-off {cut1['suspicious']:.4f}, A2 cut-off {rec['cutoff']:.4f}, {rec['seconds']:.0f}s")
    return analyse(y, merged, a0, a0_flags, a1_flags, a2_scores, a2_flags, folds_info, band, seconds)


def analyse(y, merged, a0, a0_flags, a1_flags, a2_scores, a2_flags, folds_info, band, seconds):
    scores = {"A0": a0, "A1": a0, "A2": a2_scores}            # A1 shares A0's ranking by construction
    flags = {"A0": a0_flags, "A1": a1_flags, "A2": a2_flags}
    res = bootstrap(y, merged, scores, flags)
    res["confusion"] = {a: dict(zip(("TP", "FP", "TN", "FN"), (int(v) for v in counts(y, flags[a], np.ones(len(y)))))) for a in ARMS}
    res.update(folds=folds_info, band=band, train_seconds=seconds, rows=int(len(y)), scam=int(np.sum(y)),
               groups=int(len(set(np.asarray(merged).tolist()))))
    res["verdict"] = verdict(res)
    return res


def verdict(res):
    d2 = res["diff"]["A2"]["R10"]["ci"][0]
    a2 = "helps" if d2 is not None and d2 > 0 else "not shown"
    f1 = res["diff"]["A1"]["F1"]["ci"][0]
    r1, r0 = res["point"]["A1"]["recall"], res["point"]["A0"]["recall"]
    cond_f1 = f1 is not None and f1 > 0
    cond_rec = r1 is not None and r0 is not None and r1 >= r0
    a1 = "helps" if cond_f1 and cond_rec else "not shown"
    return dict(A2=a2, A2_rule="lower bound of paired recall@10%FA (A2-A0) > 0", A1=a1,
                A1_rule="lower bound of paired F1 (A1-A0) > 0 AND A1 recall >= A0 recall", A1_f1_lower_bound_positive=cond_f1,
                A1_recall_not_below_A0=cond_rec)


# ------------------------------------------------------------------ report (numbers only)
def f(v, d=3):
    return "NA" if v is None else f"{v:.{d}f}"


def ci(c):
    return "[NA, NA]" if c[0] is None else f"[{c[0]:.3f}, {c[1]:.3f}]"


def render(res, meta):
    L = []
    w = L.append
    w("# Pool CV: RoBERTa cut-off re-choice and fine-tuning (report-only)\n")
    w("Pre-registration: `reports/pool_cv_roberta_v1_prereg.md` (commit `%s`, committed %s). Nothing here ships; the fresh-batch gate is still required. "
      "Numbers only: no message text, sender, single-message hash or group identifier appears below.\n" % (meta["prereg_commit"], meta["prereg_time"]))
    w("## Provenance\n")
    for k, v in meta["provenance"].items():
        w(f"- {k}: {v}")
    w("")
    if "stopped" in res:
        w("## Stopped\n")
        w(f"{res['stopped']}: A0 recall {f(res['band']['recall'])}, false alarms {f(res['band']['fa'])} against the registered band "
          f"recall {BAND['recall'][0]} +/- {BAND['recall'][1]}, false alarms {BAND['fa'][0]} +/- {BAND['fa'][1]}. No arm was interpreted.")
        return "\n".join(L) + "\n"
    w(f"Pool: {res['rows']} rows, {res['scam']} scam, {res['groups']} merged groups; 5 folds (seed {FOLD_SEED}); bootstrap {res['reps']} paired "
      f"whole-group draws, seed {res['seed']}, percentile 2.5/97.5. Score = sigmoid(logit difference / {TEMPERATURE}); text head only, not the router.\n")
    w("## A0 harness check\n")
    b = res["band"]
    w(f"A0 at the shipped cut-off {SHIPPED_CUT:.4f}: recall {f(b['recall'])}, false-alarm rate {f(b['fa'])}. Registered band (harness-error check only): "
      f"recall {BAND['recall'][0]} +/- {BAND['recall'][1]} ({abs(b['recall'] - BAND['recall'][0]):.3f} away), "
      f"false alarms {BAND['fa'][0]} +/- {BAND['fa'][1]} ({abs(b['fa'] - BAND['fa'][0]):.3f} away): {'inside' if b['ok'] else 'outside'}. "
      "The reference is the owner's quoted `real_test_v1` result, not an earlier pool measurement.\n")
    w("## Results by arm (pooled out-of-fold; 95% interval in brackets)\n")
    w("| Metric | A0 shipped | A1 cut-off re-chosen | A2 fine-tuned |")
    w("|---|---|---|---|")
    names = dict(AUROC="AUROC", R10="Recall at 10% false alarms", R5="Recall at 5% false alarms", recall="Recall at own cut-off",
                 FA="False-alarm rate at own cut-off", F1="F1 at own cut-off")
    for m in METRICS:
        w(f"| {names[m]} | " + " | ".join(f"{f(res['point'][a][m])} {ci(res['arm_ci'][a][m]['ci'])}" for a in ARMS) + " |")
    w("| TP / FP / TN / FN | " + " | ".join("{TP} / {FP} / {TN} / {FN}".format(**res["confusion"][a]) for a in ARMS) + " |\n")
    w("A1 has A0's weights and scores, so its AUROC and its recall at 10% and 5% false alarms are **identical to A0 by construction**.\n")
    w("## Paired differences (arm minus A0)\n")
    w("| Metric | A1 minus A0 | A2 minus A0 |")
    w("|---|---|---|")
    for m in METRICS:
        w(f"| {names[m]} | " + " | ".join(f"{f(res['diff'][a][m]['value'])} {ci(res['diff'][a][m]['ci'])} (n={res['diff'][a][m]['valid']})" for a in ("A1", "A2")) + " |")
    v = res["verdict"]
    w("\n## Decision (rules fixed in the pre-registration)\n")
    w(f"- **A2: {v['A2']}.** Rule: {v['A2_rule']}. Lower bound {f(res['diff']['A2']['R10']['ci'][0])}.")
    w(f"- **A1: {v['A1']}.** Rule: {v['A1_rule']}. F1 lower bound {f(res['diff']['A1']['F1']['ci'][0])} "
      f"(positive: {v['A1_f1_lower_bound_positive']}); recall {f(res['point']['A1']['recall'])} against A0 {f(res['point']['A0']['recall'])} "
      f"(not below: {v['A1_recall_not_below_A0']}).")
    w(f"- A1 on the literal recall-at-10% rule: identical to A0 by construction.")
    w(f"- Secondary, not a decision metric: A2 F1 difference {f(res['diff']['A2']['F1']['value'])} {ci(res['diff']['A2']['F1']['ci'])}.\n")
    w("## Folds (counts and chosen cut-offs only)\n")
    w("| Fold | Held-out rows (scam) | Train rows (scam) | A1 cut-off | A2 cut-off | A2 fit rows + public rows | A2 inner-val rows (scam) |")
    w("|---|---|---|---|---|---|---|")
    for r in res["folds"]:
        w(f"| {r['fold']} | {r['n_held']} ({r['scam_held']}) | {r['n_train']} ({r['scam_train']}) | {r['a1_cutoff']:.4f}{' (fallback)' if r['a1_fallback'] else ''} | "
          f"{r['a2_cutoff']:.4f}{' (fallback)' if r['a2_fallback'] else ''} | {r['a2_n_fit']} + {r['a2_n_public']} | {r['a2_n_inner']} ({r['a2_inner_scam']}) |")
    w(f"\nA2 recipe: shipped weights, lr {RECIPE['lr']}, {RECIPE['epochs']} epochs, batch {RECIPE['batch']}, seed {RECIPE['seed']}, fp32, final-epoch weights. "
      f"Summed fold time (fit + scoring): {res['train_seconds']:.0f} s.\n")
    w("## Limits (from the pre-registration)\n")
    w("Development pool that earlier analyses have seen; 87 scams; one annotator; one seed; no new phones; A2's pooled scores come from five different "
      "fold models on one assumed scale; intervals condition on fitted models and cut-offs. A \"helps\" here would justify collecting a fresh batch, not shipping.")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ guards and I/O (main only)
def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True).stdout


def check_prereg_and_code():
    blob = git("show", f"{PREREG_COMMIT}:{PREREG}")
    require((ROOT / PREREG).read_bytes() == blob, "pre-registration file differs from its committed version")
    prereg_time = git("show", "-s", "--format=%cI", PREREG_COMMIT).decode().strip()
    require(git("status", "--porcelain", "--", *SELF).decode().strip() == "", "script or tests not committed")
    require(all(git("ls-files", p).decode().strip() for p in SELF), "script or tests not tracked")
    return dict(prereg_commit=PREREG_COMMIT, prereg_time=prereg_time, script_commit=git("rev-parse", "--short", "HEAD").decode().strip())


def read_pool():
    csv.field_size_limit(100_000_000)
    with open(POOL, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    require(len(rows) == 985, "pool row count changed")
    for r in rows:
        require(r["label"] in {"0", "1"} and bool(r["group_id"]), "pool row malformed")
    return rows


def check_cohort(rows):
    y = np.asarray([int(r["label"]) for r in rows])
    mapping = {}
    for r in rows:
        mapping.setdefault(r["group_id"], len(mapping))
    original = [mapping[r["group_id"]] for r in rows]
    require(int(y.sum()) == 87 and len(mapping) == 580, "pool composition changed")
    merged, pairs = merge_groups(original, [shingles(r["text"]) for r in rows])
    require(len(set(merged)) == 579, "merged group count changed")
    require(sha256(FROZEN_FOLDS) == FROZEN_FOLDS_SHA, "frozen folds file changed")
    frozen = json.loads(FROZEN_FOLDS.read_text())
    require(y.tolist() == frozen["y"] and original == frozen["original"] and merged == frozen["merged"] and pairs == frozen["pairs"],
            "cohort differs from the frozen chain")
    assign = sgkf_assignment(y, np.asarray(merged), FOLD_SEED)
    require(assign.tolist() == frozen["assignments"][0], "folds differ from the frozen seed-20261106 assignment")
    return y, np.asarray(merged), assign


def realguard_checks(frames):
    """Owner-approved: real_test_v1.csv is opened only inside realguard's own code; nothing from it is printed or kept."""
    import pandas as pd
    import realguard
    hashes = realguard.real_hashes(realguard.REAL_TEST_PATH)
    require(len(hashes) > 0, "realguard read no real-test hashes: the check cannot run")
    for name, texts in frames:
        realguard.guard_inputs([], [(name, pd.DataFrame({"text": texts}))], real_path=realguard.REAL_TEST_PATH)
        require(not ({realguard.norm_key(t) for t in texts} & hashes), "a row equals a real-test row")


def read_public(package=PUBLIC, split_map=SPLIT_MAP, strict=True):
    """Public TRAIN rows only: split == train in the package AND in split_map.csv (prereg section 2). strict pins hashes and the row count."""
    if strict:
        require(sha256(package) == PUBLIC_SHA and sha256(split_map) == SPLIT_SHA, "public package or split map changed")
    csv.field_size_limit(100_000_000)
    with open(split_map, newline="", encoding="utf-8") as f:
        split = {r["text_hash"]: r["split"] for r in csv.DictReader(f)}
    texts, labels = [], []
    with open(package, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["split"] == "train":
                require(split.get(r["text_hash"]) == "train", "public row is not train in split_map.csv")
                texts.append(r["text"])
                labels.append(int(r["label"]))
    require(not strict or len(texts) == 38953, "public train row count changed")
    return texts, labels


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", action="store_true", required=True)
    ap.parse_args()
    t_start = time.time()
    code = check_prereg_and_code()
    first_access = utc()                                  # logged before anything opens the pool
    OUT.mkdir(mode=0o700, exist_ok=True)
    require(not (OUT / "run_complete.json").exists(), "this experiment already ran; a rerun is not allowed")
    require(sha256(POOL) == POOL_SHA, "pool.csv SHA-256 differs from the frozen value (the pool grew): stopping")
    rows = read_pool()
    pool_raw = [r["text"] for r in rows]
    y, merged, assign = check_cohort(rows)
    pub_texts, pub_labels = read_public()
    realguard_checks([("pool", pool_raw), ("public", pub_texts)])
    from textprep import model_text
    meta_b = json.loads((BUNDLE / "shield_meta.json").read_text())
    require(meta_b.get("mask_version", "v2") == "v2" and meta_b["textprep"] == dict(url_token="<URL>", max_chars=2000), "bundle preprocessing changed")
    pool_texts = [model_text(t, mask_pii=True, mask_version="v2") for t in pool_raw]
    public_texts = [model_text(t) for t in pub_texts]   # already masked; same call finetune.py makes
    import torch
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    torch.manual_seed(42)
    model0, tok0 = load_model()

    def score_a0(texts):
        return score_texts(model0, tok0, texts, "cpu")

    def fit_score(texts, labels, to_score):
        model, tok = finetune(texts, labels, device)
        out = [score_texts(model, tok, t, "cpu") for t in to_score]
        del model, tok
        gc.collect()
        return out

    print(json.dumps(dict(stage="start", device=device, first_pool_access=first_access)), flush=True)
    res = run_experiment(pool_texts, y, merged, assign, public_texts, pub_labels, OUT, dict(score=score_a0, fit_score=fit_score),
                         log=lambda m: print(m, flush=True))
    from importlib.metadata import version
    meta = dict(prereg_commit=code["prereg_commit"], prereg_time=code["prereg_time"], provenance={
        "script and tests committed at": code["script_commit"],
        "first pool access (UTC, logged before pool.csv was opened)": first_access,
        "pre-registration commit time (earlier than the first pool access)": code["prereg_time"],
        "assertions passed": "pool SHA-256 equals the frozen value; folds equal the frozen seed-20261106 assignment; no merged group shared by a training "
                             "and a held-out part (outer and inner); public rows from TRAIN only (checked in the package and in split_map.csv); "
                             "realguard found no pool or public row equal to a real_test_v1 row",
        "device (training) / scoring": f"{device} / cpu fp32",
        "libraries": ", ".join(f"{p} {version(p)}" for p in ("torch", "transformers", "tokenizers", "numpy", "scikit-learn")),
        "wall time of the last invocation (s)": f"{time.time() - t_start:.0f}"})
    text = render(res, meta)
    if "stopped" not in res:
        REPORT.write_text(text, encoding="utf-8")
        dump(OUT, "run_complete.json", dict(finished=utc()))
    print(text, flush=True)
    return 0 if "stopped" not in res else 3


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BaseException as e:                              # never print an exception message: it could echo input
        tb = e.__traceback__
        while tb.tb_next:
            tb = tb.tb_next
        print(json.dumps(dict(stage="blocked", error=type(e).__name__, line=tb.tb_lineno,
                              why=str(e) if isinstance(e, CheckError) else "")), flush=True)
        sys.exit(1)
