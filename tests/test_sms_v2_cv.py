"""Invented fixtures only. Never load a private pool, review, model or prediction."""
import builtins
from dataclasses import replace
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).absolute().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import sms_v2_cv as cv
import review_pool as r
from pool_relabel_delta import Unit, wilson


@pytest.fixture(autouse=True)
def private_and_network_tripwire(monkeypatch):
    """Block every real input, including model/cache reads, before the operation."""
    original_path, original_builtin, original_os = Path.open, builtins.open, os.open
    denied = [ROOT / "data", ROOT / "models", Path.home() / ".cache/huggingface"]
    def guard(path):
        if isinstance(path, (str, bytes, os.PathLike)):
            p = Path(os.fsdecode(path)).absolute()
            assert not any(p == d or d in p.parents for d in denied), "A test attempted a private input read"
            assert "real_test_v1.csv" not in p.parts
    def path_open(path, *args, **kwargs):
        guard(path)
        return original_path(path, *args, **kwargs)
    def builtin_open(path, *args, **kwargs):
        guard(path)
        return original_builtin(path, *args, **kwargs)
    def os_open(path, *args, **kwargs):
        guard(path)
        return original_os(path, *args, **kwargs)
    def deny(*args, **kwargs):
        raise AssertionError("Network attempted in synthetic tests")
    monkeypatch.setattr(Path, "open", path_open)
    monkeypatch.setattr(builtins, "open", builtin_open)
    monkeypatch.setattr(os, "open", os_open)
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket.socket, "connect_ex", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    monkeypatch.setattr(socket, "getaddrinfo", deny)


@pytest.fixture
def pool():
    rng = np.random.default_rng(820)
    rows, groups, texts, rules, senders, y = [], [], [], [], [], []
    levels = []
    for gid in range(60):
        fraud = "fraud" if gid < 15 else "unsure" if gid == 59 else "non-fraud"
        purpose = ("service", "personal", "promotion", "other")[gid % 4]
        stratum = "Fraud" if gid < 15 else "Unsure" if gid == 59 else "Gambling" if gid == 58 else "Genuine"
        # A flagged first variant, clear second variant tests any-variant metrics.
        c0 = (cv.SUSPICIOUS, cv.NONE) if gid % 3 else (cv.LIKELY, cv.PROMO)
        group_levels = frozenset(cv.LEVELS[l] for l in c0)
        groups.append(Unit(gid, 0, fraud, purpose, stratum, {"muril": group_levels}))
        for variant in range(2):
            rows.append(Unit(gid, 0, fraud, purpose, stratum, {"muril": frozenset({cv.LEVELS[c0[variant]]})}))
            texts.append(f"INVENTED_SECRET_{gid}_{variant} " + ("violet shop invitation" if purpose == "promotion" else "crimson orbit service"))
            rules.append((f"rule.fixture_{gid}", "rule.safety_advice"))
            senders.append("mobile_number" if gid % 2 else "dlt_header")
            y.append(gid < 15)
            levels.append(c0[variant])
    y = np.array(y, int)
    logits = np.column_stack((y * 3 - 1 + rng.normal(0, .5, len(y)), y * 2 - 1 + rng.normal(0, .7, len(y))))
    features = cv.Features(np.arange(len(y)), tuple(texts), logits, cv.sigmoid(logits[:, 0]),
                           np.column_stack((logits, rng.normal(size=len(y)))), tuple(rules),
                           np.zeros(len(y), int), tuple(senders))
    floor = np.zeros(len(y), int)
    floor[116:118] = cv.SUSPICIOUS  # human-tagged gambling is not a genuine FA
    return cv.Pool(features, tuple(rows), tuple(groups), floor, np.zeros(len(y), bool), np.array(levels))


@pytest.fixture
def public():
    rng = np.random.default_rng(717)
    y = np.tile([0, 1], 20)
    return cv.Public(np.column_stack((y * 3 - 1, y * 2 - 1, rng.normal(size=len(y)))), y)


def small_pool(strata, floors=None, capped=None, variants=None, purposes=None):
    variants = variants or [1] * len(strata)
    purposes = purposes or ["service"] * len(strata)
    rows, groups = [], []
    for gid, (stratum, count, purpose) in enumerate(zip(strata, variants, purposes)):
        fraud = "fraud" if stratum == "Fraud" else "unsure" if stratum == "Unsure" else "non-fraud"
        unit = Unit(gid, 0, fraud, purpose, stratum, {"muril": frozenset({"no_warning_signs"})})
        groups.append(unit)
        rows.extend([unit] * count)
    n = len(rows)
    f = cv.Features(np.arange(n), tuple("SECRET_FIXTURE" for _ in rows), np.zeros((n, 2)),
                    np.zeros(n), np.zeros((n, 3)), tuple(() for _ in rows), np.zeros(n), tuple("other" for _ in rows))
    return cv.Pool(f, tuple(rows), tuple(groups), np.array(floors if floors is not None else [0] * n),
                   np.array(capped if capped is not None else [False] * n), np.zeros(n, int))


def test_cutoffs_highest_recall_lowest_likely_and_maximum_promo_f1():
    p = small_pool(["Fraud"] * 10 + ["Genuine"] * 4,
                   purposes=["service"] * 10 + ["promotion", "promotion", "service", "personal"])
    score = np.array([.1, .2, .3, .4, .5, .6, .7, .8, .9, 1., .85, .45, .15, .05])
    promo = np.array([0.] * 10 + [.9, .8, .3, .1])
    cuts = cv.choose_cuts(p, np.arange(14), score, promo)
    assert cuts.suspicious == .2  # 9/10 fraud, no higher observed boundary works
    assert cuts.likely == np.nextafter(.85, np.inf)  # lowest float excluding the tied genuine score
    assert cuts.promo == .8  # F1=1 at .8; higher loses one promotion
    assert cuts.recall_feasible and cuts.likely_feasible
    levels = cv.verdicts(score, promo, p.floor, p.capped, cuts.suspicious, cuts.likely, cuts.promo)
    assert cv.selection_key(p, np.arange(14), levels)[0] == np.False_


