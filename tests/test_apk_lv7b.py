"""Lv7b safeguards on invented memberships, receipt state and bundle bytes."""
from contextlib import contextmanager
import base64
from datetime import datetime, timezone
import fcntl
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import py_compile
import re
import shutil
import socket
import subprocess
import sys
import time
from types import SimpleNamespace
from xml.etree import ElementTree
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pytest


PROJECT = Path(__file__).resolve().parents[1]


def import_script(name):
    path = PROJECT / f"scripts/{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


lv7 = import_script("apk_lv7_score_holdout")
lv5 = import_script("apk_lv5_score_devtest")
A_TINY = {"rows": 4, "malware": 2, "benign": 2, "malware_families": 1}
B_TINY = {"rows": 4, "malware": 2, "benign": 2, "packages": 3}
FIRST_RUN = ["--real", "--reason", lv7.FIRST_REASON]
AT_FIRST = lv7.utc("2026-12-03T18:30:01Z")
TAG_TIME = "2026-12-03T06:00:00Z"
FIXTURE_SAFETY_ENV = "SHIELD_APK_FIXTURE_HOLDOUT"
FIXTURE_HOLDOUT = f"{lv7.MEMBERSHIP_DIR}/synthetic_exam.csv"
ROWS = [
    ("real_legitimate_v1.csv", 2, 0, 5, 1, 1),
    ("real_legitimate_v1.csv", 3, 0, 6, 4, 0),
    ("real_malware_v1.csv", 2, 1, 1, 3, 1),
    ("real_malware_v1.csv", 3, 1, 1, 1, 0),
]
INDIA = {"schema_version": 1, "cases": {}}


def use_synthetic_holdout(monkeypatch):
    # Exercise the once-only gates without using the production flag or input filename.
    assert lv7.SAFETY_ENV == "SHIELD_APK_FINAL_HOLDOUT"
    assert lv7.HOLDOUT == f"{lv7.MEMBERSHIP_DIR}/final_holdout.csv"
    monkeypatch.setattr(lv7, "SAFETY_ENV", FIXTURE_SAFETY_ENV)
    monkeypatch.setattr(lv7, "HOLDOUT", FIXTURE_HOLDOUT)
    monkeypatch.setattr(lv7, "NO_PREFLIGHT_OPEN", lv7.NO_PREFLIGHT_OPEN | {FIXTURE_HOLDOUT})
    monkeypatch.setattr(lv7, "PROTECTED_MEMBERSHIPS",
                        lv7.PROTECTED_MEMBERSHIPS | {Path(FIXTURE_HOLDOUT).parts})


@pytest.fixture(autouse=True)
def protected_path_spy(tmp_path, monkeypatch):
    monkeypatch.delenv(lv7.DATA_ENV, raising=False)
    monkeypatch.delenv(lv7.SAFETY_ENV, raising=False)
    home = tmp_path / "synthetic-home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(lv7, "owner_home", Path.home, raising=False)

    def guard(original):
        def open_checked(path, *args, **kwargs):
            if isinstance(path, (str, bytes, os.PathLike)):
                resolved = Path(os.fsdecode(path)).resolve()
                if not resolved.is_relative_to(tmp_path):
                    assert not lv7.real_path(resolved)
                    assert not {"final_holdout.csv", "dev_test.csv", "time_dev_test.csv", "apk-lv7"} & set(
                        resolved.parts)
                    assert not resolved.name.startswith(("rows_", "scores_"))
                    assert "models" not in resolved.parts or resolved.suffix == ".py"
            return original(path, *args, **kwargs)
        return open_checked

    import builtins

    monkeypatch.setattr(builtins, "open", guard(builtins.open))
    monkeypatch.setattr(io, "open", guard(io.open))
    monkeypatch.setattr(os, "open", guard(os.open))


def write(root, relative, raw, mode=None):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    if mode is not None:
        path.chmod(mode)
    return path


def git(root, *args, at=TAG_TIME):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1", GIT_OPTIONAL_LOCKS="0",
               GIT_AUTHOR_NAME="Fixture", GIT_AUTHOR_EMAIL="fixture@example.invalid",
               GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid",
               GIT_AUTHOR_DATE=at, GIT_COMMITTER_DATE=at)
    return subprocess.check_output(["/usr/bin/git", "-c", "core.hooksPath=/dev/null", *args],
                                   cwd=root, env=env, stderr=subprocess.PIPE).decode().strip()


def stage_files(root, *paths):
    git(root, "add", "--", *paths)


def tag_candidate(root, manifest, tag=lv7.TAG):
    raw = lv7.encode_json(manifest)
    write(root, lv7.MANIFEST, raw)
    write(root, lv7.CHECKSUMS, b"\n")
    write(root, lv7.EVIDENCE + "merge_review.json", lv7.encode_json({}))
    stage_files(root, lv7.MANIFEST, lv7.CHECKSUMS, lv7.EVIDENCE + "merge_review.json")
    git(root, "commit", "-qm", "Synthetic freeze")
    git(root, "tag", "-a", tag, "-m", f"manifest-sha256 {lv7.sha(raw)}")
    return lv7.sha(raw)


def resolve_fixture(root, *, at=AT_FIRST, tag=lv7.TAG, uid=os.getuid, mode="preflight"):
    return lv7.candidate(root, lambda: at, env={lv7.DATA_ENV: str(root)}, uid=uid, tag=tag,
                         canonical=False, mode=mode)


def tiny_repo(root, *, inputs=None, runtime=None, bundles=None, holdout=None):
    root.mkdir()
    git(root, "init", "-q")
    ignored = "/data/reference/\n/models/\n"
    write(root, ".gitignore", ignored.encode())
    write(root, lv7.LEDGER, lv7.SCAFFOLD)
    files = {}
    if inputs is None:
        inputs = {path: b"# Fixture module\n" for path in (lv7.SCRIPT, lv7.LV5_SCRIPT, *lv7.MODULES.values())}
    for path, raw in inputs.items():
        write(root, path, raw)
        files[path] = {"sha256": lv7.sha(raw), "required": True, "bytes": len(raw),
                       "git_status": "ignored" if path.startswith(("data/reference/", "models/")) else "tracked"}
    stage_files(root, ".gitignore", lv7.LEDGER, *(path for path in files if files[path]["git_status"] == "tracked"))
    git(root, "commit", "-qm", "Synthetic product", at="2026-12-02T08:00:00Z")
    product = git(root, "rev-parse", "HEAD")
    manifest = dict.fromkeys(lv7.MANIFEST_KEYS)
    manifest.update(
        schema_version=1, candidate_tag=lv7.TAG, product_commit=product, freeze_utc=TAG_TIME,
        owner={"uid": os.getuid(), "checkout": str(root)},
        dates={"timezone": "Asia/Kolkata", "cutoff_utc": lv7.CUTOFF,
               "cutoff_capture_utc": "2026-12-02T18:00:00Z",
               "latest_build_finish_utc": "2026-12-02T18:10:00Z",
               "scheduled_first_date": lv7.FIRST, "fallback_first_date": lv7.FALLBACK},
        registration={"memberships": {"final_holdout": holdout or lv7.sha(f"invented:{root.name}".encode())}},
        paths={**lv7.fixed_paths(root), "checksums_sha256": lv7.sha(b"\n"),
               "ledger_scaffold_sha256": lv7.sha(lv7.SCAFFOLD)},
        gates={"first_authorization": {"uid": os.getuid(), "reason": lv7.FIRST_REASON}},
        models={"bundles": bundles or {s: {"thresholds": lv7.A_CUTOFFS[s], "model_sha256": "a" * 64,
                                           "meta_sha256": "b" * 64} for s in lv7.A_STEMS}},
        scope={}, files=files, absent={}, excluded={}, time_cache=lv7.lv5_reference(),
        runtime=runtime or {}, evaluation=lv7.evaluation_fields(),
    )
    tag_candidate(root, manifest)
    c = resolve_fixture(root)
    (c.root / lv7.CACHE_ROOT).mkdir(parents=True, mode=0o700)
    c.state.mkdir(mode=0o700)
    lock = write(c.state, "ledger.lock", b"", 0o600).stat()
    anchor = {"schema_version": 1, "uid": os.getuid(), "checkout": str(c.root), "ledger": lv7.LEDGER,
              "holdout_sha256": c.holdout, "candidate_tag": c.tag, "candidate_commit": c.commit,
              "manifest_sha256": c.digest, "lock_device": lock.st_dev, "lock_inode": lock.st_ino}
    write(c.state, "anchor.json", lv7.encode_json(anchor), 0o600)
    return c


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(lv7, "A_COUNTS", A_TINY)
    monkeypatch.setattr(lv7, "B_COUNTS", B_TINY)
    return tiny_repo(tmp_path / "repo")


def stub_output(c, stage):
    values = [0., -1., 3., 1.]
    write(stage, "rows_A.csv", lv7.encode_rows(ROWS), 0o600)
    for stem in lv7.A_STEMS:
        write(stage, f"scores_{stem}.csv", lv7.encode_scores(values), 0o600)
    projection = lv7.opened_paths(c)
    opened = [[path, projection[path]] for path in sorted(
        {lv7.HOLDOUT, *lv7.ARCHIVES, f"{lv7.MEMBERSHIP_DIR}/train.csv"})]
    worker = {"training_prior": 0.5, "train_profiles": {"distinct_train_vectors": 3,
              "share_of_rows_in_10_largest": 1.0, "vectors_with_both_labels": 0}, "opened": opened}
    write(stage, "worker.json", lv7.encode_json(worker), 0o600)


def stub_admission(_):
    return lv7.Admission(lv7.Tables(ROWS, {}, B_TINY), INDIA, lv7.sha(b"synthetic proof"), lv5)


def stub_launch(c, *, reservation=None, stage=None, lock=None):
    if reservation:
        assert lock is not None
        assert lv7.read_state(c)[-1] == reservation
        stub_output(c, stage)


def run(c, argv=FIRST_RUN, *, launch=stub_launch, fault=lv7.no_fault, admission=stub_admission,
        publish=lambda c, i: None, at=AT_FIRST):
    return lv7.operations(lv7.parse_cli(argv), lambda mode: resolve_fixture(c.root, at=at, mode=mode),
                          clock=lambda: at, admission=admission, launch=launch, fault=fault,
                          publish=publish, log=lambda _: None)


def test_cli_modes_and_inherited_unlock_refuse(repo, capsys):
    """T01"""
    invalid = [[], ["--real"], ["--again", "testing"], ["--real", "--again", "testing"],
               ["--preflight-only", "--real"], ["--preflight-only", "--reason", "testing"],
               ["--publish-only"], ["--publish-only", "--attempt", "01"],
               ["--publish-only", "--attempt", "-1"], ["--close-reserved", "--attempt", "1"]]
    invalid += [["--real", "--reason", reason] for reason in ("", " ", "a|b", "a\nb", "\x00", "a\tb")]
    invalid += [["--preflight-only", "--" + field, "1"] for field in
                ("draws", "seed", "out", "split", "bundle", "root", "unknown")]
    fail = lambda _: pytest.fail("CLI touched runtime inputs")
    for argv in invalid:
        assert lv7.main(argv, resolve=fail) == 2
    assert lv7.main(["--preflight-only", "--unknown", "synthetic do not echo"], resolve=fail) == 2
    assert "synthetic do not echo" not in capsys.readouterr().err
    for argv in [FIRST_RUN, ["--preflight-only"], ["--close-reserved", "--attempt", "1", "--reason", "Close"],
                 ["--publish-only", "--attempt", "1"], ["--_worker", "3"]]:
        for inherited in ("", "0", "1"):
            assert lv7.main(argv, resolve=fail, env={lv7.SAFETY_ENV: inherited}) == 1
            assert "S3 entry inherited-authorization" in capsys.readouterr().err
    assert (repo.root / lv7.LEDGER).read_bytes() == lv7.SCAFFOLD
    assert not list((repo.root / lv7.CACHE_ROOT).iterdir())


