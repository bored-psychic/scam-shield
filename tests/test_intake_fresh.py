"""Invented SMS exports and references only; no private intake is executed."""
import ast
import builtins
import csv
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import sys
import uuid

import pytest

ROOT = Path(__file__).absolute().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
import intake_fresh as f
import review_pool as r
import review_agreement as a
from test_review_pool import first_review, save_answers

FIX = ROOT / "tests/fixtures/intake_fresh"
PRIVATE_ROOT = ROOT / "data/collected/fresh_v1"


@pytest.fixture(autouse=True)
def no_private_inputs_or_network(monkeypatch):
    originals = {name: getattr(Path, name) for name in ("open", "stat", "lstat")}
    builtin_open, os_open, subprocess_run = builtins.open, os.open, subprocess.run

    def guard(value, reading=False):
        if not isinstance(value, (str, bytes, os.PathLike)):
            return
        path = Path(os.fsdecode(value))
        parts = tuple(p.casefold() for p in path.parts)
        assert not any(x == "data" and y == "real" for x, y in zip(parts, parts[1:]))
        assert "real_test_v1.csv" not in parts
        if reading:
            assert path.absolute() not in {r.POOL, r.SCORED, f.TRAIN}
            if PRIVATE_ROOT in path.absolute().parents:
                assert any(part.startswith("synthetic-test-") for part in path.parts)

    def path_open(path, *args, **kwargs):
        guard(path, reading=True)
        return originals["open"](path, *args, **kwargs)

    def builtin(path, *args, **kwargs):
        guard(path, reading=True)
        return builtin_open(path, *args, **kwargs)

    def osopen(path, *args, **kwargs):
        guard(path, reading=True)
        return os_open(path, *args, **kwargs)

    def metadata(name):
        def call(path, *args, **kwargs):
            guard(path)
            return originals[name](path, *args, **kwargs)
        return call

    def command(*args, **kwargs):
        cmd = args[0] if args else kwargs.get("args", [])
        assert not any("eval_real.py" in str(v) or "intake_real.py" in str(v) for v in cmd)
        return subprocess_run(*args, **kwargs)

    def no_network(*args, **kwargs):
        raise AssertionError("Network use is forbidden")

    monkeypatch.setattr(Path, "open", path_open)
    for name in ("stat", "lstat"):
        monkeypatch.setattr(Path, name, metadata(name))
    monkeypatch.setattr(builtins, "open", builtin)
    monkeypatch.setattr(os, "open", osopen)
    monkeypatch.setattr(subprocess, "run", command)
    monkeypatch.setattr(socket, "socket", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(socket, "getaddrinfo", no_network)


@pytest.fixture
def storage(monkeypatch):
    directory = PRIVATE_ROOT / ("synthetic-test-" + uuid.uuid4().hex)
    directory.mkdir(mode=0o700, parents=True)
    monkeypatch.setattr(f, "FRESH_DIR", directory)
    monkeypatch.setattr(r, "FRESH_DIR", directory)
    monkeypatch.setattr(f, "REPORT", directory / "counts_report.md")
    pool_review = directory / "pool_review"
    pool_review.mkdir(mode=0o700)
    monkeypatch.setattr(r, "REVIEW_DIR", pool_review)
    yield directory
    for output in directory.rglob("*"):
        assert subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", "--", str(output)],
                              capture_output=True).returncode == 0
    shutil.rmtree(directory)


def intake(raw="raw", **kwargs):
    return f.run(raw_dir=FIX / raw, pool=FIX / "pool.csv", train=FIX / "messages.csv", confirmed=True, **kwargs)


