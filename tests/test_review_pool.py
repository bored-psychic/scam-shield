"""Synthetic fixtures only; never run either tool against private messages."""
import builtins
import copy
import csv
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import uuid

import pytest

ROOT = Path(__file__).absolute().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import review_pool as r
import review_agreement as a

FIXTURES = ROOT / "tests/fixtures"
POOL = FIXTURES / "review_pool.csv"
SCORED = FIXTURES / "review_pool_scored.csv"


@pytest.fixture(autouse=True)
def private_input_and_network_tripwire(monkeypatch):
    """No private read is permitted, even if a default path leaks into a test."""
    original_open = Path.open
    original_builtin = builtins.open
    original_os_open = os.open

    def guard(path):
        if isinstance(path, (str, bytes, os.PathLike)):
            value = os.fsdecode(path)
            parts = tuple(p.lower() for p in Path(value).parts)
            assert not any(x == "data" and y == "real" for x, y in zip(parts, parts[1:]))
            assert "real_test_v1.csv" not in parts
            assert Path(value).absolute() not in {r.POOL, r.SCORED}

    def path_open(path, *args, **kwargs):
        guard(path)
        return original_open(path, *args, **kwargs)

    def builtin_open(path, *args, **kwargs):
        guard(path)
        return original_builtin(path, *args, **kwargs)

    def os_open(path, *args, **kwargs):
        guard(path)
        return original_os_open(path, *args, **kwargs)

    def no_network(*args, **kwargs):
        raise AssertionError("Network use is forbidden")

    monkeypatch.setattr(Path, "open", path_open)
    monkeypatch.setattr(builtins, "open", builtin_open)
    monkeypatch.setattr(os, "open", os_open)
    monkeypatch.setattr(socket, "socket", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(socket, "getaddrinfo", no_network)


@pytest.fixture
def storage(monkeypatch):
    # Only this test-created synthetic directory may be cleaned up. No existing
    # private review file is opened, enumerated, or removed by the test suite.
    directory = r.REVIEW_DIR / ("synthetic-test-" + uuid.uuid4().hex)
    directory.mkdir(mode=0o700, parents=True)
    monkeypatch.setattr(r, "REVIEW_DIR", directory)
    yield directory
    for output in directory.iterdir():
        assert subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", "--", str(output)],
                              capture_output=True).returncode == 0
    shutil.rmtree(directory)


@pytest.fixture
def cohort():
    return r.load_cohort(POOL, SCORED)


def save_answers(cohort, reviewer, choices, fd=None):
    path = r.reviewer_path(reviewer)
    owned = fd is None
    if owned:
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        for group, fraud, purpose in choices:
            r.append_records(fd, [r.judgement(group, group.ids, fraud, purpose, reviewer, cohort.pool_sha256, 2.0)])
    finally:
        if owned:
            os.close(fd)
    return path


def run_loop(cohort, reviewer, answers, order=None, clock=None):
    path = r.reviewer_path(reviewer)
    output, prompts = [], []
    iterator = iter(answers)

    def answer(prompt):
        prompts.append(prompt)
        try:
            return next(iterator)
        except StopIteration:
            raise EOFError from None

    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        r.review_loop(cohort, reviewer, order or r.ordered_groups(cohort), fd, r.read_log(path),
                      input_fn=answer, output_fn=output.append, **({"clock": clock} if clock else {}))
    finally:
        os.close(fd)
    return output, prompts


def test_grouping_matches_reference_and_preserves_all_variants(cohort):
    assert len(cohort.groups) == 85
    assert len(cohort.groups[0].variants) == 3  # original group + normalized near twin
    assert len(cohort.groups[1].variants) == 2  # exact short strings merge
    assert cohort.groups[2].variants[0].text == cohort.groups[3].variants[0].text == ""
    assert cohort.groups[2].id != cohort.groups[3].id  # empties never merge
    assert sum(len(g.variants) for g in cohort.groups) == 88
    # Transitive near pairs connect even when the endpoints do not reach .70.
    assert r.merged_ids([0, 1, 2], ["abcdefghijk", "abcdefghijklmn", "defghijklmn"]) == [0, 0, 0]
    assert r.merged_ids([0, 0], ["", ""]) == [0, 0]


