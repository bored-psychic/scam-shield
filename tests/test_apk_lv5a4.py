"""Lv5a-4 dev-test scorer checks (design 12.1 S1-S5, OD15, 10.6) on synthetic data only.

No test reads real KronoDroid data, a real dev-test, the final holdout or data/real/, and none needs
SHIELD_APK_DATA_ROOT. Every run happens in tmp_path on synthetic bundles, a temporary git repository, a synthetic
ledger, cache and report. LV5A4_SCRIPT points the tests at another copy of the scorer (the broken-scorer proofs).
"""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

import apk_lv5_train as trainer
import apk_models as models
import apk_splits as splits
from shield.apps import features_v2 as recipe, permission_model as pm

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(os.environ.get("LV5A4_SCRIPT", ROOT / "scripts/apk_lv5_score_devtest.py"))
ROWS, DRAWS = 500, 20


def quiet(*args, **kwargs):
    return None


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


script = _load(SCRIPT, "apk_lv5_score_devtest")
helpers = _load(ROOT / "tests/test_apk_lv5a2.py", "lv5a2_helpers")

# --- no real file is touched: an audit hook records every open while a test runs --------------------------------
_WATCH = []
_OPENED = []
_FORBIDDEN_NAMES = {"final_holdout.csv", "dev_test.csv", "time_dev_test.csv", "families.csv"}


def _on_event(event, args):
    if _WATCH and event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
        _OPENED.append(os.path.realpath(os.fsdecode(args[0])))


sys.addaudithook(_on_event)


def _is_real_file(path):
    if "pytest-of-" in path or "/scratchpad/" in path:
        return False
    return (path.startswith(os.path.realpath(ROOT / "data") + os.sep) or "/data/real/" in path
            or Path(path).name in _FORBIDDEN_NAMES or "apk_kronodroid" in path)


@pytest.fixture(autouse=True)
def _no_real_data(monkeypatch):
    assert splits.DATA_ROOT_ENV not in os.environ, "Lv5a-4 tests never run with the data root set"
    monkeypatch.delenv(models.HOLDOUT_ENV, raising=False)
    del _OPENED[:]
    _WATCH.append(1)
    yield
    _WATCH.clear()
    assert not [p for p in _OPENED if _is_real_file(p)], "a test opened a real data file"


# --- one synthetic template: bundles from the trainer's synthetic path + a temp git repo ---------------------------

@pytest.fixture(scope="module")
def template(tmp_path_factory):
    out = tmp_path_factory.mktemp("lv5a4_template")
    script.build_synthetic_env(out, ROWS, quiet)
    return out


@pytest.fixture
def env(template, tmp_path):
    target = tmp_path / "env"
    shutil.copytree(template, target, symlinks=True)
    repo = target / "repo"
    return SimpleNamespace(root=target, repo=repo, models=target / "models", ledger=repo / script.LEDGER_PATH,
                           cache=repo / script.CACHE_PATH, report=repo / script.REPORT_PATH)


def go(env, inputs=None, **kwargs):
    return script.score_devtest(inputs or script.SyntheticInputs(ROWS), repo=env.repo, bundle_dir=env.models,
                                ledger_path=env.ledger, cache_root=env.cache, report_path=env.report, draws=DRAWS,
                                log=quiet, **kwargs)


def commit(env, message="owner commit"):
    script._commit(env.repo, message)


def git(env, *args):
    config = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    return subprocess.run(["git", *config, *args], cwd=env.repo, capture_output=True, text=True, check=True).stdout


def _freeze_text(env):
    return (env.repo / script.FREEZE_PATH).read_text()


def _nothing_written(env):
    return not env.ledger.exists() and not env.cache.exists()


# --- S1 ------------------------------------------------------------------------------------------------------------

def test_s1_refuses_when_the_freeze_record_is_not_committed(env):
    git(env, "rm", "-q", script.FREEZE_PATH)
    git(env, "commit", "-q", "-m", "remove the freeze record")
    (env.repo / script.FREEZE_PATH).write_text("untracked copy\n")        # present on disk, absent at HEAD
    with pytest.raises(script.ScorerRefusal, match="not committed at HEAD"):
        go(env)
    assert _nothing_written(env)


def test_s1_refuses_a_dirty_tracked_tree(env):
    env.report.write_text(env.report.read_text() + "\nedited\n")
    with pytest.raises(script.ScorerRefusal, match="not clean"):
        go(env)
    assert _nothing_written(env)


def test_s1_refuses_a_freeze_record_that_lists_other_hashes(env):
    text = _freeze_text(env)
    listed = script.parse_freeze(text, real=False)["bundles"]["A_lightgbm"]["model_sha256"]
    (env.repo / script.FREEZE_PATH).write_text(text.replace(listed, "0" * 64))
    commit(env, "freeze record with another hash")
    with pytest.raises(script.ScorerRefusal, match="swapped bundle"):
        go(env)
    assert _nothing_written(env)


def test_s1_refuses_a_swapped_bundle_and_a_changed_meta_file(env):
    model = env.models / "A_lightgbm.lgbm.txt"
    original = model.read_bytes()
    model.write_bytes(original + b"\n")
    with pytest.raises(script.ScorerRefusal, match="swapped bundle"):
        go(env)
    model.write_bytes(original)
    meta = env.models / "B_hgb.meta.json"
    meta.write_text(meta.read_text() + " ")
    with pytest.raises(script.ScorerRefusal, match="B_hgb.meta.json differs"):
        go(env)
    assert _nothing_written(env)


def test_s1_refuses_metadata_that_disagrees_with_the_protocol(env):
    meta_path = env.models / "A_lr.meta.json"
    meta = json.loads(meta_path.read_text())
    meta["protocol"] = "B"
    raw = (json.dumps(meta, indent=1, sort_keys=True) + "\n").encode()
    meta_path.write_bytes(raw)
    text = _freeze_text(env)
    old = script.parse_freeze(text, real=False)["bundles"]["A_lr"]["meta_sha256"]
    (env.repo / script.FREEZE_PATH).write_text(text.replace(old, script.sha(raw)))
    commit(env, "freeze record for a relabelled meta file")
    with pytest.raises(script.ScorerRefusal, match="metadata disagrees"):
        go(env)


def test_s1_scores_with_exactly_the_bytes_the_freeze_record_lists(env, monkeypatch):
    listed = script.parse_freeze(_freeze_text(env), real=False)["bundles"]
    seen = {}
    original = script.load_estimator

    def spy(bundle):
        seen[bundle["stem"]] = (script.sha(bundle["raw"]),)
        return original(bundle)

    monkeypatch.setattr(script, "load_estimator", spy)
    go(env)
    assert set(seen) == set(script.STEMS)
    assert all(seen[stem][0] == listed[stem]["model_sha256"] for stem in script.STEMS)


def test_s1_a_real_run_refuses_a_synthetic_freeze_record_and_back(env):
    text = _freeze_text(env)
    with pytest.raises(script.ScorerRefusal, match="SYNTHETIC"):
        script.parse_freeze(text, real=True)
    with pytest.raises(script.ScorerRefusal, match="never accepts a real freeze record"):
        script.parse_freeze(text.replace("SYNTHETIC RUN: not a freeze record", "REAL"), real=False)
    with pytest.raises(script.ScorerRefusal, match="exactly the ten locked bundles"):
        script.parse_freeze(text.replace("| A_lr |", "| A_xx |", 1), real=False)


