import json, hashlib, os, subprocess, sys, time
import numpy as np, pandas as pd
import joblib, sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from url_features import host_features, path_features

# Round 3 of decision D8 (branch codex/url-full-v3), PHASE A. Strings only, nothing is fetched, no network import.
#   python src/url_full_gates_v3.py     -> fits, selects and FREEZES a candidate using TRAIN, VAL and domain-grouped CV on train+val ONLY.
# The urls.csv TEST split and the held-out feeds (openphish_heldout, urlhaus_heldout) are RETIRED for this decision (rounds 1 and 2 used them):
# this script never builds a feature row for, scores, or measures any test row or feed row. It filters them out right after reading the
# file (`df = df[popA & split in (train, val)]`), and the `task` column of url_preds.csv is read for the train / val rows only.
#
# PRE-REGISTERED before any number was computed (a later change would be reported as a change, never made silently):
#   Population A  = the shipped head's own rows (url_preds.csv task == phishing_vs_benign), train + val. Benign sources: tranco (bare domains) and
#                   ealvaradob (paths). Host-only comparison head = HistGradientBoosting on the 18 host features, as src/url_head.py (refit; its val scores
#                   are compared with url_preds.csv score_host on val rows), shipped threshold 0.662 (C3).
#   Features      = the ORIGINAL raw features of round 1: HOST (18) + the 12 raw path features (url_features.path_features). Not the round-2 shape features.
#   Models        = fit on TRAIN only (as rounds 1-2). Val is used for thresholds / calibration. CV = domain-grouped (reg_domain) 5-fold on train+val.
#   Scores        = probabilities rounded to 3 dp (integer permille); a threshold is an integer permille t, flag = score >= t.
#   Safety margin = for every candidate the threshold is the LOWEST t at which
#                     (a) the val benign flag rate is <= 4% on EACH benign source (tranco, ealvaradob) separately, AND
#                     (b) mean + 1 sample SD (ddof=1) over the 5 CV folds of the benign flag rate is <= 5% on EACH benign source.
#                   A CV fold's rate is the out-of-fold rate at the same t. (The CV models are fit on 80% of train+val, the val models on train; scores
#                   are on the same scale to 3 dp in practice, but they are not the same fits.)
#   L4  = HGB on the C1 features, class_weight balanced, early stopping (n_iter_no_change 10, max_iter 500). The full grid would be 3 x 4 x 3 x 2 = 72
#         configurations, over the cap of 24. FIXED 24-configuration subset: all 12 (max_leaf_nodes in 7/15/31) x (min_samples_leaf in 20/50/100/200)
#         cells, each with BOTH learning rates (0.05, 0.1), and l2 assigned by cell index (leaves-major order) cycling 1, 5, 10. Every l2 value
#         appears 8 times. Choice: the configuration with the highest CV-mean ealvaradob-phishing recall at its margin-rule threshold (rounded to
#         3 dp; ties go to the earlier configuration in the order leaves asc, min_samples_leaf asc, lr 0.05 then 0.1).
#   L5  = L4 plus extra benign-with-path rows. SKIPPED: no usable local source (see reports/url_full_gates_v3.md section 1), so K4, K5, K6 do not exist.
#   L6  = ensemble of the host-only head (above) and the chosen L4, two fixed variants:
#         AND  = flag iff host score >= 0.662 AND L4 score >= t, t = lowest value meeting the margin rule for the AND flag.
#         MEAN = (Platt(host) + Platt(L4)) / 2, each Platt (logistic regression on logit(score), C = 1e6) fitted on the val scores of the train-fit
#                model; the same maps are applied to the out-of-fold scores; t = lowest value meeting the margin rule.
#   Candidates    K1 = L4, K2 = L4 + AND, K3 = L4 + MEAN.
#   Selection     = the candidate with the highest CV-mean ealvaradob-phishing recall at its margin-rule threshold (rounded to 3 dp); ties to the
#                   simpler one (K1 < K2 < K3). Then FREEZE: models/candidates/url_full_v3_frozen.joblib + .json manifest with the SHA-256.
# The reference row R0 (round-2 C1 settings: 200 iterations, 31 leaves, min leaf 20, l2 1, no early stopping, balanced) is reported under the same
# margin rule for context only; it is not a candidate and does not enter the selection.
SEED = 0
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREDS, URLS = "data/final/url_preds.csv", "data/final/urls.csv"
OUTJ, OUTM = "reports/url_full_gates_v3_select.json", "reports/url_full_gates_v3.md"
FROZEN, MANIFEST = "models/candidates/url_full_v3_frozen.joblib", "models/candidates/url_full_v3_frozen.json"
HOST_THR = 0.662
VAL_CAP, CV_CAP = 0.04, 0.05
HOST = ["host_len", "n_labels", "subdomain_depth", "n_hyphens", "n_digits", "digit_ratio", "host_entropy", "reg_label_len",
        "reg_label_entropy", "longest_label", "has_ip", "punycode", "non_ascii", "n_suspicious_host", "brand_token_offsite",
        "brand_substr_offsite", "brand_min_dist", "tld_code"]
