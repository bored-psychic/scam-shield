"""Step 8 (chips, end to end): POST every chip of docs/demo/samples_by_level.json to the real /api/check, shipped head vs candidate head.   Illustrative messages only.

Run:  .venv/bin/python -I -B reports/roberta_prep/61_chip_lock_impact_api.py <candidate_proposed_dir> <tld_cache_dir> <json_out>

The FastAPI app is started in-process (TestClient, sockets denied by the audit hook, SHIELD_LIVE_CHECKS=0, CPU). After startup app.state.text_model is replaced by the
candidate scorer; nothing on disk changes. Compares level, score and risk_score with the locked `expected.default` of the chip fixture (the control is the shipped head).
"""
import json, os, pathlib, sys

sys.dont_write_bytecode = True
ROOT = pathlib.Path("/Users/kiyo/scam-project")
OUT = ROOT / "reports/roberta_prep"
NEVER_IMPORT = {"realguard", "eval_real", "finetune", "calibrate_text_head", "intake_real", "intake_screens"}


def audit(event, args):
    if event.startswith(("socket.connect", "socket.getaddrinfo", "socket.sendto", "socket.bind", "http.client.")):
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


def main(cand_dir, tld_cache, json_out):
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TLDEXTRACT_CACHE=tld_cache, TOKENIZERS_PARALLELISM="false", CUDA_VISIBLE_DEVICES="",
                      SHIELD_LIVE_CHECKS="0", SHIELD_TEXT_DEVICE="cpu")
    os.environ.pop("SHIELD_TEXT_HEAD", None)
    sys.path[:0] = [str(ROOT / "src")]
    from fastapi.testclient import TestClient
    from shield.core.lang import detect_lang
    from shield.messages.text_head import MurilScorer
    from shield.api.main import app
    chips = json.loads((ROOT / "docs/demo/samples_by_level.json").read_text(encoding="utf-8"))["chips"]
    cand = MurilScorer(pathlib.Path(cand_dir), "cpu")
    rows = []
    with TestClient(app) as client:
        shipped = client.app.state.text_model
        head_name = type(shipped).__name__
        for c in chips:
            req = c["request"]
            rec = {"id": c["id"], "tab": c["tab"], "request_kind": req.get("kind")}
            exp = c["expected"]["default"]
            rec["locked"] = {k: exp.get(k) for k in ("level", "score", "risk_score")}
            if req.get("kind") in ("message", "email", "auto") and ("text" in req or "subject" in req):
                rec["detect_lang"] = detect_lang(req.get("text") or (req.get("subject", "") + "\n\n" + req.get("body", "")))
            out = {}
            for name, head in (("shipped", shipped), ("candidate", cand)):
                client.app.state.text_model = head
                r = client.post("/api/check", json=req)
                j = r.json() if r.status_code == 200 else {}
                out[name] = {"status": r.status_code, "level": j.get("level"), "score": j.get("score"), "risk_score": j.get("risk_score")}
            rec.update(out)
            rec["shipped_equals_lock"] = all(out["shipped"][k] == rec["locked"][k] for k in ("level", "score", "risk_score"))
            rec["candidate_same_as_shipped"] = out["candidate"] == out["shipped"]
            rows.append(rec)
        client.app.state.text_model = shipped
    res = {"label": "chip lock impact, illustrative messages, end to end through /api/check", "head_class_loaded_at_startup": head_name, "chips": rows,
           "summary": {"chips": len(rows), "control_shipped_reproduces_locked_level_score_risk": sum(r["shipped_equals_lock"] for r in rows),
                       "candidate_identical_to_shipped_output": sum(r["candidate_same_as_shipped"] for r in rows),
                       "chips_whose_output_changes": [r["id"] for r in rows if not r["candidate_same_as_shipped"]]}}
    pathlib.Path(json_out).write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res["summary"], indent=1))
    for r in rows:
        print(f"{r['id']:34s} {r['request_kind']:16s} lang={r.get('detect_lang','-'):8s} locked={r['locked']['level']:17s} shipped={r['shipped']['level']}/{r['shipped']['score']}/{r['shipped']['risk_score']}  "
              f"candidate={r['candidate']['level']}/{r['candidate']['score']}/{r['candidate']['risk_score']}  control_ok={r['shipped_equals_lock']}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
