"""Offline checks for the D39 query wording pilot."""

from collections import Counter
import csv
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

import collect_web_reviews as collector
import eval_web_reviews as evaluator
import eval_web_reviews_v2 as v2
from review_eval import DOMAINS_PATH, Domain, load_manifest
from review_eval_v2 import SPLIT_PATH, load_sample, seeded_sample
from shield.core import net
from shield.links import web_reviews


@pytest.fixture(autouse=True)
def local_only(monkeypatch):
    monkeypatch.setattr(web_reviews, "load_lists", lambda: SimpleNamespace(has_tranco=True, tranco_rank=lambda _: None))
    transport = Mock(side_effect=AssertionError("Unmocked network request"))
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(transport))
    yield
    transport.assert_not_called()


@pytest.fixture
def sample():
    return load_sample(DOMAINS_PATH, SPLIT_PATH)


@pytest.fixture
def credentials(monkeypatch):
    monkeypatch.setenv("DATAFORSEO_LOGIN", "local-test-login")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "local-test-password")


@pytest.fixture
def payload():
    fixture = Path(__file__).parent / "fixtures" / "web_reviews" / "msretro.json"
    return json.loads(fixture.read_text(encoding="utf-8"))


def test_split_is_seeded_stratified_and_disjoint(sample):
    manifest = load_manifest(DOMAINS_PATH)
    assert seeded_sample(reversed(manifest.domains)) == sample
    names = {shop.domain.name for shop in sample}
    assert len(names) == len(sample) == 30
    assert all(shop.domain.target and shop.domain.target != "msretro.com" for shop in sample)
    assert "msretro.com" not in names
    counts = Counter((shop.split, shop.domain.label) for shop in sample)
    assert counts == {("tune", "real"): 7, ("tune", "scam"): 8, ("holdout", "real"): 8, ("holdout", "scam"): 7}
    tune = {shop.domain.name for shop in sample if shop.split == "tune"}
    holdout = {shop.domain.name for shop in sample if shop.split == "holdout"}
    assert tune.isdisjoint(holdout)


def test_changed_split_is_rejected_before_collection(tmp_path, monkeypatch, capsys):
    with SPLIT_PATH.open(newline="", encoding="utf-8") as file:
        rows = list(csv.reader(file))
    rows[1][2], rows[8][2] = rows[8][2], rows[1][2]  # Preserve counts, change assignments.
    split = tmp_path / "split.csv"
    with split.open("w", newline="", encoding="utf-8") as file:
        csv.writer(file).writerows(rows)
    prompt = Mock()
    monkeypatch.setattr("builtins.input", prompt)
    assert collector.main(["--wording", "B", "--run", "--max-queries", "30"], split_path=split,
                          raw_v2_dir=tmp_path / "raw") == 2
    assert "does not match the pre-registered sample" in capsys.readouterr().out
    prompt.assert_not_called()


def test_scores_use_or_without_double_counting_and_enumerate_all_combinations():
    def domain(name, label):
        return Domain(name, label, name, None)

    half = v2.Half({
        domain("real.example", "real"): frozenset("C"),
        domain("first.example", "scam"): frozenset("AB"),
        domain("second.example", "scam"): frozenset("D"),
        domain("third.example", "scam"): frozenset(),
    }, [])
    result = {row.wordings: row for row in v2.score(half)}
    assert set(result) == set("A B C D AB AC AD BC BD CD ABC ABD ACD BCD ABCD".split())
    assert result["AB"] == v2.Score("AB", 0, 1)
    assert result["BD"] == v2.Score("BD", 0, 2)
    assert result["ABCD"] == v2.Score("ABCD", 1, 2)


def test_choosing_rule_prioritizes_zero_false_warnings_then_catches_then_length_then_alphabetical():
    rows = [v2.Score("A", 0, 0), v2.Score("D", 0, 2), v2.Score("CD", 0, 3),
            v2.Score("B", 0, 2), v2.Score("AB", 0, 3), v2.Score("AC", 0, 3), v2.Score("C", 1, 8),
            v2.Score("ABC", 0, 3)]
    assert v2.choose(rows) == v2.Score("AB", 0, 3)
    assert v2.choose(row for row in rows if len(row.wordings) == 1) == v2.Score("B", 0, 2)
    assert v2.choose([v2.Score("A", 0, 0), v2.Score("B", 0, 0)]) == v2.Score("A", 0, 0)
    assert v2.choose([v2.Score("A", 1, 2)]) is None


