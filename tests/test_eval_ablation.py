"""src/eval_ablation.py: the val-only reader and the metric helpers (no data file, no model, no network)."""
import csv, os, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "src")]
import eval_ablation as E


def test_split_rows_keeps_only_the_wanted_split(tmp_path):
    path = tmp_path / "m.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["text", "label", "source", "text_hash", "cluster_id", "language"])
        w.writeheader()
        for h, t in [("a", "val one"), ("b", "test row"), ("c", "train row"), ("d", "val two"), ("e", "no split")]:
            w.writerow({"text": t, "label": 0, "source": "s", "text_hash": h, "cluster_id": h, "language": "en"})
    split = {"a": "val", "b": "test", "c": "train", "d": "val"}
    rows = list(E.split_rows(path, split, "val"))
    assert [r["text_hash"] for r in rows] == ["a", "d"]
    assert all("test" not in r["text"] and "train" not in r["text"] for r in rows)


def test_metrics_count_suspicious_and_likely_as_flagged():
    y = np.array([1, 1, 0, 0, 1, 0])
    lv = np.array([2, 1, 1, 0, -1, 3])   # Can't judge (-1) and Promotional (3) are not flagged
    m = E.metrics(y, lv)
    assert (m["tp"], m["fp"], m["fn"]) == (2, 1, 1)
    assert abs(m["f1"] - 2 * 2 / (2 * 2 + 1 + 1)) < 1e-12
    assert abs(m["false_alarm"] - 1 / 3) < 1e-12
    m2 = E.metrics(y, lv, at=2)
    assert (m2["tp"], m2["fp"], m2["fn"]) == (1, 0, 2)


def test_reliability_is_zero_for_a_calibrated_head_and_positive_otherwise():
    p = np.array([0.05] * 20 + [0.95] * 20)
    y = np.array([1] + [0] * 19 + [1] * 19 + [0])
    assert E.reliability(y, p)[1] < 1e-12
    assert abs(E.reliability(y, p + 0.04)[1] - 0.04) < 1e-9   # every score 0.04 too high
    assert E.reliability(y, p, equal_mass=True)[1] < 1e-12


def test_temperature_fit_recovers_a_known_temperature():
    rng = np.random.default_rng(0)
    z = rng.normal(0, 4, 20000)
    y = (rng.random(20000) < 1 / (1 + np.exp(-z / 2.0))).astype(float)   # true T = 2 on these logits
    p = 1 / (1 + np.exp(-z))
    assert abs(E.fit_T(y, p) - 2.0) < 0.1


def test_cluster_bootstrap_interval_contains_the_point_estimate():
    rng = np.random.default_rng(1)
    y = rng.integers(0, 2, 400)
    lv = np.where(rng.random(400) < 0.85, y, 1 - y)
    clusters = np.array([f"c{i // 2}" for i in range(400)])
    lo, hi = E.cluster_ci(y, lv, clusters)
    assert lo <= E.metrics(y, lv)["f1"] <= hi
