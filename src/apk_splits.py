"""Offline KronoDroid benchmark membership. No permission features or predictions."""
import hashlib
import io
import os
from pathlib import Path
import random
import re
from zipfile import ZipFile

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
PREREG = ROOT / "docs/plans/apk_benchmark_prereg_v1.md"
# The git-ignored KronoDroid data lives only in the main checkout (Lv5 design OD16). It is found
# through this variable alone: an absolute path to a checkout holding both directories below.
DATA_ROOT_ENV = "SHIELD_APK_DATA_ROOT"
KRONODROID_DIR = "data/reference/apk_kronodroid"
BENCHMARK_DIR = "data/reference/apk_benchmark/v1"
SEED = 20261122
SIDES = ("train", "validation", "dev_test", "final_holdout")
FILES = ("real_malware_v1", "real_legitimate_v1")
NAMES = (*SIDES, *("time_" + side for side in SIDES[:3]))
PREREG_SOURCES = {"real_malware_v1": "Malware", "real_legitimate_v1": "Benign"}


class DataRootError(RuntimeError):
    """SHIELD_APK_DATA_ROOT is unset, relative, or does not hold the KronoDroid data."""


def data_root(environ=None):
    """The data root from SHIELD_APK_DATA_ROOT. There is no fallback search."""
    value = (os.environ if environ is None else environ).get(DATA_ROOT_ENV)
    if not value:
        raise DataRootError(f"{DATA_ROOT_ENV} is not set; set it to the absolute path of the checkout "
                            f"that holds {KRONODROID_DIR}/ and {BENCHMARK_DIR}/ (no fallback search)")
    root = Path(value)
    if not root.is_absolute():
        raise DataRootError(f"{DATA_ROOT_ENV} must be an absolute path")
    for sub in (KRONODROID_DIR, BENCHMARK_DIR):
        if not (root / sub).is_dir():
            raise DataRootError(f"{DATA_ROOT_ENV} does not hold {sub}/")
    return root


class _Unresolved:
    """Stands in for a data directory while the data root is unusable. `exists()` is False, so a
    data-dependent check can skip; any path use raises the data-root error instead of guessing."""

    def __init__(self, reason):
        self.reason = reason

    def exists(self):
        return False

    def __truediv__(self, other):
        raise DataRootError(self.reason)

    def __fspath__(self):
        raise DataRootError(self.reason)

    def __repr__(self):
        return f"<unresolved: {self.reason}>"


def use_data_root(environ=None):
    """Resolve INPUT and OUTPUT from the variable now. Strict: raises DataRootError."""
    global INPUT, OUTPUT
    root = data_root(environ)
    INPUT, OUTPUT = root / KRONODROID_DIR, root / BENCHMARK_DIR
    return root


try:
    use_data_root()
except DataRootError as error:
    INPUT = OUTPUT = _Unresolved(str(error))


def prereg_source_digests(text=None):
    """The ZIP and CSV digests of each source, from the tracked pre-registration (P:26-29)."""
    text = PREREG.read_text() if text is None else text
    digests = {}
    for name, label in PREREG_SOURCES.items():
        found = re.findall(r"^\| " + label + r" \| `([0-9a-f]{64})` \| `([0-9a-f]{64})` \|$",
                           text, re.MULTILINE)
        if len(found) != 1:
            raise ValueError("Missing or ambiguous pre-registered source digest")
        digests[name] = found[0]
    return digests


def read_source(name):
    """The raw source CSV bytes, checked against data/sources.yaml and the pre-registration."""
    source = {entry["name"]: entry for entry in yaml.safe_load(
        (ROOT / "data/sources.yaml").read_text())}["kronodroid_" + name]
    zip_digest, csv_digest = prereg_source_digests()[name]
    archive = (INPUT / (name + ".zip")).read_bytes()
    if not hashlib.sha256(archive).hexdigest() == source["sha256"] == zip_digest:
        raise ValueError("Unexpected source archive digest")
    with ZipFile(io.BytesIO(archive)) as zipped:
        raw = zipped.read(source["member"])
    if not hashlib.sha256(raw).hexdigest() == source["csv_sha256"] == csv_digest:
        raise ValueError("Unexpected source CSV digest")
    return source["member"], raw