def test_level_7_schedule_agrees_across_gates_and_docs():
    from shield.apps import apk_research

    expected = {"cutoff_day": "2026-12-02", "freeze_day": "2026-12-03",
                "first_day": "2026-12-04", "fallback_day": "2026-12-05",
                "analysis_start_day": "2026-12-05"}
    assert lv7.CUTOFF == "2026-12-02T18:30:00Z"
    assert (lv7.CUTOFF_DAY.isoformat(), lv7.FREEZE_DAY.isoformat(), lv7.FIRST, lv7.FALLBACK) == (
        expected["cutoff_day"], expected["freeze_day"], expected["first_day"], expected["fallback_day"])
    schedule = PROJECT / "src/shield/apps/apk_lv7_schedule.json"
    assert json.loads(schedule.read_text()) == expected
    days = [expected["first_day"], expected["fallback_day"]]
    assert set(apk_research.EXAM_DAYS) == set(days)
    viewer = (PROJECT / "scripts/apk_lv6b_view.html").read_text()
    assert json.loads(re.search(r"^const examDays = (\[.*?\]);$", viewer, re.M)[1]) == days
    script = re.search(r"<script>(.*?)</script>", viewer, re.S)[1]
    csp_hash = base64.b64encode(bytes.fromhex(lv7.sha(script.encode()))).decode()
    assert f"script-src 'sha256-{csp_hash}'" in viewer

    design = (PROJECT / "docs/plans/apk_lv7_design.md").read_text()
    for row in ("Wed 2 Dec · Cutoff and build finish", "Thu 3 Dec · Lv7a freeze",
                "Fri 4 Dec · Lv7b first evaluation", "Sat 5 Dec · Lv7b fallback", "From 5 Dec · Lv7c analysis"):
        assert f"| {row} |" in design
    for key, value in (("cutoff_utc", lv7.CUTOFF), ("scheduled_first_date", lv7.FIRST),
                       ("fallback_first_date", lv7.FALLBACK)):
        assert f"`{key}={value}`" in design

    checklist = (PROJECT / "reports/lv7_freeze_checklist.md").read_text()
    assert re.findall(r'TZ=Asia/Kolkata date \+%F\)" = (\d{4}-\d\d-\d\d)', checklist) == [
        expected["freeze_day"], expected["first_day"]]
    assert lv7.CUTOFF in checklist
    assert f"`run_date_ist` of `{lv7.FALLBACK}`" in checklist
    assert "## To be confirmed at the 2 Dec cutoff" in checklist
    assert "## From 5 December · Lv7c analysis" in checklist
    research_design = (PROJECT / "docs/plans/apk_lv6b_design.md").read_text()
    assert "Refuse research on 4–5 Dec IST" in research_design
    assert lv7.CUTOFF in research_design

    old_date = re.compile(r"\b(?:2026-12-(?:12|14|15|16|17|18)|"
                          r"(?:12|14|15|16|17|18|14[–-]15|16[–-]20|18[–-]20) Dec(?:ember)?)\b")
    for name in ("docs/plans/apk_lv7_design.md", "reports/lv7_freeze_checklist.md",
                 "docs/handoff/apk_scan_worklog.md", "docs/plans/apk_levels.md", "TODO.md",
                 "docs/plans/apk_lv4c_design.md", "docs/plans/apk_lv5a_design.md",
                 "docs/plans/apk_lv6a_design.md", "docs/plans/apk_lv6b_design.md"):
        lines = (PROJECT / name).read_text().splitlines()
        matches = [line for line in lines if old_date.search(line) and not line.startswith("**Superseded schedule.**")]
        assert not matches, (name, matches)


@pytest.mark.parametrize(("freeze_utc", "tag_utc", "now", "refusal"), [
    ("2026-12-02T18:29:59Z", TAG_TIME, AT_FIRST, "inconsistent-date-basis"),
    (TAG_TIME, TAG_TIME, lv7.utc("2026-12-03T18:29:59Z"), "same-day"),
    (TAG_TIME, "2026-12-03T18:30:00Z", AT_FIRST, "same-day"),
    ("2026-12-03T18:30:00Z", "2026-12-03T18:30:00Z", AT_FIRST, "outside-freeze-day"),
    (TAG_TIME, TAG_TIME, AT_FIRST, None),
])
def test_scoring_admission_requires_later_ist_days(freeze_utc, tag_utc, now, refusal):
    manifest = {"freeze_utc": freeze_utc, "dates": {
        "timezone": "Asia/Kolkata", "cutoff_utc": "2026-12-02T18:30:00Z",
        "cutoff_capture_utc": "2026-12-02T18:00:00Z", "latest_build_finish_utc": "2026-12-02T18:10:00Z",
        "scheduled_first_date": "2026-12-04", "fallback_first_date": "2026-12-05",
    }}
    c = SimpleNamespace(manifest=manifest, product_at=lv7.utc("2026-12-02T08:00:00Z"), tagged_at=lv7.utc(tag_utc))
    if refusal:
        with pytest.raises(lv7.Refusal, match=refusal):
            lv7.scoring_day(c, now)
    else:
        assert lv7.scoring_day(c, now) == "2026-12-04"


def test_tag_manifest_owner_and_ist_gate(repo):
    """T02"""
    c = repo
    for kwargs in ({"tag": "wrong"}, {"uid": lambda: os.getuid() + 1},
                   {"at": lv7.utc("2026-12-02T18:29:59Z")}):
        with pytest.raises(lv7.Refusal):
            resolve_fixture(c.root, **kwargs)
    git(c.root, "tag", "lightweight")
    with pytest.raises(lv7.Refusal):
        resolve_fixture(c.root, tag="lightweight")
    for file in (lv7.MANIFEST, lv7.SCRIPT):
        path = c.root / file
        raw = path.read_bytes()
        path.write_bytes(raw + b"\n")
        with pytest.raises(lv7.Refusal):
            resolve_fixture(c.root)
        path.write_bytes(raw)
    assert lv7.scoring_day(c, AT_FIRST) == lv7.FIRST
    with pytest.raises(lv7.Refusal, match="same-day"):
        lv7.scoring_day(c, lv7.utc("2026-12-03T18:29:59Z"))
    args = lv7.parse_cli(FIRST_RUN)
    with pytest.raises(lv7.Refusal, match="approval"):
        lv7.authorize(c, [], lv7.parse_cli(["--real", "--reason", "other reason"]), AT_FIRST)
    fallback = lv7.utc("2026-12-04T18:30:00Z")
    with pytest.raises(FileNotFoundError):
        lv7.authorize(c, [], args, fallback)
    receipt = {"schema_version": 1, "uid": os.getuid(), "candidate_commit": c.commit,
               "manifest_sha256": c.digest, "holdout_sha256": c.holdout, "run_date_ist": lv7.FALLBACK,
               "approved_utc": "2026-12-04T08:00:00Z", "slip_reason": "Synthetic schedule slip"}
    write(c.state, "fallback_0001.json", lv7.encode_json(receipt), 0o600)
    assert lv7.authorize(c, [], args, fallback)[1].startswith("receipt:")
    with pytest.raises(lv7.Refusal, match="window"):
        lv7.authorize(c, [], args, lv7.utc("2026-12-05T18:30:00Z"))
    write(c.state, "fallback_0001.json", lv7.encode_json({**receipt, "uid": -1}), 0o600)
    with pytest.raises(lv7.Refusal, match="receipt"):
        lv7.authorize(c, [], args, fallback)
    write(c.state, "fallback_0001.json", lv7.encode_json(receipt), 0o600)
    with lv7.locked(c) as fd:
        day, identity, reason = lv7.authorize(c, [], args, AT_FIRST)
        attempt = lv7.reserve(c, [], day, identity, reason, AT_FIRST, fault=lv7.no_fault)
        with pytest.raises(lv7.Refusal, match="first-approval-or-spent"):
            lv7.authorize(c, lv7.read_state(c), args, fallback)
        stage = c.root / lv7.CACHE_ROOT / worker_fixture_stage(attempt)
        stage.mkdir(mode=0o700)
        task = {"parent": os.getpid(), "commit": c.commit, "manifest_sha256": c.digest,
                "attempt_id": 1, "reservation_sha256": attempt.reserved_sha, "stage": stage.name}
        with pytest.raises(lv7.Refusal, match="staging-path"):
            lv7.validate_task(c, {**task, "stage": ".stage-unbound"}, fd, lambda: AT_FIRST)
        with pytest.raises(lv7.Refusal, match="reservation-attempt"):
            lv7.validate_task(c, {**task, "attempt_id": 2}, fd, lambda: AT_FIRST)
        assert lv7.validate_task(c, task, fd, lambda: AT_FIRST)[1] == stage
        with pytest.raises(lv7.Refusal, match="ist-day-rollover"):
            lv7.validate_task(c, task, fd, lambda: fallback)
        with pytest.raises(lv7.Refusal, match="reservation-mismatch"):
            lv7.validate_task(c, {**task, "reservation_sha256": "0" * 64}, fd, lambda: AT_FIRST)
        with pytest.raises(lv7.Refusal, match="authorization-already-consumed"):
            lv7.validate_task(c, task, fd, lambda: AT_FIRST)
    with pytest.raises(lv7.Refusal, match="freeze-delta"):
        write(c.root, "wrong.txt", b"synthetic")
        stage_files(c.root, "wrong.txt")
        git(c.root, "commit", "--amend", "--no-edit", "-q")
        git(c.root, "tag", "-f", "-a", lv7.TAG, "-m", f"manifest-sha256 {c.digest}")
        resolve_fixture(c.root)


def test_frozen_bundle_and_runtime_identity(repo, monkeypatch, tmp_path):
    """T03"""
    c = repo
    path = "models/fixture.dat"
    raw = b"verified estimator bytes"
    file = write(c.root, path, raw)
    c.manifest["files"][path] = {"bytes": len(raw), "sha256": lv7.sha(raw)}
    verified = c.bytes(path)
    file.write_bytes(b"unverified bytes")
    assert verified == raw
    with pytest.raises(lv7.Refusal):
        c.bytes(path)
    file.unlink()
    outside = write(tmp_path, "outside", raw)
    file.symlink_to(outside)
    with pytest.raises(lv7.Refusal, match="unsafe-input"):
        c.bytes(path)
    file.unlink()
    os.link(outside, file)
    with pytest.raises(lv7.Refusal, match="unsafe-input"):
        c.bytes(path)
    assert len(lv7.fit_paths()) == 51
    with pytest.raises(lv7.Refusal):
        lv7.relpath("models/../fixture.dat")

    runtime = c.manifest["runtime"]
    runtime.update(interpreter=str(lv7.interpreter(c.root)), python=lv7.platform.python_version(),
                   os=lv7.platform.system(), arch=lv7.platform.machine(), packages=lv7.LIBRARIES,
                   import_roots=[str(c.root / "src"), str(c.root / "scripts")],
                   environment=lv7.child_environment(c), worker_deadline_seconds=900,
                   product={"model": True, "classifier": True, "lookup": False, "secret_unset": True,
                            "content_seconds": 30, "dex_seconds": 15, "signature_seconds": 5,
                            "workers": 2, "queue": 4, "timeout_seconds": 60, "memory_mib": 1536})
    monkeypatch.setattr(sys, "executable", runtime["interpreter"])
    monkeypatch.setattr(lv7.importlib.metadata, "version", lv7.LIBRARIES.__getitem__)
    lv7.check_runtime(c, lv7.child_environment(c))
    monkeypatch.setattr(lv7.importlib.metadata, "version", lambda _: "wrong")
    with pytest.raises(lv7.Refusal, match="runtime-identity"):
        lv7.check_runtime(c, lv7.child_environment(c))


    verify_synthetic_bundle(c, monkeypatch)


def verify_synthetic_bundle(c, monkeypatch):
    stem = "A_lightgbm"
    model = b"not a native model"
    thresholds = lv7.A_CUTOFFS[stem]
    recipe = lv5.recipe
    spec = {"name": "lightgbm", "protocol": "A", "model_path": lv7.model_path(stem),
            "meta_path": lv7.meta_path(stem), "model_sha256": lv7.sha(model), "score": "fixture margin",
            "library": "lightgbm", "library_version": "4.7.0", "app_eligible": True, "final_holdout_eligible": True,
            "thresholds": thresholds, "platt": {"a": 1., "b": 0.}}
    meta = {"protocol": "A", "locked_name": "lightgbm", "model_type": "lightgbm", "model_format": "lightgbm-text",
            "model_sha256": spec["model_sha256"], "score": spec["score"], "library": "lightgbm",
            "library_version": "4.7.0", "app_eligible": True, "final_holdout_eligible": True,
            "positive_class": {"malware": 1}, "eligibility": {"min_set_bits": 2, "max_declarations": 4096},
            "input": "recipe bits", "recipe": {"version": recipe.RECIPE_VERSION, "hash": lv7.RECIPE_SHA,
                      "names": list(recipe.NAMES), "full_names": [f["full_name"] for f in recipe.FEATURES]},
            "decision": {"validation_side": "validation", "threshold_raw": thresholds["best_f1"],
                         "operating_points": {point: {"threshold": thresholds[point]} for point in ("1%", "5%")},
                         "validation_raw_min": -5., "validation_raw_max": 5.},
            "calibration": spec["platt"], "provenance": {"recipe": {"hash": lv7.RECIPE_SHA},
                                      "membership_sha256": {"time_dev_test": lv7.TIME_SHA}}}
    model_path = write(c.root, spec["model_path"], model)
    metadata = lv7.encode_json(meta)
    for path, raw in ((spec["model_path"], model), (spec["meta_path"], metadata),
                      (lv7.INSTALL + ".lgbm.txt", model), (lv7.INSTALL + ".meta.json", metadata)):
        write(c.root, path, raw)
        c.manifest["files"][path] = {"bytes": len(raw), "sha256": lv7.sha(raw)}
    bundle = lv7.bundle_buffer(c, stem, spec, lv5)
    for change in ({"final_holdout_eligible": False}, {"positive_class": {"malware": True}},
                   {"library_version": "wrong"}, {"recipe": {**meta["recipe"], "names": meta["recipe"]["names"][::-1]}},
                   {"calibration": {"a": 1., "b": 1.}},
                   {"decision": {**meta["decision"],
                                 "threshold_raw": math.nextafter(thresholds["best_f1"], -math.inf)}}):
        with pytest.raises(lv7.Refusal):
            lv7.validate_metadata(stem, spec, {**meta, **change}, recipe, lv5.pm)
    seen = []

    def fake_load(raw, names):
        seen.append(raw)
        assert raw == model and list(names) == list(recipe.NAMES)

        class Estimator:
            def predict(self, rows, *, raw_score, num_threads):
                assert raw_score is True and num_threads == 1
                return np.full(len(rows), thresholds["5%"])

        return Estimator()

    monkeypatch.setattr(lv5.pm, "_load_lightgbm", fake_load)
    model_path.write_bytes(b"replaced")
    loaded = lv5.smoke_bundles({stem: bundle})
    assert seen == [model]
    with pytest.raises(lv7.Refusal):
        lv7.bundle_buffer(c, stem, spec, lv5)
    model_path.write_bytes(model)
    acceptance = {"acceptance": "owner_override", "gate_passed": False, "model_sha256": spec["model_sha256"],
                  "ledger_line": 1, "ledger_cache_sha256": lv7.B_SNAPSHOT_SHA,
                  "deviation_commit": lv7.DEVIATION, "operating_point": "5%", "threshold_raw": thresholds["5%"],
                  "ledger_path": lv7.LV5_LEDGER, "deviation_section": "Synthetic proof",
                  "dF1_vs_baseline_count": [0.1, 0.0], "dF1_vs_baseline_recipe": [0.1, -0.01]}
    accept_path = lv7.INSTALL + ".accept.json"
    receipt = lv7.encode_json(acceptance)
    write(c.root, accept_path, receipt)
    c.manifest["files"][accept_path] = {"bytes": len(receipt), "sha256": lv7.sha(receipt)}
    c.manifest["models"]["installed"] = {"meta_sha256": lv7.sha(metadata)}
    monkeypatch.setattr(lv5.pm, "ROOT", c.root)
    monkeypatch.setattr(lv5.pm, "MODEL_BASE", c.root / lv7.INSTALL)
    monkeypatch.setitem(lv5.pm.APPROVED_OWNER_OVERRIDES, spec["model_sha256"],
                        (1, lv7.B_SNAPSHOT_SHA, lv7.DEVIATION))
    with pytest.raises(ValueError, match="could not be read"):
        lv7.installed_smoke(c, {stem: bundle}, loaded, lv5)
    fields = ["1", "complete", *(["—"] * 12), lv7.B_SNAPSHOT_SHA, "synthetic", "synthetic"]
    ledger = write(c.root, lv7.LV5_LEDGER, ("| " + " | ".join(fields) + " |\n").encode())
    lv7.installed_smoke(c, {stem: bundle}, loaded, lv5)
    ledger.write_text("| 1 | failed |\n")
    with pytest.raises(ValueError, match="ledger entry mismatch"):
        lv7.installed_smoke(c, {stem: bundle}, loaded, lv5)
    installed = c.root / (lv7.INSTALL + ".lgbm.txt")
    installed.write_bytes(b"changed")
    with pytest.raises(lv7.Refusal):
        lv7.installed_smoke(c, {stem: bundle}, loaded, lv5)


