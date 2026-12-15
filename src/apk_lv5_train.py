"""Lv5a-3 trainer: tune inside train, refit, designate, lock thresholds, calibrate, save and verify.

Spec: docs/plans/apk_benchmark_prereg_v1_amendment_1.md ("Tuning, designation and thresholds", "Bundle and
freeze record", owner decisions) and docs/plans/apk_lv5a_design.md (OD1-OD19, sections 6, 7, 10, 13).

Order of work (design 6.8). The baseline-reproduction preflight reads validation for its verdict only.
For selection, validation is read after every trial is cross-validated and every locked model is refitted
(OD3, D11):
 1. per protocol: load the training side, cross-validate the 30 registered trials per model on the registered
    folds (cached per model and protocol), refit each best trial and the baselines (b) and (c);
 2. load both validation sides; score every locked model;
 3. A best-F1 cutoffs (OD8, OD15), the cutoff-at-minimum stop, designation (OD2), P:70 operating points,
    Platt fits (OD7), stability (7.2) and coverage (OD10);
 4. stage every bundle, check it through the Lv5a-1 loader (parity in process and in a spawned worker),
    refit from scratch for determinism, measure worker memory; only if every check passes are the bundles
    published and the records written. Any failure removes the staging folder: no bundle is written.
No acceptance sidecar is written (Lv5a-4 does that, on a pass only). Dev-test stays unopened. The time
loader's K1 guard checks the final-holdout membership digest and keys.
"""
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version as installed_version
import json
import math
import multiprocessing
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np
import pandas as pd

import apk_models as models
import apk_splits as splits
from shield.apps import features_v2 as recipe

LOCKED = ("lr", "hgb", "lightgbm", "baseline_count", "baseline_recipe")
REPORTED_VERSIONS = ("numpy", "scikit-learn", "lightgbm", "threadpoolctl", "skops", "scipy", "pandas")
CODE_FILES = ("src/apk_models.py", "src/apk_lv5_train.py", "scripts/apk_lv5_fit.py")
WATCHDOG_MIB = 1536.0                                                        # src/shield/apps/pool.py:64


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _versions():
    return {name: installed_version(name) for name in REPORTED_VERSIONS}


def _clock(seconds):
    seconds = int(round(seconds))
    hours, rest = divmod(seconds, 3600)
    return (f"{hours}h{rest // 60:02d}m" if hours else f"{rest // 60}m{rest % 60:02d}s")


def code_digest(root=None):
    root = splits.ROOT if root is None else root
    return _sha(b"".join((Path(root) / name).read_bytes() for name in CODE_FILES))


