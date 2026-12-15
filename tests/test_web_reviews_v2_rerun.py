"""Offline checks for the one audited rerun of the saved web review results."""

from datetime import datetime, timedelta, timezone
import json
import os
from unittest.mock import Mock

import pytest

import eval_web_reviews as evaluator
import eval_web_reviews_v2 as v2
from review_eval import Domain
from review_eval_v2 import Shop
from shield.core import net


@pytest.fixture
def pilot(tmp_path, monkeypatch):
    shops = []
    for split in ("tune", "holdout"):
        for label in ("real", "scam"):
            name = f"{split}-{label}.example"
            shops.append(Shop(Domain(name, label, name, None), split))
    monkeypatch.setattr(v2, "load_sample", lambda *_: shops)
    blocked = Mock(side_effect=AssertionError("The evaluator must remain offline"))
    monkeypatch.setattr(net, "request", blocked)
    domains = tmp_path / "domains.csv"
    domains.write_text("domain,source_note\n" + "".join(f"{shop.domain.name},Test\n" for shop in shops), encoding="utf-8")
    raw = tmp_path / "raw"
    raw_v2 = tmp_path / "raw_v2"
    report = tmp_path / "v2.md"
    old_date = datetime.now(timezone.utc) - timedelta(days=1)
    for directory in (raw, *(raw_v2 / wording for wording in "BCD")):
        directory.mkdir(parents=True)
        for shop in shops:
            save_response(shop.domain.raw_file(directory), old_date)
    options = dict(domains_path=domains, raw_dir=raw, raw_v2_dir=raw_v2, report_v2_path=report)
    yield options, report, shops[0].domain.raw_file(raw_v2 / "B")
    blocked.assert_not_called()


def save_response(path, collected_at):
    response = {"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": []}]}]}
    path.write_text(json.dumps({"collected_at": collected_at.isoformat(), "response": response}), encoding="utf-8")


def write_legacy_report(report, *, tune_real=0):
    original = (
        "# Web reviews evaluation v2\n\n## Coverage\n\n"
        f"| tune | {tune_real} / 1 | 0 / 1 |\n| holdout | 0 / 1 | 0 / 1 |\n\n"
        "## First-run notes\n\nWording B failed authentication. Preserve this note.\n"
    )
    report.write_text(original, encoding="utf-8")
    return original


def test_existing_report_requires_again_even_with_zero_coverage(pilot, monkeypatch, capsys):
    options, report, _ = pilot
    original = write_legacy_report(report)
    score = Mock(side_effect=AssertionError("Scoring must be refused"))
    monkeypatch.setattr(v2, "read_half", score)

    assert evaluator.main(["--v2"], **options) == 2
    assert "The v2 report already exists" in capsys.readouterr().out
    assert report.read_text(encoding="utf-8") == original
    score.assert_not_called()


def test_scored_run_requires_recorded_collection_change(pilot, monkeypatch, capsys):
    options, report, saved_response = pilot
    original = write_legacy_report(report, tune_real=1)
    os.utime(saved_response)  # A file modification time is not a collection record.
    score = Mock(side_effect=AssertionError("Scoring must be refused"))
    monkeypatch.setattr(v2, "read_half", score)

    assert evaluator.main(["--v2", "--again", "Try again"], **options) == 2
    assert "no newer collection is recorded" in capsys.readouterr().out
    assert report.read_text(encoding="utf-8") == original
    score.assert_not_called()


def test_zero_coverage_rerun_preserves_report_and_logs_both_runs(pilot, capsys):
    options, report, _ = pilot
    original = write_legacy_report(report)
    initial = datetime.fromtimestamp(report.stat().st_mtime, tz=timezone.utc).isoformat()
    args = ["--v2", "--again", "Wording B re-collected | authentication corrected"]

    assert evaluator.main(args, **options) == 0
    updated = report.read_text(encoding="utf-8")
    assert updated.startswith(original)
    assert updated.count("## Run log\n") == 1
    assert f"| {initial} | Initial | Initial offline evaluation (original report) | 0 | 0 |" in updated
    rerun, = (line for line in updated.splitlines() if " | Rerun | " in line)
    assert datetime.fromisoformat(rerun.split("|")[1].strip()).tzinfo == timezone.utc
    assert "| Rerun | Wording B re-collected &#124; authentication corrected | 2 | 2 |" in rerun

    assert evaluator.main(args, **options) == 2
    assert "The one v2 rerun has already been logged" in capsys.readouterr().out
    assert report.read_text(encoding="utf-8") == updated


def test_new_collection_allows_one_rerun_after_scoring(pilot, capsys):
    options, report, saved_response = pilot
    args = ["--v2", "--again", "A newer saved collection record"]
    assert evaluator.main(["--v2"], **options) == 0
    original = report.read_text(encoding="utf-8")
    first_row, = (line for line in original.splitlines() if " | Initial | " in line)
    assert "| Initial | Initial offline evaluation | 2 | 2 |" in first_row

    assert evaluator.main(args, **options) == 2
    assert "no newer collection is recorded" in capsys.readouterr().out
    assert report.read_text(encoding="utf-8") == original
    save_response(saved_response, datetime.now(timezone.utc))
    assert evaluator.main(args, **options) == 0
    updated = report.read_text(encoding="utf-8")
    assert first_row in updated
    assert "| Rerun | A newer saved collection record | 2 | 2 |" in updated

    save_response(saved_response, datetime.now(timezone.utc))
    assert evaluator.main(args, **options) == 2
    assert "The one v2 rerun has already been logged" in capsys.readouterr().out
    assert report.read_text(encoding="utf-8") == updated