def test_the_committed_real_freeze_record_parses_and_lists_ten_bundles():
    text = subprocess.run(["git", "show", "HEAD:reports/apk_lv5_freeze.md"], cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout
    freeze = script.parse_freeze(text, real=True)
    assert set(freeze["bundles"]) == set(script.STEMS) and freeze["designated"] in models.MODEL_TYPES
    assert freeze["bundles"]["A_lightgbm"]["app_eligible"] is True
    assert freeze["bundles"]["A_lr"]["model_sha256"] == "7176d1f69d4c552174e36ef13a414252a946618c62a45eb43b593e08b5e0bd67"
    assert freeze["provenance"]["recipe"]["hash"] == recipe.RECIPE_HASH


def test_k2_refuses_while_the_final_holdout_variable_is_set(env, monkeypatch):
    for value in ("0", "1", ""):
        monkeypatch.setenv(models.HOLDOUT_ENV, value)
        with pytest.raises(models.HarnessError, match="K2"):
            go(env)
    assert _nothing_written(env)


# --- S2 ------------------------------------------------------------------------------------------------------------

def test_s2_a_second_run_needs_again_and_gets_its_own_line(env):
    go(env)
    commit(env, "owner commits the first run")
    first = env.ledger.read_text()
    with pytest.raises(script.ScorerRefusal, match="already scored"):
        go(env)
    assert env.ledger.read_text() == first                              # refused before anything was reserved
    for blank in ("", "   "):
        with pytest.raises(script.ScorerRefusal, match="written reason"):
            go(env, again=blank)
    go(env, again="the first cache was lost in a disk failure")
    entries = script.read_ledger(env.ledger)
    assert [e["id"] for e in entries] == ["1", "2"] and [e["kind"] for e in entries] == ["first", "again"]
    assert entries[1]["of"] == "1" and entries[1]["reason"] == "the first cache was lost in a disk failure"
    assert env.ledger.read_text().startswith(first.rsplit("\n| 1 |", 1)[0])
    assert [l for l in env.ledger.read_text().splitlines() if l.startswith("| 1 |")] == [l for l in first.splitlines() if l.startswith("| 1 |")]
    assert (env.cache / "run_0001").is_dir() and (env.cache / "run_0002").is_dir()


def test_s2_again_without_an_earlier_run_is_refused(env):
    with pytest.raises(script.ScorerRefusal, match="no earlier ledger line"):
        go(env, again="why")
    assert _nothing_written(env)


def test_s2_an_incomplete_reservation_still_counts_as_a_run(env, monkeypatch):
    calls = []
    original = trainer.locked_scores
    monkeypatch.setattr(trainer, "locked_scores", lambda *a: calls.append(1) or (original(*a) if len(calls) < 3 else 1 / 0))
    with pytest.raises(ZeroDivisionError):
        go(env)
    monkeypatch.setattr(trainer, "locked_scores", original)
    entries = script.read_ledger(env.ledger)
    assert [e["status"] for e in entries] == ["reserved"] and not env.cache.exists()      # reserved first, then scored
    commit(env, "owner commits the reserved line")
    with pytest.raises(script.ScorerRefusal, match="already scored"):
        go(env)
    go(env, again="the first run stopped after two models")
    assert [e["status"] for e in script.read_ledger(env.ledger)] == ["reserved", "complete"]


# --- S3 ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("protocol,split", [("A", "time_dev_test"), ("B", "dev_test"), ("A", "final_holdout"),
                                            ("B", "final_holdout"), ("A", "validation"), ("B", "time_validation"),
                                            ("A", "train"), ("B", "dev_test ")])
def test_s3_refuses_every_other_pairing(protocol, split):
    with pytest.raises(script.ScorerRefusal):
        script.check_pairing(protocol, split)


def test_s3_allows_only_each_protocols_own_dev_test():
    script.check_pairing("A", "dev_test")
    script.check_pairing("B", "time_dev_test")
    assert script.DEVTEST_SPLIT == {"A": "dev_test", "B": "time_dev_test"}


def test_s3_a_run_requests_only_its_own_splits_and_never_the_final_holdout(env):
    inputs = script.SyntheticInputs(ROWS)
    go(env, inputs)
    assert inputs.requested == ["dev_test", "train", "time_dev_test", "time_train"]
    assert "final_holdout" not in inputs.requested
    for refused in ("final_holdout", "validation", "time_validation", "train"):
        with pytest.raises(script.ScorerRefusal):
            inputs.devtest(refused)
    assert len(inputs.requested) == 4


def test_s3_the_real_route_loads_only_the_dev_test_and_train_memberships(tmp_path, monkeypatch):
    """Spy at the file level (the guard's record of every data file opened): the K1 guard identifies its own
    caller by code object, so the split loader itself cannot be wrapped."""
    repo, checkout = helpers.synthetic_layout(tmp_path)
    helpers._use(monkeypatch, repo, checkout)
    inputs = script.RealInputs(checkout)
    with inputs:
        inputs.devtest("dev_test")
        inputs.devtest("time_dev_test")
        inputs.train("A")
        inputs.train("B")
        for refused in ("final_holdout", "validation", "time_validation", "families"):
            with pytest.raises(script.ScorerRefusal):
                inputs.devtest(refused)
        opened = dict(inputs.guard.opened)
    assert inputs.requested == ["dev_test", "time_dev_test", "train", "time_train"]
    prefix = "$" + splits.DATA_ROOT_ENV + "/" + splits.BENCHMARK_DIR + "/"
    memberships = {path[len(prefix):]: role for path, role in opened.items() if path.startswith(prefix)}
    assert set(memberships) == {"dev_test.csv", "time_dev_test.csv", "train.csv", "time_train.csv", "final_holdout.csv"}
    assert memberships["final_holdout.csv"].startswith("K1 guard read")        # the time loader's digest and key check only
    assert memberships["dev_test.csv"].startswith("dev-test membership") and memberships["train.csv"] == "membership"
    assert not any("families" in path or "validation" in path for path in opened)


def test_s3_the_guard_refuses_everything_else(tmp_path, monkeypatch):
    repo, checkout = helpers.synthetic_layout(tmp_path)
    helpers._use(monkeypatch, repo, checkout)
    with script.devtest_guard(checkout):
        for name in ("families.csv", "final_holdout.csv"):
            with pytest.raises(models.ForbiddenRead):
                open(checkout / splits.BENCHMARK_DIR / name, "rb")
        with pytest.raises(models.ForbiddenRead):
            open(checkout / "data/real/label_me.csv", "rb")
        with pytest.raises(models.ForbiddenRead):
            open(checkout / splits.BENCHMARK_DIR / "dev_test.csv", "wb")
        open(checkout / splits.BENCHMARK_DIR / "dev_test.csv", "rb").close()


# --- S4, S5 --------------------------------------------------------------------------------------------------------

def test_s4_a_failed_ledger_completion_leaves_an_incomplete_cache_the_report_refuses(env, monkeypatch):
    def broken(*args, **kwargs):
        raise OSError("disk full while completing the ledger line")

    monkeypatch.setattr(script, "complete", broken)
    with pytest.raises(OSError):
        go(env)
    entry = script.read_ledger(env.ledger)[0]
    cache_dir = env.cache / "run_0001"
    assert entry["status"] == "reserved" and (cache_dir / "INCOMPLETE").exists()
    with pytest.raises(script.ScorerRefusal, match="S4"):
        script.build_report(cache_dir, entry, DRAWS)
    (cache_dir / "INCOMPLETE").unlink()                                     # even without the marker: the line says reserved
    with pytest.raises(script.ScorerRefusal, match="S4"):
        script.build_report(cache_dir, entry, DRAWS)
    assert script.HALF_MARKER not in env.report.read_text()                # no dev-test half was written


def test_s4_the_line_is_reserved_before_the_first_model_is_scored(env, monkeypatch):
    status = []
    original = trainer.locked_scores

    def spy(*args):
        status.append([e["status"] for e in script.read_ledger(env.ledger)])
        return original(*args)

    monkeypatch.setattr(trainer, "locked_scores", spy)
    go(env)
    assert status and all(s == ["reserved"] for s in status) and len(status) == 10


def test_s5_a_changed_cache_refuses_to_compute(env):
    done = go(env)
    entry, cache_dir = done["entry"], done["cache_dir"]
    script.build_report(cache_dir, entry, DRAWS)                            # the untouched cache computes
    target = cache_dir / "scores_A_lr.csv"
    original = target.read_text()
    lines = original.splitlines()
    lines[2] = repr(float(lines[2]) + 1e-9)
    target.write_text("\n".join(lines) + "\n")
    with pytest.raises(script.ScorerRefusal, match="S5"):
        script.build_report(cache_dir, entry, DRAWS)
    target.write_text(original)
    script.build_report(cache_dir, entry, DRAWS)
    wrong = dict(entry, cache_sha256="0" * 64)
    with pytest.raises(script.ScorerRefusal, match="S5"):
        script.build_report(cache_dir, wrong, DRAWS)
    (cache_dir / "scores_B_lr.csv").unlink()
    with pytest.raises(script.ScorerRefusal, match="S5"):
        script.build_report(cache_dir, entry, DRAWS)