def test_threshold_ties_are_indivisible_and_equal_cut_is_flagged():
    p = small_pool(["Fraud"] * 10 + ["Genuine"] * 2)
    score = np.array([.2] * 2 + [.7] * 8 + [.2, .7])
    cut = cv.choose_cuts(p, np.arange(12), score, np.zeros(12))
    assert cut.suspicious == .2
    assert cut.likely > .7
    assert cv.verdicts([.2], [0], [0], [False], .2, .8, 1)[0] == cv.SUSPICIOUS


def test_thresholds_count_groups_not_rows_and_include_floors():
    p = small_pool(["Fraud"] * 10 + ["Genuine"], variants=[3] + [1] * 10,
                   floors=[cv.SUSPICIOUS] * 3 + [0] * 10)
    score = np.array([0., 0., 0., .1, .2, .3, .4, .5, .6, .7, .8, .9, .01])
    cut = cv.choose_cuts(p, np.arange(13), score, np.zeros(13))
    assert cut.suspicious == .2  # floor catches first group + 8 score groups


def test_language_cap_and_cant_judge_in_threshold_feasibility():
    p = small_pool(["Fraud", "Genuine"], floors=[cv.CANT, cv.NONE], capped=[False, True])
    cut = cv.choose_cuts(p, np.arange(2), np.array([.9, 1.]), np.zeros(2))
    assert not cut.recall_feasible
    assert cut.likely_feasible and cut.likely == 0.  # capped genuine cannot become Likely


def test_unreachable_likely_floor_is_explicit():
    p = small_pool(["Fraud", "Genuine"], floors=[0, cv.LIKELY])
    cuts = cv.choose_cuts(p, np.arange(2), np.array([.8, .2]), np.zeros(2))
    assert not cuts.likely_feasible and cuts.likely > 1.
    result = cv.verdicts([.8, .2], [1, 1], p.floor, p.capped, cuts.suspicious, cuts.likely, cuts.promo)
    assert result[1] == cv.LIKELY


@pytest.mark.parametrize("floor,score,promo,capped,expected", [
    (cv.SUSPICIOUS, .1, 1., False, cv.SUSPICIOUS),
    (cv.LIKELY, .1, 1., True, cv.LIKELY),
    (cv.NONE, .8, 1., False, cv.LIKELY),
    (cv.NONE, .8, 1., True, cv.SUSPICIOUS),
    (cv.NONE, .5, 1., True, cv.SUSPICIOUS),
    (cv.NONE, .1, 1., False, cv.PROMO),
    (cv.NONE, .1, .1, False, cv.NONE),
    (cv.CANT, .99, 1., False, cv.CANT),
])
def test_verdict_precedence(floor, score, promo, capped, expected):
    assert cv.verdicts([score], [promo], [floor], [capped], .4, .7, .5).tolist() == [expected]


def test_no_promotional_result_on_a_flag_and_invalid_cutoffs():
    with pytest.raises(cv.Refusal):
        cv.verdicts([.5], [1], [0], [False], .8, .3, .5)
    scores = np.linspace(0, 1, 101)
    for floor in (cv.NONE, cv.SUSPICIOUS, cv.LIKELY):
        result = cv.verdicts(scores, np.ones(101), np.full(101, floor), np.zeros(101, bool), .3, .7, .1)
        assert not np.any((result == cv.PROMO) & ((scores >= .3) | (floor >= 1)))


def test_floor_calls_real_router_and_report_with_stubs(monkeypatch, tmp_path):
    # Exercise the actual rules and D6 detector, with invented text and no links.
    from shield import config
    monkeypatch.setattr(config, "LINKLISTS_DIR", tmp_path)
    from shield.core import router, report
    monkeypatch.setattr(router, "load_gambling", lambda: SimpleNamespace(match=lambda text: None))
    monkeypatch.setattr(router, "load_lists", lambda: object())
    monkeypatch.setattr(report, "model_versions", lambda: {})
    texts = ["The violet parcel is ready", "Please share your OTP with me", "कृपया आपका खाता अभी बंद होगा"]
    floors, capped, links = cv.floor_rows(texts, object())
    assert floors.tolist() == [cv.NONE, cv.SUSPICIOUS, cv.NONE]
    assert capped.tolist() == [False, False, True]
    assert links.tolist() == [0, 0, 0]


def test_floor_uses_d5_when_english_only_is_enabled(monkeypatch):
    from shield import config
    from shield.core import router, report

    monkeypatch.setattr(config, "ENGLISH_ONLY", True)
    monkeypatch.setattr(router, "load_gambling", lambda: SimpleNamespace(match=lambda text: None))
    monkeypatch.setattr(router, "load_lists", lambda: object())
    monkeypatch.setattr(report, "model_versions", lambda: {})
    texts = ["The violet parcel is ready", "Please share your OTP with me", "कृपया आपका खाता अभी बंद होगा"]
    floors, capped, links = cv.floor_rows(texts, object())
    assert floors.tolist() == [cv.NONE, cv.SUSPICIOUS, cv.NONE]
    assert capped.tolist() == [False, False, True]
    assert links.tolist() == [0, 0, 0]
    assert config.ENGLISH_ONLY is True


def test_floor_consistency_checks_saved_rounded_cutoffs_and_null_scores():
    observations = [dict(text_score=.102, level="suspicious"), dict(text_score=.103, level="likely_scam"),
                    dict(text_score=None, level="cant_judge")]
    assert cv.check_floor(np.array([1, 0, 3]), observations, .103154273977) == (0, 2)
    assert cv.check_floor(np.array([0, 0, 3]), observations, .103154273977) == (1, 2)


def test_all_registered_splits_are_complete_disjoint_and_have_fraud(pool):
    for seed in cv.SEEDS:
        for tr, te in cv.split_groups(pool, np.arange(len(pool.rows)), 5, seed):
            assert set(pool.row_groups[tr]).isdisjoint(pool.row_groups[te])
            assert any(pool.rows[i].stratum == "Fraud" for i in te)
            for it, iv in cv.split_groups(pool, tr, 3, seed):
                assert set(it) | set(iv) == set(tr)
                assert set(pool.row_groups[it]).isdisjoint(pool.row_groups[iv])


def test_zero_fraud_folds_refuse_without_fallback(pool):
    ix = np.array([i for i in range(len(pool.rows)) if pool.rows[i].group_id >= 12])
    with pytest.raises(cv.Refusal, match="Insufficient fraud"):
        cv.split_groups(pool, ix, 5, cv.SEEDS[0])


