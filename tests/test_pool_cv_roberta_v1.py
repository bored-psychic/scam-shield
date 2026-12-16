"""Tests for src/pool_cv_roberta_v1.py on INVENTED rows only. Nothing here opens the pool, data/real/ or any private file.

  P1  folds share no merged group; the integrity check refuses a straddling group
  P2  the inner split shares no group with the fitted part; the public sample is uniform, seeded and without replacement
  P3  public rows come from TRAIN only (package and split_map must agree), and a non-train row in split_map is refused
  P4  the cut-off rule equals finetune.thresholds
  P5  the metrics agree with Run A's metric code; recall-at-FPR on hand-made curves; weights act like row multiplicity
  P6  paired bootstrap: A1 ranking metrics are identical to A0's by construction (difference exactly 0)
  P7  decision rules (A2 on recall@10%FA, A1 on F1 and recall) behave as pre-registered
  P8  end to end on a synthetic pool: no held-out row used for training or cut-offs, the report holds no message text,
      resumption never refits a stored fold, an A0 outside the band stops before any arm
  P9  (model) the A0 scoring path reproduces RobertaScorer on invented rows; the fine-tuning path runs and changes the weights
"""
import csv
import importlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
import pool_cv_roberta_v1 as P  # noqa: E402

HAVE_BUNDLE = (P.BUNDLE / "model" / "model.safetensors").exists()


def synthetic(n=400, scam=60, seed=0):
    rng = np.random.default_rng(seed)
    y = np.zeros(n, dtype=int)
    y[rng.choice(n, scam, replace=False)] = 1
    merged = np.arange(n)
    for i in range(0, n - 1, 7):                      # some two-row groups
        merged[i + 1] = merged[i]
    _, merged = np.unique(merged, return_inverse=True)
    return y, merged


# ---------------------------------------------------------------- P1, P2
def test_folds_share_no_group():
    y, merged = synthetic()
    assign = P.sgkf_assignment(y, merged)
    P.check_fold_integrity(y, merged, assign)
    for k in range(P.N_FOLDS):
        assert set(merged[assign == k]).isdisjoint(merged[assign != k])


def test_integrity_check_refuses_a_straddling_group():
    y, merged = synthetic()
    assert merged[0] == merged[1]                         # rows 0 and 1 are one group in the fixture
    assign = P.sgkf_assignment(y, merged)
    bad = assign.copy()
    bad[1] = (assign[0] + 1) % P.N_FOLDS
    with pytest.raises(P.CheckError):
        P.check_fold_integrity(y, merged, bad)


def test_inner_split_and_public_sample():
    y, merged = synthetic()
    assign = P.sgkf_assignment(y, merged)
    for k in range(P.N_FOLDS):
        tr = np.flatnonzero(assign != k)
        fit, val = P.inner_split(tr, y, merged, k)
        assert set(fit) | set(val) == set(tr) and set(fit).isdisjoint(val)
        assert set(merged[fit]).isdisjoint(merged[val])
        assert set(val).isdisjoint(np.flatnonzero(assign == k)) and set(fit).isdisjoint(np.flatnonzero(assign == k))
        assert len(np.unique(y[val])) == 2
    pool = np.arange(1000)
    a, b = P.sample_public(pool, 120, 2), P.sample_public(pool, 120, 2)
    assert (a == b).all() and len(set(a)) == 120
    assert not (P.sample_public(pool, 120, 3) == a).all()
    with pytest.raises(P.CheckError):
        P.sample_public(pool, 2000, 0)


