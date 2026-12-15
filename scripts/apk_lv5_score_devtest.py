"""Lv5a-4: the one-shot dev-test scorer, its ledger and the dev-test half of the report.

Spec: docs/plans/apk_lv5a_design.md (OD2, OD15, OD16, OD17, sections 6.7, 6.8, 10.5, 10.6, 12.1 S1-S5, the
Lv5a-4 row) and docs/plans/apk_benchmark_prereg_v1_amendment_1.md. Dev-test is the one untouched exam: each
locked model is scored once on its own dev-test, its predictions are cached, one ledger line is appended and
the comparisons are computed from the cache.

Order of work (a refusal at any step writes nothing further):
 K2  refuse while SHIELD_APK_FINAL_HOLDOUT is set to any value;
 S2  a ledger line already exists -> refuse unless --again "reason" (a new line then names the first run);
 S1  reports/apk_lv5_freeze.md is committed at HEAD, the tracked tree is clean, and the freeze record lists the
     SHA-256 of every bundle that is scored (model and meta file); a swapped bundle is refused;
 --  real workers load and probe all ten models with one native thread before the ledger lock;
 --  under the lock repeat S2, reserve the ledger line (status `reserved`), then score, then write the cache, then complete the line
     (S4: a line that stays `reserved` makes the report refuse the cache);
 S5  the report recomputes the cache digest and refuses to compute if it differs from the ledger;
 S3  A bundles are scored on dev_test only and B bundles on time_dev_test only; final_holdout is never
     requested (K3). LR-family bundles are scored one row per call (apk_models.app_margin, the app's route).

The acceptance rule (OD15) is applied on pooled A dev-test and the acceptance record is written only on a
pass, only for the designated A bundle. Nothing is copied to models/apk/permission_model_v2.* (that belongs to
Lv5b).

Owner workflow: run --preflight-only, then --real on this Mac. Both launch fresh, single-threaded native
workers. A completed cache can be published again with --publish-only. Exact commands are in the run log.
Synthetic (tests and timing; builds its own bundles, repo and report in --out, never touches real data):
  PYTHONPATH=src .venv/bin/python scripts/apk_lv5_score_devtest.py --synthetic --out /tmp/lv5a4-synthetic

Exit codes: 0 scored (the acceptance verdict is printed and recorded), 1 refused (S1-S5, K2, K3 or a failed
check), 2 argument errors.
"""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from fractions import Fraction
import fcntl
import io
import hashlib
from importlib.metadata import version as installed_version
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd

import apk_lv5_train as trainer
import apk_models as models
import apk_splits as splits
from shield.apps import features_v2 as recipe
from shield.apps import permission_model as pm

ROOT = splits.ROOT
FREEZE_PATH = "reports/apk_lv5_freeze.md"
LEDGER_PATH = "reports/apk_devtest_ledger.md"
REPORT_PATH = "reports/apk_models_v2.md"
CACHE_PATH = "data/reference/apk_benchmark/cache_lv5"      # git-ignored (OD17)
BUNDLES_PATH = "models/apk/lv5"
DEVTEST_SPLIT = {"A": "dev_test", "B": "time_dev_test"}      # S3, K3, H2: the only allowed pairings
STEMS = tuple(f"{p}_{n}" for p in "AB" for n in trainer.LOCKED)
RULES = ("best_f1", "1%", "5%")
VALIDATION_TITLE = "# APK permission models v2: validation half (Lv5a-3)"
HALF_MARKER = "<!-- lv5a4-devtest-half: written by scripts/apk_lv5_score_devtest.py; the validation half above is never edited -->"
FIRST_REASON = "first dev-test scoring of the locked Lv5a-3 bundles (Lv5a-4)"
COLUMNS = ("id", "status", "kind", "of", "utc", "commit", "scorer_sha256", "freeze_sha256", "recipe_sha256", "dev_test_sha256",
           "time_dev_test_sha256", "bundles", "thresholds", "cache", "cache_sha256", "reason", "publication")


class ScorerRefusal(models.HarnessError):
    """The scorer refuses to run or to report (K2, K3, S1-S5)."""


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


SCORER_SHA256 = sha(Path(__file__).read_bytes())


def verify_scorer(expected):
    if expected != SCORER_SHA256 or sha(Path(__file__).read_bytes()) != expected:
        raise ScorerRefusal("Scorer SHA-256 differs from the scoring revision. Restore the recorded scorer.")


def reporting_helpers():
    return {m.__name__: sha(Path(m.__file__).read_bytes()) for m in (models, trainer, splits)}


# --------------------------------------------------------------------------------------------------
# S3 / K3: which split a bundle may be scored on
# --------------------------------------------------------------------------------------------------

def check_pairing(protocol, split):
    """An A bundle scores on dev_test only, a B bundle on time_dev_test only, nothing on final_holdout."""
    if split == "final_holdout":
        raise ScorerRefusal("The scorer never scores or reads final_holdout (K1, K3); Lv7b owns it")
    if DEVTEST_SPLIT.get(protocol) != split:
        raise ScorerRefusal(f"A {protocol} bundle is never scored on {split!r}; its own dev-test is "
                            f"{DEVTEST_SPLIT.get(protocol)!r} (S3, H2, K3)")


# --------------------------------------------------------------------------------------------------
# S1: the committed freeze record and the bundles it lists
# --------------------------------------------------------------------------------------------------

def _git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)


def repo_state(repo):
    head = _git(repo, "rev-parse", "HEAD")
    status = _git(repo, "status", "--porcelain", "--untracked-files=no")
    if head.returncode or status.returncode:
        raise ScorerRefusal("S1: the scorer must run inside a git checkout with a commit")
    show = subprocess.run(["git", "show", f"{head.stdout.strip()}:{FREEZE_PATH}"], cwd=repo, capture_output=True)
    return {"commit": head.stdout.strip(), "dirty": status.stdout.strip(),
            "freeze": show.stdout.decode("utf-8") if show.returncode == 0 else None}


def committed_bytes(repo, commit, name):
    if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", commit):
        raise ScorerRefusal("Invalid scoring commit in the ledger")
    blob = subprocess.run(["git", "show", f"{commit}:{name}"], cwd=repo, capture_output=True)
    if blob.returncode:
        raise ScorerRefusal(f"{name} is missing from scoring commit {commit}")
    return blob.stdout


_BUNDLE_ROW = re.compile(r"^\| ([AB]_[a-z_]+) \| `([0-9a-f]{64})` \| `([0-9a-f]{64})` \| (\d+) \| (True|False) \| "
                         r"(True|False) \|", re.MULTILINE)


def parse_freeze(text, *, real):
    """The bundle rows, the designation, the best-F1 thresholds and the provenance block of a freeze record."""
    synthetic = "SYNTHETIC RUN: not a freeze record" in text
    if real and synthetic:
        raise ScorerRefusal("S1: the committed freeze record is marked SYNTHETIC; a real run needs the real one")
    if not real and not synthetic:
        raise ScorerRefusal("S1: a synthetic run never accepts a real freeze record")
    rows = _BUNDLE_ROW.findall(text)
    bundles = {stem: {"model_sha256": model, "meta_sha256": meta, "bytes": int(size),
                      "app_eligible": app == "True", "final_holdout_eligible": hold == "True"}
               for stem, model, meta, size, app, hold in rows}
    if len(bundles) != len(rows) or set(bundles) != set(STEMS):
        raise ScorerRefusal("S1: the freeze record does not list exactly the ten locked bundles "
                            f"({len(bundles)} found, duplicates: {len(rows) - len(bundles)})")
    designated = re.findall(r"^Designated A candidate: \*\*(\w+)\*\*", text, re.MULTILINE)
    if len(designated) != 1 or designated[0] not in models.MODEL_TYPES:
        raise ScorerRefusal("S1: the freeze record does not name exactly one designated A candidate")
    section = text.split("Best-F1 A-validation thresholds", 1)[-1].split("\n## ", 1)[0]
    thresholds = {name: float(value) for name, value in re.findall(
        r"^\| (lr|hgb|lightgbm|baseline_count|baseline_recipe) \| (-?[0-9.eE+-]+) \|", section, re.MULTILINE)}
    if set(thresholds) != set(trainer.LOCKED):
        raise ScorerRefusal("S1: the freeze record does not list the five best-F1 A-validation thresholds")
    blocks = re.findall(r"```json\n(.*?)\n```", text, re.DOTALL)
    provenance = json.loads(blocks[-1]) if blocks else {}
    if bool(provenance.get("synthetic")) != synthetic:
        raise ScorerRefusal("S1: the freeze record's provenance disagrees with its synthetic marking")
    if not real:
        provenance.setdefault("membership_sha256", {})
    gaps = []
    for heading in ("Registered family readout (P:72)", "Declared gaps"):
        section = text.partition(f"\n## {heading}\n")[2].partition("\n## ")[0]
        gaps.extend(line[2:] for line in section.splitlines() if line.startswith("- "))
    return {"bundles": bundles, "designated": designated[0], "best_f1": thresholds, "provenance": provenance,
            "validation_gaps": gaps}


def _bounded(path, cap):
    raw = Path(path).read_bytes()
    if len(raw) > cap:
        raise ScorerRefusal(f"S1: {Path(path).name} exceeds its size limit")
    return raw


def load_bundles(freeze, bundle_dir):
    """Each bundle's bytes, checked against the SHA-256 values the committed freeze record lists. Scoring uses
    exactly these bytes (no second read)."""
    out = {}
    for stem in STEMS:
        protocol, name = stem.split("_", 1)
        suffix = ".lgbm.txt" if name == "lightgbm" else ".skops"
        listed = freeze["bundles"][stem]
        try:
            raw = _bounded(Path(bundle_dir) / (stem + suffix), pm.MODEL_CAP)
            meta_raw = _bounded(Path(bundle_dir) / (stem + ".meta.json"), pm.METADATA_CAP * 64)
        except FileNotFoundError as error:
            raise ScorerRefusal(f"S1: bundle file {Path(error.filename).name} is missing") from error
        if sha(raw) != listed["model_sha256"]:
            raise ScorerRefusal(f"S1: {stem + suffix} differs from the SHA-256 the freeze record lists (swapped bundle)")
        if sha(meta_raw) != listed["meta_sha256"]:
            raise ScorerRefusal(f"S1: {stem}.meta.json differs from the SHA-256 the freeze record lists")
        meta = json.loads(meta_raw)
        library = meta.get("library")
        if (meta.get("protocol") != protocol or meta.get("locked_name") != name
                or meta.get("model_sha256") != listed["model_sha256"]
                or meta["recipe"]["hash"] != recipe.RECIPE_HASH or meta["recipe"]["names"] != list(recipe.NAMES)
                or meta.get("app_eligible") is not (protocol == "A" and name == freeze["designated"])
                or meta.get("library_version") != installed_version(library)):
            raise ScorerRefusal(f"S1: {stem} metadata disagrees with the freeze record, the recipe or the installed "
                                f"{library} version (a library change needs a re-score decision, OD13)")
        decision = meta["decision"]
        if protocol == "A" and decision["threshold_raw"] != freeze["best_f1"][name]:
            raise ScorerRefusal(f"S1: {stem} threshold_raw differs from the freeze record's best-F1 threshold")
        points = decision["operating_points"]
        out[stem] = {"stem": stem, "protocol": protocol, "name": name, "suffix": suffix, "raw": raw, "meta": meta,
                     "thresholds": {"best_f1": decision["threshold_raw"] if protocol == "A" else None,
                                    "1%": points["1%"]["threshold"], "5%": points["5%"]["threshold"]},
                     "platt": {"a": meta["calibration"]["a"], "b": meta["calibration"]["b"]}}
    return out