def clean_commit(run=subprocess.run, cwd=None):
    """A real run needs a clean tracked tree; returns the commit."""
    cwd = splits.ROOT if cwd is None else cwd
    status = run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=cwd, capture_output=True,
                 text=True, check=True).stdout
    if status.strip():
        raise models.HarnessError("The tracked tree is dirty; commit first (a real run records a clean commit):\n"
                                  + status.rstrip())
    return run(["git", "rev-parse", "HEAD"], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


# ------------------------------------------------------------------------------------------------------
# Inputs: the real, digest-verified route and the synthetic one used by tests
# ------------------------------------------------------------------------------------------------------

class RealInputs:
    """The amendment's load route. Construction runs every preflight check before any tuning."""

    real = True

    def __init__(self, root, out_dir, reproduce, *, git=None):
        self.root = root
        self.pins = models.check_amendment_pins()
        self.commit = (clean_commit if git is None else git)()
        text = models.verify_amendment()                       # OD6 (D9)
        self.digests = models.amendment_file_digests(text)
        with models.guarded(root) as guard:
            summary = reproduce(out_dir)                        # baseline reproduction re-checked first
        if summary.get("verdict") != "BASELINES REPRODUCED":
            raise models.StopForOwner(f"Baseline reproduction failed: {summary.get('first_difference')}")
        self.preflight_files_opened = list(dict.fromkeys([*guard.opened, *summary["files_opened"]]))
        self.trial_raw = (Path(out_dir) / "trials_lv5.json").read_bytes()
        self.trials = models.load_trials(self.trial_raw, self.digests["trials_lv5.json"])   # D10
        self.fold_raw = {}
        for protocol in ("A", "B"):
            raw = (Path(out_dir) / f"folds_{protocol}.csv").read_bytes()
            if _sha(raw) != self.digests[f"folds_{protocol}.csv"]:
                raise models.HarnessError(f"folds_{protocol}.csv SHA-256 differs from the amendment (D10)")
            self.fold_raw[protocol] = raw
        self.sources = None
        self.provenance = real_provenance(self)

    def _side(self, name):
        membership = models.load_membership(name)
        if self.sources is None:
            self.sources = models._sources()
        return models._select(membership, self.sources)

    def load_train(self, protocol):
        return self._side(models.PROTOCOLS[protocol][0])

    def load_validation(self, protocol):
        return self._side(models.PROTOCOLS[protocol][1])

    def folds(self, protocol, train):
        folds = models.load_folds(self.fold_raw[protocol], self.digests[f"folds_{protocol}.csv"], train, protocol)
        rebuilt = models.build_a_folds(train) if protocol == "A" else models.build_b_blocks(train)[0]
        if models.fold_bytes(rebuilt) != self.fold_raw[protocol]:
            raise models.HarnessError(f"folds_{protocol}.csv differs from the registered rule applied to train")
        return folds


def real_provenance(inputs):
    prereg = splits.PREREG.read_text()
    columns = json.loads((splits.ROOT / "src/shield/apps/features_v2_columns.json").read_text())
    return {
        "synthetic": False, "commit": inputs.commit,
        "prereg_sha256": models.PREREG_SHA256, "amendment_sha256": models.AMENDMENT_SHA256,
        # K4: the eight digests are copied from the pre-registration text; no Lv5 code hashes a protected file.
        "membership_sha256": dict(re.findall(r"^\| `([a-z_]+)\.csv` \| `([0-9a-f]{64})` \|$", prereg, re.MULTILINE)),
        "source_sha256": {name: {"zip": z, "csv": c} for name, (z, c) in splits.prereg_source_digests().items()},
        "recipe": {"version": recipe.RECIPE_VERSION, "hash": recipe.RECIPE_HASH,
                   "upstream_revision": columns["repository_revision"]},
        "trials_sha256": _sha(inputs.trial_raw),
        "folds_sha256": {p: _sha(raw) for p, raw in inputs.fold_raw.items()},
        "pins": inputs.pins,
    }


class SyntheticInputs:
    """Generated data with the real shapes (families, packages, dates). Never touches SHIELD_APK_DATA_ROOT."""

    real = False

    def __init__(self, rows=1200, seed=7, trials_per_model=3, trials=None, flip_validation=False,
                 commit="synthetic"):
        self.data = synthetic_data(rows, seed)
        if flip_validation:
            for protocol in ("A", "B"):
                frame, x = self.data[protocol]["validation"]
                self.data[protocol]["validation"] = (frame.assign(label=1 - frame.label), x)
        drawn = models.draw_trials() if trials is None else trials
        if trials is None:
            drawn["trials"] = {m: drawn["trials"][m][:trials_per_model] for m in models.MODEL_TYPES}
            drawn["trials_per_model"] = trials_per_model
        self.trials = drawn
        self.requested = []
        self.provenance = {"synthetic": True, "commit": commit, "seed": seed, "rows": rows,
                           "prereg_sha256": models.PREREG_SHA256, "amendment_sha256": models.AMENDMENT_SHA256,
                           "trials_sha256": _sha(models.trial_bytes(drawn)),
                           "recipe": {"version": recipe.RECIPE_VERSION, "hash": recipe.RECIPE_HASH}}

    def load_train(self, protocol):
        self.requested.append(models.PROTOCOLS[protocol][0])
        return self.data[protocol]["train"]

    def load_validation(self, protocol):
        self.requested.append(models.PROTOCOLS[protocol][1])
        return self.data[protocol]["validation"]

    def folds(self, protocol, train):
        folds = models.build_a_folds(train) if protocol == "A" else models.build_b_blocks(train)[0]
        self.provenance.setdefault("folds_sha256", {})[protocol] = _sha(models.fold_bytes(folds))
        return folds


def synthetic_data(rows=1200, seed=7, features=len(recipe.NAMES)):
    """A: malware families + benign packages, a few packages shared across families; B: dated packages.

    The bit matrices are F-ordered uint8, the layout the real load route returns (DataFrame.to_numpy of one
    uint8 block in apk_models._select). Lv5a-3 run 1 stopped on a parity difference that only this layout
    shows (reports/apk_lv5_run_log.md); C-ordered synthetic matrices had hidden it."""
    rng = np.random.default_rng(seed)
    benign_p = rng.uniform(0.02, 0.25, features)

    def profile():
        shift = rng.normal(0, 0.3, features) * (rng.random(features) < 0.25)
        return np.clip(benign_p + shift + 0.05, 0.01, 0.95)

    families = [profile() for _ in range(14)]

    def bits(p, n):
        return (rng.random((n, features)) < p).astype(np.uint8)

    def a_side(n, family_ids, first_group, side):
        malware, benign = n * 45 // 100, n - n * 45 // 100
        sizes = np.maximum(20, rng.dirichlet(np.ones(len(family_ids))) * malware).astype(int)
        parts, frames = [], []
        row = 0
        for group, (family, size) in enumerate(zip(family_ids, sizes)):
            parts.append(bits(families[family], size))
            packages = [f"{side}m{family}_{i // 2}" for i in range(size)]
            frames.append(pd.DataFrame({"label": 1, "group_id": group, "Package": packages,
                                        "MalFamily": f"fam{family}"}))
        benign_packages = benign * 2 // 3
        unit = np.sort(rng.integers(0, benign_packages, benign))
        parts.append(bits(benign_p, benign))
        frames.append(pd.DataFrame({"label": 0, "group_id": first_group + unit,
                                    "Package": [f"{side}b{u}" for u in unit], "MalFamily": ""}))
        frame = pd.concat(frames, ignore_index=True)
        if side == "t":                         # a few packages shared by two families cross A folds
            shared = rng.choice(np.flatnonzero(frame.label.eq(1)), size=max(4, len(frame) // 60), replace=False)
            frame.loc[shared, "Package"] = [f"tshared{i % 3}" for i in range(len(shared))]
        x = np.asfortranarray(np.vstack(parts))
        frame = frame.assign(file=np.where(frame.label.eq(1), "real_malware_v1.csv", "real_legitimate_v1.csv"))
        frame["row_index"] = np.arange(len(frame)) + (0 if side == "t" else 10 ** 6)
        frame["HighestModDate"] = "1/1/2012"
        return frame[["file", "row_index", "group_id", "label", "Package", "MalFamily", "HighestModDate"]], x

    def b_side(n, start, days):
        packages = n * 3 // 4
        unit = np.sort(rng.integers(0, packages, n))
        day = np.sort(rng.integers(0, days, packages))[unit]
        drift = np.clip(0.3 + day / days * 0.4, 0, 1)
        label = (rng.random(packages) < drift[np.searchsorted(unit, np.arange(packages)).clip(0, n - 1)])
        label = label.astype(int)[unit]
        x = np.where(label[:, None] == 1, bits(families[0], n), bits(benign_p, n)).astype(np.uint8)
        noise = bits(np.full(features, 0.08), n)
        x = np.asfortranarray(np.bitwise_xor(x, noise))
        dates = (pd.Timestamp(start) + pd.to_timedelta(day, unit="D")).strftime("%-m/%-d/%Y")
        frame = pd.DataFrame({"file": np.where(label == 1, "real_malware_v1.csv", "real_legitimate_v1.csv"),
                              "row_index": np.arange(n), "group_id": unit, "label": label,
                              "Package": [f"p{start[:4]}_{u}" for u in unit], "MalFamily": "",
                              "HighestModDate": dates})
        return frame, x

    a_train = a_side(rows, list(range(10)), 1000, "t")
    a_val = a_side(rows // 4, [10, 11], 5000, "v")
    b_train = b_side(rows, "2010-01-01", 1400)
    b_val = b_side(rows // 4, "2014-01-15", 600)
    b_val[0]["group_id"] += 10 ** 6
    return {"A": {"train": a_train, "validation": a_val}, "B": {"train": b_train, "validation": b_val}}


# ------------------------------------------------------------------------------------------------------
# Cross-validation (OD3) with a cache per (model, protocol) and progress lines
# ------------------------------------------------------------------------------------------------------

_CV = {}


def _cv_init(x, y, plan, protocol):
    _CV.clear()
    _CV.update(x=models.as_matrix(x), y=np.asarray(y, dtype=int), plan=plan, protocol=protocol)


def _cv_fit(model_type, trial, fixed, index):
    part = _CV["plan"][index]
    x, y, protocol = _CV["x"], _CV["y"], _CV["protocol"]
    estimator = models.make_estimator(model_type, trial, fixed)
    models.fit_estimator(model_type, estimator, x[part["train"]], y[part["train"]])
    scores = models.raw_margin(model_type, estimator, x[part["test"]])
    value = models.fold_metric(protocol, y[part["test"]], scores)
    sensitivity = None
    if part["sensitivity"] is not None:
        keep = np.isin(part["test"], part["sensitivity"])
        sensitivity = models.fold_metric(protocol, y[part["test"]][keep], scores[keep])
    return trial["trial"], part["fold"], value, sensitivity


class Progress:
    """Per (protocol, model) progress with elapsed time and a remaining-time estimate for the whole run."""

    def __init__(self, blocks, log):
        self.blocks, self.log = blocks, log          # [(protocol, model, fits)]
        self.start = time.monotonic()
        self.rate = {}                                # model -> seconds per fit, from finished blocks

    def remaining(self, block_index, done, block_elapsed):
        protocol, model, fits = self.blocks[block_index]
        current = block_elapsed / done if done else self.rate.get(model)
        total = (fits - done) * current if current else math.nan
        for _, other, n in self.blocks[block_index + 1:]:
            per_fit = self.rate.get(other, current)
            total += n * per_fit if per_fit else math.nan
        return total

    def tick(self, block_index, done, block_start, force=False):
        protocol, model, fits = self.blocks[block_index]
        if not force and done % max(1, fits // 10) and done != fits:
            return
        elapsed = time.monotonic() - block_start
        left = self.remaining(block_index, done, elapsed)
        estimate = "unknown" if math.isnan(left) else "~" + _clock(left)
        self.log(f"[tune {protocol}/{model}] {done}/{fits} fits | block {_clock(elapsed)} | "
                 f"run {_clock(time.monotonic() - self.start)} | remaining tuning {estimate}")

    def finish(self, block_index, seconds):
        protocol, model, fits = self.blocks[block_index]
        self.rate[model] = seconds / fits


def cross_validate(model_type, protocol, trials, fixed, x, y, plan, *, workers, progress, block):
    tasks = [(trial, index) for trial in trials for index in range(len(plan))]
    values = {}
    started = time.monotonic()
    progress.tick(block, 0, started, force=True)
    if workers <= 1:
        _cv_init(x, y, plan, protocol)
        for done, (trial, index) in enumerate(tasks, 1):
            number, fold, value, sensitivity = _cv_fit(model_type, trial, fixed, index)
            values[(number, fold)] = (value, sensitivity)
            progress.tick(block, done, started)
        _CV.clear()
    else:
        context = multiprocessing.get_context("spawn")
        with ProcessPoolExecutor(max_workers=workers, mp_context=context, initializer=_cv_init,
                                 initargs=(x, y, plan, protocol)) as pool:
            futures = [pool.submit(_cv_fit, model_type, trial, fixed, index) for trial, index in tasks]
            for done, future in enumerate(as_completed(futures), 1):
                number, fold, value, sensitivity = future.result()
                values[(number, fold)] = (value, sensitivity)
                progress.tick(block, done, started)
    progress.finish(block, time.monotonic() - started)
    results = []
    for trial in trials:
        folds = [values[(trial["trial"], part["fold"])] for part in plan]
        sensitivity = [s for _, s in folds] if protocol == "A" else None
        results.append(models.trial_result(trial["trial"], [v for v, _ in folds], sensitivity))
    return {"model": model_type, "protocol": protocol, "metric": models.CV_METRIC[protocol],
            "trials": results, "best_trial": models.select_best(results),
            "seconds": time.monotonic() - started}


class Cache:
    """Finished (model, protocol) CV results under the output folder; refused if anything they rest on differs."""

    def __init__(self, folder, base_key):
        self.folder, self.base_key = Path(folder), base_key

    def key(self, protocol, model, train_sha256, folds_sha256):
        return {**self.base_key, "protocol": protocol, "model": model, "train_sha256": train_sha256,
                "folds_sha256": folds_sha256}

    def path(self, protocol, model):
        return self.folder / f"cv_{protocol}_{model}.json"

    def get(self, key):
        path = self.path(key["protocol"], key["model"])
        if not path.exists():
            return None
        record = json.loads(path.read_text())
        differs = sorted(name for name in set(key) | set(record.get("key", {}))
                         if record.get("key", {}).get(name) != key.get(name))
        if differs:
            raise models.HarnessError(f"Cached result {path.name} was made with different {', '.join(differs)}; "
                                      "refusing it. Delete the file deliberately to recompute.")
        return record["result"]

    def put(self, key, result):
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.path(key["protocol"], key["model"])
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps({"key": key, "result": result}, indent=1) + "\n")
        temporary.replace(path)


def train_digest(train, x):
    keys = models.fold_bytes(train[["file", "row_index", "group_id", "label"]])
    return _sha(keys + np.ascontiguousarray(x, dtype=np.uint8).tobytes())


# ------------------------------------------------------------------------------------------------------
# Locked fits
# ------------------------------------------------------------------------------------------------------

def model_input(name, x):
    return np.asarray(x).sum(axis=1, keepdims=True) if name == "baseline_count" else x


def fit_locked(name, trials, best, x, y):
    """The refit of a chosen trial on the entire training side (OD3), or a registered baseline (P:82)."""
    if name.startswith("baseline_"):
        from sklearn.linear_model import LogisticRegression

        return models.fit_estimator("lr", LogisticRegression(**models.BASELINE_SETTINGS), model_input(name, x), y)
    trial = next(t for t in trials["trials"][name] if t["trial"] == best[name])
    return models.fit_estimator(name, models.make_estimator(name, trial, trials["fixed"][name]), x, y)


def model_type_of(name):
    return "lr" if name.startswith("baseline_") else name


def locked_scores(name, estimator, x):
    """Validation raw scores of a locked model, in the app's route (apk_models.app_margin)."""
    return models.app_margin(model_type_of(name), estimator, model_input(name, x))


APP_ROUTE_MAX_DIFF = 1e-9


def guard_app_route(protocol, name, estimator, x, scores):
    """In-run guard for the LR family: the app's per-row route and the library's batch route must agree.

    Validation scores, the parity expectation and the loader's scores all come from apk_models.app_margin,
    so a bug inside it would match itself. The independent route (cross-validation's raw_margin, one batch
    call) agrees with it to about 1e-14, never to 1e-9. Only reads: the batch result is used for this
    comparison and nowhere else."""
    if model_type_of(name) != "lr":
        return
    scores = np.asarray(scores, dtype=np.float64)
    batch = np.asarray(models.raw_margin("lr", estimator, model_input(name, x)), dtype=np.float64)
    if batch.shape != scores.shape:
        raise models.StopForOwner(f"App-route guard: {name} protocol {protocol} returned {scores.shape} scores, "
                                  f"the batch route {batch.shape}")
    difference = np.abs(scores - batch)
    worst = int(np.argmax(difference)) if len(difference) else 0
    if len(difference) and not difference[worst] <= APP_ROUTE_MAX_DIFF:     # also catches NaN
        raise models.StopForOwner(
            f"App-route guard: {name} protocol {protocol}: the per-row app route and the batch route differ by "
            f"max {float(difference[worst])!r} (limit {APP_ROUTE_MAX_DIFF}), first at validation row {worst}")


def serialise(name, estimator):
    if model_type_of(name) == "lightgbm":
        return estimator.booster_.model_to_string().encode("utf-8"), ".lgbm.txt"
    from skops.io import dumps

    return dumps(estimator), ".skops"


# ------------------------------------------------------------------------------------------------------
# Bootstrap readouts on a validation side (P:74, design 6.7 and 7.2)
# ------------------------------------------------------------------------------------------------------

def _draws(val, draws, seed=splits.SEED):
    """The registered unit bootstrap: the same draws for every model, in pooled_readout's order."""
    groups = pd.factorize(val.group_id, sort=True)[0]
    rng = np.random.default_rng(seed)
    for _ in range(draws):
        sampled = rng.integers(groups.max() + 1, size=groups.max() + 1)
        yield np.bincount(sampled, minlength=groups.max() + 1)[groups]


def _weighted_curve(prepared, weights):
    order, last, y_sorted, thresholds = prepared
    w = weights[order]
    tp = np.cumsum(w * y_sorted)[last]
    fp = np.cumsum(w * (1 - y_sorted))[last]
    return thresholds, tp, fp, int((w * y_sorted).sum()), int((w * (1 - y_sorted)).sum())


def _prepare(y, scores):
    order = np.argsort(-scores, kind="mergesort")
    s = scores[order]
    last = np.r_[np.flatnonzero(s[1:] != s[:-1]), len(s) - 1]
    return order, last, y[order], s[last]


def _reselect_f1(curve):
    thresholds, tp, fp, positives, _ = curve
    f1 = 2 * tp / (2 * tp + fp + (positives - tp))     # exact ties stay exact for these small integer counts
    return float(thresholds[int(np.argmax(f1))])          # first maximum = highest cutoff


def _reselect_point(curve, ceiling):
    thresholds, tp, fp, _, negatives = curve
    numerator, denominator = models.CEILINGS[ceiling]
    allowed = np.flatnonzero(fp * denominator <= numerator * negatives)
    if len(allowed) == 0:
        return math.inf
    best = allowed[np.lexsort((-thresholds[allowed], fp[allowed], -tp[allowed]))[0]]
    # The all-negative point wins every zero-recall tie (zero FP and an infinite cutoff).
    return math.inf if tp[best] == 0 else float(thresholds[best])


def _at(curve_scores, y, weights, threshold):
    flagged = curve_scores >= threshold
    tp = int((weights * (flagged & (y == 1))).sum())
    fp = int((weights * (flagged & (y == 0))).sum())
    positives, negatives = int((weights * y).sum()), int((weights * (1 - y)).sum())
    return tp / positives, fp / negatives, 2 * tp / (2 * tp + fp + positives - tp)


def _interval(values):
    values = [v for v in values if v is not None and math.isfinite(v)]
    if not values:
        return None
    low, high = np.percentile(values, [2.5, 97.5]).tolist()
    return [low, high]


def bootstrap_readouts(val, scores, locked_thresholds, draws, best_f1_names=()):
    """Pooled ROC AUC / AP with intervals, paired AP differences, and the threshold stability of 7.2."""
    from sklearn.metrics import average_precision_score, roc_auc_score

    y = val.label.to_numpy().astype(int)
    names = list(scores)
    prepared = {name: _prepare(y, np.asarray(scores[name], dtype=np.float64)) for name in names}
    per_draw = {name: {"roc": [], "ap": []} for name in names}
    stability = {(name, rule): {"reselected": [], "recall": [], "fpr": [], "f1": []}
                 for name, rules in locked_thresholds.items() for rule in rules}
    valid = undefined = 0
    for weights in _draws(val, draws):
        if len(np.unique(y[weights > 0])) != 2:
            undefined += 1
            continue
        valid += 1
        for name in names:
            per_draw[name]["roc"].append(roc_auc_score(y, scores[name], sample_weight=weights))
            per_draw[name]["ap"].append(average_precision_score(y, scores[name], sample_weight=weights))
        for (name, rule), store in stability.items():
            curve = _weighted_curve(prepared[name], weights)
            store["reselected"].append(_reselect_f1(curve) if rule == "best_f1" else _reselect_point(curve, rule))
            threshold = locked_thresholds[name][rule]
            recall, fpr, f1 = _at(np.asarray(scores[name]), y, weights,
                                  math.inf if threshold is None else threshold)
            store["recall"].append(recall)
            store["fpr"].append(fpr)
            store["f1"].append(f1)
    out = {"draws": draws, "valid": valid, "undefined": undefined, "pooled": {}, "paired_ap": {}, "stability": {}}
    for name in names:
        out["pooled"][name] = {"roc": float(roc_auc_score(y, scores[name])),
                               "ap": float(average_precision_score(y, scores[name])),
                               "roc_ci": _interval(per_draw[name]["roc"]), "ap_ci": _interval(per_draw[name]["ap"])}
    for i, first in enumerate(names):
        for second in names[i + 1:]:
            diff = np.subtract(per_draw[first]["ap"], per_draw[second]["ap"])
            out["paired_ap"][f"{first} - {second}"] = {
                "point": out["pooled"][first]["ap"] - out["pooled"][second]["ap"], "ci": _interval(diff)}
    for (name, rule), store in stability.items():
        finite = [v for v in store["reselected"] if math.isfinite(v)]
        out["stability"][f"{name} {rule}"] = {
            "reselected_threshold_range": _interval(finite),
            "reselected_all_negative": len(store["reselected"]) - len(finite),
            "locked_recall_ci": _interval(store["recall"]), "locked_fpr_ci": _interval(store["fpr"]),
            **({"locked_f1_ci": _interval(store["f1"])} if rule == "best_f1" else {})}
    margins = {}
    for first in best_f1_names:
        for second in best_f1_names:
            if first < second:
                diff = np.subtract(stability[(first, "best_f1")]["f1"], stability[(second, "best_f1")]["f1"])
                margins[f"{first} - {second}"] = _interval(diff)
    out["f1_margin_exploratory_ci"] = margins
    return out


def benign_support(val, scores, threshold):
    if threshold is None:
        return {"rows": 0, "units": 0}
    benign = val.label.eq(0).to_numpy() & (np.asarray(scores) >= threshold)
    return {"rows": int(benign.sum()), "units": int(val.group_id[benign].nunique())}


def shortcut_readouts(train_x, train_y, val, v, scores):
    """Section 8 (exploratory, OD9), point estimates: S2-S5 and the novel / seen profile subsets."""
    from scipy.stats import spearmanr
    from sklearn.metrics import average_precision_score, roc_auc_score

    y = val.label.to_numpy().astype(int)
    count = np.asarray(v).sum(axis=1)
    seen_profiles = set(map(bytes, np.ascontiguousarray(train_x, dtype=np.uint8)))
    seen = np.array([bytes(row) in seen_profiles for row in np.ascontiguousarray(v, dtype=np.uint8)])
    profiles = pd.Series(list(map(bytes, np.ascontiguousarray(train_x, dtype=np.uint8))))
    sizes = profiles.value_counts()
    both = pd.DataFrame({"p": profiles, "y": train_y}).groupby("p").y.nunique().gt(1).sum()
    out = {"S5": {"distinct_train_vectors": int(len(sizes)),
                  "share_of_rows_in_10_largest": float(sizes.iloc[:10].sum() / len(profiles)),
                  "vectors_with_both_labels": int(both)},
           "seen_rows": int(seen.sum()), "novel_rows": int((~seen).sum()), "models": {}}
    for name, s in scores.items():
        s = np.asarray(s)
        entry = {}
        for subset, mask in (("novel", ~seen), ("seen", seen)):
            entry[subset] = ({"roc": float(roc_auc_score(y[mask], s[mask])),
                              "ap": float(average_precision_score(y[mask], s[mask]))}
                             if len(np.unique(y[mask])) == 2 else None)
        pairs = weighted = 0.0
        for stratum in np.unique(count):
            mask = count == stratum
            n_pos, n_neg = int(y[mask].sum()), int((1 - y[mask]).sum())
            if n_pos and n_neg:
                pairs += n_pos * n_neg
                weighted += n_pos * n_neg * roc_auc_score(y[mask], s[mask])
        entry["S2_count_stratified_roc"] = weighted / pairs if pairs else None
        entry["S3_spearman_score_count"] = {
            label: (float(spearmanr(s[y == value], count[y == value]).statistic)
                    if (y == value).sum() > 2 and np.ptp(s[y == value]) > 0 and np.ptp(count[y == value]) > 0
                    else None)
            for label, value in (("malware", 1), ("benign", 0))}
        out["models"][name] = entry
    return out


# ------------------------------------------------------------------------------------------------------
# Bundles and the Lv5a-1 loader checks (10.1-10.4)
# ------------------------------------------------------------------------------------------------------

def _skops_types_outside_allowlist(raw, model_type):
    """Names the skops node types that the Lv5a-1 loader's allowlist does not contain (diagnosis only)."""
    from io import BytesIO
    from zipfile import ZipFile

    from shield.apps import permission_model as pm

    with ZipFile(BytesIO(raw)) as archive:
        schema = json.loads(archive.read("schema.json"))
    allowed = pm._SKOPS_COMMON_NODES | {("ObjectNode", pm._SKOPS_ESTIMATOR[model_type])}
    if model_type == "hgb":
        allowed |= pm._SKOPS_HGB_NODES
    found, pending = set(), [schema]
    while pending:
        item = pending.pop()
        if isinstance(item, dict):
            if "__loader__" in item and pm._node_identity(item) not in allowed:
                found.add(pm._node_identity(item))
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
    return sorted(found)


def loader_refusal(base, name, raw):
    """Why the Lv5a-1 loader refused a probe bundle: the check that raised, and any disallowed skops type."""
    from shield.apps import permission_model as pm

    try:
        pm._load_verified_bundle(Path(base), recipe)
        reason = "the cached loader returned None, but a direct load succeeded"
    except Exception as error:                                   # diagnosis only; the build stops either way
        reason = f"{type(error).__name__}: {error}"
    extra = ""
    if model_type_of(name) != "lightgbm":
        outside = _skops_types_outside_allowlist(raw, model_type_of(name))
        if outside:
            extra = "; skops types outside the loader allowlist: " + ", ".join(f"{a} {b}" for a, b in outside)
    return reason + extra


def write_probe(folder, name, raw, suffix, meta):
    """A copy in a temporary folder that the Lv5a-1 loader can open. The probe sidecar is not an acceptance
    record: it exists only for the parity load, is marked as a probe and is deleted with the folder."""
    base = Path(folder) / name
    model = base.with_name(base.name + suffix)
    model.write_bytes(raw)
    digest = _sha(raw)
    probe = {**meta, "protocol": "A", "app_eligible": True, "model_sha256": digest}
    decision = dict(probe["decision"])
    if decision.get("threshold_raw") is None:                  # B models and baselines without a shipped cutoff
        decision["threshold_raw"] = decision["validation_raw_max"]
    probe["decision"] = decision
    base.with_name(base.name + ".meta.json").write_text(json.dumps(probe))
    base.with_name(base.name + ".accept.json").write_text(json.dumps(
        {"passed": True, "model_sha256": digest, "probe": "Lv5a-3 parity probe only; not an acceptance record"}))
    return base


def _probe_threshold(protocol, name, best_f1, ranges):
    """What the probe copy's threshold_raw must be: the shipped cutoff (A), or write_probe's substitute (B)."""
    return best_f1[name]["threshold"] if protocol == "A" else ranges[(protocol, name)]["validation_raw_max"]


def parity_kind(name):
    """LR-family models are checked one row per call (the app's call); tree models with one matrix call."""
    return "count" if name == "baseline_count" else "loader_rows" if model_type_of(name) == "lr" else "loader"


def _probe_scores(kind, base, rows):
    """Raw scores through the app's route: the Lv5a-1 loader, or skops for the one-column count baseline.

    "loader_rows" and "count" score each row in its own call, from the row's values as a list, as
    PermissionModel.score passes one manifest's row; "loader" passes the whole matrix to raw_scores."""
    from threadpoolctl import threadpool_limits

    from shield.apps import permission_model as pm

    rows = np.asarray(rows)
    if kind == "count":
        from skops.io import loads

        estimator = loads(Path(base).with_name(Path(base).name + ".skops").read_bytes(), trusted=[])
        scores = np.empty(len(rows), dtype=np.float64)
        for i, row in enumerate(rows):
            with threadpool_limits(limits=1):
                scores[i] = estimator.decision_function(np.asarray([row.tolist()], dtype=np.float64))[0]
        return scores
    loaded = pm.load_bundle(Path(base), recipe=recipe)
    if loaded is None:
        return None
    if kind == "loader":
        return loaded.raw_scores(rows)
    scores = np.empty(len(rows), dtype=np.float64)
    for i, row in enumerate(rows):
        score = loaded.raw_scores([row.tolist()])
        if score is None:
            return None
        scores[i] = score[0]
    return scores


def published_threshold(base):
    """The threshold_raw that the metadata file on disk holds (the file the loader reads)."""
    meta = json.loads(Path(base).with_name(Path(base).name + ".meta.json").read_text())
    return meta["decision"]["threshold_raw"]


def _parity_worker(pipe, kind, base, rows_path):
    from shield.apps.worker import peak_rss_bytes

    started = time.perf_counter()
    scores = _probe_scores(kind, base, np.load(rows_path, allow_pickle=False))
    pipe.send_bytes(json.dumps({"scores": None if scores is None else scores.tolist(),
                                "threshold_raw": published_threshold(base),
                                "rss_bytes": peak_rss_bytes(),
                                "seconds": time.perf_counter() - started}).encode())
    pipe.close()


def spawned_scores(kind, base, rows, folder):
    rows_path = Path(folder) / (Path(base).name + ".rows.npy")
    np.save(rows_path, np.asarray(rows, dtype=np.float64), allow_pickle=False)
    context = multiprocessing.get_context("spawn")
    read, write = context.Pipe(duplex=False)
    process = context.Process(target=_parity_worker, args=(write, kind, str(base), str(rows_path)))
    process.start()
    write.close()
    try:
        if not read.poll(600):
            raise models.StopForOwner("The spawned parity worker did not respond")
        result = json.loads(read.recv_bytes())
        process.join(30)
        if process.exitcode != 0:
            raise models.StopForOwner(f"The spawned parity worker exited with {process.exitcode}")
        return result
    finally:
        read.close()
        if process.is_alive():
            process.kill()
            process.join(10)
        process.close()
        rows_path.unlink(missing_ok=True)


PARITY_ROUTES = {"loader": "Lv5a-1 loader (probe copy), one raw_scores call on the matrix",
                 "loader_rows": "Lv5a-1 loader (probe copy), one raw_scores call per row (as PermissionModel.score)",
                 "count": "skops loads (one count column), one decision_function call per row"}


def parity_check(stem, name, raw, suffix, meta, rows, expected, thresholds, folder, *, shipped_threshold):
    """10.4: loader scores equal training-time scores exactly, in process and in a spawned worker.

    `shipped_threshold` is the threshold_raw the trainer ships (A: the best-F1 cutoff; B: the value the probe
    copy substitutes, validation_raw_max). The metadata file on disk, read in this process and in the worker,
    must hold exactly that value; the loader alone only checks that it lies inside the validation range.

    Raises one StopForOwner naming every failing check of this bundle, one per line."""
    expected = np.asarray(expected)
    kind = parity_kind(name)
    base = write_probe(folder, stem, raw, suffix, meta)
    local = _probe_scores(kind, base, rows)
    if local is None:
        raise models.StopForOwner(f"The Lv5a-1 loader refused {stem}: {loader_refusal(base, name, raw)}")
    worker = spawned_scores(kind, base, rows, folder)
    if worker["scores"] is None:
        raise models.StopForOwner(f"The Lv5a-1 loader refused {stem} in a spawned worker")
    worker_scores = np.asarray(worker["scores"], dtype=np.float64)
    result = {"route": PARITY_ROUTES[kind], "rows": int(len(expected))}
    failures = []
    for where, held in (("in_process", published_threshold(base)), ("spawned_worker", worker.get("threshold_raw"))):
        if held != shipped_threshold:
            failures.append(f"Threshold difference for {stem} ({where}): the metadata file holds threshold_raw "
                            f"{held!r}, the trainer ships {shipped_threshold!r}")
    for where, got in (("in_process", np.asarray(local)), ("spawned_worker", worker_scores)):
        if got.shape != expected.shape:
            failures.append(f"Parity: {stem} {where} returned {got.shape}, expected {expected.shape}")
            continue
        difference = float(np.max(np.abs(got - expected))) if len(expected) else 0.0
        flips = int(sum(((got >= t) != (expected >= t)).sum() for t in thresholds))
        result[where] = {"max_abs_difference": difference, "threshold_flips": flips,
                         "bitwise_equal": bool(got.tobytes() == expected.tobytes())}
        if difference != 0 or flips or not result[where]["bitwise_equal"]:
            failures.append(f"Parity difference for {stem} ({where}): max {difference}, flips {flips}, "
                            f"rows differing {int((got != expected).sum())} of {len(expected)}")
    mib = worker["rss_bytes"] / (1024 * 1024)
    result["worker_peak_rss_mib"] = mib
    result["worker_headroom_mib"] = WATCHDOG_MIB - mib
    if mib > WATCHDOG_MIB:
        failures.append(f"Worker memory for {stem}: {mib:.1f} MiB is above the {WATCHDOG_MIB:.0f} MiB watchdog")
    if failures:
        raise models.StopForOwner("\n".join(failures))
    return result


# ------------------------------------------------------------------------------------------------------
# The run
# ------------------------------------------------------------------------------------------------------

def validation_family_readout(val, scores, designated, draws):
    if not (val.label.eq(0).any() and val.label.eq(1).any()):
        return {"skipped": {"A family readout": "A validation needs both classes (P:72)"}}
    order = [name for name in LOCKED if name != designated]
    order.insert(2, designated)  # family_readout gives per-family rows for index 2
    try:
        rows = models.family_readout(val, [scores[("A", name)] for name in order], draws=draws)
        macro = {name: {key: row[key] for key in ("macro", "macro_ci", "macro_valid", "contributing", "families")}
                 for name, row in zip(order, rows, strict=True)}
        per_family = rows[2]["per_family"]
    except (ValueError, IndexError) as error:
        raise models.HarnessError(f"A validation family readout failed (P:72): {error}") from error

    skipped = {}
    for name, row in macro.items():
        if not row["contributing"]:
            skipped[f"{name} family macro"] = (
                f"No family has at least {models.FAMILY_MACRO_MIN_POSITIVES} retained positives (P:72)")
        elif not row["macro_valid"]:
            skipped[f"{name} family macro intervals"] = "No valid bootstrap draws (P:74)"
    for row in per_family:
        if not row["valid"]:
            skipped[f"{designated} family {row['group_id']} intervals"] = "No valid bootstrap draws (P:74)"
    return {"order": order, "macro": macro, "per_family_designated": per_family, "skipped": skipped}


def run(inputs, out_dir, *, workers=1, draws=2000, log=print, before_publish=None):
    """Everything of the Lv5a-3 row. Returns the summary; raises StopForOwner / HarnessError with nothing
    published when a rule or check stops the build."""
    out_dir = Path(out_dir)
    run_start = time.monotonic()
    trials = inputs.trials
    fixed = trials["fixed"]
    lr_checked = models.check_lr_penalty_mapping(trials["trials"]["lr"], fixed["lr"])
    log(f"LR l1_ratio mapping matches the penalty path on {len(lr_checked)} trial settings")
    base_key = {"format": 1, "commit": inputs.provenance["commit"], "code_sha256": code_digest(),
                "amendment_sha256": inputs.provenance["amendment_sha256"],
                "trials_sha256": inputs.provenance["trials_sha256"], "versions": _versions(),
                "synthetic": not inputs.real}
    cache = Cache(out_dir, base_key)
    per_model = len(trials["trials"]["lr"])
    blocks = [(p, m, per_model * models.FOLD_COUNT) for p in ("A", "B") for m in models.MODEL_TYPES]
    progress = Progress(blocks, log)

    # 1. Training sides only: tuning, refits and baselines. Validation is not loaded yet (D11).
    tuning, sensitivity, plans, fits, train_sides = {}, {}, {}, {}, {}
    for p_index, protocol in enumerate(("A", "B")):
        train, x = inputs.load_train(protocol)
        y = train.label.to_numpy().astype(int)
        folds = inputs.folds(protocol, train)
        plan, plan_info = models.cv_plan(protocol, folds, train)
        if inputs.real and protocol == "A" and (plan_info["cross_fold_packages"],
                                                plan_info["cross_fold_rows"]) != models.A_CROSS_FOLD:
            raise models.HarnessError(f"A cross-fold packages {plan_info} differ from the amendment's 191 / 2,133")
        plans[protocol] = {**plan_info, "folds": [
            {"fold": part["fold"], "train_rows": int(len(part["train"])), "test_rows": int(len(part["test"])),
             "test_malware": int(y[part["test"]].sum()), "test_benign": int((1 - y[part["test"]]).sum()),
             **({"sensitivity_test_rows": int(len(part["sensitivity"]))} if part["sensitivity"] is not None else {})}
            for part in plan]}
        digest = train_digest(train, x)
        folds_sha = _sha(models.fold_bytes(folds))
        for m_index, model in enumerate(models.MODEL_TYPES):
            key = cache.key(protocol, model, digest, folds_sha)
            result = cache.get(key)
            block = p_index * 3 + m_index
            if result is None:
                result = cross_validate(model, protocol, trials["trials"][model], fixed[model], x, y, plan,
                                        workers=workers, progress=progress, block=block)
                cache.put(key, result)
            else:
                progress.finish(block, result["seconds"])
                log(f"[tune {protocol}/{model}] cached result reused (key matches)")
            if models.select_best(result["trials"]) != result["best_trial"]:
                raise models.HarnessError(f"Cached selection for {protocol}/{model} disagrees with the rule")
            tuning[(protocol, model)] = result
            if protocol == "A":
                sensitivity[model] = models.sensitivity_readout(result["trials"])
        best = {model: tuning[(protocol, model)]["best_trial"] for model in models.MODEL_TYPES}
        for name in LOCKED:
            started = time.monotonic()
            fits[(protocol, name)] = fit_locked(name, trials, best, x, y)
            log(f"[refit {protocol}/{name}] {_clock(time.monotonic() - started)}"
                + (f" (trial {best[name]})" if name in best else " (registered baseline, P:82)"))
        train_sides[protocol] = (train, x, y, best)
    log(f"Tuning and refits done in {_clock(time.monotonic() - run_start)}; validation is read from here on")

    # 2. Validation: scores of every locked model.
    validation, scores = {}, {}
    for protocol in ("A", "B"):
        val, v = inputs.load_validation(protocol)
        validation[protocol] = (val, v)
        for name in LOCKED:
            scores[(protocol, name)] = locked_scores(name, fits[(protocol, name)], v)
            guard_app_route(protocol, name, fits[(protocol, name)], v, scores[(protocol, name)])
        train, x, _, _ = train_sides[protocol]          # the frozen baselines equal the registered fits
        registered = models.fit_baselines(train, x)(v)
        for index, name in ((1, "baseline_count"), (2, "baseline_recipe")):
            mine = fits[(protocol, name)].predict_proba(models.as_matrix(model_input(name, v)))[:, 1]
            if not np.array_equal(mine, registered[index]):
                raise models.StopForOwner(f"{protocol} {name} differs from the registered baseline fit")

    # 3. Thresholds, designation, operating points, calibration, stability, coverage.
    from sklearn.metrics import average_precision_score, roc_auc_score

    val_a, v_a = validation["A"]
    y_a = val_a.label.to_numpy().astype(int)
    best_f1, ranges = {}, {}
    for name in LOCKED:                                          # OD8 and OD15: every A best-F1 cutoff
        s = scores[("A", name)]
        best_f1[name] = models.best_f1_cutoff(y_a, s)
        ranges[("A", name)] = models.check_cutoff_not_minimum(f"A {name}", y_a, s, best_f1[name])
    candidates = {name: {"f1_fraction": best_f1[name]["f1_fraction"],
                         "ap": float(average_precision_score(y_a, scores[("A", name)])),
                         "roc": float(roc_auc_score(y_a, scores[("A", name)]))} for name in models.MODEL_TYPES}
    designation = models.designate(candidates)                   # OD2; stops on an exact three-way tie
    designated = designation["designated"]
    log(f"Designated A candidate: {designated} (decided by {designation['decided_by']})")
    points, calibration, locked_thresholds, coverage = {}, {}, {}, {}
    for protocol in ("A", "B"):
        val, v = validation[protocol]
        y = val.label.to_numpy().astype(int)
        for name in LOCKED:
            s = scores[(protocol, name)]
            if protocol == "B":
                ranges[("B", name)] = {"validation_raw_min": float(np.min(s)), "validation_raw_max": float(np.max(s))}
            points[(protocol, name)] = {c: models.operating_point(y, s, c) for c in models.CEILINGS}
            calibration[(protocol, name)] = {**models.platt_fit(s, y),
                                             **models.cross_fitted_calibration(s, y, val.group_id.to_numpy())}
            rules = {c: points[(protocol, name)][c]["threshold"] for c in models.CEILINGS}
            if protocol == "A":
                rules["best_f1"] = best_f1[name]["threshold"]
            locked_thresholds[(protocol, name)] = rules
        eligible = np.asarray(v).sum(axis=1) >= 2                # OD10
        coverage[protocol] = {"rows": int(len(y)), "under_gate": int((~eligible).sum()),
                              "under_gate_share": float((~eligible).mean()),
                              "under_gate_malware": int((~eligible & (y == 1)).sum()),
                              "under_gate_benign": int((~eligible & (y == 0)).sum())}
    flagged = (np.asarray(v_a).sum(axis=1) >= 2) & (scores[("A", designated)] >= best_f1[designated]["threshold"])
    tp, fp = int((flagged & (y_a == 1)).sum()), int((flagged & (y_a == 0)).sum())
    coverage["A"]["app_effective_designated"] = models._rates(tp, fp, int(y_a.sum()), int((1 - y_a).sum()))

    readouts, shortcuts = {}, {}
    for protocol in ("A", "B"):
        val, v = validation[protocol]
        started = time.monotonic()
        thresholds = {name: locked_thresholds[(protocol, name)] for name in LOCKED}
        readouts[protocol] = bootstrap_readouts(val, {n: scores[(protocol, n)] for n in LOCKED}, thresholds, draws,
                                                best_f1_names=models.MODEL_TYPES if protocol == "A" else ())
        for name in LOCKED:
            for rule, threshold in thresholds[name].items():
                readouts[protocol]["stability"][f"{name} {rule}"]["benign_support"] = benign_support(
                    val, scores[(protocol, name)], threshold)
        train, x, y_train, _ = train_sides[protocol]
        shortcuts[protocol] = shortcut_readouts(x, y_train, val, v, {n: scores[(protocol, n)] for n in LOCKED})
        log(f"[readouts {protocol}] bootstrap {draws} draws in {_clock(time.monotonic() - started)}")
    family = validation_family_readout(val_a, scores, designated, draws)

    # 4. Stage, check, publish.
    staging = Path(tempfile.mkdtemp(prefix=".staging-lv5a3-", dir=_ensure(out_dir)))
    probe = Path(tempfile.mkdtemp(prefix="lv5a3-parity-"))
    try:
        bundles = build_bundles(inputs, staging, probe, fits, scores, validation, train_sides, tuning, best_f1,
                                ranges, points, calibration, locked_thresholds, designation, candidates, log)
        summary = summarise(inputs, workers, draws, tuning, sensitivity, plans, best_f1, candidates, designation,
                            points, calibration, coverage, readouts, shortcuts, family, bundles, train_sides,
                            validation, time.monotonic() - run_start)
        if before_publish is not None:
            before_publish()
        publish(staging, out_dir)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        shutil.rmtree(probe, ignore_errors=True)
    (out_dir / "lv5a3_summary.json").write_text(json.dumps(summary, indent=1, default=str) + "\n")
    log(f"Done in {_clock(time.monotonic() - run_start)}")
    return summary


def _ensure(folder):
    Path(folder).mkdir(parents=True, exist_ok=True)
    return folder


def build_bundles(inputs, staging, probe, fits, scores, validation, train_sides, tuning, best_f1, ranges,
                  points, calibration, locked_thresholds, designation, candidates, log):
    designated = designation["designated"]
    built, failures, failed = {}, [], []
    for protocol in ("A", "B"):
        val, v = validation[protocol]
        train, x, y, best = train_sides[protocol]
        for name in LOCKED:
            started = time.monotonic()
            estimator = fits[(protocol, name)]
            raw, suffix = serialise(name, estimator)
            stem = f"{protocol}_{name}"
            meta = bundle_meta(inputs, protocol, name, designated, raw, train, best, tuning, best_f1, ranges,
                               points, calibration, designation, candidates)
            rows = model_input(name, v)
            thresholds = [t for t in locked_thresholds[(protocol, name)].values() if t is not None]
            try:                                       # every bundle is checked; all failures stop the build once
                parity = parity_check(stem, name, raw, suffix, meta, rows, scores[(protocol, name)], thresholds,
                                      probe, shipped_threshold=_probe_threshold(protocol, name, best_f1, ranges))
            except models.StopForOwner as stop:
                failures.extend(str(stop).splitlines())
                failed.append(stem)
                log(f"[bundle {stem}] FAILED the parity check (the build stops after every bundle is checked)")
                continue
            again = fit_locked(name, inputs.trials, best, x, y)           # determinism: a second fit from scratch
            again_scores = locked_scores(name, again, v)
            again_raw, _ = serialise(name, again)
            determinism = {"raw_scores_identical": bool(np.asarray(again_scores).tobytes()
                                                       == np.asarray(scores[(protocol, name)]).tobytes()),
                           "model_bytes_identical": again_raw == raw}
            if not determinism["raw_scores_identical"] or (suffix == ".lgbm.txt"
                                                            and not determinism["model_bytes_identical"]):
                failures.append(f"Determinism difference for {stem}: {determinism}")
                failed.append(stem)
                log(f"[bundle {stem}] FAILED the determinism check (the build stops after every bundle is checked)")
                continue
            meta["build_checks"] = {"parity": parity, "determinism": determinism}
            meta_raw = (json.dumps(meta, indent=1, sort_keys=True) + "\n").encode("utf-8")
            files = {stem + suffix: raw, stem + ".meta.json": meta_raw}
            for file_name, content in list(files.items()):
                files[file_name + ".sha256"] = f"{_sha(content)}  {file_name}\n".encode()
            for file_name, content in files.items():
                (staging / file_name).write_bytes(content)
            held = json.loads((staging / (stem + ".meta.json")).read_text())["decision"]["threshold_raw"]
            shipped = best_f1[name]["threshold"] if protocol == "A" else None
            if held != shipped:                       # the published file, read back from disk
                failures.append(f"Threshold difference for {stem} (published metadata): holds threshold_raw "
                                f"{held!r}, the trainer ships {shipped!r}")
                failed.append(stem)
                log(f"[bundle {stem}] FAILED the published threshold check (the build stops after every bundle "
                    "is checked)")
                continue
            built[stem] = {"model_file": stem + suffix, "model_sha256": _sha(raw), "meta_sha256": _sha(meta_raw),
                           "bytes": len(raw), "app_eligible": meta["app_eligible"],
                           "final_holdout_eligible": meta["final_holdout_eligible"],
                           "parity": parity, "determinism": determinism}
            log(f"[bundle {stem}] parity 0, determinism ok, worker {parity['worker_peak_rss_mib']:.0f} MiB, "
                f"{_clock(time.monotonic() - started)}")
    if failures:
        raise models.StopForOwner(
            f"Build checks failed for {len(failed)} of {len(failed) + len(built)} bundles ({', '.join(failed)}); "
            "no bundle is written:\n" + "\n".join(f"- {line}" for line in failures))
    eligible = [stem for stem, b in built.items() if b["app_eligible"]]
    if eligible != [f"A_{designated}"]:
        raise models.StopForOwner(f"app_eligible must be set on the designated A model only, found {eligible}")
    return built


def bundle_meta(inputs, protocol, name, designated, raw, train, best, tuning, best_f1, ranges, points,
                calibration, designation, candidates):
    model_type = model_type_of(name)
    library = "lightgbm" if model_type == "lightgbm" else "scikit-learn"
    is_designated = protocol == "A" and name == designated
    decision = {"rule": "highest F1 on A validation over distinct raw scores, flag raw >= threshold_raw (OD8)",
                **ranges[(protocol, name)], "validation_side": models.PROTOCOLS[protocol][1],
                "operating_points": points[(protocol, name)]}
    if protocol == "A":
        cutoff = {k: v for k, v in best_f1[name].items() if k != "f1_fraction"}
        decision.update(threshold_raw=cutoff["threshold"], at_threshold=cutoff)
    else:
        decision.update(threshold_raw=None, rule="none: B fits never ship (OD1); P:70 operating points only")
    meta = {
        "model_type": model_type, "model_format": "lightgbm-text" if model_type == "lightgbm" else "skops",
        "library": library, "library_version": installed_version(library), "model_sha256": _sha(raw),
        "locked_name": name, "input": "count of recipe bits" if name == "baseline_count" else "recipe bits",
        "protocol": protocol, "app_eligible": is_designated,
        # K6: Lv7b may score the designated A candidate and the A baselines (b) and (c) only.
        "final_holdout_eligible": protocol == "A" and (is_designated or name.startswith("baseline_")),
        "recipe": {"version": recipe.RECIPE_VERSION, "hash": recipe.RECIPE_HASH, "names": list(recipe.NAMES),
                   "full_names": [f["full_name"] for f in recipe.FEATURES]},
        "positive_class": {"malware": 1},
        "eligibility": {"min_set_bits": 2, "max_declarations": 4096},
        "score": ("raw margin (log-odds) for class 1: "
                  + ("Booster.predict(raw_score=True, num_threads=1)" if model_type == "lightgbm"
                     else "decision_function under threadpool_limits(1)")
                  + ("; LR and baseline_recipe are scored one row per call through the loader's route "
                     "(PermissionModel.score: a 1 x n float64 matrix built from the row's values); baseline_count "
                     "one row per call with skops plus decision_function (the loader cannot load a 1-column "
                     "model); validation scores and parity use this route"
                     if model_type == "lr" else "")),
        "decision": decision,
        "calibration": {"method": "Platt, two parameters, unit weights, for reporting only (OD7)",
                        **{k: v for k, v in calibration[(protocol, name)].items() if k != "reliability_cross_fitted"}},
        "training": {"side": models.PROTOCOLS[protocol][0], "rows": int(len(train)),
                     "malware": int(train.label.sum()), "benign": int((1 - train.label).sum()),
                     "weights": "unit rows, class_weight balanced (OD5)"},
        "provenance": {**inputs.provenance, "python": sys.version.split()[0], "platform": platform.platform(),
                       "versions": _versions(), "built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                       "seeds": {"trials": models.TRIAL_SEED,
                                 "models": models.BASELINE_SETTINGS["random_state"], "bootstrap": splits.SEED,
                                 "calibration_halves": splits.SEED}},
    }
    if name in models.MODEL_TYPES:
        result = tuning[(protocol, name)]
        trial = next(t for t in inputs.trials["trials"][name] if t["trial"] == best[name])
        meta["tuning"] = {"metric": result["metric"], "chosen_trial": trial,
                          "fixed": inputs.trials["fixed"][name], "best_mean": next(
                              r["mean"] for r in result["trials"] if r["trial"] == best[name]),
                          "trials": result["trials"]}
        if protocol == "A":
            meta["designation"] = {"designated": is_designated, "rule": "highest A validation F1 (OD2)",
                                   "decided_by": designation["decided_by"],
                                   "candidates": {n: {"f1": float(c["f1_fraction"]), "ap": c["ap"], "roc": c["roc"]}
                                                  for n, c in candidates.items()},
                                   "margins": designation["margins"]}
    else:
        meta["baseline"] = {"settings": models.BASELINE_SETTINGS, "registered": "P:82"}
    return meta


def publish(staging, out_dir):
    """Every staged file, or none: refuse before writing if any target exists with different bytes."""
    staged = sorted(path for path in staging.iterdir())
    for path in staged:
        target = Path(out_dir) / path.name
        if target.exists() and target.read_bytes() != path.read_bytes():
            raise models.HarnessError(f"{target.name} exists with different bytes; refusing to overwrite a bundle")
    for path in staged:
        models.write_once(Path(out_dir) / path.name, path.read_bytes())


def summarise(inputs, workers, draws, tuning, sensitivity, plans, best_f1, candidates, designation, points,
              calibration, coverage, readouts, shortcuts, family, bundles, train_sides, validation, seconds):
    def counts(frame):
        return {"rows": int(len(frame)), "malware": int(frame.label.sum()), "benign": int((1 - frame.label).sum())}

    fixed = inputs.trials["fixed"]
    seeds = {
        "numpy_trial_rng": inputs.trials["seed"],
        "fold_permutation": {"cv": None, "frozen_family_membership": splits.SEED},
        "bootstrap": {"pooled": splits.SEED, "threshold_stability": splits.SEED, "family": splits.SEED},
        "platt_cross_fit": splits.SEED,
        "estimators": {"lr": fixed["lr"]["random_state"], "hgb": fixed["hgb"]["random_state"],
                       "lightgbm": fixed["lightgbm"]["seed"],
                       "baselines_b_and_c": models.BASELINE_SETTINGS["random_state"]},
    }
    return {
        "verdict": "LOCKED", "provenance": {**inputs.provenance, "python": sys.version, "platform": platform.platform(),
                                            "versions": _versions(), "seeds": seeds,
                                            "built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")},
        "workers": workers, "draws": draws, "seconds": seconds,
        "counts": {p: {"train": counts(train_sides[p][0]), "validation": counts(validation[p][0])} for p in ("A", "B")},
        "plans": plans,
        "tuning": {f"{p}/{m}": r for (p, m), r in tuning.items()},
        "sensitivity_A": sensitivity,
        "best_f1_A": {n: {k: v for k, v in c.items() if k != "f1_fraction"} for n, c in best_f1.items()},
        "designation": {**designation, "candidates": {n: {"f1": float(c["f1_fraction"]),
                                                          "f1_exact": str(c["f1_fraction"]), "ap": c["ap"],
                                                          "roc": c["roc"]} for n, c in candidates.items()}},
        "operating_points": {f"{p}/{n}": v for (p, n), v in points.items()},
        "calibration": {f"{p}/{n}": v for (p, n), v in calibration.items()},
        "coverage": coverage, "readouts": readouts, "shortcuts": shortcuts, "family_A": family,
        "bundles": bundles,
    }


# ------------------------------------------------------------------------------------------------------
# Records: reports/apk_lv5_freeze.md and the validation half of reports/apk_models_v2.md (sections 6-8)
# ------------------------------------------------------------------------------------------------------

def _f(value, digits=4):
    if value is None:
        return "—"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_f(v, digits) for v in value) + "]"
    if isinstance(value, float):
        return format(value, f".{digits}f")
    return str(value)


def _table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return "\n".join(lines)


def freeze_markdown(summary):
    prov, des = summary["provenance"], summary["designation"]
    designated = des["designated"]
    shipped = summary["best_f1_A"][designated]
    out = ["# Level 5a freeze record (Lv5a-3)", "",
           ("**SYNTHETIC RUN: not a freeze record.** " if prov.get("synthetic") else "")
           + "Written by `scripts/apk_lv5_fit.py --tune`. The owner reviews the designation, the F1 margins, the "
           "shipped threshold with its FPR and the stability readouts, then commits this file. Dev-test remains "
           "unopened. In real runs, the only final-holdout access is the time loader's K1 membership digest and "
           "key check. Lv5a-4 writes the acceptance record only on a pass.", "",
           "## Designation (OD2)", "",
           f"Designated A candidate: **{designated}**, decided by {des['decided_by']} (highest A validation F1; "
           "exact ties: pooled AP, then ROC AUC, then stop).", "",
           _table(["Candidate", "A validation F1 (exact)", "F1", "AP", "ROC AUC", "F1 margin (designated − this)"],
                  [[n, c["f1_exact"], _f(c["f1"]), _f(c["ap"]), _f(c["roc"]),
                    "—" if n == designated else f"{_f(des['candidates'][designated]['f1'])} − {_f(c['f1'])} = "
                    f"{_f(des['margins'][n]['f1_margin'])} ({des['margins'][n]['f1_margin_exact']})"]
                   for n, c in sorted(des["candidates"].items())]), "",
           "## Shipped threshold (OD8)", "",
           f"`threshold_raw` = {shipped['threshold']!r} (raw margin, flag raw ≥ threshold). On A validation: "
           f"F1 {_f(shipped['f1'])}, precision {_f(shipped['precision'])}, recall {_f(shipped['recall'])}, "
           f"FPR {_f(shipped['fpr'])} (TP {shipped['tp']}, FP {shipped['fp']}, FN {shipped['fn']}, TN {shipped['tn']}).",
           "", "A validation is 45.52% malware (R:14), close to balanced. A cutoff chosen for the best F1 on a nearly "
           "balanced set suits that set. Real uploads contain a much smaller share of malware, so a larger part of "
           "the flags on real traffic will be false alarms. The false-positive rate itself may also differ, because "
           "the benchmark covers 2008–2020 apps (P:24).", "",
           "Best-F1 A-validation thresholds of every A model (OD15 uses the baselines' own):", "",
           _table(["Model", "threshold_raw", "F1", "precision", "recall", "FPR"],
                  [[n, repr(c["threshold"]), _f(c["f1"]), _f(c["precision"]), _f(c["recall"]), _f(c["fpr"])]
                   for n, c in summary["best_f1_A"].items()]), "",
           "## Registered operating points (P:70)", "",
           _table(["Protocol/model", "Ceiling", "threshold_raw", "recall", "achieved FPR", "FP", "all-negative"],
                  [[key, c, repr(p["threshold"]), _f(p["recall"]), _f(p["fpr"]), p["fp"], p["all_negative"]]
                   for key, points in summary["operating_points"].items() for c, p in points.items()]), "",
           "## Stability (design 7.2)", ""]
    rows = []
    for protocol in ("A", "B"):
        for key, entry in summary["readouts"][protocol]["stability"].items():
            rows.append([f"{protocol} {key}", entry["benign_support"]["rows"], entry["benign_support"]["units"],
                         _f(entry["reselected_threshold_range"]), entry["reselected_all_negative"],
                         _f(entry["locked_recall_ci"]), _f(entry["locked_fpr_ci"]), _f(entry.get("locked_f1_ci"))])
    out += [_table(["Locked threshold", "benign rows ≥ t", "benign units ≥ t", "re-selected range (2.5–97.5)",
                    "re-selected all-negative", "recall range", "FPR range", "F1 range"], rows), "",
            "## Bundles, parity, determinism and memory (10.4)", "",
            _table(["Bundle", "model SHA-256", "meta SHA-256", "bytes", "app_eligible", "final_holdout_eligible",
                    "parity max |Δ| in process / worker", "flips", "deterministic", "worker peak MiB (headroom)"],
                   [[stem, f"`{b['model_sha256']}`", f"`{b['meta_sha256']}`", b["bytes"], b["app_eligible"],
                     b["final_holdout_eligible"],
                     f"{b['parity']['in_process']['max_abs_difference']} / {b['parity']['spawned_worker']['max_abs_difference']}",
                     b["parity"]["in_process"]["threshold_flips"] + b["parity"]["spawned_worker"]["threshold_flips"],
                     b["determinism"]["raw_scores_identical"] and (b["model_file"].endswith(".skops")
                                                                   or b["determinism"]["model_bytes_identical"]),
                     f"{b['parity']['worker_peak_rss_mib']:.1f} ({b['parity']['worker_headroom_mib']:.1f})"]
                    for stem, b in summary["bundles"].items()]), "",
            "## Cross-validation (OD3)", ""]
    for key, result in summary["tuning"].items():
        out += [f"### {key} ({result['metric']}, best trial {result['best_trial']})", "",
                _table(["Trial", "mean", *[f"fold {k}" for k in range(1, 6)]]
                       + (["mean without cross-fold packages", "rank", "rank without", "change"] if key.startswith("A/") else []),
                       [[r["trial"], _f(r["mean"], 6), *(_f(v, 6) for v in r["folds"])]
                        + ([_f(r["mean_sensitivity"], 6), *(lambda s: [s["rank"], s["rank_sensitivity"], s["rank_change"]])(
                            next(s for s in summary["sensitivity_A"][key[2:]]["rows"] if s["trial"] == r["trial"]))]
                           if key.startswith("A/") else [])
                        for r in result["trials"]]), ""]
    skipped = summary["family_A"]["skipped"]
    out += ["## Registered family readout (P:72)", "",
            f"Family readout entries skipped: {len(skipped)}.", "",
            *[f"- {scope} — {reason}." for scope, reason in skipped.items()], "",
            "## Declared gaps", "",
            "- the novel-profile subset has point ROC AUC and AP only (no recall/FPR at the locked 1% and 5% points, no intervals);",
            "- the paired novel-subset AP difference against baseline (c) needed for interpretation rule 2 is not computed in this run;",
            "- per-family rows exist for the designated model only;",
            "- no intervals on the S2, S3, app-effective, ECE and Brier readouts;",
            "- the reliability table is only in the git-ignored summary JSON;",
            "- paired validation F1 differences against baselines (b) and (c) are absent.", "",
            "These can be computed later from the locked bundles on the validation side only, in a separate step "
            "before any dev-test scoring; none of them affects selection.", "",
            "## Provenance", "",
            "CV fold assignment is deterministic. The frozen A family membership has a seeded shuffle.", "",
            "```json", json.dumps(prov, indent=1, sort_keys=True, default=str), "```", ""]
    if "files_opened" in summary or "preflight_files_opened" in summary:
        out += ["## Files opened", ""]
        if "preflight_files_opened" in summary:
            out += ["### Baseline reproduction preflight reads", "",
                    "Only the baseline reproduction verdict is used by the trainer.", "",
                    *[f"- `{path}` ({role})" for path, role in summary["preflight_files_opened"]], ""]
        if "files_opened" in summary:
            out += ["### Trainer reads", "",
                    *[f"- `{path}` ({role})" for path, role in summary["files_opened"]], ""]
    return "\n".join(out)


def models_v2_markdown(summary):
    out = ["# APK permission models v2: validation half (Lv5a-3)", "",
           ("**SYNTHETIC RUN.** " if summary["provenance"].get("synthetic") else "")
           + "Sections 6–8 follow the design's sections 6–8. Validation only; Lv5a-4 adds the dev-test half. "
           "Intervals are percentile 95% unit-bootstrap intervals, " + str(summary["draws"]) + " draws, seed 20261122.", "",
           "## 6. Comparison on validation", ""]
    for protocol in ("A", "B"):
        r = summary["readouts"][protocol]
        prior = summary["counts"][protocol]["validation"]
        out += [f"### {protocol} validation (malware prior {prior['malware'] / prior['rows']:.4f}; "
                f"{r['valid']} valid draws, {r['undefined']} undefined)", "",
                _table(["Model", "ROC AUC", "AP", "AP − prior", "recall @1%", "FPR @1%", "recall @5%", "FPR @5%"],
                       [[n, f"{_f(p['roc'])} {_f(p['roc_ci'])}", f"{_f(p['ap'])} {_f(p['ap_ci'])}",
                         _f(p["ap"] - prior["malware"] / prior["rows"]),
                         _f(summary["operating_points"][f"{protocol}/{n}"]["1%"]["recall"]),
                         _f(summary["operating_points"][f"{protocol}/{n}"]["1%"]["fpr"]),
                         _f(summary["operating_points"][f"{protocol}/{n}"]["5%"]["recall"]),
                         _f(summary["operating_points"][f"{protocol}/{n}"]["5%"]["fpr"])]
                        for n, p in r["pooled"].items()]), "",
                "Paired AP differences:", "",
                _table(["Pair", "point", "interval"], [[k, _f(v["point"]), _f(v["ci"])] for k, v in r["paired_ap"].items()]),
                ""]
        if protocol == "A":
            out += ["F1 margins among candidates at their locked thresholds (exploratory, never a gate):", "",
                    _table(["Pair", "interval"], [[k, _f(v)] for k, v in r["f1_margin_exploratory_ci"].items()]), ""]
    family = summary.get("family_A") or {}
    if "macro" in family:
        out += ["### A family macro (families with ≥ 20 positives)", "",
                _table(["Model", "macro ROC AUC, AP, recall@1%, recall@5%", "interval low", "interval high",
                        "contributing", "valid draws"],
                       [[n, _f(m["macro"]), _f(m["macro_ci"][0]), _f(m["macro_ci"][1]),
                         f"{m['contributing']} of {m['families']}", m["macro_valid"]]
                        for n, m in family["macro"].items()]), ""]
    if family.get("skipped"):
        out += [f"Family readout entries skipped: {len(family['skipped'])}. See the freeze record for reasons.", ""]
    out += ["## 7. Calibration and threshold stability", "",
            _table(["Protocol/model", "Platt a", "Platt b", "ECE (2-fold group cross-fit)", "Brier (cross-fit)"],
                   [[k, _f(c["a"]), _f(c["b"]), _f(c["ece_cross_fitted"]), _f(c["brier_cross_fitted"])]
                    for k, c in summary["calibration"].items()]), "",
            "Platt scaling is reporting only: no verdict or threshold uses it (OD7). Stability tables are in the "
            "freeze record.", "",
            "Coverage under the OD10 gate (fewer than 2 recipe bits set):", "",
            _table(["Protocol", "rows", "under gate", "share", "malware", "benign"],
                   [[p, c["rows"], c["under_gate"], _f(c["under_gate_share"]), c["under_gate_malware"],
                     c["under_gate_benign"]] for p, c in summary["coverage"].items()]), ""]
    app = summary["coverage"]["A"]["app_effective_designated"]
    out += [f"App-effective readout, designated model, gate applied (ineligible rows count as not flagged): "
            f"F1 {_f(app['f1'])}, precision {_f(app['precision'])}, recall {_f(app['recall'])}, FPR {_f(app['fpr'])}.",
            "", "## 8. Shortcut and repeated-profile readouts (exploratory, OD9)", ""]
    for protocol in ("A", "B"):
        s = summary["shortcuts"][protocol]
        out += [f"### {protocol}: {s['seen_rows']} validation rows with an exact training profile, {s['novel_rows']} novel; "
                f"S5: {s['S5']['distinct_train_vectors']} distinct training vectors, "
                f"{_f(s['S5']['share_of_rows_in_10_largest'])} of rows in the 10 largest, "
                f"{s['S5']['vectors_with_both_labels']} vectors with both labels", "",
                _table(["Model", "novel ROC AUC / AP", "seen ROC AUC / AP", "S2 count-stratified ROC AUC",
                        "S3 Spearman (malware, benign)"],
                       [[n, "—" if m["novel"] is None else f"{_f(m['novel']['roc'])} / {_f(m['novel']['ap'])}",
                         "—" if m["seen"] is None else f"{_f(m['seen']['roc'])} / {_f(m['seen']['ap'])}",
                         _f(m["S2_count_stratified_roc"]),
                         f"{_f(m['S3_spearman_score_count']['malware'])}, {_f(m['S3_spearman_score_count']['benign'])}"]
                        for n, m in s["models"].items()]), ""]
    return "\n".join(out)


def write_reports(summary, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "apk_lv5_freeze.md").write_text(freeze_markdown(summary))
    (folder / "apk_models_v2.md").write_text(models_v2_markdown(summary))
    return [folder / "apk_lv5_freeze.md", folder / "apk_models_v2.md"]