# ---------------------------------------------------------------- P3
def write_csv(path, fieldnames, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def test_public_rows_are_train_only(tmp_path):
    pkg, sm = tmp_path / "messages.csv", tmp_path / "split_map.csv"
    rows = [dict(text=f"PUBLIC-{i}", label=i % 2, split=["train", "val", "test", "adv_test"][i % 4], text_hash=f"h{i}") for i in range(40)]
    write_csv(pkg, ["text", "label", "split", "text_hash"], rows)
    write_csv(sm, ["text_hash", "split"], [dict(text_hash=r["text_hash"], split=r["split"]) for r in rows])
    texts, labels = P.read_public(pkg, sm, strict=False)
    assert len(texts) == 10 and all(t in {f"PUBLIC-{i}" for i in range(0, 40, 4)} for t in texts) and len(labels) == 10
    write_csv(sm, ["text_hash", "split"], [dict(text_hash=r["text_hash"], split="val" if r["text_hash"] == "h0" else r["split"]) for r in rows])
    with pytest.raises(P.CheckError):
        P.read_public(pkg, sm, strict=False)


def test_strict_public_read_pins_the_hashes(tmp_path):
    pkg, sm = tmp_path / "m.csv", tmp_path / "s.csv"
    write_csv(pkg, ["text", "label", "split", "text_hash"], [dict(text="x", label=0, split="train", text_hash="h")])
    write_csv(sm, ["text_hash", "split"], [dict(text_hash="h", split="train")])
    with pytest.raises(P.CheckError):
        P.read_public(pkg, sm, strict=True)


# ---------------------------------------------------------------- P4
def test_cutoff_rule_equals_finetune_thresholds():
    finetune = importlib.import_module("finetune")
    for seed in range(4):
        rng = np.random.default_rng(seed)
        y = (rng.random(600) < 0.15).astype(int)
        s = np.clip(rng.normal(0.25 + 0.45 * y, 0.22), 0, 1)
        assert P.cutoff_rule(y, s)["suspicious"] == finetune.thresholds(y, s)[0]
        assert P.cutoff_rule(y, s)["likely"] == finetune.thresholds(y, s)[1]


# ---------------------------------------------------------------- P5
def test_metrics_match_run_a():
    runa = importlib.import_module("score_pool_muril_relabel_v1")
    runa.np = np
    rng = np.random.default_rng(3)
    y = (rng.random(500) < 0.2).astype(int)
    s = np.round(np.clip(rng.normal(0.3 + 0.35 * y, 0.2), 0, 1), 2)          # rounding creates ties
    w = rng.integers(0, 4, 500).astype(float)
    for weights in (np.ones(500), w):
        ref = runa.metric(y, s, 0.5, weights)
        got = P.arm_stats(P.Ranker(y, s), y, s >= 0.5, weights)
        assert got["AUROC"] == pytest.approx(ref["AUROC"], abs=1e-12)
        assert got["recall"] == pytest.approx(ref["recall"]) and got["FA"] == pytest.approx(ref["FPR"]) and got["F1"] == pytest.approx(ref["F1"])


def test_recall_at_fpr_hand_curves():
    # 2 scam, 4 genuine; scores: scam 0.9, 0.5; genuine 0.8, 0.4, 0.3, 0.2
    y = np.array([1, 1, 0, 0, 0, 0])
    s = np.array([0.9, 0.5, 0.8, 0.4, 0.3, 0.2])
    tpr, fpr = P.Ranker(y, s).curve(np.ones(6))
    assert P.recall_at_fpr(tpr, fpr, 0.0) == 0.5            # the top-scored scam is found before any false alarm
    assert P.recall_at_fpr(tpr, fpr, 0.25) == 1.0           # one false alarm of four lets in the second scam
    assert P.recall_at_fpr(tpr, fpr, 0.125) == pytest.approx(0.5)    # still on the flat part (0,0.5)-(0.25,0.5)
    assert P.recall_at_fpr(tpr, fpr, 1.0) == 1.0


def test_weights_act_like_multiplicity():
    rng = np.random.default_rng(5)
    y = (rng.random(120) < 0.3).astype(int)
    s = rng.random(120)
    mult = rng.integers(0, 3, 120)
    rep = np.repeat(np.arange(120), mult)
    a = P.arm_stats(P.Ranker(y, s), y, s >= 0.5, mult.astype(float))
    b = P.arm_stats(P.Ranker(y[rep], s[rep]), y[rep], s[rep] >= 0.5, np.ones(len(rep)))
    for m in P.METRICS:
        assert a[m] == pytest.approx(b[m])


def test_undefined_metrics_are_na_not_zero():
    y = np.zeros(10, dtype=int)
    st = P.arm_stats(P.Ranker(y, np.linspace(0, 1, 10)), y, np.ones(10, dtype=bool), np.ones(10))
    assert st["AUROC"] is None and st["R10"] is None and st["recall"] is None and st["F1"] == 0.0


# ---------------------------------------------------------------- P6, P7
def boot_inputs(seed=1):
    rng = np.random.default_rng(seed)
    y, merged = synthetic(300, 45, seed)
    a0 = np.clip(rng.normal(0.25 + 0.3 * y, 0.2), 0, 1)
    a2 = np.clip(a0 + rng.normal(0, 0.08, 300) + 0.1 * y, 0, 1)
    flags = {"A0": a0 >= 0.4, "A1": a0 >= 0.3, "A2": a2 >= 0.35}
    return y, merged, {"A0": a0, "A1": a0, "A2": a2}, flags


def test_a1_ranking_metrics_equal_a0_by_construction():
    y, merged, scores, flags = boot_inputs()
    res = P.bootstrap(y, merged, scores, flags, reps=60)
    for m in ("AUROC", "R10", "R5"):
        assert res["diff"]["A1"][m]["value"] == 0 and res["diff"]["A1"][m]["ci"] == [0.0, 0.0]
    assert res["diff"]["A1"]["F1"]["ci"][0] != 0 or res["diff"]["A1"]["F1"]["ci"][1] != 0
    again = P.bootstrap(y, merged, scores, flags, reps=60)
    assert again == res                                   # seeded and deterministic


def test_decision_rules():
    base = dict(point={"A0": dict(recall=0.5), "A1": dict(recall=0.6), "A2": dict(recall=0.5)},
                diff={"A1": dict(F1=dict(ci=[0.01, 0.2])), "A2": dict(R10=dict(ci=[0.02, 0.3]))})
    v = P.verdict(base)
    assert v["A1"] == "helps" and v["A2"] == "helps"
    base["point"]["A1"]["recall"] = 0.49                                        # recall below A0: not shown
    base["diff"]["A2"]["R10"]["ci"] = [0.0, 0.3]                                # lower bound not above 0: not shown
    v = P.verdict(base)
    assert v["A1"] == "not shown" and v["A2"] == "not shown"
    base["point"]["A1"]["recall"] = 0.6
    base["diff"]["A1"]["F1"]["ci"] = [-0.01, 0.2]
    assert P.verdict(base)["A1"] == "not shown"


# ---------------------------------------------------------------- P8
def fake_world(tmp_path, band_ok=True):
    y, merged = synthetic(300, 45, 7)
    assign = P.sgkf_assignment(y, merged)
    texts = [f"POOLSECRET-{i}-a-message-body" for i in range(len(y))]
    public = [f"PUBLICSECRET-{i}" for i in range(500)]
    plabels = [i % 4 == 0 and 1 or 0 for i in range(500)]
    rng = np.random.default_rng(11)
    a0 = rng.random(len(y)) * 0.4                          # all below the shipped cut-off 0.416
    scam, gen = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    hit = scam[: int(round(0.39 * len(scam)))] if band_ok else scam
    fa = gen[: int(round(0.13 * len(gen)))] if band_ok else gen
    a0[hit] = 0.9
    a0[fa] = 0.9
    table = dict(zip(texts, a0))
    calls = dict(fit=0, scored=[])

    def score(ts):
        return np.array([table[t] for t in ts])

    def fit_score(ts, labels, to_score):
        calls["fit"] += 1
        calls["scored"].append(list(ts))
        outs = []
        for lst in to_score:
            outs.append(np.array([min(1.0, table[t] * 0.9 + 0.05) for t in lst]))
        return outs
    return y, merged, assign, texts, public, plabels, dict(score=score, fit_score=fit_score), calls


def test_end_to_end_no_text_in_report_and_no_leak(tmp_path):
    y, merged, assign, texts, public, plabels, hooks, calls = fake_world(tmp_path)
    out = tmp_path / "private"
    out.mkdir()
    res = P.run_experiment(texts, y, merged, assign, public, plabels, out, hooks, log=lambda m: None)
    assert "stopped" not in res and calls["fit"] == P.N_FOLDS
    for k, trained_on in enumerate(calls["scored"]):                     # no held-out pool row was a training text
        held = {texts[i] for i in np.flatnonzero(assign == k)}
        assert not (held & set(trained_on))
        pool_in = [t for t in trained_on if t.startswith("POOLSECRET")]
        pub_in = [t for t in trained_on if t.startswith("PUBLICSECRET")]
        assert len(pool_in) == len(pub_in) > 0                           # equal-sized mixture
    report = P.render(res, dict(prereg_commit="abc1234", prereg_time="2026-12-16T06:43:21+05:30", provenance={"k": "v"}))
    assert "POOLSECRET" not in report and "PUBLICSECRET" not in report and "message-body" not in report
    assert "identical to A0 by construction" in report
    stored = sorted(p.name for p in out.iterdir())
    assert stored == ["a0_scores.json"] + [f"a2_fold{k}.json" for k in range(P.N_FOLDS)]
    # resumption: the stored folds are reused, nothing is refitted
    again = P.run_experiment(texts, y, merged, assign, public, plabels, out, hooks, log=lambda m: None)
    assert calls["fit"] == P.N_FOLDS and again["point"] == res["point"]


def test_cutoffs_use_training_side_only(tmp_path, monkeypatch):
    y, merged, assign, texts, public, plabels, hooks, calls = fake_world(tmp_path)
    seen = []
    real = P.cutoff_rule

    def spy(yy, ss):
        seen.append(len(yy))
        return real(yy, ss)
    monkeypatch.setattr(P, "cutoff_rule", spy)
    out = tmp_path / "p2"
    out.mkdir()
    P.run_experiment(texts, y, merged, assign, public, plabels, out, hooks, log=lambda m: None)
    sizes = [int((assign != k).sum()) for k in range(P.N_FOLDS)]
    assert seen[0::2] == sizes                                           # A1: the whole training part, nothing of the held-out fold
    assert all(n < s for n, s in zip(seen[1::2], sizes))                 # A2: a strict subset (inner validation)


def test_a0_outside_band_stops_before_any_arm(tmp_path):
    y, merged, assign, texts, public, plabels, hooks, calls = fake_world(tmp_path, band_ok=False)
    out = tmp_path / "private"
    out.mkdir()
    res = P.run_experiment(texts, y, merged, assign, public, plabels, out, hooks, log=lambda m: None)
    assert "stopped" in res and calls["fit"] == 0
    assert "No arm was interpreted" in P.render(res, dict(prereg_commit="x", prereg_time="y", provenance={}))


def test_source_has_no_network_code():
    src = (ROOT / "src/pool_cv_roberta_v1.py").read_text()
    assert not any(w in src for w in ("import requests", "urllib", "import socket", "http.client"))


# ---------------------------------------------------------------- P9
@pytest.mark.skipif(not HAVE_BUNDLE, reason="shipped RoBERTa bundle not on this machine")
def test_a0_path_reproduces_robertascorer_on_invented_rows():
    from shield import config
    from shield.messages.text_head import RobertaScorer
    from textprep import model_text
    scorer = RobertaScorer(config.ROBERTA_DIR, "cpu")
    assert scorer.T == P.TEMPERATURE and scorer.thresholds[0] == P.SHIPPED_CUT
    invented = ["Your parcel is held. Pay Rs 49 at http://pay.example.invalid/x to release it today.",
                "Dear customer your account will be blocked, update KYC now.",
                "Hi, lunch at 1? I will be at the usual place.",
                "Your OTP is 123456. Do not share it with anyone.",
                "Congratulations, you won a prize! Send your bank details to claim.",
                "Meeting moved to 4 pm, see you there."]
    texts = [model_text(t, mask_pii=True, mask_version="v2") for t in invented]
    model, tok = P.load_model()
    mine = P.score_texts(model, tok, texts, "cpu")
    ref = np.array([scorer.score(t) for t in texts])
    assert np.max(np.abs(mine - ref)) < 1e-4


@pytest.mark.skipif(not HAVE_BUNDLE, reason="shipped RoBERTa bundle not on this machine")
def test_finetune_path_runs_and_changes_scores(monkeypatch):
    monkeypatch.setitem(P.RECIPE, "epochs", 1)
    texts = ["Pay Rs 10 now at <URL> or lose your account", "See you at lunch", "Your KYC is expired, click <URL>", "Happy birthday!"] * 2
    labels = [1, 0, 1, 0] * 2
    model, tok = P.load_model()
    before = P.score_texts(model, tok, texts[:4], "cpu")
    tuned, tok2 = P.finetune(texts, labels, "cpu")
    after = P.score_texts(tuned, tok2, texts[:4], "cpu")
    assert np.isfinite(after).all() and not np.allclose(before, after)
    assert not tuned.training