def test_training_excludes_whole_unsure_group_and_includes_gambling_as_zero(pool):
    training = pool.training(np.arange(len(pool.rows)))
    assert not {118, 119} & set(training.features.indices)
    at = list(training.features.indices).index(116)
    assert training.fraud[at] == 0
    # A mixed group is fraud if ANY variant is fraud, including its non-fraud variant.
    rows = list(pool.rows)
    rows[1] = replace(rows[1], fraud="non-fraud", stratum="Genuine")
    training = replace(pool, rows=tuple(rows)).training([0, 1])
    assert training.fraud.tolist() == [1, 1]


def test_training_only_rule_and_sender_vocabularies(pool, public):
    training = pool.training(np.arange(30))
    # Include non-fraud; first 30 rows above are all fraud.
    training = pool.training(np.r_[np.arange(10), np.arange(40, 60)])
    model = cv.fit_fraud("C2", training, public, .1, True)
    assert "rule.fixture_59" not in model.rules
    assert "rule.safety_advice" not in model.rules
    assert set(model.rules) <= set().union(*map(set, training.features.rules))
    unseen = replace(pool.features.take([118]), sender=("NEVER_SEEN_SENDER",), rules=(("rule.unseen",),))
    assert model.predict(unseen).shape == (1,)


def test_c3_source_sample_weights_and_balanced_logistic(pool, public, monkeypatch):
    seen = {}
    class Spy:
        def __init__(self, **kwargs):
            seen["options"] = kwargs
        def fit(self, x, y, sample_weight=None):
            seen.update(x=x, y=y, weights=sample_weight)
            self.n_iter_ = np.array([1])
            return self
    monkeypatch.setattr(cv, "LogisticRegression", Spy)
    train = pool.training(np.arange(80))
    model = cv.fit_fraud("C3", train, public, .01, True)
    n = len(train.fraud)
    assert seen["weights"][:n].sum() == pytest.approx(seen["weights"][n:].sum())
    assert seen["options"]["class_weight"] == "balanced"
    assert np.all(seen["x"][n:, -len(model.senders):] == 0)


def test_nested_fit_and_threshold_selection_never_receive_outer_test(pool, public, monkeypatch):
    """Spies cover all 15 outer folds and their inner fits, including C4."""
    current = {"train": None, "inner_allowed": [], "fit_calls": 0, "cuts": 0, "families": 0}
    original_split, original_cuts, original_family = cv.split_groups, cv.choose_cuts, cv.choose_family
    schedules = []
    for seed in cv.SEEDS:
        for train, test in original_split(pool, np.arange(len(pool.rows)), 5, seed):
            schedules.append((set(train), set(test), [set(t) for t, _ in original_split(pool, train, 3, seed)]))
    # nested_cv's first promo fit starts each fold; its 3 inner calls then outer call.
    promo_calls = {"n": 0}
    class Prediction:
        def predict(self, features):
            return cv.sigmoid(features.logits[:, 1])
    def promo_spy(training):
        fold = promo_calls["n"] // 4
        call = promo_calls["n"] % 4
        train, test, inner = schedules[fold]
        got = set(training.features.indices)
        assert got <= (inner[call] if call < 3 else train)
        assert got.isdisjoint(test)
        current["train"], current["test"], current["inner_allowed"] = train, test, inner
        promo_calls["n"] += 1
        return Prediction()
    def fraud_spy(family, training, public_arg, c, with_sender=False):
        got = set(training.features.indices)
        assert got <= current["train"] and got.isdisjoint(current["test"])
        stage = current["fit_calls"] % 52
        expected = current["inner_allowed"][stage % 3] if stage < 48 else current["train"]
        assert got == expected - {118, 119}
        current["fit_calls"] += 1
        return Prediction()
    def cuts_spy(pool_arg, indices, score, promo):
        assert set(indices) == current["train"] and set(indices).isdisjoint(current["test"])
        current["cuts"] += 1
        return original_cuts(pool_arg, indices, score, promo)
    def family_spy(choices):
        assert len(choices) == 3 and all(c.family != "C4" for c in choices)
        current["families"] += 1
        return original_family(choices)
    monkeypatch.setattr(cv, "fit_promo", promo_spy)
    monkeypatch.setattr(cv, "fit_fraud", fraud_spy)
    monkeypatch.setattr(cv, "choose_cuts", cuts_spy)
    monkeypatch.setattr(cv, "choose_family", family_spy)
    result = cv.nested_cv(pool, public)
    assert current["fit_calls"] == 15 * (4 * 3 * 4 + 4)
    assert current["cuts"] == 15 * 4 * 4
    assert current["families"] == 15 and len(result.folds) == 15
    for fold in result.folds:
        assert set(fold["train_groups"]).isdisjoint(fold["test_groups"])
    for predictions in result.predictions.values():
        assert np.array_equal(predictions["C0"], pool.c0)
        assert all(np.all(v >= 0) for v in predictions.values())


def test_outer_test_mutation_cannot_change_its_family_c_or_thresholds(pool, public, monkeypatch):
    # Real sklearn fits; a single seed with 2 outer/inner folds keeps the fixture quick.
    # Changing only first outer test features/labels must leave its trained choices fixed.
    seed = cv.SEEDS[0]
    tr, te = cv.split_groups(pool, np.arange(len(pool.rows)), 2, seed)[0]
    original_split = cv.split_groups
    fixed_outer = original_split(pool, np.arange(len(pool.rows)), 2, seed)
    def fixed(pool_arg, indices, n, random_seed):
        return fixed_outer if len(indices) == len(pool.rows) else original_split(pool_arg, indices, n, random_seed)
    monkeypatch.setattr(cv, "split_groups", fixed)
    before = cv.nested_cv(pool, public, seeds=(seed,), outer_splits=2, inner_splits=2)
    logits, embeddings = pool.features.logits.copy(), pool.features.embeddings.copy()
    logits[te] = -100
    embeddings[te] = 100
    changed = replace(pool, features=replace(pool.features, logits=logits, embeddings=embeddings))
    after = cv.nested_cv(changed, public, seeds=(seed,), outer_splits=2, inner_splits=2)
    assert before.folds[0]["chosen"] == after.folds[0]["chosen"]
    assert before.folds[0]["choices"] == after.folds[0]["choices"]