def rows(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def complete_names(storage, answer="<NAME>"):
    path = storage / "review_names.csv"
    review = rows(path)
    for row in review:
        row["replace_with"] = answer
    f.atomic_write(path, f.csv_bytes(f.NAME_FIELDS, review))
    return review


def test_masking_name_holdback_review_and_counts_only(storage):
    before_pool = (FIX / "pool.csv").read_bytes()
    counts = intake()
    fresh = rows(storage / "fresh.csv")
    review = rows(storage / "review_names.csv")
    assert counts["open_name_reviews"] >= 1 and counts["name_review_held"] >= 1
    assert any(row["token"] == "Aravind" for row in review)
    assert not any("Aravind" in row["text"] for row in fresh)
    pii_row = next(row for row in fresh if "EYEC" in row["text"])
    for token in ("<NAME>", "<PHONE>", "<ACCOUNT>", "<UPI_ID>", "<OTP>"):
        assert token in pii_row["text"]
    for value in ("9876543210", "123456789012", "fixture.person@okaxis", "Testcontact", "1111 2222 3333 4444", "XX1234", "123456"):
        assert value not in pii_row["text"]
    assert all(set(row) == set(f.FIELDS) for row in fresh)
    blob = (storage / "fresh.csv").read_text() + (storage / "review_names.csv").read_text()
    for private in ("+919876543210", "AX-FAKEBK-S", "56161", "18001234567", "Othercontact",
                    "PRIVATE_DATE_ATTRIBUTE", "PRIVATE_SUBSCRIPTION", "subscription_id", "readable_date", "Sentperson"):
        assert private not in blob
    complete_names(storage)
    counts2 = intake()
    fresh2 = rows(storage / "fresh.csv")
    assert counts2["open_name_reviews"] == 0
    assert any("membership service" in row["text"] and "<NAME>" in row["text"] for row in fresh2)
    assert len(fresh2) > len(fresh)
    assert (FIX / "pool.csv").read_bytes() == before_pool
    report = f.REPORT.read_text()
    for row in fresh2:
        assert row["text"] not in report and row["id"] not in report
    assert "overlap_pool_rows" in report and "Counts only" in report
    assert "Aravind" not in report and "Testcontact" not in report
    assert stat.S_IMODE((storage / "fresh.csv").stat().st_mode) == 0o600


@pytest.mark.parametrize("answer", ["DROP", "ok"])
def test_name_review_drop_and_ok_are_preserved(storage, answer):
    intake()
    review = complete_names(storage, answer)
    intake()
    current = rows(storage / "fresh.csv")
    found = [row for row in current if "membership service" in row["text"]]
    if answer == "DROP":
        assert not found
    else:
        assert found and "Aravind" in found[0]["text"]
    assert rows(storage / "review_names.csv") == review


def test_terminal_name_review_and_resume(storage):
    intake()
    output = []
    f.review_names(input_fn=lambda _: "q", output_fn=output.append)
    assert any(not row["replace_with"] for row in rows(storage / "review_names.csv"))
    f.review_names(input_fn=lambda _: "m", output_fn=output.append)
    assert all(row["replace_with"] == "<NAME>" for row in rows(storage / "review_names.csv"))
    assert any("complete" in item for item in output)
    intake()
    assert "Aravind" not in (storage / "fresh.csv").read_text()


def test_grouping_cap_received_only_overlap_flags_keep_rows(storage):
    counts = intake()
    current = rows(storage / "fresh.csv")
    assert counts["received"] == 13 and counts["not_received_sms"] == 2
    groups = {}
    for row in current:
        groups.setdefault(row["group_id"], []).append(row)
    assert all(len(group) <= 3 for group in groups.values())
    capped = [group for group in groups.values() if any("dispatch schedule" in row["text"] for row in group)]
    assert len(capped) == 1 and len(capped[0]) == 3
    assert {row["group_size"] for row in capped[0]} == {"5"}
    pool_hit = next(row for row in current if "account statement" in row["text"])
    train_hit = next(row for row in current if "synthetic training" in row["text"])
    val_twin = next(row for row in current if "synthetic validation" in row["text"])
    assert pool_hit["overlap_pool"] == "1" and train_hit["overlap_train"] == "1"
    assert val_twin["overlap_train"] == "0"
    assert {row["source"] for row in current} == {"fresh_1", "fresh_2"}
    assert "not be ingested" not in "\n".join(row["text"] for row in current)


def test_sampling_deterministic_probabilities_and_unselected_retained(storage):
    counts = intake("sampling_raw")
    first = (storage / "fresh.csv").read_bytes()
    current = rows(storage / "fresh.csv")
    assert counts["open_name_reviews"] == 0
    assert len(current) == 328
    for phone in ("fresh_1", "fresh_2"):
        phone_rows = [row for row in current if row["source"] == phone]
        assert len(phone_rows) == 164 and sum(row["selected"] == "1" for row in phone_rows) == 152
        for row in phone_rows:
            probability = float(row["inclusion_prob"])
            if row["sender_kind"] in {"mobile_number", "short_code"}:
                assert row["selected"] == "1" and probability == 1.0
            else:
                assert probability == pytest.approx(150 / 162)
    intake("sampling_raw")
    assert (storage / "fresh.csv").read_bytes() == first
    cohort = r.load_fresh(storage / "fresh.csv")
    assert len(cohort.groups) == 304
    assert sum(len(g.variants) for g in cohort.groups) == 304


def test_shared_template_union_probability():
    groups = {}
    for i in range(200):
        groups[f"G{i}"] = [dict(source="fresh_1", sender_kind="dlt_header"),
                            dict(source="fresh_2", sender_kind="dlt_header")]
    selected, stats = f.group_selection(groups)
    assert selected == f.group_selection(groups)[0]
    assert all(prob == pytest.approx(1 - (1 - 150 / 200)**2) for _, prob in selected.values())
    assert stats["fresh_1"]["random_drawn"] == stats["fresh_2"]["random_drawn"] == 150
    assert 150 <= sum(selected[gid][0] for gid in selected) <= 200


def test_source_filename_labels_and_sorted_fallback():
    paths = [Path("a.xml"), Path("fresh_1.xml"), Path("fresh_5.xml"), Path("z.xml")]
    labels = f.source_labels(paths)
    assert labels[Path("fresh_1.xml")] == "fresh_1" and labels[Path("fresh_5.xml")] == "fresh_5"
    assert labels[Path("a.xml")] == "fresh_2" and labels[Path("z.xml")] == "fresh_4"


@pytest.mark.parametrize("kw", [dict(raw_dir="data/real/raw"), dict(out_dir="data/real/fresh"),
                                  dict(out_dir="data/collected/phones/pool.csv"),
                                  dict(pool="data/real/private.csv"), dict(train="data/real/private.csv")])
def test_protected_inputs_and_outputs_refused_before_metadata(storage, monkeypatch, kw):
    def never(*args, **kwargs):
        raise AssertionError("No filesystem metadata may be read")
    monkeypatch.setattr(Path, "is_symlink", never)
    with pytest.raises(r.ReviewError):
        options = dict(raw_dir=FIX / "raw", pool=FIX / "pool.csv", train=FIX / "messages.csv", confirmed=True)
        options.update(kw)
        f.run(**options)


def test_dotdot_protection_precedes_metadata(monkeypatch):
    monkeypatch.setattr(Path, "is_symlink", lambda *args: pytest.fail("metadata lookup"))
    with pytest.raises(r.ReviewError, match="Protected"):
        r.checked_path(ROOT / "data/safe/../real/secret.xml")


def test_symlink_input_is_not_followed_or_opened(storage, monkeypatch):
    # Only an lstat-style symlink check is allowed. No target stat/open occurs.
    alias = storage / "raw"
    alias.symlink_to(FIX / "raw", target_is_directory=True)
    def never(*args, **kwargs):
        raise AssertionError("A symlink target may not be inspected")
    monkeypatch.setattr(Path, "resolve", never)
    monkeypatch.setattr(Path, "is_file", never)
    with pytest.raises(r.ReviewError, match="Symlink"):
        f.run(raw_dir=alias, pool=FIX / "pool.csv", train=FIX / "messages.csv", confirmed=True)
    alias.unlink()


def test_directories_created_with_private_permissions(storage):
    root = storage / "new" / "raw"
    f.secure_mkdir(root)
    assert stat.S_IMODE(root.stat().st_mode) == stat.S_IMODE(root.parent.stat().st_mode) == 0o700


def test_public_and_private_output_paths_are_constrained(storage):
    with pytest.raises(r.ReviewError, match="development pool"):
        f.private_path(r.POOL)
    with pytest.raises(r.ReviewError, match="under fresh_v1"):
        f.private_path(ROOT / "reports/private.csv")
    with pytest.raises(r.ReviewError, match="counts report"):
        f.atomic_write(ROOT / "reports/wrong.md", b"", public=True)


def test_production_private_paths_are_ignored():
    for name in ("raw/fresh_1.xml", "fresh.csv", "review_names.csv", "intake_state.json",
                 "labels_prajval.jsonl", "labels_reviewer2.jsonl", "session_prajval.json", "sample_second.json"):
        path = PRIVATE_ROOT / name
        assert subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", "--", str(path)],
                              capture_output=True).returncode == 0


