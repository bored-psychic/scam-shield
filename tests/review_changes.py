"""List, and after review record, the rows whose Report changed on purpose since the CT08 schema-5 digests (tests/fixtures/ct08_v5_digests.json) and the
golden reference (tests/golden/email_reference.json, roberta_reference.json for RoBERTa). Runs on the head this process loads, and records under
that head's key: RoBERTa by default since D51, SHIELD_TEXT_HEAD=muril for MuRIL, SHIELD_TEXT_HEAD=baseline for TF-IDF.

    .venv/bin/python tests/review_changes.py                     # print every changed row: name, level, reasons. Writes nothing.
    .venv/bin/python tests/review_changes.py --record "why"      # after reading that list: record those rows, with the reason, in
                                                                 #   tests/fixtures/ct08_reviewed_changes.json and tests/golden/email_reference_reviewed.json

The tests still compare every row byte for byte; a recorded row is compared against its new digest. Never record a row you have not read.
No network: analyse() runs offline (live=False) and the golden part uses its frozen link lists."""
import argparse, hashlib, json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests"), str(ROOT / "tests" / "golden")]
from unittest.mock import patch

import pytest

from shield import config
from shield.core.lang import detect_lang


def ct08_changes():
    import test_contracts as tc
    from shield.core.report import to_report
    from shield.core.router import analyse
    tm, um = tc.load_text_model(), tc.load_url_model()
    kind = config.text_head_choice()[0]
    digests = json.load(open(tc.CT08_PATH))[kind]
    reviewed = {th: v["digest"] for th, v in json.load(open(tc.CT08_REVIEWED_PATH)).get(kind, {}).items()}
    out = {}
    for eo in (False, True):
        with patch.object(config, "ENGLISH_ONLY", eo):
            for _, name, text in tc.inputs() + [("probe", n, t) for n, t in tc.PROBES]:
                if eo and detect_lang(text) not in ("en", "unknown"):
                    continue
                d = to_report(text, analyse(text, tm, um)).model_dump(mode="json")
                adv = [tc.CT08_ADVICE_RENAMES.get(x, x) for x in d["advice"]]
                got = hashlib.sha256(json.dumps([d["level"], d["reasons"], adv, d["risk_score"]], ensure_ascii=False).encode()).hexdigest()
                th = hashlib.sha256(text.encode()).hexdigest()
                if got != reviewed.get(th, digests.get(th)) and th not in out:
                    out[th] = {"name": name, "digest": got, "level": d["level"], "reasons": d["reasons"]}
    return kind, out


def golden_changes():
    import email_golden as eg
    pytest.main(["-q", "-p", "no:cacheprovider", "-p", "email_golden",
                 "tests/golden/test_email_golden.py::test_non_email_reports_match_pre_email_reference"])
    head = eg.text_head()
    ref = json.loads(eg.reference_path(head).read_text())["heads"][head]
    rev = json.loads((ROOT / "tests/golden/email_reference_reviewed.json").read_text())["heads"].get(head, {})
    act = eg.compact(eg.cases)
    full = {g: {r[-2]: r[-1] for r in (eg.cases[g] if g == "demo" else eg.cases[g]["rows"])} for g in eg.cases}
    out = {}
    for g in act:
        want = {r[-2]: rev.get(g, {}).get(r[-2], {}).get("digest", r[-1]) for r in ref[g]["rows"]}
        for r in act[g]["rows"]:
            if want.get(r[-2]) != r[-1]:
                rep = full[g][r[-2]]
                out.setdefault(g, {})[r[-2]] = {"digest": r[-1], "level": rep["level"], "reasons": rep["reasons"]}
    return head, out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--record", metavar="REASON")
    a = ap.parse_args()
    kind, ct = ct08_changes()
    head, gd = golden_changes()
    print(f"\nCT08 ({kind}): {len(ct)} changed rows")
    for v in ct.values():
        print(f"  {v['name']}: {v['level']} {v['reasons']}")
    print(f"Golden ({head}): {sum(len(x) for x in gd.values())} changed rows")
    for g, rows in gd.items():
        for n, v in rows.items():
            print(f"  {g} / {n}: {v['level']} {v['reasons']}")
    if not a.record:
        print("\nNothing written. Read the rows above; if every change is intended, rerun with --record \"<why>\".")
        return
    p = ROOT / "tests/fixtures/ct08_reviewed_changes.json"
    d = json.loads(p.read_text())
    d.setdefault(kind, {}).update({th: {"name": v["name"], "digest": v["digest"], "level": v["level"], "change": a.record} for th, v in ct.items()})
    p.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")
    p = ROOT / "tests/golden/email_reference_reviewed.json"
    d = json.loads(p.read_text())
    for g, rows in gd.items():
        d["heads"].setdefault(head, {}).setdefault(g, {}).update({n: {"digest": v["digest"], "change": a.record} for n, v in rows.items()})
    p.write_text(json.dumps(d, indent=1) + "\n")
    print("Recorded.")


if __name__ == "__main__":
    main()