SRC = ("tranco", "ealvaradob")

def log(m):
    print(m, file=sys.stderr, flush=True)

# ---------------------------------------------------------------- data: train + val of population A only
df = pd.read_csv(URLS, low_memory=False)
df = df[df["split"].astype(str).isin(["train", "val"])].copy()         # the test split is dropped here and never seen again
parts = []
for ch in pd.read_csv(PREDS, usecols=["url", "source", "split", "task", "score_host"], chunksize=200_000):
    parts.append(ch[ch["split"].astype(str).isin(["train", "val"])])      # the test rows of url_preds.csv are dropped chunk by chunk
pr = pd.concat(parts)
assert set(pr["split"].astype(str)) <= {"train", "val"}
key = df["url"] + "\x00" + df["source"]
tmap = dict(zip(pr["url"] + "\x00" + pr["source"], pr["task"]))
df = df[key.map(tmap) == "phishing_vs_benign"].reset_index(drop=True)
assert set(df["split"].astype(str)) == {"train", "val"} and set(df["source"]) == {"ealvaradob", "tranco"}
sp = df["split"].astype(str)
tr, vm = (sp == "train").to_numpy(), (sp == "val").to_numpy()
y = (df["label"] == "phishing").astype(int).to_numpy()
eal, tra = (df["source"] == "ealvaradob").to_numpy(), (df["source"] == "tranco").to_numpy()
ben = {"tranco": tra & (y == 0), "ealvaradob": eal & (y == 0)}
eal_ph = eal & (y == 1)
haspath = df["has_path"].astype(bool).to_numpy()
log(f"population A, train+val: {len(df)} rows (train {tr.sum()}, val {vm.sum()}); phishing {y.sum()}; "
    f"benign tranco {ben['tranco'].sum()}, ealvaradob {ben['ealvaradob'].sum()}")
t0 = time.time()
H = pd.DataFrame([host_features(h, r) for h, r in zip(df["host"], df["reg_domain"])], index=df.index)
P12 = pd.DataFrame([path_features(u) for u in df["url_noscheme"]], index=df.index)
P12C = list(P12.columns)
X = pd.concat([H, P12], axis=1)
top = X.loc[tr, "tld"].value_counts().head(40).index.tolist()
X["tld_code"] = X["tld"].map({t: i for i, t in enumerate(top)}).fillna(len(top)).astype(int)
log(f"features: {time.time() - t0:.0f}s")
C1 = HOST + P12C
shipped = joblib.load("models/url_head.joblib")
assert shipped["top_tld"] == top and shipped["features"] == HOST, "tld map or host features differ from the shipped head"

def mk(cols, **over):
    p = dict(max_iter=200, learning_rate=0.1, max_leaf_nodes=31, l2_regularization=1.0, early_stopping=False, class_weight="balanced",
             random_state=SEED, categorical_features=[cols.index("tld_code")])
    p.update(over)
    return HistGradientBoostingClassifier(**p)