def read_definite():
    frames = []
    for name in FILES:
        member, raw = read_source(name)
        frame = pd.read_csv(io.BytesIO(raw), dtype=str, keep_default_na=False, usecols=[
            "MalFamily", "Package", "Detection_Ratio", "HighestModDate"])
        frame["file"] = member
        frame["row_index"] = frame.index
        frame["label"] = int(name == FILES[0])
        ratio = pd.to_numeric(frame.Detection_Ratio, errors="coerce")
        if name == FILES[0]:
            definite = ratio.gt(0) & frame.MalFamily.ne("")
        else:
            definite = ratio.eq(0)
            frame["MalFamily"] = ""
        frames.append(frame[definite])
    return pd.concat(frames, ignore_index=True)


def initial_family_draw(rows, seed=SEED):
    rng = random.Random(seed)
    assignments = pd.Series(index=rows.index, dtype=object)
    malware = rows[rows.label.eq(1)]
    sizes = malware.MalFamily.value_counts()
    units = sorted(sizes.index[sizes.between(20, 1500)])
    rng.shuffle(units)
    mapping = {}
    counts = dict.fromkeys(SIDES[1:], 0)
    totals = counts.copy()
    pending = list(reversed(SIDES[1:]))
    for unit in units:
        side = pending.pop(0)
        mapping[unit] = side
        counts[side] += 1
        totals[side] += min(400, sizes[unit])
        if counts[side] < 15 or totals[side] < 2500:
            pending.append(side)
        if not pending:
            break
    if pending:
        raise ValueError("Too few eligible families for family split")
    assignments.loc[malware.index] = malware.MalFamily.map(mapping).fillna("train")
    remaining = iter(units[len(mapping):])
    benign = rows[rows.label.eq(0)]
    sizes = benign.Package.value_counts()
    units = sorted(sizes.index)
    rng.shuffle(units)
    mapping = {}
    for side in reversed(SIDES[1:]):
        count = 0
        while 10 * count < len(benign):
            unit = units.pop()
            mapping[unit] = side
            count += sizes[unit]
    assignments.loc[benign.index] = benign.Package.map(mapping).fillna("train")
    return assignments, remaining


def cap_families(rows, assignments, seed=SEED):
    rng = random.Random(seed)
    capped = assignments.copy()
    evaluation = rows.loc[rows.label.eq(1) & assignments.reindex(rows.index).ne("train")]
    for _, family in evaluation.groupby("MalFamily", sort=True):
        if len(family) > 400:
            indices = family.sort_values(["file", "row_index"]).index.tolist()
            capped.loc[rng.sample(indices, len(indices) - 400)] = None
    return capped


def deduplicate(rows, assignments, priority=SIDES):
    counts = pd.crosstab(rows.Package, assignments).reindex(columns=priority, fill_value=0)
    winners = counts.idxmax(axis=1)
    return assignments.where(rows.Package.map(winners).eq(assignments))


def check_family(rows, before, after, *, allow_short=False):
    original = pd.crosstab(before, rows.label).reindex(index=SIDES, columns=[0, 1], fill_value=0)
    kept = pd.crosstab(after, rows.label).reindex_like(original).fillna(0)
    for side in SIDES[1:]:
        if (10 * kept.at[side, 1] < 7 * original.at[side, 1]
                or (not allow_short and kept.at[side, 1] < 2500) or kept.at[side, 0] < 2000):
            raise ValueError("Family split removal gate failed on " + side)
    malware = rows.label.eq(1)
    for side in SIDES[1:]:
        if not allow_short and rows.loc[malware & after.eq(side), "MalFamily"].nunique() < 15:
            raise ValueError("Too few retained families on " + side)
    if 4 * after[malware].isna().sum() > malware.sum():
        raise ValueError("Total dropped malware exceeds 25%")
    if kept.at["train", 1] <= 0 or (kept[0] <= 0).any():
        raise ValueError("Missing class on family split")
    if (original[0] / original[0].sum() - [0.7, 0.1, 0.1, 0.1]).abs().max() > 0.02:
        raise ValueError("Benign allocation outside tolerance")
    if after.groupby(rows.Package).nunique().gt(1).any():
        raise ValueError("Package crosses sides")
    malware = rows.label.eq(1)
    if after[malware].groupby(rows.loc[malware, "MalFamily"]).nunique().gt(1).any():
        raise ValueError("Family crosses sides")


