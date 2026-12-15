"""Step 5b: does the candidate behave the same on the app's default device (MPS) as on CPU, and what does it cost per message next to the shipped head?

Run:  .venv/bin/python -I -B reports/roberta_prep/52_device_and_latency.py <candidate_proposed_dir> <tld_cache_dir> <json_out>

validation (development) rows are used only as realistic inputs (text never printed). The shipped bundle is loaded read-only through the app's own class.
Timing is one machine, one run, with nothing else heavy running: indicative, not a benchmark.
"""
import json, os, pathlib, subprocess, sys, time

sys.dont_write_bytecode = True
ROOT = pathlib.Path("/Users/kiyo/scam-project")
OUT = ROOT / "reports/roberta_prep"
PKG = ROOT / "data/kaggle_upload/relabel_v1"
NEVER_IMPORT = {"realguard", "eval_real", "finetune", "calibrate_text_head", "intake_real", "intake_screens"}


def audit(event, args):
    if event.startswith(("socket.", "http.client.")):
        raise PermissionError("network denied")
    if event == "import" and args and str(args[0]).split(".")[0] in NEVER_IMPORT:
        raise PermissionError(f"import of {args[0]} denied")
    if event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
        p = os.path.abspath(os.fsdecode(args[0]))
        if any(x in p for x in ("/data/real", "/data/collected", "/data/probe")) or p.endswith(("/eval_real.py", "/realguard.py")):
            raise PermissionError("protected input denied")
        if event == "open" and len(args) > 1 and isinstance(args[1], str) and any(c in args[1] for c in "wax+"):
            if str(ROOT) in p and not p.startswith(str(OUT)):
                raise PermissionError("write inside the repo outside reports/roberta_prep denied")


sys.addaudithook(audit)


def rss_mb():
    return int(subprocess.run(["ps", "-o", "rss=", "-p", str(os.getpid())], capture_output=True, text=True).stdout.strip()) / 1024


def main(cand_dir, tld_cache, json_out):
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TLDEXTRACT_CACHE=tld_cache, TOKENIZERS_PARALLELISM="false", CUDA_VISIBLE_DEVICES="")
    sys.path[:0] = [str(ROOT / "src")]
    import numpy as np, pandas as pd, torch
    import textprep
    from shield import config
    from shield.messages.text_head import MurilScorer
    res = {"label": "validation (development) rows as inputs; timing indicative", "torch": torch.__version__, "mps_available": bool(torch.backends.mps.is_available()), "low_power_mode_note": "not controlled"}
    val = pd.read_csv(PKG / "messages.csv", usecols=["text_hash", "text", "split", "language"], low_memory=False)
    val = val[val.split == "val"].reset_index(drop=True)
    rng = np.random.default_rng(20261117)
    idx = rng.choice(len(val), 300, replace=False)
    prepared = [textprep.model_text(val.text[i]) for i in idx]
    devices = ["cpu"] + (["mps"] if torch.backends.mps.is_available() else [])
    scores = {}
    for name, path in (("candidate", pathlib.Path(cand_dir)), ("shipped", config.MURIL_DIR)):
        for dev in devices:
            before = rss_mb()
            t0 = time.time()
            sc = MurilScorer(path, dev)
            load_s = time.time() - t0
            after = rss_mb()
            for t in prepared[:5]:
                sc.score(t)   # warm-up
            lat = []
            for t in prepared[:100]:
                t1 = time.perf_counter()
                sc.score(t)
                lat.append((time.perf_counter() - t1) * 1000)
            batch = np.concatenate([sc.logits(prepared[i:i + 32]) for i in range(0, 300, 32)])
            scores[(name, dev)] = 1 / (1 + np.exp(-batch / sc.T))
            res[f"{name}_{dev}"] = {"load_seconds": round(load_s, 1), "rss_mb_delta_after_load": round(after - before, 0), "single_call_ms_median": round(float(np.median(lat)), 1),
                                    "single_call_ms_p95": round(float(np.percentile(lat, 95)), 1), "thresholds": list(sc.thresholds)}
            del sc
    if "mps" in devices:
        c, m = scores[("candidate", "cpu")], scores[("candidate", "mps")]
        S, L = res["candidate_cpu"]["thresholds"]
        lv = lambda s: (s >= S).astype(int) + (s >= L).astype(int)
        res["candidate_mps_vs_cpu_300_val_rows"] = {"max_abs_score_diff": float(np.abs(c - m).max()), "mean_abs_score_diff": float(np.abs(c - m).mean()), "rows_with_different_level": int((lv(c) != lv(m)).sum())}
        c, m = scores[("shipped", "cpu")], scores[("shipped", "mps")]
        S2, L2 = res["shipped_cpu"]["thresholds"]
        lv2 = lambda s: (s >= S2).astype(int) + (s >= L2).astype(int)
        res["shipped_mps_vs_cpu_300_val_rows"] = {"max_abs_score_diff": float(np.abs(c - m).max()), "rows_with_different_level": int((lv2(c) != lv2(m)).sum())}
    pathlib.Path(json_out).write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:4])
