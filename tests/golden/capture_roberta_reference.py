"""Capture the golden Report reference for the opt-in RoBERTa head (D31) into tests/golden/roberta_reference.json.

    SHIELD_TEXT_HEAD=roberta .venv/bin/python tests/golden/capture_roberta_reference.py

The shipped heads' reference (email_reference.json) predates the email checks and is never regenerated. RoBERTa did not exist then, so its
reference is a lock of the current code's Reports: the same contract and demo cases, the same frozen link lists and clock, the same normalisation
as test_email_golden.py. Run it once when the head is added (or a new RoBERTa bundle replaces it), read the CT08 and demo diffs first, and commit
the file with the change that explains it. Later behaviour changes go through tests/review_changes.py like the other heads."""
import json, os, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
os.chdir(ROOT)
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests"), str(HERE)]
if os.environ.get("SHIELD_TEXT_HEAD") != "roberta":
    raise SystemExit("set SHIELD_TEXT_HEAD=roberta")

import email_golden
import test_email_golden
from shield import config


def write():
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    data = {"base_commit": commit, "captured_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "note": "RoBERTa head reference on the current code (not a pre-email reference); same cases and normalisation as email_reference.json",
            "model_versions": config.model_versions(), "heads": {"roberta": email_golden.compact(email_golden.cases)}}
    path = email_golden.reference_path("roberta")
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    rows = sum(len(g["rows"]) for g in data["heads"]["roberta"].values())
    print(f"wrote {path.relative_to(ROOT)}: {rows} Reports at {commit}")


email_golden.assert_reference = write   # the test's own capture flow, writing instead of comparing
test_email_golden.test_non_email_reports_match_pre_email_reference()
