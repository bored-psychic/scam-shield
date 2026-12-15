import json, os, re, sys, time
from urllib.parse import urlsplit
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from url_features import host_features, path_features, entropy

# Round 2 of decision D8 (branch codex/url-full-v2): can a TUNED full-URL model pass pre-registered gates? Strings only, nothing is fetched.
#   python src/url_full_gates_v2.py select   -> train / val / train+val CV only. Writes reports/url_full_gates_v2_select.json.
#                                               No test row and no held-out feed is scored or measured in this stage.
#   python src/url_full_gates_v2.py final    -> refits ONLY the chosen candidate (and the shipped host-only head), scores test + OpenPhish +
#                                               URLhaus ONCE, writes reports/url_full_gates_v2.md. No tuning, no choice happens here.
# Round 1 (reports/url_full_gates.md) already looked at the test split; therefore every choice below uses train, val and domain-grouped CV only.
#
# PRE-REGISTERED, fixed before any score was computed (not changed afterwards):
#   Population A = the shipped head's own rows (data/final/url_preds.csv task == phishing_vs_benign). Host-only comparison = shipped head at 0.662.
#   Candidates (a fixed list; same HistGradientBoosting settings as src/url_head.py unless stated, seed 0):
#     C1  HOST + the 12 round-1 path features, class_weight balanced; only the threshold rule differs.
#     C2  HOST + path-SHAPE features (below) instead of the 12 raw path features.
#     C3  C2 with the benign class weight x {1.5, 2, 3} the balanced weight (three variants; the best by the selection rule is "C3").
#     C4  C3 (its best weight) + HGB regularisation chosen by domain-grouped 5-fold CV on train+val over 12 fixed configurations, lr 0.1, early stopping.
#   Threshold rule (every candidate): the lowest val threshold (scores rounded to 3 dp) at which the benign flag rate is <= 5% on EACH of the two benign
#     sources (tranco, ealvaradob) separately on val.
#   Selection rule: the candidate with the highest val recall on ealvaradob phishing at its threshold; ties go to the simpler one (C1 < C2 < C3 < C4).
#   Final gates (test, once, chosen candidate vs host-only at 0.662, both on population A):
#     F1 ealvaradob-only test AUROC >= 0.90
#     F2 benign flag rate on EACH source <= 0.05 and no more than 0.01 above host-only's value on that source
#     F3 ealvaradob phishing recall >= host + 0.10; OpenPhish recall (non-conflict) >= host; URLhaus recall >= host - 0.02
#     F4 benign flag rate on test benign rows WITH a path <= 0.07; cross-source AUROC - ealvaradob-only AUROC <= 0.03; top val permutation importance
#        < 0.15; also reported: path-only model AUROC and the benign flag rate WITHOUT a path
#     F5 chips and tests/golden unchanged on both heads (checked after integration, only if F1-F4 pass).
# Shape features (written before any score; the word list is hand-written, never mined from data):
#   path_token_entropy  mean character entropy of the alphanumeric tokens of path + query (0 with no tokens)
#   path_digit_ratio    digits / characters in path + query (0 if empty)
#   n_path_segments     non-empty "/" separated parts of the path
#   n_query_params     non-empty "&" separated parts of the query
#   path_kw_hits        how many of login, verify, kyc, update, secure, account, bank, refund, otp occur in path + query (lower case, as substrings)
#   has_at, double_slash_path, exec_ext   (binary structure flags kept from round 1; the raw counts / lengths url_len, path_len, n_slashes, query_len,
#                       path_digits, path_entropy, n_pct, n_params and n_suspicious_path are dropped: lengths, or zero exactly when no path exists)
# C4 grid (12 fixed configurations of max_leaf_nodes, min_samples_leaf, l2): leaves {7,15,31} x min_samples_leaf {20,50,100} at l2 = 1, plus
#   leaves {7,15,31} at min_samples_leaf 50 with l2 = 5. CV metric = the selection rule on the pooled out-of-fold scores of train+val.
SEED, TARGET = 0, 0.05
PREDS, OUTJ, OUTM = "data/final/url_preds.csv", "reports/url_full_gates_v2_select.json", "reports/url_full_gates_v2.md"
KW = ["login", "verify", "kyc", "update", "secure", "account", "bank", "refund", "otp"]
STAGE = sys.argv[1] if len(sys.argv) > 1 else ""
assert STAGE in ("select", "final"), "usage: url_full_gates_v2.py select|final"