def prob(m, cols, rows):
    return m.predict_proba(X.loc[rows, cols])[:, 1]

def pm(p):
    return np.round(np.asarray(p) * 1000).astype(int)

# ---------------------------------------------------------------- folds + host-only head
idx_all = np.arange(len(df))
folds = np.full(len(df), -1)
for k, (_, b) in enumerate(GroupKFold(n_splits=5).split(idx_all, groups=df["reg_domain"].to_numpy())):
    folds[b] = k
assert (folds >= 0).all()
# no domain in two folds, and none in both train and val (urls.csv splits are domain-grouped)
assert df.groupby("reg_domain")["split"].nunique().max() == 1
assert pd.Series(folds).groupby(df["reg_domain"].to_numpy()).nunique().max() == 1

def cv_oof(cols, **over):
    oof = np.full(len(df), np.nan)
    for k in range(5):
        a, b = folds != k, folds == k
        m = mk(cols, **over).fit(X.loc[a, cols], y[a])
        oof[b] = prob(m, cols, b)
    assert not np.isnan(oof).any()
    return oof

t0 = time.time()
host_m = mk(HOST).fit(X.loc[tr, HOST], y[tr])
host_val = prob(host_m, HOST, vm)
host_oof = cv_oof(HOST)
pv_ = pr[pr["split"].astype(str) == "val"]
ref = pd.Series(pv_["score_host"].to_numpy(), index=(pv_["url"] + "\x00" + pv_["source"]).to_numpy())
ref = ref[~ref.index.duplicated()]
dv = np.abs(ref.reindex((df.loc[vm, "url"] + "\x00" + df.loc[vm, "source"]).to_numpy()).to_numpy() - host_val)
log(f"host-only head refit {time.time() - t0:.0f}s; |refit - url_preds.csv score_host| on val rows: max {np.nanmax(dv):.4f}, mean {np.nanmean(dv):.5f}")
assert np.nanmax(dv) < 0.02, "host-only refit does not reproduce the shipped scores on val"

# ---------------------------------------------------------------- margin rule
yv = y[vm]
vben = {s: ben[s][vm] for s in SRC}
def fold_rates(flag, s):
    m = ben[s]
    n = np.bincount(folds[m], minlength=5)
    return np.bincount(folds[m], weights=flag[m].astype(float), minlength=5) / n

def describe(fv, fo):
    """val rates, cv rates (mean, sd over 5 folds) per benign source, val recall and CV-mean recall on ealvaradob phishing"""
    d = {}
    for s in SRC:
        fr = fold_rates(fo, s)
        d[f"val benign {s}"] = float(fv[vben[s]].mean())
        d[f"cv mean {s}"], d[f"cv sd {s}"] = float(fr.mean()), float(fr.std(ddof=1))
    d["val recall ealvaradob phishing"] = float(fv[eal_ph[vm]].mean())
    rec = np.array([fo[eal_ph & (folds == k)].mean() for k in range(5)])
    d["cv recall ealvaradob phishing"], d["cv recall sd"] = float(rec.mean()), float(rec.std(ddof=1))
    d["val benign path / bare"] = [float(fv[(y[vm] == 0) & haspath[vm]].mean()), float(fv[(y[vm] == 0) & ~haspath[vm]].mean())]
    return d

def margin(flag_val, flag_oof):
    """lowest integer-permille t meeting the safety margin; flag_val(t) / flag_oof(t) -> boolean arrays on the val / all rows"""
    for t in range(0, 1002):
        fv = flag_val(t)
        if any(fv[vben[s]].mean() > VAL_CAP for s in SRC):
            continue
        fo = flag_oof(t)
        ok = True
        for s in SRC:
            fr = fold_rates(fo, s)
            if fr.mean() + fr.std(ddof=1) > CV_CAP:
                ok = False
                break
        if ok:
            return t, describe(fv, fo)
    raise AssertionError("unreachable: t = 1001 flags nothing")

