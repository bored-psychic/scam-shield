"""Lv5a-5 tests. All fitting and input-file verification use generated data."""
from fractions import Fraction
import json
import os
from types import SimpleNamespace
from zipfile import ZipFile

import lightgbm as lgb
import numpy as np
import optuna
import pandas as pd
import pytest
import yaml

from scripts import apk_lv5a5_tune as tune
from shield.apps import features_v2 as recipe, permission_model as pm

models, splits = tune.models, tune.splits


@pytest.fixture(autouse=True)
def no_real_data():
    assert splits.DATA_ROOT_ENV not in os.environ
    assert models.HOLDOUT_ENV not in os.environ


def params():
    return {
        "num_leaves": 7, "min_child_samples": 5, "feature_fraction": 1.0,
        "bagging": "off", "lambda_l1": 1e-8, "lambda_l2": 1e-8, "learning_rate": 0.1,
        "scale_pos_weight": 1.25,
    }


def training():
    frame, x = tune.SyntheticInputs.side(29, 100)
    plan, _ = models.cv_plan("A", models.build_a_folds(frame), frame)
    return frame, x, plan


def test_registered_cutoff_ties_exact_ceiling_and_all_negative():
    labels = [1, 0, 1, 0, 1] + [0] * 18
    raw = [11, 10, 9, 8, 8] + [-100] * 18
    point = tune.point_5(labels, raw)
    assert point == models.operating_point(labels, raw, "5%")
    assert (point["threshold"], point["tp"], point["fp"], tune.f1(point)) == (9, 2, 1, Fraction(2, 3))
    assert tune.fpr(point) == Fraction(1, 20)
    assert tune.point_5([1] + [0] * 20, [3, 2] + [-1] * 19)["threshold"] == 3
    all_negative = tune.point_5([0, 1], [2, 1])
    assert all_negative["all_negative"] and all_negative["threshold"] is None


def test_oof_model_never_trains_on_its_held_rows_and_pool_is_aligned(monkeypatch):
    frame, _, plan = training()
    x = np.arange(len(frame))[:, None]
    y = frame.label.to_numpy()
    expected = np.cos(np.arange(len(y)))
    seen = []

    def fold_fit(params, train_x, train_y, held_x, held_y):
        fit_ids, held_ids = train_x[:, 0], held_x[:, 0]
        fold = plan[len(seen)]
        np.testing.assert_array_equal(fit_ids, fold["train"])
        np.testing.assert_array_equal(held_ids, fold["test"])
        np.testing.assert_array_equal(train_y, y[fit_ids])
        np.testing.assert_array_equal(held_y, y[held_ids])
        seen.extend([held_ids])
        return expected[held_ids], len(seen)

    monkeypatch.setattr(tune, "fit_fold", fold_fit)
    result = tune.trial_result(params(), x, y, plan)
    assert sorted(np.concatenate(seen).tolist()) == list(range(len(y)))
    assert result["oof_point"] == models.operating_point(y, expected, "5%")
    assert result["best_iterations"] == [1, 2, 3, 4, 5]


def test_feval_scores_held_raw_margins_with_only_registered_metric(monkeypatch):
    frame, x, plan = training()
    fold = plan[0]
    y = frame.label.to_numpy()
    checked = []
    original_train = lgb.train

    def inspect(lgb_params, train_set, *, num_boost_round, valid_sets, feval, callbacks):
        assert lgb_params["metric"] == "None"
        assert num_boost_round == 3000 and callbacks[1].stopping_rounds == 100
        assert train_set.weight is None
        np.testing.assert_array_equal(valid_sets[0].data, x[fold["test"]])
        np.testing.assert_array_equal(valid_sets[0].label, y[fold["test"]])

        def verify(probability, data):
            name, score, maximise = feval(probability, data)
            raw = feval.booster.predict(feval.rows, raw_score=True, num_threads=1)
            np.testing.assert_array_equal(feval.raw, raw)
            assert not np.array_equal(probability, raw)
            point = models.operating_point(y[fold["test"]], raw, "5%")
            assert (name, score, maximise) == ("f1_at_5pct", float(tune.f1(point)), True)
            assert data is valid_sets[0]
            checked.append(score)
            return name, score, maximise

        callbacks.append(lgb.record_evaluation(evaluated := {}))
        model = original_train(lgb_params, train_set, num_boost_round=num_boost_round, valid_sets=valid_sets,
                               feval=verify, callbacks=callbacks)
        assert list(evaluated["valid_0"]) == ["f1_at_5pct"]
        return model

    monkeypatch.setattr(lgb, "train", inspect)
    _, best = tune.fit_fold(params(), x[fold["train"]], y[fold["train"]], x[fold["test"]], y[fold["test"]])
    assert len(checked) > 2
    assert best == 1 + checked.index(max(checked))