def test_screen_whitelist_and_every_row_masked(cohort):
    screen = "\n".join(r.render_group(g, i, len(cohort.groups)) for i, g in enumerate(cohort.groups, 1))
    for forbidden in ("HIDDEN_", "label", "label_priority", "flagged", "prediction", "score", "0.987654321",
                      "PRIVATE_GROUP_", "SYNTHETIC_", "9876543210", "123456789012", "fixture.person@okaxis"):
        assert forbidden not in screen
    assert "<PHONE>" in screen and "<ACCOUNT>" in screen and "<UPI_ID>" in screen
    assert "Variants: 3" in screen and "sender_kind:" in screen and "language:" in screen
    assert "experimental" in screen
    assert "https://" not in screen and "example[.]invalid" in screen
    # Exercise the renderer on unmasked objects too; no caller can bypass masks.
    for group in cohort.groups:
        if "<PHONE>" in group.variants[0].text:
            for variant in group.variants:
                text = r.terminal_text(variant.text)
                assert "<PHONE>" in text and "<ACCOUNT>" in text and "<UPI_ID>" in text
    malicious = r.Group(100, (r.Variant("hidden", "Call 9876543210 \x1b]8;;https://example.invalid\x07test\x1b]8;;\x07\u202e",
                                            "HIDDEN_LABEL", "HIDDEN_SCORE"),))
    rendered = r.render_group(malicious, 1, 1)
    assert "9876543210" not in rendered and "HIDDEN_" not in rendered
    assert "\x1b" not in rendered and "\x07" not in rendered and "\u202e" not in rendered


def test_false_alarm_order_is_seeded_but_not_displayed(cohort):
    order = r.ordered_groups(cohort)
    assert order == r.ordered_groups(cohort)
    assert set(order[:len(cohort.false_alarms)]) == cohort.false_alarms
    assert not set(order[len(cohort.false_alarms):]) & cohort.false_alarms
    assert len(order) == len(set(order)) == len(cohort.groups)
    assert order[:len(cohort.false_alarms)] != sorted(cohort.false_alarms)


def test_append_correction_keeps_previous_bytes(storage, cohort):
    group = cohort.groups[0]
    path = save_answers(cohort, "first", [(group, "non-fraud", "service")])
    before = path.read_bytes()
    save_answers(cohort, "first", [(group, "fraud", "promotion")])
    after = path.read_bytes()
    assert after.startswith(before) and len(after.splitlines()) == 2
    log = r.read_log(path)
    assert all(log.latest[(group.id, row_id)]["fraud"] == "fraud" for row_id in group.ids)
    assert all(log.latest[(group.id, row_id)]["purpose"] == "promotion" for row_id in group.ids)
    assert log.complete(group.id)
    record = json.loads(after.splitlines()[-1])
    assert record["group_id"] == group.id and record["ids"] == list(group.ids)
    assert record["reviewer"] == "first" and record["utc_time"].endswith("+00:00")
    assert record["seconds_spent"] == 2
    assert not {"text", "label", "level", "score", "sender_kind"} & record.keys()


def test_quit_and_resume_next_unreviewed(storage, cohort):
    order = r.ordered_groups(cohort)
    output, _ = run_loop(cohort, "first", ["n", "s", "x"])
    log = r.read_log(r.reviewer_path("first"))
    assert set(log.members) == {order[0]}
    assert any("paused" in item for item in output)
    output, _ = run_loop(cohort, "first", ["n", "p", "x"])
    screens = [item for item in output if item.startswith("Group ")]
    assert screens[0].startswith(f"Group {order[1]} |")
    assert f"Group {order[0]} |" not in screens[0]
    assert len(r.reviewer_path("first").read_bytes().splitlines()) == 2


