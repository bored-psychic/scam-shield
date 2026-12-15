import os, sys, time
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import roc_auc_score
from url_features import host_features, path_features

# Pre-registered gates for replacing the host-only URL head by the full-URL view (decision D8, 2026-11-18, branch codex/url-full).
# Mirrors the population, features and fit of src/url_head.py exactly (same data/final/urls.csv, same hyper-parameters, seed 0) and
# checks that it reproduces the shipped host-only scores in data/final/url_preds.csv before it says anything about the full view.
# Writes reports/url_full_gates.md only: no model, no url_preds.csv. Strings only, nothing is fetched (CLAUDE.md rule 8).
#   python src/url_full_gates.py
#
# The gate numbers, fixed BEFORE the first run (not changed afterwards):
#   Flag threshold of each view = the lowest val threshold with <= 5% of val benign rows (phishing_vs_benign) flagged, scores rounded
#   to 3 decimals as the app compares them (decision C3, scripts/eval_live_links.py url_val_threshold). The host-only view must give 0.662.
#   G1  full ealvaradob-only test AUROC >= host-only + 0.05
#   G2  benign false-flag rate at each view's own threshold, on tranco test and on ealvaradob benign test: full <= host-only (at 0.662), both
#   G3  OpenPhish recall (non-conflict rows) full >= host - 0.05;  URLhaus recall full >= host - 0.02
#   G4  fingerprint: (a) permutation importance of the full model on val (AUROC drop when one feature is shuffled, 3 repeats, as in
#       url_head.py): the top feature, of ANY kind (the strict reading), must drop AUROC by < 0.15; the top path / length feature is
#       reported too. (b) cross-source AUROC (tranco benign vs ealvaradob phishing) minus ealvaradob-only AUROC <= 0.03.
#       (c) a path-and-query-only model's AUROC is reported (no pass line). Also reported: the whole path block shuffled together.
#   G5  (chips and golden suite, both heads) is checked by the tests after integration, not here.
# POPULATIONS (decided after the first run showed that a host-only refit on today's urls.csv does NOT reproduce the shipped head; the gate
# lines above were not touched). models/url_head.joblib was fit before the gambling_spam relabelling (CLAUDE.md: "the URL head was not retrained"),
# so its population has 127 more benign rows (123 domains later relabelled gambling_spam, 4 pending_review) than url_head.py selects today.
#   A (the verdict): exactly the shipped head's rows, read from data/final/url_preds.csv (task column). The host-only refit must reproduce the
#     shipped scores (checked below); the full view is trained on the same rows, so the comparison is like-for-like and the host-only reference is
#     the shipped head at its C3 threshold 0.662.
#   B (sensitivity only, never decides): url_head.py's current population (gambling_spam and pending rows excluded).
OUT = "reports/url_full_gates.md"
SEED, TARGET_VAL_FPR = 0, 0.05
PREDS = "data/final/url_preds.csv"

def log(m):
    print(m, file=sys.stderr, flush=True)

df = pd.read_csv("data/final/urls.csv", low_memory=False)
t0 = time.time()
H = pd.DataFrame([host_features(h, r) for h, r in zip(df["host"], df["reg_domain"])], index=df.index)
P = pd.DataFrame([path_features(u) for u in df["url_noscheme"]], index=df.index)
log(f"features: {time.time() - t0:.0f}s")

df["task"] = np.select([df["label"] == "gambling_spam", df["provenance"] == "pending_review",
                        df["source"].isin(["ealvaradob", "tranco"]) & ~df["domain_conflict"], df["source"] == "openphish", df["source"] == "urlhaus"],
                       ["excluded_gambling_spam", "excluded_pending_review", "phishing_vs_benign", "openphish_heldout", "urlhaus_heldout"], "excluded_domain_conflict")
pr = pd.read_csv(PREDS)
key = df["url"] + "\x00" + df["source"]
assert not key.duplicated().any()
old_task = key.map(dict(zip(pr["url"] + "\x00" + pr["source"], pr["task"])))   # NaN for rows added after the shipped head was fit
sp = df["split"].astype(str)
y = (df["label"] == "phishing").astype(int)
HOST = ["host_len", "n_labels", "subdomain_depth", "n_hyphens", "n_digits", "digit_ratio", "host_entropy", "reg_label_len",
        "reg_label_entropy", "longest_label", "has_ip", "punycode", "non_ascii", "n_suspicious_host", "brand_token_offsite",
        "brand_substr_offsite", "brand_min_dist", "tld_code"]