def test_sample_guard_refuses_partial_with_nothing_written(storage):
    cohort = r.load_cohort(ROOT / "tests/fixtures/review_pool.csv", ROOT / "tests/fixtures/review_pool_scored.csv")
    source = save_answers(cohort, "first", [(cohort.groups[0], "fraud", "promotion")])
    before = {path.name: path.read_bytes() for path in r.REVIEW_DIR.iterdir()}
    with pytest.raises(r.ReviewError, match="every group"):
        r.sample_manifest(cohort, "first")
    assert {path.name: path.read_bytes() for path in r.REVIEW_DIR.iterdir()} == before
    assert r.main(["--reviewer", "second", "--sample", "second", "--first-reviewer", "first",
                   "--pool", str(ROOT / "tests/fixtures/review_pool.csv"),
                   "--scored", str(ROOT / "tests/fixtures/review_pool_scored.csv")]) == 1
    assert not (r.REVIEW_DIR / "labels_second.jsonl").exists()
    assert not (r.REVIEW_DIR / "session_second.json").exists()
    assert source.read_bytes() == before[source.name]


def test_sample_guard_complete_and_existing_manifest_unchanged(storage, monkeypatch):
    cohort = r.load_cohort(ROOT / "tests/fixtures/review_pool.csv", ROOT / "tests/fixtures/review_pool_scored.csv")
    first_review(cohort)
    sample = r.sample_manifest(cohort, "first")
    assert len(sample) == 60
    path = r.REVIEW_DIR / "sample_second.json"
    before = path.read_bytes()
    # A pre-existing manifest is honored without reopening any first-review log.
    monkeypatch.setattr(r, "read_log", lambda _: pytest.fail("Existing sample must not reread first-review labels"))
    assert r.sample_manifest(cohort, "first") == sample
    assert path.read_bytes() == before