def test_weights_and_fixed_lightgbm_settings():
    off = tune.fit_params(params())
    on = tune.fit_params({**params(), "bagging": "on", "bagging_fraction": 0.75})
    assert "class_weight" not in off and "is_unbalance" not in off
    assert off["scale_pos_weight"] == on["scale_pos_weight"] == 1.25
    assert (off["bagging_fraction"], off["bagging_freq"]) == (1.0, 0)
    assert (on["bagging_fraction"], on["bagging_freq"]) == (0.75, 1)
    assert off["deterministic"] is True and off["force_row_wise"] is True
    assert (off["seed"], off["num_threads"], off["objective"]) == (42, 1, "binary")
    assert "force_col_wise" not in off


def test_median_refit_and_identical_text(tmp_path):
    frame, x, _ = training()
    trial = {"trial": 31, "params": params(), "oof_f1": "2/3", "best_iterations": [7, 2, 1, 9, 3],
             "oof_point": {"threshold": 0.125}}
    path = tmp_path / "lock.json"
    estimator, raw, suffix, lock = tune.refit_locked(trial, x, frame.label.to_numpy(), path)
    assert estimator.booster_.current_iteration() == lock["trees"] == 3
    assert tune.refit_locked(trial, x, frame.label.to_numpy(), path)[1] == raw
    assert suffix == ".lgbm.txt"
    assert path.read_bytes() == tune.json_bytes(lock)
    assert lock["trial_sha256"] == models.sha256((tmp_path / "trial.locked.json").read_bytes())
    assert lock["model_sha256"] == models.sha256((tmp_path / "refit.locked").read_bytes())
    assert lock["cutoff_sha256"] == models.sha256(tune.json_bytes(0.125))


def test_full_optuna_history_is_identical_with_one_and_three_workers():
    frame, x, plan = training()
    y = frame.label.to_numpy()
    histories = [tune.tune(x, y, plan, workers=workers, storage=None, log=lambda _: None) for workers in (1, 3)]
    assert histories[0] == histories[1]
    assert [trial["trial"] for trial in histories[0]] == list(range(200))
    assert all(len(row["best_iterations"]) == 5 for row in histories[0])


def test_fixed_batches_ask_evaluate_tell_in_order(monkeypatch):
    events = []
    original_study = optuna.create_study

    def create(**kwargs):
        study = original_study(**kwargs)
        ask, tell = study.ask, study.tell

        def track_ask():
            trial = ask()
            events.append(("ask", trial.number))
            return trial

        def track_tell(trial, value):
            events.append(("tell", trial.number))
            return tell(trial, value)

        study.ask, study.tell = track_ask, track_tell
        return study

    class Pool:
        def __init__(self, **kwargs):
            assert kwargs["max_tasks_per_child"] == 1
            assert kwargs["mp_context"].get_start_method() == "spawn"

        def __enter__(self):
            self.index = 0
            return self

        def __exit__(self, *args):
            return False

        def submit(self, fn, params):
            index, self.index = self.index, self.index + 1

            def result():
                events.append(("evaluated", index))
                return {"params": params, "oof_f1": "1/2", "oof_point": {}, "best_iterations": [1] * 5}

            return SimpleNamespace(result=result)

    monkeypatch.setattr(optuna, "create_study", create)
    monkeypatch.setattr(tune, "ProcessPoolExecutor", Pool)
    for workers in (1, 3):
        events.clear()
        history = tune.tune(None, None, None, workers=workers, storage=None, count=200, log=lambda _: None)
        expected = [(phase, i) for start in range(0, 200, 6) for phase in ("ask", "evaluated", "tell")
                    for i in range(start, min(start + 6, 200))]
        assert events == expected
        assert tune.select_trial(history[::-1])["trial"] == 0