PATH = list(P.columns)
VIEWS = {"host": (HOST, ["tld_code"]), "full": (HOST + PATH, ["tld_code"]), "path_only": (PATH, [])}
eal, tra = df["source"] == "ealvaradob", df["source"] == "tranco"
op, uh = df["task"] == "openphish_heldout", df["task"] == "urlhaus_heldout"   # same rows in A and B (checked by the identity block)

def thr_5pct(s, vm):
    ben = np.sort(s[vm & (y == 0)].to_numpy())
    return next(float(x) for x in np.unique(ben) if (ben >= x).mean() <= TARGET_VAL_FPR)

def thr_high(s, vm):
    sv, yv = s[vm], y[vm]
    grid = [t for t in np.unique(np.quantile(sv, np.linspace(0.01, 0.999, 300))) if yv[sv >= t].mean() >= 0.95]
    return float(min(grid)) if grid else float("inf")

def evaluate(base, tag):
    tr, vm, tm = base & (sp == "train"), base & (sp == "val"), base & (sp == "test")
    Xp = pd.concat([H.copy(), P], axis=1)
    top = Xp.loc[tr, "tld"].value_counts().head(40).index.tolist()
    Xp["tld_code"] = Xp["tld"].map({t: i for i, t in enumerate(top)}).fillna(len(top)).astype(int)
    def fit(cols, cats):
        m = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.1, max_leaf_nodes=31, l2_regularization=1.0, class_weight="balanced",
                                           early_stopping=False, categorical_features=[cols.index(c) for c in cats] or None, random_state=SEED)
        return m.fit(Xp.loc[tr, cols], y[tr])
    models, S = {}, {}
    for k, (cols, cats) in VIEWS.items():
        log(f"[{tag}] fit {k}")
        models[k] = fit(cols, cats)
        S[k] = pd.Series(np.round(models[k].predict_proba(Xp[cols])[:, 1], 3), index=df.index)   # 3 decimals, as the app compares
    auc = lambda s, m: roc_auc_score(y[m], s[m])
    cross = tm & (tra | (eal & (y == 1)))
    rows = {}
    for k in ("host", "full"):
        s, t = S[k], thr_5pct(S[k], vm)
        rows[k] = {"threshold (<=5% val benign)": t, "val benign flagged": float((s[vm & (y == 0)] >= t).mean()), "val recall": float((s[vm & (y == 1)] >= t).mean()),
                   "threshold_high (val precision >= 0.95)": thr_high(s, vm),
                   "val AUROC": auc(s, vm), "test AUROC": auc(s, tm), "ealvaradob-only test AUROC": auc(s, tm & eal), "tranco-benign vs ealvaradob-phish AUROC": auc(s, cross),
                   "FPR tranco (test)": float((s[tm & tra] >= t).mean()), "FPR ealvaradob benign (test)": float((s[tm & eal & (y == 0)] >= t).mean()),
                   "recall ealvaradob phish (test)": float((s[tm & (y == 1)] >= t).mean()),
                   "recall openphish (non-conflict)": float((s[op & ~df["domain_conflict"]] >= t).mean()), "recall openphish (all)": float((s[op] >= t).mean()),
                   "recall urlhaus": float((s[uh] >= t).mean()), "n openphish non-conflict": int((op & ~df["domain_conflict"]).sum()), "n urlhaus": int(uh.sum())}
    H_, F_ = rows["host"], rows["full"]
    cols_f = VIEWS["full"][0]
    imp = permutation_importance(models["full"], Xp.loc[vm, cols_f], y[vm], scoring="roc_auc", n_repeats=3, random_state=SEED, n_jobs=1)
    imp = pd.DataFrame({"AUROC drop when shuffled": imp.importances_mean}, index=cols_f).sort_values("AUROC drop when shuffled", ascending=False)
    imp.index.name = "feature"
    top_any, top_path = imp.index[0], imp.loc[PATH].index[0]
    rng = np.random.RandomState(SEED)
    Xv = Xp.loc[vm, cols_f].copy()
    full_val = roc_auc_score(y[vm], models["full"].predict_proba(Xv)[:, 1])
    drops = []
    for _ in range(3):
        Xs = Xv.copy()
        Xs[PATH] = Xv[PATH].to_numpy()[rng.permutation(len(Xv))]
        drops.append(roc_auc_score(y[vm], models["full"].predict_proba(Xs)[:, 1]))
    block_drop = float(full_val - np.mean(drops))
    path_only = {"val AUROC": auc(S["path_only"], vm), "test AUROC": auc(S["path_only"], tm), "ealvaradob-only test AUROC": auc(S["path_only"], tm & eal),
                 "tranco-benign vs ealvaradob-phish test AUROC": auc(S["path_only"], cross)}
    gap = F_["tranco-benign vs ealvaradob-phish AUROC"] - F_["ealvaradob-only test AUROC"]
    gap_host = H_["tranco-benign vs ealvaradob-phish AUROC"] - H_["ealvaradob-only test AUROC"]
    G = [("G1", "ealvaradob-only test AUROC, full >= host + 0.05", H_["ealvaradob-only test AUROC"], F_["ealvaradob-only test AUROC"],
          F_["ealvaradob-only test AUROC"] >= H_["ealvaradob-only test AUROC"] + 0.05),
         ("G2a", "FPR tranco test at own threshold, full <= host", H_["FPR tranco (test)"], F_["FPR tranco (test)"], F_["FPR tranco (test)"] <= H_["FPR tranco (test)"]),
         ("G2b", "FPR ealvaradob benign test at own threshold, full <= host", H_["FPR ealvaradob benign (test)"], F_["FPR ealvaradob benign (test)"],
          F_["FPR ealvaradob benign (test)"] <= H_["FPR ealvaradob benign (test)"]),
         ("G3a", "OpenPhish recall (non-conflict), full >= host - 0.05", H_["recall openphish (non-conflict)"], F_["recall openphish (non-conflict)"],
          F_["recall openphish (non-conflict)"] >= H_["recall openphish (non-conflict)"] - 0.05),
         ("G3b", "URLhaus recall, full >= host - 0.02", H_["recall urlhaus"], F_["recall urlhaus"], F_["recall urlhaus"] >= H_["recall urlhaus"] - 0.02),
         ("G4a", f"top permutation importance of the full model < 0.15 (top: {top_any})", float("nan"), float(imp.iloc[0, 0]), float(imp.iloc[0, 0]) < 0.15),
         ("G4b", "cross-source AUROC minus ealvaradob-only AUROC <= 0.03 (host-only value shown for reference)", gap_host, gap, gap <= 0.03)]
    return dict(S=S, rows=rows, imp=imp, top_any=top_any, top_path=top_path, block_drop=block_drop, path_only=path_only, gap=gap, gap_host=gap_host,
                G=G, n=dict(train=int(tr.sum()), val=int(vm.sum()), test=int(tm.sum())), top_tld=top)

