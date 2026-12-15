"""Step 5/6: does the candidate fit the app's text-head contract UNCHANGED, and what would language routing do?   validation (development) + invented text only.

Run:  .venv/bin/python -I -B reports/roberta_prep/50_app_contract_dry_run.py <run_dir> <scratch_dir> <tld_cache_dir> <json_out>

* Builds <scratch_dir>/candidate_proposed/ = a symlink to the candidate's model/ + a copy of shield_meta.json with the PROPOSED calibration block
  (reports/roberta_prep/40_calibration.json). Nothing is written into models/, src/ or the extracted bundle.
* Loads it with the app's own shield.messages.text_head.MurilScorer (imported, unmodified) and checks score(), explain(), the refusal checks.
* Message text is never printed; the only literal texts are sentences invented for this report.
"""
import json, os, pathlib, sys

sys.dont_write_bytecode = True
ROOT = pathlib.Path("/Users/kiyo/scam-project")
OUT = ROOT / "reports/roberta_prep"
PKG = ROOT / "data/kaggle_upload/relabel_v1"
SHIPPED = ROOT / "models/finetune/muril_len128_20261021T135255Z"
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


def run(run_dir, scratch, tld_cache, json_out):
    run_dir, scratch = pathlib.Path(run_dir), pathlib.Path(scratch)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TLDEXTRACT_CACHE=tld_cache, TOKENIZERS_PARALLELISM="false", CUDA_VISIBLE_DEVICES="")
    sys.path.insert(0, str(ROOT / "src"))
    import numpy as np, pandas as pd
    import textprep
    from shield.contracts import Level
    from shield.core.lang import detect_lang
    from shield.core.risk import curve, risk_score
    from shield.core.verdict import level_of, r3
    from shield.messages.text_head import MurilScorer
    sig = lambda x: 1 / (1 + np.exp(-x))
    lg = lambda p: np.log(np.clip(p, 1e-12, 1 - 1e-12) / (1 - np.clip(p, 1e-12, 1 - 1e-12)))
    prop = json.loads((OUT / "40_calibration.json").read_text())["proposed_calibration_block"]
    meta = json.loads((run_dir / "shield_meta.json").read_text())
    res = {"label": "validation (development) + invented text"}
    # ---- scratch copy with the proposed calibration block
    cand = scratch / "candidate_proposed"
    cand.mkdir()
    os.symlink(run_dir / "model", cand / "model")
    meta2 = dict(meta)
    meta2["calibration"] = prop
    (cand / "shield_meta.json").write_text(json.dumps(meta2, indent=2))
    # negative control: the bundle exactly as delivered is refused by the app's own checks
    try:
        MurilScorer(run_dir, "cpu")
        res["delivered_bundle_without_calibration"] = "LOADED (unexpected)"
    except SystemExit as e:
        res["delivered_bundle_without_calibration"] = f"refused: {str(e).split(': ', 1)[-1]}"
    scorer = MurilScorer(cand, "cpu")
    res["loaded_with_app_class"] = {"class": type(scorer).__name__, "name_attribute": scorer.name, "mask_version": scorer.mask_version, "max_len": scorer.max_len, "T": scorer.T,
                                    "thresholds": list(scorer.thresholds), "meter_ends": list(scorer.meter_ends), "model_class": type(scorer.model).__name__, "tokenizer_class": type(scorer.tok).__name__}
    # ---- val rows (text only used in memory)
    df = pd.read_csv(PKG / "messages.csv", usecols=["text_hash", "text", "split", "label", "source", "language"], low_memory=False)
    val = df[df.split == "val"].reset_index(drop=True)
    del df
    loc = pd.read_csv(OUT / "30_local_fp32_val_scores.csv")
    val = val.merge(loc[["text_hash", "logit_diff_local", "score_colab"]], on="text_hash", validate="one_to_one")
    assert len(val) == 5267
    T = prop["temperature"]
    # ---- (1) MurilScorer.score == sigmoid(logit_diff / T) on a seeded 400-row sample
    rng = np.random.default_rng(20261117)
    idx = np.sort(rng.choice(len(val), 400, replace=False))
    got = np.array([scorer.score(textprep.model_text(val.text[i])) for i in idx])
    exp = sig(val.logit_diff_local.to_numpy()[idx] / T)
    res["app_scorer_vs_expected_on_400_val_rows"] = {"max_abs_diff": float(np.abs(got - exp).max()), "mean_abs_diff": float(np.abs(got - exp).mean())}
    # ---- (2) the language detector: raw text (what router.analyse feeds it) vs prepared text (what a head's score() would receive)
    raw_l = np.array([detect_lang(t) for t in val.text])
    prep_l = np.array([detect_lang(textprep.model_text(t, mask_pii=True)) for t in val.text])
    res["detect_lang_raw_vs_prepared_text"] = {"rows": int(len(val)), "rows_where_they_differ": int((raw_l != prep_l).sum())}
    # ---- (3) invented messages: what the head does with each language (illustrative, NOT an evaluation)
    invented = {
        "english scam-style": "Dear customer your account is blocked. Share the OTP sent to your phone with our agent to unblock it today.",
        "english genuine-style": "Hi, the meeting moved to 4 pm tomorrow. See you in the main conference room.",
        "hinglish": "Aapka account band ho jayega, turant KYC update karein aur OTP bhejein.",
        "hindi": "आपका बैंक खाता आज बंद कर दिया जाएगा। अभी अपना केवाईसी अपडेट करें।",
        "kannada": "ನಿಮ್ಮ ಬ್ಯಾಂಕ್ ಖಾತೆಯನ್ನು ಇಂದು ಸ್ಥಗಿತಗೊಳಿಸಲಾಗುತ್ತದೆ. ಈಗ ನಿಮ್ಮ ಕೆವೈಸಿ ನವೀಕರಿಸಿ.",
    }
    lo3, hi3 = r3(prop["threshold_suspicious"]), r3(prop["threshold_likely"])
    ends = (prop["meter_p0"], prop["meter_p100"])
    inv = {}
    for k, t in invented.items():
        prepared = textprep.model_text(t, mask_pii=True, mask_version=scorer.mask_version)
        s = r3(scorer.score(prepared))
        lvl = level_of(s, lo3, hi3)
        inv[k] = {"detect_lang": detect_lang(t), "score_3dp": s, "level": lvl, "meter": risk_score([Level.NO_WARNING_SIGNS, Level.SUSPICIOUS, Level.LIKELY_SCAM][lvl], s, (lo3, hi3), ends)}
    res["invented_messages"] = inv
    ex = scorer.explain(textprep.model_text(invented["english scam-style"], mask_pii=True), k=5)
    res["explain_works"] = {"returned_pairs": len(ex), "all_words_from_the_invented_text": all(w in invented["english scam-style"] for w, _ in ex)}
    # ---- (4) Hinglish / non-'en' rows in val: what RoBERTa vs the SHIPPED MuRIL do (val has no Hindi / Kannada rows, no Hinglish scams)
    shipped_meta = json.loads((SHIPPED / "shield_meta.json").read_text())["calibration"]
    sp = pd.read_csv(SHIPPED / "predictions_val.csv")
    val = val.merge(sp[["text_hash", "score"]].rename(columns={"score": "shipped_raw"}), on="text_hash", validate="one_to_one")
    rob_cal = sig(lg(val.score_colab.to_numpy()) / T)
    shp_cal = sig(lg(val.shipped_raw.to_numpy()) / shipped_meta["temperature"])
    rob_lvl = (rob_cal >= prop["threshold_suspicious"]).astype(int) + (rob_cal >= prop["threshold_likely"]).astype(int)
    shp_lvl = (shp_cal >= shipped_meta["threshold_suspicious"]).astype(int) + (shp_cal >= shipped_meta["threshold_likely"]).astype(int)
    y = val.label.to_numpy()
    def lvl_counts(mask, lv):
        return {"rows": int(mask.sum()), "scam": int(y[mask].sum()), "no_warning": int(((lv == 0) & mask).sum()), "suspicious": int(((lv == 1) & mask).sum()), "likely_scam": int(((lv == 2) & mask).sum())}
    hing = (val.language == "hinglish").to_numpy()
    nonen = raw_l != "en"
    res["hinglish_and_non_en_val"] = {"note": "val has 102 Hinglish rows (all benign) and 0 Hindi / Kannada rows; so false-alarm behaviour is the only thing measurable and recall is not",
                                      "hinglish_labelled_roberta": lvl_counts(hing, rob_lvl), "hinglish_labelled_shipped_muril": lvl_counts(hing, shp_lvl),
                                      "detect_lang_not_en_roberta": lvl_counts(nonen, rob_lvl), "detect_lang_not_en_shipped_muril": lvl_counts(nonen, shp_lvl),
                                      "hinglish_labelled_but_detect_lang_en_roberta": lvl_counts(hing & ~nonen, rob_lvl), "hinglish_labelled_but_detect_lang_en_shipped_muril": lvl_counts(hing & ~nonen, shp_lvl)}
    # ---- (5) routing prototype, option A: one shared (threshold, meter) space via a piecewise-linear log-odds map of the SHIPPED head onto RoBERTa's anchors
    S_r, L_r, p0_r, p1_r = prop["threshold_suspicious"], prop["threshold_likely"], prop["meter_p0"], prop["meter_p100"]
    S_m, L_m, p0_m, p1_m = shipped_meta["threshold_suspicious"], shipped_meta["threshold_likely"], shipped_meta["meter_p0"], shipped_meta["meter_p100"]
    xs, ys = lg(np.array([p0_m, S_m, L_m, p1_m])), lg(np.array([p0_r, S_r, L_r, p1_r]))
    aligned = sig(np.interp(lg(shp_cal), xs, ys))   # clamps outside the meter ends, like risk.curve
    al_lvl = (np.round(aligned, 3) >= r3(S_r)).astype(int) + (np.round(aligned, 3) >= r3(L_r)).astype(int)
    own_lvl = np.array([level_of(r3(s), r3(shipped_meta["threshold_suspicious"]), r3(shipped_meta["threshold_likely"])) for s in shp_cal])
    meter_own = np.array([np.floor(curve(r3(s), r3(S_m), r3(L_m), (p0_m, p1_m)) + 0.5) for s in shp_cal])
    meter_al = np.array([np.floor(curve(r3(s), r3(S_r), r3(L_r), (p0_r, p1_r)) + 0.5) for s in aligned])
    res["routing_option_A_aligned_scores_shipped_muril"] = {"val_rows": int(len(val)), "level_differs_after_alignment": int((al_lvl != own_lvl).sum()), "meter_differs_after_alignment": int((meter_own != meter_al).sum()),
                                                            "max_abs_meter_difference": float(np.abs(meter_own - meter_al).max()),
                                                            "note": "differences come from the 3-decimal rounding of score and cut-off applied after the map"}
    pathlib.Path(json_out).write_text(json.dumps(res, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)) + "\n")
    print(json.dumps(res, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


if __name__ == "__main__":
    run(*sys.argv[1:5])