def test_selection_compares_exact_fractions_before_trial_number():
    lower = {"trial": 0, "oof_f1": "1/2"}
    higher = {"trial": 1, "oof_f1": str(Fraction(10**20 + 1, 2 * 10**20))}
    assert float(Fraction(higher["oof_f1"])) == 0.5
    assert tune.select_trial([lower, higher]) == higher


def test_verdict_pinned_bar_equal_f1_and_fpr_ceiling():
    assert tune.BAR == {"tp": 2366, "fp": 130, "fn": 291, "tn": 3050}
    assert tune.f1(tune.BAR) == tune.BAR_F1 == Fraction(4732, 5153)
    assert tune.fpr(tune.BAR) == tune.BAR_FPR == Fraction(13, 318)
    assert tune.verdict(tune.BAR, 0.0, -1.0, 1.0)[0] == "KEEP_CURRENT"
    eligible = {"tp": 2657, "fp": 159, "fn": 0, "tn": 3021}
    assert tune.verdict(eligible, 1.0, -1.0, 1.0)[0] == "WIN"
    high_fpr = {**eligible, "fp": 160, "tn": 3020}
    assert tune.f1(high_fpr) > tune.BAR_F1
    assert tune.verdict(high_fpr, 0.0, -1.0, 1.0)[0] == "KEEP_CURRENT"


def fixed_trial(monkeypatch, threshold):
    trial = {"trial": 0, "params": params(), "oof_f1": "2/3", "best_iterations": [1] * 5,
             "oof_point": {"threshold": threshold, "all_negative": threshold is None}}
    monkeypatch.setattr(tune, "tune", lambda *args, **kwargs: [trial])
    return trial


@pytest.mark.parametrize("threshold", [None, -100.0, 100.0])
def test_unusable_oof_cutoff_preserved_and_no_bundle(monkeypatch, tmp_path, threshold):
    fixed_trial(monkeypatch, threshold)
    result = tune.run(tune.SyntheticInputs(), tmp_path / "artifacts", tmp_path / "report", workers=1)
    assert result["verdict"] == "KEEP_CURRENT"
    assert result["lock"]["threshold_raw"] == threshold
    report = (tmp_path / "report").read_text()
    assert ("all-negative" if threshold is None else "outside the loader") in report
    assert f"Pooled OOF cutoff **{threshold!r}**" in report
    assert not list(tmp_path.rglob(tune.STEM + ".*"))