def check_s1(repo, bundle_dir, *, real, report_path):
    """K2 is checked by the caller. Committed freeze record at HEAD, clean tracked tree, exact bundle hashes."""
    models.verify_amendment()
    state = repo_state(repo)
    if state["freeze"] is None:
        raise ScorerRefusal(f"S1: {FREEZE_PATH} is not committed at HEAD")
    if state["dirty"]:
        raise ScorerRefusal("S1: the tracked tree is not clean (commit the freeze record, any earlier ledger line "
                            "and report first):\n" + state["dirty"])
    freeze = parse_freeze(state["freeze"], real=real)
    provenance = freeze["provenance"]
    if real:
        prereg = dict(re.findall(r"^\| `([a-z_]+)\.csv` \| `([0-9a-f]{64})` \|$", splits.PREREG.read_text(), re.MULTILINE))
        listed = provenance.get("membership_sha256", {})
        if (provenance.get("recipe", {}).get("hash") != recipe.RECIPE_HASH
                or provenance.get("prereg_sha256") != models.PREREG_SHA256
                or provenance.get("amendment_sha256") != models.AMENDMENT_SHA256
                or any(listed.get(n) != prereg.get(n) for n in ("dev_test", "time_dev_test"))):
            raise ScorerRefusal("S1: the freeze record's recipe, registration or dev-test digests differ from the code")
    report = Path(report_path)
    if not report.is_file():
        raise ScorerRefusal(f"S1: {report.name} must hold the committed validation half before the dev-test half "
                            "is appended")
    validation_prefix(report.read_bytes(), committed_bytes(repo, state["commit"], REPORT_PATH))
    bundles = load_bundles(freeze, bundle_dir)
    return {"commit": state["commit"], "freeze": freeze, "freeze_sha256": sha(state["freeze"].encode()),
            "bundles": bundles}


# --------------------------------------------------------------------------------------------------
# The ledger (S2, S4): one line per run, reserved first, completed after the cache is written
# --------------------------------------------------------------------------------------------------

LEDGER_HEADER = (
    "# APK dev-test ledger (Lv5a-4)\n\n"
    "One line per dev-test scoring run (P:78, OD17). `scripts/apk_lv5_score_devtest.py` reserves a line "
    "(`reserved`) before it scores and completes the same line (`complete`, with the cache digest) after the "
    "cache is written. A line that stays `reserved` means the cache is incomplete, and the report refuses it. A "
    "second run needs `--again \"reason\"` and gets its own line, which names the first run. The per-row caches "
    "are git-ignored; only their digests are recorded here.\n\n"
    + "| " + " | ".join(COLUMNS) + " |\n" + "|" + "---|" * len(COLUMNS) + "\n")


def _cell(value):
    return re.sub(r"\s*\|\s*", " / ", re.sub(r"\s+", " ", str(value))).strip() or "—"


def _row(entry):
    return "| " + " | ".join(_cell(entry[c]) for c in COLUMNS) + " |"


def read_ledger(path):
    path = Path(path)
    if not path.exists():
        return []
    entries = []
    for line in path.read_text().splitlines():
        if line.startswith("| ") and not line.startswith("| id ") and not line.startswith("|---"):
            cells = line[2:-2].split(" | ")
            if len(cells) != len(COLUMNS):
                raise ScorerRefusal("The ledger holds a malformed line")
            entries.append(dict(zip(COLUMNS, cells)))
    if [e["id"] for e in entries] != [str(i + 1) for i in range(len(entries))]:
        raise ScorerRefusal("The ledger ids are not 1, 2, 3, ... in order")
    return entries