def test_sample_guard_refuses_incomplete_variant_coverage(storage):
    cohort = r.load_cohort(ROOT / "tests/fixtures/review_pool.csv", ROOT / "tests/fixtures/review_pool_scored.csv")
    multi = cohort.groups[0]
    path = save_answers(cohort, "first", [(g, "non-fraud", "service") for g in cohort.groups[1:]])
    fd = os.open(path, os.O_WRONLY | os.O_APPEND)
    try:
        r.append_records(fd, [r.judgement(multi, [multi.ids[0]], "fraud", "promotion", "first", cohort.pool_sha256, 2)])
    finally:
        os.close(fd)
    before = path.read_bytes()
    with pytest.raises(r.ReviewError, match="every group"):
        r.sample_manifest(cohort, "first")
    assert not (r.REVIEW_DIR / "sample_second.json").exists()
    assert path.read_bytes() == before


def test_fresh_cli_blind_selected_only_separate_labels_and_agreement(storage, monkeypatch, capsys):
    intake("sampling_raw")
    cohort = r.load_fresh(storage / "fresh.csv")
    assert cohort.input_kind == "fresh" and cohort.scored_sha256 is None
    screen = "\n".join(r.render_group(group, i, len(cohort.groups)) for i, group in enumerate(cohort.groups, 1))
    for forbidden in ("label", "inclusion_prob", "overlap", "score", "selected", "flagged"):
        assert forbidden not in screen
    all_rows = rows(storage / "fresh.csv")
    assert all(row["text"] not in screen for row in all_rows if row["selected"] == "0")
    real_loop = r.review_loop
    def local_loop(*args):
        keys = iter(["n", "s", "x"])
        return real_loop(*args, input_fn=lambda _: next(keys))
    monkeypatch.setattr(r, "review_loop", local_loop)
    monkeypatch.setattr(r, "load_cohort", lambda *args: pytest.fail("Fresh review must not load pool/scored CSV"))
    for reviewer in ("prajval", "reviewer2"):
        assert r.main(["--reviewer", reviewer, "--input", "fresh", "--fresh-file", str(storage / "fresh.csv"),
                       "--pool", "data/real/refused-if-used.csv", "--scored", "data/real/refused-if-used.csv"]) == 0
        assert (storage / f"labels_{reviewer}.jsonl").exists()
        assert not (r.REVIEW_DIR / f"labels_{reviewer}.jsonl").exists()
    assert a.main([str(storage / "labels_prajval.jsonl"), str(storage / "labels_reviewer2.jsonl")]) == 0
    output = capsys.readouterr()
    assert "Shared complete groups: 1" in output.out and not output.err
    assert "inclusion_prob" not in output.out and "overlap_" not in output.out
    original = (storage / "labels_prajval.jsonl").read_bytes()
    # Directly exercise append corrections in the fresh directory.
    fd = os.open(storage / "labels_prajval.jsonl", os.O_WRONLY | os.O_APPEND)
    try:
        group = cohort.groups[0]
        r.append_records(fd, [r.judgement(group, group.ids, "fraud", "promotion", "prajval", cohort.pool_sha256, 2)])
    finally:
        os.close(fd)
    assert (storage / "labels_prajval.jsonl").read_bytes().startswith(original)


