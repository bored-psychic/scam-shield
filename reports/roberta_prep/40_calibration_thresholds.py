"""Step 3b/4: calibration, cut-offs, flag policy, meter, verdict tables.   EVERYTHING HERE IS validation (development).

Run:  .venv/bin/python -I -B reports/roberta_prep/40_calibration_thresholds.py <run_dir> <tld_cache_dir> <json_out>

Weights are fixed. The procedure is src/calibrate_text_head.py's (read first; it is NOT run or imported, because it calls realguard.guard_inputs, which
opens data/real/real_test_v1.csv). Reimplemented here: temperature T on val log-loss, finetune.thresholds on the calibrated val scores, the 2026-10-21
"Suspicious flag policy" against the app's TF-IDF baseline, meter ends = 1st/99th percentile of calibrated val scores. `thresholds` is extracted from
src/finetune.py by AST and executed WITHOUT importing finetune (so no realguard). The fitted T, cut-offs and meter ends reuse the validation split that
already chose the epoch and the saved cut-offs: they are in-sample development values, not independent evidence.
"""
import ast, hashlib, json, math, os, pathlib, sys

sys.dont_write_bytecode = True
ROOT = pathlib.Path("/Users/kiyo/scam-project")
OUT = ROOT / "reports/roberta_prep"
PKG = ROOT / "data/kaggle_upload/relabel_v1"
MURIL_REF = ROOT / "models/finetune/muril_len128_20261106T224613Z"
NEVER_IMPORT = {"realguard", "eval_real", "finetune", "calibrate_text_head", "intake_real", "intake_screens", "baseline_retrain_experiment", "relabel_retrain_experiment"}
PROTECTED = ("/data/real", "/data/collected", "/data/probe")


def audit(event, args):
    if event.startswith(("socket.", "http.client.")):
        raise PermissionError("network denied")
    if event == "import" and args and str(args[0]).split(".")[0] in NEVER_IMPORT:
        raise PermissionError(f"import of {args[0]} denied")
    if event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
        p = os.path.abspath(os.fsdecode(args[0]))
        if any(x in p for x in PROTECTED) or p.endswith(("/eval_real.py", "/realguard.py")):
            raise PermissionError("protected input denied")
        if event == "open" and len(args) > 1 and isinstance(args[1], str) and any(c in args[1] for c in "wax+"):
            if str(ROOT) in p and not p.startswith(str(OUT)):
                raise PermissionError("write inside the repo outside reports/roberta_prep denied")


sys.addaudithook(audit)

BINS = None


