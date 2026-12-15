"""Step 3a: fixed weights, local CPU FP32 re-score of the VALIDATION split + input-contract measurements.   (validation (development) only)

Run:  .venv/bin/python -I -B reports/roberta_prep/30_rescore_and_contract.py <run_dir> <tld_cache_dir> <json_out> <csv_out>

Reads only: the extracted candidate bundle, data/kaggle_upload/relabel_v1/messages.csv (val rows: text_hash/split/text/source/language/label) and the
MuRIL reference bundle's tokenizer for a token-length comparison. Message text is never printed or written. Nothing under data/real, data/collected,
data/probe is opened; realguard / finetune / eval_real / calibrate_text_head are never imported (audit hook). The model is NOT trained or changed.
"""
import json, os, pathlib, sys, time

sys.dont_write_bytecode = True
ROOT = pathlib.Path("/Users/kiyo/scam-project")
OUT = ROOT / "reports/roberta_prep"
PKG = ROOT / "data/kaggle_upload/relabel_v1"
MURIL_REF = ROOT / "models/finetune/muril_len128_20261106T224613Z"
NEVER_IMPORT = {"realguard", "eval_real", "finetune", "calibrate_text_head", "intake_real", "intake_screens", "baseline_retrain_experiment", "relabel_retrain_experiment"}
PROTECTED = ("/data/real", "/data/collected", "/data/probe")
SCRATCH_OK = []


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


