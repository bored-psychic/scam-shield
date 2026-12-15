"""Revisit and gambling mode checks use invented cohorts and fixture logs only."""
import copy
import json
import os
from pathlib import Path

import pytest

from test_review_pool import (cohort, storage, private_input_and_network_tripwire,
                              save_answers, first_review, POOL, SCORED)
import review_pool as r


def run_cli(monkeypatch, reviewer, flags, answers):
    iterator = iter(answers)
    real_review, real_gambling = r.review_loop, r.gambling_loop
    output, prompts = [], []

    def answer(prompt):
        prompts.append(prompt)
        return next(iterator, "x")

    monkeypatch.setattr(r, "review_loop", lambda *a, **kw: real_review(
        *a, **kw, input_fn=answer, output_fn=output.append))
    monkeypatch.setattr(r, "gambling_loop", lambda *a, **kw: real_gambling(
        *a, **kw, input_fn=answer, output_fn=output.append))
    code = r.main(["--reviewer", reviewer, "--pool", str(POOL), "--scored", str(SCORED), *flags])
    # Restore here so multiple invocations never wrap a prior injected loop.
    monkeypatch.setattr(r, "review_loop", real_review)
    monkeypatch.setattr(r, "gambling_loop", real_gambling)
    return code, output, prompts


def shown_ids(output):
    return [int(line.split()[1]) for line in output if line.startswith("Group ")]