def log(m):
    print(m, file=sys.stderr, flush=True)

def shape_features(url):
    s = urlsplit(url if "://" in url else "http://" + url)
    path, q = s.path, s.query
    pq = path + q
    low = pq.lower()
    toks = [t for t in re.split(r"[^a-z0-9]+", low) if t]
    ext = os.path.splitext(path)[1].lower()
    return {"path_token_entropy": float(np.mean([entropy(t) for t in toks])) if toks else 0.0,
            "path_digit_ratio": sum(c.isdigit() for c in pq) / len(pq) if pq else 0.0,
            "n_path_segments": sum(1 for p in path.split("/") if p), "n_query_params": sum(1 for p in q.split("&") if p),
            "path_kw_hits": sum(k in low for k in KW),
            "has_at": int("@" in url), "double_slash_path": int("//" in path), "exec_ext": int(ext in {".exe", ".apk", ".php", ".html", ".htm", ".zip", ".sh", ".js", ".asp", ".aspx"})}

df = pd.read_csv("data/final/urls.csv", low_memory=False)
t0 = time.time()
H = pd.DataFrame([host_features(h, r) for h, r in zip(df["host"], df["reg_domain"])], index=df.index)
P12 = pd.DataFrame([path_features(u) for u in df["url_noscheme"]], index=df.index)
SH = pd.DataFrame([shape_features(u) for u in df["url_noscheme"]], index=df.index)
log(f"features: {time.time() - t0:.0f}s")
df["task"] = np.select([df["label"] == "gambling_spam", df["provenance"] == "pending_review",
                        df["source"].isin(["ealvaradob", "tranco"]) & ~df["domain_conflict"], df["source"] == "openphish", df["source"] == "urlhaus"],
                       ["excluded_gambling_spam", "excluded_pending_review", "phishing_vs_benign", "openphish_heldout", "urlhaus_heldout"], "excluded_domain_conflict")
pr = pd.read_csv(PREDS)
key = df["url"] + "\x00" + df["source"]
old_task = key.map(dict(zip(pr["url"] + "\x00" + pr["source"], pr["task"])))
sp, y = df["split"].astype(str), (df["label"] == "phishing").astype(int)
baseA = old_task == "phishing_vs_benign"
tr, vm, tm = baseA & (sp == "train"), baseA & (sp == "val"), baseA & (sp == "test")
eal, tra = df["source"] == "ealvaradob", df["source"] == "tranco"
HOST = ["host_len", "n_labels", "subdomain_depth", "n_hyphens", "n_digits", "digit_ratio", "host_entropy", "reg_label_len",
        "reg_label_entropy", "longest_label", "has_ip", "punycode", "non_ascii", "n_suspicious_host", "brand_token_offsite",
        "brand_substr_offsite", "brand_min_dist", "tld_code"]
P12C, SHC = list(P12.columns), list(SH.columns)
X = pd.concat([H, P12, SH.loc[:, [c for c in SHC if c not in P12C]]], axis=1)   # has_at / double_slash_path / exec_ext exist in both blocks and are identical
assert (SH[["has_at", "double_slash_path", "exec_ext"]].to_numpy() == P12[["has_at", "double_slash_path", "exec_ext"]].to_numpy()).all()
top = X.loc[tr, "tld"].value_counts().head(40).index.tolist()
X["tld_code"] = X["tld"].map({t: i for i, t in enumerate(top)}).fillna(len(top)).astype(int)
FEATS = {"C1": HOST + P12C, "C2": HOST + SHC}
HGB = dict(max_iter=200, learning_rate=0.1, max_leaf_nodes=31, l2_regularization=1.0, early_stopping=False)