baseA = old_task == "phishing_vs_benign"
baseB = df["task"] == "phishing_vs_benign"
RA = evaluate(baseA, "A")
S = RA["S"]
# ---- identity check: the host-only refit on population A must reproduce the shipped scores (url_preds.csv score_host) ----
chk = pd.DataFrame({"old": np.round(pr.set_index(pr["url"] + "\x00" + pr["source"])["score_host"], 3)}).join(pd.Series(S["host"].to_numpy(), index=key, name="new"), how="inner")
dd = (chk["old"] - chk["new"]).abs()
ident = {"rows in url_preds.csv": len(pr), "rows matched by (url, source)": len(chk), "population A rows (train / val / test)": f"{RA['n']['train']} / {RA['n']['val']} / {RA['n']['test']}",
         "max |score_host(url_preds, 3 dp) - score_host(refit here)|": float(dd.max()), "rows differing by more than 0.002": int((dd > 0.002).sum()),
         "openphish / urlhaus rows identical in A and B": bool(((old_task == "openphish_heldout") == op).all() and ((old_task == "urlhaus_heldout") == uh).all())}
log(f"identity: {ident}")
RB = evaluate(baseB, "B")

def md(d, index=True):
    d = d.reset_index() if index else d
    cells = [[str(c) for c in d.columns]] + [[f"{v:.3f}" if isinstance(v, (float, np.floating)) and not pd.isna(v) else ("" if pd.isna(v) else str(v)) for v in r]
                                             for r in d.itertuples(index=False)]
    lines = ["| " + " | ".join(r) + " |" for r in cells]
    lines.insert(1, "|" + "|".join(" --- " for _ in cells[0]) + "|")
    return "\n".join(lines)

