"""Lv5a harness: guarded data access, cross-validation folds, trial lists and the registered baselines.

Lv5a-2 scope (docs/plans/apk_lv5a_design.md section 13): train and validation sides only. Nothing here
tunes, selects or saves a model. The only fits are the three registered validation baselines of the
pre-registration (P:82), refitted to prove that the harness reads the registered rows.

Data access rules (design section 4):
- K1: no call to load_split('final_holdout'). The time loader's existing guard is the one read of that
  membership (digest + key comparison, nothing returned); the file guard below allows it there only.
- K2: refuse to start while SHIELD_APK_FINAL_HOLDOUT is set to any value.
- K5 and D5: rows come only through the four memberships train, validation, time_train, time_validation.
- No dev-test membership is ever opened, and nothing under data/real/ is ever opened.
"""
from contextlib import contextmanager
from fractions import Fraction
import hashlib
from importlib.metadata import version as installed_version
import io
import json
import math
import os
from pathlib import Path
import re
import sys

import numpy as np
import pandas as pd

import apk_splits as splits
from shield.apps import features_v2 as recipe

HOLDOUT_ENV = "SHIELD_APK_FINAL_HOLDOUT"
PROTOCOLS = {"A": ("train", "validation"), "B": ("time_train", "time_validation")}
ALLOWED_SPLITS = ("train", "validation", "time_train", "time_validation")
SOURCE_FILES = {"real_malware_v1.csv": 1, "real_legitimate_v1.csv": 0}
META_COLUMNS = ("Package", "MalFamily", "Detection_Ratio", "HighestModDate", "nr_permissions", "total_perm")
PINNED = ("numpy", "scikit-learn", "lightgbm", "threadpoolctl")
OUT_DIR = splits.ROOT / "models/apk/lv5"
FOLD_COUNT = 5
BLOCK_COUNT = 10
TRIALS = 30
TRIAL_SEED = 42
FLOOD = 4096
FAMILY_MACRO_MIN_POSITIVES = 20


class HarnessError(RuntimeError):
    """The harness refuses to run."""


class ForbiddenRead(PermissionError):
    """A file the Lv5a-2 harness must never open."""


# --------------------------------------------------------------------------------------------------
# Start-up checks (K2, D6, D7)
# --------------------------------------------------------------------------------------------------

def requirement_pins(path=None):
    path = splits.ROOT / "requirements.txt" if path is None else path
    pins = {}
    for line in Path(path).read_text().splitlines():
        match = re.match(r"^([A-Za-z0-9_.-]+)==([^\s;#]+)", line.strip())
        if match and match.group(1).lower() in PINNED:
            pins[match.group(1).lower()] = match.group(2)
    if set(pins) != set(PINNED):
        raise HarnessError("requirements.txt does not pin " + ", ".join(sorted(set(PINNED) - set(pins))))
    return pins


def check_versions(get_version=None):
    get_version = installed_version if get_version is None else get_version
    wrong = {name: (pin, get_version(name)) for name, pin in requirement_pins().items()
             if get_version(name) != pin}
    if wrong:
        raise HarnessError("Installed versions differ from the pins: " + ", ".join(
            f"{name} {have} (pin {pin})" for name, (pin, have) in sorted(wrong.items())))
    return {name: pin for name, pin in requirement_pins().items()}


def check_environment(environ=None):
    """K2 before anything else, then the data root (no fallback), then the version pins."""
    environ = os.environ if environ is None else environ
    if HOLDOUT_ENV in environ:
        raise HarnessError(f"{HOLDOUT_ENV} is set; the Lv5 harness never runs with it (K2)")
    root = splits.use_data_root(environ)
    return root, check_versions()


# --------------------------------------------------------------------------------------------------
# File guard: every open is checked, every data file opened is recorded
# --------------------------------------------------------------------------------------------------

_ACTIVE = []          # the active guard, if any (audit hooks cannot be removed, so the hook is gated)
_HOOKED = False
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC


def _is_real_path(parts):
    return any(a == "data" and b == "real" for a, b in zip(parts, parts[1:]))


def _guard_frame():
    """True when the current open comes from load_split's time guard reading final_holdout."""
    frame = sys._getframe(1)
    while frame is not None:
        if frame.f_code is splits._verified_membership.__code__:
            caller = frame.f_back
            return (frame.f_locals.get("name") == "final_holdout" and caller is not None
                    and caller.f_code is splits.load_split.__code__
                    and str(caller.f_locals.get("name", "")).startswith("time_"))
        frame = frame.f_back
    return False


class FileGuard:
    """Allow-list for data files. Records every data or tracked-input file the harness opens."""

    def __init__(self, data_root):
        self.data_root = Path(os.path.realpath(data_root))
        self.allowed = {
            Path(splits.KRONODROID_DIR) / "real_malware_v1.zip": "source archive",
            Path(splits.KRONODROID_DIR) / "real_legitimate_v1.zip": "source archive",
            **{Path(splits.BENCHMARK_DIR) / (name + ".csv"): "membership" for name in ALLOWED_SPLITS},
        }
        self.holdout = Path(splits.BENCHMARK_DIR) / "final_holdout.csv"
        self.opened = []      # (path, role), in first-open order
        self.refused = []

    def _record(self, path, role):
        if (path, role) not in self.opened:
            self.opened.append((path, role))

    def _refuse(self, path, why):
        self.refused.append((path, why))
        raise ForbiddenRead(f"Lv5a-2 harness refuses to open {path}: {why}")

    def check(self, path, mode, flags):
        if isinstance(path, int) or path is None:
            return
        real = Path(os.path.realpath(os.fsdecode(path)))
        if _is_real_path(real.parts):
            self._refuse(str(real), "data/real/ is never opened")
        writing = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (
            isinstance(flags, int) and mode is None and flags & _WRITE_FLAGS)
        if real.is_relative_to(self.data_root):
            relative = real.relative_to(self.data_root)
            # The interpreter's own environment may sit inside the data root; only it may be written.
            if writing and relative.parts[:1] != (".venv",):
                self._refuse(str(relative), "the data root is read only")
            if relative.parts[:1] != ("data",):
                return
            where = "$" + splits.DATA_ROOT_ENV + "/" + str(relative)
            if relative in self.allowed:
                self._record(where, self.allowed[relative])
            elif relative == self.holdout and _guard_frame():
                self._record(where, "K1 guard read through load_split (digest and key check only)")
            else:
                self._refuse(str(relative), "not a train or validation input")
        elif real.is_relative_to(splits.ROOT) and not writing:
            relative = real.relative_to(splits.ROOT)
            if relative.parts[:1] in {("data",), ("docs",)} or relative == Path("requirements.txt"):
                self._record("worktree/" + str(relative), "tracked input")