def single(pv, po):
    sv, so = pm(pv), pm(po)
    return margin(lambda t: sv >= t, lambda t: so >= t)

# ---------------------------------------------------------------- R0 reference and the L4 grid
r0_t, r0 = single(prob(mk(C1).fit(X.loc[tr, C1], y[tr]), C1, vm), cv_oof(C1))
log(f"R0 (reference) t={r0_t / 1000:.3f} {r0}")
GRID = []
for i_l, leaves in enumerate((7, 15, 31)):
    for i_m, msl in enumerate((20, 50, 100, 200)):
        l2 = (1.0, 5.0, 10.0)[(i_l * 4 + i_m) % 3]
        for lr in (0.05, 0.1):
            GRID.append((leaves, msl, l2, lr))
assert len(GRID) == 24
store, gres = {}, []
for gi, (leaves, msl, l2, lr) in enumerate(GRID):
    t0 = time.time()
    over = dict(max_leaf_nodes=leaves, min_samples_leaf=msl, l2_regularization=l2, learning_rate=lr, max_iter=500, early_stopping=True, n_iter_no_change=10)
    m = mk(C1, **over).fit(X.loc[tr, C1], y[tr])
    pv, po = prob(m, C1, vm), cv_oof(C1, **over)
    t, d = single(pv, po)
    store[gi] = (m, pv, po, over, t)
    gres.append({"leaves": leaves, "min_samples_leaf": msl, "l2": l2, "lr": lr, "threshold": t / 1000, **d,
                 "val AUROC": float(roc_auc_score(yv, pv)), "oof AUROC": float(roc_auc_score(y, po)), "iters": int(m.n_iter_)})
    log(f"grid {gi + 1}/24 {GRID[gi]} t={t / 1000:.3f} cv recall {d['cv recall ealvaradob phishing']:.4f} val recall {d['val recall ealvaradob phishing']:.4f} ({time.time() - t0:.0f}s)")
best = max(range(24), key=lambda i: (round(gres[i]["cv recall ealvaradob phishing"], 3), -i))
l4_m, l4_val, l4_oof, l4_over, l4_t = store[best]
log(f"L4 chosen: grid #{best + 1} {GRID[best]} threshold {l4_t / 1000:.3f}")

# ---------------------------------------------------------------- candidates K1-K3
cands = {}
cands["K1"] = {"detail": f"L4 alone: leaves {GRID[best][0]}, min leaf {GRID[best][1]}, l2 {GRID[best][2]}, lr {GRID[best][3]}", "t": l4_t,
               **single(l4_val, l4_oof)[1], "val AUROC": float(roc_auc_score(yv, l4_val)), "oof AUROC": float(roc_auc_score(y, l4_oof))}
sh_v, sh_o = pm(host_val), pm(host_oof)
hostflag_v, hostflag_o = sh_v >= round(HOST_THR * 1000), sh_o >= round(HOST_THR * 1000)
sl_v, sl_o = pm(l4_val), pm(l4_oof)
t2, d2 = margin(lambda t: hostflag_v & (sl_v >= t), lambda t: hostflag_o & (sl_o >= t))
cands["K2"] = {"detail": f"L4 AND host-only (host 0.662, L4 >= {t2 / 1000:.3f})", "t": t2, **d2}

def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p)).reshape(-1, 1)
platt_h = LogisticRegression(C=1e6).fit(logit(host_val), yv)
platt_l = LogisticRegression(C=1e6).fit(logit(l4_val), yv)
cal = lambda pl, p: pl.predict_proba(logit(p))[:, 1]
mean_v = (cal(platt_h, host_val) + cal(platt_l, l4_val)) / 2
mean_o = (cal(platt_h, host_oof) + cal(platt_l, l4_oof)) / 2
t3, d3 = single(mean_v, mean_o)
cands["K3"] = {"detail": f"MEAN of Platt(host) and Platt(L4), threshold {t3 / 1000:.3f}", "t": t3, **d3, "val AUROC": float(roc_auc_score(yv, mean_v)),
               "oof AUROC": float(roc_auc_score(y, mean_o))}