def main(run_dir, tld_cache, json_out):
    global BINS
    run_dir = pathlib.Path(run_dir)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TLDEXTRACT_CACHE=tld_cache)
    sys.path.insert(0, str(ROOT / "src"))
    import joblib
    import numpy as np, pandas as pd
    from scipy.optimize import minimize_scalar
    from sklearn.metrics import f1_score, recall_score, roc_auc_score
    from sklearn.model_selection import StratifiedGroupKFold
    import textprep
    from shield.core.lang import detect_lang
    from shield.core.risk import curve
    from shield.core.verdict import r3, level_of
    BINS = np.linspace(0, 1, 11)

    # ---- the one function taken from finetune.py (AST, not import)
    ft_src = (ROOT / "src/finetune.py").read_text(encoding="utf-8")
    ft_sha = hashlib.sha256(ft_src.encode()).hexdigest()
    assert ft_sha == "ef57651e7f495cbc7d69c28eff81de752aa4535858ba61cdf91b465455cd4e5c", "src/finetune.py is not the version Run A froze"
    fn = next(n for n in ast.parse(ft_src).body if isinstance(n, ast.FunctionDef) and n.name == "thresholds")
    assert {n.id for n in ast.walk(fn) if isinstance(n, ast.Name)} <= {"np", "f1_score", "recall_score", "y", "s", "grid", "t", "ok", "t_likely", "t_susp", "min", "max", "float", "int", "list", "range"} | {"zero_division"}
    ns = {"np": np, "f1_score": f1_score, "recall_score": recall_score}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "finetune.thresholds(reviewed)", "exec"), ns)
    thresholds = ns["thresholds"]
    res = {"label": "validation (development)", "finetune_py_sha256": ft_sha, "thresholds_function_source_sha256": hashlib.sha256(ast.get_source_segment(ft_src, fn).encode()).hexdigest()}

    def logit(p):
        p = np.clip(np.asarray(p, dtype=float), 1e-12, 1 - 1e-12)
        return np.log(p / (1 - p))

    def sigmoid(x):
        return 1 / (1 + np.exp(-x))

    def nll(y, p):
        p = np.clip(p, 1e-12, 1 - 1e-12)
        return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))

    def brier(y, p):
        return float(np.mean((p - y) ** 2))

    def reliability(y, p):
        idx = np.clip(np.digitize(p, BINS[1:-1]), 0, 9)
        rows, ece = [], 0.0
        for b in range(10):
            m = idx == b
            if m.any():
                ece += m.mean() * abs(p[m].mean() - y[m].mean())
            rows.append({"bin": f"[{BINS[b]:.1f}, {BINS[b + 1]:.1f}{']' if b == 9 else ')'}", "n": int(m.sum()), "mean_score": round(float(p[m].mean()), 4) if m.any() else None,
                         "scam_rate": round(float(y[m].mean()), 4) if m.any() else None})
        return rows, float(ece)

    def fit_T(y, z):
        r = minimize_scalar(lambda t: nll(y, sigmoid(z / t)), bounds=(0.05, 20), method="bounded", options={"xatol": 1e-6})
        assert r.success
        return float(r.x)

    def cm(y, pred):
        tp, fp = int(((y == 1) & pred).sum()), int(((y == 0) & pred).sum())
        fn_, tn = int(((y == 1) & ~pred).sum()), int(((y == 0) & ~pred).sum())
        return {"TP": tp, "FP": fp, "FN": fn_, "TN": tn, "recall": round(tp / (tp + fn_), 4) if tp + fn_ else None, "false_alarm_rate": round(fp / (fp + tn), 4) if fp + tn else None,
                "precision": round(tp / (tp + fp), 4) if tp + fp else None, "F1": round(2 * tp / (2 * tp + fp + fn_), 4) if 2 * tp + fp + fn_ else None}

    meta = json.loads((run_dir / "shield_meta.json").read_text())
    saved = (meta["threshold_suspicious"], meta["threshold_likely"])
    # ---- data (text only for the baseline policy and the router's language detector; never printed)
    cols = ["text_hash", "text", "split", "label", "label_orig", "source", "language", "cluster_id"]
    df = pd.read_csv(PKG / "messages.csv", usecols=cols, low_memory=False)
    val = df[df.split == "val"].reset_index(drop=True)
    del df
    pred = pd.read_csv(run_dir / "predictions_val.csv")
    val = val.merge(pred[["text_hash", "score", "label"]].rename(columns={"score": "raw", "label": "label_pred"}), on="text_hash", validate="one_to_one")
    assert len(val) == 5267 and (val.label == val.label_pred).all() and set(pred.split) == {"val"}
    y, raw = val.label.to_numpy(int), val.raw.to_numpy(float)
    raw32 = raw.astype(np.float32)
    en = (val.language == "english").to_numpy()
    jobs = en & (val.source == "fake_job_postings").to_numpy()
    nonjob = en & ~jobs
    sms = val.source.isin(["uci_sms_spam", "scam_ham_india"]).to_numpy()
    allv = np.ones(len(y), bool)
    slices = {"english": en, "job_posts": jobs, "english_non_job": nonjob, "sms_sources(uci_sms_spam+scam_ham_india)": sms, "all_validation": allv}
    res["slice_sizes"] = {k: {"rows": int(m.sum()), "scam": int(y[m].sum())} for k, m in slices.items()}
    # ---- A. numbers the owner quoted, recomputed from the cached Colab predictions
    res["reproduce_quoted"] = {"overall_F1_at_0.5": round(float(f1_score(y, raw >= .5)), 4), "english_F1_at_0.5": round(float(f1_score(y[en], raw[en] >= .5)), 4),
                               "english_AUROC": round(float(roc_auc_score(y[en], raw[en])), 4), "english_at_0.5": cm(y[en], raw[en] >= .5), "job_posts_at_0.5": cm(y[jobs], raw[jobs] >= .5),
                               "owner_quoted_english_at_0.5": {"TN": 4068, "FP": 36, "FN": 52, "TP": 1009}, "owner_quoted_jobs_at_0.5": {"caught": 35, "missed": 21, "genuine_flagged": 13}}
    ref = pd.read_csv(MURIL_REF / "predictions_val.csv")
    ref = val[["text_hash", "label", "language"]].merge(ref[["text_hash", "score"]], on="text_hash", validate="one_to_one")
    re_ = (ref.language == "english").to_numpy()
    res["reference_muril_corrected_labels_english"] = {"F1_at_0.5": round(float(f1_score(ref.label[re_], ref.score[re_] >= .5)), 4), "AUROC": round(float(roc_auc_score(ref.label[re_], ref.score[re_])), 4)}
    # ---- B. thresholds reproduce
    rec64, rec32 = thresholds(y, raw), thresholds(y, raw32)
    res["thresholds_recreated"] = {"saved": list(saved), "float64_scores": list(rec64), "float32_scores": list(rec32), "float32_equal_saved_exactly": list(rec32) == list(saved),
                                   "float64_max_abs_diff": float(max(abs(a - b) for a, b in zip(rec64, saved))), "rule": meta["thresholds_chosen_on"]}
    # ---- C. temperature, three calibration populations (the app's procedure = all validation rows)
    langs = np.array([detect_lang(t) for t in val.text])
    router_en = langs == "en"
    z = logit(raw)
    T_all, T_en, T_router_en = fit_T(y, z), fit_T(y[en], z[en]), fit_T(y[router_en], z[router_en])
    res["temperature"] = {"all_validation(app procedure)": T_all, "english_label": T_en, "router_en": T_router_en, "router_en_rows": int(router_en.sum())}
    # exact logits from the local FP32 re-score (no float32 saturation near 0 / 1), if step 3a has run
    loc_path = OUT / "30_local_fp32_val_scores.csv"
    loc = pd.read_csv(loc_path) if loc_path.exists() else None
    if loc is not None:
        loc = val[["text_hash"]].merge(loc, on="text_hash", validate="one_to_one")
        res["temperature"]["from_local_fp32_logits_all_validation"] = fit_T(y, loc.logit_diff_local.to_numpy())
    T = T_all
    cal = sigmoid(z / T)
    # cross-fit: T fitted on 4 of 5 cluster-disjoint folds, scored on the fifth (how much does fitting T on the same rows flatter it?)
    oof = np.zeros(len(y))
    folds = StratifiedGroupKFold(5, shuffle=True, random_state=42).split(y, y, val.cluster_id.to_numpy())
    Ts = []
    for tr, te in folds:
        t = fit_T(y[tr], z[tr])
        Ts.append(t)
        oof[te] = sigmoid(z[te] / t)
    res["cross_fit_temperature"] = {"fold_T": Ts, "nll_in_sample": nll(y, cal), "nll_cross_fit": nll(y, oof), "brier_in_sample": brier(y, cal), "brier_cross_fit": brier(y, oof), "nll_raw": nll(y, raw)}
    # ---- D. cut-offs under the app's rule + the 2026-10-21 Suspicious flag policy
    cal_rule = thresholds(y, cal.astype(np.float32).astype(float))
    cal_rule64 = thresholds(y, cal)
    mapped = tuple(float(sigmoid(logit(t) / T)) for t in saved)

    def levels(s, lo, hi):
        return (s >= lo).astype(int) + (s >= hi).astype(int)

    lv_raw = levels(raw, *saved)
    same = lv_raw == levels(cal, *cal_rule64)
    same_r3 = lv_raw == levels(np.round(cal, 3), r3(cal_rule64[0]), r3(cal_rule64[1]))
    res["calibrated_cutoffs"] = {"mapped_saved_through_T": list(mapped), "rule_on_calibrated_val(float64)": list(cal_rule64), "rule_on_calibrated_val(float32)": list(cal_rule),
                                 "val_levels_differing_vs_raw_pair": int((~same).sum()), "val_levels_differing_after_3dp_rounding": int((~same_r3).sum())}
    base = joblib.load(ROOT / "models/text_baseline.joblib")
    assert base["textprep"]["url_token"] == textprep.URL_TOKEN
    bscore = base["model"].predict_proba(base["vectorizer"].transform([textprep.model_text(t) for t in val.text]))[:, 1]
    b_t = (base["threshold_suspicious"], base["threshold_likely"])

    def flag_stats(yy, s, lo, m=None):
        m = np.ones(len(yy), bool) if m is None else m
        yy, s = yy[m], s[m]
        return float((s[yy == 0] >= lo).mean()), int((s[yy == 0] >= lo).sum()), float((s[yy == 1] >= lo).mean())

    out_policy = {}
    t_susp_used, policy_text = cal_rule64[0], "not needed: RoBERTa flags no more val benign messages than the baseline; the rule's cut-off is kept"
    for name, m in (("all_validation", allv), ("english", en)):
        b_rate, b_n, b_rec = flag_stats(y, bscore, b_t[0], m)
        r_rate, r_n, r_rec = flag_stats(y, cal, cal_rule64[0], m)
        out_policy[name] = {"baseline": {"cutoffs": list(b_t), "benign_flag_rate": round(b_rate, 5), "benign_flagged": b_n, "benign_rows": int((y[m] == 0).sum()), "scam_recall_at_suspicious": round(b_rec, 4)},
                            "roberta_rule_cutoff": {"suspicious": cal_rule64[0], "benign_flag_rate": round(r_rate, 5), "benign_flagged": r_n, "scam_recall_at_suspicious": round(r_rec, 4)}}
    b_rate = flag_stats(y, bscore, b_t[0])[0]
    if flag_stats(y, cal, cal_rule64[0])[0] > b_rate:  # the app's rule (calibrate_text_head.py lines 160-165), verbatim logic
        ben = np.sort(cal[y == 0])[::-1]
        k = int(math.floor(b_rate * len(ben)))
        t_susp_used = min(float((ben[k - 1] + ben[k]) / 2) if k else float(ben[0]) + 1e-9, cal_rule64[1])
        policy_text = f"applied: suspicious cut-off raised from {cal_rule64[0]:.4f} to {t_susp_used:.4f}"
    cal_t = (t_susp_used, cal_rule64[1])
    p_rate, p_n, p_rec = flag_stats(y, cal, cal_t[0])
    res["flag_policy"] = {"per_slice": out_policy, "policy_outcome": policy_text, "cutoffs_used": list(cal_t), "benign_flag_rate_used": round(p_rate, 5), "benign_flagged_used": p_n, "recall_used": round(p_rec, 4),
                          "note": "baseline = models/text_baseline.joblib (splits-v1 fit, original labels) scored on the corrected-label val; its benign set therefore contains the 91 relabelled rows it still calls scam"}
    # ---- E. meter ends and meter distribution
    zc = z / T
    p0, p100 = float(sigmoid(np.percentile(zc, 1))), float(sigmoid(np.percentile(zc, 99)))
    lo3, hi3 = r3(cal_t[0]), r3(cal_t[1])
    assert 0 < p0 < lo3 < hi3 < p100 < 1
    meter = np.array([math.floor(curve(r3(p), lo3, hi3, (p0, p100)) + 0.5) for p in cal])
    res["meter"] = {"meter_p0": p0, "meter_p100": p100, "rule": "1st / 99th percentile of the calibrated val scores", "cutoffs_3dp": [lo3, hi3],
                    "bands_0_29_30_69_70_100": [int((meter <= 29).sum()), int(((meter >= 30) & (meter <= 69)).sum()), int((meter >= 70).sum())],
                    "tens_histogram": np.histogram(meter, bins=[0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 101])[0].tolist(),
                    "meter_at_calibrated_p": {str(p): math.floor(curve(p, lo3, hi3, (p0, p100)) + 0.5) for p in (0.01, 0.03, 0.06, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 0.95, 0.99)}}
    # ---- F. raw vs calibrated quality
    q = {}
    for name, m in slices.items():
        if len(set(y[m])) < 2:
            continue
        r0, e0 = reliability(y[m], raw[m])
        r1, e1 = reliability(y[m], cal[m])
        q[name] = {"n": int(m.sum()), "scam": int(y[m].sum()), "auroc": round(float(roc_auc_score(y[m], raw[m])), 5),
                   "raw": {"log_loss": round(nll(y[m], raw[m]), 5), "brier": round(brier(y[m], raw[m]), 5), "ece10": round(e0, 5), "reliability": r0},
                   "calibrated_T_all_val": {"log_loss": round(nll(y[m], cal[m]), 5), "brier": round(brier(y[m], cal[m]), 5), "ece10": round(e1, 5), "reliability": r1}}
    res["quality"] = q
    # ---- G. threshold policies: English overall and job posts separately (and the other slices), for "Suspicious or above" and "Likely scam"
    dev_grid = np.unique(raw[en])
    f1s = np.array([2 * ((y[en] == 1) & (raw[en] >= t)).sum() / (2 * ((y[en] == 1) & (raw[en] >= t)).sum() + ((y[en] == 0) & (raw[en] >= t)).sum() + ((y[en] == 1) & (raw[en] < t)).sum()) for t in dev_grid])
    best = float(dev_grid[int(np.argmax(f1s))])
    res["dev_only_f1_cutoff"] = {"owner_quoted": 0.5711837, "english_argmax_over_all_unique_scores": best, "english_F1_at_argmax": round(float(f1s.max()), 5), "english_F1_at_owner_quoted": round(float(f1_score(y[en], raw[en] >= .5711837)), 5),
                                 "candidates_searched": int(len(dev_grid)), "note": "argmax of F1 over every distinct English val score = the best of ~%d in-sample choices: optimistic by construction" % len(dev_grid)}
    # the recommended pair, expressed in raw space for table building (same decisions: T is monotone); asserted below
    raw_of = lambda c: float(sigmoid(logit(c) * T))
    rec_pair_cal = cal_t
    rec_pair_raw = (raw_of(rec_pair_cal[0]), raw_of(rec_pair_cal[1]))
    policies = {"saved_raw(finetune rule on raw val)": (saved, raw, saved), "single_0.5": ((0.5, 0.5), raw, (0.5, 0.5)),
                "recommended(app rule + flag policy, calibrated space)": (rec_pair_cal, cal, rec_pair_cal), "dev_only_F1_cutoff_0.5711837_single": ((0.5711837, 0.5711837), raw, (0.5711837, 0.5711837))}
    res["recommended_pair"] = {"calibrated": list(rec_pair_cal), "raw_equivalent": list(rec_pair_raw), "T": T}
    table = {}
    for pname, (pair, s, _) in policies.items():
        table[pname] = {"pair": list(pair)}
        for sname, m in slices.items():
            lvl = levels(s, *pair)
            table[pname][sname] = {"suspicious_or_above": cm(y[m], s[m] >= pair[0]), "likely_scam": cm(y[m], s[m] >= pair[1]),
                                   "verdict_counts_by_label": {"no_warning": {"genuine": int(((lvl == 0) & (y == 0) & m).sum()), "scam": int(((lvl == 0) & (y == 1) & m).sum())},
                                                               "suspicious": {"genuine": int(((lvl == 1) & (y == 0) & m).sum()), "scam": int(((lvl == 1) & (y == 1) & m).sum())},
                                                               "likely_scam": {"genuine": int(((lvl == 2) & (y == 0) & m).sum()), "scam": int(((lvl == 2) & (y == 1) & m).sum())}}}
    res["policy_tables"] = table
    # decisions identical between the calibrated recommended pair and its raw equivalent
    assert (levels(cal, *rec_pair_cal) == levels(raw, *rec_pair_raw)).sum() >= len(y) - 2, "monotone map should keep levels (allowing float edge cases)"
    res["recommended_levels_equal_raw_equivalent_rows"] = int((levels(cal, *rec_pair_cal) == levels(raw, *rec_pair_raw)).sum())
    # sweep: how the two cut-offs interact (English, job posts, non-job English)
    sweep = {"suspicious_sweep": {}, "likely_sweep": {}}
    for t in (0.1, 0.2, 0.3, 0.374138, 0.4, 0.5, 0.6, 0.7):
        sweep["suspicious_sweep"][str(t)] = {n: cm(y[m], raw[m] >= t) for n, m in (("english", en), ("job_posts", jobs), ("english_non_job", nonjob))}
    for t in (0.5, 0.6, 0.7, 0.8, 0.872381, 0.9, 0.95, 0.98):
        sweep["likely_sweep"][str(t)] = {n: cm(y[m], raw[m] >= t) for n, m in (("english", en), ("job_posts", jobs), ("english_non_job", nonjob))}
    res["sweep_raw_space"] = sweep
    # per-source errors at the recommended pair, English
    persrc = {}
    for s, g in val[en].groupby("source"):
        m = (val.source == s).to_numpy() & en
        persrc[s] = {"rows": int(m.sum()), "scam": int(y[m].sum()), "suspicious_or_above": cm(y[m], cal[m] >= rec_pair_cal[0]), "likely_scam": cm(y[m], cal[m] >= rec_pair_cal[1])}
    res["per_source_english_at_recommended_pair"] = persrc
    # ---- H. cluster bootstrap (cluster_id) of F1 differences between cut-offs, English
    def boot(mask, thr, B=2000, seed=20261117):
        idx = np.flatnonzero(mask)
        yy, ss = y[idx], raw[idx]
        _, inv = np.unique(val.cluster_id.to_numpy()[idx], return_inverse=True)
        G = inv.max() + 1
        pc = {n: {"tp": np.bincount(inv, ((ss >= t) & (yy == 1)).astype(float), G), "fp": np.bincount(inv, ((ss >= t) & (yy == 0)).astype(float), G),
                  "fn": np.bincount(inv, ((ss < t) & (yy == 1)).astype(float), G)} for n, t in thr.items()}
        rng = np.random.default_rng(seed)
        f1 = {n: [] for n in thr}
        for _ in range(B):
            w = np.bincount(rng.integers(G, size=G), minlength=G).astype(float)
            for n in thr:
                tp, fp, fn_ = ((w * pc[n][k]).sum() for k in ("tp", "fp", "fn"))
                f1[n].append(2 * tp / (2 * tp + fp + fn_))
        out = {"clusters": int(G), "draws": B}
        base_n = next(iter(thr))
        for n in thr:
            a = np.array(f1[n])
            out[n] = {"F1_mean": round(float(a.mean()), 4), "F1_95ci": [round(float(np.percentile(a, 2.5)), 4), round(float(np.percentile(a, 97.5)), 4)]}
            if n != base_n:
                d = a - np.array(f1[base_n])
                out[n]["F1_minus_%s" % base_n] = {"mean": round(float(d.mean()), 4), "95ci": [round(float(np.percentile(d, 2.5)), 4), round(float(np.percentile(d, 97.5)), 4)]}
        return out
    thr = {"t0.5": 0.5, "t0.5711837(dev-only)": 0.5711837, "saved_likely": saved[1], "saved_suspicious": saved[0]}
    res["bootstrap_F1_english"] = boot(en, thr)
    res["bootstrap_F1_job_posts"] = boot(jobs, thr)
    # ---- I. fixed-weights sensitivity: local FP32 scores through the SAME cut-offs
    if loc is not None:
        ls = loc.score_local_fp32.to_numpy()
        lc = sigmoid(logit(ls) / T)
        rec_levels_col = levels(cal, *rec_pair_cal)
        rec_levels_loc = levels(lc, *rec_pair_cal)
        res["local_fp32_sensitivity"] = {"rows_with_different_verdict_level_vs_colab_scores": int((rec_levels_col != rec_levels_loc).sum()),
                                         "by_label": {int(k): int(v) for k, v in pd.Series(y[rec_levels_col != rec_levels_loc]).value_counts().items()},
                                         "english_at_recommended_pair_local": {"suspicious_or_above": cm(y[en], lc[en] >= rec_pair_cal[0]), "likely_scam": cm(y[en], lc[en] >= rec_pair_cal[1])},
                                         "job_posts_at_recommended_pair_local": {"suspicious_or_above": cm(y[jobs], lc[jobs] >= rec_pair_cal[0]), "likely_scam": cm(y[jobs], lc[jobs] >= rec_pair_cal[1])}}
    # ---- J. proposal files (NOT written into any bundle)
    block = {"fit_on": "val", "method": "temperature scaling, score = sigmoid(logit(softmax P(scam)) / T), T minimises val log-loss", "temperature": T,
             "threshold_suspicious": cal_t[0], "threshold_likely": cal_t[1],
             "thresholds_rule": "finetune.thresholds on the calibrated val scores; suspicious capped so val benign flags <= the app baseline's",
             "suspicious_policy": policy_text, "meter_p0": p0, "meter_p100": p100, "meter_ends_rule": "1st / 99th percentile of the calibrated val scores",
             "val_rows": int(len(y)), "fitted_utc": "PROPOSAL 2026-11-17 (not applied)", "report": "reports/roberta_prep/40_calibration.json"}
    res["proposed_calibration_block"] = block
    pathlib.Path(json_out).write_text(json.dumps(res, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)) + "\n")
    short = {k: res[k] for k in ("reproduce_quoted", "reference_muril_corrected_labels_english", "thresholds_recreated", "temperature", "cross_fit_temperature", "calibrated_cutoffs", "flag_policy", "meter", "dev_only_f1_cutoff", "recommended_pair", "recommended_levels_equal_raw_equivalent_rows")}
    print(json.dumps(short, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


if __name__ == "__main__":
    main(*sys.argv[1:4])