@pytest.fixture(autouse=True)
def no_private_review_inputs(monkeypatch):
    """Only synthetic test subdirectories may be opened beneath private reviews."""
    path_open, os_open = Path.open, os.open
    review_root = r.ROOT / "data/collected/phones/review"

    def guard(value):
        if isinstance(value, (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(value)).absolute()
            if review_root in path.parents:
                assert any(part.startswith("synthetic-test-") for part in path.parts)

    def safe_open(path, *args, **kwargs):
        guard(path)
        return path_open(path, *args, **kwargs)

    def safe_os_open(path, *args, **kwargs):
        guard(path)
        return os_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", safe_open)
    monkeypatch.setattr(os, "open", safe_os_open)


def test_revisit_only_requested_is_blind_and_append_only(storage, cohort, monkeypatch):
    path = first_review(cohort)
    before = path.read_bytes()
    selected = [cohort.groups[2].id, cohort.groups[5].id]
    code, output, prompts = run_cli(monkeypatch, "first", ["--revisit-groups", "2,5"], ["u", "o", "n", "p"])
    assert code == 0 and set(shown_ids(output)) == set(selected)
    assert len(shown_ids(output)) == 2 and len(prompts) == 4
    assert path.read_bytes().startswith(before)
    assert len(path.read_bytes().splitlines()) == len(before.splitlines()) + 2
    assert not any("Previous" in line or "seconds_spent" in line or "utc_time" in line for line in output)
    log = r.read_log(path)
    assert log.latest[(shown_ids(output)[0], cohort.groups[shown_ids(output)[0]].ids[0])]["fraud"] == "unsure"
    # Prior answer values do not affect the screen for a fixed selected pass.
    save_answers(cohort, "first", [(cohort.groups[g], "fraud", "personal") for g in selected])
    code, different_answers_output, _ = run_cli(monkeypatch, "first", ["--revisit-groups", "2,5"], ["u", "o", "n", "p"])
    assert code == 0 and different_answers_output == output


def test_revisit_unsure_latest_per_variant_and_union(storage, cohort, monkeypatch):
    path = first_review(cohort)
    save_answers(cohort, "first", [(cohort.groups[0], "unsure", "other"),
                                    (cohort.groups[1], "unsure", "service")])
    save_answers(cohort, "first", [(cohort.groups[1], "non-fraud", "service")])
    fd = os.open(path, os.O_WRONLY | os.O_APPEND)
    try:
        r.append_records(fd, [r.judgement(cohort.groups[2], cohort.groups[2].ids, "unsure", "personal",
                                          "first", cohort.pool_sha256, 1)])
        # Only one variant of a multi-row group is unsure; latest wins per row.
        r.append_records(fd, [r.judgement(cohort.groups[0], [cohort.groups[0].ids[0]], "non-fraud", "service",
                                          "first", cohort.pool_sha256, 1)])
    finally:
        os.close(fd)
    assert set(r.revisit_order(cohort, r.read_log(path), unsure=True)) == {0, 2}
    code, output, _ = run_cli(monkeypatch, "first", ["--revisit-unsure"], ["n", "s", "n", "s"])
    assert code == 0 and set(shown_ids(output)) == {0, 2}
    assert r.revisit_order(cohort, r.read_log(path), unsure=True) == []
    assert set(r.revisit_order(cohort, r.read_log(path), "4,4", unsure=True)) == {4}


@pytest.mark.parametrize("requested", ["99999", "-1", "", "0,", "0,private", "0 1", "0,,1"])
def test_bad_revisit_ids_refused_without_creating_labels(storage, monkeypatch, capsys, requested):
    assert run_cli(monkeypatch, "adjudicated", ["--revisit-groups", requested], [])[0] == 1
    assert not r.reviewer_path("adjudicated").exists()
    assert "private" not in capsys.readouterr().err


def test_adjudicated_revisit_and_back_append_without_revealing(storage, cohort, monkeypatch):
    code, output, _ = run_cli(monkeypatch, "adjudicated", ["--revisit-groups", "0,4"],
                              ["f", "o", "b", "n", "p", "u", "s"])
    assert code == 0 and shown_ids(output) == [0, 4, 0, 4]
    records = [json.loads(line) for line in r.reviewer_path("adjudicated").read_bytes().splitlines()]
    assert len(records) == 3 and records[0]["group_id"] == records[1]["group_id"]
    assert all(record["reviewer"] == "adjudicated" for record in records)
    assert records[0]["fraud"] == "fraud" and records[1]["fraud"] == "non-fraud"
    assert "Previous" not in "\n".join(output)


@pytest.mark.parametrize("mode", [["--revisit-unsure"], ["--tag-gambling"], ["--revisit-groups", "0"]])
def test_modes_refuse_fresh_and_second_before_loading(storage, monkeypatch, mode):
    def forbidden(*args):
        pytest.fail("Mode must fail before loading any cohort")
    monkeypatch.setattr(r, "load_cohort", forbidden)
    monkeypatch.setattr(r, "load_fresh", forbidden)
    assert r.main(["--reviewer", "first", "--input", "fresh", *mode]) == 1
    assert r.main(["--reviewer", "second", "--sample", "second", *mode]) == 1
    assert r.main(["--reviewer", "first", "--revisit-unsure", "--tag-gambling"]) == 1


@pytest.fixture
def gambling_cohort():
    examples = [("RUMMY cash offer", "promotion"), ("ordinary sale", "promotion"),
                ("unrelated text", "other"), ("BETTING warning", "service"),
                ("alphabet soup", "promotion"), ("Place a BET", "promotion"),
                ("teen patti", "promotion"), ("Dream11 match", "personal")]
    groups = tuple(r.Group(i, (r.Variant(f"invented-{i}", text, "en", "other"),))
                   for i, (text, _) in enumerate(examples))
    return r.Cohort(groups, frozenset(), frozenset(), "a"*64, "b"*64), examples


def test_gambling_candidates_latest_deterministic_and_all_other(storage, gambling_cohort):
    cohort, examples = gambling_cohort
    path = save_answers(cohort, "first", [(g, "non-fraud", purpose)
                       for g, (_, purpose) in zip(cohort.groups, examples)])
    log = r.read_log(path)
    assert set(r.gambling_candidates(cohort, log)) == {0, 2, 5, 6}
    assert r.gambling_candidates(cohort, log) == r.gambling_candidates(cohort, log)
    save_answers(cohort, "first", [(cohort.groups[0], "non-fraud", "personal"),
                                    (cohort.groups[1], "non-fraud", "other")])
    assert set(r.gambling_candidates(cohort, r.read_log(path))) == {1, 2, 5, 6}
    incomplete = copy.deepcopy(log)
    incomplete.latest.pop((0, cohort.groups[0].ids[0]))
    with pytest.raises(r.ReviewError, match="Complete both"):
        r.gambling_candidates(cohort, incomplete)


@pytest.mark.parametrize("word", ["rummy", "ludo", "jackpot", "casino", "poker", "teenpatti", "teen patti",
    "betting", "bet", "spin", "real cash", "win cash", "fantasy", "dream11", "my11circle", "jeeto",
    "satta", "matka", "lottery"])
def test_gambling_fixed_case_insensitive_pattern(word):
    assert r.GAMBLING_PATTERN.search(word.upper())


def test_gambling_cli_separate_append_only_resumes_and_labels_unchanged(storage, gambling_cohort, monkeypatch):
    cohort, examples = gambling_cohort
    monkeypatch.setattr(r, "load_cohort", lambda *a: cohort)
    path = save_answers(cohort, "first", [(g, "non-fraud", purpose)
                       for g, (_, purpose) in zip(cohort.groups, examples)])
    before = path.read_bytes()
    code, output, prompts = run_cli(monkeypatch, "first", ["--tag-gambling"], ["y", "b", "n", "x"])
    assert code == 0 and shown_ids(output) == [2, 0, 2, 0]
    assert all(prompt == "Real-money gaming or betting promotion? [y]es / [n]o; [b] back; [x] quit" for prompt in prompts)
    tag_path = r.gambling_path("first")
    saved = tag_path.read_bytes()
    records = [json.loads(line) for line in saved.splitlines()]
    assert len(records) == 2 and records[0]["group_id"] == records[1]["group_id"]
    assert [record["gambling"] for record in records] == [True, False]
    assert all(set(record) == {"version", "group_id", "ids", "gambling", "reviewer", "pool_sha256", "utc_time"}
               for record in records)
    assert r.read_gambling_log(tag_path, cohort, "first")[records[0]["group_id"]]["gambling"] is False
    code, resumed, _ = run_cli(monkeypatch, "first", ["--tag-gambling"], ["y", "n", "y"])
    assert code == 0 and len(shown_ids(resumed)) == 3
    assert records[0]["group_id"] not in shown_ids(resumed)
    assert tag_path.read_bytes().startswith(saved) and path.read_bytes() == before
    assert len(r.read_gambling_log(tag_path, cohort, "first")) == 4


def test_gambling_path_guards_and_invalid_log(storage, gambling_cohort, tmp_path, monkeypatch, capsys):
    cohort, examples = gambling_cohort
    monkeypatch.setattr(r, "load_cohort", lambda *a: cohort)
    save_answers(cohort, "first", [(g, "non-fraud", purpose)
                 for g, (_, purpose) in zip(cohort.groups, examples)])
    path = r.gambling_path("first")
    path.symlink_to(tmp_path / "missing")
    assert run_cli(monkeypatch, "first", ["--tag-gambling"], [])[0] == 1
    assert "Symlink" in capsys.readouterr().err
    path.unlink()
    path.write_bytes(b'{"PRIVATE_ERROR":')
    assert run_cli(monkeypatch, "first", ["--tag-gambling"], [])[0] == 1
    assert "PRIVATE_ERROR" not in capsys.readouterr().err
    monkeypatch.setattr(r, "REVIEW_DIR", Path(__file__).parent / "fixtures")
    with pytest.raises(r.ReviewError, match="git-ignored"):
        r.gambling_path("first")