@pytest.mark.parametrize(("false_warnings", "caught", "expected"), [(1, 3, True), (2, 3, False), (0, 2, False)])
def test_adoption_requires_both_holdout_gates(false_warnings, caught, expected):
    assert v2.adoption_met(v2.Score("B", false_warnings, caught), v2.Score("A", 0, 1)) is expected


def test_dry_run_prints_the_full_spend_without_prompt_or_writes(tmp_path, monkeypatch, capsys, credentials):
    prompt = Mock()
    monkeypatch.setattr("builtins.input", prompt)
    raw = tmp_path / "raw_v2"
    assert collector.main(["--wording", "all"], raw_v2_dir=raw) == 0
    output = capsys.readouterr().out
    assert "Queries to send: 90" in output and "$0.180" in output
    assert "Dry run only" in output
    assert not raw.exists()
    prompt.assert_not_called()


@pytest.mark.parametrize("args", [
    ["--wording", "B"], ["--wording", "B", "--max-queries", "29"], ["--wording", "B", "--max-queries", "31"],
    ["--wording", "all", "--max-queries", "90"], ["--wording", "B", "--max-queries", "30", "--retry-uncertain"],
])
def test_paid_run_refuses_invalid_caps_and_flags_before_prompt(tmp_path, monkeypatch, credentials, args):
    prompt = Mock()
    monkeypatch.setattr("builtins.input", prompt)
    raw = tmp_path / "raw_v2"
    assert collector.main([*args, "--run"], raw_v2_dir=raw) == 2
    assert not raw.exists()
    prompt.assert_not_called()


def test_paid_run_requires_the_exact_count(tmp_path, monkeypatch, capsys, credentials):
    prompt = Mock(return_value="yes")
    monkeypatch.setattr("builtins.input", prompt)
    raw = tmp_path / "raw_v2"
    assert collector.main(["--wording", "B", "--run", "--max-queries", "30"], raw_v2_dir=raw) == 2
    assert "query count was not confirmed" in capsys.readouterr().out
    prompt.assert_called_once_with("Type 30 to confirm the number of paid queries: ")
    assert not raw.exists()


def test_paid_runs_dispatch_each_slot_at_most_once(tmp_path, monkeypatch, capsys, credentials, payload, sample):
    calls = []

    def respond(request):
        task, = json.loads(request.content)
        assert request.method == "POST" and str(request.url) == net.REVIEW_URL
        calls.append(task)
        if len(calls) == 1:
            return httpx.Response(200, json={"status_code": 40101, "status_message": "discard this"})
        if len(calls) == 2:
            return httpx.Response(200, json={"status_code": 20000, "echo": "local-test-password"})
        return httpx.Response(200, json=payload)

    monkeypatch.setattr(net, "_transport", httpx.MockTransport(respond))
    monkeypatch.setenv("SHIELD_REVIEW_LOCATION_CODE", "2356")
    prompt = Mock(return_value="30")
    monkeypatch.setattr("builtins.input", prompt)
    raw, raw_v1 = tmp_path / "raw_v2", tmp_path / "raw"
    for wording, code in (("B", 1), ("C", 0), ("D", 0)):
        args = ["--wording", wording, "--run", "--max-queries", "30"]
        assert collector.main(args, raw_dir=raw_v1, raw_v2_dir=raw) == code
        assert collector.main(args, raw_dir=raw_v1, raw_v2_dir=raw) == 0

    assert prompt.call_count == 3
    for start, template in enumerate(("{domain} scam", "{domain} complaints", "is {domain} legit")):
        assert calls[start * 30:(start + 1) * 30] == [
            {"keyword": template.format(domain=shop.domain.target), "location_code": 2840,
             "language_code": "en", "device": "desktop", "depth": 10}
            for shop in sample
        ]
    assert len(calls) == 90 and not raw_v1.exists()
    for shop, category in zip(sample[:2], ("provider_error", "bad_response"), strict=True):
        saved = shop.domain.raw_file(raw / "B").read_text()
        record = json.loads(saved)
        assert record["error_category"] == category and record["response"] is None
        assert "discard this" not in saved and "local-test-password" not in saved
    assert "local-test-password" not in capsys.readouterr().out