def fit(cols, rows, benign_mult=None, **over):
    p = {**HGB, **over, "random_state": SEED, "categorical_features": [cols.index("tld_code")]}
    yy = y[rows]
    if benign_mult is None:
        return HistGradientBoostingClassifier(class_weight="balanced", **p).fit(X.loc[rows, cols], yy)
    n, n1 = len(yy), int(yy.sum())
    w = np.where(yy == 1, n / (2 * n1), benign_mult * n / (2 * (n - n1)))   # balanced weight, benign x benign_mult
    return HistGradientBoostingClassifier(**p).fit(X.loc[rows, cols], yy, sample_weight=w)

def score(m, cols, rows):
    return pd.Series(np.round(m.predict_proba(X.loc[rows, cols])[:, 1], 3), index=X.index[rows])

def thr_each(s, yy, src_eal, src_tra):
    """lowest threshold (3 dp scores) with <= 5% benign flagged on EACH benign source separately"""
    ts = []
    for m in (src_eal & (yy == 0), src_tra & (yy == 0)):
        ben = np.sort(s[m].to_numpy())
        ts.append(next(float(x) for x in np.unique(ben) if (ben >= x).mean() <= TARGET))
    return max(ts)

def summarise(s, rows):
    """threshold, per-source benign flag rates and ealvaradob-phishing recall of scores s (indexed by row) on `rows`"""
    ss = s
    yy, e, t = y[ss.index], eal[ss.index], tra[ss.index]
    thr = thr_each(ss, yy, e, t)
    return {"threshold": thr, "benign tranco": float((ss[t & (yy == 0)] >= thr).mean()), "benign ealvaradob": float((ss[e & (yy == 0)] >= thr).mean()),
            "recall ealvaradob phishing": float((ss[e & (yy == 1)] >= thr).mean())}

def table(res):
    cols = ["candidate", "detail", "threshold", "benign tranco", "benign ealvaradob", "recall ealvaradob phishing", "val AUROC"]
    d = pd.DataFrame([{k: r.get(k, "") for k in cols} for r in res])
    cells = [cols] + [[f"{v:.3f}" if isinstance(v, float) else str(v) for v in r] for r in d.itertuples(index=False)]
    ls = ["| " + " | ".join(r) + " |" for r in cells]
    ls.insert(1, "|" + "|".join(" --- " for _ in cols) + "|")
    return "\n".join(ls)

C4_GRID = [(l, m, 1.0) for l in (7, 15, 31) for m in (20, 50, 100)] + [(l, 50, 5.0) for l in (7, 15, 31)]