cands["K2"]["val AUROC"] = float(roc_auc_score(yv, np.minimum(cal(platt_h, host_val), cal(platt_l, l4_val))))   # min of the calibrated scores
cands["K2"]["oof AUROC"] = float(roc_auc_score(y, np.minimum(cal(platt_h, host_oof), cal(platt_l, l4_oof))))
order = {"K1": 1, "K2": 2, "K3": 3}
chosen = max(cands, key=lambda k: (round(cands[k]["cv recall ealvaradob phishing"], 3), -order[k]))
log("candidates: " + json.dumps({k: {a: v[a] for a in ("t", "cv recall ealvaradob phishing", "val recall ealvaradob phishing")} for k, v in cands.items()}))
log(f"CHOSEN: {chosen}")

# ---------------------------------------------------------------- informational fingerprint checks on val (nothing here changes the choice)
imp = permutation_importance(l4_m, X.loc[vm, C1], yv, scoring="roc_auc", n_repeats=3, random_state=SEED, n_jobs=1)
imp = pd.DataFrame({"AUROC drop when shuffled (val)": imp.importances_mean}, index=C1).sort_values("AUROC drop when shuffled (val)", ascending=False)
path_m = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.1, max_leaf_nodes=31, l2_regularization=1.0, class_weight="balanced",
                                        early_stopping=False, random_state=SEED).fit(X.loc[tr, P12C], y[tr])
path_val_auc = float(roc_auc_score(yv, path_m.predict_proba(X.loc[vm, P12C])[:, 1]))

# ---------------------------------------------------------------- freeze
os.makedirs(os.path.dirname(FROZEN), exist_ok=True)
spec = {"candidate": chosen, "detail": cands[chosen]["detail"], "l4_threshold": l4_t / 1000, "k2_l4_threshold": t2 / 1000, "k3_threshold": t3 / 1000,
        "host_threshold": HOST_THR, "threshold": {"K1": l4_t, "K2": t2, "K3": t3}[chosen] / 1000, "l4_config": dict(zip(("leaves", "min_samples_leaf", "l2", "lr"), GRID[best])),
        "scores": "probability rounded to 3 dp; flag = score >= threshold (K3: rounded mean of the two Platt-calibrated scores)", "combine": {"K1": "l4", "K2": "and", "K3": "mean"}[chosen]}
joblib.dump({"spec": spec, "l4_model": l4_m, "host_model": host_m, "platt_host": platt_h, "platt_l4": platt_l, "features_l4": C1, "features_host": HOST,
             "top_tld": top, "sklearn": sklearn.__version__, "trained_on": "population A, train split only (urls.csv splits)"}, FROZEN)
sha = hashlib.sha256(open(FROZEN, "rb").read()).hexdigest()
try:
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
except Exception:
    commit = ""
man = {"artefact": FROZEN, "sha256": sha, "spec": spec, "candidate_table": cands, "script": "src/url_full_gates_v3.py",
       "script_sha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(), "git_head_at_freeze": commit,
       "frozen_on": time.strftime("%Y-%m-%d %H:%M:%S"), "note": "Frozen before any fresh-data number exists. Test split and held-out feeds were not read for any metric."}
json.dump(man, open(MANIFEST, "w"), indent=1)
json.dump({"candidates": cands, "chosen": chosen, "grid": gres, "r0_reference": {"t": r0_t / 1000, **r0}, "host_val_check_max_abs_diff": float(np.nanmax(dv)),
           "n": {"rows": len(df), "train": int(tr.sum()), "val": int(vm.sum())}, "sha256": sha}, open(OUTJ, "w"), indent=1)
log(f"frozen {FROZEN} sha256 {sha}")

# ---------------------------------------------------------------- report
def f3(v):
    return f"{v:.3f}" if isinstance(v, (float, np.floating)) else str(v)