def gate_table(R):
    return md(pd.DataFrame([{"gate": g, "test": d, "host-only": a, "full URL": b, "result": "PASS" if p else "FAIL"} for g, d, a, b, p in R["G"]]), index=False)

all_pass = all(p for *_, p in RA["G"])
all_pass_B = all(p for *_, p in RB["G"])
out = ["# Full-URL view: pre-registered gates (decision D8)\n",
       "Generated by `src/url_full_gates.py` on branch `codex/url-full`. Same features, hyper-parameters and seed as `src/url_head.py`; scores rounded to "
       "3 decimals as the app compares them. Each view's flag threshold is the lowest val threshold with <= 5% of val benign rows flagged (decision C3). The gates "
       "were fixed before the first run (see the header of the script) and are not changed after seeing the numbers. **The verdict is population A** (the shipped "
       "head's own rows); B is a sensitivity check.\n",
       "## Reproduction of the shipped host-only head (population A)\n\n" + "\n".join(f"- {k}: {v}" for k, v in ident.items()) +
       f"\n- host-only threshold here: {RA['rows']['host']['threshold (<=5% val benign)']:.3f} (decision C3 says 0.662)\n",
       f"## Gates, population A: **{'ALL PASS' if all_pass else 'AT LEAST ONE FAILS'}**\n\n" + gate_table(RA),
       "\n### Both views side by side (A)\n\n" + md(pd.DataFrame(RA["rows"]).T.rename_axis("view")),
       "\n### G4 fingerprint check (A)\n\n"
       f"Permutation importance of the full model on val (3 repeats; one feature shuffled at a time). Top feature: `{RA['top_any']}` ({RA['imp'].iloc[0, 0]:.3f}); "
       f"top path / length feature: `{RA['top_path']}` ({RA['imp'].loc[RA['top_path'], 'AUROC drop when shuffled']:.3f}). The whole path block (12 columns) shuffled together "
       f"drops val AUROC by {RA['block_drop']:.3f}.\n\n" + md(RA["imp"].head(15)),
       "\nPath-and-query-only model (12 path features, no host features):\n\n" + md(pd.DataFrame([RA["path_only"]]), index=False),
       f"\nCross-source gap (tranco-benign vs ealvaradob-phish AUROC minus ealvaradob-only AUROC): full {RA['gap']:+.3f}, host-only {RA['gap_host']:+.3f}.",
       f"\n## Sensitivity, population B (url_head.py's current population, host-only refit: not the shipped head); gates on B would be: {'ALL PASS' if all_pass_B else 'AT LEAST ONE FAILS'}\n\n"
       + gate_table(RB) + "\n\n" + md(pd.DataFrame(RB["rows"]).T.rename_axis("view")) + "\n\n" +
       f"B: top permutation feature `{RB['top_any']}` ({RB['imp'].iloc[0, 0]:.3f}), path block shuffled drops val AUROC by {RB['block_drop']:.3f}; path-only test AUROC {RB['path_only']['test AUROC']:.3f}; "
       f"cross-source gap full {RB['gap']:+.3f}."]
os.makedirs("reports", exist_ok=True)
open(OUT, "w").write("\n".join(out) + "\n")
print(gate_table(RA)); print(md(pd.DataFrame(RA["rows"]).T.rename_axis("view")))
print("path-only", RA["path_only"], "block drop", RA["block_drop"], "top path", RA["top_path"])
print(ident); print("B:", all_pass_B); print(gate_table(RB))
log(f"wrote {OUT}; all pass (A) = {all_pass}")