if STAGE == "select":
    vs = vm.to_numpy()
    res = []
    def add(name, detail, cols, m):
        s = score(m, cols, vm)
        r = {"candidate": name, "detail": detail, **summarise(s, vm), "val AUROC": float(roc_auc_score(y[vm], s))}
        res.append(r)
        log(f"{name} {detail}: thr {r['threshold']:.3f} tra {r['benign tranco']:.3f} eal {r['benign ealvaradob']:.3f} recall {r['recall ealvaradob phishing']:.3f} auc {r['val AUROC']:.3f}")
        return r
    # shipped host-only head (reference only: its own 0.662 rule, val numbers; it is not a candidate)
    mh = fit(HOST, tr)
    sh = score(mh, HOST, vm)
    host_val = {"threshold(0.662)": 0.662, "benign tranco": float((sh[tra[vm]] >= 0.662).mean()), "benign ealvaradob": float((sh[eal[vm] & (y[vm] == 0)] >= 0.662).mean()),
                "recall ealvaradob phishing": float((sh[eal[vm] & (y[vm] == 1)] >= 0.662).mean()), "val AUROC": float(roc_auc_score(y[vm], sh))}
    log(f"host-only at 0.662 (val): {host_val}")
    add("C1", "round-1 model, per-source threshold", FEATS["C1"], fit(FEATS["C1"], tr))
    add("C2", "path-shape features", FEATS["C2"], fit(FEATS["C2"], tr))
    for k in (1.5, 2, 3):
        add("C3", f"C2, benign weight x{k}", FEATS["C2"], fit(FEATS["C2"], tr, benign_mult=k))
    c3 = [r for r in res if r["candidate"] == "C3"]
    best3 = max(c3, key=lambda r: (r["recall ealvaradob phishing"], -c3.index(r)))   # earliest on a tie (smaller weight = simpler)
    k3 = float(best3["detail"].split("x")[1])
    log(f"C3 best weight: x{k3}")
    # ---- C4: domain-grouped 5-fold CV on train+val over the 12 fixed configurations (selection rule on the pooled out-of-fold scores) ----
    tv = (tr | vm).to_numpy()
    idx = np.flatnonzero(tv)
    groups = df.loc[tv, "reg_domain"].to_numpy()
    cvres = []
    for (leaves, msl, l2) in C4_GRID:
        oof = pd.Series(np.nan, index=X.index[tv])
        for k, (a, b) in enumerate(GroupKFold(n_splits=5).split(idx, groups=groups)):
            rows_a = pd.Series(False, index=X.index); rows_a.iloc[idx[a]] = True
            rows_b = X.index[idx[b]]
            m = fit(FEATS["C2"], rows_a, benign_mult=k3, max_leaf_nodes=leaves, min_samples_leaf=msl, l2_regularization=l2, max_iter=500, early_stopping=True, n_iter_no_change=10)
            oof.loc[rows_b] = np.round(m.predict_proba(X.loc[rows_b, FEATS["C2"]])[:, 1], 3)
        assert oof.notna().all()
        sm = summarise(oof, tv)
        cvres.append({"leaves": leaves, "min_samples_leaf": msl, "l2": l2, **sm, "oof AUROC": float(roc_auc_score(y[tv], oof))})
        log(f"C4 cv leaves {leaves} msl {msl} l2 {l2}: {sm}")
    best4 = max(cvres, key=lambda r: (r["recall ealvaradob phishing"], -cvres.index(r)))   # earliest in grid order on a tie
    over4 = dict(max_leaf_nodes=best4["leaves"], min_samples_leaf=best4["min_samples_leaf"], l2_regularization=best4["l2"], max_iter=500, early_stopping=True, n_iter_no_change=10)
    m4 = fit(FEATS["C2"], tr, benign_mult=k3, **over4)
    r4 = add("C4", f"C3 x{k3} + leaves {best4['leaves']}, min leaf {best4['min_samples_leaf']}, l2 {best4['l2']} (CV)", FEATS["C2"], m4)
    order = {"C1": 1, "C2": 2, "C3": 3, "C4": 4}
    pool = [r for r in res if r["candidate"] != "C3"] + [best3]
    chosen = max(pool, key=lambda r: (r["recall ealvaradob phishing"], -order[r["candidate"]]))
    spec = {"candidate": chosen["candidate"], "detail": chosen["detail"], "threshold": chosen["threshold"], "features": "C1" if chosen["candidate"] == "C1" else "C2",
            "benign_mult": None if chosen["candidate"] in ("C1", "C2") else k3, "hgb_overrides": over4 if chosen["candidate"] == "C4" else {}}
    json.dump({"host_val": host_val, "candidates": res, "c4_cv": cvres, "chosen": spec, "top_tld": top, "n": {"train": int(tr.sum()), "val": int(vm.sum())}},
              open(OUTJ, "w"), indent=1)
    print(table(res)); print("chosen:", spec); print("host-only val:", host_val)
    log(f"wrote {OUTJ}")
    sys.exit(0)

# ============================== FINAL stage: the chosen candidate and host-only, scored on test and the feeds ONCE ==============================
sel = json.load(open(OUTJ))
spec = sel["chosen"]
assert top == sel["top_tld"]
cols = FEATS[spec["features"]]
chosen_m = fit(cols, tr, benign_mult=spec["benign_mult"], **spec["hgb_overrides"])
host_m = fit(HOST, tr)
op, uh = df["task"] == "openphish_heldout", df["task"] == "urlhaus_heldout"
opn = op & ~df["domain_conflict"]
allrows = tm | op | uh
S_new, S_host = score(chosen_m, cols, allrows), score(host_m, HOST, allrows)
thr_new = float(spec["threshold"])
assert abs(thr_new - thr_each(score(chosen_m, cols, vm), y[vm], eal[vm], tra[vm])) < 1e-9   # same val threshold as the selection stage
thr_host = 0.662
hp = df["has_path"].astype(bool)