def main(run_dir, tld_cache, json_out, csv_out):
    run_dir = pathlib.Path(run_dir)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TLDEXTRACT_CACHE=tld_cache, TOKENIZERS_PARALLELISM="false", CUDA_VISIBLE_DEVICES="")
    sys.path.insert(0, str(ROOT / "src"))
    import numpy as np, pandas as pd, torch
    from sklearn.metrics import roc_auc_score
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    import textprep
    from shield.core.lang import detect_lang
    meta = json.loads((run_dir / "shield_meta.json").read_text())
    assert meta["textprep"] == {"url_token": textprep.URL_TOKEN, "max_chars": textprep.MAX_CHARS}, "bundle trained on another textprep"
    res = {"label": "validation (development)", "environment": {"torch": torch.__version__, "device": "cpu", "dtype": "float32", "threads": torch.get_num_threads(),
                                                                  "transformers": __import__("transformers").__version__, "tokenizers": __import__("tokenizers").__version__,
                                                                  "trained_with": meta["versions"]}}
    # ---- validation rows (metadata + text; the text is never printed)
    df = pd.read_csv(PKG / "messages.csv", usecols=["text_hash", "text", "split", "label", "source", "language"], low_memory=False)
    val = df[df.split == "val"].reset_index(drop=True)
    del df
    colab = pd.read_csv(run_dir / "predictions_val.csv")
    val = val.merge(colab[["text_hash", "score", "label"]].rename(columns={"score": "score_colab", "label": "label_pred"}), on="text_hash", how="left", validate="one_to_one")
    assert len(val) == 5267 and val.score_colab.notna().all() and (val.label == val.label_pred).all()
    # ---- input contract: the TRAINING path (stored text -> model_text) vs the APP path (model_text(..., mask_pii=True, mask_version=bundle's))
    train_in = [textprep.model_text(t) for t in val.text]
    app_in = [textprep.model_text(t, mask_pii=True, mask_version=meta.get("mask_version", "v2")) for t in val.text]
    diff = np.array([a != b for a, b in zip(train_in, app_in)])
    res["input_contract"] = {"val_rows": int(len(val)), "rows_where_app_path_text_differs_from_training_path_text": int(diff.sum()),
                             "differing_rows_by_source": val[diff].source.value_counts().to_dict(),
                             "rows_cut_by_2000_char_cap": int(sum(len(textprep.replace_urls(str(t).strip()[:textprep.SCAN_CHARS])) > textprep.MAX_CHARS for t in val.text)),
                             "rows_containing_url_token_after_model_text": int(sum(textprep.URL_TOKEN in s for s in train_in))}
    # ---- tokenizers: RoBERTa (candidate) vs MuRIL (reference) token length / truncation
    tok = AutoTokenizer.from_pretrained(run_dir / "model", local_files_only=True)
    res["tokenizer"] = {"class": type(tok).__name__, "vocab_size": int(tok.vocab_size), "model_max_length": int(tok.model_max_length), "padding_side": tok.padding_side,
                        "truncation_side": tok.truncation_side, "special": {k: str(v) for k, v in tok.special_tokens_map.items()}}
    ids_r = tok(train_in, truncation=False, add_special_tokens=True)["input_ids"]
    len_r = np.array([len(x) for x in ids_r])
    mtok = AutoTokenizer.from_pretrained(MURIL_REF / "model", local_files_only=True)
    len_m = np.array([len(x) for x in mtok(train_in, truncation=False, add_special_tokens=True)["input_ids"]])
    def trunc(lens):
        out = {}
        for s, g in val.assign(_l=lens).groupby("source"):
            out[s] = {"rows": int(len(g)), "share_over_128": round(float((g._l > 128).mean()), 4), "median_tokens": int(g._l.median())}
        return out
    res["token_length_val"] = {"roberta": trunc(len_r), "muril_reference": trunc(len_m),
                               "roberta_overall_share_over_128": round(float((len_r > 128).mean()), 4), "muril_overall_share_over_128": round(float((len_m > 128).mean()), 4)}
    # invented sentences (written for this report, not from any dataset): how much of a 128-token window an Indic message uses
    invented = {"en": "Your bank account will be blocked today. Update your KYC now by sharing the code you received.",
                "hi": "आपका बैंक खाता आज बंद कर दिया जाएगा। अभी अपना केवाईसी अपडेट करें।",
                "kn": "ನಿಮ್ಮ ಬ್ಯಾಂಕ್ ಖಾತೆಯನ್ನು ಇಂದು ಸ್ಥಗಿತಗೊಳಿಸಲಾಗುತ್ತದೆ. ಈಗ ನಿಮ್ಮ ಕೆವೈಸಿ ನವೀಕರಿಸಿ."}
    res["invented_sentence_token_counts"] = {k: {"characters": len(v), "roberta_tokens": len(tok(v)["input_ids"]), "muril_tokens": len(mtok(v)["input_ids"])} for k, v in invented.items()}
    # ---- the router's language detector on val (what a routing rule would see)
    langs = np.array([detect_lang(t) for t in val.text])
    ct = pd.crosstab(val.language, pd.Series(langs, name="detect_lang"))
    res["detect_lang_by_corpus_language"] = {r: {c: int(ct.loc[r, c]) for c in ct.columns} for r in ct.index}
    res["detect_lang_by_source_nonen"] = {s: int(((langs != "en") & (val.source == s)).sum()) for s in sorted(val.source.unique())}
    # ---- local CPU FP32 inference, fixed weights
    torch.manual_seed(42)
    model = AutoModelForSequenceClassification.from_pretrained(run_dir / "model", local_files_only=True, trust_remote_code=False, dtype=torch.float32).eval()
    assert all(p.dtype == torch.float32 for p in model.parameters()) and model.config.num_labels == 2
    order = np.argsort(len_r, kind="stable")
    scores = np.zeros(len(val))
    logit_diff = np.zeros(len(val))
    t0 = time.time()
    with torch.inference_mode():
        for b in range(0, len(order), 32):
            idx = order[b:b + 32]
            enc = tok([train_in[i] for i in idx], truncation=True, max_length=meta["settings"]["max_len"], padding=True, return_tensors="pt")
            lg = model(**enc).logits.float()
            scores[idx] = torch.softmax(lg, dim=-1)[:, 1].numpy()
            logit_diff[idx] = (lg[:, 1] - lg[:, 0]).numpy()
            if (b // 32) % 20 == 0:
                print(f"scored {min(b + 32, len(order))}/{len(order)} in {time.time() - t0:.0f}s", flush=True)
    res["seconds_inference"] = round(time.time() - t0, 1)
    val["score_local"], val["logit_diff_local"] = scores, logit_diff
    d = np.abs(val.score_local - val.score_colab)
    sus, lik = meta["threshold_suspicious"], meta["threshold_likely"]
    y = val.label.to_numpy()
    def disagree(t):
        m = (val.score_local >= t) != (val.score_colab >= t)
        return {"threshold": t, "rows_with_different_decision": int(m.sum()), "by_label": {int(k): int(v) for k, v in pd.Series(y[m]).value_counts().items()}}
    en = (val.language == "english").to_numpy()
    res["local_vs_colab"] = {"rows": int(len(val)), "max_abs_diff": float(d.max()), "mean_abs_diff": float(d.mean()), "p99_abs_diff": float(np.percentile(d, 99)),
                             "rows_abs_diff_gt_0.001": int((d > 0.001).sum()), "rows_abs_diff_gt_0.005": int((d > 0.005).sum()),
                             "pearson": float(np.corrcoef(val.score_local, val.score_colab)[0, 1]),
                             "decision_changes": {"at_0.5": disagree(0.5), "at_saved_suspicious": disagree(sus), "at_saved_likely": disagree(lik)},
                             "auroc_local_english": float(roc_auc_score(y[en], val.score_local[en])), "auroc_colab_english": float(roc_auc_score(y[en], val.score_colab[en])),
                             "auroc_local_all": float(roc_auc_score(y, val.score_local)), "auroc_colab_all": float(roc_auc_score(y, val.score_colab))}
    # the app computes sigmoid(logit_diff / T); with T = 1 it must equal the softmax scam probability
    res["softmax_equals_sigmoid_of_logit_diff_max_err"] = float(np.max(np.abs(scores - 1 / (1 + np.exp(-logit_diff)))))
    pd.DataFrame({"text_hash": val.text_hash, "label": val.label, "score_colab": val.score_colab, "score_local_fp32": val.score_local, "logit_diff_local": val.logit_diff_local}).to_csv(csv_out, index=False)
    pathlib.Path(json_out).write_text(json.dumps(res, indent=2, default=str) + "\n")
    print(json.dumps({k: res[k] for k in ("input_contract", "tokenizer", "local_vs_colab", "invented_sentence_token_counts", "detect_lang_by_corpus_language", "softmax_equals_sigmoid_of_logit_diff_max_err", "seconds_inference")}, indent=1, default=str))


if __name__ == "__main__":
    main(*sys.argv[1:5])