def test_s5_a_ledger_that_names_other_bundles_or_thresholds_is_refused(env):
    done = go(env)
    entry, cache_dir = done["entry"], done["cache_dir"]
    with pytest.raises(script.ScorerRefusal, match="bundle digests differ"):
        script.build_report(cache_dir, dict(entry, bundles=entry["bundles"].replace("A_lr:", "A_lr:0", 1)), DRAWS)
    with pytest.raises(script.ScorerRefusal, match="thresholds differ"):
        script.build_report(cache_dir, dict(entry, thresholds=entry["thresholds"].replace("A_lr=", "A_lr=9", 1)), DRAWS)


# --- one run, once ---------------------------------------------------------------------------------------------------

def test_a_run_scores_each_bundle_once_writes_one_line_and_keeps_the_validation_half(env, monkeypatch):
    original_report = env.report.read_text()
    scored, loaded = [], []
    original_scores, original_load = trainer.locked_scores, script.load_estimator
    monkeypatch.setattr(trainer, "locked_scores", lambda name, *a: scored.append(name) or original_scores(name, *a))
    monkeypatch.setattr(script, "load_estimator", lambda b: loaded.append(b["stem"]) or original_load(b))
    inputs = script.SyntheticInputs(ROWS)
    done = go(env, inputs)
    assert sorted(loaded) == sorted(script.STEMS) and len(scored) == 10
    assert sorted(scored) == sorted(name for stem in script.STEMS for name in [stem.split("_", 1)[1]])
    entries = script.read_ledger(env.ledger)
    assert len(entries) == 1 and entries[0]["status"] == "complete" and entries[0]["kind"] == "first"
    assert entries[0]["cache_sha256"] == script.cache_digest(done["cache_dir"])
    assert entries[0]["reason"] == script.FIRST_REASON and len(entries[0]["bundles"].split("; ")) == 10
    new = env.report.read_text()
    assert new.startswith(original_report) and script.HALF_MARKER in new
    assert "dev-test half (Lv5a-4)" in new and "Acceptance (OD15" in new
    for banned in ("fam0", "fam12", "real_malware_v1", "real_legitimate_v1"):
        assert banned not in new.split(script.HALF_MARKER, 1)[1]       # names of families and files never appear (P:20)


def test_only_the_ledger_and_the_report_change_in_the_repository(env):
    go(env)
    changed = {line[3:] for line in git(env, "status", "--porcelain", "--untracked-files=all").splitlines()}
    assert changed == {script.LEDGER_PATH, script.REPORT_PATH}
    cache_file = Path(script.CACHE_PATH) / "run_0001" / "scores_A_lr.csv"
    assert (env.repo / cache_file).exists()
    ignored = subprocess.run(["git", "check-ignore", "-q", str(cache_file)], cwd=env.repo).returncode == 0
    assert ignored
    real_ignored = subprocess.run(["git", "check-ignore", "-q", "data/reference/apk_benchmark/cache_lv5/run_0001/scores_A_lr.csv"],
                                  cwd=ROOT).returncode == 0
    assert real_ignored                                                   # the repository's own .gitignore covers the real cache


def test_the_second_ledger_run_only_adds_its_own_line_and_completes_nothing_else(env):
    go(env)
    commit(env)
    before = env.ledger.read_text().splitlines()
    go(env, again="a written reason")
    after = env.ledger.read_text().splitlines()
    assert after[:len(before)] == before and len(after) == len(before) + 1


# --- the app's route for LR-family models -------------------------------------------------------------------------

@pytest.mark.parametrize("stem", ["A_lr", "A_baseline_recipe", "A_baseline_count", "B_lr", "B_baseline_recipe", "B_baseline_count"])
def test_lr_family_scores_equal_the_loaders_per_row_scores_byte_for_byte(stem, env, tmp_path):
    bundles = script.check_s1(env.repo, env.models, real=False, report_path=env.report)["bundles"]
    bundle = bundles[stem]
    inputs = script.SyntheticInputs(ROWS)
    _, x = inputs.devtest(script.DEVTEST_SPLIT[bundle["protocol"]])
    mine = trainer.locked_scores(bundle["name"], script.load_estimator(bundle), x)
    base = trainer.write_probe(tmp_path, stem, bundle["raw"], bundle["suffix"], bundle["meta"])
    kind = trainer.parity_kind(bundle["name"])
    assert kind in ("loader_rows", "count")
    reference = trainer._probe_scores(kind, base, trainer.model_input(bundle["name"], x) if kind == "count" else x)
    assert np.asarray(mine).tobytes() == np.asarray(reference).tobytes()


def test_lr_family_models_are_scored_one_row_per_call_and_tree_models_in_one_batch(env, monkeypatch):
    sizes, batch_models = [], []
    original, original_batch = pm.PermissionModel.raw_scores, models.raw_margin
    monkeypatch.setattr(pm.PermissionModel, "raw_scores", lambda self, rows: sizes.append((self.model_type, len(rows))) or original(self, rows))
    monkeypatch.setattr(models, "raw_margin", lambda model_type, *a: batch_models.append(model_type) or original_batch(model_type, *a))
    go(env)
    assert sizes and {n for kind, n in sizes if kind == "lr"} == {1}        # every LR call carried one row
    assert sorted(batch_models) == ["hgb", "hgb", "lightgbm", "lightgbm"]     # trees: one batch call per bundle, no LR batch call


# --- the acceptance rule (OD15) ------------------------------------------------------------------------------------