def draw_family_split(rows, seed=SEED):
    initial, remaining = initial_family_draw(rows, seed)
    capped = cap_families(rows, initial, seed)
    extra = dict.fromkeys(SIDES[1:], 0)
    order = list(reversed(SIDES[1:]))
    next_side = 0
    while True:
        family = deduplicate(rows, capped)
        check_family(rows, capped, family, allow_short=True)
        malware = rows[rows.label.eq(1)].assign(side=family)
        counts = malware.groupby("side").MalFamily.agg(["size", "nunique"])
        short = counts.reindex(order, fill_value=0)
        short = short.index[(short["size"] < 2500) | (short["nunique"] < 15)]
        if short.empty:
            return initial, capped, family, extra
        unit = next(remaining, None)
        if unit is None:
            raise ValueError("Eligible families exhausted before retained targets")
        while order[next_side] not in short:
            next_side = (next_side + 1) % len(order)
        side = order[next_side]
        next_side = (next_side + 1) % len(order)
        indices = malware.index[malware.MalFamily.eq(unit)]
        initial.loc[indices] = side
        capped.loc[indices] = cap_families(rows.loc[indices], initial.loc[indices], seed)
        extra[side] += 1


def time_sides(rows):
    raw = rows.HighestModDate
    parsed = pd.to_datetime(raw, format="%m/%d/%Y", errors="coerce")
    parsed = parsed.fillna(pd.to_datetime(raw, format="%Y-%m-%d", errors="coerce"))
    valid = parsed.between("2008-01-01", "2020-12-31")
    dates = parsed[valid].groupby(rows.Package).agg(["min", "max"])
    ordered = dates["min"].sort_values()
    validation, dev_test = [ordered.iloc[len(ordered) * q // 100] for q in (65, 80)]

    def assign(date):
        return pd.Series("train", index=date.index).mask(
            date.ge(validation), "validation").mask(date.ge(dev_test), "dev_test")

    earliest = assign(dates["min"])
    retained = earliest.where(earliest.eq(assign(dates["max"])))
    sides = rows.Package.map(retained).where(valid)
    if sides.groupby(rows.Package).nunique().gt(1).any():
        raise ValueError("Package crosses time cut")
    return sides, (validation, dev_test)


def build(rows, seed=SEED):
    if rows.Package.eq("").any() or rows.duplicated(["file", "row_index"]).any():
        raise ValueError("Missing package or nonunique row key")
    _, _, family, _ = draw_family_split(rows, seed)
    temporal, _ = time_sides(rows[~family.eq("final_holdout")])
    output = {}
    for prefix, sides, groups in [
        ("", family, ("p:" + rows.Package).where(rows.label.eq(0), "f:" + rows.MalFamily)),
        ("time_", temporal, rows.Package),
    ]:
        frame = rows[["file", "row_index"]].assign(
            side=sides, group_id=pd.factorize(groups, sort=True)[0])
        for side, part in frame.groupby("side"):
            output[prefix + side] = part.sort_values(["file", "row_index"])
    families = rows[rows.label.eq(1)].assign(side=family)
    output["families"] = families.groupby(["MalFamily", "side"]).size().reset_index(name="rows")
    return output


def load_split(name, reason=None):
    if name not in NAMES:
        raise ValueError("Unknown split")
    if name == "final_holdout" and (os.environ.get("SHIELD_APK_FINAL_HOLDOUT") != "1"
                                    or not isinstance(reason, str) or not reason.strip()):
        raise PermissionError("Level 7 flag and written reason required")
    frame = _verified_membership(name)
    if name.startswith("time_"):
        protected = _verified_membership("final_holdout")
        if not frame.merge(protected, on=["file", "row_index"]).empty:
            raise ValueError("Time split contains a protected final-holdout key")
    return frame


def _verified_membership(name):
    expected = re.findall(r"^\| `" + re.escape(name) + r"\.csv` \| `([0-9a-f]{64})` \|$",
                          PREREG.read_text(), re.MULTILINE)
    if len(expected) != 1:
        raise ValueError("Missing or ambiguous pre-registered digest")
    raw = (OUTPUT / (name + ".csv")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected[0]:
        raise ValueError("Split digest mismatch")
    return pd.read_csv(io.BytesIO(raw))


def write_build(directory, seed=SEED):
    """Publish a complete new directory. An existing freeze is never overwritten."""
    from tempfile import TemporaryDirectory

    directory = Path(directory)
    result = build(read_definite(), seed)
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent) as scratch:
        stage = Path(scratch) / "v1"
        stage.mkdir()
        digests = {}
        for name, frame in result.items():
            raw = frame.to_csv(index=False, lineterminator="\n").encode("utf-8")
            (stage / (name + ".csv")).write_bytes(raw)
            digests[name] = hashlib.sha256(raw).hexdigest()
        if directory.exists():
            raise FileExistsError("Benchmark destination already exists")
        stage.rename(directory)
    return digests