def test_one_reservation_across_worktrees_and_tags(repo):
    """T04"""
    c = repo
    code = """
import runpy, sys
from pathlib import Path
ns = runpy.run_path(sys.argv[1])
lv7 = ns["lv7"]
lv7.A_COUNTS, lv7.B_COUNTS = ns["A_TINY"], ns["B_TINY"]
lv7.owner_home = Path.home
c = ns["resolve_fixture"](Path(sys.argv[2]))
try:
    ns["run"](c)
except lv7.Refusal:
    sys.exit(1)
"""
    args = [sys.executable, "-B", "-c", code, str(Path(__file__).resolve()), str(c.root)]
    children = [subprocess.Popen(args) for _ in range(2)]
    assert sorted(child.wait(timeout=45) for child in children) == [0, 1]
    attempts = lv7.read_state(c)
    assert len(attempts) == 1 and attempts[0].result["status"] == "complete"
    assert sorted(path.name for path in (c.root / lv7.CACHE_ROOT).iterdir()) == ["run_0001"]
    with pytest.raises(lv7.Refusal, match="spent"):
        run(c)
    with pytest.raises(lv7.Refusal, match="checkout"):
        lv7.candidate(c.root, lambda: AT_FIRST, env={lv7.DATA_ENV: str(c.root)})
    worktree = c.root.parent / "alternate-worktree"
    git(c.root, "worktree", "add", "--detach", str(worktree), c.commit)
    with pytest.raises(lv7.Refusal, match="wrong-owner"):
        resolve_fixture(worktree)
    newer = "apk-candidate-fixture-repeat"
    changed = {**c.manifest, "candidate_tag": newer}
    raw_manifest = lv7.encode_json(changed)
    write(c.root, lv7.MANIFEST, raw_manifest)
    git(c.root, "commit", "--amend", "--only", "-q", "--no-edit", "--", lv7.MANIFEST)
    git(c.root, "tag", "-a", newer, "-m", f"manifest-sha256 {lv7.sha(raw_manifest)}")
    later = resolve_fixture(c.root, tag=newer)
    with lv7.locked(later):
        assert len(lv7.read_state(later)) == 1
        with pytest.raises(lv7.Refusal, match="spent"):
            lv7.authorize(later, lv7.read_state(later), lv7.parse_cli(FIRST_RUN), AT_FIRST)
    git(c.root, "checkout", "--detach", "-q", c.commit)
    ledger = c.root / lv7.LEDGER
    raw = ledger.read_bytes()
    ledger.write_bytes(lv7.SCAFFOLD)
    with pytest.raises(lv7.Refusal, match="missing-history"):
        lv7.read_state(c)
    ledger.write_bytes(raw.replace(b" | complete | ", b" | failed | "))
    with pytest.raises(lv7.Refusal, match="projection"):
        lv7.read_state(c)
    ledger.write_bytes(raw)
    lock = c.state / "ledger.lock"
    lock.rename(c.state / "old-lock")
    with pytest.raises(FileNotFoundError):
        run(c)
    write(c.state, "ledger.lock", b"", 0o600)
    with pytest.raises(lv7.Refusal, match="anchor"):
        run(c)


class Crash(BaseException):
    """Abrupt process exit without handled-error projection."""


def test_interrupted_attempt_stays_spent(tmp_path, monkeypatch):
    """T05"""
    monkeypatch.setattr(lv7, "A_COUNTS", A_TINY)
    monkeypatch.setattr(lv7, "B_COUNTS", B_TINY)
    boundaries = ("before-reservation", "after-reservation", "after-reserved-projection",
                  "before-protected-worker", "after-protected-worker", "before-cache-manifest",
                  "after-cache-manifest", "before-cache-rename", "after-cache-rename", "after-cache-sync",
                  "after-terminal-receipt", "after-completion")
    for boundary in boundaries:
        c = tiny_repo(tmp_path / boundary)

        def fault(at):
            if at == boundary:
                raise Crash

        with pytest.raises(Crash):
            run(c, fault=fault)
        if boundary == "before-reservation":
            assert lv7.read_state(c) == []
            continue
        assert (c.state / "attempt_0001.json").is_file()
        with pytest.raises(lv7.Refusal):
            run(c)
        has_terminal = (c.state / "result_0001.json").exists()
        assert has_terminal == (boundary in ("after-terminal-receipt", "after-completion"))
        if not has_terminal:
            with pytest.raises(lv7.Refusal):
                publish_fixture(c, 1)
    lock_survives_parent_kill(tiny_repo(tmp_path / "live-child"))


def lock_survives_parent_kill(c):
    child = '''
import os, sys, time
from pathlib import Path
lock, stage = int(sys.argv[1]), Path(sys.argv[2])
os.fstat(lock)
(stage / "ready").touch()
end = time.monotonic() + 8
while not (stage / "release").exists() and time.monotonic() < end:
    time.sleep(0.02)
'''
    parent = '''
import fcntl, os, subprocess, sys, time
from pathlib import Path
state, code = Path(sys.argv[1]), sys.argv[2]
lock = os.open(state / "ledger.lock", os.O_RDONLY)
fcntl.flock(lock, fcntl.LOCK_EX)
subprocess.Popen([sys.executable, "-B", "-c", code, str(lock), str(state)], pass_fds=(lock,))
time.sleep(30)
'''
    process = subprocess.Popen([sys.executable, "-B", "-c", parent, str(c.state), child])
    begin = time.monotonic()
    try:
        while not (c.state / "ready").is_file() and time.monotonic() - begin < 6:
            time.sleep(0.02)
        assert (c.state / "ready").is_file()
        process.kill()
        process.wait(timeout=5)
        with (c.state / "ledger.lock").open("rb") as lock:
            with pytest.raises(BlockingIOError):
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            (c.state / "release").touch()
            for _ in range(150):
                try:
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    time.sleep(0.02)
            else:
                pytest.fail("Child did not relinquish the inherited lock")
    finally:
        (c.state / "release").touch()
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)


def test_protected_worker_phase_and_allowlist(repo, monkeypatch):
    """T06"""
    use_synthetic_holdout(monkeypatch)
    c = repo
    train_rows = [(member, 1, "train", unit) for member, unit in zip(sorted(lv7.SOURCES), (8, 9))]
    test_rows = [(member, index, "final_holdout", unit) for member, index, _, unit, _, _ in ROWS]
    columns = ("file", "row_index", "side", "group_id")
    seen = []
    sources = {member: (list(range(5)), []) for member in lv7.SOURCES}
    write(c.root, lv7.HOLDOUT, b"Synthetic protected file\n")
    train_path = f"{lv7.MEMBERSHIP_DIR}/train.csv"
    write(c.root, train_path, b"Synthetic train file\n")

    def select(membership, _):
        labels = membership.file.map(lv7.SOURCES)
        n = len(membership)
        packages = ["test-fixture-" + str(member) + str(idx) for member, idx in zip(
            membership.file, membership.row_index)]
        family = ["test-fixture-family-" + str(group) for group in membership.group_id]
        return membership.assign(label=labels, Package=packages, MalFamily=family), np.zeros((n, 166), dtype=int)

    def load_split(split, reason=None):
        seen.append((split, reason, os.environ.get(lv7.SAFETY_ENV)))
        path = c.root / (lv7.HOLDOUT if split == "final_holdout" else train_path)
        path.read_bytes()
        return pd.DataFrame(test_rows if split == "final_holdout" else train_rows, columns=columns)

    helper = SimpleNamespace(models=SimpleNamespace(_sources=lambda: sources, _select=select),
                             splits=SimpleNamespace(load_split=load_split), profile_stats=lv5.profile_stats,
                             bundle_scores=lambda *args: np.zeros(4))
    bundles = {stem: {"protocol": "A"} for stem in lv7.A_STEMS}
    guard = lv7.WorkerReads(c.root, {train_path: "train-membership"},
                            runtime_roots=(Path(sys.prefix).resolve(), Path(sys.base_prefix).resolve()))
    with lv7.audited(guard):
        payload, _ = lv7.protected_inputs(c, helper, guard, bundles, bundles, "fixture reason", lambda: None)
    assert seen == [("train", None, None), ("final_holdout", "fixture reason", "1")]
    assert payload.keys() == lv7.A_PAYLOAD and lv7.SAFETY_ENV not in os.environ
    assert (lv7.HOLDOUT, "protected-membership") in guard.opened
    guard = lv7.WorkerReads(c.root, {})
    for illegal in [*lv7.NO_PREFLIGHT_OPEN, "data/real/fixture"]:
        with pytest.raises(lv7.Refusal):
            with lv7.audited(guard):
                (c.root / illegal).read_bytes()
    with pytest.raises(lv7.Refusal, match="pairing"):
        lv7.protected_inputs(c, helper, guard, {}, {"B_lr": {}}, "fixture reason", lambda: None)
    with pytest.raises(RuntimeError):
        with guard.authorize_holdout(load_split):
            raise RuntimeError
    assert lv7.SAFETY_ENV not in os.environ
    with pytest.raises((OSError, lv7.Refusal)):
        lv7.task_from_pipe(1234)
    for broken in (test_rows + test_rows[:1], [(*test_rows[0][:3], -1), *test_rows[1:]],
                   [(test_rows[0][0], 900, *test_rows[0][2:]), *test_rows[1:]]):
        with pytest.raises(lv7.Refusal):
            lv7.checked_vectors(pd.DataFrame(broken, columns=columns), "final_holdout", sources, helper)


def test_cache_round_trip_and_integrity(repo):
    """T07"""
    cut = lv7.A_CUTOFFS["A_lightgbm"]["5%"]
    lower, upper = math.nextafter(cut, -math.inf), math.nextafter(cut, math.inf)
    margins = [lower, cut, upper, cut]
    assert lv7.parse_scores(lv7.encode_scores(margins), 4, canonical=True) == margins
    assert [score >= cut for score in margins] == [False, True, True, True]
    for bad in (b"score\nnan\n", b"score\ninf\n", b"not_score\n0.0\n", b"score\n0.0", b"score\n1\n"):
        with pytest.raises(lv7.Refusal):
            lv7.parse_scores(bad, 1, canonical=True)
    with pytest.raises(lv7.Refusal, match="row-order"):
        lv7.parse_rows(lv7.encode_rows(ROWS[::-1]), "A", A_TINY)
    run(repo)
    row = lv7.read_state(repo)[0].result
    cache = repo.root / row["cache_path"]
    files = lv7.directory_snapshot(cache, lv7.A_FILES, private=True)
    assert len(files) == 6 and lv7.snapshot_digest(files) == row["cache_sha256"]
    assert lv7.snapshot_digest(dict(reversed(list(files.items())))) == row["cache_sha256"]
    _, tables, _ = lv7.validate_cache(repo, row, files, lv7.sha(b"synthetic proof"))
    assert tables.rows == ROWS
    for name in lv7.A_FILES - {"manifest.json"}:
        changed = {**files, name: files[name] + b"\n"}
        with pytest.raises(lv7.Refusal, match="file-digest"):
            lv7.validate_cache(repo, row, changed, lv7.sha(b"synthetic proof"))
    for key in ("draws", "seed", "helper_sha256", "opened"):
        manifest = lv7.strict_json(files["manifest.json"])
        manifest[key] = 1
        with pytest.raises((lv7.Refusal, TypeError)):
            lv7.validate_cache(repo, row, {**files, "manifest.json": lv7.encode_json(manifest)},
                               lv7.sha(b"synthetic proof"))
    write(cache, "extra.txt", b"unexpected", 0o600)
    with pytest.raises(lv7.Refusal, match="file-set"):
        lv7.directory_snapshot(cache, lv7.A_FILES, private=True)