def test_back_is_a_blind_append_only_correction(storage, cohort):
    output, _ = run_loop(cohort, "first", ["n", "s", "b", "f", "p", "x"])
    lines = r.reviewer_path("first").read_bytes().splitlines()
    assert len(lines) == 2
    first, correction = map(json.loads, lines)
    assert first["group_id"] == correction["group_id"]
    assert first["fraud"] == "non-fraud" and correction["fraud"] == "fraud"
    assert "Previous" not in "\n".join(output) and "HIDDEN" not in "\n".join(output)


def test_variants_are_saved_individually_and_group_correction_overrides(storage, cohort):
    group = cohort.groups[0]
    ticks = iter([0.0, 9.0, 10.0])
    run_loop(cohort, "first", ["v", "f", "p", "n", "s", "u", "m", "x"],
             order=[group.id, cohort.groups[1].id], clock=lambda: next(ticks))
    path = r.reviewer_path("first")
    records = [json.loads(line) for line in path.read_bytes().splitlines()]
    assert len(records) == 3 and [x["ids"] for x in records] == [[i] for i in group.ids]
    assert [x["fraud"] for x in records] == ["fraud", "non-fraud", "unsure"]
    assert [x["purpose"] for x in records] == ["promotion", "service", "personal"]
    assert sum(x["seconds_spent"] for x in records) == 9.0
    assert r.read_log(path).complete(group.id)
    save_answers(cohort, "first", [(group, "non-fraud", "other")])
    log = r.read_log(path)
    assert all(log.latest[(group.id, i)]["purpose"] == "other" for i in group.ids)


def test_quit_mid_variant_discards_whole_unsaved_batch(storage, cohort):
    group = cohort.groups[0]
    run_loop(cohort, "first", ["n", "v", "f", "p", "n", "x"], order=[group.id])
    assert r.reviewer_path("first").read_bytes() == b""
    output, _ = run_loop(cohort, "first", ["x"], order=[group.id])
    assert any(item.startswith(f"Group {group.id} |") for item in output)


def test_eof_and_invalid_keys(storage, cohort):
    output, _ = run_loop(cohort, "first", ["invalid", "f"])
    assert any("displayed keys" in item for item in output)
    assert any("paused" in item for item in output)
    assert r.reviewer_path("first").read_bytes() == b""


@pytest.mark.parametrize("fraud,purpose,old_fraud,old_purpose", [
    ("1", "q", "f", "s"), ("1", "w", "f", "p"),
    ("2", "q", "n", "s"), ("2", "w", "n", "p"),
    (" 1 ", " Q ", "F", "S"), (" 2 ", " W ", "N", "P"),
])
def test_aliases_save_identical_records(storage, cohort, monkeypatch, fraud, purpose, old_fraud, old_purpose):
    class FixedDatetime(r.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 11, 10, tzinfo=tz)

    monkeypatch.setattr(r, "datetime", FixedDatetime)
    path = r.reviewer_path("first")
    order = r.ordered_groups(cohort)
    for index, keys in enumerate(([fraud, purpose, "x"], [old_fraud, old_purpose, "x"])):
        ticks = iter([0.0, 2.0, 3.0])
        _, prompts = run_loop(cohort, "first", keys, clock=lambda: next(ticks))
        assert "[f/1]raud / [n/2]on-fraud / [u]nsure" in prompts[0]
        assert "[s/q]ervice / [p/w]romotion / [m] personal / [o]ther" in prompts[1]
        assert all("[x] quit" in prompt and "[q] quit" not in prompt for prompt in prompts)
        payload = path.read_bytes()
        record = json.loads(payload)
        assert record["ids"] == list(next(g for g in cohort.groups if g.id == order[0]).ids)
        assert record["fraud"] == {"f": "fraud", "n": "non-fraud"}[old_fraud.lower()]
        assert record["purpose"] == {"s": "service", "p": "promotion"}[old_purpose.lower()]
        if index == 0:
            alias_payload = payload
            path.unlink()  # Test-created log only; rerun the same reviewer with old keys.
        else:
            assert payload == alias_payload