def test_family_tie_order_and_recall_feasibility():
    cuts = cv.Cuts(.2, .8, .5, True, True)
    choices = [cv.Choice(f, .1, cuts, (False, 0, .2, .01, .1)) for f in cv.FAMILIES]
    assert cv.choose_family(choices).family == "C2"
    choices[1] = replace(choices[1], key=(True, -.8, .01, 0, .1))
    assert cv.choose_family(choices).family == "C3"


@pytest.mark.parametrize("values,decision,a_pass,b_pass", [
    ((.05, .01, .9, .70, .10, (-.2, -.01)), "Gate A pass", True, True),
    ((.051, .01, .9, .70, .10, (-.2, -.01)), "Gate B pass", False, True),
    ((.051, .01, .9, .70, .10, (-.2, 0.)), "neither", False, False),
    ((.05, .011, .9, .70, .10, (-.2, 0.)), "neither", False, False),
    ((.05, .01, .89, .70, .10, (-.2, -.01)), "neither", False, False),
    ((.05, .01, .9, .699, .10, (-.2, -.01)), "neither", False, False),
    ((.05, .01, .9, .70, .101, (-.2, 0.)), "neither", False, False),
    ((None, float("nan"), float("nan"), None, 0., None), "neither", False, False),
])
def test_gates_hand_computed_boundaries(values, decision, a_pass, b_pass):
    a, b, got = cv.gates(*values)
    assert got == decision and all(a.values()) == a_pass and all(b.values()) == b_pass


def test_metric_events_strata_and_variant_overlap():
    p = small_pool(["Genuine", "Fraud", "Gambling", "Unsure", "Genuine"], variants=[2, 2, 1, 1, 1],
                   purposes=["promotion", "service", "other", "other", "personal"])
    levels = np.array([cv.LIKELY, cv.CANT, cv.PROMO, cv.NONE, cv.SUSPICIOUS, cv.LIKELY, cv.NONE])
    units, events = cv.group_events(p, np.arange(7), levels)
    metrics = cv.metric_events(units, events)
    assert cv.evaluate_metric(metrics["fa"]) == .5
    assert cv.evaluate_metric(metrics["cant_judge"]) == .5
    assert cv.evaluate_metric(metrics["recall"]) == 0
    assert cv.evaluate_metric(metrics["gambling_flagged"]) == 1
    assert cv.evaluate_metric(metrics["fraud_promotional"]) == 1
    assert cv.evaluate_metric(metrics["fraud_no_warning"]) == 1
    assert cv.evaluate_metric(metrics["fraud_promotional_or_no_warning"]) == 1
    assert np.isnan(cv.evaluate_metric(metrics["fa_service"]))


def synthetic_result(p, seeds=cv.SEEDS):
    predictions = {seed: {head: p.c0.copy() for head in cv.HEADS} for seed in seeds}
    return cv.CVResult(predictions, ())


def test_bootstrap_is_paired_whole_group_shared_across_seeds(pool):
    result = synthetic_result(pool)
    summary = cv.summarize(pool, result, draws=2000)
    assert summary.differences[("P", "group", "fa")] == ((0., 0.), 2000)
    assert summary.differences[("C1", "group", "fa")] == ((0., 0.), 2000)
    assert summary.differences[("C4", "row", "fa")] == ((0., 0.), 2000)
    # Each genuine group has one flagged row of two: row FA=0.5 in every group draw.
    assert summary.intervals[("P", "row", "fa")] == ((.5, .5), 2000)
    assert summary.wilson[("mean", "P", "group")] == wilson(15, 15)
    assert summary.averaged[("P", "group", "fa")] == 1.
    assert summary.averaged[("P", "row", "fa")] == .5


def test_seed_averaging_occurs_inside_bootstrap_not_stacking_units(pool):
    result = synthetic_result(pool)
    for head in cv.HEADS:
        result.predictions[cv.SEEDS[1]][head][:] = cv.NONE
        result.predictions[cv.SEEDS[2]][head][:] = cv.NONE
    summary = cv.summarize(pool, result, draws=200)
    assert summary.averaged[("P", "group", "fa")] == pytest.approx(1 / 3)
    assert summary.wilson[("mean", "P", "group")] == wilson(5, 15)
    assert summary.intervals[("P", "group", "fa")][0] == pytest.approx((1 / 3, 1 / 3))


def test_bootstrap_empty_denominators_are_visible():
    p = small_pool(["Fraud", "Genuine"])
    summary = cv.summarize(p, synthetic_result(p), draws=2000)
    interval, valid = summary.intervals[("P", "group", "recall")]
    assert interval == (0., 0.) and 0 < valid < 2000
    assert summary.intervals[("P", "group", "fa_promotion")] == (None, 0)


def test_c0_reproduces_saved_delta_events(pool):
    assert cv.verify_c0(pool, expected=(43, 43, 15, 15)) == (43, 43, 15, 15)
    with pytest.raises(cv.Refusal, match="350/557"):
        cv.verify_c0(pool)
    damaged = replace(pool, c0=np.zeros_like(pool.c0))
    with pytest.raises(cv.Refusal, match="label-delta"):
        cv.verify_c0(damaged, expected=(0, 43, 0, 15))


def test_report_is_metrics_only_and_contains_no_fixture_text(pool):
    result = synthetic_result(pool)
    summary = cv.summarize(pool, result, draws=30)
    pre = SimpleNamespace(fingerprints={"input_pool": "a" * 64}, kappas=(.489, .692))
    note = dict(mode="all", total=200, selected=200, seed=cv.SEEDS[0], probe_seconds=1., probe_rows=200,
                projected_seconds=1., selected_sha256="b" * 64)
    report = cv.render_report(pre, pool, result, summary, note, len(pool.rows))
    assert "Gate A" in report and "Gate B" in report and "Decision:" in report
    assert "43/43" in report and "15/15" in report
    assert all(text not in report for text in pool.features.texts)
    assert "INVENTED_SECRET" not in report and "fixture_" not in report
    assert "mobile_number" not in report and "dlt_header" not in report
    assert report.index("input_pool:") < report.index("## Embedding plan") < report.index("## Per-seed metrics")


def git_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    def run(*args):
        result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
        assert result.returncode == 0
        return result
    run("init", "-q")
    run("config", "user.email", "fixture@example.invalid")
    run("config", "user.name", "Synthetic Fixture")
    return repo, run