def b_fixture(c, monkeypatch):
    provenance = {"recipe": {"hash": lv7.RECIPE_SHA}, "membership_sha256": {"time_dev_test": lv7.TIME_SHA}}
    c.manifest["registration"].update(recipe_sha256=lv7.RECIPE_SHA)
    c.manifest["registration"]["memberships"]["time_dev_test"] = lv7.TIME_SHA
    loads = {"scores_A_opaque": b"\xff\n"}
    files = {name: loads["scores_A_opaque"] for name in lv7.B_FILES - {"manifest.json"}}
    rows = [(*row[:3], 5, *row[4:]) if i == 2 else row for i, row in enumerate(ROWS)]
    files["rows_B.csv"] = lv7.encode_rows(rows)
    for stem in lv7.B_STEMS:
        files[f"scores_{stem}.csv"] = lv7.encode_scores([1., 0., 2., -1.])
    model_sha = lv7.sha(b"fixture")
    cut = {"best_f1": None, "1%": 2., "5%": 1.}
    specs = {s: {"model_sha256": model_sha, "thresholds": cut, "platt": {"a": 1., "b": 0.}}
             for s in lv7.B_STEMS}
    locked = {"provenance": provenance, "bundles": specs}
    bundles = {stem: {**(specs[stem] if stem in specs else {}), "protocol": stem[0], "name": stem[2:],
                      "split": "time_dev_test" if stem[0] == "B" else "dev_test", "app_eligible": False}
               for stem in lv7.ALL_STEMS}
    historical = {lv7.LV5_SCRIPT: b"fixture scorer\n",
                  **{path: f"{name} historical\n".encode() for name, path in lv7.HELPERS.items()}}
    manifest = {"run": 1, "designated": "lightgbm", "draws": lv7.DRAWS, "rows": {"A": 4, "B": 4},
                "bundles": bundles, "opened": [["$SHIELD_APK_DATA_ROOT/fixture", "membership"]],
                "reporting_helpers_sha256": {key: lv7.sha(historical[path]) for key, path in lv7.HELPERS.items()}}
    monkeypatch.setattr(lv7, "B_SCORER_SHA", lv7.sha(historical[lv7.LV5_SCRIPT]))

    def install(payload, metadata=manifest, *, rehash=True):
        if rehash:
            metadata = {**metadata, "files": {s: lv7.sha(raw) for s, raw in payload.items()}}
        snapshot = {**payload, "manifest.json": lv7.encode_json(metadata)}
        digest = lv7.snapshot_digest(snapshot)
        monkeypatch.setattr(lv7, "B_MANIFEST_SHA", lv7.sha(snapshot["manifest.json"]))
        monkeypatch.setattr(lv7, "B_SNAPSHOT_SHA", digest)
        c.manifest["time_cache"] = lv7.lv5_reference()
        models = "; ".join(f"{s}:{model_sha}" for s in lv7.ALL_STEMS)
        cutoffs = "; ".join(f"{s}=none/2.0/1.0" for s in lv7.ALL_STEMS)
        cells = ("1", "complete", "first", lv7.NA, "synthetic", lv7.B_COMMIT, lv7.B_SCORER_SHA,
                 lv7.FREEZE_SHA, lv7.RECIPE_SHA, lv7.sha(b"development"), lv7.TIME_SHA, models, cutoffs,
                 lv7.B_CACHE, digest, "synthetic", "synthetic")
        ledger = ("| " + " | ".join(cells) + " |\n").encode()
        for path, data in {lv7.LV5_LEDGER: ledger,
                           **{f"{lv7.B_CACHE}/{s}": raw for s, raw in snapshot.items()}}.items():
            write(c.root, path, data)
            c.manifest["files"][path] = {"sha256": lv7.sha(data), "bytes": len(data)}
        historical[lv7.LV5_LEDGER] = ledger

    real_committed = lv7.committed
    monkeypatch.setattr(lv7, "committed", lambda root, commit, name:
                        historical[name] if name in historical else real_committed(root, commit, name))
    install(files)
    return locked, specs, files, manifest, install, rows


def test_lv5_time_cache_exact_identity(repo, monkeypatch):
    """T09"""
    c = repo
    locked, specs, files, manifest, install, rows = b_fixture(c, monkeypatch)
    seen = []
    parser = lv7.read_table

    def spy(raw, columns):
        assert b"\xff" not in raw
        seen.append(columns)
        return parser(raw, columns)

    monkeypatch.setattr(lv7, "read_table", spy)
    assert lv7.admit_time_cache(c, locked, specs).rows == rows
    assert seen == [lv7.ROW_COLUMNS] + [("score",)] * 5
    saved = lv7.B_SNAPSHOT_SHA
    monkeypatch.setattr(lv7, "B_SNAPSHOT_SHA", "0" * 64)
    with pytest.raises(lv7.Refusal):
        lv7.admit_time_cache(c, locked, specs)
    monkeypatch.setattr(lv7, "B_SNAPSHOT_SHA", saved)
    for change in ({"run": 2}, {"draws": 4}, {"rows": {"A": 4, "B": 9}},
                   {"reporting_helpers_sha256": {"apk_models": "0" * 64}}):
        install(files, {**manifest, **change})
        with pytest.raises(lv7.Refusal):
            lv7.admit_time_cache(c, locked, specs)
    key = "B_lr"
    base = manifest["bundles"][key]
    for change in ({"split": "dev_test"}, {"model_sha256": "0" * 64},
                   {"thresholds": {**base["thresholds"], "5%": math.nextafter(1., math.inf)}},
                   {"platt": {"a": 2., "b": 0.}}, {"app_eligible": True}):
        install(files, {**manifest, "bundles": {**manifest["bundles"], key: {**base, **change}}})
        with pytest.raises(lv7.Refusal, match="legacy-model"):
            lv7.admit_time_cache(c, locked, specs)
    for name, data in (("rows_B.csv", lv7.encode_rows(rows[:-1])), ("scores_B_lr.csv", b"score\nNaN\n")):
        install({**files, name: data})
        with pytest.raises(lv7.Refusal):
            lv7.admit_time_cache(c, locked, specs)
    install(files, {**manifest, "files": {}}, rehash=False)
    with pytest.raises(lv7.Refusal, match="legacy-manifest"):
        lv7.admit_time_cache(c, locked, specs)
    install(files)
    with monkeypatch.context() as patch:
        patch.setitem(c.manifest["registration"], "recipe_sha256", "0" * 64)
        with pytest.raises(lv7.Refusal, match="historical-provenance"):
            run(c, admission=lambda _: lv7.admit_time_cache(c, locked, specs),
                launch=lambda *a, **kw: pytest.fail("Invalid B reached a worker"))
        assert lv7.read_state(c) == []


def archive_checkpoint(c):
    local = c.root / lv7.LEDGER
    before = local.read_bytes()
    paths = [lv7.LEDGER]
    if (c.root / lv7.REPORT).exists():
        paths.append(lv7.REPORT)
    stage_files(c.root, *paths)
    git(c.root, "commit", "-qm", "Fixture archival checkpoint", at="2026-12-06T08:00:00Z")
    rev = git(c.root, "rev-parse", "HEAD")
    report = (c.root / lv7.REPORT).read_bytes() if lv7.REPORT in paths else None
    git(c.root, "checkout", "--detach", "-q", c.commit)
    local.write_bytes(before)
    if report is not None:
        write(c.root, lv7.REPORT, report)
    return rev


def approve_again(c, data=None):
    archive = archive_checkpoint(c)
    at = lv7.utc("2026-12-06T08:30:00Z")
    reason = "Repeat fixture after review"
    receipt = {"schema_version": 1, "uid": os.getuid(), "candidate_commit": c.commit,
               "manifest_sha256": c.digest, "holdout_sha256": c.holdout, "run_date_ist": "2026-12-06",
               "approved_utc": "2026-12-06T08:00:00Z", "previous_id": 1, "reason": reason,
               "earlier_result_seen": True, "archive_commit": archive}
    write(c.state, "again_0001.json", lv7.encode_json({**receipt, **(data or {})}), 0o600)
    return ["--real", "--again", reason, "--previous", "1"], at, receipt


def test_exception_requires_owner_receipt_and_history(repo):
    """T10"""
    c = repo
    again = ["--real", "--again", "Repeat fixture after review", "--previous", "1"]
    with pytest.raises(lv7.Refusal, match="repeat-history"):
        run(c, again)
    run(c)
    first = lv7.read_state(c)[0].result
    with pytest.raises(FileNotFoundError):
        run(c, again)
    original_cache = lv7.directory_snapshot(c.root / first["cache_path"], lv7.A_FILES, private=True)
    original_report = lv7.REPORT_HEADER.encode() + b"Synthetic archival bytes\n"
    write(c.root, lv7.REPORT, original_report)
    again, at, receipt = approve_again(c, {"archive_commit": c.commit})
    with pytest.raises(lv7.Refusal, match="archive-ledger"):
        run(c, again, at=at)
    for key, value in (("uid", -1), ("reason", "different"), ("run_date_ist", lv7.FIRST), ("previous_id", 99)):
        write(c.state, "again_0001.json", lv7.encode_json({**receipt, key: value}), 0o600)
        with pytest.raises(lv7.Refusal):
            run(c, again, at=at)
    write(c.state, "again_0001.json", lv7.encode_json(receipt), 0o600)
    with pytest.raises(lv7.Refusal, match="repeat-history"):
        run(c, again[:-1] + ["2"], at=at)
    run(c, again, at=at)
    attempts = lv7.read_state(c)
    assert len(attempts) == 2 and attempts[0].result == first
    assert attempts[1].result["previous_id"] == "1" and attempts[1].result["authorization"].startswith("receipt:")
    assert lv7.directory_snapshot(c.root / first["cache_path"], lv7.A_FILES, private=True) == original_cache
    assert (c.root / lv7.REPORT).read_bytes() == original_report
    with pytest.raises(lv7.Refusal, match="already-terminal"):
        lv7.close_reserved(c, 2, "Close", lambda: at, lv7.no_fault)
    with pytest.raises(lv7.Refusal, match="not-latest"):
        lv7.close_reserved(c, 1, "Close", lambda: at, lv7.no_fault)

    abandoned = tiny_repo(c.root.parent / "abandoned")

    def fault(boundary):
        if boundary == "after-reservation":
            raise Crash

    with pytest.raises(Crash):
        run(abandoned, fault=fault)
    assert (abandoned.root / lv7.LEDGER).read_bytes() == lv7.SCAFFOLD
    lv7.close_reserved(abandoned, 1, "Interrupted fixture session", lambda: at, lv7.no_fault)
    closed = lv7.read_state(abandoned)[0]
    assert closed.projected == closed.result
    assert closed.result["headline_outcome"] == "failed:recovery:abandoned"
    assert closed.result["cache_sha256"] == lv7.NA
    with pytest.raises(lv7.Refusal, match="spent"):
        run(abandoned)


def publish_fixture(c, idx, *, renderer=None):
    def render(_, row, manifest, data, time, specs, india, helper):
        return (f"<!-- lv7-attempt {row['id']} begin -->\n"
                f"Aggregate {data.counts['rows']} / {time.counts['rows']}\n"
                f"<!-- lv7-attempt {row['id']} end -->\n")

    return lv7.publish_completed(c, idx, stub_admission(c).time, {}, INDIA, lv7.sha(b"synthetic proof"),
                                 lv5, render=renderer or render)


def test_publish_only_after_completed_attempt(repo, monkeypatch):
    """T08"""
    c = repo
    prepared = []

    def crash(boundary):
        if boundary == "after-terminal-receipt":
            raise Crash

    with pytest.raises(Crash):
        run(c, fault=crash)
    assert b" | reserved | " in (c.root / lv7.LEDGER).read_bytes()
    report = c.root / lv7.REPORT
    tail = b"## Lv7c error analysis\n\nPreserved synthetic tail.\n"
    write(c.root, lv7.REPORT, lv7.REPORT_HEADER.encode() + tail)
    forbidden = lambda *a, **kw: pytest.fail("Publication touched a split or estimator")
    monkeypatch.setattr(lv5.splits, "load_split", forbidden)
    monkeypatch.setattr(lv5, "load_estimator", forbidden)

    def interrupted(*_):
        prepared.append(True)
        raise OSError("synthetic publication interruption")

    with pytest.raises(OSError):
        publish_fixture(c, 1, renderer=interrupted)
    assert prepared and lv7.read_state(c)[0].result["status"] == "complete"
    assert report.read_bytes() == lv7.REPORT_HEADER.encode() + tail
    receipt = (c.state / "result_0001.json").read_bytes()
    ledger = (c.root / lv7.LEDGER).read_bytes()
    run(c, ["--publish-only", "--attempt", "1"], launch=forbidden, admission=forbidden,
        publish=publish_fixture, at=lv7.utc("2026-12-01T00:00:00Z"))
    first = report.read_bytes()
    assert b"Aggregate 4 / 4" in first and first.endswith(tail)
    publish_fixture(c, 1)
    assert report.read_bytes() == first and (c.root / lv7.LEDGER).read_bytes() == ledger
    assert (c.state / "result_0001.json").read_bytes() == receipt

    again, at, _ = approve_again(c)
    run(c, again, at=at, publish=publish_fixture)
    second = report.read_bytes()
    assert second.startswith(first.removesuffix(tail)) and second.endswith(tail)
    assert second.index(b"lv7-attempt 1 begin") < second.index(b"lv7-attempt 2 begin")
    publish_fixture(c, 1)
    assert report.read_bytes() == second
    report.write_bytes(second.replace(b"Aggregate 4 / 4", b"Altered", 1))
    with pytest.raises(lv7.Refusal, match="generated-block-changed"):
        publish_fixture(c, 1)
    report.write_bytes(second)
    with pytest.raises(lv7.Refusal, match="unknown-attempt"):
        publish_fixture(c, 3)
    helper = c.root / lv7.HELPERS["apk_models"]
    helper_raw = helper.read_bytes()
    helper.write_bytes(b"# Mutated reporter\n")
    with pytest.raises(lv7.Refusal):
        publish_fixture(c, 1)
    helper.write_bytes(helper_raw)
    row = lv7.read_state(c)[0].result
    path = c.root / row["cache_path"] / "scores_A_lightgbm.csv"
    path.write_bytes(path.read_bytes().replace(b"3.0", b"2.0"))
    with pytest.raises(lv7.Refusal, match="cache-digest"):
        publish_fixture(c, 1)
    assert (c.state / "result_0001.json").read_bytes() == receipt