def tab(rows, cols):
    ls = ["| " + " | ".join(cols) + " |", "|" + "|".join(" --- " for _ in cols) + "|"]
    ls += ["| " + " | ".join(f3(r.get(c, "")) for c in cols) + " |" for r in rows]
    return "\n".join(ls)
ccols = ["candidate", "detail", "threshold", "val tranco", "val ealvaradob", "cv tranco mean+sd", "cv ealvaradob mean+sd", "val recall", "cv recall (mean ± sd)", "val AUROC"]
def crow(name, c):
    return {"candidate": name, "detail": c["detail"], "threshold": c["t"] / 1000, "val tranco": c["val benign tranco"], "val ealvaradob": c["val benign ealvaradob"],
            "cv tranco mean+sd": f"{c['cv mean tranco']:.3f} + {c['cv sd tranco']:.3f}", "cv ealvaradob mean+sd": f"{c['cv mean ealvaradob']:.3f} + {c['cv sd ealvaradob']:.3f}",
            "val recall": c["val recall ealvaradob phishing"], "cv recall (mean ± sd)": f"{c['cv recall ealvaradob phishing']:.3f} ± {c['cv recall sd']:.3f}",
            "val AUROC": c.get("val AUROC", "")}
r0row = {"detail": "reference only, not a candidate: round-2 C1 settings", "t": r0_t, **r0, "val AUROC": ""}
hv = float(roc_auc_score(yv, host_val))
hostrow = {"candidate": "host-only (0.662)", "detail": "shipped head refit, fixed threshold, NOT under the margin rule", "threshold": HOST_THR,
           "val tranco": float(hostflag_v[vben["tranco"]].mean()), "val ealvaradob": float(hostflag_v[vben["ealvaradob"]].mean()),
           "cv tranco mean+sd": "", "cv ealvaradob mean+sd": "", "val recall": float(hostflag_v[eal_ph[vm]].mean()),
           "cv recall (mean ± sd)": "", "val AUROC": hv}
gcols = ["leaves", "min_samples_leaf", "l2", "lr", "threshold", "val benign tranco", "val benign ealvaradob", "cv mean tranco", "cv sd tranco", "cv mean ealvaradob",
         "cv sd ealvaradob", "val recall ealvaradob phishing", "cv recall ealvaradob phishing", "val AUROC", "iters"]