def rates(s, thr):
    t = tm & (y == 0)
    return {"FPR tranco (test)": float((s[tm & tra] >= thr).mean()), "FPR ealvaradob benign (test)": float((s[tm & eal & (y == 0)] >= thr).mean()),
            "FPR benign test WITH a path": float((s[t & hp] >= thr).mean()), "FPR benign test WITHOUT a path": float((s[t & ~hp] >= thr).mean()),
            "recall ealvaradob phishing (test)": float((s[tm & (y == 1)] >= thr).mean()), "recall openphish (non-conflict)": float((s[opn] >= thr).mean()),
            "recall openphish (all)": float((s[op] >= thr).mean()), "recall urlhaus": float((s[uh] >= thr).mean()),
            "ealvaradob-only test AUROC": float(roc_auc_score(y[tm & eal], s[tm & eal])),
            "tranco-benign vs ealvaradob-phish test AUROC": float(roc_auc_score(y[tm & (tra | (eal & (y == 1)))], s[tm & (tra | (eal & (y == 1)))])),
            "test AUROC": float(roc_auc_score(y[tm], s[tm]))}
R_new, R_host = rates(S_new, thr_new), rates(S_host, thr_host)
gap = R_new["tranco-benign vs ealvaradob-phish test AUROC"] - R_new["ealvaradob-only test AUROC"]
gap_h = R_host["tranco-benign vs ealvaradob-phish test AUROC"] - R_host["ealvaradob-only test AUROC"]
imp = permutation_importance(chosen_m, X.loc[vm, cols], y[vm], scoring="roc_auc", n_repeats=3, random_state=SEED, n_jobs=1)
imp = pd.DataFrame({"AUROC drop when shuffled": imp.importances_mean}, index=cols).sort_values("AUROC drop when shuffled", ascending=False)
imp.index.name = "feature"
pcols = P12C if spec["features"] == "C1" else SHC
pm = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.1, max_leaf_nodes=31, l2_regularization=1.0, class_weight="balanced", early_stopping=False, random_state=SEED).fit(X.loc[tr, pcols], y[tr])
ps = pd.Series(pm.predict_proba(X.loc[tm, pcols])[:, 1], index=X.index[tm])
cross = tm & (tra | (eal & (y == 1)))
path_only = {"test AUROC": float(roc_auc_score(y[tm], ps)), "ealvaradob-only test AUROC": float(roc_auc_score(y[tm & eal], ps[tm & eal])),
             "tranco-benign vs ealvaradob-phish test AUROC": float(roc_auc_score(y[cross], ps[cross]))}
G = [("F1", "ealvaradob-only test AUROC >= 0.90", R_host["ealvaradob-only test AUROC"], R_new["ealvaradob-only test AUROC"], R_new["ealvaradob-only test AUROC"] >= 0.90),
     ("F2a", "FPR tranco test <= 0.05 and <= host + 0.01", R_host["FPR tranco (test)"], R_new["FPR tranco (test)"],
      R_new["FPR tranco (test)"] <= 0.05 and R_new["FPR tranco (test)"] <= R_host["FPR tranco (test)"] + 0.01),
     ("F2b", "FPR ealvaradob benign test <= 0.05 and <= host + 0.01", R_host["FPR ealvaradob benign (test)"], R_new["FPR ealvaradob benign (test)"],
      R_new["FPR ealvaradob benign (test)"] <= 0.05 and R_new["FPR ealvaradob benign (test)"] <= R_host["FPR ealvaradob benign (test)"] + 0.01),
     ("F3a", "ealvaradob phishing recall >= host + 0.10", R_host["recall ealvaradob phishing (test)"], R_new["recall ealvaradob phishing (test)"],
      R_new["recall ealvaradob phishing (test)"] >= R_host["recall ealvaradob phishing (test)"] + 0.10),
     ("F3b", "OpenPhish recall (non-conflict) >= host", R_host["recall openphish (non-conflict)"], R_new["recall openphish (non-conflict)"],
      R_new["recall openphish (non-conflict)"] >= R_host["recall openphish (non-conflict)"]),
     ("F3c", "URLhaus recall >= host - 0.02", R_host["recall urlhaus"], R_new["recall urlhaus"], R_new["recall urlhaus"] >= R_host["recall urlhaus"] - 0.02),
     ("F4a", "FPR benign test rows WITH a path <= 0.07", R_host["FPR benign test WITH a path"], R_new["FPR benign test WITH a path"], R_new["FPR benign test WITH a path"] <= 0.07),
     ("F4b", "cross-source AUROC - ealvaradob-only AUROC <= 0.03", gap_h, gap, gap <= 0.03),
     ("F4c", f"top val permutation importance < 0.15 (top: {imp.index[0]})", float("nan"), float(imp.iloc[0, 0]), float(imp.iloc[0, 0]) < 0.15)]