def test_fresh_worker_thread_and_margin_parity(repo, monkeypatch):
    """T11"""
    c = repo
    probe = """
import os, socket, sys, time
from pathlib import Path
caps = ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS')
assert all(os.environ[k] == '1' for k in caps)
assert os.environ['PYTHONPATH'] == str(Path.cwd() / 'src')
assert 'SHIELD_APK_FINAL_HOLDOUT' not in os.environ
assert 'SHIELD_HASH_API_KEY' not in os.environ
assert 'UNRELATED_TEST_SECRET' not in os.environ
with os.fdopen(int(sys.argv[2]), 'rb') as stream:
    assert b'manifest_sha256' in stream.read()
Path('synthetic_worker_ran').write_text('ok')
"""
    monkeypatch.setattr(lv7, "interpreter", lambda _: Path(sys.executable))
    monkeypatch.setenv("UNRELATED_TEST_SECRET", "fixture secret")
    original = (c.root / lv7.SCRIPT).read_bytes()
    worker = write(c.root, lv7.SCRIPT, probe.encode())
    lv7.spawn_worker(c)
    assert (c.root / "synthetic_worker_ran").read_text() == "ok"
    worker.write_text(probe + "\nimport signal\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\ntime.sleep(60)\n")
    with pytest.raises(lv7.Refusal, match="timeout"):
        lv7.spawn_worker(c, timeout=0.5)
    worker.write_text(probe + "\nsys.exit(7)\n")
    with pytest.raises(lv7.Refusal, match="worker-failed"):
        lv7.spawn_worker(c)
    with pytest.raises(lv7.Refusal, match="audit-denial"):
        with lv7.audited(lv7.Offline()):
            try:
                socket.getaddrinfo("synthetic.invalid", 443)
            except lv7.Refusal:
                pass

    worker.write_bytes(original)
    with pytest.raises(lv7.Refusal, match="unexpected-file-set"):
        run(c, launch=lambda *a, **kw: None)
    assert lv7.read_state(c)[0].result["status"] == "failed"
    cut = lv7.A_CUTOFFS["A_lightgbm"]["5%"]
    x = np.zeros((3, 166), dtype=np.uint8)
    x[0, [0, 7]] = 1
    x[1, [3, 8, 9]] = 1
    widths = {"baseline_count": 1, "baseline_recipe": 166}

    class Linear:
        def __init__(self, name):
            self.name = name
            self.calls = []

        def decision_function(self, bits):
            assert bits.shape == (1, widths[self.name])
            self.calls.append(bits.copy())
            return np.array([cut])

    for name in widths:
        baseline = Linear(name)
        bundle = {"name": name, "stem": "A_" + name}
        assert (lv5.bundle_scores(bundle, baseline, x) == cut).all()
        assert len(baseline.calls) == 3
        observed = np.concatenate(baseline.calls)
        assert np.array_equal(observed, x if name == "baseline_recipe" else x.sum(axis=1, keepdims=True))

    class Booster:
        calls = 0

        def predict(self, bits, *, raw_score, num_threads):
            assert np.array_equal(bits, x) and raw_score is True and num_threads == 1
            self.calls += 1
            return np.array([math.nextafter(cut, -math.inf), cut, math.nextafter(cut, math.inf)])

    booster = Booster()
    scores = lv5.bundle_scores({"name": "lightgbm", "stem": "A_lightgbm"}, SimpleNamespace(booster_=booster), x)
    assert booster.calls == 1 and (scores >= cut).tolist() == [False, True, True]
    pm = lv5.pm
    manifest = SimpleNamespace(permissions={f["full_name"] for f in lv5.recipe.FEATURES[:2]})
    inclusive = SimpleNamespace(predict=lambda bits, **kw: np.array([cut]))
    assert pm.PermissionModel(inclusive, lv5.recipe, "lightgbm", cut).score(manifest) is True


UPLOAD_PROOF_IDS = {
    "test_apk": {"test_upload_api[kind=apk-200]", "test_upload_api[kind=apk&loan_access=yes-200]",
                 "test_upload_rejections[oversize]", "test_upload_rejections[declared_oversize]",
                 "test_no_network_no_writes_no_execution"},
    "test_apk_lv4b": {"test_disconnect_during_upload_sends_no_report",
                      "test_disconnect_while_waiting_sends_no_report", "test_disconnect_while_running_sends_no_report",
                      "test_result_wins_tie_and_watch_ends", "test_handler_cancellation_cancels_job",
                      "test_in_process_mode_has_no_cancellation", "test_uvicorn_socket_close_cancels_running_job"},
}


def proof_cases_xml(routes):
    count = sum(map(len, routes.values()))
    suite = ElementTree.Element("testsuite", tests=str(count), errors="0", failures="0", skipped="0")
    for module, names in sorted(routes.items()):
        for name in sorted(names):
            ElementTree.SubElement(suite, "testcase", classname=f"tests.{module}", name=name)
    return suite, count


def proof_property(node, name, payload):
    props = node.find("./properties")
    if props is None:
        props = ElementTree.Element("properties")
        node.insert(0, props)
    ElementTree.SubElement(props, "property", name=name, value=lv7.encode_json(payload).decode().strip())


def proof_run_xml(suite):
    if hasattr(lv7, "expected_route_settings"):
        for case in suite.findall("./testcase"):
            module, name = case.get("classname").removeprefix("tests."), case.get("name")
            proof_property(case, "lv7_route_settings", lv7.expected_route_settings(module, name))


def india_suite(tmp_path, *, target=None, plugin=None, collect=True):
    xml = tmp_path / "india.xml"
    unset = (lv7.DATA_ENV, lv7.SAFETY_ENV, "SHIELD_HASH_API_KEY", "SHIELD_APK_SCAN_SECONDS",
             "SHIELD_APK_DEX_WALK_SECONDS", "SHIELD_APK_SIGNATURE_SECONDS")
    env = {k: v for k, v in os.environ.items() if k not in unset}
    env.update(PYTHONPATH=os.pathsep.join(map(str, (PROJECT / "src", tmp_path))), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
               SHIELD_APK_MODEL="1", SHIELD_APK_CLASSIFIER="1", SHIELD_HASH_LOOKUP_ENABLED="0", SHIELD_LIVE_CHECKS="0")
    args = [sys.executable, "-B", "-m", "pytest", "-q"]
    if collect:
        args += ["-p", "scripts.apk_lv7_score_holdout"]
    if plugin:
        args += ["-p", plugin]
    args += [target or lv7.INDIA_TEST, "-o", "junit_family=xunit1", f"--junitxml={xml}",
             f"--basetemp={tmp_path / 'india-fixtures'}"]
    return subprocess.run(args, cwd=PROJECT, env=env, capture_output=True, timeout=45), xml


def test_india_proof_gates_unlock(repo, monkeypatch, tmp_path):
    """T12"""
    c = repo
    result, xml = india_suite(tmp_path)
    assert result.returncode == 0, result.stdout.decode()
    source = (PROJECT / lv7.INDIA_SOURCE).read_bytes()
    expected = lv7.tagged_india_cases(source)
    count = len(expected)
    raw = xml.read_bytes()
    wiring, wiring_count = proof_cases_xml({"test_apk_lv5b": lv7.WIRING_CASES})
    api, api_count = proof_cases_xml(UPLOAD_PROOF_IDS)
    settings = lv7.PRODUCT_SETTINGS
    india_receipt = {"count": count, "sha256": lv7.sha(raw)}
    identity = ElementTree.fromstring(raw).find(".//testsuite/properties/property[@name='lv7_india_sources']")
    india_receipt.update(lv7.strict_json((identity.attrib["value"] + "\n").encode()))
    for route, suite in (("wiring", wiring), ("upload_api", api)):
        proof_run_xml(suite)
        proof_property(suite, f"lv7_{route}_sources", {"product_commit": c.product, "modules": {}})
    proof_property(api, "lv7_deployment_settings", settings)
    fixtures = {"india": (raw, india_receipt),
                "wiring": (ElementTree.tostring(wiring), {"count": wiring_count, "product_commit": c.product,
                                                         "modules": {}}),
                "upload_api": (ElementTree.tostring(api), {"count": api_count, "product_commit": c.product,
                                                          "modules": {}})}
    path = lv7.INDIA_SOURCE
    write(c.root, path, source)
    c.manifest["files"][path] = {"sha256": lv7.sha(source), "bytes": len(source)}
    c.manifest["runtime"]["product"] = settings

    def receipt(_, name, *args):
        return fixtures[name]

    monkeypatch.setattr(lv7, "evidence_receipt", receipt)
    projection, digest = lv7.evidence_gate(c)
    assert len(projection["cases"]) == count and digest == lv7.sha(raw)
    assert projection["cases"]["L6"]["status"] == "known limit"
    assert projection["cases"]["P1"]["policy_match"] is True
    assert projection["cases"]["P1"]["actual"] == "likely_scam"
    assert projection["cases"]["C1"]["actual"] == "cant_judge"
    assert all(case["pinned"] == case["actual"] for case in projection["cases"].values())

    for defect in ("failure", "duplicate", "wrong-case"):
        tree = ElementTree.fromstring(raw)
        first = tree.find(".//testcase")
        if defect == "failure":
            ElementTree.SubElement(first, "failure")
        elif defect == "duplicate":
            props = first.find("./properties")
            props.append(props[0])
        else:
            first.attrib["name"] = "test_india_fixture[F99]"
        fixtures["india"] = (ElementTree.tostring(tree), {"count": count, "sha256": digest})
        with pytest.raises(lv7.Refusal):
            lv7.evidence_gate(c)
    fixtures["india"] = (raw, india_receipt)
    wire = ElementTree.Element("testsuite", tests="1")
    ElementTree.SubElement(wire, "testcase", classname="test_apk_lv5b", name="test_synthetic_other")
    fixtures["wiring"] = (ElementTree.tostring(wire), {"count": 1})
    with pytest.raises(lv7.Refusal, match="missing-wiring"):
        lv7.evidence_gate(c)
    assert lv7.read_state(c) == []


def test_india_exit_zero_without_projection_explains_how_to_collect(proof_repo, tmp_path):
    """R2-02"""
    c, _, _, _ = proof_repo
    result, xml = india_suite(tmp_path, target=lv7.INDIA_TEST + "::test_india_fixture[L1]", collect=False)
    assert result.returncode == 0, result.stdout.decode()
    raw = xml.read_bytes()
    assert b"lv7_india_case" not in raw
    gate = c.manifest["gates"]["india"]
    write(c.root, gate["path"], raw)
    gate["sha256"] = lv7.sha(raw)
    c.manifest["files"][gate["path"]].update(sha256=lv7.sha(raw), bytes=len(raw))
    with pytest.raises(lv7.Refusal, match=r"S9 evidence expected one lv7_india_case per testcase, collect with -p"):
        lv7.evidence_gate(c)


def report_fixture(c):
    c.manifest["registration"].update(recipe_sha256=lv7.RECIPE_SHA, prereg_sha256="f" * 64,
                                      amendment_sha256="e" * 64, archives={})
    specs = {s: {"thresholds": lv7.A_CUTOFFS[s] if s in lv7.A_STEMS else {"5%": 0., "1%": 2., "best_f1": None},
                 "model_sha256": "a" * 64, "meta_sha256": "b" * 64, "platt": {"a": 1., "b": 0.}}
             for s in (*lv7.A_STEMS, *lv7.B_STEMS)}
    row = lv7.read_state(c)[0].result
    seed_manifest = lv7.strict_json((c.root / row["cache_path"] / "manifest.json").read_bytes())
    scores = {s: [0., -1., 3., 1.] for s in lv7.A_STEMS}
    a = lv7.Tables(ROWS, scores, lv7.row_counts(ROWS, "A"))
    b_rows = [(*r[:3], 5, *r[4:]) if i == 2 else r for i, r in enumerate(ROWS)]
    b = lv7.Tables(b_rows, {s: scores["A_lightgbm"] for s in lv7.B_STEMS}, B_TINY)
    c1 = {"id": "C1", "pinned": "cant_judge", "actual": "cant_judge", "target": "cant_judge",
          "comparator": "exactly", "status": "pass", "policy_match": True, "expected_categories": [],
          "actual_categories": [], "evidence_ids": ["apps.code_visibility"],
          "evidence": [{"scope": "unknown"}],
          "coverage": [{"part": "dex_strings", "status": "not_assessed", "reason": None}]}
    return row, seed_manifest, a, b, specs, {"schema_version": 1, "cases": {"C1": c1}}