out = ["# Full-URL view, round 3, Phase A (decision D8, branch codex/url-full-v3)\n",
       "Generated by `src/url_full_gates_v3.py`; the pre-registered rules are in the header of that script. **No test-split or held-out-feed metric was computed in this "
       "round**: the script drops those rows right after reading the files and builds features, scores and metrics for train / val and domain-grouped CV on train+val only. "
       "Population A, features = the original raw features (host + 12 path features), models fit on train only, thresholds on val and CV.\n",
       f"Rows: {len(df)} (train {int(tr.sum())}, val {int(vm.sum())}); folds are grouped by registered domain, no domain crosses a fold or the train / val boundary (asserted). "
       f"The host-only refit reproduces `url_preds.csv` `score_host` on val rows (max abs diff {float(np.nanmax(dv)):.4f}).\n",
       "## 1. Inventory of local benign URLs with a path (lever 5) and the decision\n\n"
       "Read-only, local files only (`data/real/` not opened). Fixed criterion, written before the numbers were weighed: a source is usable for lever 5 only if it holds "
       "URL-level benign rows (the benign label belongs to the URL, not inherited from a message), at least 1,500 of them with a path, on registered domains absent from urls.csv, "
       "from more than a handful of hosts.\n\n"
       "| local source | benign URLs with a path | registered domains disjoint from urls.csv | licence / origin | usable |\n| --- | --- | --- | --- | --- |\n"
       "| `data/final/urls.csv`, ealvaradob benign | 19,614 of 22,206 (all splits) | 0 (it is urls.csv) | ealvaradob phishing dataset, already the benign path source of every round | already in use |\n"
       "| `data/final/urls.csv`, tranco benign | 0 (bare domains) | 0 | Tranco list (non-commercial, see D23) | no path rows |\n"
       "| `data/raw` (OpenPhish, URLhaus, Tranco top 100k, UT1 / Blocklist Project gambling) | 0 (all phishing / malware / gambling, or bare domains) | n/a | per `data/sources.yaml` | no |\n"
       "| `data/eval_live/benign_2026-10-22.csv` | 0 (200 bare domains) | n/a | Tranco sample, used for D23 tuning | no path rows |\n"
       "| `data/external/urls`, `data/collected/fresh_v1`, `data/probe` | 0 (whois cache; empty folder; probe-only investment rows) | n/a | n/a | no |\n"
       "| URLs inside benign messages of `messages.csv` (label 0) | `phishing_email` 8,761 (5,027 on disjoint domains, 1,686 domains); `india_fraud_final` 104 (54, 6 domains); "
       "`fake_job_postings` 6 (3, 2); `translated_indic` 19 (11, 2) | as listed | message corpora, label is the message's | **no** |\n\n"
       "The only large pool is the benign half of `phishing_email`: 2002-era mailing-list mail (a sample shows `lists.sourceforge.net`, `linux.ie` mailman pages, `radio.weblogs.com`, "
       "`theregister.co.uk`; five hosts supply about a third of the URLs). The label belongs to the message, not the URL, and the links are an era and a format (mailing-list footers) that "
       "the live benign population does not share, so adding them would teach 'old mailing-list link = benign' and would not test the has-path shortcut. **Lever 5 was SKIPPED; "
       "K4, K5 and K6 do not exist.** What would be needed: at least 3,000 URL-level benign rows with a path, from many registered domains disjoint from urls.csv, collected in 2026 "
       "(for example a one-off sample of article / product / help-page URLs from sites in a public popularity list, taken from an index and never visited), with the source and licence "
       "recorded. Nothing was fetched.\n",
       "## 2. Candidates under the safety margin\n\nThreshold = lowest value with val benign flag rate <= 4% on EACH source and CV mean + 1 SD <= 5% on each source. "
       "K4, K5, K6 (lever 5) do not exist, see section 1.\n\n" + tab([hostrow] + [crow(k, cands[k]) for k in cands] + [crow("R0 (reference)", r0row)], ccols),
       f"\nSelection (fixed rule: highest CV-mean recall on ealvaradob phishing, rounded to 3 dp, ties to the simpler): **{chosen}** ({cands[chosen]['detail']}).\n",
       "\nBenign flag rate on val split by has_path (rows with / without a path), chosen candidate: "
       f"{cands[chosen]['val benign path / bare'][0]:.3f} / {cands[chosen]['val benign path / bare'][1]:.3f}.\n",
       "### L4: the 24-configuration grid (CV = domain-grouped 5-fold on train+val; threshold per configuration from the margin rule)\n\n" + tab(gres, gcols),
       f"\nChosen L4: grid #{best + 1}: {dict(zip(('leaves', 'min_samples_leaf', 'l2', 'lr'), GRID[best]))}, {gres[best]['iters']} iterations.\n",
       "\n### Fingerprint checks on val (informational, nothing was chosen from these)\n\nPermutation importance of the chosen L4 model on val (3 repeats), top 8:\n\n"
       + tab([{"feature": i, "AUROC drop": float(v)} for i, v in imp.head(8)["AUROC drop when shuffled (val)"].items()], ["feature", "AUROC drop"])
       + f"\n\nPath-features-only model (no host features), val AUROC: {path_val_auc:.3f}.\n",
       f"\n## 3. Frozen candidate\n\n`{FROZEN}` SHA-256 `{sha}` (manifest `{MANIFEST}`). Spec: `{json.dumps(spec)}`.\n"]
open(OUTM, "w").write("\n".join(out) + "\n")
print(f"chosen {chosen}; sha256 {sha}")
