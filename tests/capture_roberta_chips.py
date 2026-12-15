"""Measure the sample chips with the opt-in RoBERTa head and, after review, record them in tests/fixtures/sample_chips_roberta.json.

    SHIELD_TEXT_HEAD=roberta .venv/bin/python tests/capture_roberta_chips.py           # print every case; levels that differ from MuRIL first. Writes nothing.
    SHIELD_TEXT_HEAD=roberta .venv/bin/python tests/capture_roberta_chips.py --write   # after reading that list: write the lock file

The keys match tests/test_sample_chips.py's locked(): overlay, v1:<chip>, v2:<chip>, v3c:<slot>:<n>, v3:<chip>. The shipped chip files are never touched.
Network blocked, as in the test. Never record a level change you have not read."""
import argparse, json, os, socket, sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
if os.environ.get("SHIELD_TEXT_HEAD") != "roberta":
    raise SystemExit("set SHIELD_TEXT_HEAD=roberta")

import test_sample_chips as t
from fastapi.testclient import TestClient
from shield.api.main import app


def deny(*a, **k):
    raise AssertionError("no network")


def measure(c):
    out = {}   # key -> (measured, MuRIL's shipped value in the same shape)
    chip = next(x for x in t.PREVIOUS_UI["chips"] if x["id"] == t.OVERLAY["chip_id"])
    rep = c.post("/api/check", json=chip["request"]).json()
    reasons = [{"reason": r, "rule_ids": [e["id"] for e in rep["evidence"] if e["title"] == r and e["id"].startswith("rule.")]} for r in rep["reasons"]]
    out["overlay"] = ({k: rep[k] for k in ("level", "score")} | {"reasons": reasons}, t.OVERLAY["results"]["default"])
    for chip in t.FIXTURE["chips"]:   # v1: the screenshot chips send the OCR-extracted UPI id, which equals request.text (checked in the test)
        rep = c.post("/api/check", json=dict(chip["request"])).json()
        out[f"v1:{chip['id']}"] = ({k: rep[k] for k in ("level", "score")}, {k: chip["expected"]["default"][k] for k in ("level", "score")})
    for chip in t.V2["chips"]:
        rep = c.post("/api/check", json=chip["request"]).json()
        out[f"v2:{chip['id']}"] = ({k: rep[k] for k in ("level", "score", "risk_score", "reasons")}, chip["expected"]["default"])
    results = json.loads((t.DEMO / "samples_by_level_default_results_v3.json").read_text())
    for slot_id, n, cand in t.V3_MEASURABLE:
        m, _ = t.v3_measure(c, cand["request"], cand.get("screenshot_fixture"), cand.get("media_type"))
        rec = next(s for s in results["slots"] if s["id"] == slot_id)["results"][n - 1]
        out[f"v3c:{slot_id}:{n}"] = (m, {k: rec[k] for k in ("level", "score", "risk_score", "reasons")})
    for chip in t.V3["chips"]:
        if "leakage" not in chip:
            continue
        f = chip["screenshot_fixture"]
        m, _ = t.v3_measure(c, chip["request"], f, None if not f else "image/jpeg" if f.endswith(".jpg") else "image/png")
        e = chip["expected"]["default"]
        out[f"v3:{chip['id']}"] = (m, {k: e[k] for k in ("level", "score", "risk_score", "reasons")})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    with (patch.object(socket.socket, "connect", deny), patch.object(socket.socket, "connect_ex", deny),
          patch.object(socket.socket, "sendto", deny), patch.object(socket, "getaddrinfo", deny), TestClient(app) as c):
        out = measure(c)
    moved = [k for k, (m, s) in out.items() if m["level"] != s["level"]]
    print(f"{len(out)} cases; level differs from MuRIL on {len(moved)}")
    for k in moved + [k for k in out if k not in moved]:
        m, s = out[k]
        flag = "LEVEL " if k in moved else "      "
        print(f"{flag}{k}: MuRIL {s['level']} {s.get('score')}  RoBERTa {m['level']} {m.get('score')} risk {m.get('risk_score')}")
    if a.write:
        path = t.ROBERTA_LOCKS_PATH
        path.write_text(json.dumps({k: m for k, (m, _) in out.items()}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print("wrote", path.relative_to(ROOT))
    else:
        print("\nNothing written. Read the list; if every level is acceptable, rerun with --write.")


if __name__ == "__main__":
    main()
