"""Control for step 5: the same five INVENTED sentences through the shipped MuRIL head (read-only load, app's own class). Illustration, not evaluation.

Run:  .venv/bin/python -I -B reports/roberta_prep/55_invented_vs_shipped.py <tld_cache_dir> <json_out>
"""
import json, os, pathlib, sys

sys.dont_write_bytecode = True
ROOT = pathlib.Path("/Users/kiyo/scam-project")
OUT = ROOT / "reports/roberta_prep"
NEVER_IMPORT = {"realguard", "eval_real", "finetune", "calibrate_text_head", "intake_real", "intake_screens"}


def audit(event, args):
    if event.startswith(("socket.", "http.client.")):
        raise PermissionError("network denied")
    if event == "import" and args and str(args[0]).split(".")[0] in NEVER_IMPORT:
        raise PermissionError(f"import of {args[0]} denied")
    if event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
        p = os.path.abspath(os.fsdecode(args[0]))
        if any(x in p for x in ("/data/real", "/data/collected", "/data/probe")) or p.endswith("/eval_real.py"):
            raise PermissionError("protected input denied")
        if event == "open" and len(args) > 1 and isinstance(args[1], str) and any(c in args[1] for c in "wax+"):
            if str(ROOT) in p and not p.startswith(str(OUT)):
                raise PermissionError("write inside the repo outside reports/roberta_prep denied")


sys.addaudithook(audit)

INVENTED = {
    "english scam-style": "Dear customer your account is blocked. Share the OTP sent to your phone with our agent to unblock it today.",
    "english genuine-style": "Hi, the meeting moved to 4 pm tomorrow. See you in the main conference room.",
    "hinglish": "Aapka account band ho jayega, turant KYC update karein aur OTP bhejein.",
    "hindi": "आपका बैंक खाता आज बंद कर दिया जाएगा। अभी अपना केवाईसी अपडेट करें।",
    "kannada": "ನಿಮ್ಮ ಬ್ಯಾಂಕ್ ಖಾತೆಯನ್ನು ಇಂದು ಸ್ಥಗಿತಗೊಳಿಸಲಾಗುತ್ತದೆ. ಈಗ ನಿಮ್ಮ ಕೆವೈಸಿ ನವೀಕರಿಸಿ.",
}


def main(tld_cache, json_out):
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TLDEXTRACT_CACHE=tld_cache, TOKENIZERS_PARALLELISM="false", CUDA_VISIBLE_DEVICES="")
    sys.path.insert(0, str(ROOT / "src"))
    import textprep
    from shield import config
    from shield.core.verdict import level_of, r3
    from shield.messages.text_head import MurilScorer
    sc = MurilScorer(config.MURIL_DIR, "cpu")   # read-only: the app's shipped head, exactly as `./run.sh` loads it
    lo, hi = (r3(t) for t in sc.thresholds)
    out = {}
    for k, t in INVENTED.items():
        s = r3(sc.score(textprep.model_text(t, mask_pii=True, mask_version=sc.mask_version)))
        out[k] = {"score_3dp": s, "level": level_of(s, lo, hi)}
    res = {"label": "invented text, illustration only", "head": str(config.MURIL_DIR.relative_to(ROOT)), "T": sc.T, "thresholds": list(sc.thresholds), "messages": out}
    pathlib.Path(json_out).write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:3])