def test_lock_reservation_validation_single_pass_and_parity(monkeypatch, tmp_path):
    trial = fixed_trial(monkeypatch, 0.0)
    out, report = tmp_path / "artifacts", tmp_path / "report"
    real_app_margin = models.app_margin
    app_calls, scoring_calls = [], []
    original_confusion = tune.confusion
    original_probe = tune.trainer.write_probe
    probes = []

    class Inputs(tune.SyntheticInputs):
        def load_validation(self, lock_path, record_path):
            lock = json.loads(lock_path.read_bytes())
            assert lock["trial_sha256"] == models.sha256(tune.json_bytes(trial))
            assert lock["model_sha256"] == models.sha256((lock_path.parent / "refit.locked").read_bytes())
            assert record_path.read_text().strip() in report.read_text()
            return super().load_validation(lock_path, record_path)

    def app_margin(kind, estimator, v):
        app_calls.append(kind)
        return real_app_margin(kind, estimator, v)

    def confusion(y, raw, threshold):
        scoring_calls.append(threshold)
        return original_confusion(y, raw, threshold)

    def write_probe(*args):
        base = original_probe(*args)
        path = base.with_name(base.name + ".accept.json")
        assert json.loads(path.read_bytes())["probe"]
        probes.append(path)
        return base

    def unexpected(*args, **kwargs):
        pytest.fail("Validation used an optimiser instead of the locked OOF cutoff")

    monkeypatch.setattr(tune, "confusion", confusion)
    monkeypatch.setattr(models, "app_margin", app_margin)
    monkeypatch.setattr(tune.trainer, "write_probe", write_probe)
    monkeypatch.setattr(models, "operating_point", unexpected)
    monkeypatch.setattr(models, "best_f1_cutoff", unexpected)
    inputs = Inputs()
    result = tune.run(inputs, out, report, workers=1)
    assert app_calls == ["lightgbm"] and scoring_calls == [0.0]
    assert result["verdict"] == "WIN"
    base = out / tune.STEM
    meta = json.loads(base.with_suffix(".meta.json").read_bytes())
    assert meta["decision"]["at_threshold"] == result["validation"]
    assert meta["decision"]["threshold_raw"] == 0.0
    assert meta["build"]["refit_byte_identical"]
    assert meta["build"]["model_bytes"] < pm.MODEL_CAP
    parity = meta["build"]["parity"]
    assert parity["rows"] == 120 and parity["worker_peak_rss_mib"] < 1536
    for route in ("in_process", "spawned_worker"):
        assert parity[route] == {"max_abs_difference": 0.0, "threshold_flips": 0, "bitwise_equal": True}
    assert probes and all(not probe.parent.exists() for probe in probes)
    sidecar = base.with_suffix(".accept.json")
    assert not sidecar.exists()
    assert pm.load_bundle(base, recipe=recipe) is None
    sidecar.write_bytes(tune.json_bytes({"passed": True, "model_sha256": meta["model_sha256"], "test_only": True}))
    bundle = pm.load_bundle(base, recipe=recipe)
    _, v = inputs.side(37, 120)
    assert bundle is not None and bundle.threshold_raw == 0.0
    assert bundle.raw_scores(v).shape == (120,)


def test_validation_repeat_requires_reason_and_committed_matching_report(monkeypatch, tmp_path):
    out, report = tmp_path / "artifacts", tmp_path / "report"
    first = out / "attempt-000001"
    first.mkdir(parents=True)
    lock, record = first / "lock.json", first / "reservation.json"
    lock.write_text("locked")
    tune.reserve(lock, record, None)
    report.write_text(f"<!-- lv5a5-attempt {record.read_text().strip()} -->\n")
    with pytest.raises(models.HarnessError, match="--again"):
        tune.next_attempt(out, report, None, commit_root=tmp_path)
    head = b""
    monkeypatch.setattr(tune.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0, stdout=head))
    with pytest.raises(models.HarnessError, match="committed at HEAD"):
        tune.next_attempt(out, report, "owner reason", commit_root=tmp_path)
    head = report.read_bytes()
    assert tune.next_attempt(out, report, "owner reason", commit_root=tmp_path).name == "attempt-000002"
    record.write_text("{}")
    with pytest.raises(models.HarnessError, match="embedded"):
        tune.next_attempt(out, report, "owner reason", commit_root=tmp_path)


def test_validation_refused_without_lock_and_reservation(tmp_path):
    inputs = tune.SyntheticInputs()
    lock, record = tmp_path / "lock.json", tmp_path / "reservation.json"
    with pytest.raises(models.HarnessError, match="lock and attempt reservation"):
        inputs.load_validation(lock, record)
    lock.write_text("{}")
    with pytest.raises(models.HarnessError, match="lock and attempt reservation"):
        inputs.load_validation(lock, record)