def test_preflight_docs_require_head_and_empty_staged_and_unstaged_diffs(tmp_path):
    repo, git = git_repo(tmp_path)
    paths = tuple(repo / f"doc{i}.md" for i in range(5))
    for p in paths:
        p.write_text("INVENTED PREREG\n")
    with pytest.raises(cv.Refusal, match="committed"):
        cv.committed_documents(paths, repo)
    git("add", "--", *map(str, paths))
    git("commit", "-qm", "fixture")
    assert len(cv.committed_documents(paths, repo)) == 5
    paths[0].write_text("INVENTED CHANGE\n")
    with pytest.raises(cv.Refusal, match="uncommitted"):
        cv.committed_documents(paths, repo)
    git("add", "--", str(paths[0]))
    with pytest.raises(cv.Refusal, match="uncommitted"):
        cv.committed_documents(paths, repo)
    paths[2].unlink()
    with pytest.raises(cv.Refusal):
        cv.committed_documents(paths, repo)


def test_preflight_document_refusal_precedes_all_private_reads_and_writes(monkeypatch, tmp_path):
    monkeypatch.setattr(cv, "ignored_output", lambda *a, **k: pytest.fail("No output handling before docs"))
    with pytest.raises(cv.Refusal, match="missing"):
        cv.preflight(docs=(tmp_path / "absent.md",))
    assert list(tmp_path.iterdir()) == []


def test_outputs_must_be_ignored_contained_and_untracked(tmp_path):
    repo, git = git_repo(tmp_path)
    (repo / ".gitignore").write_text("experiments/\n")
    out = repo / "experiments"
    assert cv.ignored_output(out / "features.npz", repo, out) == out / "features.npz"
    with pytest.raises(cv.Refusal, match="fixed experiments"):
        cv.ignored_output(repo / "other.npz", repo, out)
    with pytest.raises(cv.Refusal, match="git-ignored"):
        cv.ignored_output(repo / "unignored", repo, repo / "unignored")
    # No private directory is opened: this is only git's ignore classification.
    assert cv.ignored_output() == cv.OUT


def test_cache_is_numeric_private_atomic_and_identity_bound(tmp_path, monkeypatch):
    monkeypatch.setattr(cv, "OUT", tmp_path)
    monkeypatch.setattr(cv, "ignored_output", lambda p: Path(p))
    calls = []
    def compute():
        calls.append(1)
        return {"scores": np.array([.2, .8])}
    a = cv.cached_arrays("numeric.npz", "a" * 64, compute)
    b = cv.cached_arrays("numeric.npz", "a" * 64, lambda: pytest.fail("Cache recomputed"))
    assert np.array_equal(a["scores"], b["scores"]) and len(calls) == 1
    assert (tmp_path / "numeric.npz").stat().st_mode & 0o777 == 0o600
    with pytest.raises(cv.Refusal, match="different inputs"):
        cv.cached_arrays("numeric.npz", "b" * 64, compute)
    assert len(list(tmp_path.iterdir())) == 1


def test_offline_flags_and_network_denial():
    with cv.offline():
        assert os.environ["HF_HUB_OFFLINE"] == "1" and os.environ["TRANSFORMERS_OFFLINE"] == "1"
        with pytest.raises(cv.Refusal, match="Network"):
            socket.create_connection(("example.invalid", 443))
        with pytest.raises(cv.Refusal):
            socket.getaddrinfo("example.invalid", 443)


def test_missing_base_cache_refuses_without_download(monkeypatch, tmp_path):
    import huggingface_hub
    seen = {}
    def missing(model, **kwargs):
        seen.update(kwargs)
        raise RuntimeError("SECRET_EXCEPTION_TEXT")
    monkeypatch.setattr(huggingface_hub, "snapshot_download", missing)
    with pytest.raises(cv.Refusal, match="not cached locally") as error:
        cv.local_base_snapshot()
    assert seen == {"local_files_only": True}
    assert "SECRET" not in str(error.value) and list(tmp_path.iterdir()) == []


def test_protected_paths_and_symlinks_refuse_before_open(tmp_path):
    for path in ("data/real/anything", "real_test_v1.csv", "data/real/../public.csv"):
        with pytest.raises(r.ReviewError):
            r.checked_path(path)
    symlink = tmp_path / "link"
    symlink.symlink_to(tmp_path / "absent")
    with pytest.raises(r.ReviewError):
        cv.sha(symlink)


@pytest.fixture
def quality_inputs(tmp_path, monkeypatch):
    groups = tuple(r.Group(i, (r.Variant(f"fake{i}", "SECRET", "en", "other"),)) for i in range(6))
    cohort = r.Cohort(groups, frozenset(), frozenset(), "a" * 64, "b" * 64)
    def log(reviewer, selected=range(6), flip=()):
        members = {i: groups[i].ids for i in selected}
        latest = {}
        for i in selected:
            fraud = "fraud" if i < 3 else "non-fraud"
            if i in flip:
                fraud = "non-fraud" if fraud == "fraud" else "fraud"
            latest[(i, f"fake{i}")] = dict(fraud=fraud, purpose="service")
        return r.ReviewLog(reviewer, cohort.pool_sha256, members, latest)
    logs = {"labels_prajval.jsonl": log("prajval"), "labels_reviewer2.jsonl": log("reviewer2", flip=(0,)),
            "labels_reviewer3.jsonl": log("reviewer3"), "labels_adjudicated.jsonl": log("adjudicated", selected=(0,))}
    inputs = replace(cv.Inputs(), **{key: tmp_path / name for key, name in (
        ("labels", "labels_prajval.jsonl"), ("reviewer2", "labels_reviewer2.jsonl"),
        ("reviewer3", "labels_reviewer3.jsonl"), ("adjudicated", "labels_adjudicated.jsonl"),
        ("sample", "sample.json"))})
    inputs.sample.write_text(json.dumps(dict(groups=list(range(6)), pool_sha256=cohort.pool_sha256,
        scored_sha256=cohort.scored_sha256, first_reviewer="prajval", seed=cv.SEEDS[0])))
    doc = tmp_path / "adjudication.md"
    doc.write_text("| 0 | fraud | service | F1 | reviewer2 |\n")
    monkeypatch.setattr(r, "read_log", lambda path: logs[Path(path).name])
    return cohort, inputs, doc, logs, log