def test_fresh_snapshot_cannot_change_after_labelling(storage):
    intake()
    complete_names(storage)
    intake()
    cohort = r.load_fresh(storage / "fresh.csv")
    path = r.reviewer_path("first", storage)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    group = cohort.groups[0]
    try:
        r.append_records(fd, [r.judgement(group, group.ids, "non-fraud", "service", "first", cohort.pool_sha256, 2)])
    finally:
        os.close(fd)
    before = (storage / "fresh.csv").read_bytes()
    intake()  # Identical reruns remain safe.
    with pytest.raises(r.ReviewError, match="cannot change"):
        intake("sampling_raw")
    assert (storage / "fresh.csv").read_bytes() == before


def test_requires_operator_confirmation_without_reading_private_data(storage):
    with pytest.raises(r.ReviewError, match="Confirm"):
        f.run()


def test_pure_legacy_sms_checks_unchanged(tmp_path):
    # The full legacy wrapper is forbidden here: R8/R9 execute eval_real.py and
    # other checks inspect actual protected directories. Reuse unchanged pure
    # fixture checks R12 and R13 without invoking the legacy main or run.
    spec = importlib.util.spec_from_file_location("legacy_intake_tests", ROOT / "tests/test_real_intake.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.r12(tmp_path) == []
    assert module.r13(tmp_path) == []
    assert module._phone_prefilter_equal() == []


def test_existing_frozen_mask_regressions_unchanged():
    spec = importlib.util.spec_from_file_location("existing_mask_tests", ROOT / "tests/test_masks.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.m1() == []
    assert module.m3() == []


def test_offline_suffix_configuration_is_scoped_and_uncached(monkeypatch):
    previous_url, previous_text = f.url_features.tld_ext, f.textprep.tld_ext
    def forbidden(*args, **kwargs):
        raise AssertionError("URL preprocessing must never write a cache")
    monkeypatch.setattr(os, "open", forbidden)
    with f.offline_preprocessing():
        assert f.model_text("Use https://example.invalid/a for this invented example") == "Use <URL> for this invented example"
    assert f.url_features.tld_ext is previous_url and f.textprep.tld_ext is previous_text


def test_fresh_never_invokes_legacy_entrypoints():
    source = (ROOT / "src/intake_fresh.py").read_text()
    tree = ast.parse(source)
    legacy_calls = [node.func.attr for node in ast.walk(tree) if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "legacy"]
    assert not set(legacy_calls) & {"main", "run", "freeze_hash", "frozen_hash", "near_test_flags"}