def _audit(event, args):
    if event == "open" and _ACTIVE:
        _ACTIVE[-1].check(*(list(args) + [None, None])[:3])


@contextmanager
def guarded(data_root, *, guard=None):
    global _HOOKED
    if not _HOOKED:
        sys.addaudithook(_audit)
        _HOOKED = True
    guard = FileGuard(data_root) if guard is None else guard
    _ACTIVE.append(guard)
    try:
        yield guard
    finally:
        _ACTIVE.remove(guard)


# --------------------------------------------------------------------------------------------------
# Rows (K1, K5, D3, D4, D5)
# --------------------------------------------------------------------------------------------------

def load_membership(name):
    if name not in ALLOWED_SPLITS:
        raise HarnessError(f"Split {name!r} is not available to Lv5a-2 (only {', '.join(ALLOWED_SPLITS)})")
    return splits.load_split(name)


def _sources():
    """Each source CSV parsed once: recipe bits as uint8 (the registered read) plus metadata as text."""
    parsed = {}
    for name in splits.FILES:
        member, raw = splits.read_source(name)
        header = raw.split(b"\n", 1)[0].decode("utf-8").rstrip("\r").split(",")
        dtypes = {**{column: np.uint8 for column in recipe.NAMES}, **{column: str for column in META_COLUMNS}}
        frame = pd.read_csv(io.BytesIO(raw), usecols=[*recipe.NAMES, *META_COLUMNS], dtype=dtypes,
                            keep_default_na=False)
        parsed[member] = (frame, header)
    return parsed


def _select(membership, sources):
    """Membership rows joined to their source row by (file, row_index); nothing else is kept."""
    if not set(membership.file) <= set(SOURCE_FILES):
        raise HarnessError("Membership names an unknown source file")
    meta_parts, x_parts = [], []
    for member, selected in membership.groupby("file", sort=False):
        frame = sources[member][0]
        rows = frame.loc[selected.row_index]
        meta_parts.append(rows[list(META_COLUMNS)].set_axis(selected.index))
        x_parts.append(rows[list(recipe.NAMES)].set_axis(selected.index))
    meta = pd.concat(meta_parts).loc[membership.index]
    x = pd.concat(x_parts).loc[membership.index].to_numpy()
    side = membership.assign(label=membership.file.map(SOURCE_FILES).astype(int), **meta)
    ratio = pd.to_numeric(side.Detection_Ratio, errors="coerce")
    definite = np.where(side.label.eq(1), ratio.gt(0) & side.MalFamily.ne(""), ratio.eq(0))
    if not definite.all():
        raise HarnessError("Membership row is not a definite source row")
    return side.reset_index(drop=True), x


def load_protocol(protocol):
    """Train and validation of one protocol, as (frame, bits) pairs, plus both source headers."""
    if protocol not in PROTOCOLS:
        raise HarnessError("Unknown protocol")
    memberships = [load_membership(name) for name in PROTOCOLS[protocol]]
    sources = _sources()
    sides = [_select(membership, sources) for membership in memberships]
    headers = {member: header for member, (_, header) in sources.items()}
    return sides[0], sides[1], headers


# --------------------------------------------------------------------------------------------------
# Folds (OD3, D12, D13)
# --------------------------------------------------------------------------------------------------

def build_a_folds(train, folds=FOLD_COUNT):
    """Per class: units by row count (largest first, ties by group_id) to the fold with the fewest rows."""
    units = train.groupby("group_id").label.agg(["first", "nunique", "size"])
    if units["nunique"].gt(1).any():
        raise HarnessError("A unit holds both classes")
    mapping = {}
    for label in (1, 0):
        part = units[units["first"].eq(label)].reset_index()
        part = part.sort_values(["size", "group_id"], ascending=[False, True], kind="mergesort")
        load = [0] * folds
        for group, size in zip(part.group_id, part["size"]):
            fold = min(range(folds), key=lambda k: (load[k], k))
            mapping[group] = fold + 1
            load[fold] += size
    assignment = train[["file", "row_index", "group_id"]].assign(fold=train.group_id.map(mapping))
    check_a_folds(assignment, train, folds)
    return assignment


def check_a_folds(assignment, train, folds=FOLD_COUNT):
    if len(assignment) != len(train) or assignment.fold.isna().any():
        raise AssertionError("A folds do not cover A train")
    if not assignment.fold.isin(range(1, folds + 1)).all():
        raise AssertionError("A fold number out of range")
    if assignment.groupby("group_id").fold.nunique().gt(1).any():
        raise AssertionError("A family or package unit straddles two folds")


def parse_dates(raw):
    parsed = pd.to_datetime(raw, format="%m/%d/%Y", errors="coerce")
    parsed = parsed.fillna(pd.to_datetime(raw, format="%Y-%m-%d", errors="coerce"))
    return parsed.where(parsed.between("2008-01-01", "2020-12-31"))