def test_quality_gate_reports_both_comparisons(quality_inputs):
    cohort, inputs, doc, _, _ = quality_inputs
    first, third = cv.quality_gate(cohort, inputs, doc)
    assert first == pytest.approx(2 / 3) and third == 1.


@pytest.mark.parametrize("failure", ["incomplete", "low_kappa", "missing_sample", "missing_adjudication", "wrong_adjudication", "extra_override"])
def test_quality_and_label_preflight_refusals(quality_inputs, failure):
    cohort, inputs, doc, logs, make_log = quality_inputs
    if failure == "incomplete":
        logs["labels_prajval.jsonl"].latest.pop((5, "fake5"))
    elif failure == "low_kappa":
        logs["labels_reviewer3.jsonl"] = make_log("reviewer3", flip=(0, 1, 2))
    elif failure == "missing_sample":
        logs["labels_reviewer3.jsonl"] = make_log("reviewer3", selected=range(5))
    elif failure == "missing_adjudication":
        doc.write_text("")
    elif failure == "wrong_adjudication":
        logs["labels_adjudicated.jsonl"].latest[(0, "fake0")]["fraud"] = "non-fraud"
    else:
        logs["labels_adjudicated.jsonl"] = make_log("adjudicated", selected=(0, 4))
    with pytest.raises(cv.Refusal):
        cv.quality_gate(cohort, inputs, doc)


def test_public_loader_projects_train_and_never_models_other_splits(tmp_path):
    path, meta = tmp_path / "public.csv", tmp_path / "metadata.json"
    path.write_text("split,text,label,label_v2,source\n"
                    "test,DO_NOT_MODEL_TEST_TEXT,NOT_A_LABEL,INVALID,phones_pool\n"
                    "val,DO_NOT_MODEL_VAL_TEXT,INVALID,INVALID,phones_pool\n" +
                    "".join(f"train,INVENTED_PUBLIC_{i},{i % 2},{i % 2},fixture_public\n" for i in range(200)))
    meta.write_text(json.dumps(dict(pool_rows=0, mask_version="v2", csv_sha256={"messages.csv": cv.sha(path)})))
    inputs = replace(cv.Inputs(), public=path, public_meta=meta)
    texts, y = cv.public_training(inputs)
    assert len(texts) == len(y) == 200 and set(y) == {0, 1}
    assert all("DO_NOT_MODEL" not in text for text in texts)
    assert set(y) == {0, 1}
    meta.write_text(json.dumps(dict(pool_rows=1, mask_version="v2", csv_sha256={"messages.csv": cv.sha(path)})))
    with pytest.raises(cv.Refusal, match="metadata"):
        cv.public_training(inputs)


def test_public_loader_accepts_large_text_and_keeps_train_only(tmp_path):
    path, meta = tmp_path / "public.csv", tmp_path / "metadata.json"
    with path.open("w") as stream:
        stream.write("split,text,label,label_v2,source\n")
        stream.write("train," + "x" * 300_000 + ",0,0,fixture_public\n")
        stream.write("val,ordinary,INVALID,INVALID,fixture_public\n")
        stream.write("test,ordinary,INVALID,INVALID,fixture_public\n")
        for i in range(250):
            stream.write(f"train,ordinary,{i % 2},{i % 2},fixture_public\n")
    meta.write_text(json.dumps(dict(pool_rows=0, mask_version="v2", csv_sha256={"messages.csv": cv.sha(path)})))
    texts, y = cv.public_training(replace(cv.Inputs(), public=path, public_meta=meta))
    assert len(texts) == 251 and y.tolist() == [0, *([i % 2 for i in range(250)])]
    assert len(texts[0]) == 2_000


@pytest.mark.parametrize("projected_seconds,expected_mode,expected_n", [(1800, "all", 20002), (7200, "stratified_20000", 20000)])
def test_embedding_timing_plan_and_cache_before_metrics(tmp_path, monkeypatch, projected_seconds, expected_mode, expected_n):
    monkeypatch.setattr(cv, "OUT", tmp_path)
    monkeypatch.setattr(cv, "ignored_output", lambda p: Path(p))
    texts = tuple(str(i) for i in range(20002))
    y = np.arange(20002) % 2
    calls = []
    def encode(selected, *args, **kwargs):
        assert kwargs["embeddings"]
        values = np.array([int(text) for text in selected])
        calls.extend(values)
        return values[:, None].astype(np.float32)
    monkeypatch.setattr(cv, "encode_batches", encode)
    times = iter([100., 100. + projected_seconds * 200 / len(texts)])
    monkeypatch.setattr(cv.time, "monotonic", lambda: next(times))
    public, note = cv.public_embeddings(texts, y, object(), object(), "a" * 64)
    assert note["mode"] == expected_mode and note["selected"] == expected_n
    assert len(public.fraud) == expected_n
    assert len(set(calls)) == len(calls)  # the timing probe is reused, not encoded twice
    assert (tmp_path / "embedding_plan.json").exists()
    before = list(calls)
    again, same_note = cv.public_embeddings(texts, y, object(), object(), "a" * 64)
    assert calls == before and note == same_note
    assert np.array_equal(again.embeddings, public.embeddings)


def test_encoding_uses_attention_mask_mean_and_eval_inference(monkeypatch):
    import torch
    class Tokenizer:
        def __call__(self, texts, **kwargs):
            assert kwargs == dict(truncation=True, max_length=128, padding=True, return_tensors="pt")
            return dict(input_ids=torch.ones((len(texts), 3), dtype=torch.long),
                        attention_mask=torch.tensor([[1, 1, 0]] * len(texts)))
    class Model:
        def __call__(self, **kwargs):
            assert torch.is_inference_mode_enabled()
            n = len(kwargs["input_ids"])
            return SimpleNamespace(last_hidden_state=torch.tensor([[[2., 4.], [4., 8.], [90., 90.]]] * n),
                                   logits=torch.tensor([[1., 3.]] * n))
    got = cv.encode_batches(["invented"] * 3, Tokenizer(), Model(), embeddings=True, batch_size=2)
    assert got.dtype == np.float32 and got.tolist() == [[3., 6.]] * 3
    assert cv.encode_batches(["invented"], Tokenizer(), Model()).tolist() == [2.]