@pytest.mark.parametrize("name", ["dev_test", "time_train", "time_validation", "time_dev_test", "final_holdout",
                                  "families", "validation"])
def test_a_only_file_guard_refuses_protected_memberships(tmp_path, name):
    folder = tmp_path / splits.BENCHMARK_DIR
    folder.mkdir(parents=True)
    file = folder / f"{name}.csv"
    file.write_text("synthetic")
    with models.guarded(tmp_path, guard=tune.AGuard(tmp_path)):
        with pytest.raises(models.ForbiddenRead):
            file.read_text()


def test_a_only_guard_refuses_real_messages_and_symlink_alias(tmp_path):
    with models.guarded(tmp_path, guard=tune.AGuard(tmp_path)):
        with pytest.raises(models.ForbiddenRead, match="data/real"):
            tune.AGuard(tmp_path).check(tmp_path / "data/real/test.csv", "r", 0)
    folder = tmp_path / splits.BENCHMARK_DIR
    folder.mkdir(parents=True)
    outside = tmp_path / "synthetic-outside"
    outside.write_text("synthetic")
    (folder / "train.csv").symlink_to(outside)
    with models.guarded(tmp_path, guard=tune.AGuard(tmp_path)):
        with pytest.raises(models.ForbiddenRead, match="registered paths"):
            (folder / "train.csv").read_text()


def test_folds_rebuilt_verified_and_mismatch_stops_before_tuning(monkeypatch, tmp_path):
    frame, _, plan = training()
    digest = models.sha256(models.fold_bytes(models.build_a_folds(frame)))
    path = tmp_path / "folds_A.csv"
    rebuilt, sha = tune.prepare_folds(frame, digest, path)
    assert sha == models.sha256(path.read_bytes()) == digest
    for got, want in zip(rebuilt, plan):
        np.testing.assert_array_equal(got["train"], want["train"])
        np.testing.assert_array_equal(got["test"], want["test"])
    assert tune.FOLD_SHA == "7f41b2662d2074e4313cc79f9b53afde3b95b915f18972fe330a750801663133"
    inputs = tune.SyntheticInputs()
    monkeypatch.setattr(inputs, "expected_fold_sha", "0" * 64)
    monkeypatch.setattr(tune, "tune", lambda *a, **k: pytest.fail("fit before verifying the fold digest"))
    with pytest.raises(models.StopForOwner, match="registered SHA-256"):
        tune.run(inputs, tmp_path / "build", tmp_path / "report", workers=1)
    assert not list((tmp_path / "build").glob("attempt-*"))


@pytest.fixture
def preflight_git(monkeypatch, tmp_path):
    prereg = tmp_path / tune.PREREG
    prereg.parent.mkdir(parents=True)
    prereg.write_text("synthetic preregistration\n")
    state = {"head": prereg.read_bytes(), "status": ""}

    def fake_run(args, *, cwd, **kwargs):
        assert cwd == tmp_path
        if args == ["git", "status", "--porcelain", "--untracked-files=no"]:
            return SimpleNamespace(stdout=state["status"])
        if args == ["git", "rev-parse", "HEAD"]:
            return SimpleNamespace(stdout="synthetic-head\n")
        assert args == ["git", "show", f"HEAD:{tune.PREREG}"]
        return SimpleNamespace(stdout=state["head"], returncode=0 if state["head"] else 128)

    monkeypatch.setattr(tune.subprocess, "run", fake_run)
    return state


@pytest.mark.parametrize(("change", "match"), [({"head": b""}, "committed at HEAD"),
                                               ({"status": " M requirements-dev.txt"}, "tracked tree is dirty"),
                                               ({}, "SHIELD_APK_DATA_ROOT is not set")])
def test_real_preflight_refusals(preflight_git, tmp_path, change, match):
    preflight_git.update(change)
    with pytest.raises((models.HarnessError, splits.DataRootError), match=match):
        tune.RealInputs(root=tmp_path, environ={})