@pytest.mark.parametrize("keys", [
    ["x"], ["f", "x"], ["v", "x"], ["v", "f", "x"],
    ["n", "v", "f", "p", "x"], ["n", "v", "f", "p", "n", "X"],
])
def test_x_quits_at_each_prompt_without_saving_partial_answers(storage, cohort, keys):
    group = cohort.groups[0]
    output, _ = run_loop(cohort, "first", keys, order=[group.id])
    assert any("Review paused." in item and "[x] quit" in item for item in output)
    assert r.reviewer_path("first").read_bytes() == b""


def test_q_is_invalid_at_fraud_prompt_and_service_at_purpose_prompt(storage, cohort):
    output, prompts = run_loop(cohort, "first", ["q", "1", "q", "x"])
    assert output.count("Please enter one of the displayed keys.") == 1
    assert prompts[0] == prompts[1]
    record = json.loads(r.reviewer_path("first").read_bytes())
    assert record["fraud"] == "fraud" and record["purpose"] == "service"


def test_aliases_work_in_variant_loop(storage, cohort):
    group = cohort.groups[0]
    run_loop(cohort, "first", ["V", "1", "Q", "2", "W", "U", "O"], order=[group.id])
    records = [json.loads(line) for line in r.reviewer_path("first").read_bytes().splitlines()]
    assert [record["ids"] for record in records] == [[i] for i in group.ids]
    assert [record["fraud"] for record in records] == ["fraud", "non-fraud", "unsure"]
    assert [record["purpose"] for record in records] == ["service", "promotion", "other"]


@pytest.mark.parametrize("interruption", [EOFError, KeyboardInterrupt])
@pytest.mark.parametrize("keys", [[], ["f"], ["v", "f", "p", "n"]])
def test_interruptions_still_pause_without_saving(storage, cohort, interruption, keys):
    answers = iter(keys)
    output = []

    def answer(prompt):
        try:
            return next(answers)
        except StopIteration:
            raise interruption from None

    path = r.reviewer_path("first")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        r.review_loop(cohort, "first", [cohort.groups[0].id], fd, r.read_log(path),
                      input_fn=answer, output_fn=output.append)
    finally:
        os.close(fd)
    assert any("Review paused." in item for item in output)
    assert path.read_bytes() == b""


def test_old_format_log_resumes_without_rewriting(storage, cohort):
    order = r.ordered_groups(cohort)
    group = next(g for g in cohort.groups if g.id == order[0])
    # Version-1 fixture written independently of the current judgement serializer.
    old_record = {"version": 1, "ids": list(group.ids), "group_ids": list(group.ids),
                  "group_id": group.id, "fraud": "non-fraud", "purpose": "service",
                  "reviewer": "first", "pool_sha256": cohort.pool_sha256,
                  "utc_time": "2026-11-09T12:00:00+00:00", "seconds_spent": 2.0}
    old_payload = (json.dumps(old_record) + "\n").encode("utf-8")
    path = r.reviewer_path("first")
    path.write_bytes(old_payload)
    output, _ = run_loop(cohort, "first", ["1", "w", "x"])
    screens = [item for item in output if item.startswith("Group ")]
    assert screens[0].startswith(f"Group {order[1]} |")
    payload = path.read_bytes()
    assert payload.startswith(old_payload) and len(payload.splitlines()) == 2
    assert r.read_log(path).latest[(group.id, group.ids[0])] == old_record
    new_record = json.loads(payload.splitlines()[1])
    assert new_record["group_id"] == order[1]
    assert new_record["fraud"] == "fraud" and new_record["purpose"] == "promotion"


def first_review(cohort, reviewer="first"):
    return save_answers(cohort, reviewer, [(g, "fraud" if i < 20 else "non-fraud",
                                           "promotion" if 20 <= i < 40 else "service")
                                          for i, g in enumerate(cohort.groups)])


def test_second_sample_deterministic_stratified_and_enriched(storage, cohort):
    path = first_review(cohort)
    log = r.read_log(path)
    sample = r.second_sample(cohort, log)
    assert sample == r.second_sample(cohort, log)
    assert len(sample) == len(set(sample)) == 60
    assert len(set(sample) & {g.id for g in cohort.groups[:20]}) >= 15
    assert len(set(sample) & {g.id for g in cohort.groups[20:40]}) >= 15
    assert set(sample) & cohort.flagged and set(sample) - cohort.flagged
    assert sample == r.ordered_groups(cohort, sample)