def md(d, index=True):
    d = d.reset_index() if index else d
    cells = [[str(c) for c in d.columns]] + [[f"{v:.3f}" if isinstance(v, (float, np.floating)) and not pd.isna(v) else ("" if pd.isna(v) else str(v)) for v in r] for r in d.itertuples(index=False)]
    ls = ["| " + " | ".join(r) + " |" for r in cells]
    ls.insert(1, "|" + "|".join(" --- " for _ in cells[0]) + "|")
    return "\n".join(ls)
gt = md(pd.DataFrame([{"gate": g, "test": d, "host-only": a, "chosen": b, "result": "PASS" if p else "FAIL"} for g, d, a, b, p in G]), index=False)
allpass = all(p for *_, p in G)
sel_tab = table(sel["candidates"]) if "candidates" in sel else ""
c4 = pd.DataFrame(sel["c4_cv"])
out = ["# Full-URL view, round 2 (decision D8, branch codex/url-full-v2)\n",
       "Generated by `src/url_full_gates_v2.py` (`select`, then `final`). The pre-registered rules are in the header of that script. Population A (the shipped head's own rows); "
       "host-only = the shipped head's refit at its C3 threshold 0.662 (reproduced to 0.001 in round 1). **No test or held-out-feed metric was computed before the `final` stage, "
       "and the `final` stage ran once**: the `select` stage fits and scores train, val and train+val cross-validation only.\n",
       "## 1. Candidates on val\n\nThreshold = lowest val threshold with <= 5% benign flagged on EACH benign source separately. Host-only at 0.662 on val: "
       f"tranco {sel['host_val']['benign tranco']:.3f}, ealvaradob benign {sel['host_val']['benign ealvaradob']:.3f}, ealvaradob phishing recall {sel['host_val']['recall ealvaradob phishing']:.3f}.\n\n" + sel_tab,
       f"\n\nSelection (fixed rule: highest val recall on ealvaradob phishing, ties to the simpler): **{spec['candidate']}** ({spec['detail']}), threshold {thr_new:.3f}.\n",
       "\n### C4 cross-validation (domain-grouped 5-fold on train+val, C3 weight x3, pooled out-of-fold scores)\n\n" + md(c4, index=False),
       f"\n## 2. Final gates (population A, test)\n\n**{'ALL PASS' if allpass else 'AT LEAST ONE FAILS'}**\n\n" + gt,
       "\n### Chosen vs host-only\n\n" + md(pd.DataFrame({"host-only (0.662)": R_host, f"{spec['candidate']} ({thr_new:.3f})": R_new})),
       f"\n### F4 fingerprint\n\nPermutation importance on val (3 repeats):\n\n" + md(imp.head(10)),
       "\nPath-features-only model (no host features):\n\n" + md(pd.DataFrame([path_only]), index=False),
       f"\nCross-source gap: chosen {gap:+.3f}, host-only {gap_h:+.3f}. Benign flag rate without a path: chosen {R_new['FPR benign test WITHOUT a path']:.3f}, host-only {R_host['FPR benign test WITHOUT a path']:.3f}; "
       f"with a path: chosen {R_new['FPR benign test WITH a path']:.3f}, host-only {R_host['FPR benign test WITH a path']:.3f}."]
open(OUTM, "w").write("\n".join(out) + "\n")
print(gt); print(md(pd.DataFrame({"host": R_host, "chosen": R_new}))); print(imp.head(8)); print(path_only); print("ALL PASS:", allpass)
log(f"wrote {OUTM}")