def _atomic_write(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="wb", dir=path.parent, prefix=path.name + ".", delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(content.encode("utf-8") if isinstance(content, str) else content)
            handle.flush()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


@contextmanager
def ledger_lock(ledger_path):
    """Serialize reservation through publication, including cache-only recovery."""
    path = Path(ledger_path).with_suffix(".lock")
    while True:
        with path.open("a+b") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            # A waiter can hold an inode unlinked by the previous owner.
            try:
                current = path.stat()
            except FileNotFoundError:
                continue
            if not os.path.samestat(current, os.fstat(handle.fileno())):
                continue
            try:
                yield
            finally:
                path.unlink()
            return


def check_s2(ledger_path, again):
    """S2: a second run is refused unless --again 'reason'. Any earlier line counts, complete or not."""
    entries = read_ledger(ledger_path)
    if again is not None and not str(again).strip():
        raise ScorerRefusal("S2: --again needs a written reason")
    if entries and again is None:
        raise ScorerRefusal(f"S2: dev-test was already scored (ledger line {entries[-1]['id']}, "
                            f"{entries[-1]['status']}); a rerun needs --again \"reason\" (P:78)")
    if not entries and again is not None:
        raise ScorerRefusal("S2: --again was given but there is no earlier ledger line to repeat")
    return entries


def require_committed_run(repo, ledger_path, report_path, commit):
    paths = [str(Path(p).relative_to(repo)) for p in (ledger_path, report_path)]
    if (_git(repo, "ls-files", "--error-unmatch", "--", *paths).returncode
            or _git(repo, "diff", "--quiet", "HEAD", "--", *paths).returncode
            or any((Path(repo) / p).read_bytes() != committed_bytes(repo, commit, p) for p in paths)):
        raise ScorerRefusal("Commit the prior ledger and report before --again")


def reserve(ledger_path, fields):
    """Append the line first, as `reserved`. Returns the entry."""
    entries = read_ledger(ledger_path)
    entry = {c: "—" for c in COLUMNS}
    entry.update(fields, id=str(len(entries) + 1), status="reserved")
    text = Path(ledger_path).read_text() if Path(ledger_path).exists() else LEDGER_HEADER
    _atomic_write(ledger_path, text + ("" if text.endswith("\n") else "\n") + _row(entry) + "\n")
    return entry


def complete(ledger_path, entry, cache_rel, cache_sha256):
    """Rewrite only this reserved line as `complete`; every other byte of the ledger stays as it was."""
    text = Path(ledger_path).read_text()
    old = _row(entry)
    done = {**entry, "status": "complete", "cache": cache_rel, "cache_sha256": cache_sha256}
    if entry["status"] != "reserved" or text.count(old) != 1:
        raise ScorerRefusal("The reserved ledger line is missing or was changed; the cache stays incomplete")
    _atomic_write(ledger_path, text.replace(old, _row(done), 1))
    return done


def _fmt_threshold(value):
    return "none" if value is None else repr(float(value))


def threshold_cell(bundles):
    return "; ".join(f"{stem}=" + "/".join(_fmt_threshold(b["thresholds"][r]) for r in RULES)
                     for stem, b in bundles.items())


def bundles_cell(bundles):
    return "; ".join(f"{stem}:{b['meta']['model_sha256']}" for stem, b in bundles.items())


# --------------------------------------------------------------------------------------------------
# Data: the real route (the Lv5a-2 guard extended to the two dev-test files) and the synthetic route
# --------------------------------------------------------------------------------------------------

class DevTestGuard(models.FileGuard):
    """The Lv5a-2 file guard, with the two dev-test memberships added. final_holdout.csv is still refused
    except for the time loader's own K1 digest and key check; data/real/ and every other file stay refused."""

    def __init__(self, data_root):
        super().__init__(data_root)
        for split in DEVTEST_SPLIT.values():
            self.allowed[Path(splits.BENCHMARK_DIR) / (split + ".csv")] = "dev-test membership (S1-checked scorer)"


@contextmanager
def devtest_guard(data_root):
    if not models._HOOKED:
        sys.addaudithook(models._audit)
        models._HOOKED = True
    guard = DevTestGuard(data_root)
    models._ACTIVE.append(guard)
    try:
        yield guard
    finally:
        models._ACTIVE.remove(guard)


class RealInputs:
    """Dev-test and training rows through the digest-checked load route (OD16). Only the scorer's own
    pairings are requested."""

    real = True

    def __init__(self, data_root):
        self.data_root = data_root
        self.requested = []
        self.guard = None
        self._sources = None
        self._stack = None

    def __enter__(self):
        self._stack = devtest_guard(self.data_root)
        self.guard = self._stack.__enter__()
        return self

    def __exit__(self, *exc):
        return self._stack.__exit__(*exc)

    @property
    def opened(self):
        return list(self.guard.opened) if self.guard else []

    def _select(self, membership):
        if self._sources is None:
            self._sources = models._sources()
        return models._select(membership, self._sources)

    def devtest(self, split):
        if split not in DEVTEST_SPLIT.values():
            raise ScorerRefusal(f"The scorer reads only {sorted(DEVTEST_SPLIT.values())}, not {split!r}")
        self.requested.append(split)
        return self._select(splits.load_split(split))

    def train(self, protocol):
        name = models.PROTOCOLS[protocol][0]
        self.requested.append(name)
        return self._select(models.load_membership(name))


def synthetic_devtest(rows, seed=7, features=len(recipe.NAMES)):
    """Dev-test sides from the trainer's synthetic generator: the same profiles (seed), fresh rows. A uses the
    two families the trainer never saw; B is a later time window."""
    rng = np.random.default_rng(seed)
    benign_p = rng.uniform(0.02, 0.25, features)

    def profile():
        shift = rng.normal(0, 0.3, features) * (rng.random(features) < 0.25)
        return np.clip(benign_p + shift + 0.05, 0.01, 0.95)

    families = [profile() for _ in range(14)]
    rng = np.random.default_rng(seed + 1000)

    def bits(p, n):
        return (rng.random((n, features)) < p).astype(np.uint8)

    def a_side(n):
        malware = n * 45 // 100
        sizes = np.maximum(20, rng.dirichlet(np.ones(2)) * malware).astype(int)
        parts, frames = [], []
        for group, (family, size) in enumerate(zip((12, 13), sizes)):
            parts.append(bits(families[family], size))
            frames.append(pd.DataFrame({"label": 1, "group_id": group, "Package": [f"dm{family}_{i // 2}" for i in range(size)],
                                        "MalFamily": f"fam{family}"}))
        benign = n - n * 45 // 100
        unit = np.sort(rng.integers(0, benign * 2 // 3, benign))
        parts.append(bits(benign_p, benign))
        frames.append(pd.DataFrame({"label": 0, "group_id": 9000 + unit, "Package": [f"db{u}" for u in unit], "MalFamily": ""}))
        frame = pd.concat(frames, ignore_index=True)
        frame = frame.assign(file=np.where(frame.label.eq(1), "real_malware_v1.csv", "real_legitimate_v1.csv"),
                             row_index=np.arange(len(frame)) + 2 * 10 ** 6, HighestModDate="1/1/2013")
        return frame[["file", "row_index", "group_id", "label", "Package", "MalFamily", "HighestModDate"]], \
            np.asfortranarray(np.vstack(parts))

    def b_side(n, start, days):
        packages = n * 3 // 4
        unit = np.sort(rng.integers(0, packages, n))
        day = np.sort(rng.integers(0, days, packages))[unit]
        drift = np.clip(0.3 + day / days * 0.4, 0, 1)
        label = (rng.random(packages) < drift[np.searchsorted(unit, np.arange(packages)).clip(0, n - 1)]).astype(int)[unit]
        x = np.where(label[:, None] == 1, bits(families[0], n), bits(benign_p, n)).astype(np.uint8)
        x = np.asfortranarray(np.bitwise_xor(x, bits(np.full(features, 0.08), n)))
        dates = (pd.Timestamp(start) + pd.to_timedelta(day, unit="D")).strftime("%-m/%-d/%Y")
        frame = pd.DataFrame({"file": np.where(label == 1, "real_malware_v1.csv", "real_legitimate_v1.csv"),
                              "row_index": np.arange(n) + 3 * 10 ** 6, "group_id": unit + 2 * 10 ** 6, "label": label,
                              "Package": [f"pdt_{u}" for u in unit], "MalFamily": "", "HighestModDate": dates})
        return frame, x

    return {"dev_test": a_side(max(120, rows // 3)), "time_dev_test": b_side(max(160, rows // 2), "2016-03-01", 500)}


class SyntheticInputs:
    """Generated dev-test rows plus the trainer's synthetic training sides (for the novel-profile readout)."""

    real = False

    def __init__(self, rows=600, seed=7):
        self.train_inputs = trainer.SyntheticInputs(rows=rows, trials_per_model=3)
        self.data = synthetic_devtest(rows, seed)
        self.requested = []
        self.opened = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def devtest(self, split):
        if split not in DEVTEST_SPLIT.values():
            raise ScorerRefusal(f"The scorer reads only {sorted(DEVTEST_SPLIT.values())}, not {split!r}")
        self.requested.append(split)
        return self.data[split]

    def train(self, protocol):
        self.requested.append(models.PROTOCOLS[protocol][0])
        return self.train_inputs.load_train(protocol)


# --------------------------------------------------------------------------------------------------
# Scoring: each locked bundle, once, from the verified bytes, in the app's route
# --------------------------------------------------------------------------------------------------

def load_estimator(bundle):
    """The fitted model from the bytes whose SHA-256 the freeze record lists."""
    kind = trainer.model_type_of(bundle["name"])
    if kind == "lightgbm":
        return SimpleNamespace(booster_=pm._load_lightgbm(bundle["raw"], recipe.NAMES))
    if bundle["name"] == "baseline_count":              # one column: the loader cannot take it (10.4)
        from importlib.metadata import version

        if version("skops") != pm._SKOPS_VERSION:
            raise ScorerRefusal("Unsupported installed skops version")
        pm._validate_skops_schema(bundle["raw"], "lr")
        from skops.io import loads
        from sklearn.linear_model import LogisticRegression

        model = loads(bundle["raw"], trusted=[])
        if type(model) is not LogisticRegression or model.n_features_in_ != 1 or list(model.classes_) != [0, 1]:
            raise ScorerRefusal("baseline_count is not a one-column logistic regression")
        return model
    return pm._load_sklearn(bundle["raw"], kind, recipe.NAMES)


def bundle_scores(bundle, estimator, x):
    result = np.asarray(trainer.locked_scores(bundle["name"], estimator, x), dtype=np.float64)
    if result.shape != (len(x),) or not np.isfinite(result).all():
        raise ScorerRefusal(f"{bundle['stem']} returned invalid scores")
    return result


def smoke_bundles(bundles):
    probes = np.vstack([np.zeros(len(recipe.NAMES)), np.ones(len(recipe.NAMES)),
                        np.arange(len(recipe.NAMES)) % 2]).astype(np.uint8)
    loaded = {}
    for stem, bundle in bundles.items():
        loaded[stem] = load_estimator(bundle)
        bundle_scores(bundle, loaded[stem], probes)
    return loaded


def validate_a(bundles, loaded, frame, x, log):
    for stem, bundle in bundles.items():
        if bundle["protocol"] != "A":
            continue
        scores = bundle_scores(bundle, loaded[stem], x)
        counts = exact_rates(frame.label, scores >= bundle["thresholds"]["best_f1"])
        keys = ("tp", "fp", "fn", "tn")
        actual = tuple(counts[k] for k in keys)
        expected = tuple(bundle["meta"]["decision"]["at_threshold"][k] for k in keys)
        if actual != expected:
            raise ScorerRefusal(f"{stem} validation TP/FP/FN/TN {actual} differs from frozen {expected}")
        log(f"{stem} validation TP/FP/FN/TN {actual}")


def validation_side(root):
    with models.guarded(root) as guard:
        guard.holdout = None  # validation has no K1 time-loader exception
        guard.allowed = {k: v for k, v in guard.allowed.items()
                         if v == "source archive" or k.name == "validation.csv"}
        return models._select(models.load_membership("validation"), models._sources())


def profile_stats(train_x, train_y, v):
    """Novel flag per row (exact v2.1 vector never seen in the protocol's training set) and the S5 aggregates."""
    tx = np.ascontiguousarray(train_x, dtype=np.uint8)
    profiles = pd.Series(list(map(bytes, tx)))
    seen = set(profiles)
    novel = np.array([bytes(row) not in seen for row in np.ascontiguousarray(v, dtype=np.uint8)])
    sizes = profiles.value_counts()
    both = pd.DataFrame({"p": profiles, "y": np.asarray(train_y)}).groupby("p").y.nunique().gt(1).sum()
    return novel, {"distinct_train_vectors": int(len(sizes)),
                   "share_of_rows_in_10_largest": float(sizes.iloc[:10].sum() / len(profiles)),
                   "vectors_with_both_labels": int(both)}


def score_all(bundles, inputs, log, loaded=None):
    """Every bundle once on its own dev-test. Returns per-protocol row tables, scores and S5 aggregates."""
    tables, scores, s5 = {}, {}, {}
    for protocol in ("A", "B"):
        split = DEVTEST_SPLIT[protocol]
        for bundle in bundles.values():
            if bundle["protocol"] == protocol:
                check_pairing(bundle["protocol"], split)
        frame, x = inputs.devtest(split)
        train, tx = inputs.train(protocol)
        novel, s5[protocol] = profile_stats(tx, train.label.to_numpy(), x)
        s5[protocol]["training_prior"] = float(train.label.mean())
        count = np.asarray(x).sum(axis=1)
        tables[protocol] = pd.DataFrame({
            "file": frame.file.to_numpy(), "row_index": frame.row_index.to_numpy(), "label": frame.label.to_numpy().astype(int),
            "group_id": frame.group_id.to_numpy(), "count": count.astype(int), "novel": novel.astype(int)})
        for stem, bundle in bundles.items():
            if bundle["protocol"] != protocol:
                continue
            estimator = loaded[stem] if loaded is not None else load_estimator(bundle)
            scores[stem] = bundle_scores(bundle, estimator, x)
            log(f"[score {stem}] {len(frame)} rows on {split}")
    return tables, scores, s5


# --------------------------------------------------------------------------------------------------
# The cache (OD17, S4, S5)
# --------------------------------------------------------------------------------------------------

def cache_files(cache_dir):
    return sorted(p.name for p in Path(cache_dir).iterdir() if p.name.startswith(("rows_", "scores_")))


def cache_snapshot(cache_dir):
    paths = [*cache_files(cache_dir), "manifest.json"]
    return {name: (Path(cache_dir) / name).read_bytes() for name in sorted(paths)}


def snapshot_digest(files):
    return sha("\n".join(f"{name}:{sha(raw)}" for name, raw in files.items()).encode())


def cache_digest(cache_dir):
    return snapshot_digest(cache_snapshot(cache_dir))


def write_cache(cache_dir, tables, scores, bundles, s5, designated, run, *, validation_gaps=(), opened=(), draws=2000):
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=False)
    for protocol, table in tables.items():
        table.to_csv(cache_dir / f"rows_{protocol}.csv", index=False, lineterminator="\n")
    for stem, values in scores.items():
        (cache_dir / f"scores_{stem}.csv").write_text("score\n" + "\n".join(repr(float(v)) for v in values) + "\n")
    manifest = {"validation_gaps": list(validation_gaps), "reporting_helpers_sha256": reporting_helpers(),
                "opened": list(opened), "draws": draws, "run": run,
                "designated": designated, "s5": s5, "rows": {p: len(t) for p, t in tables.items()},
                "bundles": {stem: {"model_sha256": b["meta"]["model_sha256"], "protocol": b["protocol"], "name": b["name"],
                                   "split": DEVTEST_SPLIT[b["protocol"]], "thresholds": b["thresholds"], "platt": b["platt"],
                                   "app_eligible": b["meta"]["app_eligible"]} for stem, b in bundles.items()},
                "files": {name: sha((cache_dir / name).read_bytes()) for name in cache_files(cache_dir)}}
    (cache_dir / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    return manifest


def load_cache(cache_dir, entry):
    """S4 and S5: refuse an incomplete reservation, a missing marker file state or a changed cache."""
    cache_dir = Path(cache_dir)
    if entry["status"] != "complete" or (cache_dir / "INCOMPLETE").exists():
        raise ScorerRefusal(f"S4: ledger line {entry['id']} is {entry['status']} / the cache is marked incomplete; "
                            "the report refuses it")
    if not (cache_dir / "manifest.json").exists():
        raise ScorerRefusal("S4: the cache has no manifest")
    files = cache_snapshot(cache_dir)
    if snapshot_digest(files) != entry["cache_sha256"]:
        raise ScorerRefusal(f"S5: the cache digest differs from ledger line {entry['id']}; the report refuses to compute")
    manifest = json.loads(files["manifest.json"])
    listed = "; ".join(f"{stem}:{b['model_sha256']}" for stem, b in manifest["bundles"].items())
    if listed != entry["bundles"]:
        raise ScorerRefusal("S5: the cache manifest's bundle digests differ from the ledger line")
    rows = {p: pd.read_csv(io.BytesIO(files[f"rows_{p}.csv"])) for p in ("A", "B")}
    scores = {}
    for stem in manifest["bundles"]:
        scores[stem] = pd.read_csv(io.BytesIO(files[f"scores_{stem}.csv"]), float_precision="round_trip").score.to_numpy(dtype=np.float64)
        if len(scores[stem]) != len(rows[stem[0]]):
            raise ScorerRefusal(f"S5: {stem} has {len(scores[stem])} cached scores for {len(rows[stem[0]])} rows")
    return manifest, rows, scores


# --------------------------------------------------------------------------------------------------
# Readouts from the cache (6.7). Thresholds are the validation-locked ones from the manifest.
# --------------------------------------------------------------------------------------------------

def _cut(threshold):
    return math.inf if threshold is None else float(threshold)


def exact_rates(y, flag):
    y = np.asarray(y).astype(int)
    flag = np.asarray(flag).astype(bool)
    tp, fp = int((flag & (y == 1)).sum()), int((flag & (y == 0)).sum())
    return {**models._rates(tp, fp, int(y.sum()), int((1 - y).sum())),
            "f1_fraction": Fraction(2 * tp, 2 * tp + fp + int(y.sum()) - tp)}


def threshold_draws(rows, flags, draws):
    """The registered draws (the same weights for every model) with each fixed flag's recall, FPR, precision
    and F1 per valid draw. Thresholds are held fixed. Returns (per-key arrays, valid, undefined)."""
    y = rows.label.to_numpy().astype(int)
    positive = (y == 1).astype(np.int64)
    columns = {k: ((np.asarray(f) & (y == 1)).astype(np.int64), (np.asarray(f) & (y == 0)).astype(np.int64))
               for k, f in flags.items()}
    out = {k: {"recall": [], "fpr": [], "precision": [], "f1": []} for k in flags}
    valid = undefined = 0
    for weights in trainer._draws(rows, draws):
        if len(np.unique(y[weights > 0])) != 2:
            undefined += 1
            continue
        valid += 1
        p = int(weights @ positive)
        n = int(weights.sum()) - p
        for key, (tp_col, fp_col) in columns.items():
            tp, fp = int(weights @ tp_col), int(weights @ fp_col)
            out[key]["recall"].append(tp / p)
            out[key]["fpr"].append(fp / n)
            out[key]["precision"].append(tp / (tp + fp) if tp + fp else math.nan)
            out[key]["f1"].append(2 * tp / (2 * tp + fp + p - tp))
    return {k: {m: np.asarray(v) for m, v in d.items()} for k, d in out.items()}, valid, undefined


def acceptance(rows, scores, thresholds, designated, draws):
    """OD15 on pooled A dev-test. scores and thresholds are keyed by model name (lr, ..., baseline_recipe).

    Passes only if the designated F1 at its validation-locked threshold strictly exceeds the F1 of baselines
    (b) and (c), each at its own validation-locked best-F1 threshold, and the lower 95% bound of each paired
    percentile bootstrap difference is strictly above zero. Same draws for the three; thresholds fixed."""
    names = {"designated": designated, "b": "baseline_count", "c": "baseline_recipe"}
    y = rows.label.to_numpy().astype(int)
    flags = {n: np.asarray(scores[n]) >= _cut(thresholds[n]) for n in set(names.values())}
    exact = {n: exact_rates(y, f) for n, f in flags.items()}
    drawn, valid, undefined = threshold_draws(rows, flags, draws)
    result = {"designated": designated, "valid_draws": valid, "undefined_draws": undefined, "comparisons": {}}
    for label in ("b", "c"):
        other = names[label]
        diff = drawn[designated]["f1"] - drawn[other]["f1"]
        lower, upper = (np.percentile(diff, [2.5, 97.5]).tolist() if len(diff) else (None, None))
        point = exact[designated]["f1_fraction"] - exact[other]["f1_fraction"]
        result["comparisons"][label] = {
            "baseline": other, "f1_designated": float(exact[designated]["f1_fraction"]),
            "f1_baseline": float(exact[other]["f1_fraction"]), "f1_designated_exact": str(exact[designated]["f1_fraction"]),
            "f1_baseline_exact": str(exact[other]["f1_fraction"]), "point_difference": float(point),
            "lower_bound": lower, "upper_bound": upper,
            "passes": bool(point > 0 and lower is not None and lower > 0)}
    result["passed"] = bool(valid > 0 and all(c["passes"] for c in result["comparisons"].values()))
    return result


def family_readout(rows, scores, thresholds, seed=splits.SEED, draws=2000):
    """P:72 on dev-test: per family and an equal-family macro. Same as the registered validation readout
    (apk_models.family_readout) except that the recall thresholds are the validation-locked ones passed in
    (name -> (1% threshold, 5% threshold)), not recomputed on this side. Families are named by group_id."""
    from sklearn.metrics import average_precision_score, roc_auc_score

    y = rows.label.to_numpy().astype(int)
    benign = y == 0
    families = rows[rows.label.eq(1)].groupby("group_id").indices
    positive_indices = np.flatnonzero(~benign)
    out = {}
    for name, score in scores.items():
        score = np.asarray(score, dtype=np.float64)
        locked = [_cut(t) for t in thresholds[name]]
        ranks = np.unique(score, return_inverse=True)[1]
        profiles, eligible, family_groups, supports, per_family = [], [], [], [], []
        for group, relative in families.items():
            positives = positive_indices[relative]
            indices = np.r_[positives, np.flatnonzero(benign)]
            metrics = [roc_auc_score(y[indices], score[indices]), average_precision_score(y[indices], score[indices]),
                       *(float(np.mean(score[positives] >= t)) for t in locked)]
            rank, freq = np.unique(ranks[positives], return_counts=True)
            profiles.append((rank, freq, np.cumsum(freq[::-1])[::-1], metrics[2:]))
            family_groups.append(group)
            supports.append(len(positives))
            if len(positives) >= models.FAMILY_MACRO_MIN_POSITIVES:
                eligible.append(metrics)
            per_family.append({"group_id": int(group), "support": len(positives), "metrics": metrics})
        negative_groups = rows.group_id.to_numpy()[benign]

        def intervals(selected):
            if not len(selected):
                return 0, [None] * 5, [None] * 5
            unit_ids = np.unique(np.r_[negative_groups, np.asarray(family_groups)[selected]])
            neg_codes = np.searchsorted(unit_ids, negative_groups)
            codes = np.searchsorted(unit_ids, np.asarray(family_groups)[selected])
            rng = np.random.default_rng(seed)
            kept = []
            for _ in range(draws):
                weights = np.bincount(rng.integers(len(unit_ids), size=len(unit_ids)), minlength=len(unit_ids))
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
                    positives = copies * supports[i]
                    draw_prior = positives / (positives + total)
                    included.append([auc, ap, *recalls, ap - draw_prior])
                    multiplicities.append(copies)
                if included:
                    kept.append(np.average(included, axis=0, weights=multiplicities))
            low, high = np.percentile(kept, [2.5, 97.5], axis=0).tolist() if kept else ([None] * 5, [None] * 5)
            return len(kept), low, high

        for i, family in enumerate(per_family):
            valid, low, high = intervals([i])
            prior = supports[i] / (supports[i] + benign.sum())
            family.update(valid=valid, ci=[low[:4], high[:4]], prior=prior,
                          lift=family["metrics"][1] - prior, lift_ci=[low[4], high[4]])
        valid, low, high = intervals(np.flatnonzero(np.asarray(supports) >= models.FAMILY_MACRO_MIN_POSITIVES))
        macro_families = [f for f in per_family if f["support"] >= models.FAMILY_MACRO_MIN_POSITIVES]
        out[name] = {"macro": np.mean(eligible, axis=0).tolist() if eligible else [None] * 4,
                     "macro_prior": float(np.mean([f["prior"] for f in macro_families])) if eligible else None,
                     "macro_lift": float(np.mean([f["lift"] for f in macro_families])) if eligible else None,
                     "macro_lift_ci": [low[4], high[4]],
                     "macro_ci": [low[:4], high[:4]], "macro_valid": valid, "contributing": len(eligible),
                     "families": len(family_groups), "per_family": per_family}
    return out


def rankings(rows, scores, draws):
    """Tie-group ROC and average precision on shared draws. A zero-weight tie contributes nothing."""
    from sklearn.metrics import average_precision_score, roc_auc_score

    y = rows.label.to_numpy(dtype=int)
    prepared = {name: trainer._prepare(y, values) for name, values in scores.items()}
    samples = {name: [] for name in scores}
    priors = []
    for weights in trainer._draws(rows, draws):
        positives = int(weights @ y)
        negatives = int(weights.sum()) - positives
        if not positives or not negatives:
            continue
        priors.append(positives / (positives + negatives))
        for name, curve in prepared.items():
            _, tp, fp, _, _ = trainer._weighted_curve(curve, weights)
            pos = np.diff(tp, prepend=0)
            neg = np.diff(fp, prepend=0)
            roc = pos @ (negatives - fp + neg / 2) / (positives * negatives)
            ap = pos @ (tp / np.maximum(tp + fp, 1)) / positives
            samples[name].append((roc, ap))
    pooled, paired, aps = {}, {}, {}
    for name, values in scores.items():
        roc, ap = np.asarray(samples[name]).reshape(-1, 2).T
        aps[name] = ap
        pooled[name] = {"roc": float(roc_auc_score(y, values)), "ap": float(average_precision_score(y, values)),
                        "roc_ci": trainer._interval(roc), "ap_ci": trainer._interval(ap),
                        "lift_ci": trainer._interval(ap - priors)}
    for i, first in enumerate(scores):
        for second in list(scores)[i + 1:]:
            paired[f"{first} - {second}"] = {"point": pooled[first]["ap"] - pooled[second]["ap"],
                                              "ci": trainer._interval(aps[first] - aps[second])}
    return {"pooled": pooled, "paired_ap": paired, "valid": len(priors), "undefined": draws - len(priors)}


def operating_readout(rows, scores, thresholds, draws):
    flags = {(n, rule): scores[n] >= _cut(t) for n, rules in thresholds.items() for rule, t in rules.items()}
    drawn, valid, undefined = threshold_draws(rows, flags, draws)
    points = {}
    for (n, rule), flag in flags.items():
        rates = exact_rates(rows.label, flag)
        rates.pop("f1_fraction")
        sample = drawn[n, rule]
        points[f"{n} {rule}"] = {**rates, "threshold": thresholds[n][rule],
                                  "ci": {m: trainer._interval(v) for m, v in sample.items()},
                                  "valid": {m: int(np.isfinite(v).sum()) for m, v in sample.items()}}
    return points, flags, drawn, valid, undefined


def novel_readout(rows, scores, draws, thresholds=None, *, family=False):
    novel = rows.novel.to_numpy(dtype=bool)
    out = {"novel_rows": int(novel.sum()), "seen_rows": int((~novel).sum()), "models": {}, "cohorts": {}}
    for key, mask in (("novel", novel), ("seen", ~novel)):
        subset = rows.loc[mask]
        cohort = {"prior": float(subset.label.mean()) if len(subset) else None}
        out["cohorts"][key] = cohort
        if subset.label.nunique() != 2:
            cohort["reason"] = "no rows or only one class contributes"
            continue
        values = {n: s[mask] for n, s in scores.items()}
        cohort.update(rankings(subset, values, draws))
        if thresholds:
            cohort["operating"] = operating_readout(subset, values, thresholds, draws)[0]
            if family:
                cohort["family"] = family_readout(subset, values, {n: (t["1%"], t["5%"])
                                                    for n, t in thresholds.items()}, draws=draws)
    # Retain the point-estimate interface used by validation parity checks.
    for n, point in out["cohorts"]["novel"].get("pooled", {}).items():
        seen = out["cohorts"]["seen"].get("pooled", {}).get(n)
        out["models"][n] = {"roc": point["roc"], "ap": point["ap"],
                            "seen": {k: seen[k] for k in ("roc", "ap")} if seen else None}
    return out


def shortcuts_from_cache(rows, scores):
    """S2 (count-stratified ROC AUC) and S3 (Spearman of score with count) from the cached count column.
    The same numbers as apk_lv5_train.shortcut_readouts on the vectors (a test compares them)."""
    from scipy.stats import spearmanr
    from sklearn.metrics import roc_auc_score

    y = rows.label.to_numpy().astype(int)
    count = rows["count"].to_numpy()
    out = {}
    for name, s in scores.items():
        pairs = weighted = 0.0
        for stratum in np.unique(count):
            mask = count == stratum
            n_pos, n_neg = int(y[mask].sum()), int((1 - y[mask]).sum())
            if n_pos and n_neg:
                pairs += n_pos * n_neg
                weighted += n_pos * n_neg * roc_auc_score(y[mask], s[mask])
        out[name] = {"S2_count_stratified_roc": weighted / pairs if pairs else None,
                     "S3_spearman_score_count": {
                         label: (float(spearmanr(s[y == v], count[y == v]).statistic)
                                 if (y == v).sum() > 2 and np.ptp(s[y == v]) > 0 and np.ptp(count[y == v]) > 0 else None)
                         for label, v in (("malware", 1), ("benign", 0))}}
    return out


def shortcut_intervals(rows, scores, draws):
    out = shortcuts_from_cache(rows, scores)
    y, count = rows.label.to_numpy(), rows["count"].to_numpy()
    mixed = rows.groupby("count").label.transform("nunique").eq(2).to_numpy()
    for name, score in scores.items():
        result = out[name]
        stratified = []
        if mixed.any():
            # Sort tied score bins within strata. Accumulate concordant pairs only within each count.
            pairs = np.rec.fromarrays([count[mixed], score[mixed]], names="count,score")
            bins, index = np.unique(pairs, return_inverse=True)
            starts = np.r_[0, np.flatnonzero(np.diff(bins["count"])) + 1]
            strata = np.cumsum(np.isin(np.arange(len(bins)), starts)) - 1
            for w in trainer._draws(rows.loc[mixed], draws):
                pos = np.bincount(index, weights=w * y[mixed], minlength=len(bins))
                neg = np.bincount(index, weights=w * (1 - y[mixed]), minlength=len(bins))
                below = neg.cumsum() - neg
                total = np.add.reduceat(pos, starts) @ np.add.reduceat(neg, starts)
                if total:
                    stratified.append(pos @ (below - below[starts][strata] + neg / 2) / total)
        result.update(s2_ci=trainer._interval(stratified), s2_valid=len(stratified), s3_ci={}, s3_valid={})
        for label, mask in (("malware", y == 1), ("benign", y == 0)):
            codes = [np.unique(values[mask], return_inverse=True)[1] for values in (score, count)]
            correlations = []
            class_draws = trainer._draws(rows.loc[mask], draws) if all(code.max() > 0 for code in codes) else ()
            for w in class_draws:
                centered = []
                for code in codes:
                    freq = np.bincount(code, weights=w)
                    midranks = freq.cumsum() - (freq + w.sum()) / 2
                    centered.append(midranks[code])
                a, b = centered
                denom = math.sqrt((w @ (a * a)) * (w @ (b * b)))
                if denom:
                    correlations.append(w @ (a * b) / denom)
            result["s3_ci"][label] = trainer._interval(correlations)
            result["s3_valid"][label] = len(correlations)
    return out


def calibration_readout(rows, probabilities, draws):
    """OD7 on dev-test, from the cache: ECE, Brier, calibration-in-the-large and the reliability table of each
    model's validation Platt fit. A Brier and calibration-in-the-large interval comes from the same draws."""
    y = rows.label.to_numpy().astype(int)
    out = {}
    for n, p in probabilities.items():
        ece, table = models.reliability(p, y)
        out[n] = {"ece": ece, "brier": float(np.mean((p - y) ** 2)), "citl": float(p.mean() - y.mean()),
                  "reliability": table}
    for n, p in probabilities.items():
        order = np.argsort(p, kind="stable")
        estimates, bins = [], []
        for weights in trainer._draws(rows, draws):
            if len(np.unique(y[weights > 0])) != 2:
                continue
            # Repeat units with multiplicity, preserving stable order among equal probabilities.
            sampled = np.repeat(order, weights[order])
            boundaries = [len(part) for part in np.array_split(sampled, min(10, len(sampled)))]
            starts = np.cumsum([0, *boundaries[:-1]])
            predicted = np.add.reduceat(p[sampled], starts) / boundaries
            observed = np.add.reduceat(y[sampled], starts) / boundaries
            bins.append(np.column_stack([predicted, observed]))
            estimates.append([np.average(abs(predicted - observed), weights=boundaries),
                              np.mean((p[sampled] - y[sampled]) ** 2), np.mean(p[sampled] - y[sampled])])
        for j, key in enumerate(("ece", "brier", "citl")):
            out[n][key + "_ci"] = trainer._interval([v[j] for v in estimates])
        out[n]["valid"] = len(estimates)
        for j, row in enumerate(out[n]["reliability"]):
            available = [v[j] for v in bins if j < len(v)]
            row.update(valid=len(available), predicted_ci=trainer._interval([v[0] for v in available]),
                       observed_ci=trainer._interval([v[1] for v in available]))
    return out


def side_readouts(protocol, rows, scores, thresholds, platt, designated, draws, training_prior):
    names = list(scores)
    y = rows.label.to_numpy().astype(int)
    prior = float(y.mean())
    probabilities = {n: models.platt_apply(platt[n], v) for n, v in scores.items()}
    # A constant score can only flag all or none. Only all-negative meets either validation ceiling.
    scores = {**scores, "training_prior": np.full(len(rows), training_prior)}
    calibration = calibration_readout(rows, {**probabilities, "training_prior": scores["training_prior"]}, draws)
    shortcuts = shortcut_intervals(rows, scores, draws)
    thresholds = {n: {r: t for r, t in rules.items() if protocol == "A" or r != "best_f1"}
                  for n, rules in thresholds.items()}
    thresholds["training_prior"] = {"1%": None, "5%": None}
    pooled = rankings(rows, scores, draws)
    points, flags, drawn, valid, undefined = operating_readout(rows, scores, thresholds, draws)
    out = {"protocol": protocol, "rows": int(len(y)), "malware": int(y.sum()), "benign": int((1 - y).sum()),
           "prior": prior, "training_prior": training_prior, "pooled": pooled, "operating": points,
           "threshold_draws": {"valid": valid, "undefined": undefined},
           "novel": novel_readout(rows, scores, draws, thresholds, family=protocol == "A"),
           "shortcuts": shortcuts, "calibration": calibration}
    if protocol == "A":
        exact_f1 = {n: exact_rates(y, flags[(n, "best_f1")])["f1_fraction"] for n in names}
        out["f1_margins"] = {f"{a} - {b}": {"point": float(exact_f1[a] - exact_f1[b]), "exact": str(exact_f1[a] - exact_f1[b]),
                                            "ci": trainer._interval(drawn[(a, "best_f1")]["f1"] - drawn[(b, "best_f1")]["f1"])}
                             for a in models.MODEL_TYPES for b in names if b.startswith("baseline_") or a < b}
        out["acceptance"] = acceptance(rows, scores, {n: thresholds[n]["best_f1"] for n in names}, designated, draws)
        out["family"] = family_readout(rows, scores, {n: (thresholds[n]["1%"], thresholds[n]["5%"]) for n in scores},
                                       draws=draws)
        eligible = rows["count"].to_numpy() >= 2                      # OD10: ineligible rows count as not flagged
        gate = exact_rates(y, flags[(designated, "best_f1")] & eligible)
        gate.pop("f1_fraction")
        app_draws = threshold_draws(rows, {"gate": flags[(designated, "best_f1")] & eligible}, draws)[0]["gate"]
        gate["ci"] = {m: trainer._interval(v) for m, v in app_draws.items()}
        gate["valid"] = {m: int(np.isfinite(v).sum()) for m, v in app_draws.items()}
        out["app_effective"] = gate
    return out


def build_report(cache_dir, entry, draws):
    manifest, rows, scores = load_cache(cache_dir, entry)
    if manifest["reporting_helpers_sha256"] != reporting_helpers():
        raise ScorerRefusal("Reporting helper SHA-256 differs from the scoring revision")
    report = {"entry": entry, "designated": manifest["designated"], "draws": draws, "s5": manifest["s5"], "sides": {}}
    ledger_thresholds = threshold_cell({s: {"thresholds": b["thresholds"]} for s, b in manifest["bundles"].items()})
    if ledger_thresholds != entry["thresholds"]:
        raise ScorerRefusal("S5: the cache manifest's thresholds differ from the ledger line")
    eligible = [stem for stem, bundle in manifest["bundles"].items() if bundle["app_eligible"]]
    if eligible != ["A_" + manifest["designated"]]:
        raise ScorerRefusal("S5: designation disagrees with the app-eligible frozen bundle")
    if draws != manifest["draws"] or int(entry["id"]) != manifest["run"]:
        raise ScorerRefusal("Cache draw count or run differs from the requested publication")
    report.update(bundles=manifest["bundles"], validation_gaps=manifest["validation_gaps"],
                  opened=manifest["opened"])
    for protocol in ("A", "B"):
        stems = [s for s in manifest["bundles"] if s[0] == protocol]
        thresholds = {s[2:]: manifest["bundles"][s]["thresholds"] for s in stems}
        platt = {s[2:]: manifest["bundles"][s]["platt"] for s in stems}
        report["sides"][protocol] = side_readouts(protocol, rows[protocol], {s[2:]: scores[s] for s in stems},
                                                  thresholds, platt, manifest["designated"], draws,
                                                  manifest["s5"][protocol]["training_prior"])
    return report


# --------------------------------------------------------------------------------------------------
# The dev-test half of reports/apk_models_v2.md
# --------------------------------------------------------------------------------------------------

_f, _table = trainer._f, trainer._table


def estimate(point, ci):
    return f"{_f(point)} {_f(ci)}"


def cohort_tables(cohort, prior):
    return [
        f"Malware prior {_f(prior)}. {cohort['valid']} valid ranking draws, {cohort['undefined']} undefined.", "",
        _table(["Model", "ROC AUC (95% CI)", "AP (95% CI)", "AP minus prior (95% CI)"],
               [[n, estimate(p["roc"], p["roc_ci"]), estimate(p["ap"], p["ap_ci"]),
                 estimate(p["ap"] - prior, p["lift_ci"])] for n, p in cohort["pooled"].items()]), "",
        "Paired AP differences", "",
        _table(["Pair", "Difference (95% CI)"], [[k, estimate(v["point"], v["ci"])]
                                                 for k, v in cohort["paired_ap"].items()]), "",
        "Locked operating points. Each cell gives the estimate, 95% interval and valid draw count. "
        "The 1% and 5% rules name the validation ceiling. Best F1 has no ceiling.", "",
        _table(["Model and rule", "Raw cutoff", "Recall", "Achieved FPR", "Precision", "F1"],
               [[key, "all-negative" if v["threshold"] is None else repr(v["threshold"]),
                 *[f"{estimate(v[m], v['ci'][m])} ({v['valid'][m]})" for m in ("recall", "fpr", "precision", "f1")]]
                for key, v in cohort["operating"].items()]), ""]


def family_tables(family):
    return ["Equal-family macro, minimum 20 positives on this subset. Columns are ROC AUC, AP, "
            "recall at 1% and recall at 5%, in that order.", "",
            _table(["Model", "Macro estimates", "95% low", "95% high", "Mean family prior", "AP minus prior (95% CI)",
                    "Eligible / retained", "Valid draws"],
                   [[n, _f(v["macro"]), *map(_f, v["macro_ci"]), _f(v["macro_prior"]),
                     estimate(v["macro_lift"], v["macro_lift_ci"]), f"{v['contributing']} / {v['families']}",
                     v["macro_valid"]] for n, v in family.items()]), "",
            "Per-family ranking compares the family's positives with all benign rows on this subset. "
            "Recall intervals collapse to the point because each family's positives form one unit. "
            "Achieved FPR uses the same benign rows and cutoffs as the subset operating table.", "",
            _table(["Model", "Family ID", "Support", "Prior", "AP (95% CI)", "AP minus prior (95% CI)",
                    "ROC AUC (95% CI)", "Recall @1% (95% CI)", "Recall @5% (95% CI)", "Valid draws"],
                   [[n, f["group_id"], f["support"], _f(f["prior"]),
                     estimate(f["metrics"][1], [f["ci"][0][1], f["ci"][1][1]]), estimate(f["lift"], f["lift_ci"]),
                     *[estimate(f["metrics"][i], [f["ci"][0][i], f["ci"][1][i]]) for i in (0, 2, 3)], f["valid"]]
                    for n, v in family.items() for f in v["per_family"]]), ""]


def operating_gaps(title, points):
    for key, point in points.items():
        if point["precision"] is None:
            yield f"{title}, {key}: precision is undefined because the cutoff flags no rows."
        missing = [m for m, count in point["valid"].items() if count == 0]
        if missing:
            yield f"{title}, {key}: zero valid draws for the {', '.join(missing)} intervals."


def cohort_gaps(title, cohort, family):
    if not cohort["valid"]:
        yield f"{title}: zero two-class draws for ROC AUC, AP, AP minus prior and paired AP intervals."
    yield from operating_gaps(title, cohort["operating"])
    for model, result in family.items():
        if not result["contributing"]:
            yield f"{title}, {model}: no family meets the 20-positive floor for the family macro."
        elif not result["macro_valid"]:
            yield f"{title}, {model}: zero valid draws for family-macro intervals."
        for row in result["per_family"]:
            if not row["valid"]:
                yield f"{title}, {model}, family {row['group_id']}: zero draws contain its positives and negatives."


def half_markdown(report, opened=()):
    entry, designated = report["entry"], report["designated"]
    out = ["# APK permission models v2: dev-test half (Lv5a-4)", "",
           f"Ledger line {entry['id']} ({entry['kind']}, {entry['utc']}), commit {entry['commit']}, "
           f"freeze SHA-256 {entry['freeze_sha256']}, cache SHA-256 {entry['cache_sha256']}.", "",
           f"Percentile 95% intervals use {report['draws']} unit draws with replacement, seed {splits.SEED}. "
           "A samples malware families and benign packages. B samples packages. Each subset samples its own "
           "contributing units. Models share draws. Undefined draws equal the requested count minus the valid count. "
           "A dash marks an undefined estimate or interval.", ""]
    gaps = []
    for protocol, s in report["sides"].items():
        out += [f"## {protocol} {'dev-test' if protocol == 'A' else 'time dev-test'}", "",
                f"{s['malware']} malware and {s['benign']} benign rows. Baseline (a) assigns the protocol's "
                f"training malware prior, {_f(s['training_prior'], 6)}, to every row.", ""]
        if protocol == "B":
            out += ["ROC AUC and recall are the primary time readouts. The 1% ceiling had thin validation support. "
                    "These results describe models fitted on B train, including the designated model type.", ""]
        pooled = s["pooled"]
        cohort = {**pooled, "operating": s["operating"]}
        out += cohort_tables(cohort, s["prior"])
        gaps.extend(cohort_gaps(f"{protocol} pooled", cohort, s.get("family", {})))
        if protocol == "A":
            a = s["acceptance"]
            gaps.extend(operating_gaps("A app-effective", {designated: s["app_effective"]}))
            if not a["valid_draws"]:
                gaps.append("A paired F1 margin and acceptance intervals have zero valid two-class draws.")
            out += [f"### Acceptance (OD15, P:76 amended): **{'PASS' if a['passed'] else 'FAIL'}**", "",
                    f"Designated model {designated}, {a['valid_draws']} valid draws, {a['undefined_draws']} undefined. "
                    "Each comparator uses its own locked best-F1 cutoff.", "",
                    _table(["Comparator", "Designated F1 (exact)", "Comparator F1 (exact)", "Difference (95% CI)", "Pass"],
                           [[c["baseline"], c["f1_designated_exact"], c["f1_baseline_exact"],
                             estimate(c["point_difference"], [c["lower_bound"], c["upper_bound"]]), c["passes"]]
                            for c in a["comparisons"].values()]), "",
                    "A validation is 45.52% malware. A best-F1 cutoff chosen on a nearly balanced set suits that set. "
                    "Real uploads contain a smaller share of malware and more flags will be false alarms. "
                    "The FPR itself may differ because this benchmark covers 2008–2020 apps.", "",
                    "Paired F1 margins at locked cutoffs. Only the designated comparisons above gate acceptance.", "",
                    _table(["Pair", "Exact difference", "Difference (95% CI)"],
                           [[k, v["exact"], estimate(v["point"], v["ci"])] for k, v in s["f1_margins"].items()]), "",
                    "App-effective designated model with fewer than two set bits counted as unflagged.", "",
                    _table(["Metric", "Estimate (95% CI)", "Valid draws"],
                           [[m, estimate(s["app_effective"][m], ci), s["app_effective"]["valid"][m]]
                            for m, ci in s["app_effective"]["ci"].items()]), "",
                    "### A family readout", "", *family_tables(s["family"])]
        for key, cohort in s["novel"]["cohorts"].items():
            title = f"{protocol} {key}-profile subset"
            out += [f"### {title} ({s['novel'][key + '_rows']} rows)", ""]
            if "reason" in cohort:
                gaps.append(f"{title} ROC AUC, AP, AP minus prior, paired AP, recall, achieved FPR, precision and F1"
                            + (", per-family and family macro" if protocol == "A" else "")
                            + f": {cohort['reason']}. Zero valid draws.")
                out += [cohort["reason"] + ".", ""]
                continue
            out += cohort_tables(cohort, cohort["prior"])
            gaps.extend(cohort_gaps(title, cohort, cohort.get("family", {})))
            if "family" in cohort:
                out += family_tables(cohort["family"])
        out += ["### Calibration and reliability", "",
                "Baseline (a) supplies its constant training probability directly. Validation Platt parameters are fixed. Ten equal-mass bins are formed anew in each valid draw.", "",
                _table(["Model", "ECE (95% CI)", "Brier (95% CI)", "Calibration-in-the-large (95% CI)", "Valid draws"],
                       [[n, *[estimate(c[m], c[m + "_ci"]) for m in ("ece", "brier", "citl")], c["valid"]]
                        for n, c in s["calibration"].items()]), "",
                _table(["Model", "Bin", "Rows", "Mean predicted (95% CI)", "Observed share (95% CI)", "Valid draws"],
                       [[n, i, r["rows"], estimate(r["mean_predicted"], r["predicted_ci"]),
                         estimate(r["observed"], r["observed_ci"]), r["valid"]]
                        for n, c in s["calibration"].items() for i, r in enumerate(c["reliability"], 1)]), "",
                "### Permission-count shortcut and training profiles (exploratory, OD9)", "",
                _table(["Model", "S2 count-stratified ROC AUC", "S3 Spearman malware", "S3 Spearman benign"],
                       [[n, f"{estimate(c['S2_count_stratified_roc'], c['s2_ci'])} ({c['s2_valid']})",
                         *[f"{estimate(c['S3_spearman_score_count'][k], c['s3_ci'][k])} ({c['s3_valid'][k]})"
                           for k in ("malware", "benign")]] for n, c in s["shortcuts"].items()]), ""]
        for name, calibration in s["calibration"].items():
            if not calibration["valid"]:
                gaps.append(f"{protocol} {name}: zero two-class draws for ECE, Brier and calibration-in-the-large intervals.")
            for i, row in enumerate(calibration["reliability"], 1):
                if not row["valid"]:
                    gaps.append(f"{protocol} {name} reliability bin {i}: no valid draw contains the bin.")
        for name, shortcut in s["shortcuts"].items():
            if not shortcut["s2_valid"]:
                gaps.append(f"{protocol} {name} S2: no mixed-class count stratum contributes a valid bootstrap draw.")
            for label, value in shortcut["S3_spearman_score_count"].items():
                if value is None or not shortcut["s3_valid"][label]:
                    gaps.append(f"{protocol} {name} S3 ({label}): the point requires three rows and variation in "
                                "score and count. An interval requires a draw with variation in both.")
        baseline = s["shortcuts"]["baseline_recipe"]["S2_count_stratified_roc"]
        for name in models.MODEL_TYPES:
            conditional = s["shortcuts"][name]["S2_count_stratified_roc"]
            if (baseline is not None and conditional is not None and conditional <= baseline
                    and pooled["pooled"][name]["roc"] > pooled["pooled"]["baseline_recipe"]["roc"]):
                out += [f"{name} ranks mainly by count in this comparison. Its pooled ROC AUC gain over "
                        "baseline (c) disappears within count strata.", ""]
        stats = report["s5"][protocol]
        out += [f"S5 training-profile concentration: {stats['distinct_train_vectors']} distinct vectors, "
                f"{_f(stats['share_of_rows_in_10_largest'])} of rows in the ten largest, "
                f"{stats['vectors_with_both_labels']} vectors with both labels.", ""]
        novel = s["novel"]["cohorts"]["novel"].get("pooled", {})
        out += ["### Pooled and subset comparison", "",
                _table(["Model", "Pooled ROC / AP", "Novel ROC / AP", "Family-macro ROC / AP (A)"],
                       [[n, _f([v["roc"], v["ap"]]), _f([novel[n]["roc"], novel[n]["ap"]]) if n in novel else "—",
                         _f(s["family"][n]["macro"][:2]) if protocol == "A" else "—"]
                        for n, v in pooled["pooled"].items()]), ""]
    out += ["These results apply to KronoDroid. Source determines label, so collection effects can persist "
            "within permission-count strata. A gain on unseen profiles requires a positive lower bound for the "
            "novel-subset paired AP difference against baseline (c).", "",
            f"Sidecar publication for ledger entry {entry['id']}: {report.get('publication', 'pending')}.", "",
            "## Declared gaps", "",
            "### Frozen validation half (Lv5a-3)", "",
            "Lv5a-3 recorded the following limits on its validation readouts. The dev-test cache contains "
            "no validation predictions from which to reconstruct the omitted values.", "",
            *["- " + gap for gap in report["validation_gaps"]], "",
            "### Dev-test half (Lv5a-4)", "",
            "Precision is undefined when a threshold flags no rows. Spearman correlation requires variation "
            "in both variables. Count-stratified ROC requires a stratum containing both classes. A macro "
            "requires a family meeting the support floor. Intervals with zero valid draws are undefined. "
            "S5 and the training prior describe the fixed training population. Resampling evaluation units "
            "cannot estimate training-population uncertainty.", "",
            *[f"- {gap}" for gap in gaps]]
    if opened:
        out += ["", "## Files opened", "", *[f"- `{path}` ({role})" for path, role in opened], ""]
    return "\n".join(out)


def validation_prefix(working, committed):
    """Return the committed bytes and separator after comparing the working validation half."""
    delimiter = HALF_MARKER.encode()
    prefix, marker, _ = committed.partition(delimiter)
    if not prefix.startswith(VALIDATION_TITLE.encode()):
        raise ScorerRefusal("The report does not start with the committed validation half; it is not overwritten")
    working_prefix, working_marker, _ = working.partition(delimiter)
    expected = prefix
    if not marker:
        prefix += b"\n" if prefix.endswith(b"\n") else b"\n\n"
    if working_prefix != (prefix if working_marker else expected):
        raise ScorerRefusal("Working validation half differs from the recorded commit. Restore its exact bytes.")
    return prefix


def write_half(report_path, report, opened=(), *, prefix=None):
    report_path = Path(report_path)
    if prefix is None:
        working = report_path.read_bytes()
        prefix = validation_prefix(working, working)
    _atomic_write(report_path, prefix + HALF_MARKER.encode() + b"\n\n" + half_markdown(report, opened).encode())
    return report_path


def fail_publication(path, previous_action):
    """Read the reference for the audit trail. Its validity never controls removal."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as handle:
            if stat.S_ISREG(os.fstat(fd).st_mode):
                record = json.loads(handle.read(pm.METADATA_CAP + 1))
                reference = record["ledger"]["entry"]
                if type(reference) is int or isinstance(reference, str) and reference.isdecimal():
                    return f"FAIL: cleared sidecar from ledger entry {reference}"
    except FileNotFoundError:
        # On replay the prior publisher may already have unlinked the file.
        saved = previous_action.removeprefix("pending ")
        return saved if saved.startswith("FAIL:") else "FAIL: no previous sidecar to clear"
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        pass
    return "FAIL: cleared sidecar with unreadable ledger reference"


def write_acceptance(bundle_dir, report, bundles_listed):
    """10.6: only for the designated A bundle and only on a pass."""
    acceptance_result = report["sides"]["A"]["acceptance"]
    if not acceptance_result["passed"]:
        raise ScorerRefusal("The acceptance record is written only on a pass")
    stem = f"A_{report['designated']}"
    entry = report["entry"]
    record = {"passed": True, "model_sha256": bundles_listed[stem]["model_sha256"], "protocol": "A", "locked_name": report["designated"],
              "rule": "OD15: pooled A dev-test F1 at the validation-locked thresholds strictly above baselines (b) and (c), "
                      "lower 95% paired bounds strictly above zero",
              "comparisons": acceptance_result["comparisons"], "valid_draws": acceptance_result["valid_draws"],
              "ledger": {"entry": int(entry["id"]), "kind": entry["kind"], "of": entry["of"], "cache_sha256": entry["cache_sha256"],
                         "freeze_sha256": entry["freeze_sha256"], "commit": entry["commit"]},
              "note": "Written beside the locked bundle. Lv5b copies the designated bundle and this record to "
                      "models/apk/permission_model_v2.* with the same SHA-256."}
    path = Path(bundle_dir) / (stem + ".accept.json")
    _atomic_write(path, json.dumps(record, indent=1, sort_keys=True) + "\n")
    return path


# --------------------------------------------------------------------------------------------------
# The run
# --------------------------------------------------------------------------------------------------

def score_devtest(inputs, *, repo, bundle_dir, ledger_path, cache_root, report_path, again=None, reason=None,
                  draws=2000, log=print, real=False, clock=None):
    """One dev-test scoring run and its report. Raises ScorerRefusal / HarnessError on a refusal."""
    if models.HOLDOUT_ENV in os.environ:                                    # K2
        raise ScorerRefusal(f"{models.HOLDOUT_ENV} is set; the scorer never runs with it (K2)")
    models.check_amendment_pins()
    if real:
        registered_bootstrap(draws, splits.SEED)
    check_s2(ledger_path, again)
    s1 = check_s1(repo, bundle_dir, real=real, report_path=report_path)
    bundles = s1["bundles"]
    loaded = smoke_bundles(bundles) if real else None
    with ledger_lock(ledger_path):
        entries = check_s2(ledger_path, again)
        if _git(repo, "rev-parse", "HEAD").stdout.strip() != s1["commit"]:
            raise ScorerRefusal("HEAD changed after the freeze check")
        if again is not None:
            require_committed_run(repo, ledger_path, report_path, s1["commit"])
        return _score_reserved(inputs, repo, bundle_dir, ledger_path, cache_root, report_path,
                               again, reason, draws, log, clock, s1, loaded, entries)


def _score_reserved(inputs, repo, bundle_dir, ledger_path, cache_root, report_path,
                    again, reason, draws, log, clock, s1, loaded, entries):
    bundles = s1["bundles"]
    designated = s1["freeze"]["designated"]
    provenance = s1["freeze"]["provenance"]
    digests = provenance.get("membership_sha256", {})
    now = (clock or (lambda: datetime.now(timezone.utc)))().isoformat(timespec="seconds")
    cache_dir = Path(cache_root) / f"run_{len(entries) + 1:04d}"
    if cache_dir.exists():
        raise ScorerRefusal(f"Cache already exists for the next ledger entry: {cache_dir}")
    verify_scorer(SCORER_SHA256)
    entry = reserve(ledger_path, {
        "kind": "again" if again is not None else "first", "of": entries[0]["id"] if entries else "—", "utc": now,
        "commit": s1["commit"], "scorer_sha256": SCORER_SHA256, "freeze_sha256": s1["freeze_sha256"],
        "recipe_sha256": recipe.RECIPE_HASH,
        "dev_test_sha256": digests.get("dev_test", "synthetic"), "time_dev_test_sha256": digests.get("time_dev_test", "synthetic"),
        "bundles": bundles_cell(bundles), "thresholds": threshold_cell(bundles),
        "reason": again if again is not None else (reason or FIRST_REASON)})
    log(f"Ledger line {entry['id']} reserved ({entry['kind']})")
    with inputs:
        tables, scores, s5 = score_all(bundles, inputs, log, loaded)               # each model once; S3 inside
        opened = list(inputs.opened)
    try:
        write_cache(cache_dir, tables, scores, bundles, s5, designated, int(entry["id"]),
                    validation_gaps=s1["freeze"]["validation_gaps"], opened=opened, draws=draws)
        digest = cache_digest(cache_dir)
        done = complete(ledger_path, entry, str(Path(CACHE_PATH) / cache_dir.name), digest)      # S4
    except BaseException as error:
        # Replacement can succeed before complete() returns, including on KeyboardInterrupt.
        durable = next((row for row in read_ledger(ledger_path) if row["id"] == entry["id"]), None)
        if durable and durable["status"] == "complete" and durable["cache_sha256"] == cache_digest(cache_dir):
            raise ScorerRefusal(f"Ledger line {entry['id']} is complete. Use --publish-only to recover.") from error
        if cache_dir.exists():
            (cache_dir / "INCOMPLETE").write_text("The ledger line was not completed; the report refuses this cache.\n")
        raise
    log(f"Ledger line {done['id']} complete, cache digest {digest}")
    return finish_report(cache_dir, done, repo=repo, report_path=report_path, bundle_dir=bundle_dir,
                         ledger_path=ledger_path, draws=draws, log=log)


def record_publication(ledger_path, entry, action):
    ledger = Path(ledger_path).read_text()
    if ledger.count(_row(entry)) != 1:
        raise ScorerRefusal("Publication ledger entry changed")
    updated = dict(entry, publication=action)
    _atomic_write(ledger_path, ledger.replace(_row(entry), _row(updated), 1))
    return updated


def finish_report(cache_dir, entry, *, repo, report_path, bundle_dir, ledger_path, draws, log=print):
    """Publish under the ledger lock. Replaying the latest completed cache is idempotent."""
    committed = committed_bytes(repo, entry["commit"], REPORT_PATH)
    prefix = validation_prefix(Path(report_path).read_bytes(), committed)
    report = build_report(cache_dir, entry, draws)
    verdict = report["sides"]["A"]["acceptance"]
    stem = f"A_{report['designated']}"
    sidecar = Path(bundle_dir) / (stem + ".accept.json")
    action = (f"PASS: sidecar references entry {entry['id']}" if verdict["passed"] else
              fail_publication(sidecar, entry["publication"]))
    report["publication"] = action
    if not verdict["passed"] and action != entry["publication"].removeprefix("pending "):
        # Journal the removal reference before publishing. No ledger write intervenes between report and unlink.
        entry = record_publication(ledger_path, entry, "pending " + action)
    write_half(report_path, report, report["opened"], prefix=prefix)
    path = None
    if verdict["passed"]:
        path = write_acceptance(bundle_dir, report, report["bundles"])
    else:
        sidecar.unlink(missing_ok=True)
    entry = record_publication(ledger_path, entry, action)
    log("ACCEPTANCE " + ("PASS" if verdict["passed"] else "FAIL") + ": " + "; ".join(
        f"({k}) {c['baseline']}: dF1 {c['point_difference']:.6f}, lower bound {c['lower_bound']}" for k, c in verdict["comparisons"].items()))
    return {"report": report, "entry": entry, "acceptance_record": path, "cache_dir": cache_dir}


# --------------------------------------------------------------------------------------------------
# Synthetic mode: its own bundles, repository and report in --out
# --------------------------------------------------------------------------------------------------

def _inside(path, parent):
    return Path(os.path.realpath(path)).is_relative_to(Path(os.path.realpath(parent)))


def _commit(repo, message, *paths):
    config = ["-c", "user.name=lv5a4-synthetic", "-c", "user.email=lv5a4@example.invalid", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", *config, "add", "-A", *paths], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", *config, "commit", "-q", "-m", message], cwd=repo, check=True, capture_output=True)


def build_synthetic_env(out, rows, log):
    """Bundles by the trainer's synthetic path, plus a temporary git repo whose HEAD holds the synthetic freeze
    record and the synthetic validation half. Reused when it already exists (for --again)."""
    out = Path(out)
    models_dir, repo = out / "models", out / "repo"
    if not repo.exists():
        summary = trainer.run(trainer.SyntheticInputs(rows=rows, trials_per_model=3), models_dir, draws=20, log=log)
        (repo / "reports").mkdir(parents=True)
        (repo / "reports/apk_lv5_freeze.md").write_text(trainer.freeze_markdown(summary))
        (repo / "reports/apk_models_v2.md").write_text(trainer.models_v2_markdown(summary))
        (repo / ".gitignore").write_text("data/\nmodels/*\n")
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True, capture_output=True)
        _commit(repo, "synthetic freeze record and validation half")
    return repo, models_dir


def run_synthetic(out, rows, draws, again, log=print):
    if os.environ.get(splits.DATA_ROOT_ENV):
        raise ScorerRefusal(f"--synthetic never uses real data; unset {splits.DATA_ROOT_ENV}")
    if _inside(out, ROOT):
        raise ScorerRefusal("--out must be outside the repository (the synthetic run builds its own)")
    repo, models_dir = build_synthetic_env(out, rows, log)
    result = score_devtest(SyntheticInputs(rows), repo=repo, bundle_dir=models_dir, ledger_path=repo / LEDGER_PATH,
                           cache_root=repo / CACHE_PATH, report_path=repo / REPORT_PATH, again=again, draws=draws, log=log)
    _commit(repo, f"synthetic ledger line {result['entry']['id']} and dev-test half")   # what the owner does by hand
    shutil.copyfile(repo / REPORT_PATH, Path(out) / "apk_models_v2.md")
    return result


def registered_bootstrap(draws, seed):
    if draws != 2000 or seed != splits.SEED:
        raise ScorerRefusal("Registered bootstrap requires 2000 draws and seed 20261122")


def recover_publication(repo, bundle_dir, draws, *, real, log=print):
    ledger = repo / LEDGER_PATH
    with ledger_lock(ledger):
        entries = read_ledger(ledger)
        if not entries or entries[-1]["status"] != "complete":
            raise ScorerRefusal("Recovery requires the latest ledger line to be complete")
        entry = entries[-1]
        verify_scorer(entry["scorer_sha256"])
        models.check_amendment_pins()
        models.verify_amendment()
        frozen = committed_bytes(repo, entry["commit"], FREEZE_PATH)
        if sha(frozen) != entry["freeze_sha256"]:
            raise ScorerRefusal("Recovery freeze record differs from the ledger")
        load_bundles(parse_freeze(frozen.decode("utf-8"), real=real), bundle_dir)
        cache_dir = repo / CACHE_PATH / f"run_{int(entry['id']):04d}"
        return finish_report(cache_dir, entry, repo=repo, report_path=repo / REPORT_PATH, bundle_dir=bundle_dir,
                             ledger_path=ledger, draws=draws, log=log)


def worker(phase, repo, bundle_dir, *, synthetic_rows=None, again=None):
    repo = Path(repo)
    real = synthetic_rows is None
    if real:
        root, _ = models.check_environment()
        if _inside(repo, root) or _inside(root, repo):
            raise ScorerRefusal("The data root and scoring checkout must be separate")
    models.check_amendment_pins()
    if phase == "score" and real:
        return score_devtest(RealInputs(root), repo=repo, bundle_dir=bundle_dir, ledger_path=repo / LEDGER_PATH,
                             cache_root=repo / CACHE_PATH, report_path=repo / REPORT_PATH, again=again, real=True)
    if phase not in ("smoke", "validation"):
        raise ScorerRefusal("Unknown preflight phase")
    bundles = check_s1(repo, bundle_dir, real=real, report_path=repo / REPORT_PATH)["bundles"]
    loaded = smoke_bundles(bundles)
    if phase == "validation":
        frame, x = (validation_side(root) if real else
                    trainer.SyntheticInputs(rows=synthetic_rows).load_validation("A"))
        validate_a(bundles, loaded, frame, x, print)
    print(f"Preflight passed for all {len(loaded)} bundles ({phase})", flush=True)


def fresh_worker(phase, repo, bundle_dir, **options):
    # Set native-library configuration in the environment of a fresh interpreter, before imports.
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
               VECLIB_MAXIMUM_THREADS="1", PYTHONUNBUFFERED="1")
    launch = ("import json, runpy, sys; worker = runpy.run_path(sys.argv[1])['worker']; "
              "worker(*sys.argv[2:5], **json.loads(sys.argv[5]))")
    result = subprocess.run([sys.executable, "-c", launch, str(Path(__file__).resolve()), phase,
                             str(repo), str(bundle_dir), json.dumps(options)], env=env)
    if result.returncode:
        raise ScorerRefusal(f"{phase} worker exited {result.returncode}")


def run_real(bundle_dir, again, draws, *, preflight_only=False):
    registered_bootstrap(draws, splits.SEED)
    models.check_environment()  # actionable CLI refusal before starting a subprocess
    if preflight_only:
        fresh_worker("validation", ROOT, bundle_dir)
        return
    check_s2(ROOT / LEDGER_PATH, again)
    fresh_worker("smoke", ROOT, bundle_dir)
    fresh_worker("score", ROOT, bundle_dir, again=again)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--real", action="store_true", help="the one-shot real dev-test run (needs SHIELD_APK_DATA_ROOT)")
    mode.add_argument("--synthetic", action="store_true", help="synthetic bundles, data, repository and report in --out")
    parser.add_argument("--preflight-only", action="store_true", help="smoke all bundles and verify A validation only")
    parser.add_argument("--publish-only", action="store_true", help="recover the latest completed report and sidecar")
    parser.add_argument("--seed", type=int, default=splits.SEED)
    parser.add_argument("--out", help="--synthetic output folder (outside the repository)")
    parser.add_argument("--bundles", default=str(ROOT / BUNDLES_PATH), help="folder with the locked bundles (--real)")
    parser.add_argument("--again", metavar="REASON", help="S2: score again, with a written reason (a new ledger line)")
    parser.add_argument("--draws", type=int, default=2000)
    parser.add_argument("--rows", type=int, default=600, help="--synthetic size")
    args = parser.parse_args(argv)
    if args.synthetic and not args.out:
        parser.error("--synthetic needs --out")
    if not any((args.real, args.synthetic, args.preflight_only, args.publish_only)):
        parser.error("choose --real, --synthetic, --preflight-only or --publish-only")
    if args.preflight_only and args.publish_only or args.again is not None and (args.preflight_only or args.publish_only):
        parser.error("preflight and publication recovery each run independently")
    try:
        if models.HOLDOUT_ENV in os.environ:
            raise ScorerRefusal(f"{models.HOLDOUT_ENV} is set (K2)")
        if not args.synthetic:
            registered_bootstrap(args.draws, args.seed)
        elif args.seed != splits.SEED:
            raise ScorerRefusal("Synthetic bootstrap also uses seed 20261122")
        result = None
        if args.publish_only or args.synthetic and args.preflight_only:
            repo, bundles = ROOT, args.bundles
            if args.synthetic:
                if os.environ.get(splits.DATA_ROOT_ENV) or _inside(args.out, ROOT):
                    raise ScorerRefusal("Synthetic output must be outside the repository with the data root unset")
                repo, bundles = Path(args.out) / "repo", Path(args.out) / "models"
                if args.preflight_only:
                    repo, bundles = build_synthetic_env(args.out, args.rows, print)
            if args.publish_only:
                result = recover_publication(repo, bundles, args.draws, real=not args.synthetic)
            else:
                fresh_worker("validation", repo, bundles, synthetic_rows=args.rows)
        elif args.synthetic:
            result = run_synthetic(args.out, args.rows, args.draws, args.again)
        else:
            result = run_real(args.bundles, args.again, args.draws, preflight_only=args.preflight_only)
    except (models.HarnessError, models.ForbiddenRead, splits.DataRootError, ValueError, OSError) as error:
        print("REFUSED:", error)
        return 1
    if result:
        print(f"Done: ledger line {result['entry']['id']}, cache {result['cache_dir']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
