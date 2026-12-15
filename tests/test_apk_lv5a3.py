"""Lv5a-3 trainer checks on synthetic data only (design sections 6, 7, 10, 12.1 D8-D11; amendment 1).

No test reads the real KronoDroid data, a dev-test or the final holdout, and none needs SHIELD_APK_DATA_ROOT.
"""
from fractions import Fraction
import hashlib
import importlib.util
import itertools
import json
import math
from pathlib import Path
import shutil
import warnings

import numpy as np
import pandas as pd
import pytest

import apk_lv5_train as trainer
import apk_models as models
import apk_splits as splits
from shield.apps import features_v2, permission_model as pm

ROOT = Path(__file__).resolve().parents[1]
QUIET = dict(log=lambda message: None)
BUNDLE_SUFFIXES = (".skops", ".lgbm.txt", ".meta.json", ".accept.json")


def _load_trainer_script():
    spec = importlib.util.spec_from_file_location("apk_lv5_fit", ROOT / "scripts/apk_lv5_fit.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _bundle_files(folder):
    folder = Path(folder)
    return sorted(p.name for p in folder.glob("*") if p.name.endswith(BUNDLE_SUFFIXES)) if folder.exists() else []


@pytest.fixture(autouse=True)
def _no_real_data(monkeypatch):
    assert splits.DATA_ROOT_ENV not in __import__("os").environ, "Lv5a-3 tests never run with the data root set"
    monkeypatch.delenv(models.HOLDOUT_ENV, raising=False)


@pytest.fixture(scope="module")
def full_run(tmp_path_factory):
    """One complete synthetic run: tuning, refits, thresholds, bundles with loader parity in a spawned worker."""
    out = tmp_path_factory.mktemp("lv5a3") / "models"
    inputs = trainer.SyntheticInputs(rows=900, trials_per_model=3)
    summary = trainer.run(inputs, out, draws=40, **QUIET)
    return inputs, out, summary


def _seed_cache(source, target):
    target.mkdir(parents=True, exist_ok=True)
    for path in Path(source).glob("cv_*.json"):
        shutil.copy(path, target / path.name)


def _refit_scores(inputs, summary, protocol, name):
    train, x = inputs.data[protocol]["train"]
    _, v = inputs.data[protocol]["validation"]
    best = {m: summary["tuning"][f"{protocol}/{m}"]["best_trial"] for m in models.MODEL_TYPES}
    estimator = trainer.fit_locked(name, inputs.trials, best, x, train.label.to_numpy())
    return trainer.locked_scores(name, estimator, v)


# Trial selection (OD3, D11) --------------------------------------------------------------------------------

def _fake_parity(*args, **kwargs):
    return {"route": "stub", "rows": 0, "in_process": {"max_abs_difference": 0.0, "threshold_flips": 0},
            "spawned_worker": {"max_abs_difference": 0.0, "threshold_flips": 0},
            "worker_peak_rss_mib": 0.0, "worker_headroom_mib": trainer.WATCHDOG_MIB}


def test_trial_selection_uses_only_training_side_cross_validation(tmp_path, monkeypatch):
    """Flipping every validation label reverses validation ROC AUC, so validation would pick another trial;
    the selection, the CV values and the load order must not move."""
    from sklearn.metrics import roc_auc_score

    monkeypatch.setattr(trainer, "parity_check", _fake_parity)
    cached = {}
    for flip in (False, True):
        inputs = trainer.SyntheticInputs(rows=600, trials_per_model=3, flip_validation=flip)
        try:
            trainer.run(inputs, tmp_path / str(flip), draws=10, **QUIET)
        except models.StopForOwner:
            pass                       # inverted validation labels may stop at the cutoff rule, after tuning
        assert inputs.requested == ["train", "time_train", "validation", "time_validation"]   # D11 order
        cached[flip] = {}
        for path in sorted((tmp_path / str(flip)).glob("cv_*.json")):
            result = json.loads(path.read_text())["result"]
            result.pop("seconds")
            cached[flip][path.name] = result
    assert len(cached[False]) == 6 and cached[False] == cached[True]

    plain = trainer.SyntheticInputs(rows=600, trials_per_model=3)
    differs = []
    for protocol in ("A", "B"):
        train, x = plain.data[protocol]["train"]
        val, v = plain.data[protocol]["validation"]
        for model in models.MODEL_TYPES:
            chosen = cached[False][f"cv_{protocol}_{model}.json"]["best_trial"]
            assert chosen == models.select_best(cached[False][f"cv_{protocol}_{model}.json"]["trials"])
            aucs = {}
            for trial in plain.trials["trials"][model]:
                estimator = models.fit_estimator(model, models.make_estimator(model, trial, plain.trials["fixed"][model]),
                                                 x, train.label)
                aucs[trial["trial"]] = roc_auc_score(val.label, models.raw_margin(model, estimator, v))
            winners = {max(aucs, key=lambda t: (aucs[t], -t)), max(aucs, key=lambda t: (1 - aucs[t], -t))}
            differs.append(any(w != chosen for w in winners))
    assert any(differs), "the synthetic case must contain a model whose validation winner differs from CV"


def test_exact_cv_tie_goes_to_the_lower_trial_number():
    results = [models.trial_result(t, v) for t, v in ((3, [0.9] * 5), (1, [0.8] * 5), (2, [0.9] * 5), (4, [0.7] * 5))]
    assert models.select_best(results) == 2
    assert models.ranks(results, "mean") == {2: 1, 3: 2, 1: 3, 4: 4}
    assert models.select_best([models.trial_result(5, [0.5] * 5), models.trial_result(6, [0.5000000001] * 5)]) == 6


def test_sensitivity_readout_reports_ranks_without_cross_fold_rows():
    results = [models.trial_result(1, [0.9] * 5, [0.7] * 5), models.trial_result(2, [0.8] * 5, [0.95] * 5)]
    readout = models.sensitivity_readout(results)
    assert readout["selected"] == 1 and readout["selected_sensitivity"] == 2
    assert [(r["rank"], r["rank_sensitivity"], r["rank_change"]) for r in readout["rows"]] == [(1, 2, -1), (2, 1, 1)]


def test_cv_plan_counts_cross_fold_packages_and_keeps_validation_out():
    inputs = trainer.SyntheticInputs(rows=600, trials_per_model=1)
    train, _ = inputs.load_train("A")
    plan, info = models.cv_plan("A", inputs.folds("A", train), train)
    assert info["cross_fold_rows"] > 0 and info["cross_fold_packages"] > 0
    assert sum(len(p["test"]) for p in plan) == len(train)
    assert sum(len(p["test"]) - len(p["sensitivity"]) for p in plan) == info["cross_fold_rows"]
    train_b, _ = inputs.load_train("B")
    folds_b = inputs.folds("B", train_b)
    plan_b, info_b = models.cv_plan("B", folds_b, train_b)
    excluded = set(np.flatnonzero(folds_b.in_cv.eq(0).to_numpy()))
    assert info_b["excluded_rows"] == len(excluded)
    for part in plan_b:
        assert not excluded & set(part["train"]) and not excluded & set(part["test"])
        assert folds_b.block.to_numpy()[part["train"]].max() < folds_b.block.to_numpy()[part["test"]].min()
    assert inputs.requested == ["train", "time_train"]


def test_cv_results_do_not_depend_on_the_number_of_workers():
    inputs = trainer.SyntheticInputs(rows=400, trials_per_model=2)
    train, x = inputs.load_train("A")
    plan, _ = models.cv_plan("A", inputs.folds("A", train), train)
    progress = trainer.Progress([("A", "lightgbm", 10)], lambda message: None)
    runs = [trainer.cross_validate("lightgbm", "A", inputs.trials["trials"]["lightgbm"], inputs.trials["fixed"]["lightgbm"],
                                   x, train.label.to_numpy(), plan, workers=w, progress=progress, block=0)
            for w in (1, 2)]
    for result in runs:
        result.pop("seconds")
    assert runs[0] == runs[1]


def test_lr_penalty_mapping_self_check():
    trials = models.draw_trials()
    assert models.check_lr_penalty_mapping(trials["trials"]["lr"], trials["fixed"]["lr"]) == list(range(1, 31))


def test_lr_penalty_mapping_self_check_stops_on_a_wrong_mapping(monkeypatch):
    monkeypatch.setattr(models, "LR_L1_RATIO", {"l1": 0.0, "l2": 1.0})
    trials = models.draw_trials()
    with pytest.raises(models.StopForOwner, match="l1_ratio mapping differs"):
        models.check_lr_penalty_mapping(trials["trials"]["lr"], trials["fixed"]["lr"])


def test_hgb_early_stopping_stays_off():
    trial = models.draw_trials()["trials"]["hgb"][0]
    assert models.make_estimator("hgb", trial, models.HGB_FIXED).early_stopping is False
    with pytest.raises(models.HarnessError, match="early stopping"):
        models.make_estimator("hgb", trial, {**models.HGB_FIXED, "early_stopping": "auto"})


# Thresholds (OD8, P:70) and designation (OD2) -------------------------------------------------------------

def _reference_best_f1(y, s):
    best = None
    for t in sorted(set(s), reverse=True):
        tp = sum(1 for a, b in zip(y, s) if b >= t and a == 1)
        fp = sum(1 for a, b in zip(y, s) if b >= t and a == 0)
        f1 = Fraction(2 * tp, 2 * tp + fp + sum(y) - tp)
        if best is None or f1 > best[1]:
            best = (t, f1)
    return best


def test_best_f1_cutoff_takes_the_higher_cutoff_on_equal_f1():
    cutoff = models.best_f1_cutoff([1, 0, 0, 1], [4.0, 3.0, 2.0, 1.0])
    assert cutoff["threshold"] == 4.0 and cutoff["f1_fraction"] == Fraction(2, 3)
    assert (cutoff["tp"], cutoff["fp"], cutoff["fn"], cutoff["tn"]) == (1, 0, 1, 2)
    rng = np.random.default_rng(3)
    for _ in range(200):
        n = int(rng.integers(2, 30))
        y = rng.integers(0, 2, n)
        if 0 < y.sum() < n:
            s = rng.integers(0, 6, n).astype(float)
            reference = _reference_best_f1(list(y), list(s))
            got = models.best_f1_cutoff(y, s)
            assert (got["threshold"], got["f1_fraction"]) == reference


def _reference_point(y, s, numerator, denominator):
    positives, negatives = sum(y), len(y) - sum(y)
    best = (Fraction(0), Fraction(0), math.inf)
    for t in set(s):
        tp = sum(1 for a, b in zip(y, s) if b >= t and a == 1)
        fp = sum(1 for a, b in zip(y, s) if b >= t and a == 0)
        if Fraction(fp, negatives) > Fraction(numerator, denominator):
            continue
        key = (Fraction(tp, positives), -Fraction(fp, negatives), t)
        if key > (best[0], -best[1], best[2]):
            best = (Fraction(tp, positives), Fraction(fp, negatives), t)
    return best


def test_operating_points_follow_the_registered_rule():
    # In score order: P N P N N ... with 40 negatives. At 5% (2 FP allowed) recall 1.0 is reached at FP 1 and FP 2;
    # the lower FPR wins. At 1% (0 FP allowed) only the first positive is kept.
    y = [1, 0, 1] + [0] * 39
    s = list(range(len(y), 0, -1))
    five = models.operating_point(y, s, "5%")
    assert (five["threshold"], five["tp"], five["fp"]) == (40.0, 2, 1) and not five["all_negative"]
    one = models.operating_point(y, s, "1%")
    assert (one["threshold"], one["tp"], one["fp"]) == (42.0, 1, 0)
    # The top score is benign: no threshold stays within 1% of 40 negatives, so the all-negative point is chosen.
    benign_top = models.operating_point([0, 1, 1] + [0] * 39, s, "1%")
    assert benign_top["all_negative"] and benign_top["threshold"] is None and benign_top["recall"] == 0
    # The ceiling is inclusive and exact: 1 FP of 100 negatives is 1%.
    exact = models.operating_point([0, 1] + [0] * 99, list(range(101, 0, -1)), "1%")
    assert (exact["tp"], exact["fp"], exact["fpr"]) == (1, 1, 0.01)
    rng = np.random.default_rng(5)
    for _ in range(150):
        n = int(rng.integers(5, 60))
        yy = rng.integers(0, 2, n)
        if 0 < yy.sum() < n:
            ss = rng.integers(0, 8, n).astype(float)
            for ceiling, (num, den) in models.CEILINGS.items():
                ref = _reference_point(list(yy), list(ss), num, den)
                got = models.operating_point(yy, ss, ceiling)
                assert (got["recall"], got["fpr"], math.inf if got["threshold"] is None else got["threshold"]) == (
                    float(ref[0]), float(ref[1]), ref[2])


def test_operating_point_agrees_with_the_registered_roc_curve_selection():
    from sklearn.metrics import roc_curve

    rng = np.random.default_rng(9)
    y = rng.integers(0, 2, 500)
    s = np.round(rng.normal(size=500) + y, 1)
    fpr, recall, thresholds = roc_curve(y, s, drop_intermediate=False)
    for ceiling, value in (("1%", 0.01), ("5%", 0.05)):
        allowed = np.flatnonzero(fpr <= value)
        expected = thresholds[allowed[np.argmax(recall[allowed])]]
        got = models.operating_point(y, s, ceiling)["threshold"]
        assert (math.inf if got is None else got) == expected


def test_reselection_uses_the_all_negative_point_when_zero_recall_costs_a_false_positive():
    y = np.array([0, 0, 1] + [0] * 98)
    scores = np.arange(len(y), 0, -1, dtype=float)
    curve = trainer._weighted_curve(trainer._prepare(y, scores), np.ones(len(y), dtype=int))
    _, tp, fp, _, negatives = curve
    assert negatives == 100 and (tp[0], fp[0], tp[1], fp[1]) == (0, 1, 0, 2)
    point = models.operating_point(y, scores, "1%")
    assert point["all_negative"] and point["threshold"] is None
    assert trainer._reselect_point(curve, "1%") == math.inf


def test_reselection_matches_operating_points_on_seeded_weighted_samples():
    rng = np.random.default_rng(4826)
    zero_recall_with_fp = 0
    for _ in range(600):
        n = int(rng.integers(25, 156))
        y = np.r_[0, 1, rng.integers(0, 2, n - 2)]
        scores = rng.integers(0, n // 2, n).astype(float)
        weights = np.r_[1, 1, rng.integers(0, 4, n - 2)]
        curve = trainer._weighted_curve(trainer._prepare(y, scores), weights)
        _, tp, fp, _, negatives = curve
        for ceiling, (numerator, denominator) in models.CEILINGS.items():
            allowed = fp * denominator <= numerator * negatives
            if np.any(allowed & (fp > 0)) and not np.any(allowed & (tp > 0)):
                zero_recall_with_fp += 1
            point = models.operating_point(np.repeat(y, weights), np.repeat(scores, weights), ceiling)
            expected = math.inf if point["all_negative"] else point["threshold"]
            assert trainer._reselect_point(curve, ceiling) == expected
    assert zero_recall_with_fp > 0


def test_designation_by_exact_f1_then_ap_then_roc():
    c = lambda f1, ap, roc: {"f1_fraction": f1, "ap": ap, "roc": roc}
    assert models.designate({"lr": c(Fraction(9, 10), 0.5, 0.5), "hgb": c(Fraction(8, 10), 0.9, 0.9),
                             "lightgbm": c(Fraction(7, 10), 0.9, 0.9)})["designated"] == "lr"
    near = models.designate({"lr": c(Fraction(1, 3), 0.9, 0.9), "hgb": c(Fraction(333333, 1000000), 0.95, 0.95),
                             "lightgbm": c(Fraction(0), 0.0, 0.0)})
    assert near["designated"] == "lr" and near["decided_by"] == "f1"          # exact ratios, no tolerance
    by_ap = models.designate({"lr": c(Fraction(2, 6), 0.8, 0.99), "hgb": c(Fraction(1, 3), 0.9, 0.5),
                              "lightgbm": c(Fraction(1, 4), 1.0, 1.0)})
    assert (by_ap["designated"], by_ap["decided_by"]) == ("hgb", "ap")
    assert by_ap["margins"]["lr"]["f1_margin"] == 0.0 and by_ap["margins"]["lightgbm"]["f1_margin_exact"] == "1/12"
    by_roc = models.designate({"lr": c(Fraction(1, 3), 0.9, 0.7), "hgb": c(Fraction(1, 3), 0.9, 0.8),
                               "lightgbm": c(Fraction(1, 3), 0.8, 0.99)})
    assert (by_roc["designated"], by_roc["decided_by"]) == ("hgb", "roc")


def test_designation_stops_on_an_exact_tie():
    tie = {"f1_fraction": Fraction(1, 2), "ap": 0.9, "roc": 0.95}
    with pytest.raises(models.StopForOwner, match="owner decides"):
        models.designate({"lr": dict(tie), "hgb": dict(tie), "lightgbm": {**tie, "roc": 0.5}})
    with pytest.raises(models.StopForOwner, match="between lightgbm, lr;"):
        models.designate({"lr": dict(tie), "hgb": {**tie, "ap": 0.1}, "lightgbm": dict(tie)})


def test_cutoff_at_the_minimum_or_constant_scores_stops():
    y, s = [1, 1, 0, 1], [4.0, 3.0, 2.0, 1.0]
    cutoff = models.best_f1_cutoff(y, s)
    assert cutoff["threshold"] == 1.0                                  # flag-everything has the best F1 here
    with pytest.raises(models.StopForOwner, match="equals the minimum"):
        models.check_cutoff_not_minimum("A test", y, s, cutoff)
    constant = [0.25] * 4
    with pytest.raises(models.StopForOwner, match="1 distinct values"):
        models.check_cutoff_not_minimum("A test", y, constant, models.best_f1_cutoff(y, constant))
    fine = models.best_f1_cutoff([1, 0, 0, 1], [4.0, 3.0, 2.0, 1.0])
    assert models.check_cutoff_not_minimum("A test", [1, 0, 0, 1], [4.0, 3.0, 2.0, 1.0], fine) == {
        "validation_raw_min": 1.0, "validation_raw_max": 4.0}


def test_constant_validation_scores_stop_the_run_with_no_bundle(tmp_path, monkeypatch, full_run):
    _, fixture_out, _ = full_run
    out = tmp_path / "models"
    _seed_cache(fixture_out, out)
    original = trainer.locked_scores
    monkeypatch.setattr(trainer, "locked_scores",
                        lambda name, est, x: np.zeros(len(x)) if name == "hgb" else original(name, est, x))
    with pytest.raises(models.StopForOwner, match="A hgb: best-F1 cutoff"):
        trainer.run(trainer.SyntheticInputs(rows=900, trials_per_model=3), out, draws=10, **QUIET)
    assert _bundle_files(out) == [] and not list(out.glob(".staging*"))


# Calibration (OD7) ---------------------------------------------------------------------------------------

def test_platt_never_changes_a_verdict_or_threshold(tmp_path, monkeypatch, full_run):
    inputs, fixture_out, summary = full_run
    out = tmp_path / "models"
    _seed_cache(fixture_out, out)
    monkeypatch.setattr(trainer, "parity_check", _fake_parity)
    monkeypatch.setattr(models, "platt_fit", lambda scores, y: {"a": -7.0, "b": 123.0})   # absurd, even inverted
    other = trainer.run(trainer.SyntheticInputs(rows=900, trials_per_model=3), out, draws=40, **QUIET)
    assert other["calibration"]["A/lr"]["a"] == -7.0 != summary["calibration"]["A/lr"]["a"]
    for key in ("best_f1_A", "operating_points", "designation"):
        assert other[key] == summary[key]
    assert other["coverage"] == summary["coverage"]
    for stem, bundle in other["bundles"].items():
        meta = json.loads((out / (stem + ".meta.json")).read_text())
        fixture_meta = json.loads((fixture_out / (stem + ".meta.json")).read_text())
        assert meta["decision"] == fixture_meta["decision"]
        if stem.endswith("lightgbm"):              # skops archives carry zip timestamps; LightGBM text does not
            assert bundle["model_sha256"] == summary["bundles"][stem]["model_sha256"]


def test_cross_fitted_calibration_measures_on_the_other_half():
    rng = np.random.default_rng(1)
    groups = np.repeat(np.arange(100), 3)
    y = rng.integers(0, 2, 300)
    scores = y * 2.0 + rng.normal(size=300)
    result = models.cross_fitted_calibration(scores, y, groups)
    assert sum(r["rows"] for r in result["reliability_cross_fitted"]) == 300
    assert result["halves_units"] == [50, 50] and 0 <= result["ece_cross_fitted"] < 0.2
    assert models.platt_fit(scores, y)["a"] > 0


# Bundles, loader parity, eligibility (10.1-10.4, OD1, OD13) ---------------------------------------------

def test_full_run_locks_every_model_with_parity_determinism_and_memory(full_run):
    inputs, out, summary = full_run
    assert summary["verdict"] == "LOCKED"
    assert set(summary["bundles"]) == {f"{p}_{n}" for p in ("A", "B") for n in trainer.LOCKED}
    for stem, bundle in summary["bundles"].items():
        for where in ("in_process", "spawned_worker"):
            assert bundle["parity"][where]["max_abs_difference"] == 0.0
            assert bundle["parity"][where]["threshold_flips"] == 0 and bundle["parity"][where]["bitwise_equal"]
        assert bundle["determinism"]["raw_scores_identical"]
        if stem.endswith("lightgbm"):
            assert bundle["determinism"]["model_bytes_identical"]
        assert 0 < bundle["parity"]["worker_peak_rss_mib"] < trainer.WATCHDOG_MIB
        for name in (bundle["model_file"], stem + ".meta.json"):
            digest = hashlib.sha256((out / name).read_bytes()).hexdigest()
            assert (out / (name + ".sha256")).read_text() == f"{digest}  {name}\n"
        assert json.loads((out / (stem + ".meta.json")).read_text())["model_sha256"] == bundle["model_sha256"]
    assert not list(out.glob("*.accept.json")), "Lv5a-3 never writes an acceptance record"
    assert not list(out.glob(".staging*"))


def test_app_eligible_only_on_the_designated_a_model(full_run):
    _, out, summary = full_run
    designated = summary["designation"]["designated"]
    for stem in summary["bundles"]:
        meta = json.loads((out / (stem + ".meta.json")).read_text())
        assert meta["app_eligible"] is (stem == f"A_{designated}")
        assert meta["final_holdout_eligible"] is (stem in {f"A_{designated}", "A_baseline_count", "A_baseline_recipe"})
        if stem.startswith("B_"):
            assert meta["app_eligible"] is False and meta["decision"]["threshold_raw"] is None
    # Without an acceptance record the app's loader refuses even the designated bundle.
    assert pm.load_bundle(out / f"A_{designated}", recipe=features_v2) is None


@pytest.mark.parametrize("model_type", models.MODEL_TYPES)
def test_bundles_round_trip_through_the_lv5a1_loader(model_type, full_run, tmp_path):
    """Each model type, A and B: a copy with a test-only acceptance record loads through pm.load_bundle and
    scores the validation rows exactly as a fresh in-memory refit does (parity 0, zero flips)."""
    inputs, out, summary = full_run
    for protocol in ("A", "B"):
        stem = f"{protocol}_{model_type}"
        bundle = summary["bundles"][stem]
        meta = json.loads((out / (stem + ".meta.json")).read_text())
        expected = _refit_scores(inputs, summary, protocol, model_type)
        decision = meta["decision"]
        assert decision["validation_raw_min"] == float(np.min(expected))
        assert decision["validation_raw_max"] == float(np.max(expected))
        if protocol == "A":
            assert decision["validation_raw_min"] < decision["threshold_raw"] <= decision["validation_raw_max"]
            assert decision["threshold_raw"] == summary["best_f1_A"][model_type]["threshold"]
        assert meta["library_version"] == __import__("importlib.metadata").metadata.version(meta["library"])
        assert meta["recipe"]["names"] == list(features_v2.NAMES)
        base = tmp_path / stem
        shutil.copy(out / bundle["model_file"], base.with_name(base.name + bundle["model_file"][len(stem):]))
        threshold = decision["threshold_raw"] if protocol == "A" else decision["validation_raw_max"]
        probe = {**meta, "protocol": "A", "app_eligible": True, "decision": {**decision, "threshold_raw": threshold}}
        base.with_name(base.name + ".meta.json").write_text(json.dumps(probe))
        base.with_name(base.name + ".accept.json").write_text(json.dumps(
            {"passed": True, "model_sha256": bundle["model_sha256"]}))
        loaded = pm.load_bundle(base, recipe=features_v2)
        assert loaded is not None and loaded.model_type == model_type
        v = inputs.data[protocol]["validation"][1]
        if model_type == "lr":       # the app's call: one manifest row per raw_scores call (PermissionModel.score)
            got = np.array([loaded.raw_scores([row.tolist()])[0] for row in v])
        else:
            got = loaded.raw_scores(v)
        np.testing.assert_array_equal(got, expected)
        assert np.max(np.abs(got - expected)) == 0
        assert ((got >= threshold) == (expected >= threshold)).all()


def test_loader_refusal_stops_naming_the_check_and_writes_no_bundle(tmp_path, monkeypatch, full_run):
    _, fixture_out, _ = full_run
    out = tmp_path / "models"
    _seed_cache(fixture_out, out)
    narrowed = {node for node in pm._SKOPS_HGB_NODES if node[1] != pm._TREE_PREDICTOR}
    monkeypatch.setattr(pm, "_SKOPS_HGB_NODES", narrowed)
    with pytest.raises(models.StopForOwner, match=r"loader refused A_hgb: ValueError: Unexpected skops type\..*"
                                                   r"TreePredictor"):
        trainer.run(trainer.SyntheticInputs(rows=900, trials_per_model=3), out, draws=10, **QUIET)
    assert _bundle_files(out) == [] and not list(out.glob(".staging*"))
    assert not (out / "lv5a3_summary.json").exists()


@pytest.mark.parametrize("failure", ["parity", "determinism", "memory"])
def test_build_check_failures_stop_with_no_bundle(failure, tmp_path, monkeypatch, full_run):
    _, fixture_out, _ = full_run
    out = tmp_path / "models"
    _seed_cache(fixture_out, out)
    if failure == "parity":
        original = trainer._probe_scores
        monkeypatch.setattr(trainer, "_probe_scores", lambda kind, base, rows: (
            None if (s := original(kind, base, rows)) is None else s + (1e-12 if "B_lightgbm" in str(base) else 0)))
        match = "Parity difference for B_lightgbm"
    elif failure == "determinism":
        calls = {"n": 0}
        original = trainer.fit_locked

        def drifting(name, *args):
            estimator = original(name, *args)
            if name == "lr":
                calls["n"] += 1
                if calls["n"] > 2:                     # the two locked refits pass; the second fit drifts
                    estimator.intercept_ = estimator.intercept_ + 1e-9
            return estimator

        monkeypatch.setattr(trainer, "fit_locked", drifting)
        match = "Determinism difference for A_lr"
    else:
        monkeypatch.setattr(trainer, "WATCHDOG_MIB", 1.0)
        match = "above the 1 MiB watchdog"
    with pytest.raises(models.StopForOwner, match=match):
        trainer.run(trainer.SyntheticInputs(rows=900, trials_per_model=3), out, draws=10, **QUIET)
    assert _bundle_files(out) == [] and not list(out.glob(".staging*"))


def test_two_fits_from_scratch_are_identical(full_run):
    inputs, _, summary = full_run
    train, x = inputs.data["A"]["train"]
    best = {m: summary["tuning"][f"A/{m}"]["best_trial"] for m in models.MODEL_TYPES}
    for name in models.MODEL_TYPES:
        first = trainer.fit_locked(name, inputs.trials, best, x, train.label.to_numpy())
        second = trainer.fit_locked(name, inputs.trials, best, x, train.label.to_numpy())
        v = inputs.data["A"]["validation"][1]
        assert trainer.locked_scores(name, first, v).tobytes() == trainer.locked_scores(name, second, v).tobytes()
        if name == "lightgbm":
            assert trainer.serialise(name, first)[0] == trainer.serialise(name, second)[0]


# Run 1 parity stop (reports/apk_lv5_run_log.md): validation scores in the app's route ----------------------

def _real_route_sides(seed=29, train_per_file=2000, val_per_file=750):
    """Synthetic rows read through the real load route (apk_models._select over parsed CSV bytes), so the bit
    matrices have that route's memory layout (F-ordered uint8). Two columns are constant 0, like READ_VOICEMAIL."""
    import io

    rng = np.random.default_rng(seed)
    names = list(features_v2.NAMES)
    p_b = rng.uniform(0.01, 0.3, len(names))
    p_m = np.clip(p_b + rng.normal(0, 0.15, len(names)), 0.005, 0.95)
    p_b[[5, 40]] = p_m[[5, 40]] = 0
    dtypes = {**{c: np.uint8 for c in names}, **{c: str for c in models.META_COLUMNS}}
    sources = {}
    for member, label, p in (("real_malware_v1.csv", 1, p_m), ("real_legitimate_v1.csv", 0, p_b)):
        frame = pd.DataFrame((rng.random((train_per_file + val_per_file, len(names))) < p).astype(np.uint8),
                             columns=names)
        for column in models.META_COLUMNS:
            frame[column] = "x"
        frame["Detection_Ratio"], frame["MalFamily"] = ("3", "fam") if label else ("0", "")
        raw = frame.to_csv(index=False).encode()
        sources[member] = (pd.read_csv(io.BytesIO(raw), usecols=[*names, *models.META_COLUMNS], dtype=dtypes,
                                       keep_default_na=False), None)

    def side(lo, hi):
        files = np.repeat(list(sources), hi - lo)
        order = rng.permutation(len(files))
        membership = pd.DataFrame({"file": files[order], "row_index": np.tile(np.arange(lo, hi), 2)[order],
                                   "group_id": np.arange(len(files))})
        frame, x = models._select(membership, sources)
        return frame.label.to_numpy(), x

    return side(0, train_per_file), side(train_per_file, train_per_file + val_per_file)


def _probe_meta(threshold, scores):
    from importlib.metadata import version

    return {"model_type": "lr", "model_format": "skops", "library": "scikit-learn",
            "library_version": version("scikit-learn"),
            "recipe": {"version": features_v2.RECIPE_VERSION, "hash": features_v2.RECIPE_HASH,
                       "names": list(features_v2.NAMES), "full_names": [f["full_name"] for f in features_v2.FEATURES]},
            "decision": {"threshold_raw": threshold, "validation_raw_min": float(np.min(scores)),
                         "validation_raw_max": float(np.max(scores))}}


def _manifest(row):
    """What the app's PermissionModel.score reads: a manifest with the row's permissions."""
    from types import SimpleNamespace

    return SimpleNamespace(permissions=[f["full_name"] for f, bit in zip(features_v2.FEATURES, row) if bit])


def test_run1_lr_cutoff_row_is_scored_the_same_by_the_app(tmp_path):
    """Run 1 reproduced with the real libraries on synthetic rows read through the real load route.

    Old route (the trainer's batch decision_function on a C-ordered copy): labels are crafted so that the OD8
    cutoff is exactly the batch score of a row that the app's loader scores in the last bit lower. That row
    flips, the app does not flag the row the cutoff was chosen on, and parity stops. New route (locked_scores,
    one row per call as PermissionModel.score): the app reproduces every validation score and every verdict."""
    (y_train, x), (_, v) = _real_route_sides()
    assert v.dtype == np.uint8 and v.flags.f_contiguous and not v.flags.c_contiguous
    trial = models.draw_trials()["trials"]["lr"][28]
    assert trial["trial"] == 29 and trial["penalty"] == "l1"
    estimator = models.fit_estimator("lr", models.make_estimator("lr", trial, models.LR_FIXED), x, y_train)
    raw, suffix = trainer.serialise("lr", estimator)
    eligible = v.sum(axis=1) >= 2

    old = models.raw_margin("lr", estimator, v)
    (tmp_path / "old").mkdir()
    loaded = pm.load_bundle(trainer.write_probe(tmp_path / "old", "A_lr", raw, suffix,
                                                _probe_meta(float(np.median(old)), old)), recipe=features_v2)
    app = np.array([loaded.raw_scores([r.tolist()])[0] for r in v])      # the app's call, one row at a time
    lower = np.flatnonzero((app < old) & eligible & (old > old.min()) & (old < old.max()))
    new = trainer.locked_scores("lr", estimator, v)
    assert new.tobytes() == app.tobytes()
    if len(lower):                                    # the old route's difference exists on this BLAS: reproduce it
        row = lower[len(lower) // 2]
        y = (old >= old[row]).astype(int)                                 # crafted: F1 = 1 exactly at old[row]
        cutoff_old = models.best_f1_cutoff(y, old)["threshold"]
        assert cutoff_old == old[row]
        assert int(((app >= cutoff_old) != (old >= cutoff_old)).sum()) >= 1
        (tmp_path / "old_app").mkdir()
        loaded = pm.load_bundle(trainer.write_probe(tmp_path / "old_app", "A_lr", raw, suffix,
                                                    _probe_meta(cutoff_old, old)), recipe=features_v2)
        assert loaded.score(_manifest(v[row])) is False                   # the app misses the cutoff row itself
        (tmp_path / "old_parity").mkdir()
        with pytest.raises(models.StopForOwner, match=r"Parity difference for A_lr \(in_process\)"):
            trainer.parity_check("A_lr", "lr", raw, suffix, _probe_meta(cutoff_old, old), v, old, [cutoff_old],
                                 tmp_path / "old_parity", shipped_threshold=cutoff_old)
    else:                                             # nothing to reproduce; the new-route assertions below still run
        warnings.warn("old-route half not applicable: this BLAS gives the same last bit on every route")
        row = np.flatnonzero(eligible & (new == np.sort(new[eligible])[int(eligible.sum()) // 2]))[0]
        y = (new >= new[row]).astype(int)
    cutoff = models.best_f1_cutoff(y, new)["threshold"]
    (tmp_path / "new").mkdir()
    parity = trainer.parity_check("A_lr", "lr", raw, suffix, _probe_meta(cutoff, new), v, new, [cutoff],
                                  tmp_path / "new", shipped_threshold=cutoff)
    for where in ("in_process", "spawned_worker"):
        assert parity[where] == {"max_abs_difference": 0.0, "threshold_flips": 0, "bitwise_equal": True}
    (tmp_path / "app").mkdir()
    loaded = pm.load_bundle(trainer.write_probe(tmp_path / "app", "A_lr", raw, suffix, _probe_meta(cutoff, new)),
                            recipe=features_v2)
    assert [loaded.score(_manifest(r)) for r in v[eligible]] == list(new[eligible] >= cutoff)


# Review follow-ups: app-route guard and published-threshold check ---------------------------------------

def _run_synthetic(tmp_path, fixture_out):
    out = tmp_path / "models"
    _seed_cache(fixture_out, out)
    return out, (lambda: trainer.run(trainer.SyntheticInputs(rows=900, trials_per_model=3), out, draws=10, **QUIET))


def _nothing_written(out):
    return (_bundle_files(out) == [] and not list(out.glob(".staging*"))
            and not (out / "lv5a3_summary.json").exists() and not list(out.glob("apk_lv5_freeze*")))


def test_app_route_guard_passes_on_a_clean_run(full_run):
    inputs, _, summary = full_run
    for protocol in ("A", "B"):
        train, x = inputs.data[protocol]["train"]
        _, v = inputs.data[protocol]["validation"]
        best = {m: summary["tuning"][f"{protocol}/{m}"]["best_trial"] for m in models.MODEL_TYPES}
        for name in ("lr", "baseline_recipe", "baseline_count", "hgb", "lightgbm"):
            estimator = trainer.fit_locked(name, inputs.trials, best, x, train.label.to_numpy())
            scores = trainer.locked_scores(name, estimator, v)
            trainer.guard_app_route(protocol, name, estimator, v, scores)          # no exception
    assert trainer.APP_ROUTE_MAX_DIFF == 1e-9


@pytest.mark.parametrize("variant", ["one_row_off", "rows_reordered"])
def test_app_route_guard_stops_a_wrong_app_margin_with_no_bundle(variant, tmp_path, monkeypatch, full_run):
    _, fixture_out, _ = full_run
    out, run = _run_synthetic(tmp_path, fixture_out)
    original = models.app_margin

    def broken(model_type, estimator, x):
        scores = np.array(original(model_type, estimator, x))
        if model_type == "lr" and len(scores) > 5:
            if variant == "one_row_off":
                scores[3] += 1e-6
            else:
                scores = scores[::-1].copy()
        return scores

    monkeypatch.setattr(models, "app_margin", broken)
    with pytest.raises(models.StopForOwner, match=r"App-route guard: (lr|baseline_\w+) protocol A.*max .*"
                                                   r"first at validation row \d+"):
        run()
    assert _nothing_written(out)


def test_app_route_guard_exits_two_through_the_script(tmp_path, monkeypatch, capsys, full_run):
    _, fixture_out, _ = full_run
    _seed_cache(fixture_out, tmp_path / "models")
    original = models.app_margin
    monkeypatch.setattr(models, "app_margin", lambda t, e, x: np.asarray(original(t, e, x)) + (
        np.eye(1, len(x), 0)[0] * 1e-6 if t == "lr" else 0))
    code = _load_trainer_script().main(["--synthetic", "--out", str(tmp_path), "--rows", "900", "--trials", "3",
                                        "--draws", "10"])
    assert code == 2 and "App-route guard: " in capsys.readouterr().out
    assert _nothing_written(tmp_path / "models")


def _moved_inside_range(meta):
    decision = meta["decision"]
    inside = (decision["validation_raw_min"] + decision["threshold_raw"]) / 2
    assert decision["validation_raw_min"] < inside < decision["threshold_raw"] and inside != decision["threshold_raw"]
    return {**meta, "decision": {**decision, "threshold_raw": inside}}


def test_parity_stops_when_the_metadata_threshold_moved_inside_the_range(tmp_path):
    (y_train, x), (_, v) = _real_route_sides(train_per_file=300, val_per_file=150)
    trial = models.draw_trials()["trials"]["lr"][28]
    estimator = models.fit_estimator("lr", models.make_estimator("lr", trial, models.LR_FIXED), x, y_train)
    raw, suffix = trainer.serialise("lr", estimator)
    scores = trainer.locked_scores("lr", estimator, v)
    cutoff = float(np.sort(scores)[len(scores) // 2])
    meta = _probe_meta(cutoff, scores)
    (tmp_path / "ok").mkdir()
    trainer.parity_check("A_lr", "lr", raw, suffix, meta, v, scores, [cutoff], tmp_path / "ok",
                         shipped_threshold=cutoff)                              # the matching file passes
    (tmp_path / "moved").mkdir()
    with pytest.raises(models.StopForOwner) as stop:                            # the loader alone would accept it
        trainer.parity_check("A_lr", "lr", raw, suffix, _moved_inside_range(meta), v, scores, [cutoff],
                             tmp_path / "moved", shipped_threshold=cutoff)
    lines = str(stop.value).splitlines()
    assert any(l.startswith("Threshold difference for A_lr (in_process): the metadata file holds") for l in lines)
    assert any(l.startswith("Threshold difference for A_lr (spawned_worker): the metadata file holds")
               for l in lines)


def test_moved_threshold_in_a_staged_bundle_stops_the_build_with_no_bundle(tmp_path, monkeypatch, full_run):
    _, fixture_out, _ = full_run
    out, run = _run_synthetic(tmp_path, fixture_out)
    original = trainer.bundle_meta
    monkeypatch.setattr(trainer, "bundle_meta", lambda inputs, protocol, name, *a, **k: (
        _moved_inside_range(original(inputs, protocol, name, *a, **k)) if (protocol, name) == ("A", "lr")
        else original(inputs, protocol, name, *a, **k)))
    with pytest.raises(models.StopForOwner, match=r"Threshold difference for A_lr \(in_process\)"):
        run()
    assert _nothing_written(out)


def test_published_metadata_threshold_is_read_back_from_the_staged_file(tmp_path, monkeypatch, full_run):
    """The probe copy is right but the file that would be published is not: only the read-back can see it."""
    _, fixture_out, _ = full_run
    out, run = _run_synthetic(tmp_path, fixture_out)
    original, probe_writer, true_value = trainer.bundle_meta, trainer.write_probe, {}

    def shifted_meta(inputs, protocol, name, designated, raw, train, best, tuning, best_f1, *a, **k):
        meta = original(inputs, protocol, name, designated, raw, train, best, tuning, best_f1, *a, **k)
        if (protocol, name) == ("A", "lr"):
            true_value["threshold"] = best_f1[name]["threshold"]
            meta = _moved_inside_range(meta)
        return meta

    def probe_with_true_threshold(folder, name, raw, suffix, meta):
        if name == "A_lr":
            meta = {**meta, "decision": {**meta["decision"], "threshold_raw": true_value["threshold"]}}
        return probe_writer(folder, name, raw, suffix, meta)

    monkeypatch.setattr(trainer, "bundle_meta", shifted_meta)
    monkeypatch.setattr(trainer, "write_probe", probe_with_true_threshold)
    with pytest.raises(models.StopForOwner, match=r"Threshold difference for A_lr \(published metadata\)"):
        run()
    assert _nothing_written(out)


def test_bundle_score_text_names_each_route(full_run):
    _, out, _ = full_run
    texts = {stem: json.loads((out / f"{stem}.meta.json").read_text())["score"]
             for stem in ("A_lr", "A_baseline_recipe", "A_baseline_count", "A_hgb", "A_lightgbm")}
    for stem in ("A_lr", "A_baseline_recipe", "A_baseline_count"):
        assert "LR and baseline_recipe are scored one row per call through the loader's route" in texts[stem]
        assert "baseline_count one row per call with skops plus decision_function" in texts[stem]
        assert "the loader cannot load a 1-column model" in texts[stem]
    for stem in ("A_hgb", "A_lightgbm"):
        assert "one row per call" not in texts[stem]


def test_synthetic_matrices_have_the_real_load_route_layout():
    _, (_, v) = _real_route_sides(train_per_file=30, val_per_file=10)
    data = trainer.synthetic_data(rows=200)
    for protocol in ("A", "B"):
        for side in ("train", "validation"):
            x = data[protocol][side][1]
            assert x.dtype == v.dtype == np.uint8
            assert (x.flags.c_contiguous, x.flags.f_contiguous) == (v.flags.c_contiguous, v.flags.f_contiguous)
            assert x.flags.f_contiguous and not x.flags.c_contiguous


def test_build_checks_list_every_failing_bundle_in_one_stop(tmp_path, monkeypatch, capsys, full_run):
    """Every bundle is checked before the build stops; the stop names them all; exit 2; nothing published."""
    _, fixture_out, _ = full_run
    _seed_cache(fixture_out, tmp_path / "models")
    broken = ("A_lr", "B_hgb")
    original = trainer._probe_scores
    monkeypatch.setattr(trainer, "_probe_scores", lambda kind, base, rows: (
        None if (s := original(kind, base, rows)) is None else s + (1e-12 if Path(base).name in broken else 0)))
    code = _load_trainer_script().main(["--synthetic", "--out", str(tmp_path), "--rows", "900", "--trials", "3",
                                        "--draws", "10"])
    printed = capsys.readouterr().out
    assert code == 2
    assert ("STOPPED (owner decides; nothing was published): Build checks failed for 2 of 10 bundles "
            "(A_lr, B_hgb); no bundle is written:") in printed
    for stem in broken:
        assert f"- Parity difference for {stem} (in_process): max " in printed
    assert "(spawned_worker)" not in printed                    # the spawned worker is not patched
    assert _bundle_files(tmp_path / "models") == [] and not list((tmp_path / "models").glob(".staging*"))
    assert not (tmp_path / "models" / "lv5a3_summary.json").exists() and not (tmp_path / "reports").exists()


def test_tree_scores_are_untouched_and_lr_scores_depend_on_the_vector_only(full_run):
    inputs, _, summary = full_run
    for protocol in ("A", "B"):
        train, x = inputs.data[protocol]["train"]
        _, v = inputs.data[protocol]["validation"]
        best = {m: summary["tuning"][f"{protocol}/{m}"]["best_trial"] for m in models.MODEL_TYPES}
        layouts = (v, np.ascontiguousarray(v), np.asfortranarray(v, dtype=np.float64))
        for name in ("lr", "baseline_recipe", "baseline_count"):
            estimator = trainer.fit_locked(name, inputs.trials, best, x, train.label.to_numpy())
            reference = trainer.locked_scores(name, estimator, v)
            assert trainer.locked_scores(name, estimator, v[::-1])[::-1].tobytes() == reference.tobytes()
            for layout in layouts[1:]:
                assert trainer.locked_scores(name, estimator, layout).tobytes() == reference.tobytes()
            if name == "baseline_count":                  # one column: one product per row, as before the fix
                old = models.raw_margin("lr", estimator, trainer.model_input(name, v))
                assert old.tobytes() == reference.tobytes()
        for name in ("hgb", "lightgbm"):                  # the matrix route, unchanged, in every layout
            estimator = trainer.fit_locked(name, inputs.trials, best, x, train.label.to_numpy())
            reference = models.raw_margin(name, estimator, v).tobytes()
            for layout in layouts:
                assert trainer.locked_scores(name, estimator, layout).tobytes() == reference
                assert models.app_margin(name, estimator, layout).tobytes() == reference


def test_existing_bundle_with_different_bytes_is_never_overwritten(tmp_path, monkeypatch, full_run):
    _, fixture_out, summary = full_run
    out = tmp_path / "models"
    _seed_cache(fixture_out, out)
    (out / "B_lr.skops").write_bytes(b"an earlier bundle")
    monkeypatch.setattr(trainer, "parity_check", _fake_parity)
    with pytest.raises(models.HarnessError, match="refusing to overwrite"):
        trainer.run(trainer.SyntheticInputs(rows=900, trials_per_model=3), out, draws=10, **QUIET)
    assert _bundle_files(out) == ["B_lr.skops"] and (out / "B_lr.skops").read_bytes() == b"an earlier bundle"


# Records ---------------------------------------------------------------------------------------------------

def test_records_cover_the_freeze_items(full_run, tmp_path):
    _, _, summary = full_run
    written = trainer.write_reports(summary, tmp_path)
    freeze = written[0].read_text()
    for needle in ("SYNTHETIC RUN", "Designation (OD2)", "Shipped threshold (OD8)", "FPR", "Registered operating points",
                   "Stability", "parity", "Cross-validation (OD3)", "mean without cross-fold packages",
                   summary["provenance"]["amendment_sha256"], summary["provenance"]["prereg_sha256"]):
        assert needle in freeze
    for stem, bundle in summary["bundles"].items():
        assert bundle["model_sha256"] in freeze and bundle["meta_sha256"] in freeze
    report = written[1].read_text()
    for section in ("## 6. Comparison on validation", "## 7. Calibration and threshold stability",
                    "## 8. Shortcut and repeated-profile readouts"):
        assert section in report


def test_freeze_provenance_records_seeds_and_declared_gaps(full_run):
    _, _, summary = full_run
    freeze = trainer.freeze_markdown(summary)
    provenance = json.loads(freeze.split("## Provenance", 1)[1].split("```json\n", 1)[1].split("\n```", 1)[0])
    assert provenance["seeds"] == {
        "numpy_trial_rng": models.TRIAL_SEED,
        "fold_permutation": {"cv": None, "frozen_family_membership": splits.SEED},
        "bootstrap": {"pooled": splits.SEED, "threshold_stability": splits.SEED, "family": splits.SEED},
        "platt_cross_fit": splits.SEED,
        "estimators": {"lr": models.LR_FIXED["random_state"], "hgb": models.HGB_FIXED["random_state"],
                       "lightgbm": models.LGBM_FIXED["seed"],
                       "baselines_b_and_c": models.BASELINE_SETTINGS["random_state"]},
    }
    assert "CV fold assignment is deterministic" in freeze
    gaps = freeze.split("## Declared gaps\n", 1)[1].split("## Provenance", 1)[0]
    for item in (
        "the novel-profile subset has point ROC AUC and AP only (no recall/FPR at the locked 1% and 5% points, no intervals);",
        "the paired novel-subset AP difference against baseline (c) needed for interpretation rule 2 is not computed in this run;",
        "per-family rows exist for the designated model only;",
        "no intervals on the S2, S3, app-effective, ECE and Brier readouts;",
        "the reliability table is only in the git-ignored summary JSON;",
        "paired validation F1 differences against baselines (b) and (c) are absent.",
        "These can be computed later from the locked bundles on the validation side only, in a separate step "
        "before any dev-test scoring; none of them affects selection.",
    ):
        assert item in gaps


def test_family_macro_below_support_is_counted_without_hiding_per_family_rows(full_run):
    _, _, summary = full_run
    n = models.FAMILY_MACRO_MIN_POSITIVES - 1
    val = pd.DataFrame({"label": [1] * n + [0] * 3, "group_id": [0] * n + [1, 2, 3]})
    scores = {("A", name): np.arange(len(val), dtype=float) for name in trainer.LOCKED}
    family = trainer.validation_family_readout(val, scores, "lr", draws=40)
    assert all(row["contributing"] == 0 and row["macro"] == [None] * 4 for row in family["macro"].values())
    assert len(family["per_family_designated"]) == 1 and family["per_family_designated"][0]["support"] == n
    assert family["per_family_designated"][0]["valid"] > 0
    assert len(family["skipped"]) == len(trainer.LOCKED)
    freeze = trainer.freeze_markdown({**summary, "family_A": family})
    assert f"Family readout entries skipped: {len(trainer.LOCKED)}." in freeze
    assert f"No family has at least {models.FAMILY_MACRO_MIN_POSITIVES} retained positives (P:72)" in freeze


def test_family_intervals_with_no_valid_draws_keep_the_points(full_run, monkeypatch):
    from sklearn.metrics import average_precision_score

    _, _, summary = full_run
    n = models.FAMILY_MACRO_MIN_POSITIVES
    val = pd.DataFrame({"label": [1] * n + [0], "group_id": [0] * n + [1]})
    scores = {("A", name): np.arange(len(val), dtype=float) for name in trainer.LOCKED}

    class OneUnitDraw:
        def integers(self, high, *, size):
            assert high == size == 2
            return np.zeros(size, dtype=int)  # the draw includes malware only

    monkeypatch.setattr(models.np.random, "default_rng", lambda seed: OneUnitDraw())
    family = trainer.validation_family_readout(val, scores, "lr", draws=1)
    ap = average_precision_score(val.label, scores[("A", "lr")])
    assert family["macro"]["lr"]["macro"] == [0.0, ap, 0.0, 0.0]
    assert family["macro"]["lr"]["macro_ci"] == [[None] * 4, [None] * 4]
    assert family["macro"]["lr"]["macro_valid"] == 0
    assert family["per_family_designated"][0]["valid"] == 0
    assert len(family["skipped"]) == len(trainer.LOCKED) + 1
    freeze = trainer.freeze_markdown({**summary, "family_A": family})
    assert "lr family 0 intervals — No valid bootstrap draws (P:74)" in freeze


@pytest.mark.parametrize("error_type", [ValueError, IndexError])
def test_unexpected_family_error_stops_before_any_bundle(error_type, full_run, monkeypatch, tmp_path):
    _, fixture_out, _ = full_run
    out = tmp_path / "models"
    _seed_cache(fixture_out, out)

    def fail_readout(*args, **kwargs):
        raise error_type("unexpected readout failure")

    monkeypatch.setattr(models, "family_readout", fail_readout)
    monkeypatch.setattr(trainer, "build_bundles", lambda *a, **k: pytest.fail("bundling must not start"))
    with pytest.raises(models.HarnessError, match=r"family readout failed \(P:72\): unexpected readout failure"):
        trainer.run(trainer.SyntheticInputs(rows=900, trials_per_model=3), out, draws=10, **QUIET)
    assert _bundle_files(out) == [] and not (out / "lv5a3_summary.json").exists()


# Resume cache ----------------------------------------------------------------------------------------------

def test_cache_is_reused_only_with_the_same_key(tmp_path, full_run):
    _, fixture_out, _ = full_run
    out = tmp_path / "models"
    _seed_cache(fixture_out, out)
    lines = []
    trainer.run(trainer.SyntheticInputs(rows=900, trials_per_model=3), out, draws=10, log=lines.append)
    assert sum("cached result reused" in line for line in lines) == 6
    assert not any(" fits | " in line for line in lines)


def test_resume_refuses_a_cache_from_a_different_commit(tmp_path, full_run, monkeypatch):
    _, fixture_out, _ = full_run
    out = tmp_path / "models"
    _seed_cache(fixture_out, out)
    fitted = []
    monkeypatch.setattr(trainer, "cross_validate", lambda *a, **k: fitted.append(1))
    with pytest.raises(models.HarnessError, match="different commit"):
        trainer.run(trainer.SyntheticInputs(rows=900, trials_per_model=3, commit="another-commit"), out, draws=10,
                    **QUIET)
    assert fitted == [] and _bundle_files(out) == []


def test_resume_refuses_a_cache_with_different_inputs(tmp_path):
    cache = trainer.Cache(tmp_path, {"commit": "c1", "code_sha256": "x"})
    key = cache.key("A", "lr", "train-1", "folds-1")
    cache.put(key, {"best_trial": 1})
    assert cache.get(key) == {"best_trial": 1}
    with pytest.raises(models.HarnessError, match="train_sha256"):
        cache.get(cache.key("A", "lr", "train-2", "folds-1"))
    with pytest.raises(models.HarnessError, match="code_sha256"):
        trainer.Cache(tmp_path, {"commit": "c1", "code_sha256": "y"}).get(key | {"code_sha256": "y"})


# Real-run preflight: every stop happens before any fit, with no bundle (D7-D10, K2) -------------------------

@pytest.fixture
def preflight(tmp_path, monkeypatch):
    """The real --tune route with the data root replaced by stand-ins; nothing real is read."""
    repo = tmp_path / "worktree"
    out = repo / "models/apk/lv5"
    out.mkdir(parents=True)
    for name in ("requirements.txt", models.AMENDMENT_NAME, splits.PREREG.relative_to(ROOT),
                 "src/shield/apps/features_v2_columns.json"):
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, repo / name)
    monkeypatch.setattr(splits, "ROOT", repo)
    monkeypatch.setattr(splits, "PREREG", repo / splits.PREREG.relative_to(ROOT))
    checkout = tmp_path / "data-root"
    checkout.mkdir()
    monkeypatch.setattr(models, "OUT_DIR", out)
    monkeypatch.setattr(models, "check_environment", lambda: (checkout, {}))
    monkeypatch.setattr(trainer, "clean_commit", lambda: "c0ffee")
    script = _load_trainer_script()
    good = {"folds_A.csv": b"a\n", "folds_B.csv": b"b\n", "trials_lv5.json": models.trial_bytes(models.draw_trials())}
    digests = {**models.amendment_file_digests(models.verify_amendment()),
               "folds_A.csv": hashlib.sha256(b"a\n").hexdigest(), "folds_B.csv": hashlib.sha256(b"b\n").hexdigest()}
    monkeypatch.setattr(models, "amendment_file_digests", lambda text: digests)
    calls = []

    def reproduce(folder):
        calls.append("reproduce")
        models.requirement_pins()
        for name, raw in good.items():
            (folder / name).write_bytes(raw)
        return {"verdict": "BASELINES REPRODUCED",
                "files_opened": [("$" + splits.DATA_ROOT_ENV + "/" + splits.BENCHMARK_DIR + "/validation.csv",
                                  "membership")]}

    monkeypatch.setattr(script, "reproduce", reproduce)
    tuned = []
    monkeypatch.setattr(trainer, "run", lambda *a, **k: tuned.append(1) or pytest.fail("tuning must not start"))
    return script, out, calls, tuned


def _assert_stopped(script, out, tuned, capsys, message):
    assert script.main(["--tune"]) == 1
    assert message in capsys.readouterr().out
    assert tuned == [] and _bundle_files(out) == []
    assert not (splits.ROOT / "reports/apk_lv5_freeze.md").exists()


def test_preflight_passes_then_tuning_would_start(preflight, monkeypatch):
    script, out, calls, tuned = preflight
    cache = out / "cv_A_lr.json"
    cache.write_text("resume cache")
    monkeypatch.setattr(trainer.RealInputs, "_side", lambda self, name: pytest.fail("no data in this test"))
    with pytest.raises(pytest.fail.Exception, match="tuning must not start"):
        script.tune(1)
    assert calls == ["reproduce"] and tuned == [1]
    assert cache.read_text() == "resume cache"


def test_dirty_tree_stops(preflight, monkeypatch, capsys):
    script, out, calls, tuned = preflight

    def dirty(args, **kwargs):
        return type("R", (), {"stdout": " M src/apk_models.py\n" if "status" in args else "c0ffee\n"})()

    monkeypatch.setattr(trainer, "clean_commit", lambda: _ORIGINAL_CLEAN_COMMIT(run=dirty))
    _assert_stopped(script, out, tuned, capsys, "tracked tree is dirty")
    assert calls == []


def test_pin_mismatch_stops(preflight, monkeypatch, capsys):
    script, out, calls, tuned = preflight
    real = models.installed_version
    monkeypatch.setattr(models, "installed_version", lambda name: "4.6.0" if name == "lightgbm" else real(name))
    _assert_stopped(script, out, tuned, capsys, "lightgbm: installed 4.6.0")
    assert calls == []


def test_amendment_digest_mismatch_stops(preflight, monkeypatch, capsys):
    script, out, calls, tuned = preflight
    monkeypatch.setattr(models, "AMENDMENT_SHA256", "0" * 64)
    _assert_stopped(script, out, tuned, capsys, "amendment's SHA-256 differs")
    assert calls == []


@pytest.mark.parametrize("name", ["folds_A.csv", "folds_B.csv", "trials_lv5.json"])
def test_fold_or_trial_digest_mismatch_stops(name, preflight, monkeypatch, capsys):
    script, out, calls, tuned = preflight
    original = script.reproduce

    def tampered(folder):
        summary = original(folder)
        (folder / name).write_bytes((folder / name).read_bytes() + b" ")
        return summary

    monkeypatch.setattr(script, "reproduce", tampered)
    _assert_stopped(script, out, tuned, capsys, f"{name} SHA-256 differs from the amendment")


def test_baseline_reproduction_mismatch_stops(preflight, monkeypatch, capsys):
    script, out, calls, tuned = preflight
    monkeypatch.setattr(script, "reproduce", lambda folder: {"verdict": "STOPPED", "first_difference": {"metric": "x"}})
    assert script.main(["--tune"]) == 2
    assert "Baseline reproduction failed" in capsys.readouterr().out
    assert tuned == [] and _bundle_files(out) == []


@pytest.mark.parametrize("value", ["0", "1", ""])
def test_holdout_flag_stops_tune_before_any_read(value, monkeypatch, tmp_path, capsys):
    monkeypatch.setenv(models.HOLDOUT_ENV, value)
    monkeypatch.setattr(models, "OUT_DIR", tmp_path)
    script = _load_trainer_script()
    monkeypatch.setattr(script, "reproduce", lambda folder: pytest.fail("no read with the holdout flag set"))
    monkeypatch.setattr(splits, "use_data_root", lambda *a: pytest.fail("the data root is not even resolved"))
    assert script.main(["--tune"]) == 1
    assert models.HOLDOUT_ENV in capsys.readouterr().out


def test_existing_freeze_record_stops_a_second_run(preflight, capsys):
    script, out, calls, tuned = preflight
    path = splits.ROOT / "reports/apk_lv5_freeze.md"
    path.parent.mkdir()
    path.write_text("committed")
    assert script.main(["--tune"]) == 1
    assert "already exists" in capsys.readouterr().out
    assert calls == tuned == [] and list(out.iterdir()) == []
    assert path.read_text() == "committed"


@pytest.mark.parametrize("path", ["checkout", "model directory", "report directory", "freeze file", "report file"])
def test_preflight_refuses_outputs_inside_the_data_root(path, preflight, monkeypatch, tmp_path, capsys):
    script, out, calls, tuned = preflight
    checkout = tmp_path / "data-root"
    if path == "checkout":
        monkeypatch.setattr(models, "check_environment", lambda: (splits.ROOT, {}))
    elif path == "model directory":
        out.rmdir()
        out.symlink_to(checkout, target_is_directory=True)
    else:
        reports = splits.ROOT / "reports"
        if path == "report directory":
            reports.symlink_to(checkout, target_is_directory=True)
        else:
            reports.mkdir()
            name = "apk_lv5_freeze.md" if path == "freeze file" else "apk_models_v2.md"
            (reports / name).symlink_to(checkout / name)
    with pytest.raises(models.HarnessError, match="run --tune from the worktree"):
        script.tune(1)
    _assert_stopped(script, out, tuned, capsys,
                    "run --tune from the worktree, not from the checkout used as SHIELD_APK_DATA_ROOT")
    assert calls == [] and list(out.iterdir()) == [] and list(checkout.iterdir()) == []


def test_guard_error_during_a_write_exits_one_without_traceback(preflight, monkeypatch, tmp_path, capsys):
    script, out, calls, _ = preflight
    blocked = tmp_path / "data-root/cv_A_lr.json"

    def guarded_write(*args, **kwargs):
        blocked.write_text("cache write")

    monkeypatch.setattr(trainer, "run", guarded_write)
    assert script.main(["--tune"]) == 1
    captured = capsys.readouterr()
    assert captured.out.splitlines() == [
        "STOPPED: Lv5a-2 harness refuses to open cv_A_lr.json: the data root is read only"]
    assert captured.err == "" and calls == ["reproduce"]
    assert not blocked.exists() and not (out / blocked.name).exists() and _bundle_files(out) == []


@pytest.mark.parametrize("name", ["A_lightgbm.lgbm.txt", "B_hgb.skops", "B_lr.meta.json", "A_lr.skops.sha256"])
def test_leftover_bundle_stops_preflight_before_cv(name, preflight, capsys):
    script, out, calls, tuned = preflight
    leftover = out / name
    leftover.write_text("earlier bundle")
    assert script.main(["--tune"]) == 1
    assert f"{name} already exists" in capsys.readouterr().out
    assert calls == tuned == [] and list(out.iterdir()) == [leftover]
    assert leftover.read_text() == "earlier bundle"


def test_freeze_lists_preflight_reads_separately_from_trainer_reads(preflight, monkeypatch, full_run):
    script, out, calls, _ = preflight
    _, _, synthetic_summary = full_run

    def run(*args, **kwargs):
        splits.PREREG.read_bytes()
        return dict(synthetic_summary)

    monkeypatch.setattr(trainer, "run", run)
    summary, (freeze_path, _) = script.tune(1)
    assert calls == ["reproduce"]
    on_disk = json.loads((out / "lv5a3_summary.json").read_text())
    assert on_disk["preflight_files_opened"] == [list(entry) for entry in summary["preflight_files_opened"]]
    preflight_reads, trainer_reads = freeze_path.read_text().split("## Files opened\n", 1)[1].split(
        "### Trainer reads\n", 1)
    assert "### Baseline reproduction preflight reads" in preflight_reads
    assert "Only the baseline reproduction verdict is used by the trainer." in preflight_reads
    assert f"`${splits.DATA_ROOT_ENV}/{splits.BENCHMARK_DIR}/validation.csv` (membership)" in preflight_reads
    assert "`worktree/requirements.txt` (tracked input)" in preflight_reads
    assert f"`worktree/{splits.PREREG.relative_to(splits.ROOT)}` (tracked input)" in trainer_reads


def test_amendment_and_trial_list_match_the_committed_digests():
    text = models.verify_amendment()
    digests = models.amendment_file_digests(text)
    raw = models.trial_bytes(models.draw_trials())
    assert hashlib.sha256(raw).hexdigest() == digests["trials_lv5.json"]
    trials = models.load_trials(raw, digests["trials_lv5.json"])
    assert trials["trials"]["lr"][0] == {"trial": 1, "C": 44.02874346669274, "penalty": "l2"}
    with pytest.raises(models.HarnessError, match="trials_lv5.json SHA-256"):
        models.load_trials(raw + b" ", digests["trials_lv5.json"])
    with pytest.raises(models.HarnessError, match="amendment's SHA-256"):
        models.verify_amendment(models.amendment_path().read_bytes() + b"\n")


def test_amendment_pins_must_match_installed_and_requirements():
    pins = models.requirement_pins()
    assert models.check_amendment_pins(lambda name: models.AMENDMENT_PINS[name]) == models.AMENDMENT_PINS
    with pytest.raises(models.HarnessError, match="threadpoolctl"):
        models.check_amendment_pins(lambda name: "0" if name == "threadpoolctl" else pins[name])


def test_fold_file_must_list_the_training_rows_in_order():
    train = pd.DataFrame({"file": ["a", "a"], "row_index": [0, 1], "group_id": [5, 6]})
    raw = b"file,row_index,group_id,fold\na,0,5,1\na,1,6,2\n"
    digest = hashlib.sha256(raw).hexdigest()
    assert list(models.load_folds(raw, digest, train, "A").fold) == [1, 2]
    swapped = b"file,row_index,group_id,fold\na,1,6,2\na,0,5,1\n"
    with pytest.raises(models.HarnessError, match="in order"):
        models.load_folds(swapped, hashlib.sha256(swapped).hexdigest(), train, "A")
    with pytest.raises(models.HarnessError, match="SHA-256"):
        models.load_folds(raw, "0" * 64, train, "A")


# The file guard: the real route opens only train / validation inputs and the K1 guard read ----------------

def test_real_route_reads_only_train_then_validation_and_the_k1_guard(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("lv5a2_helpers", ROOT / "tests/test_apk_lv5a2.py")
    helpers = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helpers)
    repo, checkout = helpers.synthetic_layout(tmp_path)
    helpers._use(monkeypatch, repo, checkout)
    requested = []
    original = models.load_membership
    monkeypatch.setattr(models, "load_membership", lambda name: requested.append(name) or original(name))
    inputs = object.__new__(trainer.RealInputs)
    inputs.sources = None
    with models.guarded(checkout) as guard:
        for protocol in ("A", "B"):
            inputs.load_train(protocol)
        for protocol in ("A", "B"):
            inputs.load_validation(protocol)
        for name in ("dev_test.csv", "time_dev_test.csv", "final_holdout.csv", "families.csv"):
            with pytest.raises(models.ForbiddenRead):
                open(checkout / splits.BENCHMARK_DIR / name, "rb")
        for name in ("dev_test", "time_dev_test", "final_holdout"):
            with pytest.raises(models.HarnessError, match="not available"):
                models.load_membership(name)
    assert requested == ["train", "time_train", "validation", "time_validation",
                         "dev_test", "time_dev_test", "final_holdout"]       # the last three were refused
    roles = dict(guard.opened)
    holdout = "$" + splits.DATA_ROOT_ENV + "/" + splits.BENCHMARK_DIR + "/final_holdout.csv"
    assert roles[holdout].startswith("K1 guard read")
    assert not any("dev_test" in path or "families" in path for path in roles)
    assert {role for role in roles.values()} <= {"membership", "source archive", "tracked input",
                                                 "K1 guard read through load_split (digest and key check only)"}


# The CLI ----------------------------------------------------------------------------------------------------

def test_synthetic_cli_refuses_the_data_root_and_protected_outputs(monkeypatch, tmp_path, capsys):
    script = _load_trainer_script()
    monkeypatch.setenv(splits.DATA_ROOT_ENV, str(tmp_path))
    assert script.main(["--synthetic", "--out", str(tmp_path / "x")]) == 1
    assert "never uses real data" in capsys.readouterr().out
    monkeypatch.delenv(splits.DATA_ROOT_ENV)
    assert script.main(["--synthetic", "--out", str(ROOT / "models/apk/lv5/synthetic")]) == 1
    assert "must not be inside models/" in capsys.readouterr().out
    assert not (ROOT / "models/apk/lv5/synthetic").exists()


def test_clean_commit_detects_tracked_changes():
    calls = []

    def fake(args, **kwargs):
        calls.append(args)
        return type("R", (), {"stdout": "" if "status" in args else "abc123\n"})()

    assert _ORIGINAL_CLEAN_COMMIT(run=fake) == "abc123"
    assert calls[0] == ["git", "status", "--porcelain", "--untracked-files=no"]
    with pytest.raises(models.HarnessError, match="dirty"):
        _ORIGINAL_CLEAN_COMMIT(run=lambda args, **k: type("R", (), {"stdout": " M x\n"})())


_ORIGINAL_CLEAN_COMMIT = trainer.clean_commit