def test_invalid_embedding_note_cannot_become_a_report_text_channel(pool):
    result = synthetic_result(pool)
    summary = cv.summarize(pool, result, draws=2)
    pre = SimpleNamespace(fingerprints={"input_pool": "a" * 64}, kappas=(.489, .692))
    with pytest.raises(cv.Refusal, match="schema"):
        cv.render_report(pre, pool, result, summary, {"mode": pool.features.texts[0]}, 0)
    with pytest.raises(cv.Refusal, match="fingerprints"):
        cv.fingerprint_lines({pool.features.texts[0]: "a" * 64})


def test_complete_synthetic_execution_writes_plan_before_metrics_and_final_report(pool, public, tmp_path, monkeypatch):
    out, report = tmp_path / "experiments", tmp_path / "reports/result.md"
    monkeypatch.setattr(cv, "OUT", out)
    monkeypatch.setattr(cv, "REPORT", report)
    monkeypatch.setattr(cv, "ignored_output", lambda p: Path(p))
    pre = SimpleNamespace(fingerprints={"input_pool": "a" * 64}, kappas=(.489, .692))
    note = dict(mode="all", total=200, selected=200, seed=cv.SEEDS[0], probe_rows=200,
                probe_seconds=1., projected_seconds=1., selected_sha256="b" * 64)
    monkeypatch.setattr(cv, "preflight", lambda: pre)
    monkeypatch.setattr(cv, "prepare_features", lambda p: (pool, public, note, len(pool.rows)))
    original_verify = cv.verify_c0
    def verify(p):
        assert "Run incomplete" in report.read_text() and "Embedding plan fixed before metrics" in report.read_text()
        return original_verify(p, expected=(43, 43, 15, 15))
    monkeypatch.setattr(cv, "verify_c0", verify)
    cv.execute()
    final = report.read_text()
    assert "Run incomplete" not in final and "Decision:" in final
    assert "43/43" in final and "15/15" in final
    assert all(text not in final for text in pool.features.texts)
    assert set(p.name for p in out.iterdir()) == {"fold_audit.json", "outer_verdicts.npz"}
    fold_audit = json.loads((out / "fold_audit.json").read_text())
    assert len(fold_audit) == 15
    assert all(set(f["train_groups"]).isdisjoint(f["test_groups"]) for f in fold_audit)


def test_cli_errors_suppress_private_exception_details(monkeypatch, capsys):
    monkeypatch.setattr(cv, "install_access_guard", lambda: None)
    def fail():
        print("SECRET_FIXTURE_TEXT")
        raise ValueError("SECRET_FIXTURE_EXCEPTION")
    monkeypatch.setattr(cv, "execute", fail)
    assert cv.main([]) == 1
    captured = capsys.readouterr()
    assert "SECRET" not in captured.out + captured.err
    assert "No private details" in captured.err


def test_model_fingerprints_allow_only_config_weights_and_tokenizer(tmp_path):
    for name in ("config.json", "model.safetensors", "tokenizer.json", "predictions_test.csv", "train_log.txt"):
        (tmp_path / name).write_text("INVENTED ARTIFACT")
    assert {p.name for p in cv.model_files(tmp_path)} == {"config.json", "model.safetensors", "tokenizer.json"}
    assert cv.is_model_artifact("model-00001-of-00002.safetensors")
    assert cv.is_model_artifact("pytorch_model.bin.index.json")
    assert not cv.is_model_artifact("predictions.bin")
    assert not cv.is_model_artifact("../config.json")


def test_base_snapshot_allows_hf_blob_links_without_reading_prediction_files(tmp_path, monkeypatch):
    import huggingface_hub
    blobs, snapshot = tmp_path / "blobs", tmp_path / "snapshot"
    blobs.mkdir()
    snapshot.mkdir()
    for name in ("config.json", "pytorch_model.bin"):
        blob = blobs / name
        blob.write_text("INVENTED BASE ARTIFACT")
        (snapshot / name).symlink_to(blob)
    (snapshot / "predictions_test.csv").write_text("NEVER READ THIS")
    monkeypatch.setattr(huggingface_hub, "snapshot_download", lambda *a, **k: str(snapshot))
    path, files = cv.local_base_snapshot()
    assert path == snapshot and {name for name, _ in files} == {"config.json", "pytorch_model.bin"}
    assert all(p.parent == blobs for _, p in files)


@pytest.fixture
def access_guard(tmp_path, monkeypatch):
    """Capture the process-only hook without installing it in the pytest process."""
    hooks = []
    monkeypatch.setattr(cv, "OUT", tmp_path / "outputs")
    monkeypatch.setattr(cv, "REPORT", tmp_path / "reports/result.md")
    monkeypatch.setattr(sys, "addaudithook", hooks.append)
    # Register restoration before install_access_guard changes this process state.
    for key in ("TMPDIR", "TORCHINDUCTOR_CACHE_DIR"):
        monkeypatch.setenv(key, os.environ.get(key, ""))
    monkeypatch.setattr(cv.tempfile, "tempdir", cv.tempfile.tempdir)
    cv.install_access_guard()
    assert len(hooks) == 1
    return hooks[0]


@pytest.mark.parametrize("destination", [
    ROOT / "src/fixture-denied.txt",
    ROOT / "tests/fixture-denied.txt",
    ROOT / "docs/fixture-denied.txt",
    ROOT / "data/collected/phones/review/fixture-denied.txt",
    ROOT / "data/collected/phones/experiments/fixture-denied.txt",
    Path.home() / "fixture-denied.txt",
    Path.home() / ".cache/huggingface/fixture-denied.txt",
])
def test_access_guard_refuses_outside_writes_with_path_only(access_guard, destination):
    # Dispatch only the event: never open or inspect any of these real directories.
    with pytest.raises(cv.Refusal) as error:
        access_guard("open", (str(destination), "w", os.O_WRONLY | os.O_CREAT))
    assert str(error.value) == f"A dependency attempted to write outside the experiment outputs: {destination}"
    assert "INVENTED_SECRET_CONTENT" not in str(error.value)