def test_sample_small_pool_and_scarce_categories(storage, cohort):
    small = r.Cohort(cohort.groups[:10], cohort.flagged & set(range(10)), cohort.false_alarms & set(range(10)),
                     cohort.pool_sha256, cohort.scored_sha256)
    path = save_answers(cohort, "first", [(g, "fraud", "promotion") for g in small.groups[:4]])
    sample = r.second_sample(small, r.read_log(path))
    assert set(sample) == {g.id for g in small.groups}


def test_sample_is_frozen_after_first_reviewer_corrections(storage, cohort):
    first_review(cohort)
    order = r.sample_manifest(cohort, "first")
    path = r.output_path("sample_second.json")
    before = path.read_bytes()
    save_answers(cohort, "first", [(g, "non-fraud", "other") for g in cohort.groups])
    assert r.sample_manifest(cohort, "first") == order
    assert path.read_bytes() == before
    assert r.session_order(cohort, "second", "second", "first") == order
    assert r.session_order(cohort, "third", "second", "first") == order


def test_session_freezes_inputs_and_sample_option(storage, cohort):
    order = r.session_order(cohort, "first", "all", "unused")
    path = r.output_path("session_first.json")
    before = path.read_bytes()
    assert r.session_order(cohort, "first", "all", "unused") == order
    assert path.read_bytes() == before
    changed = copy.copy(cohort)
    object.__setattr__(changed, "pool_sha256", "0" * 64)
    with pytest.raises(r.ReviewError, match="Session inputs changed"):
        r.session_order(changed, "first", "all", "unused")
    with pytest.raises(FileExistsError):
        r.create_manifest(path, {})
    assert path.read_bytes() == before


def test_timing_after_thirty_unique_groups(storage, cohort):
    tick = iter(float(i * 2) for i in range(100))
    output, _ = run_loop(cohort, "first", [key for _ in range(30) for key in ("n", "s")] + ["x"],
                         clock=lambda: next(tick))
    timings = [line for line in output if line.startswith("Timing:")]
    assert len(timings) == 1 and "2.0 seconds/group" in timings[0]
    assert "1.8 minutes" in timings[0]  # 55 remaining * 2 seconds
    output, _ = run_loop(cohort, "first", ["x"])
    assert any(line.startswith("Timing: 2.0 seconds/group") for line in output)


@pytest.mark.parametrize("path", ["data/real/forbidden.csv", "data/real/../pool.csv",
                                 "/invented/DATA/REAL/file.csv", "real_test_v1.csv"])
def test_protected_paths_refused_before_metadata(path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("No metadata lookup may happen")
    monkeypatch.setattr(Path, "is_symlink", forbidden)
    with pytest.raises(r.ReviewError, match="Protected"):
        r.checked_path(path)


def test_symlinks_and_output_escape_are_refused(storage, tmp_path):
    alias = tmp_path / "alias"
    alias.symlink_to(FIXTURES, target_is_directory=True)
    with pytest.raises(r.ReviewError, match="Symlink"):
        r.checked_path(alias / "review_pool.csv")
    with pytest.raises(r.ReviewError, match="review directory"):
        r.output_path("../escaped.jsonl")


def test_all_production_output_paths_are_ignored():
    for name in ("labels_prajval.jsonl", "labels_reviewer2.jsonl", "session_prajval.json",
                 "session_reviewer2.json", "sample_second.json"):
        path = r.output_path(name)
        assert subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", "--", str(path)],
                              capture_output=True).returncode == 0


@pytest.mark.parametrize("reviewer", ["../escape", "", "a/b", "with space", "é", "a" * 41])
def test_reviewer_ids_cannot_inject_paths(reviewer):
    with pytest.raises(r.ReviewError):
        r.reviewer_id(reviewer)


def test_unignored_output_is_refused(monkeypatch):
    monkeypatch.setattr(r, "REVIEW_DIR", ROOT / "tests/fixtures")
    with pytest.raises(r.ReviewError, match="git-ignored"):
        r.output_path("unignored.jsonl")


