"""Step 3c: how big and how certain is RoBERTa's lead over the corrected-label reference MuRIL on VALIDATION (development), and what do the non-English labels look like?

Run:  .venv/bin/python -I -B reports/roberta_prep/45_compare_reference.py <run_dir> <json_out>

Paired cluster bootstrap (cluster_id, 2,000 draws, seed 20261117) of RoBERTa minus the reference MuRIL (models/finetune/muril_len128_20261106T224613Z, same corrected
labels, same val rows). The two models differ in more than the architecture: batch 64 / lr 3e-5 (RoBERTa) against batch 16 / lr 2e-5 (MuRIL), so this is a comparison of
two recipes. Metadata columns only from the package (no text).
"""
import json, os, pathlib, sys

sys.dont_write_bytecode = True
ROOT = pathlib.Path("/Users/kiyo/scam-project")
OUT = ROOT / "reports/roberta_prep"
PKG = ROOT / "data/kaggle_upload/relabel_v1"
REF = ROOT / "models/finetune/muril_len128_20261106T224613Z"


def audit(event, args):
    if event.startswith(("socket.", "http.client.")):
        raise PermissionError("network denied")
    if event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
        p = os.path.abspath(os.fsdecode(args[0]))
        if any(x in p for x in ("/data/real", "/data/collected", "/data/probe")) or p.endswith(("/eval_real.py", "/realguard.py")):
            raise PermissionError("protected input denied")
        if event == "open" and len(args) > 1 and isinstance(args[1], str) and any(c in args[1] for c in "wax+"):
            if str(ROOT) in p and not p.startswith(str(OUT)):
                raise PermissionError("write inside the repo outside reports/roberta_prep denied")


sys.addaudithook(audit)


def main(run_dir, json_out):
    run_dir = pathlib.Path(run_dir)
    import numpy as np, pandas as pd
    from sklearn.metrics import roc_auc_score
    df = pd.read_csv(PKG / "messages.csv", usecols=["text_hash", "split", "label", "language", "source", "cluster_id"], low_memory=False)
    res = {"label": "validation (development)"}
    res["language_by_label_by_split"] = {s: {lg: {int(k): int(v) for k, v in g.label.value_counts().sort_index().items()} for lg, g in d.groupby("language")} for s, d in df.groupby("split")}
    res["hinglish_hindi_kannada_by_source_label_train"] = {f"{src}|{lg}": {int(k): int(v) for k, v in g.label.value_counts().sort_index().items()}
                                                           for (src, lg), g in df[(df.split == "train") & (df.language != "english")].groupby(["source", "language"])}
    val = df[df.split == "val"].reset_index(drop=True)
    a = pd.read_csv(run_dir / "predictions_val.csv")[["text_hash", "score"]].rename(columns={"score": "rob"})
    b = pd.read_csv(REF / "predictions_val.csv")[["text_hash", "score", "label"]].rename(columns={"score": "mur", "label": "label_ref"})
    val = val.merge(a, on="text_hash", validate="one_to_one").merge(b, on="text_hash", validate="one_to_one")
    assert len(val) == 5267 and (val.label == val.label_ref).all()
    y = val.label.to_numpy(int)
    en = (val.language == "english").to_numpy()
    jobs = en & (val.source == "fake_job_postings").to_numpy()
    slices = {"english": en, "english_non_job": en & ~jobs, "job_posts": jobs, "sms_sources": val.source.isin(["uci_sms_spam", "scam_ham_india"]).to_numpy()}
    rng = np.random.default_rng(20261117)

    def f1_from(tp, fp, fn):
        return 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else float("nan")

    for name, m in slices.items():
        idx = np.flatnonzero(m)
        yy, r, u = y[idx], val.rob.to_numpy()[idx], val.mur.to_numpy()[idx]
        _, inv = np.unique(val.cluster_id.to_numpy()[idx], return_inverse=True)
        G = inv.max() + 1
        pr, pu = r >= .5, u >= .5
        cnt = lambda p: (tuple(np.bincount(inv, (p & (yy == 1)).astype(float), G)), tuple(np.bincount(inv, (p & (yy == 0)).astype(float), G)), tuple(np.bincount(inv, ((~p) & (yy == 1)).astype(float), G)))
        cr, cu = cnt(pr), cnt(pu)
        d_f1, d_auc, d_fn, d_fp = [], [], [], []
        for _ in range(2000):
            w = np.bincount(rng.integers(G, size=G), minlength=G).astype(float)
            fr = f1_from(*(float((w * np.array(c)).sum()) for c in cr))
            fu = f1_from(*(float((w * np.array(c)).sum()) for c in cu))
            d_f1.append(fr - fu)
            d_fn.append(float((w * np.array(cr[2])).sum() - (w * np.array(cu[2])).sum()))
            d_fp.append(float((w * np.array(cr[1])).sum() - (w * np.array(cu[1])).sum()))
            sw = w[inv]
            keep = sw > 0
            if len(set(yy[keep])) == 2:
                d_auc.append(roc_auc_score(yy[keep], r[keep], sample_weight=sw[keep]) - roc_auc_score(yy[keep], u[keep], sample_weight=sw[keep]))
        ci = lambda v: [round(float(np.percentile(v, 2.5)), 4), round(float(np.percentile(v, 97.5)), 4)]
        res[name] = {"rows": int(m.sum()), "scam": int(yy.sum()), "clusters": int(G),
                     "roberta_at_0.5": {"F1": round(float(f1_score_(yy, pr)), 4), "FN": int(((~pr) & (yy == 1)).sum()), "FP": int((pr & (yy == 0)).sum()), "AUROC": round(float(roc_auc_score(yy, r)), 4)},
                     "muril_reference_at_0.5": {"F1": round(float(f1_score_(yy, pu)), 4), "FN": int(((~pu) & (yy == 1)).sum()), "FP": int((pu & (yy == 0)).sum()), "AUROC": round(float(roc_auc_score(yy, u)), 4)},
                     "delta_F1_roberta_minus_muril": {"point": round(float(f1_score_(yy, pr) - f1_score_(yy, pu)), 4), "95ci": ci(d_f1)},
                     "delta_AUROC_roberta_minus_muril": {"point": round(float(roc_auc_score(yy, r) - roc_auc_score(yy, u)), 4), "95ci": ci(d_auc), "valid_draws": len(d_auc)},
                     "delta_FN": {"mean": round(float(np.mean(d_fn)), 1), "95ci": ci(d_fn)}, "delta_FP": {"mean": round(float(np.mean(d_fp)), 1), "95ci": ci(d_fp)}}
    pathlib.Path(json_out).write_text(json.dumps(res, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)) + "\n")
    print(json.dumps({k: res[k] for k in res if k not in ("hinglish_hindi_kannada_by_source_label_train",)}, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    print("non-English by source|language, train:", json.dumps(res["hinglish_hindi_kannada_by_source_label_train"]))


def f1_score_(y, p):
    tp, fp, fn = int(((y == 1) & p).sum()), int(((y == 0) & p).sum()), int(((y == 1) & ~p).sum())
    return 2 * tp / (2 * tp + fp + fn)


if __name__ == "__main__":
    main(*sys.argv[1:3])