def test_real_preflight_and_a_only_reads_with_synthetic_archives(preflight_git, monkeypatch, tmp_path):
    root = tmp_path / "input"
    worktree = tmp_path / "worktree"
    bundle = root / splits.BENCHMARK_DIR
    archive_dir = root / splits.KRONODROID_DIR
    bundle.mkdir(parents=True)
    archive_dir.mkdir(parents=True)
    manifest = worktree / "data/sources.yaml"
    manifest.parent.mkdir(parents=True)
    manifest_entries, prereg = [], []
    for label, source_name in enumerate(reversed(splits.FILES)):
        source_rows = pd.DataFrame(np.zeros((12, len(recipe.NAMES)), dtype=np.uint8), columns=recipe.NAMES)
        source_rows = source_rows.assign(Package=[f"fake.{label}.{i}" for i in range(len(source_rows))],
                                         MalFamily="fake" if label else "", Detection_Ratio=label,
                                         HighestModDate="1/1/2012", nr_permissions="0", total_perm="0")
        raw = source_rows.to_csv(index=False).encode()
        member = f"{source_name}.csv"
        archive = archive_dir / f"{source_name}.zip"
        with ZipFile(archive, "w") as zipped:
            zipped.writestr(member, raw)
        zip_sha, csv_sha = models.sha256(archive.read_bytes()), models.sha256(raw)
        manifest_entries.append({"name": f"kronodroid_{source_name}", "member": member,
                                 "sha256": zip_sha, "csv_sha256": csv_sha})
        prereg.append(f"| {'Malware' if label else 'Benign'} | `{zip_sha}` | `{csv_sha}` |")
    manifest.write_text(yaml.safe_dump(manifest_entries))
    for side, rows in (("train", range(10)), ("validation", range(10, 12))):
        frame = pd.DataFrame((f"{name}.csv", i, label * 100 + i)
                             for label, name in enumerate(splits.FILES) for i in rows)
        frame.columns = ["file", "row_index", "group_id"]
        raw = frame.to_csv(index=False).encode()
        (bundle / f"{side}.csv").write_bytes(raw)
        prereg.append(f"| `{side}.csv` | `{models.sha256(raw)}` |")
    prereg_path = worktree / "fixture-prereg.md"
    prereg_path.write_text("\n".join(prereg))
    monkeypatch.setattr(splits, "PREREG", prereg_path)
    monkeypatch.setattr(splits, "ROOT", worktree)
    monkeypatch.setattr(splits, "INPUT", splits.INPUT)
    monkeypatch.setattr(splits, "OUTPUT", splits.OUTPUT)
    monkeypatch.setattr(models, "verify_amendment", lambda: None)
    (worktree / "requirements.txt").write_bytes((tune.ROOT / "requirements.txt").read_bytes())
    inputs = tune.RealInputs(root=tmp_path, environ={splits.DATA_ROOT_ENV: str(root)})
    assert inputs.provenance["prereg_sha256"] == models.sha256(preflight_git["head"])
    assert set(inputs.provenance["membership_sha256"]) == {"train", "validation"}
    assert len(inputs.provenance["source_sha256"]) == 2
    train, x = inputs.load_train()
    assert (len(train), x.shape) == (20, (20, len(recipe.NAMES)))
    assert len(inputs.guard.opened) == 4
    assert not any("validation" in name for name, _ in inputs.guard.opened)
    attempt = tmp_path / "attempt-000001"
    attempt.mkdir()
    lock, record = attempt / "lock.json", attempt / "reservation.json"
    with pytest.raises(models.HarnessError, match="lock and attempt reservation"):
        inputs.load_validation(lock, record)
    lock.write_text("{}")
    tune.reserve(lock, record, None)
    validation, _ = inputs.load_validation(lock, record)
    assert len(validation) == 4
    with pytest.raises(models.ForbiddenRead, match="fresh reservation"):
        inputs.load_validation(lock, record)
    assert len([name for name, _ in inputs.guard.opened if "validation" in name]) == 1