def test_incomplete_or_malformed_log_fails_without_rewrite(storage, cohort):
    path = save_answers(cohort, "first", [(cohort.groups[0], "fraud", "other")])
    with path.open("ab") as stream:
        stream.write(b'{"unfinished":')
    before = path.read_bytes()
    with pytest.raises(r.ReviewError, match="incomplete line"):
        r.read_log(path)
    assert path.read_bytes() == before


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "wrong_group", "wrong_label", "failed"])
def test_scored_coverage_and_alignment_fail_closed(tmp_path, mutation):
    rows = list(csv.DictReader(SCORED.open(newline="")))
    if mutation == "missing":
        rows.pop(0)
    elif mutation == "duplicate":
        rows.append(rows[0])
    elif mutation == "wrong_group":
        rows[0]["group_id"] = "9999"
    elif mutation == "wrong_label":
        rows[0]["label"] = "1"
    else:
        rows[0]["status"] = "failed"
    path = tmp_path / "synthetic_scored.csv"
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(r.ReviewError):
        r.load_cohort(POOL, path)


def test_agreement_known_kappas_latest_wins_and_no_text(storage, cohort):
    groups = cohort.groups[4:8]  # four independent singleton groups
    first = save_answers(cohort, "first", [(g, f, p) for g, f, p in zip(groups,
                                ["fraud", "fraud", "non-fraud", "non-fraud"],
                                ["service", "service", "promotion", "promotion"])])
    second = save_answers(cohort, "second", [(g, f, p) for g, f, p in zip(groups,
                                ["fraud", "non-fraud", "fraud", "non-fraud"],
                                ["service", "promotion", "promotion", "promotion"])])
    result = a.compare(r.read_log(first), r.read_log(second))
    assert result.shared_groups == result.shared_variants == 4
    assert result.kappas["fraud"] == pytest.approx(0.0)
    assert result.kappas["purpose"] == pytest.approx(0.5)
    assert result.disagreements["fraud"] == [groups[1].id, groups[2].id]
    assert result.disagreements["purpose"] == [groups[1].id]
    before = second.read_bytes()
    save_answers(cohort, "second", [(groups[1], "fraud", "service")])
    assert second.read_bytes().startswith(before)
    result = a.compare(r.read_log(first), r.read_log(second))
    assert result.disagreements["fraud"] == [groups[2].id]
    assert result.kappas["purpose"] == pytest.approx(1.0)
    report = a.render_report(result)
    assert "Adjudicate local group ids: " + str(groups[2].id) in report
    for forbidden in ("text", "SYNTHETIC_", "PRIVATE_GROUP_", "<PHONE>", "first_review_sha256"):
        assert forbidden not in report


def test_agreement_variants_receive_equal_total_group_weight(storage, cohort):
    multi, single = cohort.groups[0], cohort.groups[4]
    first = save_answers(cohort, "first", [(multi, "fraud", "service"), (single, "non-fraud", "promotion")])
    second = save_answers(cohort, "second", [(multi, "fraud", "service"), (single, "non-fraud", "promotion")])
    fd = os.open(second, os.O_WRONLY | os.O_APPEND)
    try:
        r.append_records(fd, [r.judgement(multi, [multi.ids[0]], "non-fraud", "service", "second", cohort.pool_sha256, 1)])
    finally:
        os.close(fd)
    result = a.compare(r.read_log(first), r.read_log(second))
    assert result.shared_groups == 2 and result.shared_variants == 4
    assert result.kappas["fraud"] == pytest.approx(2 / 3)
    assert result.kappas["purpose"] == pytest.approx(1.0)
    assert result.disagreements["fraud"] == [multi.id]