def test_reports_use_fixed_views_and_denominators(repo):
    """T13"""
    c = repo
    run(c)
    initial = {name: (c.root / name).read_bytes() for name in (lv7.LEDGER, lv7.MANIFEST, lv7.SCRIPT)}
    for path in (lv7.INSTALL + ".accept.json", lv7.REGISTRATION, lv7.REPORT):
        initial[path] = b"synthetic immutable bytes\n"
        write(c.root, path, initial[path])
    row, manifest, a, b, specs, india = report_fixture(c)
    text = lv7.report_block(c, row, manifest, a, b, specs, india, lv5)
    assert "| A_lightgbm | 5% | -0.41229120681306813 | 2 | 1 | 0 | 1 |" in text
    assert "| 5% with sparse rows unflagged | 1 | 0 | 1 | 2 |" in text
    assert "| A_training_prior | 1% | all-negative | 0 | 0 | 2 | 2 |" in text
    assert "| A_training_prior | best_f1" not in text and "| B_lightgbm | best_f1" not in text
    assert text.index("| A_lightgbm | 5%") < text.index("| A_lightgbm | 1%") < text.index("| A_lightgbm | best_f1")
    for side in "AB":
        for cohort in ("Pooled", "Novel", "Seen"):
            assert f"### {side} · {cohort}" in text
    assert "| B_lr | context |" in text and "| B_hgb | context |" in text
    assert "Fewer than two aligned bits in 2/4 rows (1 malware, 1 benign)." in text
    assert "Can't judge 1/1 cases." in text
    assert "A 0/4, B 0/4" in text
    assert "SDK attribution" in text and "| loan_predatory | indicator |" in text
    assert "| A_lightgbm | 0 | 1 | undefined |" in text
    assert "gate_passed: false" in text
    assert all(member not in text for member in lv7.SOURCES)
    assert str(c.root) not in text and all((c.root / name).read_bytes() == raw for name, raw in initial.items())


def test_paired_group_bootstrap_and_undefined_draws():
    """T14"""
    frame = pd.DataFrame({"label": [0, 0, 1, 1], "group_id": [5, 6, 1, 1]})
    first = np.array([0., 3., 2., 2.])
    second = np.array([1., 2., 4., 0.])
    scores = {"first": first, "second": second, "zero": np.zeros(len(frame))}
    cuts = {key: {"5%": cutoff} for key, cutoff in (("first", 2.), ("second", 4.), ("zero", None))}
    rank, points, _, sampled = lv7.cohort_metrics(frame, scores, cuts, lv5)
    from sklearn.metrics import average_precision_score

    rng = np.random.default_rng(20261122)
    keys, indices = np.unique(frame.group_id, return_inverse=True)
    f1_diff, ap_diff = [], []
    for computed in lv5.trainer._draws(frame, 2000):
        units = rng.integers(len(keys), size=len(keys))
        weights = np.bincount(units, minlength=len(keys))[indices]
        assert np.array_equal(computed, weights)
        if len(np.unique(frame.label[weights > 0])) < 2:
            continue
        ap_diff.append(average_precision_score(frame.label, first, sample_weight=weights)
                       - average_precision_score(frame.label, second, sample_weight=weights))

        def f1(flag):
            tp = weights @ (flag & frame.label.eq(1))
            fp = weights @ (flag & frame.label.eq(0))
            fn = weights @ (~flag & frame.label.eq(1))
            return 2 * tp / (2 * tp + fp + fn)

        f1_diff.append(f1(first >= 2.) - f1(second >= 4.))
    point, ci, valid = lv7.paired_operating("first", "second", "5%", "f1", points, sampled, lv5)
    assert point == pytest.approx((4 / 5) - (2 / 3))
    assert ci == pytest.approx(np.percentile(f1_diff, [2.5, 97.5]))
    assert rank["paired_ap"]["first - second"]["ci"] == pytest.approx(np.percentile(ap_diff, [2.5, 97.5]))
    assert valid == rank["valid"] == len(f1_diff) < 2000
    assert points["zero 5%"]["precision"] is None and points["zero 5%"]["valid"]["precision"] == 0
    assert rank["undefined"] == 2000 - valid
    for f in (frame.iloc[:0], frame.iloc[:2]):
        inputs = {n: s[:len(f)] for n, s in scores.items()}
        r, p, _, _ = lv7.cohort_metrics(f, inputs, cuts, lv5)
        assert r["valid"] == 0 and r["pooled"]["first"]["ap"] is None
        assert p["first 5%"]["recall"] is None
        assert sum(p["first 5%"][k] for k in ("tp", "fn", "fp", "tn")) == len(f)

    big = pd.DataFrame({"label": [1] * 21 + [1] * 5 + [0, 0], "group_id": [1] * 21 + [2] * 5 + [8, 9]})
    margins = np.array([1.] * 21 + [9.] * 5 + [0., 2.])
    point, intervals, valid = lv7.family_macro(big, margins, {"5%": 1., "1%": 2.}, lv5, [1])
    assert list(point) == pytest.approx([0.5, 21 / 22, 1., 0.])
    assert intervals[2:] == [[1., 1.], [0., 0.]]
    draws = lv5.trainer._draws(big, 2000)
    assert valid == sum(w[0] > 0 and w[-2:].sum() > 0 for w in draws)
    assert lv7.family_macro(big, margins, {"5%": 1., "1%": 2.}, lv5, [])[2] == 0

    two = pd.DataFrame({"label": [1] * 21 + [1] * 22 + [0, 0],
                        "group_id": [1] * 21 + [2] * 22 + [8, 9]})
    different = np.array([1.] * 21 + [3.] * 22 + [2., 2.])
    draw = next(w for w in lv5.trainer._draws(two, 2000) if w[0] == 2 and w[21] == 1 and w[-2:].sum() == 1)
    single_draw = SimpleNamespace(trainer=SimpleNamespace(_draws=lambda *args: [draw],
                                                           _interval=lv5.trainer._interval))
    point, intervals, valid = lv7.family_macro(two, different, {"5%": 2., "1%": 3.}, single_draw, [1, 2])
    assert point == pytest.approx([0.5, (21 / 23 + 1) / 2, 0.5, 0.5])
    assert valid == 1
    for interval, expected in zip(intervals, [1 / 3, (2 * (42 / 43) + 1) / 3, 1 / 3, 1 / 3]):
        assert interval == pytest.approx([expected, expected])


@pytest.fixture
def worker_repo(tmp_path, monkeypatch):
    """Run the real bootstrap, archive and membership loaders with invented inputs."""
    production_flag = lv7.SAFETY_ENV
    use_synthetic_holdout(monkeypatch)
    monkeypatch.setattr(lv7, "A_COUNTS", A_TINY)
    monkeypatch.setattr(lv7, "B_COUNTS", B_TINY)
    root = tmp_path / "worker"
    python = Path(sys.executable)
    monkeypatch.setattr(lv7, "interpreter", lambda _: python)
    open_log = write(tmp_path, "child-opens", b"")
    bundles = {}
    inputs = {str(path.relative_to(PROJECT)): path.read_bytes()
              for path in (PROJECT / "src").rglob("*.py")}
    inputs[lv7.SCHEDULE_PATH] = (PROJECT / lv7.SCHEDULE_PATH).read_bytes()
    splits = "src/apk_splits.py"
    inputs[splits] = inputs[splits].replace(production_flag.encode(), FIXTURE_SAFETY_ENV.encode()).replace(
        b'(OUTPUT / (name + ".csv")).read_bytes()',
        b'(OUTPUT / ("synthetic_exam.csv" if name == "final_holdout" else name + ".csv")).read_bytes()')
    for stem in lv7.A_STEMS:
        model, meta = b"synthetic estimator", b"{}\n"
        inputs[lv7.model_path(stem)] = model
        inputs[lv7.meta_path(stem)] = meta
        bundles[stem] = {"name": stem.removeprefix("A_"), "protocol": "A", "final_holdout_eligible": True,
                         "model_path": lv7.model_path(stem), "model_sha256": lv7.sha(model),
                         "meta_path": lv7.meta_path(stem), "meta_sha256": lv7.sha(meta),
                         "thresholds": lv7.A_CUTOFFS[stem]}
    freeze = lv7.encode_json({"bundles": bundles})
    inputs[lv7.FREEZE] = freeze
    inputs[lv7.LV5_LEDGER] = b"Synthetic history\n"
    inputs[lv7.AMENDMENT] = b"Synthetic amendment\n"
    inputs[lv7.LV5_SCRIPT] = (PROJECT / lv7.LV5_SCRIPT).read_bytes() + b"""

# This fixture replaces native model deserialization only.
def parse_freeze(text, *, real):
    assert real is True
    return json.loads(text)

def load_estimator(bundle):
    # Exercise the deployed dependency imports under the worker's file and network guard.
    if bundle["name"] == "lightgbm":
        from lightgbm import Booster
        assert callable(Booster)
    else:
        from skops.io import loads
        from sklearn.linear_model import LogisticRegression
        assert callable(loads) and callable(LogisticRegression)

    class InventedEstimator:
        def predict(self, rows, *, raw_score, num_threads):
            assert raw_score is True and num_threads == 1
            return rows.sum(axis=1) + 0.25

        booster_ = property(lambda self: self)

        def decision_function(self, rows):
            return rows.sum(axis=1) + 0.25

    return InventedEstimator()
"""
    source_entries, prereg = [], []
    for member, label in lv7.SOURCES.items():
        name = Path(member).stem
        columns = [*lv5.recipe.NAMES, *lv5.models.META_COLUMNS]
        rows = [[int(bit < index) for bit in range(lv7.WIDTH)]
                + [f"fixture.{label}.{index}", f"family-{index == 1}", label, "2020-01-01", index, index]
                for index in range(4)]
        csv_raw = ("\n".join(",".join(map(str, row)) for row in [columns, *rows]) + "\n").encode()
        buf = io.BytesIO()
        with ZipFile(buf, "w") as archive:
            archive.writestr(member, csv_raw)
        archive_raw = buf.getvalue()
        inputs[f"{lv7.SOURCE_DIR}/{name}.zip"] = archive_raw
        source_entries.append({"name": "kronodroid_" + name, "member": member,
                               "sha256": lv7.sha(archive_raw), "csv_sha256": lv7.sha(csv_raw)})
        prereg.append(f"| {('Benign', 'Malware')[label]} | `{lv7.sha(archive_raw)}` | `{lv7.sha(csv_raw)}` |")
    inputs["data/sources.yaml"] = lv7.encode_json(source_entries)  # JSON is also YAML.
    for split, rows in (("train", [(member, 1, unit) for member, unit in zip(sorted(lv7.SOURCES), (8, 9))]),
                        ("final_holdout", [(member, index, unit) for member, index, _, unit, _, _ in ROWS])):
        raw = ("file,row_index,side,group_id\n"
               + "".join(f"{member},{index},{split},{unit}\n" for member, index, unit in rows)).encode()
        inputs[FIXTURE_HOLDOUT if split == "final_holdout" else f"{lv7.MEMBERSHIP_DIR}/{split}.csv"] = raw
        prereg.append(f"| `{split}.csv` | `{lv7.sha(raw)}` |")
    inputs[lv7.REGISTRATION] = ("\n".join(prereg) + "\n").encode()

    script, separator, entry = (PROJECT / lv7.SCRIPT).read_text().rpartition('\nif __name__ == "__main__":\n')
    assert separator and "sys.exit(main())" in entry
    script = script.replace(production_flag, FIXTURE_SAFETY_ENV)
    bootstrap = f"""
ROOT = Path(__file__).resolve().parents[1]
HOLDOUT = {FIXTURE_HOLDOUT!r}
NO_PREFLIGHT_OPEN.add(HOLDOUT)
PROTECTED_MEMBERSHIPS.add(PurePosixPath(HOLDOUT).parts)
interpreter = lambda _: Path({str(python)!r})
owner_home = lambda: Path({str(Path.home())!r})
HOLDOUT_SHA = {lv7.sha(inputs[lv7.HOLDOUT])!r}
FREEZE_SHA = {lv7.sha(freeze)!r}
A_COUNTS, B_COUNTS, LIBRARIES = {A_TINY!r}, {B_TINY!r}, {{}}
check_scope = lambda c: None  # Synthetic scope and historical provenance.
lv5_entry = lambda raw: None
B_COMMIT = git(ROOT, "rev-parse", "HEAD^").decode().strip()
validate_metadata = lambda *args: None  # Invented estimator bytes.
installed_smoke = lambda *args: None  # Installed equivalence is separately covered by T03.
if "VerifiedSources" not in globals():
    # Match the legacy source roots even when the baseline is launched with the new flags.
    os.environ.pop("__CF_USER_TEXT_ENCODING", None)
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
    if sys.flags.no_site:
        sys.path.append(str((ROOT / ".venv/lib" /
            f"python{{sys.version_info.major}}.{{sys.version_info.minor}}/site-packages").resolve()))
fd = os.open({str(open_log)!r}, os.O_WRONLY | os.O_APPEND)
def spy(event, args):
    if event == "open" and not isinstance(args[0], int):
        path = Path(os.path.abspath(os.fsdecode(args[0])))
        if path == ROOT / HOLDOUT:
            os.write(fd, b"membership\\n")
        elif path.is_relative_to(ROOT) and path.suffix == ".pyc":
            os.write(fd, b"bytecode\\n")
sys.addaudithook(spy)

def fixture_preflight(args, resolve, *, clock):
    operations(args, resolve, clock=clock, admission=import_helpers, launch=lambda c: None)
"""
    inputs[lv7.SCRIPT] = (script + bootstrap + separator + entry.replace(
        "main()", f"main(clock=lambda: utc({lv7.iso(AT_FIRST)!r}), operate=fixture_preflight)")).encode()
    runtime = {"interpreter": str(lv7.interpreter(root)), "python": lv7.platform.python_version(),
               "os": lv7.platform.system(), "arch": lv7.platform.machine(), "packages": {},
               "import_roots": [str(root / "src"), str(root / "scripts")],
               "environment": lv7.child_environment(SimpleNamespace(root=root)),
               "worker_deadline_seconds": lv7.DEADLINE,
               "product": {"model": True, "classifier": True, "lookup": False, "secret_unset": True,
                           "content_seconds": 30, "dex_seconds": 15, "signature_seconds": 5,
                           "workers": 2, "queue": 4, "timeout_seconds": 60, "memory_mib": 1536}}
    c = tiny_repo(root, inputs=inputs, runtime=runtime, bundles=bundles, holdout=lv7.sha(inputs[lv7.HOLDOUT]))
    (root / ".venv").symlink_to(python.parent.parent, target_is_directory=True)
    return c, open_log