def crafted(n=400, *, d=(), b=(), c=()):
    """Rows with one unit per row; each model's flag equals the truth except at the listed wrong rows."""
    y = np.r_[np.ones(n // 2), np.zeros(n // 2)].astype(int)
    rows = pd.DataFrame({"label": y, "group_id": np.arange(n)})

    def flags(wrong):
        flag = y.astype(bool).copy()
        flag[list(wrong)] = ~flag[list(wrong)]
        return np.where(flag, 1.0, 0.0)

    scores = {"lightgbm": flags(d), "baseline_count": flags(b), "baseline_recipe": flags(c)}
    return rows, scores, {name: 0.5 for name in scores}


def verdict(**kwargs):
    rows, scores, thresholds = crafted(**kwargs)
    return script.acceptance(rows, scores, thresholds, "lightgbm", 300)


def test_acceptance_passes_when_the_designated_f1_beats_both_baselines_with_positive_bounds():
    result = verdict(d=range(8), b=range(0, 400, 7), c=range(0, 400, 10))
    assert result["passed"] and result["valid_draws"] > 0
    assert all(c["point_difference"] > 0 and c["lower_bound"] > 0 and c["passes"] for c in result["comparisons"].values())


def test_acceptance_fails_on_an_exact_f1_tie_with_one_baseline():
    wrong = list(range(0, 400, 10))
    result = verdict(d=wrong, b=range(0, 400, 7), c=wrong)
    assert not result["passed"]
    assert result["comparisons"]["c"]["f1_designated_exact"] == result["comparisons"]["c"]["f1_baseline_exact"]
    assert result["comparisons"]["c"]["point_difference"] == 0 and not result["comparisons"]["c"]["passes"]
    assert result["comparisons"]["b"]["passes"]


def test_acceptance_needs_a_strictly_positive_point_difference_even_if_a_bound_looks_positive(monkeypatch):
    """The exact F1 comparison is its own condition: with the bootstrap bounds forced positive, an exact tie
    (and a loss) must still fail."""
    monkeypatch.setattr(np, "percentile", lambda *a, **k: np.array([0.1, 0.2]))
    wrong = list(range(0, 400, 10))
    tie = verdict(d=wrong, b=range(0, 400, 7), c=wrong)
    assert tie["comparisons"]["c"]["lower_bound"] == 0.1 and tie["comparisons"]["c"]["point_difference"] == 0
    assert not tie["comparisons"]["c"]["passes"] and not tie["passed"]
    loss = verdict(d=wrong, b=range(0, 400, 7), c=range(5))
    assert loss["comparisons"]["c"]["point_difference"] < 0 and not loss["passed"]
    assert verdict(d=range(8), b=range(0, 400, 7), c=range(0, 400, 10))["passed"]       # a real win still passes


def test_acceptance_fails_when_a_point_difference_is_positive_but_a_lower_bound_is_not():
    result = verdict(d=(), b=range(0, 400, 7), c=[0])                         # the designated is better by one row only
    assert result["comparisons"]["c"]["point_difference"] > 0
    assert result["comparisons"]["c"]["lower_bound"] <= 0
    assert result["comparisons"]["b"]["passes"] and not result["comparisons"]["c"]["passes"] and not result["passed"]


@pytest.mark.parametrize("kwargs,failing", [
    (dict(d=range(30), b=range(0, 400, 3), c=range(5)), "c"),                  # (c) is better: only (c) fails
    (dict(d=range(30), b=range(5), c=range(0, 400, 3)), "b"),                  # (b) is better: only (b) fails
])
def test_acceptance_fails_when_it_loses_to_one_baseline_only(kwargs, failing):
    result = verdict(**kwargs)
    assert not result["passed"]
    assert {k: v["passes"] for k, v in result["comparisons"].items()} == {"b": failing != "b", "c": failing != "c"}
    assert result["comparisons"][failing]["point_difference"] < 0


def test_acceptance_uses_each_models_own_threshold_and_the_same_draws():
    rows, scores, thresholds = crafted(d=range(8), b=range(0, 400, 7), c=range(0, 400, 10))
    shifted = dict(thresholds, baseline_count=2.0)                            # (b) flags nothing -> its F1 is 0
    result = script.acceptance(rows, scores, shifted, "lightgbm", 300)
    assert result["comparisons"]["b"]["f1_baseline"] == 0.0 and result["passed"]
    flags = {name: scores[name] >= thresholds[name] for name in scores}
    drawn, valid, _ = script.threshold_draws(rows, flags, 300)
    assert len({len(v["f1"]) for v in drawn.values()}) == 1 and valid == result["valid_draws"]


# --- the acceptance record (10.6) ----------------------------------------------------------------------------------

def _fake_report(passed, designated="lightgbm"):
    comparison = {"baseline": "x", "f1_designated": 0.9, "f1_baseline": 0.8, "f1_designated_exact": "9/10", "f1_baseline_exact": "4/5",
                  "point_difference": 0.1, "lower_bound": 0.05, "upper_bound": 0.15, "passes": passed}
    return {"designated": designated, "entry": {"id": "1", "kind": "first", "of": "—", "cache_sha256": "c" * 64,
                                                "freeze_sha256": "f" * 64, "commit": "abc"},
            "sides": {"A": {"acceptance": {"passed": passed, "valid_draws": 10, "undefined_draws": 0,
                                           "comparisons": {"b": comparison, "c": comparison}}}}}


def test_the_acceptance_record_is_written_only_on_a_pass_and_only_for_the_designated_bundle(tmp_path):
    listed = {stem: {"model_sha256": f"{i:064x}"} for i, stem in enumerate(script.STEMS)}
    with pytest.raises(script.ScorerRefusal, match="only on a pass"):
        script.write_acceptance(tmp_path, _fake_report(False), listed)
    assert list(tmp_path.iterdir()) == []
    path = script.write_acceptance(tmp_path, _fake_report(True), listed)
    assert path.name == "A_lightgbm.accept.json" and [p.name for p in tmp_path.iterdir()] == ["A_lightgbm.accept.json"]
    record = json.loads(path.read_text())
    assert record["passed"] is True and record["model_sha256"] == listed["A_lightgbm"]["model_sha256"]
    assert record["comparisons"]["b"]["point_difference"] == 0.1 and record["comparisons"]["c"]["lower_bound"] == 0.05
    assert record["ledger"]["entry"] == 1 and record["ledger"]["cache_sha256"] == "c" * 64
    assert script.write_acceptance(tmp_path, _fake_report(True), listed) == path          # the same record is a no-op


def test_a_run_writes_no_record_on_a_fail_and_one_record_for_the_designated_bundle_on_a_pass(env, monkeypatch):
    def force(passed):
        result = {"designated": "x", "valid_draws": 5, "undefined_draws": 0, "passed": passed, "comparisons": {
            k: {"baseline": b, "f1_designated": .9, "f1_baseline": .8, "f1_designated_exact": "9/10", "f1_baseline_exact": "4/5",
                "point_difference": .1, "lower_bound": .05, "upper_bound": .15, "passes": passed}
            for k, b in (("b", "baseline_count"), ("c", "baseline_recipe"))}}
        monkeypatch.setattr(script, "acceptance", lambda *a, **k: result)

    force(False)
    done = go(env)
    assert done["acceptance_record"] is None and not list(env.models.glob("*.accept.json"))
    commit(env)
    force(True)
    done = go(env, again="the first verdict was forced to fail")
    designated = script.parse_freeze(_freeze_text(env), real=False)["designated"]
    assert [p.name for p in env.models.glob("*.accept.json")] == [f"A_{designated}.accept.json"]
    record = json.loads(done["acceptance_record"].read_text())
    assert record["ledger"]["kind"] == "again" and record["ledger"]["of"] == "1"
    listed = script.parse_freeze(_freeze_text(env), real=False)["bundles"][f"A_{designated}"]
    assert record["model_sha256"] == listed["model_sha256"]


# --- readouts from the cache ---------------------------------------------------------------------------------------

def test_shortcut_readouts_from_the_cache_equal_the_trainers_on_the_vectors():
    rng = np.random.default_rng(3)
    train_x = rng.integers(0, 2, size=(300, 166)).astype(np.uint8)
    v = rng.integers(0, 2, size=(120, 166)).astype(np.uint8)
    v[:40] = train_x[:40]                                                        # some exact training profiles
    y_train, y = rng.integers(0, 2, 300), rng.integers(0, 2, 120)
    score = rng.normal(size=120)
    val = pd.DataFrame({"label": y})
    expected = trainer.shortcut_readouts(train_x, y_train, val, v, {"m": score})
    novel, s5 = script.profile_stats(train_x, y_train, v)
    assert s5 == expected["S5"] and int((~novel).sum()) == expected["seen_rows"]
    rows = pd.DataFrame({"label": y, "group_id": np.arange(120), "count": v.sum(axis=1), "novel": novel.astype(int)})
    mine = script.shortcuts_from_cache(rows, {"m": score})["m"]
    assert mine["S2_count_stratified_roc"] == expected["models"]["m"]["S2_count_stratified_roc"]
    assert mine["S3_spearman_score_count"] == expected["models"]["m"]["S3_spearman_score_count"]
    point = script.novel_readout(rows, {"m": score}, 10)["models"]["m"]
    assert point["roc"] == expected["models"]["m"]["novel"]["roc"] and point["ap"] == expected["models"]["m"]["novel"]["ap"]
    assert point["seen"] == expected["models"]["m"]["seen"]


def test_family_readout_uses_the_validation_locked_thresholds_not_the_dev_test_curve():
    from sklearn.metrics import average_precision_score, roc_auc_score

    rng = np.random.default_rng(5)
    n_fam, n_benign = 25, 400
    y = np.r_[np.ones(2 * n_fam), np.zeros(n_benign)].astype(int)
    group = np.r_[np.repeat([0, 1], n_fam), 10 + np.arange(n_benign)]
    rows = pd.DataFrame({"label": y, "group_id": group})
    score = np.where(y == 1, rng.normal(1.0, 1.0, len(y)), rng.normal(-0.5, 1.0, len(y)))
    locked = {"m": (0.9, -0.2)}                                                   # not derivable from this side's curve
    out = script.family_readout(rows, {"m": score}, locked, draws=30)["m"]
    assert out["contributing"] == 2 and out["families"] == 2 and out["macro_valid"] > 0
    for family in out["per_family"]:
        positives = np.flatnonzero((group == family["group_id"]) & (y == 1))
        both = np.r_[positives, np.flatnonzero(y == 0)]
        expect = [roc_auc_score(y[both], score[both]), average_precision_score(y[both], score[both]),
                  float(np.mean(score[positives] >= 0.9)), float(np.mean(score[positives] >= -0.2))]
        assert family["metrics"] == expect
    assert out["macro"] == np.mean([f["metrics"] for f in out["per_family"]], axis=0).tolist()
    none = script.family_readout(rows, {"m": score}, {"m": (None, None)}, draws=5)["m"]       # all-negative point: recall 0
    assert [f["metrics"][2:] for f in none["per_family"]] == [[0.0, 0.0], [0.0, 0.0]]


def test_thresholds_in_the_report_are_the_locked_ones_from_the_bundles(env):
    done = go(env)
    commit(env)
    bundles = script.check_s1(env.repo, env.models, real=False, report_path=env.report)["bundles"]
    sides = done["report"]["sides"]
    for stem, bundle in bundles.items():
        protocol, name = stem.split("_", 1)
        operating = sides[protocol]["operating"]
        assert operating[f"{name} 1%"]["threshold"] == bundle["thresholds"]["1%"]
        assert operating[f"{name} 5%"]["threshold"] == bundle["thresholds"]["5%"]
        if protocol == "A":
            assert operating[f"{name} best_f1"]["threshold"] == bundle["meta"]["decision"]["threshold_raw"]


# --- the CLI ---------------------------------------------------------------------------------------------------------

def test_cli_needs_an_explicit_mode(capsys):
    with pytest.raises(SystemExit) as raised:
        script.main([])
    assert raised.value.code == 2
    with pytest.raises(SystemExit):
        script.main(["--real", "--synthetic", "--out", "x"])
    with pytest.raises(SystemExit):
        script.main(["--synthetic"])


def test_the_real_mode_is_reached_only_with_the_real_flag(monkeypatch, tmp_path):
    called = []
    monkeypatch.setattr(script, "run_real", lambda *a, **k: called.append("real") or {"entry": {"id": "1"}, "cache_dir": "x"})
    monkeypatch.setattr(script, "run_synthetic", lambda *a, **k: called.append("synthetic") or {"entry": {"id": "1"}, "cache_dir": "x"})
    assert script.main(["--synthetic", "--out", str(tmp_path / "o")]) == 0 and called == ["synthetic"]
    assert script.main(["--real"]) == 0 and called == ["synthetic", "real"]


def test_real_mode_without_the_data_root_refuses_and_writes_nothing(capsys):
    ledger = ROOT / script.LEDGER_PATH
    cache = ROOT / script.CACHE_PATH

    def snapshot():
        ledger_bytes = ledger.read_bytes() if ledger.exists() else None
        cache_entries = sorted(entry.name for entry in cache.iterdir()) if cache.exists() else None
        return ledger_bytes, cache_entries

    before = snapshot()
    assert script.main(["--real"]) == 1
    assert splits.DATA_ROOT_ENV in capsys.readouterr().out
    assert snapshot() == before


def test_synthetic_mode_refuses_the_data_root_and_an_output_inside_the_repository(monkeypatch, tmp_path, capsys):
    assert script.main(["--synthetic", "--out", str(ROOT / "reports/lv5a4-x")]) == 1
    assert "outside the repository" in capsys.readouterr().out and not (ROOT / "reports/lv5a4-x").exists()
    monkeypatch.setenv(splits.DATA_ROOT_ENV, str(tmp_path))
    assert script.main(["--synthetic", "--out", str(tmp_path / "x")]) == 1
    assert "never uses real data" in capsys.readouterr().out


def test_the_synthetic_cli_runs_end_to_end_once_and_refuses_the_second_run(tmp_path, capsys):
    out = tmp_path / "syn"
    assert script.main(["--synthetic", "--out", str(out), "--rows", "400", "--draws", "10"]) == 0
    assert script.main(["--synthetic", "--out", str(out), "--rows", "400", "--draws", "10"]) == 1
    assert "S2" in capsys.readouterr().out
    entries = script.read_ledger(out / "repo" / script.LEDGER_PATH)
    assert len(entries) == 1 and entries[0]["status"] == "complete"
    assert (out / "apk_models_v2.md").exists()
    assert script.main(["--synthetic", "--out", str(out), "--rows", "400", "--draws", "10", "--again", "check"]) == 0
    assert [e["id"] for e in script.read_ledger(out / "repo" / script.LEDGER_PATH)] == ["1", "2"]


# --- the ledger itself ---------------------------------------------------------------------------------------------

def test_ledger_cells_cannot_break_the_table(tmp_path):
    ledger = tmp_path / "ledger.md"
    entry = script.reserve(ledger, {"kind": "first", "reason": "a | b\nc"})
    parsed = script.read_ledger(ledger)
    assert parsed[0]["reason"] == "a / b c" and parsed[0]["status"] == "reserved"
    done = script.complete(ledger, entry, "data/x", "d" * 64)
    assert script.read_ledger(ledger)[0]["status"] == "complete" and done["cache_sha256"] == "d" * 64
    with pytest.raises(script.ScorerRefusal, match="missing or was changed"):
        script.complete(ledger, entry, "data/x", "e" * 64)
    ledger.write_text(ledger.read_text().replace("| 1 |", "| 7 |", 1))
    with pytest.raises(script.ScorerRefusal, match="ids"):
        script.read_ledger(ledger)


def test_native_probe_failure_precedes_reservation_and_data(env, monkeypatch):
    # Drive the real orchestration with hash-checked synthetic bundles. The tenth probe fails.
    checked = script.check_s1(env.repo, env.models, real=False, report_path=env.report)
    monkeypatch.setattr(script, "check_s1", lambda *a, **kw: checked)
    probes = []
    original = script.bundle_scores

    def fail_last(bundle, estimator, x):
        probes.append(bundle["stem"])
        if len(probes) == 10:
            raise script.ScorerRefusal("injected native score failure")
        return original(bundle, estimator, x)

    monkeypatch.setattr(script, "bundle_scores", fail_last)
    inputs = script.SyntheticInputs(ROWS)
    with pytest.raises(script.ScorerRefusal, match="injected native score failure"):
        script.score_devtest(inputs, repo=env.repo, bundle_dir=env.models, ledger_path=env.ledger,
                             cache_root=env.cache, report_path=env.report, real=True)
    assert _nothing_written(env) and not inputs.requested
    assert probes == list(script.STEMS)


def test_native_workers_get_single_thread_before_import_and_abort_on_signal(env, monkeypatch):
    launched = []
    monkeypatch.setattr(script, "ROOT", env.repo)
    monkeypatch.setattr(models, "check_environment", lambda: (env.root, {}))

    def launch(command, env):
        launched.append((command[0], command[4], env["OMP_NUM_THREADS"]))
        return SimpleNamespace(returncode=-11 if len(launched) == 1 else 0)

    monkeypatch.setattr(subprocess, "run", launch)
    with pytest.raises(script.ScorerRefusal, match="smoke worker exited -11"):
        script.run_real(env.models, None, 2000)
    assert launched == [(sys.executable, "smoke", "1")] and _nothing_written(env)
    script.run_real(env.models, None, 2000)
    assert launched[1:] == [(sys.executable, "smoke", "1"), (sys.executable, "score", "1")]


def test_validation_preflight_only_replays_five_locked_counts(env, capfd):
    before = env.report.read_bytes()
    assert script.main(["--synthetic", "--preflight-only", "--out", str(env.root), "--rows", str(ROWS)]) == 0
    output = capfd.readouterr().out
    assert all(f"A_{name} validation TP/FP/FN/TN" in output for name in trainer.LOCKED)
    assert _nothing_written(env) and env.report.read_bytes() == before
    assert not env.ledger.with_suffix(".lock").exists()


def test_validation_preflight_rejects_a_single_changed_locked_count(env):
    bundles = script.check_s1(env.repo, env.models, real=False, report_path=env.report)["bundles"]
    loaded = script.smoke_bundles(bundles)
    bundles["A_lightgbm"]["meta"]["decision"]["at_threshold"]["tp"] += 1
    with pytest.raises(script.ScorerRefusal, match="A_lightgbm validation TP/FP/FN/TN"):
        script.validate_a(bundles, loaded, *trainer.SyntheticInputs(rows=ROWS).load_validation("A"), quiet)
    assert _nothing_written(env)


def test_manifest_exact_bytes_verified_before_using_designation_platt_or_threshold(env):
    done = go(env)
    path = done["cache_dir"] / "manifest.json"
    original = path.read_bytes()
    for alteration in ("designated", "platt", "thresholds", "space", "invalid_json"):
        manifest = json.loads(original)
        if alteration == "designated":
            manifest["designated"] = next(n for n in models.MODEL_TYPES if n != manifest["designated"])
        elif alteration == "platt":
            manifest["bundles"]["A_lr"]["platt"]["b"] += 1
        elif alteration == "thresholds":
            manifest["bundles"]["A_lr"]["thresholds"]["1%"] = 9
        altered = json.dumps(manifest).encode()
        if alteration == "space":
            altered = original + b" "
        elif alteration == "invalid_json":
            altered = b"!"
        path.write_bytes(altered)
        with pytest.raises(script.ScorerRefusal, match="cache digest differs"):
            script.load_cache(done["cache_dir"], done["entry"])


def test_cache_preserves_binary64_bytes_and_cutoff_flags(tmp_path):
    cutoff = 0.41555109061599804  # Run 2 A baseline (c), locked 5% FPR cutoff.
    values = np.r_[np.full(48, cutoff), np.nextafter(cutoff, -np.inf), np.nextafter(cutoff, np.inf),
                   np.float64(-0.0), np.nextafter(0., 1.)]
    tables = {p: pd.DataFrame({"label": np.arange(len(values)) % 2}) for p in "AB"}
    bundle = {"A_baseline_recipe": {"meta": {"model_sha256": "x", "app_eligible": False}, "protocol": "A", "name": "baseline_recipe",
                       "thresholds": dict.fromkeys(script.RULES, cutoff), "platt": {"a": 1, "b": 0}}}
    folder = tmp_path / "cache"
    script.write_cache(folder, tables, {"A_baseline_recipe": values}, bundle, {}, "lr", 1)
    entry = {"status": "complete", "id": "1", "cache_sha256": script.cache_digest(folder), "bundles": "A_baseline_recipe:x"}
    cached = script.load_cache(folder, entry)[2]["A_baseline_recipe"]
    assert np.count_nonzero(cached[:48] >= cutoff) == 48
    assert np.array_equal(cached >= cutoff, values >= cutoff)
    assert cached.tobytes() == values.tobytes()


@pytest.mark.parametrize("params", [["--draws", "1"], ["--draws", "1999"], ["--seed", "7"]])
def test_real_cli_refuses_unregistered_bootstrap_before_starting(params, monkeypatch, capsys):
    started = []
    monkeypatch.setattr(script, "run_real", lambda *a, **kw: started.append(1))
    assert script.main(["--real", *params]) == 1
    assert "2000 draws and seed 20261122" in capsys.readouterr().out
    assert not started


def test_two_concurrent_first_invocations_only_reservation_owner_loads(env, tmp_path):
    # Both interpreters finish the unlocked S1 check before either attempts its reservation.
    harness = """
import os, runpy, sys, time
from pathlib import Path
s = runpy.run_path(sys.argv[1])
repo, bundle_dir, sync = map(Path, sys.argv[2:5])
pid = str(os.getpid())
check = s["check_s1"]
def barrier(*a, **kw):
    result = check(*a, **kw)
    (sync / ("ready-" + pid)).touch()
    end = time.monotonic() + 20
    while len(list(sync.glob("ready-*"))) < 2:
        if time.monotonic() > end: raise RuntimeError("barrier timed out")
        time.sleep(.01)
    return result
class Inputs:
    def __enter__(self): return self
    def __exit__(self, *exc): pass
    def devtest(self, name):
        (sync / ("loaded-" + pid)).touch()
        raise InterruptedError("observed first data load")
s["score_devtest"].__globals__["check_s1"] = barrier
try:
    s["score_devtest"](Inputs(), repo=repo, bundle_dir=bundle_dir, ledger_path=repo/s["LEDGER_PATH"],
                       cache_root=repo/s["CACHE_PATH"], report_path=repo/s["REPORT_PATH"])
except InterruptedError: sys.exit(0)
except s["ScorerRefusal"] as e:
    if "already scored" in str(e): sys.exit(3)
    raise
"""
    processes = [subprocess.Popen([sys.executable, "-c", harness, str(SCRIPT), str(env.repo), str(env.models),
                                   str(tmp_path)]) for _ in range(2)]
    assert sorted(p.wait(timeout=40) for p in processes) == [0, 3]
    assert len(list(tmp_path.glob("loaded-*"))) == 1
    assert [e["kind"] for e in script.read_ledger(env.ledger)] == ["first"]


@pytest.mark.parametrize("first,second", [(True, False), (True, True), (False, True)],
                         ids=["pass-fail", "pass-pass", "fail-pass"])
def test_sidecar_follows_latest_report_and_ledger(env, monkeypatch, first, second):
    original = script.acceptance
    outcomes = iter((first, second))
    monkeypatch.setattr(script, "acceptance", lambda *a: {**original(*a), "passed": next(outcomes)})
    go(env)
    commit(env)
    done = go(env, again="publication transition")
    path = env.models / f"A_{done['report']['designated']}.accept.json"
    assert path.exists() == second
    if second:
        assert json.loads(path.read_bytes())["ledger"]["entry"] == 2
    action = script.read_ledger(env.ledger)[-1]["publication"]
    assert action in env.report.read_text()
    assert action == ("PASS: sidecar references entry 2" if second else "FAIL: cleared sidecar from ledger entry 1")


def test_failed_publication_recovers_from_completed_cache_without_rescoring(env, monkeypatch):
    original = script.acceptance
    monkeypatch.setattr(script, "acceptance", lambda *a: {**original(*a), "passed": True})
    publish = script.write_acceptance

    def fail(*a):
        raise OSError("injected publication failure")

    monkeypatch.setattr(script, "write_acceptance", fail)
    with pytest.raises(OSError, match="injected publication"):
        go(env)
    first_report = env.report.read_bytes()
    assert script.read_ledger(env.ledger)[0]["status"] == "complete"
    monkeypatch.setattr(script, "write_acceptance", publish)
    monkeypatch.setattr(script, "load_estimator", lambda *_: pytest.fail("recovery loaded an estimator"))
    monkeypatch.setattr(script, "score_all", lambda *_: pytest.fail("recovery rescored"))
    assert script.main(["--synthetic", "--publish-only", "--out", str(env.root), "--draws", str(DRAWS)]) == 0
    assert env.report.read_bytes() == first_report
    assert json.loads(next(env.models.glob("*.accept.json")).read_bytes())["ledger"]["entry"] == 1
    assert len(script.read_ledger(env.ledger)) == 1


def test_novel_intervals_use_only_contributing_units():
    rows = pd.DataFrame({"label": [0, 0, 1, 1, 0, 1], "group_id": [1, 2, 3, 3, 5, 6], "novel": [1, 1, 1, 1, 0, 0]})
    scores = {"m": np.array([.1, .7, .4, .5, .6, .1])}
    subset = rows.iloc[:4]
    expected = trainer.bootstrap_readouts(subset, {"m": scores["m"][:4]}, {}, 80)
    actual = script.novel_readout(rows, scores, 80, {"m": {"1%": .4, "5%": .5}})["cohorts"]["novel"]
    assert actual["valid"] == expected["valid"] and actual["undefined"] == expected["undefined"]
    np.testing.assert_allclose(actual["pooled"]["m"]["ap_ci"], expected["pooled"]["m"]["ap_ci"])
    assert actual["operating"]["m 1%"]["recall"] == 1 and actual["operating"]["m 1%"]["fpr"] == .5


def test_registered_readouts_reach_markdown_for_each_protocol(env):
    inputs = script.SyntheticInputs(ROWS)
    for protocol, split in script.DEVTEST_SPLIT.items():
        frame, x = inputs.data[split]
        _, training = inputs.train_inputs.load_train(protocol)
        for label in (0, 1):
            repeat = np.flatnonzero(frame.label == label)[::2]
            x[repeat] = training[:len(repeat)]
    done = go(env, inputs)
    body = env.report.read_text().split(script.HALF_MARKER)[1]
    for p, side in done["report"]["sides"].items():
        part = body.split(f"## {p} ", 1)[1].split("## B time dev-test")[0]
        prior = side["pooled"]["pooled"]["training_prior"]
        assert prior["roc"] == .5 and prior["ap"] == side["prior"]
        assert side["training_prior"] == script.SyntheticInputs(ROWS).train(p)[0].label.mean()
        for n in trainer.LOCKED:
            for i, row in enumerate(side["calibration"][n]["reliability"], 1):
                assert f"| {n} | {i} | {row['rows']} | {script.estimate(row['mean_predicted'], row['predicted_ci'])}" in part
            for profile, cohort in side["novel"]["cohorts"].items():
                block = part.split(f"### {p} {profile}-profile subset", 1)[1].split("### ")[0]
                for rule in ("1%", "5%"):
                    r = cohort["operating"][f"{n} {rule}"]
                    assert script.estimate(r["recall"], r["ci"]["recall"]) in block
                    assert script.estimate(r["fpr"], r["ci"]["fpr"]) in block
                if p == "A":
                    assert f"| {n} | {cohort['family'][n]['per_family'][0]['group_id']} |" in block


def test_validation_guard_allows_only_a_validation_membership_and_sources(tmp_path, monkeypatch):
    opened = []
    def membership(name):
        guard = models._ACTIVE[-1]
        assert guard.holdout is None
        assert {p.name for p in guard.allowed} == {"validation.csv", "real_malware_v1.zip", "real_legitimate_v1.zip"}
        opened.append(name)
        return "generated"

    monkeypatch.setattr(models, "load_membership", membership)
    monkeypatch.setattr(models, "_sources", lambda: {})
    monkeypatch.setattr(models, "_select", lambda rows, sources: rows)
    assert script.validation_side(tmp_path) == "generated"
    assert opened == ["validation"]


def test_calibration_intervals_match_literal_reliability_rebinning():
    rng = np.random.default_rng(175)
    rows = pd.DataFrame({"label": rng.integers(2, size=57), "group_id": rng.integers(12, size=57)})
    p = rng.integers(8, size=len(rows)) / 8  # ties across bin boundaries
    actual = script.calibration_readout(rows, {"m": p}, 40)["m"]
    expected = []
    for w in trainer._draws(rows, 40):
        i = np.repeat(np.arange(len(w)), w)
        if rows.label.iloc[i].nunique() == 2:
            expected.append(models.reliability(p[i], rows.label.to_numpy()[i]))
    assert actual["valid"] == len(expected)
    np.testing.assert_allclose(actual["ece_ci"], np.percentile([v for v, _ in expected], [2.5, 97.5]))
    for j, r in enumerate(actual["reliability"]):
        for k, ci in (("mean_predicted", "predicted_ci"), ("observed", "observed_ci")):
            np.testing.assert_allclose(r[ci], np.percentile([t[j][k] for _, t in expected], [2.5, 97.5]))


def test_shortcut_intervals_match_resampling_with_repeated_units():
    from scipy.stats import spearmanr
    from sklearn.metrics import roc_auc_score

    rng = np.random.default_rng(357)
    rows = pd.DataFrame({"label": np.tile([0, 1], 32), "count": rng.integers(3, size=64),
                         "group_id": rng.integers(16, size=64)})
    scores = rng.integers(8, size=64)
    actual = script.shortcut_intervals(rows, {"m": scores}, 30)["m"]
    aucs = []
    for weights in trainer._draws(rows, 30):
        i = np.repeat(np.arange(len(rows)), weights)
        y = rows.label.to_numpy()[i]
        values, pairs = [], []
        for count in range(3):
            mask = rows["count"].to_numpy()[i] == count
            if np.unique(y[mask]).size == 2:
                pairs.append(y[mask].sum() * (1 - y[mask]).sum())
                values.append(roc_auc_score(y[mask], scores[i][mask]))
        if pairs:
            aucs.append(np.average(values, weights=pairs))
    np.testing.assert_allclose(actual["s2_ci"], np.percentile(aucs, [2.5, 97.5]))
    for label, name in ((0, "benign"), (1, "malware")):
        subset = rows.loc[rows.label.eq(label)]
        correlations = []
        for weights in trainer._draws(subset, 30):
            i = np.repeat(subset.index, weights)
            correlations.append(spearmanr(scores[i], rows["count"].loc[i]).statistic)
        np.testing.assert_allclose(actual["s3_ci"][name], np.percentile(correlations, [2.5, 97.5]))


def test_republication_preserves_validation_bytes_and_separator(tmp_path, monkeypatch):
    report = tmp_path / "report.md"
    prefix = (script.VALIDATION_TITLE + "\r\n\r\nFrozen ≥ cutoff\r\n").encode()
    report.write_bytes(prefix)
    monkeypatch.setattr(script, "half_markdown", lambda *args: "synthetic results\n")
    script.write_half(report, {})
    initial = report.read_bytes()
    assert initial.startswith(prefix + b"\n" + script.HALF_MARKER.encode())
    script.write_half(report, {})
    assert report.read_bytes() == initial


def test_existing_cache_is_refused_before_reservation_or_data(env):
    cache = env.cache / "run_0001"
    cache.mkdir(parents=True)
    inputs = script.SyntheticInputs(ROWS)
    with pytest.raises(script.ScorerRefusal, match="Cache already exists"):
        go(env, inputs)
    assert not env.ledger.exists() and not inputs.requested and not list(cache.iterdir())


def recover(env):
    return script.recover_publication(env.repo, env.models, DRAWS, real=False, log=quiet)


def test_fail_removes_stale_and_malformed_sidecars_on_run_and_recovery(env, monkeypatch):
    designated = script.parse_freeze(_freeze_text(env), real=False)["designated"]
    base = env.models / f"A_{designated}"
    path = base.with_suffix(".accept.json")
    meta = json.loads(base.with_suffix(".meta.json").read_bytes())
    stale = json.dumps({"passed": True, "model_sha256": meta["model_sha256"], "ledger": {"entry": 83}})
    path.write_text(stale)
    assert pm.load_bundle(base, recipe=recipe) is not None
    original = script.acceptance
    monkeypatch.setattr(script, "acceptance", lambda *args: {**original(*args), "passed": False})
    monkeypatch.setattr(script, "write_acceptance", lambda *a: pytest.fail("FAIL wrote an acceptance record"))

    def assert_removed(action):
        assert not path.exists() and pm.load_bundle(base, recipe=recipe) is None
        assert action in env.report.read_text()
        assert script.read_ledger(env.ledger)[-1]["publication"] == action

    go(env)
    assert_removed("FAIL: cleared sidecar from ledger entry 83")
    for contents, action in [(stale, "FAIL: cleared sidecar from ledger entry 83"),
                             ("{invalid", "FAIL: cleared sidecar with unreadable ledger reference")]:
        path.write_text(contents)
        recover(env)
        assert_removed(action)
        recover(env)
        assert_removed(action)
    target = env.root / "unrelated"
    target.write_text("preserve this file")
    path.symlink_to(target)
    recover(env)
    assert not path.is_symlink() and target.read_text() == "preserve this file"


def test_interrupt_after_complete_replace_recovers_without_rescoring(env, monkeypatch):
    replace = os.replace
    interrupted = []

    def after_replace(src, dst):
        completing = dst == env.ledger and b"| complete |" in Path(src).read_bytes()
        replace(src, dst)
        if completing and not interrupted:
            interrupted.append(True)
            raise KeyboardInterrupt("interrupted after ledger replacement")

    monkeypatch.setattr(os, "replace", after_replace)
    try:
        go(env)
    except (KeyboardInterrupt, script.ScorerRefusal) as error:
        message = str(error)
    else:
        pytest.fail("The interrupted run must stop and report recovery")
    entry, = script.read_ledger(env.ledger)
    cache = env.repo / entry["cache"]
    assert interrupted and entry["status"] == "complete" and script.cache_digest(cache) == entry["cache_sha256"]
    assert not (cache / "INCOMPLETE").exists()
    assert "--publish-only" in message
    monkeypatch.setattr(script, "score_all", lambda *a: pytest.fail("recovery rescored"))
    monkeypatch.setattr(script, "load_estimator", lambda *a: pytest.fail("recovery loaded an estimator"))
    recover(env)
    assert script.HALF_MARKER in env.report.read_text() and len(script.read_ledger(env.ledger)) == 1


def test_recovery_pins_scorer_and_committed_validation_bytes(env, tmp_path):
    from hashlib import sha256

    validation = env.report.read_bytes()
    head = git(env, "rev-parse", "HEAD").strip()
    done = go(env)
    entry, = script.read_ledger(env.ledger)
    assert entry["commit"] == head and entry["scorer_sha256"] == sha256(SCRIPT.read_bytes()).hexdigest()
    changed = tmp_path / "changed_scorer.py"
    changed.write_bytes(SCRIPT.read_bytes() + b"\n# another reporting revision\n")
    other = _load(changed, "different_reporting_revision")
    report, ledger = env.report.read_bytes(), env.ledger.read_bytes()
    with pytest.raises(models.HarnessError, match="Scorer SHA-256"):
        other.recover_publication(env.repo, env.models, DRAWS, real=False, log=quiet)
    assert env.report.read_bytes() == report and env.ledger.read_bytes() == ledger

    # Both HEAD and the working report now contain the same edit. Only the scoring commit is authoritative.
    damaged = report.replace(validation, validation + b"altered validation\n", 1)
    env.report.write_bytes(damaged)
    commit(env, "later report edit in synthetic checkout")
    with pytest.raises(script.ScorerRefusal, match="validation half differs"):
        recover(env)
    assert env.report.read_bytes() == damaged and env.ledger.read_bytes() == ledger
    env.report.write_bytes(validation)
    assert recover(env)["entry"]["cache_sha256"] == done["entry"]["cache_sha256"]
    assert env.report.read_bytes() == report


def test_again_requires_committed_ledger_and_report_under_lock(env, monkeypatch):
    from contextlib import contextmanager

    inputs = script.SyntheticInputs(ROWS)
    with monkeypatch.context() as stopped:
        def interrupt(*args):
            raise InterruptedError("first reservation")
        stopped.setattr(script, "score_all", interrupt)
        with pytest.raises(InterruptedError, match="first reservation"):
            go(env)
    before = env.ledger.read_bytes()
    assert not git(env, "ls-files", "--", script.LEDGER_PATH).strip()
    with pytest.raises(script.ScorerRefusal, match="(?i)commit.*ledger.*report"):
        go(env, inputs, again="interrupted run")
    assert env.ledger.read_bytes() == before and not inputs.requested

    commit(env)
    lock = script.ledger_lock
    @contextmanager
    def edit_after_s1(path):
        with lock(path):
            env.report.write_bytes(env.report.read_bytes() + b"changed after S1\n")
            yield
    monkeypatch.setattr(script, "ledger_lock", edit_after_s1)
    with pytest.raises(script.ScorerRefusal, match="(?i)commit.*ledger.*report"):
        go(env, inputs, again="check locked snapshot")
    assert env.ledger.read_bytes() == before and not inputs.requested


def test_family_ap_minus_prior_and_declared_gaps_reach_report(env):
    done = go(env)
    body = env.report.read_text().split(script.HALF_MARKER)[1]
    family_table = body.split("| Model | Family ID |", 1)[1].split("\n\n", 1)[0]
    assert "AP minus prior (95% CI)" in family_table.splitlines()[0]
    for name, model in done["report"]["sides"]["A"]["family"].items():
        for row in model["per_family"]:
            lift = row["metrics"][1] - row["prior"]
            assert row["lift"] == lift
            line = next(line for line in family_table.splitlines() if line.startswith(f"| {name} | {row['group_id']} |"))
            assert f"| {script.estimate(lift, row['lift_ci'])} |" in line
    gaps = body.split("## Declared gaps", 1)[1]
    frozen = _freeze_text(env).split("## Declared gaps\n", 1)[1].split("## Provenance", 1)[0]
    items = [line for line in frozen.splitlines() if line.startswith("- ")]
    assert len(items) == 6 and all(item in gaps for item in items)
    assert "no validation predictions" in gaps and "training_prior S3 (malware)" in gaps
    assert "A seen-profile subset" in gaps


def test_family_lift_interval_uses_each_draws_prior():
    from sklearn.metrics import average_precision_score

    rows = pd.DataFrame({"label": [1, 1, 0, 0, 0], "group_id": [0, 0, 1, 2, 2]})
    scores = np.array([.9, .3, .4, .2, .8])
    result = script.family_readout(rows, {"m": scores}, {"m": (.6, .5)}, draws=100)["m"]["per_family"][0]
    lifts = []
    for weights in trainer._draws(rows, 100):
        sample = np.repeat(np.arange(len(rows)), weights)
        y = rows.label.to_numpy()[sample]
        if len(np.unique(y)) == 2:
            lifts.append(average_precision_score(y, scores[sample]) - y.mean())
    np.testing.assert_allclose(result["lift_ci"], np.percentile(lifts, [2.5, 97.5]))


@pytest.mark.parametrize("document", ["registration", "amendment"])
def test_s1_verifies_registration_bytes_before_bundle_or_data_load(env, tmp_path, monkeypatch, document):
    registration, amendment = tmp_path / "registration.md", tmp_path / "amendment.md"
    registration.write_bytes(splits.PREREG.read_bytes())
    amendment.write_bytes(models.amendment_path().read_bytes())
    altered = registration if document == "registration" else amendment
    altered.write_bytes(altered.read_bytes() + b"\n")
    monkeypatch.setattr(splits, "PREREG", registration)
    monkeypatch.setattr(models, "amendment_path", lambda: amendment)
    monkeypatch.setattr(script, "load_bundles", lambda *a: pytest.fail("S1 loaded bundles before byte verification"))
    inputs = script.SyntheticInputs(ROWS)
    with pytest.raises(models.HarnessError, match="pre-registration digest|amendment's SHA-256"):
        go(env, inputs)
    assert not inputs.requested and _nothing_written(env)


def test_fail_recovery_keeps_removal_reference_after_unlink(env, monkeypatch):
    designated = script.parse_freeze(_freeze_text(env), real=False)["designated"]
    sidecar = env.models / f"A_{designated}.accept.json"
    sidecar.write_text('{"ledger":{"entry":47}}')
    action = "FAIL: cleared sidecar from ledger entry 47"
    original = script.acceptance
    monkeypatch.setattr(script, "acceptance", lambda *args: {**original(*args), "passed": False})
    publish = script.record_publication
    with monkeypatch.context() as interrupted:
        def stop_after_unlink(path, entry, status):
            if status == action:
                assert action in env.report.read_text() and not sidecar.exists()
                raise InterruptedError("after unlink")
            return publish(path, entry, status)
        interrupted.setattr(script, "record_publication", stop_after_unlink)
        with pytest.raises(InterruptedError, match="after unlink"):
            go(env)
    assert script.read_ledger(env.ledger)[0]["publication"] == "pending " + action
    recover(env)
    assert script.read_ledger(env.ledger)[0]["publication"] == action and action in env.report.read_text()


def test_s1_requires_a_recoverable_committed_validation_blob(env):
    git(env, "rm", "--cached", script.REPORT_PATH)
    git(env, "commit", "-qm", "drop synthetic validation blob")
    assert env.report.is_file()
    inputs = script.SyntheticInputs(ROWS)
    with pytest.raises(script.ScorerRefusal, match="missing from scoring commit"):
        go(env, inputs)
    assert not inputs.requested and _nothing_written(env)


def test_recovery_uses_the_freeze_from_the_reserved_commit(env):
    go(env)
    report = env.report.read_bytes()
    freeze = env.repo / script.FREEZE_PATH
    freeze.write_bytes(freeze.read_bytes() + b"\nLater freeze annotation.\n")
    commit(env)
    recover(env)
    assert env.report.read_bytes() == report


def test_family_table_places_prior_and_lift_beside_ap():
    rows = pd.DataFrame({"label": [1, 1, 0, 0], "group_id": [0, 0, 1, 2]})
    family = script.family_readout(rows, {"m": np.array([.9, .3, .4, .2])}, {"m": (.6, .5)}, draws=20)
    table = "\n".join(script.family_tables(family)).split("| Model | Family ID |")[1]
    assert "| Prior | AP (95% CI) | AP minus prior (95% CI) |" in table.splitlines()[0]
