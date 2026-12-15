"""Tune the Protocol A permission model at the registered 5% operating point."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from datetime import datetime, timezone
import fcntl
from fractions import Fraction
from importlib.metadata import version
import json
import math
import multiprocessing
import os
from pathlib import Path
import platform
import re
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

os.environ["OMP_NUM_THREADS"] = "1"

import numpy as np
import pandas as pd

import apk_lv5_train as trainer
import apk_models as models
import apk_splits as splits
from shield.apps import features_v2 as recipe, permission_model as pm

ROOT = splits.ROOT
PREREG = Path("docs/plans/apk_lv5a5_prereg.md")
REPORT = Path("reports/apk_lv5a5_tuning.md")
OUTPUT = Path("models/apk/lv5a5")
STEM = "A_lightgbm_tuned"
FOLD_SHA = "7f41b2662d2074e4313cc79f9b53afde3b95b915f18972fe330a750801663133"
SEED, TRIALS, BATCH, TREES, PATIENCE = 20261125, 200, 6, 3000, 100
BAR = {"tp": 2366, "fp": 130, "fn": 291, "tn": 3050}
BAR_THRESHOLD = -0.41229120681306813
BAR_F1, BAR_FPR, CEILING = Fraction(4732, 5153), Fraction(13, 318), Fraction(1, 20)
RULE = "P:70 registered 5% operating point on pooled A-train OOF raw margins; flag raw >= threshold_raw"
OOF_NOTE = ("Early stopping and cutoff selection can make OOF F1 optimistic, and the amount can vary by trial; "
            "the single validation check is the honest measure.")
MARKER = re.compile(r"^<!-- lv5a5-attempt (.+) -->$", re.MULTILINE)
PINS = {"optuna": "5.1.0", "sqlalchemy": "2.1.9", "alembic": "1.20.1", "colorlog": "6.12.0", "Mako": "1.4.3"}
FIXED = {k: v for k, v in models.LGBM_FIXED.items()
         if k not in {"class_weight", "force_col_wise", "subsample", "colsample_bytree"}}
FIXED.update(force_row_wise=True, metric="None")


def json_bytes(obj):
    return (json.dumps(obj, sort_keys=True, allow_nan=False) + "\n").encode()


def replace_file(path, raw):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(raw)
    temporary.replace(path)


def check_versions():
    pins = {**models.check_amendment_pins(), **PINS}
    for name, pin in PINS.items():
        if version(name) != pin:
            raise models.HarnessError(f"{name} must be pinned to {pin}")
    return pins


def committed_file(root, name):
    result = subprocess.run(["git", "show", f"HEAD:{name}"], cwd=root, capture_output=True)
    if result.returncode or not result.stdout or (root / name).read_bytes() != result.stdout:
        raise models.HarnessError(f"{name} must be committed at HEAD")
    return result.stdout


class AGuard(models.FileGuard):
    """Read A memberships only, with a one-open permit for A validation."""

    def __init__(self, data_root):
        super().__init__(data_root)
        self.validation = Path(splits.BENCHMARK_DIR) / "validation.csv"
        for name in set(models.ALLOWED_SPLITS) - {"train", "validation"}:
            del self.allowed[Path(splits.BENCHMARK_DIR) / f"{name}.csv"]
        self.validation_permitted = False
        self.validation_read = False

    def check(self, path, mode, flags):
        if isinstance(path, int) or path is None:
            return
        lexical = Path(os.path.abspath(os.fsdecode(path)))
        real = Path(os.path.realpath(lexical))
        if models._is_real_path(lexical.parts):
            self._refuse(str(lexical), "data/real/ is never opened")
        if (lexical.is_relative_to(self.data_root / "data") and lexical != real):
            self._refuse(str(lexical), "dataset inputs must resolve to their registered paths")
        manifest = splits.ROOT / "data/sources.yaml"
        if real == manifest and lexical == manifest and mode == "r":
            self._record("worktree/data/sources.yaml", "tracked source manifest")
            return
        if real.is_relative_to(splits.ROOT / "data") and not real.is_relative_to(self.data_root / "data"):
            self._refuse(str(real), "only the tracked source manifest may be read here")
        if real == self.data_root / self.validation:
            if not self.validation_permitted or self.validation_read:
                self._refuse(str(real), "A validation requires a fresh reservation after the lock")
            self.validation_read = True
        super().check(path, mode, flags)


class RealInputs:
    """Verify the committed protocol and rebuild A folds without using the two-protocol preflight."""

    def __init__(self, root=ROOT, environ=None):
        self.commit = trainer.clean_commit(run=subprocess.run, cwd=root)
        prereg = committed_file(root, PREREG)
        environ = os.environ if environ is None else environ
        if models.HOLDOUT_ENV in environ:
            raise models.HarnessError(f"{models.HOLDOUT_ENV} must be unset")
        self.root = splits.use_data_root(environ).resolve()
        self.pins = check_versions()
        models.verify_amendment()
        text = splits.PREREG.read_text()
        self.provenance = {
            "synthetic": False, "commit": self.commit, "prereg_sha256": models.sha256(prereg),
            "benchmark_prereg_sha256": models.PREREG_SHA256, "amendment_sha256": models.AMENDMENT_SHA256,
            "membership_sha256": {name: digest for name, digest in re.findall(
                r"^\| `(train|validation)\.csv` \| `([0-9a-f]{64})` \|$", text, re.MULTILINE)},
            "source_sha256": {name: {"zip": z, "csv": c}
                              for name, (z, c) in splits.prereg_source_digests(text).items()},
            "recipe_upstream_revision": json.loads(
                (ROOT / "src/shield/apps/features_v2_columns.json").read_text())["repository_revision"],
            "pins": self.pins,
        }
        self.expected_fold_sha = FOLD_SHA
        self.guard = AGuard(self.root)
        self.sources = None

    def access(self):
        return models.guarded(self.root, guard=self.guard)

    def load_train(self):
        with self.access():
            member = models.load_membership("train")
            self.sources = models._sources()
            return models._select(member, self.sources)

    def load_validation(self, lock_path, record_path):
        check_reservation(lock_path, record_path)
        with self.access():
            self.guard.validation_permitted = True
            try:
                member = models.load_membership("validation")
                return models._select(member, self.sources)
            finally:
                self.guard.validation_permitted = False


class SyntheticInputs:
    """Generated permission bits with separable signal and multiple held-out units per class."""

    expected_fold_sha = None

    def __init__(self):
        self.provenance = {"synthetic": True, "prereg_sha256": models.sha256((ROOT / PREREG).read_bytes()),
                           "pins": check_versions(), "seed": 29}
        self.validation_read = False

    def load_train(self):
        return self.side(29, 300)

    def load_validation(self, lock_path, record_path):
        check_reservation(lock_path, record_path)
        if self.validation_read:
            raise models.HarnessError("A validation already opened")
        self.validation_read = True
        return self.side(37, 120)

    @staticmethod
    def side(seed, n):
        rng = np.random.default_rng(seed)
        y = np.arange(n) % 2
        x = np.zeros((n, len(recipe.NAMES)), dtype=np.uint8)
        x[:, :2] = 1
        x[:, 2] = y
        x[:, 3:7] = rng.integers(0, 2, (n, 4))
        frame = pd.DataFrame({
            "file": np.where(y == 1, "real_malware_v1.csv", "real_legitimate_v1.csv"),
            "row_index": np.arange(n), "label": y, "group_id": np.arange(n) + seed * 1000,
            "Package": [f"synthetic.{seed}.{i}" for i in range(n)],
        })
        return frame, x


def prepare_folds(train, expected_sha, path):
    folds = models.build_a_folds(train)
    raw = models.fold_bytes(folds)
    digest = models.sha256(raw)
    if expected_sha is not None and digest != expected_sha:
        raise models.StopForOwner("Rebuilt folds_A.csv does not match the registered SHA-256")
    models.write_once(path, raw)
    return models.cv_plan("A", folds, train)[0], digest


def point_5(y, raw):
    return models.operating_point(y, raw, "5%")


def f1(stats):
    tp, fp, fn = (stats[key] for key in ("tp", "fp", "fn"))
    return Fraction(2 * tp, 2 * tp + fp + fn) if (tp or fp or fn) else Fraction(0)


def fpr(stats):
    return Fraction(stats["fp"], stats["fp"] + stats["tn"])


def readout(stats):
    return {**stats, "f1": str(f1(stats)), "fpr": str(fpr(stats))}


def suggest(trial):
    trial.suggest_int("num_leaves", 7, 63)
    trial.suggest_int("min_child_samples", 5, 200, log=True)
    trial.suggest_float("feature_fraction", 0.5, 1.0)
    if trial.suggest_categorical("bagging", ["off", "on"]) == "on":
        trial.suggest_float("bagging_fraction", 0.6, 1.0)
    trial.suggest_float("lambda_l1", 1e-8, 10, log=True)
    trial.suggest_float("lambda_l2", 1e-8, 10, log=True)
    trial.suggest_float("learning_rate", 0.01, 0.2, log=True)
    trial.suggest_float("scale_pos_weight", 0.5, 2.0)
    return trial.params


def fit_params(params):
    params = dict(params)
    on = params.pop("bagging") == "on"
    return {**FIXED, "bagging_freq": int(on), "bagging_fraction": 1.0, **params}


class RawFoldMetric:
    """Binary feval receives probabilities. Sum new trees in order to obtain exact raw margins."""

    def __init__(self, rows):
        self.rows = rows
        self.iteration = 0
        self.raw = np.zeros(len(rows), dtype=np.float64)

    def capture(self, env):
        self.booster = env.model

    capture.before_iteration = True

    def __call__(self, _probabilities, dataset):
        end = self.booster.current_iteration()
        while self.iteration < end:
            self.raw += self.booster.predict(self.rows, raw_score=True, num_threads=1,
                                             start_iteration=self.iteration, num_iteration=1)
            self.iteration += 1
        return "f1_at_5pct", float(f1(point_5(dataset.get_label(), self.raw))), True


def fit_fold(params, train_x, train_y, test_x, test_y):
    import lightgbm as lgb
    from threadpoolctl import threadpool_limits

    train_x, test_x = models.as_matrix(train_x), models.as_matrix(test_x)
    train = lgb.Dataset(train_x, label=train_y, feature_name=list(recipe.NAMES))
    held = lgb.Dataset(test_x, label=test_y, reference=train)
    metric = RawFoldMetric(test_x)
    with threadpool_limits(limits=1):
        booster = lgb.train(fit_params(params), train, num_boost_round=TREES, valid_sets=[held],
                            feval=metric, callbacks=[metric.capture, lgb.early_stopping(PATIENCE, verbose=False)])
    return booster.predict(test_x, raw_score=True, num_threads=1), booster.best_iteration


def trial_result(params, x, y, plan):
    raw = np.full(len(y), np.nan)
    iterations = []
    for fold in plan:
        train, held = fold["train"], fold["test"]
        if np.intersect1d(train, held).size or np.isfinite(raw[held]).any():
            raise models.HarnessError("OOF fold has overlapping fit and held-out rows")
        scores, iteration = fit_fold(params, x[train], y[train], x[held], y[held])
        raw[held] = scores
        iterations.append(iteration)
    if not np.isfinite(raw).all() or len(iterations) != models.FOLD_COUNT or any(i < 1 for i in iterations):
        raise models.HarnessError("OOF results must cover each A-train row with five fitted folds")
    point = point_5(y, raw)
    return {"params": params, "oof_f1": str(f1(point)), "oof_point": point, "best_iterations": iterations}


_WORKER_TRAIN = None


def init_worker(x, y, plan):
    global _WORKER_TRAIN
    _WORKER_TRAIN = (x, y, plan)


def evaluate_trial(params):
    return trial_result(params, *_WORKER_TRAIN)


def tune(x, y, plan, *, workers, storage, log=print, count=TRIALS):
    import optuna

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=SEED),
                                storage=storage, study_name="lv5a5")
    history = []
    with ProcessPoolExecutor(max_workers=min(workers, BATCH), mp_context=multiprocessing.get_context("spawn"),
                             max_tasks_per_child=1, initializer=init_worker, initargs=(x, y, plan)) as pool:
        for start in range(0, count, BATCH):
            batch = [(trial, suggest(trial)) for trial in (study.ask() for _ in range(min(BATCH, count - start)))]
            futures = [pool.submit(evaluate_trial, params) for _, params in batch]
            results = [future.result() for future in futures]
            for (trial, _), result in zip(batch, results):
                trial.set_user_attr("oof_f1_exact", result["oof_f1"])
                trial.set_user_attr("oof_point", result["oof_point"])
                trial.set_user_attr("best_iterations", result["best_iterations"])
                study.tell(trial, float(Fraction(result["oof_f1"])))
                history.append({"trial": trial.number, **result})
            log(f"Trials {len(history)}/{count} complete")
    return history


def select_trial(history):
    return max(history, key=lambda trial: (Fraction(trial["oof_f1"]), -trial["trial"]))


def refit(params, x, y, trees):
    import lightgbm as lgb
    from threadpoolctl import threadpool_limits

    train = lgb.Dataset(models.as_matrix(x), label=y, feature_name=list(recipe.NAMES))
    with threadpool_limits(limits=1):
        booster = lgb.train(fit_params(params), train, num_boost_round=trees)
    if booster.current_iteration() != trees:
        raise models.StopForOwner("The full A-train refit did not produce the locked number of trees")
    return booster


def refit_locked(trial, x, y, path):
    from types import SimpleNamespace

    trees = int(median(trial["best_iterations"]))
    estimator = SimpleNamespace(booster_=refit(trial["params"], x, y, trees))
    raw, suffix = trainer.serialise("lightgbm", estimator)
    duplicate, _ = trainer.serialise("lightgbm", SimpleNamespace(booster_=refit(trial["params"], x, y, trees)))
    if raw != duplicate:
        raise models.StopForOwner("The two full A-train refits differ in their LightGBM text bytes")
    if len(raw) >= pm.MODEL_CAP:
        raise models.StopForOwner("The LightGBM refit must be smaller than 32 MiB")
    threshold = trial["oof_point"]["threshold"]
    if threshold is not None and not math.isfinite(threshold):
        raise models.StopForOwner("The registered operating point returned a non-finite numeric cutoff")
    lock = {"trial": trial["trial"], "trial_sha256": models.sha256(json_bytes(trial)),
            "model_sha256": models.sha256(raw), "cutoff_sha256": models.sha256(json_bytes(threshold)),
            "threshold_raw": threshold, "trees": trees}
    models.write_once(path.parent / "trial.locked.json", json_bytes(trial))
    models.write_once(path.parent / "refit.locked", raw)
    models.write_once(path, json_bytes(lock))
    return estimator, raw, suffix, lock


def reserve(lock_path, record_path, reason):
    record = {"attempt": int(record_path.parent.name.removeprefix("attempt-")),
              "reason": reason, "lock_sha256": models.sha256(lock_path.read_bytes()),
              "reserved_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    models.write_once(record_path, json_bytes(record))
    return record


def check_reservation(lock_path, record_path):
    if not lock_path.is_file() or not record_path.is_file():
        raise models.HarnessError("A validation requires a persisted lock and attempt reservation")
    record = json.loads(record_path.read_bytes())
    if record["lock_sha256"] != models.sha256(lock_path.read_bytes()):
        raise models.HarnessError("A validation lock differs from the reserved lock")


def next_attempt(out, report, again, *, commit_root=None):
    records = sorted(out.glob("attempt-*/reservation.json"))
    markers = MARKER.findall(report.read_text()) if report.exists() else []
    if markers != [path.read_text().rstrip("\n") for path in records]:
        raise models.HarnessError("Validation reservations must match the records embedded in the tuning report")
    if records:
        if not again or not again.strip():
            raise models.HarnessError('A validation already reserved; repeat requires --again "reason"')
        if commit_root is not None:
            committed_file(commit_root, report.relative_to(commit_root))
    elif again is not None:
        raise models.HarnessError("--again requires a prior validation reservation")
    seen = max((int(path.name.removeprefix("attempt-")) for path in out.glob("attempt-*")), default=0)
    return out / f"attempt-{seen + 1:06d}"


def confusion(y, raw, threshold):
    positive = np.asarray(y, dtype=bool)
    flagged = raw >= threshold if threshold is not None else np.zeros(len(raw), dtype=bool)
    return {"tp": int(np.sum(positive & flagged)), "fp": int(np.sum(~positive & flagged)),
            "fn": int(np.sum(positive & ~flagged)), "tn": int(np.sum(~positive & ~flagged))}


def verdict(counts, threshold, low, high):
    if threshold is None or not math.isfinite(threshold):
        return "KEEP_CURRENT", "The pooled OOF 5% point was all-negative with no finite cutoff.", False
    if not low < threshold <= high:
        return "KEEP_CURRENT", "The locked OOF cutoff falls outside the loader's validation range.", False
    if fpr(counts) > CEILING:
        return "KEEP_CURRENT", "The validation FPR exceeds 1/20 at the locked cutoff.", True
    if f1(counts) <= BAR_F1:
        return "KEEP_CURRENT", "The validation F1 does not strictly exceed 4732/5153.", True
    return "WIN", "The validation F1 exceeds 4732/5153 and the FPR is at most 1/20.", True


def metadata(provenance, train, trial, lock, validation, decision, reason, low, high):
    return {
        "model_type": "lightgbm", "model_format": "lightgbm-text", "library": "lightgbm",
        "library_version": version("lightgbm"), "model_sha256": lock["model_sha256"],
        "locked_name": "lightgbm", "input": "recipe bits", "protocol": "A", "app_eligible": True,
        "final_holdout_eligible": False,
        "recipe": {"version": recipe.RECIPE_VERSION, "hash": recipe.RECIPE_HASH, "names": list(recipe.NAMES),
                   "full_names": [feature["full_name"] for feature in recipe.FEATURES]},
        "positive_class": {"malware": 1},
        "eligibility": {"min_set_bits": 2, "max_declarations": 4096},
        "score": "raw margin (log-odds) for class 1: Booster.predict(raw_score=True, num_threads=1)",
        "decision": {"rule": RULE, "threshold_raw": lock["threshold_raw"], "validation_raw_min": low,
                     "validation_raw_max": high, "validation_side": "validation", "at_threshold": validation,
                     "verdict": decision, "reason": reason},
        "training": {"side": "train", "rows": len(train), "malware": int(train.label.sum()),
                     "benign": int(train.label.eq(0).sum()), "weights": "unit rows; scale_pos_weight only"},
        "tuning": {"metric": "exact F1 at the pooled OOF 5% point", "chosen_trial": trial, "fixed": FIXED,
                   "lock": lock},
        "provenance": provenance,
    }


def report_entry(record, provenance, history, trial, lock):
    mode = "Synthetic" if provenance["synthetic"] else "Real"
    return (
        f"\n## {mode} validation attempt {record['attempt']}\n\n"
        f"<!-- lv5a5-attempt {json_bytes(record).decode().strip()} -->\n\n"
        f"Reserved at {record['reserved_utc']}. Reason: "
        f"{json.dumps(record['reason']) if record['reason'] else 'Initial attempt'}.\n\n"
        f"{OOF_NOTE}\n\n"
        f"### Provenance and lock\n\n```json\n{json.dumps({**provenance, 'lock': lock}, indent=2)}\n```\n\n"
        f"Selected trial **{trial['trial']}**, exact OOF F1 **{trial['oof_f1']}**, "
        f"fold best iterations **{trial['best_iterations']}**, median refit **{lock['trees']}**. "
        f"Pooled OOF cutoff **{lock['threshold_raw']!r}**.\n\n"
        "### Optuna trial history\n\n"
        "| Trial | OOF F1 | Best iterations by fold | Parameters |\n|---:|---:|---|---|\n"
        + "".join(f"| {row['trial']} | {row['oof_f1']} | {row['best_iterations']} | "
                  f"`{json.dumps(row['params'], sort_keys=True)}` |\n" for row in history)
    )


def validation_entry(candidate, low, high, decision, reason):
    rows = [("Pinned A_lightgbm at its registered 5% cutoff", readout(BAR)),
            ("Candidate at the locked OOF cutoff", candidate)]
    return (
        f"\n### Validation result\n\n**{decision}**. {reason}\n\n"
        f"Pinned cutoff {BAR_THRESHOLD!r}. Candidate validation raw range [{low!r}, {high!r}].\n\n"
        "| Readout | TP | FP | FN | TN | Exact F1 | Exact FPR |\n|---|---:|---:|---:|---:|---:|---:|\n"
        + "".join(f"| {name} | {r['tp']} | {r['fp']} | {r['fn']} | {r['tn']} | {r['f1']} | {r['fpr']} |\n"
                  for name, r in rows)
    )


def run(inputs, out, report, *, workers, again=None, commit_root=None, log=print, count=TRIALS):
    out.mkdir(parents=True, exist_ok=True)
    report.parent.mkdir(parents=True, exist_ok=True)
    with (out / "run.lock").open("a") as mutex:
        try:
            fcntl.flock(mutex, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise models.HarnessError("Another Lv5a-5 run is active") from error
        return run_attempt(inputs, out, report, workers, again, commit_root, log, count)


def run_attempt(inputs, out, report, workers, again, commit_root, log, count):
    attempt = next_attempt(out, report, again, commit_root=commit_root)
    train, x = inputs.load_train()
    plan, fold_sha = prepare_folds(train, inputs.expected_fold_sha, attempt / "folds_A.csv")
    y = train.label.to_numpy()
    storage = f"sqlite:///{attempt / 'study.sqlite3'}"
    history = tune(x, y, plan, workers=workers, storage=storage, log=log, count=count)
    best = select_trial(history)
    lock_path, record_path = attempt / "lock.json", attempt / "reservation.json"
    estimator, raw, suffix, lock = refit_locked(best, x, y, lock_path)
    provenance = {
        **inputs.provenance, "folds_sha256": {"A": fold_sha}, "train_sha256": trainer.train_digest(train, x),
        "trials_sha256": models.sha256(json_bytes(history)), "python": sys.version.split()[0],
        "platform": platform.platform(), "seeds": {"optuna": SEED, "lightgbm": FIXED["seed"]}, "workers": workers,
    }
    previous = report.read_text() if report.exists() else "# Lv5a-5 Protocol A LightGBM tuning\n"
    record = reserve(lock_path, record_path, again)
    reserved = previous + report_entry(record, provenance, history, best, lock)
    replace_file(report, (reserved + "\nValidation reserved. A result has not yet been recorded.\n").encode())
    log(f"Validation attempt {record['attempt']} reserved after lock {record['lock_sha256']}")
    val, v = inputs.load_validation(lock_path, record_path)
    scores = models.app_margin("lightgbm", estimator, v)
    if scores.shape != (len(val),) or not np.isfinite(scores).all() or set(val.label) != {0, 1}:
        raise models.StopForOwner("A validation needs finite margins and both labels")
    if not inputs.provenance["synthetic"] and (int(val.label.sum()), int(val.label.eq(0).sum())) != (2657, 3180):
        raise models.StopForOwner("A validation class counts differ from the registered 2657 malware and 3180 benign")
    low, high = float(scores.min()), float(scores.max())
    threshold = lock["threshold_raw"]
    counts = confusion(val.label, scores, threshold)
    candidate = readout(counts)
    decision, reason, usable = verdict(counts, threshold, low, high)
    result = reserved + validation_entry(candidate, low, high, decision, reason)
    result += (f"\nValidation rows and bits SHA-256 `{trainer.train_digest(val, v)}`.\n")
    replace_file(report, result.encode())
    if usable:
        meta = metadata(provenance, train, best, lock, candidate, decision, reason, low, high)
        with TemporaryDirectory(dir=attempt) as probe:
            parity = trainer.parity_check(STEM, "lightgbm", raw, suffix, meta, v, scores, [threshold], Path(probe),
                                         shipped_threshold=threshold)
        if parity["worker_peak_rss_mib"] >= trainer.WATCHDOG_MIB:
            raise models.StopForOwner("The spawned loader worker must peak below 1,536 MiB RSS")
        meta["build"] = {"parity": parity, "refit_byte_identical": True, "model_bytes": len(raw)}
        meta_raw = json_bytes(meta)
        for name, content in ((STEM + suffix, raw), (STEM + ".meta.json", meta_raw)):
            models.write_once(attempt / name, content)
            replace_file(out / name, content)
        result += f"\nBundle metadata SHA-256 `{models.sha256(meta_raw)}`.\n\n"
        result += f"```json\n{json.dumps(meta['build'], indent=2)}\n```\n"
    else:
        result += "\nNo candidate bundle was published for this attempt.\n"
    replace_file(report, result.encode())
    log(f"{decision}. {reason}")
    return {"history": history, "best": best, "lock": lock, "validation": candidate, "verdict": decision}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--synthetic", action="store_true")
    mode.add_argument("--real", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--again")
    args = parser.parse_args(argv)
    if args.workers < 1:
        parser.error("--workers must be positive")
    if args.synthetic and (args.out is None or args.out.resolve().is_relative_to(ROOT) or args.again is not None):
        parser.error("--synthetic needs an --out scratch directory outside the worktree")
    if args.real and args.out is not None:
        parser.error("--real writes only to the registered output paths")
    try:
        if args.real:
            run(RealInputs(), ROOT / OUTPUT, ROOT / REPORT, workers=args.workers, again=args.again,
                commit_root=ROOT, log=lambda line: print(line, flush=True))
        else:
            out = args.out.resolve()
            run(SyntheticInputs(), out, out / REPORT.name, workers=args.workers,
                log=lambda line: print(line, flush=True))
    except (models.HarnessError, models.ForbiddenRead, splits.DataRootError) as error:
        print(f"STOPPED. {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