def test_agreement_excludes_incomplete_groups_and_handles_na(storage, cohort):
    group = cohort.groups[0]
    first = save_answers(cohort, "first", [(group, "unsure", "other")])
    second = r.reviewer_path("second")
    fd = os.open(second, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        r.append_records(fd, [r.judgement(group, [group.ids[0]], "unsure", "other", "second", cohort.pool_sha256, 1)])
    finally:
        os.close(fd)
    result = a.compare(r.read_log(first), r.read_log(second))
    assert result.shared_groups == 0 and result.incomplete_shared == 1
    assert result.kappas == {"fraud": None, "purpose": None}
    save_answers(cohort, "second", [(group, "unsure", "other")])
    result = a.compare(r.read_log(first), r.read_log(second))
    assert result.shared_groups == 1 and result.kappas == {"fraud": None, "purpose": None}
    assert "NA (undefined)" in a.render_report(result)


def test_agreement_rejects_same_reviewer_and_different_snapshot(storage, cohort):
    path = first_review(cohort)
    log = r.read_log(path)
    with pytest.raises(r.ReviewError, match="different reviewer"):
        a.compare(log, log)
    changed = copy.deepcopy(log)
    changed.reviewer, changed.pool_sha256 = "other", "0" * 64
    with pytest.raises(r.ReviewError, match="different pool"):
        a.compare(log, changed)


def test_cli_uses_only_synthetic_overrides_and_sanitizes_errors(storage, monkeypatch, capsys):
    # main's loop default binds builtins.input; replace the loop wrapper explicitly.
    real_loop = r.review_loop
    inputs = iter(["n", "s", "x"])
    monkeypatch.setattr(r, "review_loop", lambda *args: real_loop(*args, input_fn=lambda _: next(inputs)))
    argv = ["--reviewer", "first", "--pool", str(POOL), "--scored", str(SCORED)]
    assert r.main(argv) == 0
    first_review(cohort=r.load_cohort(POOL, SCORED))
    inputs = iter(["f", "p", "x"])
    assert r.main(["--reviewer", "second", "--sample", "second", "--first-reviewer", "first",
                   "--pool", str(POOL), "--scored", str(SCORED)]) == 0
    assert a.main([str(r.reviewer_path("first")), str(r.reviewer_path("second"))]) == 0
    output = capsys.readouterr()
    assert "kappa=" in output.out and not output.err
    assert "HIDDEN_" not in output.out
    assert r.main(["--reviewer", "first", "--pool", "data/real/never.csv", "--scored", str(SCORED)]) == 1
    assert a.main(["data/real/never.csv", str(r.reviewer_path("second"))]) == 1
    output = capsys.readouterr()
    assert "Protected" in output.err
    assert r.main(["--reviewer", "same", "--sample", "second", "--first-reviewer", "same"]) == 1
    # Exceptions carrying private values must not echo their messages or traceback.
    def bad_input(*args):
        raise ValueError("HIDDEN_PRIVATE_ERROR")
    monkeypatch.setattr(r, "load_cohort", bad_input)
    assert r.main(argv) == 1
    assert "HIDDEN_PRIVATE_ERROR" not in capsys.readouterr().err


def test_prereg_frozen_decisions_are_verbatim():
    prereg = (ROOT / "docs/plans/sms_v2_prereg.md").read_text()
    bullets = [line for line in prereg.splitlines() if line.startswith("- ")]
    assert len(bullets) == 9
    assert "Flagged = Suspicious or Likely scam." in bullets[0]
    assert "Ship if Gate A passes; else ship if Gate B passes;" in prereg
    assert "seeds 20261110/11/12; 2000 group-bootstrap draws." in prereg
    assert bullets[4] == "- Release decision = Gate A, else Gate B, computed on outer-fold results of the nested grouped validation on the relabelled pool."
    assert bullets[8] == "- Fresh cohort = phones not in the pool or the spent test set, at least 30 scam groups after labelling. Scored once on 17 Nov with the frozen candidate. Confirmation: paired group-bootstrap 95% CI of (candidate − shipped) Suspicious+ false-alarm rate entirely below 0, and recall point estimate ≥ 0.90. If confirmation fails, the candidate is not shipped. If no qualifying fresh cohort exists, the pool decision stands."
    assert prereg.endswith("\n2026-11-10: decision source and fresh-cohort rule set before any candidate results.\n")