def test_pre_dispatch_failure_gets_at_most_one_retry(tmp_path, monkeypatch, credentials, sample):
    raw = tmp_path / "raw_v2"
    monkeypatch.setenv("SHIELD_REVIEW_TIMEOUT_S", "0")
    prompt = Mock(return_value="30")
    monkeypatch.setattr("builtins.input", prompt)
    args = ["--wording", "B", "--run", "--max-queries", "30"]
    assert collector.main(args, raw_v2_dir=raw) == 1
    first_path = sample[0].domain.raw_file(raw / "B")
    assert json.loads(first_path.read_text())["error_category"] == "refused_before_send"
    assert collector.main(args, raw_v2_dir=raw) == 1
    assert len(list((raw / "B" / "history").glob("*.json"))) == 30
    assert collector.main(args, raw_v2_dir=raw) == 0
    assert prompt.call_count == 2


def test_evaluation_selects_before_reading_holdout_and_writes_only_once(tmp_path, monkeypatch, sample, payload):
    raw, raw_v1 = tmp_path / "raw_v2", tmp_path / "raw"
    report, old_report = tmp_path / "v2.md", tmp_path / "v1.md"
    raw_v1.mkdir()
    for wording in "BCD":
        (raw / wording).mkdir(parents=True)
    included = {(split, label): [shop.domain for shop in sample if shop.split == split and shop.domain.label == label]
                for split in ("tune", "holdout") for label in ("real", "scam")}
    first_tune_scam, second_tune_scam, *_ = included["tune", "scam"]
    first_holdout_scam, second_holdout_scam, third_holdout_scam, *_ = included["holdout", "scam"]
    first_holdout_real, second_holdout_real, *_ = included["holdout", "real"]
    flags = {"A": {first_holdout_scam}, "B": {first_tune_scam, second_holdout_scam, first_holdout_real},
             "C": {second_tune_scam, third_holdout_scam}, "D": set(included["holdout", "scam"])}
    for shop in sample:
        domain = shop.domain
        for wording in "ABCD":
            directory = raw_v1 if wording == "A" else raw / wording
            if domain == second_holdout_real and wording == "D":
                record = {"response": None, "error_category": "provider_error", "provider_status": 40101}
            else:
                # The saved fail/pass shapes exercise production parsing with the sampled brand.
                response = payload if domain in flags[wording] else {
                    "status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": []}]}],
                }
                label = domain.target.split(".")[0]
                response = json.loads(json.dumps(response).lower().replace("ms retro", label).replace("msretro", label))
                record = {"response": response}
            domain.raw_file(directory).write_text(json.dumps(record), encoding="utf-8")

    calls = []
    read_half, choose = v2.read_half, v2.choose

    def read_spy(shops, split, raw_dirs):
        calls.append(split)
        return read_half(shops, split, raw_dirs)

    def choose_spy(scores):
        calls.append("choose")
        return choose(scores)

    monkeypatch.setattr(v2, "read_half", read_spy)
    monkeypatch.setattr(v2, "choose", choose_spy)
    missing = first_holdout_scam.raw_file(raw / "B")
    saved = missing.read_bytes()
    missing.unlink()
    options = dict(raw_dir=raw_v1, raw_v2_dir=raw, report_path=old_report, report_v2_path=report)
    assert evaluator.main(["--v2"], **options) == 2
    assert calls == [] and not report.exists()
    missing.write_bytes(saved)

    assert evaluator.main(["--v2"], **options) == 0
    assert calls == ["tune", "choose", "holdout"]
    assert not old_report.exists()
    text = report.read_text(encoding="utf-8")
    assert "Selected **BC**" in text
    assert "| holdout | 7 / 8 | 7 / 7 |" in text
    assert "provider_error (provider 40101)" in text
    assert "| A | 0 | 1 |" in text and "| BC | 1 | 2 |" in text and "| D | 0 | 7 |" in text
    assert "Does not meet the pilot adoption rule" in text
    assert evaluator.main(["--v2"], **options) == 2
    assert calls == ["tune", "choose", "holdout"]
    assert report.read_text(encoding="utf-8") == text
