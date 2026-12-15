"""Frozen rubric/amendment and reminders on invented review inputs only."""
import csv
from pathlib import Path
import re
import subprocess

import pytest

from test_review_pool import (
    POOL, SCORED, cohort, storage, private_input_and_network_tripwire,
    first_review, save_answers,
)
from test_review_modes import no_private_review_inputs
import review_pool as r

ROOT = Path(__file__).absolute().parents[1]
REMINDER = [
    "Rubric: docs/plans/sms_v2_rubric_v1.md. Read it before labelling.",
    "Fraud = the text itself shows a cheat (F1-F6). A link alone is never enough. "
    "Offers and lead generation are non-fraud. Unsure only when the text cannot tell.",
]


@pytest.mark.parametrize("name", ["sms_v2_rubric_v1.md", "sms_v2_prereg_amendment_2.md"])
def test_documents_match_verbatim_fixtures(name):
    assert (ROOT / "docs/plans" / name).read_bytes() == (ROOT / "tests/fixtures" / name).read_bytes()


def test_amendment_2_bullets_are_complete_and_ordered():
    payload = (ROOT / "docs/plans/sms_v2_prereg_amendment_2.md").read_bytes()
    assert re.findall(rb"^- A2\.(\d+) ", payload, re.MULTILINE) == [
        str(i).encode() for i in range(1, 7)
    ]


@pytest.mark.parametrize("name", ["sms_v2_prereg.md", "sms_v2_prereg_amendment_1.md"])
def test_earlier_preregistrations_are_byte_identical_to_head(name):
    result = subprocess.run(
        ["git", "-C", str(ROOT), "show", f"HEAD:docs/plans/{name}"],
        capture_output=True, check=True,
    )
    assert (ROOT / "docs/plans" / name).read_bytes() == result.stdout


@pytest.mark.parametrize("mode", [
    "review", "second", "revisit", "revisit-unsure", "tag-gambling", "fresh",
])
def test_reminder_is_first_output_in_every_mode(storage, cohort, tmp_path, monkeypatch, capsys, mode):
    reviewer, flags = "first", []
    if mode == "second":
        first_review(cohort)
        reviewer, flags = "reviewer3", ["--sample", "second", "--first-reviewer", "first"]
    elif mode in {"revisit", "revisit-unsure"}:
        save_answers(cohort, reviewer, [(cohort.groups[0], "unsure", "other")])
        flags = ["--revisit-groups", "0"] if mode == "revisit" else ["--revisit-unsure"]
    elif mode == "tag-gambling":
        save_answers(cohort, reviewer, [(g, "non-fraud", "other") for g in cohort.groups])
        flags = ["--tag-gambling"]
    elif mode == "fresh":
        # Exercise the actual fresh loader with a wholly invented CSV.
        fresh = tmp_path / "invented_fresh.csv"
        row = dict(id="invented-fresh-1", text="Invented telescope booking confirmation.",
                   group_id="invented-group-1", group_size="1", source="fresh_1",
                   sender_kind="other", language="en", selected="1", inclusion_prob="1",
                   overlap_pool="0", overlap_train="0")
        with fresh.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(row))
            writer.writeheader()
            writer.writerow(row)
        monkeypatch.setattr(r, "FRESH_DIR", storage / "fresh")
        monkeypatch.setattr(r, "load_cohort", lambda *a: pytest.fail("Fresh mode must not load pool inputs"))
        flags = ["--input", "fresh", "--fresh-file", str(fresh)]

    real_review, real_gambling = r.review_loop, r.gambling_loop

    def quit_at_first_prompt(prompt):
        # The rubric must precede even the first request for an answer.
        assert capsys.readouterr().out.splitlines()[:2] == REMINDER
        return "x"

    monkeypatch.setattr(r, "review_loop", lambda *a, **kw: real_review(
        *a, **kw, input_fn=quit_at_first_prompt))
    monkeypatch.setattr(r, "gambling_loop", lambda *a, **kw: real_gambling(
        *a, **kw, input_fn=quit_at_first_prompt))
    argv = ["--reviewer", reviewer, "--pool", str(POOL), "--scored", str(SCORED), *flags]
    # Both initial and resumed invocations must start with the reminder.
    for _ in range(2):
        assert r.main(argv) == 0
        output = capsys.readouterr()
        assert "paused" in output.out.lower() and not output.err


def test_adjudication_record_is_complete_and_contains_no_fixture_message_text(cohort):
    payload = (ROOT / "docs/plans/sms_v2_adjudication_v1.md").read_text(encoding="utf-8")
    assert payload.startswith(
        "# SMS v2 adjudication record v1\n\n"
        "One line per adjudicated group: local group id, final fraud, final purpose, rubric rule. "
        "No message text.\n\n"
    )
    assert payload.splitlines()[4] == (
        "First test kappa 0.489 (reviewer2); re-test kappa 0.692 (reviewer3), "
        "passed (amendment 2 A2.2)."
    )
    table = [line for line in payload.splitlines() if line.startswith("|")]
    assert table[:2] == ["| group id | fraud | purpose | rule | comparison |", "|---|---|---|---|---|"]
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in table[2:]]
    assert len(rows) == 25
    assert len({row[0] for row in rows}) == 25
    rubric = (ROOT / "docs/plans/sms_v2_rubric_v1.md").read_text(encoding="utf-8")
    allowed_rules = set(re.findall(r"^- ([FN]\d+) ", rubric, re.MULTILINE))
    assert allowed_rules == {f"F{i}" for i in range(1, 7)} | {f"N{i}" for i in range(1, 5)}
    for row in rows:
        assert len(row) == 5
        assert row[0].isdecimal()
        assert row[1] in {"fraud", "non-fraud", "unsure"}
        assert row[2] in {"service", "promotion", "personal", "other"}
        assert row[3] in allowed_rules
    with POOL.open(newline="", encoding="utf-8") as stream:
        texts = [row["text"] for row in csv.DictReader(stream)]
    texts.extend(v.text for group in cohort.groups for v in group.variants)
    # A one-character fixture ("x") must not match inside the required word "text".
    # Check message boundaries as well as the record structure above.
    assert all(not re.search(r"(?<!\w)" + re.escape(text) + r"(?!\w)", payload)
               for text in texts if text.strip())
