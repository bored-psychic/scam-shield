"""Step 6/8: which existing locks would move if the candidate head were used?   Illustrative hand-written demo / chip messages only; offline.

Run:  .venv/bin/python -I -B reports/roberta_prep/60_lock_impact.py <candidate_proposed_dir> <tld_cache_dir> <json_out>

Runs the app's real path (router.analyse -> report.to_report, live=False, so no network) over the 23 demo messages (docs/demo/demo_set.json) and the message
chips (docs/demo/samples_by_level.json) with three heads:
   shipped  = models/finetune/muril_len128_20261021T135255Z, loaded on CPU (control: must reproduce the lock in tests/test_demo.py)
   roberta  = the candidate with the PROPOSED calibration block, used for every message
   routed   = roberta when shield.core.lang.detect_lang(text) == "en", the shipped head otherwise
This measures lock impact, not accuracy: the messages are illustrative (CLAUDE.md rule 4) and were hand-written around the shipped head.
Nothing in tests/, docs/, models/ or src/ is changed; no test is run.
"""
import ast, json, os, pathlib, sys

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


def locks_from_test_file():
    """The two lock tables of tests/test_demo.py, read as literals (the file is parsed, never executed)."""
    tree = ast.parse((ROOT / "tests/test_demo.py").read_text(encoding="utf-8"))
    assigns = [n for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Dict)]
    first = next(n for n in assigns if getattr(n.targets[0], "id", "") == "LOCKS")
    tfidf = ast.literal_eval(first.value.values[0])
    second = next(n for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Dict) and isinstance(n.targets[0], ast.Subscript))
    over = {ast.literal_eval(k): ast.literal_eval(v) for k, v in zip(second.value.keys, second.value.values) if k is not None}
    return tfidf, {**tfidf, **over}


def main(cand_dir, tld_cache, json_out):
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TLDEXTRACT_CACHE=tld_cache, TOKENIZERS_PARALLELISM="false", CUDA_VISIBLE_DEVICES="",
                      SHIELD_LIVE_CHECKS="0")
    sys.path[:0] = [str(ROOT / "src")]
    from shield import config
    from shield.core.lang import detect_lang
    from shield.core.report import to_report
    from shield.core.router import analyse
    from shield.links.lexical import load_url_model
    from shield.messages.text_head import MurilScorer
    tf_lock, muril_lock = locks_from_test_file()
    shipped = MurilScorer(config.MURIL_DIR, "cpu")
    cand = MurilScorer(pathlib.Path(cand_dir), "cpu")
    um = load_url_model()
    res = {"label": "lock impact on illustrative hand-written messages (not accuracy, not a test result)", "device": "cpu",
           "heads": {"shipped": str(config.MURIL_DIR.relative_to(ROOT)), "candidate": "RoBERTa + proposed calibration block"}}

    def level(text, head):
        return to_report(text, analyse(text, head, um)).level.value

    def trio(text):
        s, r = level(text, shipped), level(text, cand)
        return s, r, (r if detect_lang(text) == "en" else s)

    demo = json.loads((ROOT / "docs/demo/demo_set.json").read_text(encoding="utf-8"))
    rows = []
    for e in demo:
        s, r, ro = trio(e["text"])
        want_flag = e["kind"] == "scam"
        ok = lambda lv: (lv != "no_warning_signs") if want_flag else (lv == "no_warning_signs")
        rows.append({"id": e["id"], "kind": e["kind"], "type": e["type"], "detect_lang": detect_lang(e["text"]), "lock_muril": muril_lock[e["id"]], "shipped_cpu": s,
                     "roberta": r, "routed": ro, "shipped_equals_lock": s == muril_lock[e["id"]], "roberta_equals_lock": r == muril_lock[e["id"]], "routed_equals_lock": ro == muril_lock[e["id"]],
                     "roberta_meets_expectation": ok(r), "lock_meets_expectation": ok(muril_lock[e["id"]])})
    res["demo"] = rows
    res["demo_summary"] = {"entries": len(rows), "shipped_cpu_reproduces_lock": sum(x["shipped_equals_lock"] for x in rows),
                           "roberta_everywhere_levels_differing_from_lock": [x["id"] for x in rows if not x["roberta_equals_lock"]],
                           "routed_levels_differing_from_lock": [x["id"] for x in rows if not x["routed_equals_lock"]],
                           "lock_meets_expectation": sum(x["lock_meets_expectation"] for x in rows), "roberta_meets_expectation": sum(x["roberta_meets_expectation"] for x in rows),
                           "non_english_entries_by_detect_lang": [x["id"] for x in rows if x["detect_lang"] != "en"]}
    # ---- chips (message chips go through the text head; the others do not use it)
    chips = json.loads((ROOT / "docs/demo/samples_by_level.json").read_text(encoding="utf-8"))["chips"]
    crow, other = [], []
    for c in chips:
        req = c["request"]
        if req.get("kind") != "message":
            other.append({"id": c["id"], "tab": c["tab"], "request_kind": req.get("kind")})
            continue
        s, r, ro = trio(req["text"])
        exp = c["expected"]["default"]["level"]
        crow.append({"id": c["id"], "tab": c["tab"], "locked_default": exp, "shipped_cpu": s, "roberta": r, "routed": ro, "shipped_equals_lock": s == exp, "roberta_equals_lock": r == exp})
    res["chips_message"] = crow
    res["chips_not_using_text_head"] = other
    res["chips_summary"] = {"message_chips": len(crow), "shipped_cpu_reproduces_lock": sum(x["shipped_equals_lock"] for x in crow),
                            "roberta_levels_differing_from_lock": [x["id"] for x in crow if not x["roberta_equals_lock"]], "other_chips": len(other)}
    # chip scores are pinned too (score + risk_score per head): count how many message chips would change a pinned number
    pathlib.Path(json_out).write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps({"demo_summary": res["demo_summary"], "chips_summary": res["chips_summary"]}, indent=1))
    for x in rows:
        print(f"{x['id']:4s} {x['kind']:5s} {x['detect_lang']:8s} lock={x['lock_muril']:17s} shipped={x['shipped_cpu']:17s} roberta={x['roberta']:17s} routed={x['routed']}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
