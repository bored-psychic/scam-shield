"""Step 7 support: which of the files Run A froze (reports/muril_relabel_pool_eval_v1.md, "Frozen file fingerprints") still have the same SHA-256 today?

Run:  .venv/bin/python -I -B reports/roberta_prep/80_runA_fingerprint_drift.py <json_out>

Standard library only. Paths under data/collected/ and data/real/ are NOT hashed (they are private); they are listed as "skipped_private". realguard.py is not in the table.
"""
import hashlib, json, os, pathlib, re, sys

sys.dont_write_bytecode = True
ROOT = pathlib.Path("/Users/kiyo/scam-project")
OUT = ROOT / "reports/roberta_prep"


def audit(event, args):
    if event.startswith("socket."):
        raise PermissionError("network denied")
    if event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
        p = os.path.abspath(os.fsdecode(args[0]))
        if any(x in p for x in ("/data/real", "/data/collected", "/data/probe")):
            raise PermissionError("protected input denied")


sys.addaudithook(audit)


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main(json_out):
    text = (ROOT / "reports/muril_relabel_pool_eval_v1.md").read_text(encoding="utf-8")
    block = text.split("## Frozen file fingerprints (whole-file SHA-256)")[1].split("## Private output fingerprints")[0]
    table = dict(re.findall(r"^\| (\S+) \| ([0-9a-f]{64}) \|$", block, re.M))
    assert len(table) > 40
    res = {"report": "reports/muril_relabel_pool_eval_v1.md", "frozen_entries": len(table), "match": [], "drifted": {}, "missing": [], "skipped_private": []}
    for path, frozen in sorted(table.items()):
        if path.startswith(("data/collected/", "data/real/")):
            res["skipped_private"].append(path)
            continue
        p = ROOT / path
        if not p.exists():
            res["missing"].append(path)
        elif sha(p) == frozen:
            res["match"].append(path)
        else:
            res["drifted"][path] = {"frozen": frozen, "now": sha(p)}
    # the inputs the Run A script cross-checks against the PRIOR plans (fingerprint_chain): drift here would BLOCK a RoBERTa preflight
    chain = ["src/textprep.py", "src/pii.py", "src/neardup.py", "src/baseline_retrain_experiment.py", "src/relabel_retrain_experiment.py"]
    res["chain_inputs_checked_against_prior_plans"] = {c: ("unchanged" if c in res["match"] else "DRIFTED" if c in res["drifted"] else "missing") for c in chain}
    res["chain_inputs_not_hashed_here"] = ["data/collected/phones/pool.csv", "data/collected/phones/experiments/*/{plan,cohorts,folds,run_started,...}.json"]
    res["shipped_bundle_files"] = {p: ("unchanged" if p in res["match"] else "DRIFTED" if p in res["drifted"] else "missing") for p in table if p.startswith("models/finetune/muril_len128_20261021T135255Z/")}
    res["run_a_script_and_test"] = {p: ("unchanged" if p in res["match"] else "DRIFTED" if p in res["drifted"] else "missing") for p in ("src/score_pool_muril_relabel_v1.py", "tests/test_score_pool_muril_relabel_v1.py", "src/finetune.py", "src/shield/messages/text_head.py")}
    pathlib.Path(json_out).write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps({"frozen_entries": res["frozen_entries"], "match": len(res["match"]), "drifted": sorted(res["drifted"]), "missing": res["missing"], "skipped_private": len(res["skipped_private"]),
                      "chain_inputs": res["chain_inputs_checked_against_prior_plans"], "run_a_script_and_test": res["run_a_script_and_test"]}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