@pytest.mark.parametrize("mode,flags", [
    ("w", 0), ("a", 0), ("x", 0), ("r+", 0),
    (None, os.O_WRONLY), (None, os.O_RDWR), (None, os.O_CREAT), (None, os.O_TRUNC),
])
def test_access_guard_detects_every_write_mode(access_guard, tmp_path, mode, flags):
    path = tmp_path / "outside.txt"
    with pytest.raises(cv.Refusal, match=str(path)):
        access_guard("open", (os.fsencode(path), mode, flags))


def test_access_guard_output_boundary_and_protected_diagnostics(access_guard, tmp_path):
    for path in (cv.OUT / "numeric.npz", cv.OUT / "nested/cache.lock", cv.REPORT,
                 cv.REPORT.parent / ".sms-v2-fixture", Path(os.devnull)):
        access_guard("open", (path, "wb", os.O_WRONLY | os.O_CREAT))
    # Read access to public model files remains possible; no bytes are opened here.
    access_guard("open", (Path.home() / ".cache/huggingface/public-model.bin", "rb", os.O_RDONLY))
    for path in (tmp_path / "outputs-sibling/cache", cv.REPORT.parent / "other.md",
                 cv.REPORT.parent / ".sms-v2-fixture-dir/child"):
        with pytest.raises(cv.Refusal):
            access_guard("open", (path, "w", 0))
    protected = tmp_path / "data/real/fixture.txt"
    with pytest.raises(r.ReviewError) as error:
        access_guard("open", (protected, "w", os.O_CREAT))
    assert str(error.value) == "Protected real-test paths are refused."
    assert str(protected) not in str(error.value)


def test_base_snapshot_preserves_dependency_write_refusal(access_guard, monkeypatch, tmp_path):
    import huggingface_hub
    path = tmp_path / "outside-cache/fixture.lock"
    def blocked(*args, **kwargs):
        access_guard("open", (path, "w", os.O_CREAT))
    monkeypatch.setattr(huggingface_hub, "snapshot_download", blocked)
    with pytest.raises(cv.Refusal) as error:
        cv.local_base_snapshot()
    assert str(error.value) == f"A dependency attempted to write outside the experiment outputs: {path}"


def test_guard_redirects_real_dependency_imports_and_temporary_writes(tmp_path):
    """Fresh process: exercise the installed hook, filelock probe and Torch cache."""
    script = r'''
import os
from pathlib import Path
import sys
import tempfile

root, fixture = map(Path, sys.argv[1:])
sys.path.insert(0, str(root / "src"))
sys.dont_write_bytecode = True

def private_tripwire(event, args):
    if event in ("open", "os.listdir", "os.scandir") and isinstance(args[0], (str, bytes, os.PathLike)):
        path = Path(os.path.abspath(os.fsdecode(args[0])))
        denied = (root / "data", root / "models", Path.home() / ".cache/huggingface")
        assert not any(path == p or p in path.parents for p in denied), "Private input attempted"
        assert path.name not in {"eval_real.py", "realguard.py"}, "Protected code attempted"
sys.addaudithook(private_tripwire)

import sms_v2_cv as cv
cv.OUT = fixture / "outputs"
cv.REPORT = fixture / "reports/result.md"
cv.REPORT.parent.mkdir()
scratch = cv.OUT / ".dependency-tmp"
inductor = scratch / "torchinductor"
inductor.mkdir(parents=True)
scratch.chmod(0o755)
inductor.chmod(0o755)
# Simulate both a cached tempfile location and inherited external cache overrides.
stale = fixture / "stale-system-temp"
tempfile.tempdir = str(stale)
os.environ.update(TMPDIR=str(stale), TORCHINDUCTOR_CACHE_DIR=str(stale / "inductor"))
hf_before = {k: os.environ.get(k) for k in ("HF_HOME", "HF_HUB_CACHE", "TRANSFORMERS_CACHE")}

def invented_execute():
    assert os.environ["TMPDIR"] == tempfile.gettempdir() == str(scratch)
    assert os.environ["TORCHINDUCTOR_CACHE_DIR"] == str(inductor)
    assert hf_before == {k: os.environ.get(k) for k in hf_before}
    import torch
    from transformers import AutoModel, AutoTokenizer, AutoModelForSequenceClassification
    import filelock
    from torch._inductor.runtime.cache_dir_utils import cache_dir
    assert cache_dir() == str(inductor)
    # The import-time filelock filesystem probe and an explicit repetition both
    # use the redirected tempfile directory under the real audit hook.
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "probe-source"
        source.touch()
        assert scratch in source.parents
    with tempfile.NamedTemporaryFile(mode="w+") as stream:
        stream.write("INVENTED_TEMPORARY_CONTENT")
        assert scratch in Path(stream.name).parents
    import joblib
    target = cv.OUT / "invented.joblib"
    joblib.dump({"invented": [1, 2]}, target)
    assert joblib.load(target) == {"invented": [1, 2]}
    cv.atomic_bytes(cv.OUT / "allowed.bin", b"INVENTED_OUTPUT", private=False)
    cv.atomic_bytes(cv.REPORT, b"INVENTED_REPORT", private=False)
    # Real open operations against invented outside destinations must fail before
    # contents reach disk, and the diagnostic must contain only the path.
    for path in (fixture / "src.txt", fixture / "review.txt", stale / "cache.txt"):
        try:
            path.write_text("INVENTED_SECRET_CONTENT")
        except cv.Refusal as error:
            assert str(error) == f"A dependency attempted to write outside the experiment outputs: {path}"
            assert "INVENTED_SECRET_CONTENT" not in str(error)
        else:
            raise AssertionError("Outside write was allowed")
    for directory in (scratch, inductor):
        assert directory.stat().st_mode & 0o777 == 0o700
    assert not stale.exists()

cv.execute = invented_execute
assert cv.main([]) == 0
'''
    environment = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                       HF_HUB_DISABLE_TELEMETRY="1", PYTHONDONTWRITEBYTECODE="1", TLDEXTRACT_CACHE="")
    result = subprocess.run([sys.executable, "-B", "-c", script, str(ROOT), str(tmp_path)],
                            capture_output=True, text=True, env=environment, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "INVENTED_SECRET_CONTENT" not in result.stdout + result.stderr
    assert (tmp_path / "outputs/allowed.bin").read_bytes() == b"INVENTED_OUTPUT"
    assert (tmp_path / "reports/result.md").read_bytes() == b"INVENTED_REPORT"
    assert not list((tmp_path / "reports").glob(".sms-v2-*"))