def worker_fixture_stage(reservation):
    return f".stage-{int(reservation.reserved['id']):04d}-{reservation.reserved_sha}"


def test_real_worker_bootstrap_scores_synthetic_membership(worker_repo):
    """T15"""
    c, open_log = worker_repo
    before = sorted(c.root.rglob("*"))
    lv7.spawn_worker(c)
    assert sorted(c.root.rglob("*")) == before and open_log.read_bytes() == b""
    with lv7.locked(c) as lock:
        day, authorization, reason = lv7.authorize(c, [], lv7.parse_cli(FIRST_RUN), AT_FIRST)
        reserved = lv7.reserve(c, [], day, authorization, reason, AT_FIRST, fault=lv7.no_fault)
        stage = c.root / lv7.CACHE_ROOT / worker_fixture_stage(reserved)
        stage.mkdir(mode=0o700)
        lv7.spawn_worker(c, reservation=reserved, lock=lock, stage=stage)
    assert lv7.parse_scores((stage / "scores_A_lightgbm.csv").read_bytes(), 4, canonical=True) == [
        2.25, 3.25, 2.25, 3.25]
    assert open_log.read_bytes() == b"membership\n"


def test_isolated_cold_preflight_ignores_startup_hooks_and_cached_sources(worker_repo, tmp_path):
    """F5"""
    c, open_log = worker_repo
    marker = tmp_path / "startup-hook-ran"
    hooks = tmp_path / "startup"
    write(hooks, "sitecustomize.py", f"from pathlib import Path\nPath({str(marker)!r}).touch()\n".encode())
    command = [str(lv7.interpreter(c.root)), "-I", "-B", "-S", lv7.SCRIPT, "--preflight-only"]
    env = {**lv7.child_environment(c), "PYTHONPATH": str(hooks)}

    def preflight():
        before = sorted(c.root.rglob("*"))
        result = subprocess.run(command, cwd=c.root, env=env, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        assert "Preflight passed." in result.stdout
        assert sorted(c.root.rglob("*")) == before
        assert not marker.exists()

    preflight()
    assert not list(c.root.rglob("__pycache__"))
    source = c.root / lv7.LV5_SCRIPT
    raw = source.read_bytes()
    times = source.stat()
    source.write_bytes(b"raise RuntimeError('unverified fixture bytecode')\n".ljust(len(raw), b" "))
    os.utime(source, ns=(times.st_atime_ns, times.st_mtime_ns))
    py_compile.compile(str(source), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
    source.write_bytes(raw)
    os.utime(source, ns=(times.st_atime_ns, times.st_mtime_ns))
    preflight()
    assert open_log.read_bytes() == b""
    refused = subprocess.run(command, cwd=c.root, env={**env, lv7.SAFETY_ENV: ""},
                             capture_output=True, text=True)
    assert refused.returncode == 1 and refused.stderr == "S3 entry inherited-authorization\n"
    assert not marker.exists()


def test_documented_isolated_cli_requires_each_flag_without_a_protected_read(worker_repo):
    """R2-01"""
    c, open_log = worker_repo
    script = c.root / lv7.SCRIPT
    protected = tuple(str(c.root / path) for path in sorted(lv7.NO_PREFLIGHT_OPEN))
    early_spy = f"""
def spy_entry(event, args):
    if event == "open" and not isinstance(args[0], int):
        path = os.path.abspath(os.fsdecode(args[0]))
        if path in {protected!r}:
            with open({str(open_log)!r}, "ab") as log:
                log.write(b"membership\\n")
sys.addaudithook(spy_entry)
"""
    script.write_text(script.read_text().replace("import os\n", "import os\n" + early_spy, 1))
    flags = ("-I", "-B", "-S")
    for omitted in flags:
        result = subprocess.run(
            [str(lv7.interpreter(c.root)), *(flag for flag in flags if flag != omitted), lv7.SCRIPT, "--preflight-only"],
            cwd=c.root, env=lv7.child_environment(c), capture_output=True, text=True, timeout=15,
        )
        assert (result.returncode, result.stdout, result.stderr) == (
            1, "", "S1 entry use-the-pinned-python-with--I--B--S\n"), omitted
        assert open_log.read_bytes() == b""
    design = (PROJECT / "docs/plans/apk_lv7_design.md").read_text()
    invocation = " ".join(lv7.evaluation_fields()["argv"]["first"][:-1]) + f' "{lv7.FIRST_REASON}"'
    assert f".venv/bin/python {invocation}" in design.replace(" \\\n  ", " ")
    assert f".venv/bin/python -I -B -S /Users/kiyo/scam-project/{lv7.SCRIPT} --_worker <pipe-fd>" in design


def test_receipt_paths_cannot_open_protected_membership(worker_repo, monkeypatch):
    """T16"""
    c, child_log = worker_repo
    membership = c.root / lv7.HOLDOUT
    parent_opens = []

    class OpenSpy(lv7.Offline):
        def check(self, event, args):
            super().check(event, args)
            if event == "open" and not isinstance(args[0], int):
                if Path(os.path.abspath(os.fsdecode(args[0]))) == membership:
                    parent_opens.append(event)

    gates = c.manifest["gates"]
    receipt = lv7.CACHE_ROOT + "/freeze_evidence/india.xml"
    evidence = b"Synthetic proof log\n"
    write(c.root, receipt, evidence)
    c.manifest["files"][receipt] = {"sha256": lv7.sha(evidence), "bytes": len(evidence), "role": "review",
                                    "git_status": "ignored", "required": True}
    gates["frontend_applicable"] = False
    for kind in ("backend", "goldens"):
        gates[kind] = {head: {"path": receipt, "sha256": lv7.sha(evidence), "exit_code": 0,
                            "environment": {"text_head": head, "offline": True}, "count": 69,
                            "tested_commit": c.product, "message_link_count": 69, "message_link_differences": 0,
                            "network_attempts": 0, "approved_apk_differences": []}
                       for head in ("baseline", "default")}
    # Keep the actual admission/publication entry points and both receipt verifiers.
    for helper in ("check_inventory", "check_runtime", "lv5_freeze", "source_pins", "model_specs",
                   "import_helpers", "admit_time_cache"):
        monkeypatch.setattr(lv7, helper, lambda *a, **kw: None)

    def operate(argv, **kwargs):
        return lv7.operations(lv7.parse_cli(argv), lambda _: c, clock=lambda: AT_FIRST,
                              log=lambda _: None, **kwargs)

    gate = gates["backend"]["baseline"]
    good_gate = gate.copy()
    protected_sha = c.manifest["files"][lv7.HOLDOUT]["sha256"]
    c.manifest["files"][lv7.HOLDOUT]["role"] = "review"
    gate.update(path=lv7.HOLDOUT, sha256=protected_sha)
    gates["india"] = {
        "path": receipt, "sha256": lv7.sha(evidence), "count": 1, "exit_code": 0,
        "product_commit": c.product, "versions": c.manifest["runtime"]["packages"],
        "settings": lv7.INDIA_ISOLATION,
        "modules": {lv7.HOLDOUT: protected_sha, **dict.fromkeys(getattr(
            lv7, "INDIA_MODULES", (lv7.INDIA_TEST, lv7.INDIA_SOURCE, "tests/conftest.py")), "a" * 64)},
    }
    with lv7.audited(OpenSpy()):
        with pytest.raises(lv7.Refusal, match="unapproved-receipt-path"):
            with monkeypatch.context() as patch:
                patch.setattr(lv7, "evidence_gate", lambda c: (INDIA, protected_sha))
                operate(["--preflight-only"], launch=lambda c: None)
        with pytest.raises(lv7.Refusal, match="receipt-metadata"):
            operate(["--publish-only", "--attempt", "1"])
        with pytest.raises(lv7.Refusal, match="protected-membership"):
            lv7.read_file(membership)
        gate.update(good_gate)
        with monkeypatch.context() as patch:
            patch.setattr(lv7, "evidence_gate", lambda c: (INDIA, protected_sha))
            operate(["--preflight-only"])  # A real smoke child runs with its own audit spy.
    assert parent_opens == [] and child_log.read_bytes() == b""


def test_pending_reservation_authorizes_only_one_real_worker(worker_repo):
    """T17"""
    c, open_log = worker_repo
    with lv7.locked(c) as lock:
        day, authorization, reason = lv7.authorize(c, [], lv7.parse_cli(FIRST_RUN), AT_FIRST)
        reserved = lv7.reserve(c, [], day, authorization, reason, AT_FIRST, fault=lv7.no_fault)
        stage = c.root / lv7.CACHE_ROOT / worker_fixture_stage(reserved)
        stage.mkdir(mode=0o700)
        lv7.spawn_worker(c, reservation=reserved, lock=lock, stage=stage)
        assert open_log.read_bytes() == b"membership\n"
        for artifact in stage.iterdir():  # Simulate loss of staged output while the reservation is pending.
            artifact.unlink()
        assert lv7.read_state(c)[0].result is None
        with pytest.raises(lv7.Refusal, match="worker-failed"):
            lv7.spawn_worker(c, reservation=reserved, lock=lock, stage=stage)
        assert list(stage.iterdir()) == []
    assert open_log.read_bytes() == b"membership\n"


def test_every_spent_record_blocks_attempt_after_rollback(repo):
    """T18"""
    c = repo

    ledger = c.root / lv7.LEDGER
    original = ledger.read_bytes()
    result = run_state_child(c, """
def crash(boundary):
    if boundary == "before-protected-worker":
        os._exit(72)

ns["run"](c, fault=crash)
""")
    assert result.returncode == 72, result.stderr
    projected = ledger.read_bytes()
    receipt = c.state / "attempt_0001.json"
    reserved = receipt.read_bytes()
    ledger.write_bytes(original)
    receipt.unlink()
    assert not (c.state / "result_0001.json").exists() and not (c.root / lv7.run_path(1)).exists()
    with pytest.raises(lv7.Refusal, match="missing-history.*owner"):
        run(c)

    name = "apk-lv7-attempt-0001"
    ref = f"refs/tags/{name}"
    tag_object = git(c.root, "rev-parse", ref)
    assert git(c.root, "cat-file", "-t", ref) == "tag"
    assert git(c.root, "rev-parse", ref + "^{}") == c.commit
    assert git(c.root, "cat-file", "tag", ref).endswith(f"\n\nattempt-id 1\nholdout-sha256 {c.holdout}")
    home = Path.home() / ".scam-shield" / "lv7" / c.holdout
    record = home / "attempt_0001.spent"
    record_bytes = record.read_bytes()
    assert record.stat().st_mode & 0o777 == 0o600 and home.stat().st_mode & 0o777 == 0o700
    assert lv7.strict_json(record_bytes) == {"schema_version": 1, "attempt_id": 1, "holdout_sha256": c.holdout,
                                            "candidate_commit": c.commit}

    git(c.root, "update-ref", "-d", ref)
    record.unlink()
    assert lv7.read_state(c) == []  # No record is left in this isolated fixture.
    cases = ((lambda: ledger.write_bytes(projected), lambda: ledger.write_bytes(original)),
             (lambda: write(c.state, receipt.name, reserved, 0o600), receipt.unlink),
             (lambda: git(c.root, "update-ref", ref, tag_object), lambda: git(c.root, "update-ref", "-d", ref)),
             (lambda: write(home, record.name, record_bytes, 0o600), record.unlink))
    for restore_one, remove_one in cases:
        restore_one()
        with pytest.raises(lv7.Refusal, match="missing-history.*owner"):
            run(c)
        remove_one()


def run_state_child(c, body):
    bootstrap = """
import os, runpy, sys
from pathlib import Path
ns = runpy.run_path(sys.argv[1])
lv7 = ns["lv7"]
lv7.A_COUNTS, lv7.B_COUNTS = ns["A_TINY"], ns["B_TINY"]
lv7.owner_home = Path.home
c = ns["resolve_fixture"](Path(sys.argv[2]))
"""
    return subprocess.run([sys.executable, "-B", "-c", bootstrap + body, str(Path(__file__).resolve()),
                           str(c.root)], capture_output=True, text=True, timeout=45)


def test_receipt_is_readable_after_abrupt_atomic_publication(repo):
    """F6"""
    c = repo
    result = run_state_child(c, """
destination = c.state / "attempt_0001.json"
def interrupt_after(operation):
    def wrapped(source, target, *args, **kwargs):
        operation(source, target, *args, **kwargs)
        if Path(target) == destination:
            os._exit(73)
    return wrapped

os.link = interrupt_after(os.link)
lv7.exclusive_rename = interrupt_after(lv7.exclusive_rename)
ns["run"](c)
""")
    assert result.returncode == 73, result.stderr
    receipt = c.state / "attempt_0001.json"
    assert (c.root / lv7.LEDGER).read_bytes() == lv7.SCAFFOLD
    run(c, ["--close-reserved", "--attempt", "1", "--reason", "Interrupted fixture publication"])
    assert lv7.read_state(c)[0].result["status"] == "failed"
    assert receipt.stat().st_nlink == 1 and not list(c.state.glob(".attempt_0001.json.*"))
    raw = receipt.read_bytes()
    with pytest.raises(FileExistsError):
        lv7.atomic_file(receipt, b"An existing receipt must stay immutable.\n")
    assert receipt.read_bytes() == raw


def test_publish_recovers_exact_byte_prefix_cut_inside_table_row(repo):
    """F7"""
    c = repo
    run(c)
    row, manifest, a, b, specs, india = report_fixture(c)
    block = lv7.report_block(c, row, manifest, a, b, specs, india, lv5)
    render = lambda *args: block
    full = lv7.REPORT_HEADER.encode() + block.encode()
    row_start = full.index(b"| A_lightgbm | 0 | 1 | undefined |")
    row_end = full.index(b"\n", row_start)
    cut = full.index("—".encode(), row_start, row_end) + 1
    with pytest.raises(UnicodeDecodeError):
        full[:cut].decode()
    report = write(c.root, lv7.REPORT, full[:cut])
    publish_fixture(c, 1, renderer=render)
    assert report.read_bytes() == full
    report.write_bytes(full[:cut] + b"altered")
    with pytest.raises(lv7.Refusal, match="interrupted-block-mismatch"):
        publish_fixture(c, 1, renderer=render)
    assert report.read_bytes() == full[:cut] + b"altered"


@pytest.mark.parametrize("tail", [b"", b"## Lv7c error analysis\n\nPreserve these bytes.\n"])
def test_publish_recovers_byte_prefix_cut_inside_opening_marker(repo, tail):
    """R2-05"""
    run(repo)
    row, manifest, a, b, specs, india = report_fixture(repo)
    block = lv7.report_block(repo, row, manifest, a, b, specs, india, lv5)
    render = lambda *args: block
    header, encoded = lv7.REPORT_HEADER.encode(), block.encode()
    path = repo.root / lv7.REPORT
    for cut in range(1, encoded.index(b"\n") + 1):
        path.write_bytes(header + encoded[:cut] + tail)
        publish_fixture(repo, 1, renderer=render)
        assert path.read_bytes() == header + encoded + tail
    bad_prefix = header + b"<!-- lv7-attempt X" + tail
    path.write_bytes(bad_prefix)
    with pytest.raises(lv7.Refusal, match="interrupted-block-mismatch"):
        publish_fixture(repo, 1, renderer=render)
    assert path.read_bytes() == bad_prefix
    bad_line = header + b"<!-- lv7-attemX\n" + tail
    path.write_bytes(bad_line)
    with pytest.raises(lv7.Refusal, match="report-marker-integrity"):
        publish_fixture(repo, 1, renderer=render)
    assert path.read_bytes() == bad_line


@pytest.fixture
def proof_repo(tmp_path):
    india_modules = getattr(lv7, "INDIA_MODULES", (lv7.INDIA_TEST, lv7.INDIA_SOURCE, "tests/conftest.py"))
    wiring_modules = getattr(lv7, "WIRING_MODULES", (lv7.WIRING_TEST, "src/shield/apps/permission_model.py",
                                                      "src/shield/apps/worker.py"))
    api_modules = getattr(lv7, "UPLOAD_MODULES", ("src/shield/api/main.py",))
    inputs = {path: b"# Synthetic proof source\n" for path in {*india_modules, *wiring_modules, *api_modules}}
    inputs[lv7.INDIA_SOURCE] = (
        b"CASES = (Case(t1, build, 'exactly', 'cant_judge', 'cant_judge', (), '', ''),)\n")
    settings = getattr(lv7, "PRODUCT_SETTINGS", {"lookup": False})
    c = tiny_repo(tmp_path / "proof-repo", inputs=inputs, runtime={"packages": {}, "product": settings})
    for path in inputs:
        c.manifest["files"][path]["role"] = "fixture" if path.startswith("tests/") else "runtime"

    india, india_count = proof_cases_xml({"test_apk_india_suite": {"test_india_fixture[T1]"}})
    projection = dict(id="T1", pinned="cant_judge", current="cant_judge", actual="cant_judge",
                      comparator="exactly", target="cant_judge", status="pass", policy_match=True,
                      expected_categories=[], actual_categories=[], evidence_ids=[], evidence=[], coverage=[])
    proof_property(india.find("testcase"), "lv7_india_case", projection)
    wiring, wiring_count = proof_cases_xml({"test_apk_lv5b": lv7.WIRING_CASES})
    api, api_count = proof_cases_xml(UPLOAD_PROOF_IDS)

    def record(name, xml, count, modules, settings):
        proof_run_xml(xml)
        hashes = {path: lv7.sha(inputs[path]) for path in modules}
        proof_property(xml, f"lv7_{name}_sources", {"product_commit": c.product, "modules": hashes})
        path = f"{lv7.CACHE_ROOT}/freeze_evidence/{name}.xml"
        raw = ElementTree.tostring(xml)
        write(c.root, path, raw)
        c.manifest["files"][path] = {"sha256": lv7.sha(raw), "bytes": len(raw), "role": "review",
                                    "git_status": "ignored", "required": True}
        c.manifest["gates"][name] = {"path": path, "sha256": lv7.sha(raw), "count": count, "exit_code": 0,
                                     "product_commit": c.product, "versions": {}, "settings": settings,
                                     "modules": hashes}

    record("india", india, india_count, india_modules, lv7.INDIA_ISOLATION)
    record("wiring", wiring, wiring_count, wiring_modules, settings)
    proof_property(api, "lv7_deployment_settings", settings)
    record("upload_api", api, api_count, api_modules, settings)
    return c, projection, record, api_modules


def test_upload_api_proof_requires_its_own_test_ids_and_modules(proof_repo):
    """F8"""
    c, projection, record, api_modules = proof_repo
    gate = c.manifest["gates"]["upload_api"].copy()
    path = c.root / gate["path"]
    valid_xml = path.read_bytes()
    valid_file = c.manifest["files"][gate["path"]].copy()
    wiring, wiring_count = proof_cases_xml({"test_apk_lv5b": lv7.WIRING_CASES})
    record("upload_api", wiring, wiring_count, api_modules, c.manifest["runtime"]["product"])
    with pytest.raises(lv7.Refusal, match="missing-upload-api-routes"):
        lv7.evidence_gate(c)
    path.write_bytes(valid_xml)
    c.manifest["files"][gate["path"]] = valid_file
    c.manifest["gates"]["upload_api"] = gate
    assert lv7.evidence_gate(c)[0] == {"schema_version": 1, "cases": {"T1": projection}}
    del c.manifest["gates"]["upload_api"]["modules"]["tests/test_apk_lv4b.py"]
    with pytest.raises(lv7.Refusal, match="receipt-metadata"):
        lv7.evidence_gate(c)


@pytest.mark.parametrize(("route", "helper"), [
    ("india", "tests/dex_helpers.py"), ("india", "tests/test_apk_l1a.py"),
    ("india", "tests/test_gambling_content.py"), ("wiring", "tests/test_apk_lv5a.py"),
    ("india", "tests/fixtures_apk_lv6a.py"), ("wiring", "docs/reference/owner_bank_upi_packages.csv"),
    ("upload_api", "docs/reference/apk_brand_aliases.json"),
    *((route, lv7.SCHEDULE_PATH) for route in lv7.PROOF_MODULES),
])
def test_proof_refuses_changed_fixture_helper_with_passing_cases_and_listed_hashes(proof_repo, route, helper):
    """R2-03"""
    c, _, _, _ = proof_repo
    assert lv7.evidence_gate(c)[0]["cases"]
    changed = b"# Changed synthetic fixture builder\n"
    write(c.root, helper, changed)
    if helper in c.manifest["gates"][route]["modules"]:
        c.manifest["files"][helper].update(sha256=lv7.sha(changed), bytes=len(changed))
    with pytest.raises(lv7.Refusal, match="proof-source-mismatch"):
        lv7.evidence_gate(c)


def test_apk_assessment_is_pinned_by_all_proof_routes():
    source = "src/shield/apps/apk_assessment.py"
    assert source in lv7.APK_PROOF_MODULES
    for route in ("india", "wiring", "upload_api"):
        assert lv7.PROOF_MODULES[route].count(source) == 1
    for route in ("india", "wiring"):
        assert "tests/test_apk_lv4c.py" in lv7.PROOF_MODULES[route]


@pytest.mark.parametrize("route", ("india", "wiring", "upload_api"))
def test_proof_refuses_changed_apk_assessment(proof_repo, route):
    c, _, _, _ = proof_repo
    source = "src/shield/apps/apk_assessment.py"
    paths = lv7.PROOF_MODULES[route]
    settings = lv7.INDIA_ISOLATION if route == "india" else c.manifest["runtime"]["product"]
    _, receipt = lv7.evidence_receipt(c, route, paths, settings)
    assert source in receipt["modules"]

    changed = b"# Changed synthetic APK assessment\n"
    write(c.root, source, changed)
    c.manifest["files"][source].update(sha256=lv7.sha(changed), bytes=len(changed))
    with pytest.raises(lv7.Refusal, match="proof-source-mismatch"):
        lv7.evidence_receipt(c, route, paths, settings)


def test_override_only_api_receipt_requires_separate_shipped_deployment_check(proof_repo):
    """R2-04"""
    c, _, _, _ = proof_repo
    assert lv7.evidence_gate(c)[0]["cases"]
    gate = c.manifest["gates"]["upload_api"]
    path = c.root / gate["path"]
    suite = ElementTree.fromstring(path.read_bytes())
    case = suite.find("./testcase[@name='test_uvicorn_socket_close_cancels_running_job']")
    if not hasattr(lv7, "expected_route_settings"):
        proof_property(case, "lv7_route_settings", {"pools": [{"job": "fault", "settings": {
            "workers": 1, "queue": 4, "timeout_seconds": 10, "memory_mib": 128},
            "overrides": {"workers": 1, "timeout_seconds": 10, "memory_mib": 128}}]})
    observed = suite.find("./testcase[@name='test_uvicorn_socket_close_cancels_running_job']"
                          "/properties/property[@name='lv7_route_settings']")
    assert lv7.strict_json((observed.get("value") + "\n").encode())["pools"][0]["overrides"] == {
        "workers": 1, "timeout_seconds": 10, "memory_mib": 128}
    def update_receipt():
        raw = ElementTree.tostring(suite)
        path.write_bytes(raw)
        gate["sha256"] = lv7.sha(raw)
        c.manifest["files"][gate["path"]].update(sha256=lv7.sha(raw), bytes=len(raw))

    props = suite.find("./properties")
    props.remove(props.find("./property[@name='lv7_deployment_settings']"))
    update_receipt()
    with pytest.raises(lv7.Refusal, match="missing-separate-deployment-settings-check"):
        lv7.evidence_gate(c)
    proof_property(suite, "lv7_deployment_settings", dict(gate["settings"], workers=1))
    update_receipt()
    with pytest.raises(lv7.Refusal, match="deployment-settings-mismatch"):
        lv7.evidence_gate(c)


def test_india_collector_refuses_stray_suffixed_model(tmp_path):
    """F8"""
    write(tmp_path, "lv7_model_probe.py", b"""
import pytest

@pytest.fixture(autouse=True)
def stray_bundle(isolated_apk_model):
    from shield import config
    config.APK_MODEL_BASE.with_suffix(".skops").write_bytes(b'Synthetic stray suffix')
""")
    result, _ = india_suite(tmp_path, target=lv7.INDIA_TEST + "::test_india_fixture[L1]", plugin="lv7_model_probe")
    assert result.returncode == 1 and b"India model bundle must be absent" in result.stdout


def test_family_macro_report_includes_training_prior():
    """F9"""
    rows = [("fixture", i, int(i < 22), 1 if i < 22 else i, 4, 1) for i in range(24)]
    table = lv7.Tables(rows, {stem: [float(i % 3) for i in range(24)] for stem in lv7.A_STEMS},
                      {"rows": 24, "malware": 22, "benign": 2, "malware_families": 1})
    specs = {stem: {"thresholds": lv7.A_CUTOFFS[stem]} for stem in lv7.A_STEMS}
    sections = lv7.report_side("A", table, specs, 0.25, lv5)
    pooled = sections[:sections.index("### A · Novel")]
    macro = next(table for table in pooled if table.startswith("| Model | Contributing families"))
    row = next((line for line in macro.splitlines() if line.startswith("| A_training_prior |")), "")
    assert row, macro
    cells = row.strip("| ").split(" | ")
    assert cells[:4] == ["A_training_prior", "1", "1", "0.916667"]
    assert [cell.split(" ", 1)[0] for cell in cells[4:8]] == ["0.500000", "0.916667", "0.000000", "0.000000"]