def build_b_blocks(train, blocks=BLOCK_COUNT):
    """Packages by earliest valid date, cut at floor(k N / 10); equal dates join the later block."""
    dates = parse_dates(train.HighestModDate)
    if dates.isna().any():
        raise HarnessError("B train row without a valid date")
    span = dates.groupby(train.group_id).agg(["min", "max"])
    ordered = span["min"].sort_values().to_numpy()
    cuts = np.array([ordered[k * len(ordered) // blocks] for k in range(1, blocks)])
    first = np.searchsorted(cuts, span["min"].to_numpy(), side="right") + 1
    last = np.searchsorted(cuts, span["max"].to_numpy(), side="right") + 1
    block = pd.Series(first, index=span.index)
    in_cv = pd.Series((first == last).astype(int), index=span.index)
    assignment = train[["file", "row_index", "group_id"]].assign(
        block=train.group_id.map(block), in_cv=train.group_id.map(in_cv))
    check_b_folds(assignment, dates, blocks)
    return assignment, cuts


def b_fold_rows(assignment, fold, blocks=BLOCK_COUNT):
    """Row masks (train, test) for time fold j: train on blocks 1..(blocks/2 - 1 + j), test on the next."""
    usable = assignment.in_cv.eq(1)
    test_block = blocks // 2 + fold
    return usable & assignment.block.lt(test_block), usable & assignment.block.eq(test_block)


def check_b_folds(assignment, dates, blocks=BLOCK_COUNT):
    dates = pd.Series(np.asarray(dates), index=assignment.index)
    usable = assignment.in_cv.eq(1)
    if assignment[usable].groupby("group_id").block.nunique().gt(1).any():
        raise AssertionError("A B package is split across blocks")
    if not assignment.block.isin(range(1, blocks + 1)).all():
        raise AssertionError("B block number out of range")
    spans = dates[usable].groupby(assignment.block[usable]).agg(["min", "max"]).sort_index()
    if not (spans["max"].iloc[:-1].to_numpy() < spans["min"].iloc[1:].to_numpy()).all():
        raise AssertionError("B blocks are not time ordered")
    for fold in range(1, FOLD_COUNT + 1):
        train_rows, test_rows = b_fold_rows(assignment, fold, blocks)
        if train_rows.any() and test_rows.any() and dates[train_rows].max() >= dates[test_rows].min():
            raise AssertionError("A B fold trains on a date at or after its test block's first date")


def fold_counts(assignment, train, protocol):
    """Aggregate counts only: rows and units by class, per fold (A) or per block and fold (B)."""
    frame = assignment.assign(label=train.label.to_numpy())
    out = {"protocol": protocol, "rows": int(len(frame)),
           "malware": int(frame.label.sum()), "benign": int((1 - frame.label).sum())}

    def tally(part):
        return {"malware": int(part.label.sum()), "benign": int((1 - part.label).sum()),
                "malware_units": int(part[part.label.eq(1)].group_id.nunique()),
                "benign_units": int(part[part.label.eq(0)].group_id.nunique())}

    if protocol == "A":
        out["folds"] = {int(k): tally(part) for k, part in frame.groupby("fold")}
        # The fold unit is group_id (family or benign package). A package can still sit in two
        # malware families on the same side; count those packages, which the unit rule allows.
        spread = frame.groupby(train.Package.to_numpy()).fold.nunique()
        out["packages_in_two_or_more_folds"] = int(spread.gt(1).sum())
    else:
        out["blocks"] = {int(k): tally(part) for k, part in frame[frame.in_cv.eq(1)].groupby("block")}
        out["excluded"] = tally(frame[frame.in_cv.eq(0)])
        out["folds"] = {}
        for fold in range(1, FOLD_COUNT + 1):
            train_rows, test_rows = b_fold_rows(frame, fold)
            out["folds"][fold] = {"train": tally(frame[train_rows]), "test": tally(frame[test_rows])}
    return out


def fold_bytes(assignment):
    return assignment.to_csv(index=False, lineterminator="\n").encode("utf-8")


# --------------------------------------------------------------------------------------------------
# Trial lists (OD4)
# --------------------------------------------------------------------------------------------------

LR_FIXED = {"solver": "liblinear", "class_weight": "balanced", "random_state": 42, "max_iter": 2000}
HGB_FIXED = {"early_stopping": False, "class_weight": "balanced", "random_state": 42, "max_depth": None}
LGBM_FIXED = {"objective": "binary", "class_weight": "balanced", "subsample": 1, "colsample_bytree": 1,
              "max_depth": -1, "deterministic": True, "force_col_wise": True, "num_threads": 1, "seed": 42,
              "verbose": -1}
GBM_TO_LIGHTGBM = {"learning_rate": "learning_rate", "max_leaf_nodes": "num_leaves", "max_iter": "n_estimators",
                   "min_samples_leaf": "min_child_samples", "l2_regularization": "reg_lambda",
                   "max_features": "colsample_bynode"}
DRAW_RULES = [
    "One numpy.random.default_rng(42). LR trials 1-30 are drawn first, then the shared GBM trials 1-30.",
    "Within a trial, parameters are drawn in the order of the design's OD4 table.",
    "Log-uniform on [lo, hi]: exp(rng.uniform(log lo, log hi)).",
    "Integer log-uniform on [a, b]: min(b, floor(exp(rng.uniform(log a, log(b + 1))))).",
    "Uniform on [lo, hi]: rng.uniform(lo, hi). l1 or l2: ('l1', 'l2')[rng.integers(2)].",
    "LightGBM uses the GBM draws unchanged, renamed by gbm_to_lightgbm.",
]


def _log_uniform(rng, lo, hi):
    return float(math.exp(rng.uniform(math.log(lo), math.log(hi))))


def _int_log_uniform(rng, lo, hi):
    return int(min(hi, math.floor(math.exp(rng.uniform(math.log(lo), math.log(hi + 1))))))


def draw_trials(seed=TRIAL_SEED, count=TRIALS):
    rng = np.random.default_rng(seed)
    lr = [{"trial": t + 1, "C": _log_uniform(rng, 1e-3, 1e3), "penalty": ("l1", "l2")[int(rng.integers(2))]}
          for t in range(count)]
    gbm = []
    for t in range(count):
        gbm.append({"trial": t + 1,
                    "learning_rate": _log_uniform(rng, 0.01, 0.3),
                    "max_leaf_nodes": _int_log_uniform(rng, 4, 128),
                    "max_iter": _int_log_uniform(rng, 50, 1000),
                    "min_samples_leaf": _int_log_uniform(rng, 5, 200),
                    "l2_regularization": _log_uniform(rng, 1e-3, 10),
                    "max_features": float(rng.uniform(0.5, 1.0))})
    lightgbm = [{"trial": trial["trial"], **{GBM_TO_LIGHTGBM[k]: v for k, v in trial.items() if k != "trial"}}
                for trial in gbm]
    return {
        "seed": seed, "trials_per_model": count, "draw_rules": DRAW_RULES,
        "gbm_to_lightgbm": GBM_TO_LIGHTGBM,
        "fixed": {"lr": LR_FIXED, "hgb": HGB_FIXED, "lightgbm": LGBM_FIXED},
        "trials": {"lr": lr, "hgb": gbm, "lightgbm": lightgbm},
    }


def trial_bytes(trials):
    return (json.dumps(trials, indent=1, sort_keys=True) + "\n").encode("utf-8")


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def write_once(path, raw):
    """Write the file, or confirm an existing one has the same bytes. Never overwrite a different file."""
    path = Path(path)
    if path.exists():
        if sha256(path.read_bytes()) != sha256(raw):
            raise HarnessError(f"{path.name} exists with a different SHA-256; refusing to overwrite")
        return "unchanged"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(raw)
    temporary.replace(path)
    return "written"


# --------------------------------------------------------------------------------------------------
# Registered baselines (P:82) and their validation readouts (P:84-91, P:108-134)
# --------------------------------------------------------------------------------------------------

BASELINE_SETTINGS = {"C": 10, "solver": "liblinear", "class_weight": "balanced", "random_state": 42,
                     "max_iter": 2000}


def fit_baselines(train, x):
    """(a) training prior, (b) count LR, (c) recipe LR. Returns a scorer per baseline."""
    from sklearn.linear_model import LogisticRegression

    prior = train.label.mean()
    fitted = []
    for count_only in (True, False):
        model = LogisticRegression(**BASELINE_SETTINGS)
        model.fit(x.sum(axis=1, keepdims=True) if count_only else x, train.label)
        fitted.append((count_only, model))

    def score(v):
        scores = [np.full(len(v), prior)]
        for count_only, model in fitted:
            scores.append(model.predict_proba(v.sum(axis=1, keepdims=True) if count_only else v)[:, 1])
        return scores

    return score


def pooled_readout(val, scores, seed=splits.SEED, draws=2000):
    from sklearn.metrics import average_precision_score, roc_auc_score

    y = val.label.to_numpy()
    groups = pd.factorize(val.group_id, sort=True)[0]
    rng = np.random.default_rng(seed)
    intervals = []
    for _ in range(draws):
        sampled = rng.integers(groups.max() + 1, size=groups.max() + 1)
        weights = np.bincount(sampled, minlength=groups.max() + 1)[groups]
        if len(np.unique(y[weights > 0])) == 2:
            intervals.append([[roc_auc_score(y, s, sample_weight=weights),
                               average_precision_score(y, s, sample_weight=weights)] for s in scores])
    out = []
    for i, s in enumerate(scores):
        low, high = np.percentile(np.asarray(intervals)[:, i], [2.5, 97.5], axis=0).tolist()
        out.append({"roc": roc_auc_score(y, s), "ap": average_precision_score(y, s),
                    "roc_ci": [low[0], high[0]], "ap_ci": [low[1], high[1]], "valid": len(intervals)})
    return out


def family_readout(val, scores, seed=splits.SEED, draws=2000):
    """The registered family readout (scripts/apk_validation_baselines.py), returning values."""
    from sklearn.metrics import average_precision_score, roc_auc_score, roc_curve

    y = val.label.to_numpy()
    benign = y == 0
    families = val[val.label.eq(1)].groupby("group_id").indices
    positive_indices = np.flatnonzero(~benign)
    results = []
    for model, score in enumerate(scores):
        fpr, recall, thresholds = roc_curve(y, score, drop_intermediate=False)
        locked = []
        for ceiling in (.01, .05):
            allowed = np.flatnonzero(fpr <= ceiling)
            locked.append(thresholds[allowed[np.argmax(recall[allowed])]])
        profiles, eligible, family_groups, supports, per_family = [], [], [], [], []
        ranks = np.unique(score, return_inverse=True)[1]
        for group, relative in families.items():
            positives = positive_indices[relative]
            indices = np.r_[positives, np.flatnonzero(benign)]
            metrics = [roc_auc_score(y[indices], score[indices]),
                       average_precision_score(y[indices], score[indices]),
                       *(np.mean(score[positives] >= threshold) for threshold in locked)]
            rank, freq = np.unique(ranks[positives], return_counts=True)
            profiles.append((rank, freq, np.cumsum(freq[::-1])[::-1], metrics[2:]))
            family_groups.append(group)
            supports.append(len(positives))
            if len(positives) >= FAMILY_MACRO_MIN_POSITIVES:
                eligible.append(metrics)
            per_family.append((int(group), len(positives), metrics))
        macro = np.mean(eligible, axis=0).tolist() if eligible else [None] * 4
        negative_groups = val.group_id.to_numpy()[benign]

        def intervals(selected):
            if not len(selected):
                return 0, ([None] * 4, [None] * 4)
            unit_ids = np.unique(np.r_[negative_groups, np.asarray(family_groups)[selected]])
            neg_codes = np.searchsorted(unit_ids, negative_groups)
            codes = np.searchsorted(unit_ids, np.asarray(family_groups)[selected])
            rng = np.random.default_rng(seed)
            kept = []
            for _ in range(draws):
                weights = np.bincount(rng.integers(len(unit_ids), size=len(unit_ids)),
                                      minlength=len(unit_ids))
                negatives = np.bincount(ranks[benign], weights=weights[neg_codes], minlength=ranks.max() + 1)
                below = negatives.cumsum() - negatives
                total = negatives.sum()
                included, multiplicities = [], []
                for i, copies in zip(selected, weights[codes]):
                    if copies == 0 or total == 0:
                        continue
                    rank, freq, above, recalls = profiles[i]
                    auc = np.average((below[rank] + negatives[rank] / 2) / total, weights=freq)
                    ap = np.average(copies * above / (copies * above + total - below[rank]), weights=freq)
                    included.append([auc, ap, *recalls])
                    multiplicities.append(copies)
                if included:
                    kept.append(np.average(included, axis=0, weights=multiplicities))
            bounds = np.percentile(kept, [2.5, 97.5], axis=0).tolist() if kept else ([None] * 4, [None] * 4)
            return len(kept), bounds

        valid, (low, high) = intervals(np.flatnonzero(np.asarray(supports) >= FAMILY_MACRO_MIN_POSITIVES))
        entry = {"macro": macro, "macro_ci": [low, high], "macro_valid": valid,
                 "contributing": len(eligible), "families": len(family_groups)}
        if model == 2:
            entry["per_family"] = []
            for i, (group, support, metrics) in enumerate(per_family):
                f_valid, (f_low, f_high) = intervals([i])
                entry["per_family"].append({"group_id": group, "support": support, "metrics": metrics,
                                            "ci": [f_low, f_high], "valid": f_valid})
        results.append(entry)
    return results


def profile_overlap(x, v, val):
    """Validation rows whose exact v2.1 vector appears in that protocol's train (P:97, P:99, 'all' rows)."""
    seen = set(map(bytes, x))
    overlap = np.array([bytes(row) in seen for row in v])
    y = val.label.to_numpy()
    return {label: (int(overlap[y == label].sum()), int((y == label).sum())) for label in (1, 0)}


# --------------------------------------------------------------------------------------------------
# The registered numbers, parsed from the tracked pre-registration
# --------------------------------------------------------------------------------------------------

_INTERVAL = r"(\d*\.\d{3}) \[(\d*\.\d{3}), (\d*\.\d{3})\]"


def registered_tables(text=None):
    text = splits.PREREG.read_text() if text is None else text
    pooled = {}
    for protocol, prior, baseline, *values in re.findall(
            r"^\| (A|B) \| (\d+\.\d{2})% \| (Prior|Count|Recipe) \| " + _INTERVAL + r" \| " + _INTERVAL + r" \|$",
            text, re.MULTILINE):
        pooled[(protocol, baseline)] = {"prior": prior, "values": values}
    macro = {}
    for baseline, *values in re.findall(
            r"^\| (Prior|Count|Recipe) \| " + r" \| ".join([_INTERVAL] * 4) + r" \|$", text, re.MULTILINE):
        macro[baseline] = values
    family = {}
    for group, support, *values in re.findall(
            r"^\| validation \| (\d+) \| (\d+) \| " + _INTERVAL + r" \| " + _INTERVAL
            + r" \| (\d\.\d{3}) \| (\d\.\d{3}) \| (\d+) \|$", text, re.MULTILINE):
        family[int(group)] = {"support": support, "values": values}
    overlap = {}
    for protocol, m_hit, m_total, b_hit, b_total in re.findall(
            r"^\| (A|B), all \| ([\d,]+) / ([\d,]+) \([\d.]+%\) \| ([\d,]+) / ([\d,]+) \([\d.]+%\) \|$",
            text, re.MULTILINE):
        overlap[protocol] = {1: (int(m_hit.replace(",", "")), int(m_total.replace(",", ""))),
                             0: (int(b_hit.replace(",", "")), int(b_total.replace(",", "")))}
    if len(pooled) != 6 or len(macro) != 3 or len(family) != 19 or len(overlap) != 2:
        raise HarnessError("Could not parse the registered validation tables")
    return {"pooled": pooled, "macro": macro, "family": family, "overlap": overlap}


def registered_counts(text=None):
    """Retained row counts of the train and validation sides (P:45-46 for A, P:60-61 for B)."""
    text = splits.PREREG.read_text() if text is None else text
    number = lambda value: int(value.replace(",", ""))
    a = {side.lower(): (number(malware), number(benign)) for side, malware, benign in re.findall(
        r"^\| (Train|Validation) \| \d+ \| \d+ \| [\d,]+ \| [\d,]+ \| [\d,]+ \| ([\d,]+) \| [\d,]+ \| ([\d,]+) \|$",
        text, re.MULTILINE)}
    b = {side.lower(): (number(packages), number(malware), number(benign)) for side, packages, malware, benign
         in re.findall(r"^\| (Train|Validation) \| [^|]+ \| ([\d,]+) \| ([\d,]+) \| ([\d,]+) \| \d+ \| [\d.]+% \|$",
                       text, re.MULTILINE)}
    if set(a) != {"train", "validation"} or set(b) != {"train", "validation"}:
        raise HarnessError("Could not parse the registered row counts")
    return {"A": a, "B": b}


def _f3(value):
    return "undefined" if value is None else format(float(value), ".3f")


def compare(observed, registered):
    """Every registered number against the observed value at three decimals. Returns table rows."""
    rows = []

    def number(metric, expected, value):
        rows.append({"metric": metric, "expected": _f3(expected), "observed": _f3(value)})

    def text(metric, expected, value):
        rows.append({"metric": metric, "expected": expected, "observed": value})

    names = ("Prior", "Count", "Recipe")
    for protocol in ("A", "B"):
        result = observed[protocol]
        text(f"{protocol} validation malware prior", registered["pooled"][(protocol, "Prior")]["prior"] + "%",
             format(100 * result["val_prior"], ".2f") + "%")
        for i, name in enumerate(names):
            got = result["pooled"][i]
            want = list(registered["pooled"][(protocol, name)]["values"])
            for label, value in zip(("ROC AUC", "ROC AUC low", "ROC AUC high",
                                     "PR AUC", "PR AUC low", "PR AUC high"),
                                    (got["roc"], *got["roc_ci"], got["ap"], *got["ap_ci"])):
                number(f"{protocol} {name} {label}", want.pop(0), value)
            text(f"{protocol} {name} valid draws", "2000", str(got["valid"]))
        for label, name in ((1, "malware"), (0, "benign")):
            hit, total = registered["overlap"][protocol][label]
            got = result["overlap"][label]
            text(f"{protocol} {name} with exact training profile", f"{hit} / {total}", f"{got[0]} / {got[1]}")
    family = observed["A"]["family"]
    for i, name in enumerate(names):
        got = family[i]
        want = list(registered["macro"][name])
        for j, metric in enumerate(("macro ROC AUC", "macro AP", "macro recall 1% FPR", "macro recall 5% FPR")):
            number(f"A {name} {metric}", want.pop(0), got["macro"][j])
            number(f"A {name} {metric} low", want.pop(0), got["macro_ci"][0][j])
            number(f"A {name} {metric} high", want.pop(0), got["macro_ci"][1][j])
        text(f"A {name} macro valid draws", "2000", str(got["macro_valid"]))
        text(f"A {name} macro contributing families", "18 of 19", f"{got['contributing']} of {got['families']}")
    per_family = {entry["group_id"]: entry for entry in family[2]["per_family"]}
    text("A Recipe per-family rows", str(len(registered["family"])), str(len(per_family)))
    for group, want in registered["family"].items():
        got = per_family.get(group)
        if got is None:
            text(f"A Recipe family {group} present", "yes", "no")
            continue
        values = list(want["values"])
        text(f"A Recipe family {group} support", want["support"], str(got["support"]))
        for j, metric in enumerate(("ROC AUC", "AP")):
            number(f"A Recipe family {group} {metric}", values.pop(0), got["metrics"][j])
            number(f"A Recipe family {group} {metric} low", values.pop(0), got["ci"][0][j])
            number(f"A Recipe family {group} {metric} high", values.pop(0), got["ci"][1][j])
        number(f"A Recipe family {group} recall 1% FPR", values.pop(0), got["metrics"][2])
        number(f"A Recipe family {group} recall 5% FPR", values.pop(0), got["metrics"][3])
        text(f"A Recipe family {group} valid draws", values.pop(0), str(got["valid"]))
    for row in rows:
        row["match"] = row["expected"] == row["observed"]
    return rows


# --------------------------------------------------------------------------------------------------
# Aggregate checks: X8 and the permission totals above 4,096 (design sections 11 and 12.3)
# --------------------------------------------------------------------------------------------------

def x8_counts(headers, train_bits):
    six = list(recipe.VERIFIED_NAMES)
    present = {member: [name in header for name in six] for member, header in headers.items()}
    index = [recipe.NAMES.index(name) for name in six]
    counts = {protocol: dict(zip(six, map(int, bits[:, index].sum(axis=0))))
              for protocol, bits in train_bits.items()}
    never = sorted({name for protocol in counts for name, n in counts[protocol].items() if n == 0})
    return {"columns": six, "present_in_both_headers": all(all(v) for v in present.values()),
            "set_counts": counts, "never_set": never}


def flood_counts(sides):
    out = {}
    for side_name, frame in sides.items():
        for column in ("nr_permissions", "total_perm"):
            values = pd.to_numeric(frame[column], errors="coerce")
            for label, name in ((1, "malware"), (0, "benign")):
                part = values[frame.label.eq(label)]
                out[(side_name, column, name)] = {"rows": int(len(part)), "above_4096": int(part.gt(FLOOD).sum()),
                                                  "not_numeric": int(part.isna().sum()),
                                                  "max": None if part.dropna().empty else float(part.max())}
    return out


# --------------------------------------------------------------------------------------------------
# Lv5a-3: registered rules (amendment 1, "Tuning, designation and thresholds")
#
# Everything below is a pure function of the arrays it is given. Trial selection takes training-side
# cross-validation results only (OD3); the threshold, designation and calibration rules take validation
# scores only and never feed back into selection. Every rule fails closed with StopForOwner where the
# amendment says the owner decides.
# --------------------------------------------------------------------------------------------------

AMENDMENT_NAME = "docs/plans/apk_benchmark_prereg_v1_amendment_1.md"
# The committed amendment (8d14678) and the frozen pre-registration (PL:252). OD6: refuse any other bytes.
AMENDMENT_SHA256 = "74a6b92fbf12865e879634ee25a0d8f01540c1199f763c13270c1efa10f0f92a"
PREREG_SHA256 = "265b3a37d4bfd8025aeb6e41b665c376b2e847b4b272537905af6b6e2c1e1556"
# Amendment, "Bundle and freeze record": refuse a pin mismatch.
AMENDMENT_PINS = {"numpy": "2.5.3", "scikit-learn": "1.9.1", "lightgbm": "4.7.0", "threadpoolctl": "3.7.0"}
# Amendment, "Declared limitations": 191 packages cross A folds, covering 2,133 rows.
A_CROSS_FOLD = (191, 2133)
MODEL_TYPES = ("lr", "hgb", "lightgbm")
LR_L1_RATIO = {"l1": 1.0, "l2": 0.0}          # Lv5a-2 review carry-forward, recorded in the amendment
CEILINGS = {"1%": (1, 100), "5%": (5, 100)}    # P:70 FPR ceilings as exact fractions
CV_METRIC = {"A": "average_precision", "B": "roc_auc"}


class StopForOwner(HarnessError):
    """A registered rule cannot decide, or a build check failed. Nothing is written; the owner decides."""


def amendment_path():
    return splits.ROOT / AMENDMENT_NAME


def verify_amendment(raw=None):
    """OD6: the committed amendment, by SHA-256, and the pre-registration digest it names."""
    raw = amendment_path().read_bytes() if raw is None else raw
    if sha256(raw) != AMENDMENT_SHA256:
        raise HarnessError("The amendment's SHA-256 differs from the committed amendment 1 (OD6)")
    text = raw.decode("utf-8")
    named = re.findall(r"Its SHA-256 is `([0-9a-f]{64})`", text)
    if named != [PREREG_SHA256] or sha256(splits.PREREG.read_bytes()) != PREREG_SHA256:
        raise HarnessError("The pre-registration digest differs from the one the amendment names")
    return text


def amendment_file_digests(text):
    """The fold and trial-list digests of the amendment's 'Frozen inputs' table."""
    found = dict(re.findall(r"^\| `models/apk/lv5/([A-Za-z0-9_]+\.(?:csv|json))` \| `([0-9a-f]{64})` \| [\d,]+ \|$",
                            text, re.MULTILINE))
    if set(found) != {"folds_A.csv", "folds_B.csv", "trials_lv5.json"}:
        raise HarnessError("Could not parse the amendment's fold and trial digests")
    return found


def check_amendment_pins(get_version=None):
    """Installed versions and requirements.txt must both equal the amendment's pin list."""
    get_version = installed_version if get_version is None else get_version
    pins = requirement_pins()
    wrong = [f"{name}: installed {get_version(name)}, requirements.txt {pins.get(name)}, amendment {pin}"
             for name, pin in AMENDMENT_PINS.items() if get_version(name) != pin or pins.get(name) != pin]
    if wrong:
        raise HarnessError("Library pin mismatch: " + "; ".join(wrong))
    return dict(AMENDMENT_PINS)


def load_trials(raw, expected_sha256):
    """The digest-verified trial list (D10). The fixed settings must equal the registered ones."""
    if sha256(raw) != expected_sha256:
        raise HarnessError("trials_lv5.json SHA-256 differs from the amendment (D10)")
    trials = json.loads(raw)
    fixed = {"lr": LR_FIXED, "hgb": HGB_FIXED, "lightgbm": LGBM_FIXED}
    if trials.get("fixed") != fixed or any(len(trials["trials"][m]) != TRIALS for m in MODEL_TYPES):
        raise HarnessError("The trial list's fixed settings or trial counts differ from the registered ones")
    return trials


def load_folds(raw, expected_sha256, train, protocol):
    """A digest-verified fold file (D10), aligned row for row with the training side it describes."""
    if sha256(raw) != expected_sha256:
        raise HarnessError(f"folds_{protocol}.csv SHA-256 differs from the amendment (D10)")
    folds = pd.read_csv(io.BytesIO(raw))
    keys = ["file", "row_index", "group_id"]
    if len(folds) != len(train) or not folds[keys].reset_index(drop=True).equals(
            train[keys].reset_index(drop=True)):
        raise HarnessError(f"folds_{protocol}.csv does not list the {protocol} training rows in order")
    return folds


# Estimators -------------------------------------------------------------------------------------------

def make_estimator(model_type, trial, fixed):
    """One registered trial with its protocol-independent fixed settings (OD4, OD5)."""
    params = {key: value for key, value in trial.items() if key != "trial"}
    if model_type == "lr":
        from sklearn.linear_model import LogisticRegression

        penalty = params.pop("penalty")
        return LogisticRegression(**fixed, **params, l1_ratio=LR_L1_RATIO[penalty])
    if model_type == "hgb":
        from sklearn.ensemble import HistGradientBoostingClassifier

        if fixed.get("early_stopping") is not False:
            raise HarnessError("HGB early stopping must be off in every fit (OD4)")
        return HistGradientBoostingClassifier(**fixed, **params)
    if model_type == "lightgbm":
        from lightgbm import LGBMClassifier

        return LGBMClassifier(**fixed, **params)
    raise HarnessError(f"Unknown model type {model_type!r}")


def as_matrix(x):
    return np.ascontiguousarray(x, dtype=np.float64)


def fit_estimator(model_type, estimator, x, y):
    """Unit row weights, balanced classes (in the estimator), one thread, float64 input."""
    from threadpoolctl import threadpool_limits

    x = as_matrix(x)
    y = np.asarray(y, dtype=int)
    with threadpool_limits(limits=1):
        if model_type == "lightgbm":
            estimator.fit(x, y, feature_name=list(recipe.NAMES))
        else:
            estimator.fit(x, y)
    return estimator


def raw_margin(model_type, estimator, x):
    """The library's raw log-odds margin for class 1: the score the app's loader computes (10.2)."""
    from threadpoolctl import threadpool_limits

    x = as_matrix(x)
    if model_type == "lightgbm":
        return estimator.booster_.predict(x, raw_score=True, num_threads=1)
    with threadpool_limits(limits=1):
        return estimator.decision_function(x)


def app_margin(model_type, estimator, x):
    """Validation raw margins scored the way the app scores one APK: the single source for the thresholds,
    designation, calibration inputs and the parity expectation (10.4). Cross-validation keeps raw_margin.

    For a logistic regression, decision_function over a whole matrix is one BLAS matrix-vector product. Its
    last bit depends on the memory layout (C or F order), the batch size and the row's position, so the app,
    which scores one row per call, cannot reproduce it, and two identical vectors can get different scores.
    Each row is therefore scored on its own, as a fresh 1 x n float64 matrix built from the row's values,
    which is what the Lv5a-1 loader's PermissionModel.score does. For 166-column models the call is the
    loader's own PermissionModel.raw_scores; for the one-column count baseline, which the loader does not
    take, the same three steps. That score depends on the vector alone. Tree models score every row
    independently in any batch, so HGB and LightGBM keep raw_margin unchanged.
    """
    if model_type != "lr":
        return raw_margin(model_type, estimator, x)
    from threadpoolctl import threadpool_limits

    from shield.apps import permission_model as pm

    x = np.asarray(x)
    scores = np.empty(len(x), dtype=np.float64)
    if x.ndim == 2 and x.shape[1] == pm.FEATURE_COUNT:
        route = pm.PermissionModel(estimator, recipe, "lr", 0.0).raw_scores   # threshold unused by raw_scores
        for i, row in enumerate(x):
            score = route([row.tolist()])
            if score is None:
                raise HarnessError("The Lv5a-1 loader's scoring route returned no score for a validation row")
            scores[i] = score[0]
        return scores
    for i, row in enumerate(x):
        with threadpool_limits(limits=1):
            scores[i] = estimator.decision_function(np.asarray([row.tolist()], dtype=np.float64))[0]
    return scores


def check_lr_penalty_mapping(trials, fixed):
    """Startup self-check: per LR trial, one tiny fit through l1_ratio equals the old penalty path."""
    import warnings
    from sklearn.linear_model import LogisticRegression

    rng = np.random.default_rng(TRIAL_SEED)
    x = rng.integers(0, 2, size=(96, 12)).astype(np.float64)
    y = (x[:, :4].sum(axis=1) >= 2).astype(int)
    checked = []
    for trial in trials:
        new = fit_estimator("lr", make_estimator("lr", trial, fixed), x, y)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            old = LogisticRegression(**fixed, C=trial["C"], penalty=trial["penalty"]).fit(x, y)
        if not (np.array_equal(new.coef_, old.coef_) and np.array_equal(new.intercept_, old.intercept_)):
            raise StopForOwner(f"LR trial {trial['trial']}: l1_ratio mapping differs from penalty={trial['penalty']!r}")
        checked.append(trial["trial"])
    return checked


# Cross-validation inside the training side (OD3) ------------------------------------------------------

def cv_plan(protocol, folds, train):
    """Row indices (train, test, sensitivity test) per fold. Validation is not an input."""
    plan = []
    if protocol == "A":
        fold = folds.fold.to_numpy()
        spread = folds.assign(Package=train.Package.to_numpy()).groupby("Package").fold.transform("nunique")
        crossing = spread.to_numpy() > 1
        for k in range(1, FOLD_COUNT + 1):
            test = fold == k
            plan.append({"fold": k, "train": np.flatnonzero(~test), "test": np.flatnonzero(test),
                         "sensitivity": np.flatnonzero(test & ~crossing)})
        packages = int(train.Package[crossing].nunique())
        return plan, {"cross_fold_packages": packages, "cross_fold_rows": int(crossing.sum())}
    for k in range(1, FOLD_COUNT + 1):
        train_rows, test_rows = b_fold_rows(folds, k)
        plan.append({"fold": k, "train": np.flatnonzero(train_rows.to_numpy()),
                     "test": np.flatnonzero(test_rows.to_numpy()), "sensitivity": None})
    return plan, {"excluded_rows": int(folds.in_cv.eq(0).sum())}


def fold_metric(protocol, y, scores):
    from sklearn.metrics import average_precision_score, roc_auc_score

    if len(np.unique(y)) != 2:
        raise StopForOwner(f"A held-out {protocol} fold holds one class; its {CV_METRIC[protocol]} is undefined")
    return float(average_precision_score(y, scores) if protocol == "A" else roc_auc_score(y, scores))


def trial_result(trial, values, sensitivity=None):
    out = {"trial": trial, "folds": list(values), "mean": float(np.mean(values))}
    if sensitivity is not None:
        out["folds_sensitivity"] = list(sensitivity)
        out["mean_sensitivity"] = float(np.mean(sensitivity))
    return out


def select_best(results, key="mean"):
    """OD3: highest mean cross-validation metric; an exact tie goes to the lower trial number."""
    best = None
    for result in sorted(results, key=lambda r: r["trial"]):
        if best is None or result[key] > best[key]:
            best = result
    return best["trial"]


def ranks(results, key):
    """Rank 1 = best, by the selection rule (ties to the lower trial number)."""
    ordered = sorted(results, key=lambda r: (-r[key], r["trial"]))
    return {r["trial"]: i + 1 for i, r in enumerate(ordered)}


def sensitivity_readout(results):
    """Amendment: each trial's A mean as registered and without the cross-fold-package rows."""
    registered, without = ranks(results, "mean"), ranks(results, "mean_sensitivity")
    return {"rows": [{"trial": r["trial"], "mean": r["mean"], "mean_sensitivity": r["mean_sensitivity"],
                      "rank": registered[r["trial"]], "rank_sensitivity": without[r["trial"]],
                      "rank_change": registered[r["trial"]] - without[r["trial"]]} for r in results],
            "selected": select_best(results), "selected_sensitivity": select_best(results, "mean_sensitivity")}


# Thresholds on a validation side (OD8, P:70) -----------------------------------------------------------

def _curve(y, scores, weights=None):
    """Distinct thresholds (descending) with the weighted TP and FP counts of flag = score >= threshold."""
    y = np.asarray(y, dtype=int)
    scores = np.asarray(scores, dtype=np.float64)
    weights = np.ones(len(y), dtype=np.int64) if weights is None else np.asarray(weights, dtype=np.int64)
    order = np.argsort(-scores, kind="mergesort")
    s, yy, w = scores[order], y[order], weights[order]
    last = np.r_[np.flatnonzero(s[1:] != s[:-1]), len(s) - 1]
    tp = np.cumsum(w * yy)[last]
    fp = np.cumsum(w * (1 - yy))[last]
    return s[last], tp, fp, int((w * y[order]).sum()), int((w * (1 - yy)).sum())


def _rates(tp, fp, positives, negatives):
    fn = positives - tp
    return {"tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(negatives - fp),
            "precision": float(tp / (tp + fp)) if tp + fp else None,
            "recall": float(tp / positives) if positives else None,
            "fpr": float(fp / negatives) if negatives else None,
            "f1": float(Fraction(2 * tp, 2 * tp + fp + fn)) if 2 * tp + fp + fn else None}


def best_f1_cutoff(y, scores):
    """OD8: over distinct raw scores, flag raw >= cutoff; highest exact F1, equal F1 -> higher cutoff."""
    thresholds, tp, fp, positives, negatives = _curve(y, scores)
    best = None
    for threshold, t, f in zip(thresholds, tp, fp):          # descending: the first maximum is the highest cutoff
        f1 = Fraction(2 * int(t), 2 * int(t) + int(f) + positives - int(t))
        if best is None or f1 > best[1]:
            best = (float(threshold), f1, int(t), int(f))
    threshold, f1, t, f = best
    return {"threshold": threshold, "f1_exact": f"{f1.numerator}/{f1.denominator}", "f1_fraction": f1,
            **_rates(t, f, positives, negatives)}


def check_cutoff_not_minimum(name, y, scores, cutoff):
    """Owner decision (24 Nov): a best-F1 cutoff at the minimum validation score, or constant scores, stops."""
    scores = np.asarray(scores, dtype=np.float64)
    low, high = float(scores.min()), float(scores.max())
    if low == high or cutoff["threshold"] == low:
        raise StopForOwner(
            f"{name}: best-F1 cutoff {cutoff['threshold']!r} equals the minimum A-validation raw score "
            f"(min {low!r}, max {high!r}, {len(np.unique(scores))} distinct values, F1 {cutoff['f1_exact']}); "
            "no alternative cutoff is chosen. The owner decides in a new amendment version.")
    return {"validation_raw_min": low, "validation_raw_max": high}


def operating_point(y, scores, ceiling):
    """P:70: greatest recall with FPR <= ceiling; ties -> lower FPR, then higher threshold; all-negative included."""
    numerator, denominator = CEILINGS[ceiling]
    thresholds, tp, fp, positives, negatives = _curve(y, scores)
    best = (0, 0, math.inf)                                  # the all-negative point: recall 0, FPR 0
    for threshold, t, f in zip(thresholds, tp, fp):
        if int(f) * denominator > numerator * negatives:      # exact: FPR > ceiling
            continue
        candidate = (int(t), int(f), float(threshold))
        if (candidate[0] > best[0] or (candidate[0] == best[0] and (candidate[1] < best[1] or (
                candidate[1] == best[1] and candidate[2] > best[2])))):
            best = candidate
    t, f, threshold = best
    return {"ceiling": ceiling, "threshold": None if threshold == math.inf else threshold,
            "all_negative": threshold == math.inf, **_rates(t, f, positives, negatives)}


def designate(candidates):
    """OD2: highest exact A-validation F1; exact tie -> higher pooled AP -> higher ROC AUC -> stop.

    candidates: name -> {"f1_fraction": Fraction, "ap": float, "roc": float}. Equality is exact throughout.
    """
    names = sorted(candidates)
    tied, decided_by = names, None
    for field, label in (("f1_fraction", "f1"), ("ap", "ap"), ("roc", "roc")):
        top = max(candidates[name][field] for name in tied)
        tied = [name for name in tied if candidates[name][field] == top]
        if len(tied) == 1:
            decided_by = label
            break
    if len(tied) > 1:
        raise StopForOwner("OD2 exact tie after F1, pooled A validation AP and ROC AUC between "
                           + ", ".join(tied) + "; the owner decides (no fixed model order)")
    winner = tied[0]
    best = candidates[winner]
    margins = {name: {"f1_margin": float(best["f1_fraction"] - candidates[name]["f1_fraction"]),
                      "f1_margin_exact": str(best["f1_fraction"] - candidates[name]["f1_fraction"]),
                      "ap_margin": best["ap"] - candidates[name]["ap"],
                      "roc_margin": best["roc"] - candidates[name]["roc"]}
               for name in names if name != winner}
    return {"designated": winner, "decided_by": decided_by, "margins": margins}


# Calibration (OD7), reporting only ----------------------------------------------------------------------

def platt_fit(scores, y):
    """Two-parameter logistic fit on the raw score, unit weights, no penalty. Never used in a verdict."""
    from sklearn.linear_model import LogisticRegression

    model = LogisticRegression(C=np.inf, solver="lbfgs", max_iter=10000)
    model.fit(np.asarray(scores, dtype=np.float64).reshape(-1, 1), np.asarray(y, dtype=int))
    return {"a": float(model.coef_[0, 0]), "b": float(model.intercept_[0])}


def platt_apply(params, scores):
    return 1.0 / (1.0 + np.exp(-(params["a"] * np.asarray(scores, dtype=np.float64) + params["b"])))


def reliability(probabilities, y, bins=10):
    order = np.argsort(probabilities, kind="mergesort")
    table, ece = [], 0.0
    for part in np.array_split(order, bins):
        if len(part) == 0:
            continue
        mean_p, mean_y = float(probabilities[part].mean()), float(np.asarray(y)[part].mean())
        ece += len(part) / len(order) * abs(mean_p - mean_y)
        table.append({"rows": int(len(part)), "mean_predicted": mean_p, "observed": mean_y})
    return float(ece), table


def cross_fitted_calibration(scores, y, groups, seed=splits.SEED):
    """OD7 / 7.4: 2-fold group cross-fitting for validation ECE (fit on one half, measure on the other)."""
    scores, y, groups = np.asarray(scores, dtype=np.float64), np.asarray(y, dtype=int), np.asarray(groups)
    units = np.unique(groups)
    half = np.isin(groups, units[np.random.default_rng(seed).permutation(len(units))[: len(units) // 2]])
    out = np.empty(len(y))
    for part in (half, ~half):
        if len(np.unique(y[~part])) != 2:
            raise StopForOwner("A calibration half holds one class")
        out[part] = platt_apply(platt_fit(scores[~part], y[~part]), scores[part])
    ece, table = reliability(out, y)
    return {"ece_cross_fitted": ece, "brier_cross_fitted": float(np.mean((out - y) ** 2)),
            "reliability_cross_fitted": table, "halves_units": [int(np.unique(groups[half]).size),
                                                                int(np.unique(groups[~half]).size)]}
