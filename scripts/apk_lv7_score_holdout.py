#!/usr/bin/env python3
"""Owner-operated, offline evaluation of the registered APK family holdout."""
import sys
import os

SAFETY_ENV = "SHIELD_APK_FINAL_HOLDOUT"
PYTHON_FLAGS = ("-I", "-B", "-S")

if __name__ == "__main__":
    if SAFETY_ENV in os.environ:
        sys.exit("S3 entry inherited-authorization")
    if not (sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site):
        sys.exit("S1 entry use-the-pinned-python-with--I--B--S")

import argparse
from contextlib import contextmanager
import csv
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
import errno
import fcntl
import hashlib
import importlib.metadata
import importlib.util
import io
import json
import math
from pathlib import Path, PurePosixPath
import platform
import pwd
import re
import shutil
import stat
import struct
import subprocess
import tempfile
import unicodedata
from zoneinfo import ZoneInfo


ROOT = Path("/Users/kiyo/scam-project")
TAG = "apk-candidate-v1"
SCRIPT = "scripts/apk_lv7_score_holdout.py"
LV5_SCRIPT = "scripts/apk_lv5_score_devtest.py"
MANIFEST = "reports/apk_candidate_v1_manifest.json"
CHECKSUMS = "reports/apk_candidate_v1_files.sha256"
EVIDENCE = "reports/apk_candidate_v1_evidence/"
LEDGER = "reports/apk_eval_ledger.md"
REPORT = "reports/apk_eval_v1.md"
FREEZE = "reports/apk_lv5_freeze.md"
LV5_LEDGER = "reports/apk_devtest_ledger.md"
REGISTRATION = "docs/plans/apk_benchmark_prereg_v1.md"
AMENDMENT = "docs/plans/apk_benchmark_prereg_v1_amendment_1.md"
BUNDLE_DIR = "models/apk/lv5"
INSTALL = "models/apk/permission_model_v2"
SOURCE_DIR = "data/reference/apk_kronodroid"
MEMBERSHIP_DIR = "data/reference/apk_benchmark/v1"
B_CACHE = "data/reference/apk_benchmark/cache_lv5/run_0001"
CACHE_ROOT = "data/reference/apk_benchmark/cache_lv7"
HOLDOUT = f"{MEMBERSHIP_DIR}/final_holdout.csv"
DATA_ENV = "SHIELD_APK_DATA_ROOT"
FIRST_REASON = "First assessment of the frozen apk-candidate-v1 on the registered A family holdout"
IST = ZoneInfo("Asia/Kolkata")
SCHEDULE_PATH = "src/shield/apps/apk_lv7_schedule.json"
SCHEDULE_SHA = "64becd5018cee742d7601693bdf224f9931220526ebf133f4c0e298faad1c699"
SEED, DRAWS, DEADLINE = 20261122, 2000, 900
WIDTH = 166
THREAD_CAPS = dict.fromkeys(("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
                            "VECLIB_MAXIMUM_THREADS"), "1")
LIBRARIES = {"lightgbm": "4.7.0", "scikit-learn": "1.9.1", "skops": "0.16.0",
             "numpy": "2.5.3", "pandas": "3.0.6", "threadpoolctl": "3.7.0"}
NAMES = ("lr", "hgb", "lightgbm", "baseline_count", "baseline_recipe")
ALL_STEMS = tuple(f"{p}_{name}" for p in "AB" for name in NAMES)
A_STEMS = ("A_lightgbm", "A_baseline_count", "A_baseline_recipe")
B_STEMS = tuple(f"B_{name}" for name in NAMES)
A_CUTOFFS = {s: dict(zip(("5%", "1%", "best_f1"), cuts)) for s, cuts in zip(A_STEMS, (
    (-0.41229120681306813, 2.2289931490907358, -1.1193580359482234),
    (1.832069004907873, 5.854511666473546, -0.7276672342702817),
    (0.41555109061599804, 3.1155620575071277, -0.42338354944145173),
))}
MEMBERSHIPS = ("train", "validation", "dev_test", "final_holdout", "time_train",
               "time_validation", "time_dev_test", "families")
NO_PREFLIGHT_OPEN = {f"{MEMBERSHIP_DIR}/{s}.csv" for s in ("final_holdout", "dev_test", "time_dev_test")}
PROTECTED_MEMBERSHIPS = {PurePosixPath(name).parts for name in NO_PREFLIGHT_OPEN}
MEMBERSHIP_DEPTH = len(PurePosixPath(HOLDOUT).parts)
SOURCES = {"real_malware_v1.csv": 1, "real_legitimate_v1.csv": 0}
ARCHIVES = {f"{SOURCE_DIR}/{Path(member).stem}.zip" for member in SOURCES}
HELPERS = {"apk_models": "src/apk_models.py", "apk_lv5_train": "src/apk_lv5_train.py",
           "apk_splits": "src/apk_splits.py"}
MODULES = {**HELPERS, "shield.apps.features_v2": "src/shield/apps/features_v2.py",
           "shield.apps.permission_model": "src/shield/apps/permission_model.py"}
RECIPE_SHA = "d912eda09b044d94bef44b4c64a42f233fad2e33e0f7049e054d4dc5383ce21e"
HOLDOUT_SHA = "62dea32bcdfe338479231eaefe60b2c25b5bf64e99ca0f7c031c5c72d04d920f"
TIME_SHA = "ce0663036f89b970d823db8944493d8e054b8082f6a2e34c2480c7ae00db8fbd"
B_MANIFEST_SHA = "876a31833c0ec024b92a6d2f8044359dca47c9000d7f9bca1941fffdd9e425a4"
B_SNAPSHOT_SHA = "bed2ba735c61c08b5bcb27f89a2e5f3f7edd86bfb6881515dad8b34354c28c48"
B_COMMIT = "df13740713d5b9a0d019628499cfb139289d4daa"
B_SCORER_SHA = "0c8254f85891ae71218d84906d4b3c31c587a7ce383739aa7db68cb37b0e54af"
FREEZE_SHA = "ca03d8a050ca62a5bfcc518c334d7a4344ee5099988de3c6be5283d98a83bec8"
ACCEPT_SHA = "ba2743c3f5e729079663f57345896a267ebf02d37dd6ada715620dabf5848755"
DEVIATION = "077619af7664a137819f63ed1cfb88162b5f8d9f"
A_COUNTS = {"rows": 5829, "malware": 2651, "benign": 3178, "malware_families": 24}
B_COUNTS = {"rows": 14821, "malware": 11159, "benign": 3662, "packages": 10085}
ROW_COLUMNS = ("file", "row_index", "label", "group_id", "count", "novel")
A_PAYLOAD = {"rows_A.csv", *(f"scores_{s}.csv" for s in A_STEMS)}
B_FILES = {"manifest.json", "rows_A.csv", "rows_B.csv", *(f"scores_{s}.csv" for s in ALL_STEMS)}
A_FILES = {*A_PAYLOAD, "india.json", "manifest.json"}
NA = "—"
COLUMNS = ("id", "status", "kind", "previous_id", "reserved_utc", "finished_utc", "run_date_ist",
           "candidate_tag", "candidate_commit", "manifest_path", "manifest_sha256", "holdout_sha256",
           "identities", "settings", "authorization", "unlock_reason", "counts", "headline_outcome",
           "cache_path", "cache_sha256", "time_cache", "report_path", "rerun_reason")
SCAFFOLD = (
    "# APK final-holdout evaluation ledger\n\n"
    "Each durable reservation spends an attempt for the registered membership. A completed row binds "
    "a sealed local cache. Subsequent attempts require separate owner approval.\n\n"
    + "| " + " | ".join(COLUMNS) + " |\n" + "|" + "---|" * len(COLUMNS) + "\n"
).encode()
REPORT_HEADER = "# APK Level 7 evaluation v1\n\n"
CAP = 32 * 1024 * 1024
HEX = re.compile(r"[0-9a-f]{64}")
OID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
UINT = re.compile(r"0|[1-9][0-9]*")
MARKER = re.compile(r"attempt_([0-9]{4,})\.json")
TERMINAL = re.compile(r"result_([0-9]{4,})\.json")
SPENT_TAG = "apk-lv7-attempt-"
SPENT_FILE = re.compile(r"attempt_([0-9]{4,})\.spent")
MANIFEST_KEYS = {"schema_version", "candidate_tag", "product_commit", "freeze_utc", "owner", "dates",
                 "scope", "gates", "paths", "files", "absent", "excluded", "registration", "models",
                 "time_cache", "runtime", "evaluation"}


class Refusal(RuntimeError):
    """A diagnostic safe to print without row-level data."""

    def __init__(self, safeguard, phase, code):
        self.phase = phase
        self.code = code
        super().__init__(f"{safeguard} {phase} {code}")


def require(condition, safeguard, phase, code):
    if not condition:
        raise Refusal(safeguard, phase, code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def snapshot_digest(files):
    return sha("\n".join(f"{name}:{sha(files[name])}" for name in sorted(files)).encode())


def encode_json(value):
    return (json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False,
                       separators=(",", ":")) + "\n").encode()


def utf8(raw):
    require(b"\r" not in raw and raw.endswith(b"\n"), "S5", "decode", "invalid-line-endings")
    return raw.decode("utf-8")


def strict_json(raw):
    def object_pairs(pairs):
        value = dict(pairs)
        require(len(value) == len(pairs), "S5", "decode", "duplicate-key")
        return value

    def finite_decimal(text):
        number = float(text)
        require(math.isfinite(number), "S5", "decode", "nonfinite-number")
        return number

    return json.loads(utf8(raw), object_pairs_hook=object_pairs, parse_float=finite_decimal,
                      parse_constant=finite_decimal)


def reason_text(value):
    return (isinstance(value, str) and bool(value) and value == value.strip() and "|" not in value
            and all(not c.isspace() or c == " " for c in value)
            and all(not unicodedata.category(c).startswith("C") for c in value))


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def exact_number(left, right):
    return (number(left) and number(right) and struct.pack("!d", left) == struct.pack("!d", right))


def exact_cuts(left, right):
    return (left.keys() == right.keys()
            and all((value is None and right[key] is None) or exact_number(value, right[key])
                    for key, value in left.items()))


def utc(value):
    require(isinstance(value, str) and re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z", value), "S8", "date", "invalid-utc")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def iso(now):
    return now.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def now_utc():
    return datetime.now(timezone.utc)


def relpath(value):
    require(isinstance(value, str) and reason_text(value) and "\\" not in value,
            "S1", "paths", "invalid-relative-path")
    path = PurePosixPath(value)
    require(not path.is_absolute() and str(path) == value and ".." not in path.parts and path.parts
            and ".git" not in path.parts and not real_path(path),
            "S1", "paths", "path-escape")
    return value


def real_path(path):
    parts = tuple(part.casefold() for part in path.parts)
    return any((a, b) == ("data", "real") for a, b in zip(parts, parts[1:]))


def protected_membership(path):
    return tuple(part.casefold() for part in path.parts[-MEMBERSHIP_DEPTH:]) in PROTECTED_MEMBERSHIPS


def checked_stat(path, *, directory=False):
    """Reject lexical aliases, symlinks at any component and hard-linked files."""
    require(path.is_absolute() and ".." not in path.parts and not real_path(path),
            "S1", "paths", "noncanonical")
    for parent in reversed(path.parents):
        require(stat.S_ISDIR(parent.lstat().st_mode), "S1", "paths", "unsafe-parent")
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) if directory else
            stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "S1", "paths", "unsafe-input")
    return info


def same_inode(left, right):
    return (left.st_dev, left.st_ino) == (right.st_dev, right.st_ino)


def read_file(path, *, limit=CAP, expected=None, private=False):
    require(not protected_membership(path), "S3", "paths", "protected-membership")
    info = checked_stat(path)
    require(info.st_size <= limit and (expected is None or info.st_size == expected),
            "S1", "paths", "file-length")
    if private:
        require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o600,
                "S2", "state", "file-permissions")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        actual = os.fstat(stream.fileno())
        require(same_inode(actual, info) and actual.st_nlink == 1 and actual.st_size == info.st_size,
                "S1", "paths", "file-replaced")
        raw = stream.read(info.st_size + 1)
    require(len(raw) == info.st_size, "S1", "paths", "file-length")
    return raw


# Read the schedule with the standard library in the isolated entry point.
# Its byte pin applies before the candidate's inventory has been verified.
def load_schedule():
    raw = read_file(Path(__file__).resolve().parents[1] / SCHEDULE_PATH, limit=1024)
    require(sha(raw) == SCHEDULE_SHA, "S8", "date", "schedule-digest")
    return json.loads(raw)


_SCHEDULE = load_schedule()
CUTOFF_DAY = date.fromisoformat(_SCHEDULE["cutoff_day"])
FREEZE_DAY = date.fromisoformat(_SCHEDULE["freeze_day"])
CUTOFF = iso(datetime.combine(CUTOFF_DAY + timedelta(days=1), time(), IST))
FIRST = _SCHEDULE["first_day"]
FALLBACK = _SCHEDULE["fallback_day"]
SCHEDULE_DATES = {"timezone": IST.key, "cutoff_utc": CUTOFF,
                  "scheduled_first_date": FIRST, "fallback_first_date": FALLBACK}


def git(root, *args, phase="tag"):
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "GIT_OPTIONAL_LOCKS": "0",
           "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
           "GIT_NO_REPLACE_OBJECTS": "1", "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""}
    result = subprocess.run(["/usr/bin/git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", *args],
                            cwd=root, env=env, shell=False, capture_output=True)
    require(result.returncode == 0, "S1", phase, "git-refused")
    return result.stdout


def committed(root, commit, name):
    require(OID.fullmatch(commit), "S1", "tag", "invalid-commit")
    relative = relpath(name)
    require(not protected_membership(PurePosixPath(relative)), "S3", "paths", "protected-membership")
    return git(root, "cat-file", "blob", f"{commit}:{relative}")


def interpreter(root):
    return root / ".venv/bin/python"


def fixed_paths(root):
    return {"checkout": str(root), "data_root": str(root), "bundle_dir": BUNDLE_DIR,
            "source_dir": SOURCE_DIR, "membership_dir": MEMBERSHIP_DIR, "lv5_cache_dir": B_CACHE,
            "lv7_cache_root": CACHE_ROOT, "ledger": LEDGER, "report": REPORT, "checksums": CHECKSUMS}


@dataclass(frozen=True)
class Candidate:
    root: Path
    common: Path
    tag: str
    commit: str
    product: str
    digest: str
    manifest: dict
    tagged_at: datetime
    product_at: datetime

    @property
    def state(self):
        return self.common / "apk-lv7"

    @property
    def holdout(self):
        return self.manifest["registration"]["memberships"]["final_holdout"]

    def bytes(self, relative, *, limit=CAP):
        entry = self.manifest["files"][relpath(relative)]
        raw = read_file(self.root / relative, expected=entry["bytes"], limit=limit)
        require(sha(raw) == entry["sha256"], "S1", "inputs", "file-digest")
        return raw


def candidate(root, clock, *, env=os.environ, uid=os.getuid, tag=TAG, canonical=True, mode="preflight"):
    require(SAFETY_ENV not in env, "S3", "entry", "inherited-authorization")
    require((not canonical or root == ROOT) and env.get(DATA_ENV) == str(root),
            "S8", "entry", "checkout-or-data-root")
    require(git(root, "rev-parse", "--show-toplevel").decode().rstrip("\n") == str(root),
            "S8", "entry", "wrong-worktree")
    common = Path(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").decode().rstrip("\n"))
    checked_stat(common, directory=True)
    require(not canonical or common == root / ".git", "S8", "entry", "wrong-common-git-directory")
    ref = f"refs/tags/{tag}"
    obj = git(root, "cat-file", "tag", ref).decode("utf-8")
    tag_header, _, annotation = obj.partition("\n\n")
    lines = tag_header.splitlines()
    require(len(lines) == 4 and lines[0].startswith("object ") and lines[1] == "type commit"
            and lines[2] == f"tag {tag}" and lines[3].startswith("tagger "),
            "S1", "tag", "not-annotated-commit-tag")
    commit = lines[0].removeprefix("object ")
    require(OID.fullmatch(commit) and git(root, "rev-parse", "HEAD").decode().strip() == commit,
            "S1", "tag", "head-mismatch")
    raw = read_file(root / MANIFEST)
    digest = sha(raw)
    require(re.findall(r"^manifest-sha256(?: .*|)$", annotation, re.M) == [f"manifest-sha256 {digest}"]
            and raw == committed(root, commit, MANIFEST), "S1", "tag", "manifest-mismatch")
    manifest = strict_json(raw)
    require(manifest.keys() == MANIFEST_KEYS and type(manifest["schema_version"]) is int
            and manifest["schema_version"] == 1 and manifest["candidate_tag"] == tag,
            "S1", "tag", "manifest-schema")
    owner = manifest["owner"]
    require(owner == {"uid": uid(), "checkout": str(root)} and type(owner["uid"]) is int
            and (not canonical or Path.cwd() == root), "S8", "entry", "wrong-owner")
    product = manifest["product_commit"]
    topology = git(root, "rev-list", "--parents", "-n", "1", commit).decode().split()
    require(OID.fullmatch(product) and topology == [commit, product], "S1", "tag", "wrong-freeze-parent")
    changes = git(root, "diff", "--no-ext-diff", "--no-textconv", "--no-renames",
                  "--name-status", "-z", product, commit, "--").decode().split("\0")
    require(changes.pop() == "" and len(changes) % 2 == 0, "S1", "tag", "freeze-delta")
    changed = {name for status, name in zip(changes[::2], changes[1::2]) if status == "A"}
    require(len(changed) * 2 == len(changes)
            and {MANIFEST, CHECKSUMS, EVIDENCE + "merge_review.json"} <= changed
            and all(name in (MANIFEST, CHECKSUMS) or name.startswith(EVIDENCE) for name in changed),
            "S1", "tag", "freeze-delta")
    denied_git = ("data/real", MEMBERSHIP_DIR, SOURCE_DIR, B_CACHE, BUNDLE_DIR, INSTALL + ".lgbm.txt")
    require(not git(root, "ls-files", "-z", "--", *denied_git), "S3", "tag", "tracked-protected-path")
    if mode != "close":
        status = git(root, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=no",
                     "--", ":/", *(f":(exclude,top){name}" for name in denied_git))
        for line in filter(None, status.split(b"\0")):
            require(line[:3] == b" M " and line[3:].decode() in (LEDGER, REPORT),
                    "S1", "tag", "tracked-input-dirty")

    def epoch(rev):
        return datetime.fromtimestamp(int(git(root, "show", "-s", "--format=%ct", rev)), timezone.utc)

    found = Candidate(root, common, tag, commit, product, digest, manifest, epoch(commit), epoch(product))
    check_paths(found)
    if mode not in ("close", "publish"):
        date_basis(found, clock())
    if canonical:
        check_scope(found)
        require(found.holdout == HOLDOUT_SHA, "S1", "tag", "holdout-identity")
    return found


def check_scope(c):
    scope = c.manifest["scope"]
    require(set(scope) >= {"Lv4c", "Lv6a", "Lv6b", "Lv7b"}
            and all(re.fullmatch(r"Lv[0-9][a-z][0-9]?", key) for key in scope),
            "S1", "tag", "scope-registry")
    for name, entry in scope.items():
        if entry.keys() == {"merge_commit"}:
            merge = entry["merge_commit"]
            require(OID.fullmatch(merge), "S1", "tag", "scope-merge-commit")
            git(c.root, "merge-base", "--is-ancestor", merge, c.product)
        else:
            require(name != "Lv7b" and entry.keys() == {"exclusion_reason"}
                    and reason_text(entry["exclusion_reason"]), "S1", "tag", "scope-exclusion")


def date_basis(c, now):
    dates = c.manifest["dates"]
    require({key: dates[key] for key in SCHEDULE_DATES} == SCHEDULE_DATES,
            "S8", "date", "schedule-identity")
    cutoff, capture, build, freeze = map(utc, (CUTOFF, dates["cutoff_capture_utc"],
                                              dates["latest_build_finish_utc"], c.manifest["freeze_utc"]))
    day = lambda value: value.astimezone(IST).date()
    require(c.product_at <= capture < cutoff and day(capture) == CUTOFF_DAY
            and max(capture, c.product_at) <= build <= freeze <= c.tagged_at <= now
            and day(freeze) > max(day(build), day(c.product_at)), "S8", "date", "inconsistent-date-basis")
    require(day(freeze) == FREEZE_DAY, "S8", "date", "outside-freeze-day")
    return max(day(build), day(c.product_at), day(freeze), day(c.tagged_at))


def scoring_day(c, now):
    earliest = date_basis(c, now)
    today = now.astimezone(IST).date()
    require(today > earliest, "S8", "date", "same-day-or-future-build")
    return today.isoformat()


def check_paths(c):
    paths = c.manifest["paths"]
    fixed = fixed_paths(c.root)
    require(paths.keys() == fixed.keys() | {"checksums_sha256", "ledger_scaffold_sha256"}
            and all(paths[key] == value for key, value in fixed.items())
            and all(HEX.fullmatch(paths[key]) for key in ("checksums_sha256", "ledger_scaffold_sha256")),
            "S1", "paths", "fixed-paths")
    require(HEX.fullmatch(c.holdout), "S1", "paths", "holdout-digest")


def model_path(stem):
    return f"{BUNDLE_DIR}/{stem}" + (".lgbm.txt" if stem.endswith("_lightgbm") else ".skops")


def meta_path(stem):
    return f"{BUNDLE_DIR}/{stem}.meta.json"


def fit_paths():
    pairs = {p for s in ALL_STEMS for p in (model_path(s), meta_path(s))}
    extras = {"folds_A.csv", "folds_B.csv", "trials_lv5.json", "lv5a2_summary.json", "lv5a3_summary.json",
              *(f"cv_{side}_{kind}.json" for side in "AB" for kind in NAMES[:3])}
    return pairs | {p + ".sha256" for p in pairs} | {f"{BUNDLE_DIR}/{p}" for p in extras}


def essential_paths():
    return (fit_paths() | {f"{B_CACHE}/{p}" for p in B_FILES}
            | {f"{INSTALL}{ext}" for ext in (".lgbm.txt", ".meta.json", ".accept.json")}
            | ARCHIVES | {f"{MEMBERSHIP_DIR}/{p}.csv" for p in MEMBERSHIPS}
            | {SCRIPT, LV5_SCRIPT, *MODULES.values(), REGISTRATION, AMENDMENT, FREEZE, LV5_LEDGER,
               "data/sources.yaml", "requirements.txt", "src/shield/apps/features_v2_columns.json",
               EVIDENCE + "merge_review.json", *INDIA_MODULES, *WIRING_MODULES, *UPLOAD_MODULES})


def check_inventory(c, mode):
    m = c.manifest
    files = m["files"]
    absent, excluded = m["absent"], m["excluded"]
    excluded_demo = f"{BUNDLE_DIR}/lv5b_demo_checks.json"
    require(essential_paths() <= files.keys() and excluded_demo in excluded
            and not (files.keys() & absent.keys() or files.keys() & excluded.keys()
                     or absent.keys() & excluded.keys()), "S1", "inputs", "inventory-set")
    require(not ({MANIFEST, CHECKSUMS, LEDGER, REPORT} & files.keys())
            and not any(name.startswith(CACHE_ROOT + "/run_") for name in files),
            "S1", "inputs", "mutable-input")
    essential = essential_paths()
    folded = set()
    for name in (*files, *absent, *excluded):
        normalized = unicodedata.normalize("NFC", relpath(name)).casefold()
        require(normalized not in folded, "S1", "paths", "aliased-path")
        folded.add(normalized)
    for entry in excluded.values():
        require(entry.keys() == {"reason"} and reason_text(entry["reason"]), "S1", "inputs", "excluded-entry")
    for name, detail in absent.items():
        require(reason_text(detail), "S1", "inputs", "absent-entry")
        if mode == "admit":
            require(not os.path.lexists(c.root / name), "S1", "inputs", "absent-path-present")
    expected_list = "".join(f"{files[name]['sha256']}  {name}\n" for name in sorted(files)).encode()
    checks = read_file(c.root / CHECKSUMS)
    require(checks == expected_list == committed(c.root, c.commit, CHECKSUMS)
            and sha(checks) == m["paths"]["checksums_sha256"], "S1", "inputs", "checksums")
    if mode == "admit":
        checked_stat(c.root / BUNDLE_DIR, directory=True)
        present = {str(p.relative_to(c.root)) for p in (c.root / BUNDLE_DIR).iterdir()}
        require(present - {excluded_demo} == fit_paths(), "S1", "inputs", "fit-file-set")
    for name, entry in files.items():
        require(entry.keys() == {"sha256", "bytes", "git_status", "role", "required", "origin", "reader"}
                and HEX.fullmatch(entry["sha256"]) and type(entry["bytes"]) is int and entry["bytes"] >= 0
                and entry["git_status"] in ("tracked", "ignored")
                and entry["role"] in ("runtime", "evaluation", "fixture", "review", "historical")
                and type(entry["required"]) is bool and (name not in essential or entry["required"])
                and bool(entry["origin"]) and bool(entry["reader"]), "S1", "inputs", "inventory-entry")
        if name in NO_PREFLIGHT_OPEN:
            require(entry["git_status"] == "ignored", "S3", "inputs", "protected-input-tracked")
            if mode == "admit":
                info = checked_stat(c.root / name)
                require(info.st_size == entry["bytes"], "S1", "inputs", "membership-length")
            continue
        if mode == "publish" and (name.startswith(("data/reference/", "models/"))):
            continue
        if name.startswith(B_CACHE + "/"):
            require(entry["git_status"] == "ignored", "S7", "inputs", "cache-input-tracked")
            continue
        raw = c.bytes(name, limit=256 * 1024 * 1024 if name in ARCHIVES else CAP)
        if entry["git_status"] == "tracked":
            require(raw == committed(c.root, c.commit, name), "S1", "inputs", "tracked-blob")
        else:
            git(c.root, "check-ignore", "--", name, phase="inputs")
    review = strict_json(c.bytes(EVIDENCE + "merge_review.json"))
    require(all(review[key] == value for key, value in
                {"product_commit": c.product, "scope": m["scope"],
                 "cutoff_capture_utc": m["dates"]["cutoff_capture_utc"],
                 "latest_build_finish_utc": m["dates"]["latest_build_finish_utc"]}.items()),
            "S8", "date", "merge-review-mismatch")
    if mode == "admit":
        for stem in ALL_STEMS:
            for path in (model_path(stem), meta_path(stem)):
                raw = c.bytes(path + ".sha256")
                digest = files[path]["sha256"]
                require(raw in {f"{digest}  {Path(path).name}\n".encode(), f"{digest}  {path}\n".encode()},
                        "S1", "inputs", "sidecar-mismatch")


def read_table(raw, columns):
    text = utf8(raw)
    rows = csv.reader(io.StringIO(text, newline=""), strict=True)
    require(tuple(next(rows, ())) == columns, "S5", "cache", "csv-header")
    result = list(rows)
    require(all(len(row) == len(columns) for row in result), "S5", "cache", "csv-schema")
    return result


def row_counts(rows, side):
    malware = sum(row[2] for row in rows)
    counts = {"rows": len(rows), "malware": malware, "benign": len(rows) - malware}
    if side == "A":
        positives, negatives = ({r[3] for r in rows if r[2] == label} for label in (1, 0))
        require(not positives & negatives, "S5", "cache", "mixed-a-unit")
        counts.update(malware_families=len(positives), benign_packages=len(negatives))
    else:
        counts["packages"] = len({row[3] for row in rows})
    return counts


def parse_rows(raw, side, expected):
    rows = []
    keys = set()
    for member, *strings in read_table(raw, ROW_COLUMNS):
        require(member in SOURCES and all(UINT.fullmatch(s) for s in strings), "S5", "cache", "row-schema")
        index, label, group, count, novel = map(int, strings)
        key = (member, index)
        require(key not in keys and label == SOURCES[member] and novel in (0, 1) and count <= WIDTH,
                "S5", "cache", "row-values")
        keys.add(key)
        rows.append((member, index, label, group, count, novel))
    require(side != "A" or list(row[:2] for row in rows) == sorted(keys),
            "S5", "cache", "row-order")
    counts = row_counts(rows, side)
    require(all(counts.get(key) == value for key, value in expected.items()), "S5", "cache", "row-counts")
    return rows


def parse_scores(raw, n, *, canonical):
    rows = read_table(raw, ("score",))
    require(len(rows) == n, "S5", "cache", "score-count")
    values = []
    for (cell,) in rows:
        value = float(cell)
        require(math.isfinite(value) and (not canonical or repr(value) == cell),
                "S5", "cache", "score-value")
        values.append(value)
    return values


def encode_rows(rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(ROW_COLUMNS)
    writer.writerows(rows)
    return stream.getvalue().encode()


def encode_scores(scores):
    return ("score\n" + "".join(f"{float(value)!r}\n" for value in scores)).encode()


def directory_snapshot(directory, names, *, private=False, pinned_read=None):
    info = checked_stat(directory, directory=True)
    if private:
        require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700,
                "S5", "cache", "directory-permissions")
    require({p.name for p in directory.iterdir()} == names, "S5", "cache", "unexpected-file-set")
    read = pinned_read or (lambda name: read_file(directory / name, private=private))
    return {name: read(name) for name in sorted(names)}


@dataclass(frozen=True)
class Tables:
    rows: list
    scores: dict
    counts: dict


def read_tables(files, side, expected, stems):
    rows = parse_rows(files[f"rows_{side}.csv"], side, expected)
    scores = {stem: parse_scores(files[f"scores_{stem}.csv"], len(rows), canonical=True) for stem in stems}
    return Tables(rows, scores, row_counts(rows, side))


def source_pins(c, freeze):
    r = c.manifest["registration"]
    prereg, amendment = c.bytes(REGISTRATION), c.bytes(AMENDMENT)
    provenance = freeze["provenance"]
    recipe = r["recipe_sha256"]
    require(r["prereg_sha256"] == provenance["prereg_sha256"] == sha(prereg)
            and r["amendment_sha256"] == provenance["amendment_sha256"] == sha(amendment)
            and recipe == RECIPE_SHA == provenance["recipe"]["hash"]
            and r["class_order"] == [0, 1], "S1", "inputs", "registration")
    matches = re.findall(r"^\| `([a-z_]+)\.csv` \| `([0-9a-f]{64})` \|$", prereg.decode(), re.M)
    require(len(matches) == len(MEMBERSHIPS) and dict(matches).keys() == set(MEMBERSHIPS)
            and dict(matches) == r["memberships"] == provenance["membership_sha256"]
            and r["memberships"]["time_dev_test"] == TIME_SHA,
            "S1", "inputs", "membership-pin")
    for name, digest in matches:
        require(c.manifest["files"][f"{MEMBERSHIP_DIR}/{name}.csv"]["sha256"] == digest,
                "S1", "inputs", "membership-checksum")
    archives = re.findall(r"^\| (Malware|Benign) \| `([0-9a-f]{64})` \| `([0-9a-f]{64})` \|$",
                          prereg.decode(), re.M)
    prefix = {"Malware": "real_malware_v1", "Benign": "real_legitimate_v1"}
    require(len(archives) == len(ARCHIVES) and {label for label, *_ in archives} == prefix.keys(),
            "S1", "inputs", "archive-registration")
    for label, archive, member in archives:
        name = prefix[label]
        path = f"{SOURCE_DIR}/{name}.zip"
        require(r["archives"][path] == {"sha256": archive, "member": f"{name}.csv", "member_sha256": member}
                and c.manifest["files"][path]["sha256"] == archive, "S1", "inputs", "archive-pins")
    require(r["archives"].keys() == ARCHIVES, "S1", "inputs", "archive-set")
    fit_pins = dict(re.findall(
        r"^\| `(models/apk/lv5/(?:folds_[AB]\.csv|trials_lv5\.json))` \| `([0-9a-f]{64})`", amendment.decode(), re.M))
    require(len(fit_pins) == 3, "S1", "inputs", "frozen-fit-set")
    for path, digest in fit_pins.items():
        require(c.manifest["files"][path]["sha256"] == digest,
                "S1", "inputs", "training-provenance")


def lv5_freeze(c, helper):
    raw = c.bytes(FREEZE)
    require(sha(raw) == FREEZE_SHA and raw == committed(c.root, B_COMMIT, FREEZE),
            "S1", "inputs", "locked-freeze")
    freeze = helper.parse_freeze(raw.decode(), real=True)
    require(freeze["designated"] == "lightgbm", "S1", "inputs", "locked-designation")
    points = re.findall(r"^\| ([AB])/([a-z_]+) \| (1%|5%) \| ([^| ]+) \|", raw.decode(), re.M)
    require(len(points) == 20 and len({(s, n, p) for s, n, p, _ in points}) == 20,
            "S1", "inputs", "freeze-operating-points")
    freeze["cutoffs"] = {stem: {"best_f1": freeze["best_f1"][stem[2:]] if stem[0] == "A" else None}
                         for stem in ALL_STEMS}
    for side, name, point, value in points:
        freeze["cutoffs"][f"{side}_{name}"][point] = float(value)
    return freeze


def model_specs(c, freeze):
    models = c.manifest["models"]
    require(models.keys() == {"bundles", "installed", "lv5_freeze_sha256", "lv5_ledger"},
            "S1", "inputs", "model-schema")
    specs = models["bundles"]
    require(specs.keys() == set(ALL_STEMS) and models["lv5_freeze_sha256"] == FREEZE_SHA
            and models["lv5_ledger"] == LV5_LEDGER, "S1", "inputs", "model-set")
    for stem in ALL_STEMS:
        spec = specs[stem]
        locked = freeze["bundles"][stem]
        name = stem[2:]
        library = "lightgbm" if name == "lightgbm" else "scikit-learn"
        expected = {"protocol": stem[0], "name": name,
                    "split": "final_holdout" if stem in A_STEMS else (
                        "time_dev_test" if stem[0] == "B" else "dev_test"),
                    "model_path": model_path(stem), "meta_path": meta_path(stem),
                    "model_sha256": locked["model_sha256"], "meta_sha256": locked["meta_sha256"],
                    "library": library, "library_version": LIBRARIES[library],
                    "app_eligible": stem == "A_lightgbm", "final_holdout_eligible": stem in A_STEMS}
        require(spec.keys() == expected.keys() | {"score", "thresholds", "platt"}
                and all(spec[k] == v and type(spec[k]) is type(v) for k, v in expected.items())
                and locked["app_eligible"] is expected["app_eligible"]
                and locked["final_holdout_eligible"] is expected["final_holdout_eligible"]
                and exact_cuts(freeze["cutoffs"][stem], spec["thresholds"])
                and spec["platt"].keys() == {"a", "b"} and all(map(number, spec["platt"].values()))
                and isinstance(spec["score"], str) and spec["score"].startswith("raw margin (log-odds) for class 1: "),
                "S1", "inputs", "model-identity")
        pins = c.manifest["files"]
        require(pins[spec["model_path"]]["sha256"] == spec["model_sha256"]
                and pins[spec["model_path"]]["bytes"] == locked["bytes"]
                and pins[spec["meta_path"]]["sha256"] == spec["meta_sha256"]
                and (stem not in A_STEMS or exact_cuts(spec["thresholds"], A_CUTOFFS[stem])),
                "S1", "inputs", "model-pins")
    shipped = specs["A_lightgbm"]
    installed = {"model_sha256": shipped["model_sha256"], "meta_sha256": shipped["meta_sha256"],
                 "accept_sha256": ACCEPT_SHA, "operating_point": "5%", "gate_passed": False,
                 "deviation_commit": DEVIATION}
    require(models["installed"] == installed, "S1", "inputs", "installed-pins")
    for suffix, digest in ((".lgbm.txt", shipped["model_sha256"]), (".meta.json", shipped["meta_sha256"]),
                           (".accept.json", ACCEPT_SHA)):
        require(c.manifest["files"][INSTALL + suffix]["sha256"] == digest,
                "S1", "inputs", "installed-triple")
    return specs


def validate_metadata(stem, spec, meta, recipe, pm):
    name = stem[2:]
    model_type = "lr" if name.startswith("baseline_") else name
    expected = {"protocol": stem[0], "locked_name": name, "model_type": model_type,
                "model_format": "lightgbm-text" if model_type == "lightgbm" else "skops",
                "model_sha256": spec["model_sha256"], "score": spec["score"],
                "library": spec["library"], "library_version": spec["library_version"],
                "app_eligible": spec["app_eligible"], "final_holdout_eligible": spec["final_holdout_eligible"],
                "positive_class": {"malware": 1}, "eligibility": {"min_set_bits": 2, "max_declarations": 4096},
                "input": "count of recipe bits" if name == "baseline_count" else "recipe bits",
                "recipe": {"version": recipe.RECIPE_VERSION, "hash": RECIPE_SHA,
                           "names": list(recipe.NAMES),
                           "full_names": [feature["full_name"] for feature in recipe.FEATURES]}}
    require(len(recipe.NAMES) == WIDTH and recipe.RECIPE_HASH == RECIPE_SHA
            and all(meta[k] == v and type(meta[k]) is type(v) for k, v in expected.items())
            and type(meta["positive_class"]["malware"]) is int,
            "S1", "metadata", "bundle-metadata-identity")
    decision = meta["decision"]
    side = "validation" if stem[0] == "A" else "time_validation"
    require(decision["validation_side"] == side, "S1", "metadata", "validation-side")
    for point, cut in spec["thresholds"].items():
        if cut is None:
            require(point == "best_f1" and decision["threshold_raw"] is None,
                    "S1", "metadata", "unexpected-b-best-f1")
        else:
            require(exact_number(cut, pm.locked_threshold(decision, point)),
                    "S1", "metadata", "cutoff-mismatch")
    require(all(exact_number(value, meta["calibration"][key]) for key, value in spec["platt"].items()),
            "S1", "metadata", "platt-mismatch")
    require(meta["provenance"]["recipe"]["hash"] == RECIPE_SHA
            and meta["provenance"]["membership_sha256"]["time_dev_test"] == TIME_SHA,
            "S1", "metadata", "bundle-provenance")


def bundle_buffer(c, stem, spec, helper):
    raw = c.bytes(spec["model_path"], limit=helper.pm.MODEL_CAP)
    meta = strict_json(c.bytes(spec["meta_path"], limit=helper.pm.METADATA_CAP))
    validate_metadata(stem, spec, meta, helper.recipe, helper.pm)
    return {"stem": stem, "name": spec["name"], "protocol": spec["protocol"],
            "raw": raw, "meta": meta, "thresholds": spec["thresholds"]}


def lv5_reference():
    return {"ledger_id": 1, "path": B_CACHE, "manifest_sha256": B_MANIFEST_SHA,
            "snapshot_sha256": B_SNAPSHOT_SHA, "scoring_commit": B_COMMIT}


def lv5_entry(raw):
    columns = ("id", "status", "kind", "of", "utc", "commit", "scorer_sha256", "freeze_sha256",
               "recipe_sha256", "dev_test_sha256", "time_dev_test_sha256", "bundles", "thresholds",
               "cache", "cache_sha256", "reason", "publication")
    lines = [line for line in utf8(raw).splitlines() if re.match(r"^\|\s*1\s*\|", line)]
    require(len(lines) == 1 and lines[0].startswith("| ") and lines[0].endswith(" |"),
            "S7", "time-cache", "missing-or-duplicate-ledger-row")
    cells = lines[0][2:-2].split(" | ")
    require(len(cells) == len(columns), "S7", "time-cache", "ledger-columns")
    entry = dict(zip(columns, cells))
    expected = {"id": "1", "status": "complete", "kind": "first", "of": NA, "commit": B_COMMIT,
                "scorer_sha256": B_SCORER_SHA, "freeze_sha256": FREEZE_SHA, "recipe_sha256": RECIPE_SHA,
                "time_dev_test_sha256": TIME_SHA, "cache": B_CACHE, "cache_sha256": B_SNAPSHOT_SHA}
    require(all(entry[key] == value for key, value in expected.items()), "S7", "time-cache", "ledger-identity")
    return entry


def assignments(text, separator):
    pairs = [part.split(separator, 1) for part in text.split("; ")]
    values = dict(pairs)
    require(len(values) == len(pairs) and values.keys() == set(ALL_STEMS),
            "S7", "time-cache", "ledger-model-set")
    return values


def admit_time_cache(c, freeze, specs, *, read_models=False, helper=None):
    m = c.manifest
    require(m["time_cache"] == lv5_reference(), "S7", "time-cache", "reference")
    ledger = c.bytes(LV5_LEDGER)
    require(ledger == committed(c.root, c.commit, LV5_LEDGER), "S7", "time-cache", "uncommitted-ledger")
    entry = lv5_entry(ledger)
    require(sha(committed(c.root, B_COMMIT, LV5_SCRIPT)) == B_SCORER_SHA
            and freeze["provenance"]["recipe"]["hash"] == m["registration"]["recipe_sha256"] == RECIPE_SHA
            and freeze["provenance"]["membership_sha256"]["time_dev_test"]
            == m["registration"]["memberships"]["time_dev_test"] == TIME_SHA,
            "S7", "time-cache", "historical-provenance")
    snapshot = directory_snapshot(c.root / B_CACHE, B_FILES,
                                  pinned_read=lambda name: c.bytes(f"{B_CACHE}/{name}"))
    require(sha(snapshot["manifest.json"]) == B_MANIFEST_SHA and snapshot_digest(snapshot) == B_SNAPSHOT_SHA,
            "S7", "time-cache", "snapshot-identity")
    old = strict_json(snapshot["manifest.json"])
    require(type(old["run"]) is int and old["run"] == 1 and old["designated"] == "lightgbm"
            and old["draws"] == DRAWS and old["rows"]["B"] == B_COUNTS["rows"]
            and old["bundles"].keys() == set(ALL_STEMS)
            and old["files"] == {name: sha(raw) for name, raw in snapshot.items() if name != "manifest.json"},
            "S7", "time-cache", "legacy-manifest")
    require(old["reporting_helpers_sha256"] ==
            {module: sha(committed(c.root, B_COMMIT, path)) for module, path in HELPERS.items()},
            "S7", "time-cache", "legacy-helper-hashes")
    for opened, role in old["opened"]:
        require((opened.startswith(("$SHIELD_APK_DATA_ROOT/", "worktree/")) or not opened.startswith("/"))
                and relpath(opened.split("/", 1)[-1] if opened.startswith("$") else opened)
                and reason_text(role), "S7", "time-cache", "legacy-open-projection")
    hashes = assignments(entry["bundles"], ":")
    points = assignments(entry["thresholds"], "=")
    for stem in B_STEMS:
        spec = specs[stem]
        cached = old["bundles"][stem]
        expected = {"model_sha256": spec["model_sha256"], "protocol": "B", "name": stem[2:],
                    "split": "time_dev_test", "app_eligible": False}
        cutoff = dict(zip(("best_f1", "1%", "5%"),
                          (None if v == "none" else float(v) for v in points[stem].split("/")), strict=True))
        require(cached.keys() == expected.keys() | {"thresholds", "platt"}
                and all(cached[key] == value and type(cached[key]) is type(value) for key, value in expected.items())
                and hashes[stem] == spec["model_sha256"] == freeze["bundles"][stem]["model_sha256"]
                and exact_cuts(cutoff, spec["thresholds"]) and exact_cuts(cached["thresholds"], spec["thresholds"])
                and exact_cuts(cached["platt"], spec["platt"]),
                "S7", "time-cache", "legacy-model-identity")
        if read_models:
            bundle_buffer(c, stem, spec, helper)
    return read_tables(snapshot, "B", B_COUNTS, B_STEMS)


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_file(path, raw, *, replace=False):
    """Publish complete, file-fsynced bytes. A receipt name can be created only once."""
    fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(raw)
            output.flush()
            os.fsync(output.fileno())
        if replace:
            os.replace(temporary, path)
        else:
            exclusive_rename(temporary, path)
        sync_dir(path.parent)
    finally:
        temporary.unlink(missing_ok=True)


def run_path(attempt):
    return f"{CACHE_ROOT}/run_{attempt:04d}"


def numbered(prefix, attempt):
    return f"{prefix}_{attempt:04d}.json"


def row_line(row):
    return ("| " + " | ".join(row[key] for key in COLUMNS) + " |\n").encode()


def counts_cell(a, b, india=NA):
    return (f"A={a['rows']}/{a['malware']}/{a['benign']}/{a['malware_families']}; "
            f"B={b['rows']}/{b['malware']}/{b['benign']}/{b['packages']}; India={india}")


def private_dir(path):
    info = checked_stat(path, directory=True)
    require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700,
            "S2", "state", "directory-permissions")


def owner_home():
    """Use the owner's account home, independent of the caller's environment."""
    return Path(pwd.getpwuid(os.getuid()).pw_dir)


def spent_directory(c, *, create=False):
    directory = owner_home()
    checked_stat(directory, directory=True)
    for name in (".scam-shield", "lv7", c.holdout):
        directory /= name
        if not os.path.lexists(directory):
            if not create:
                return None
            directory.mkdir(mode=0o700)
            sync_dir(directory.parent)
        private_dir(directory)
    return directory


def spent_payload(c, idx, commit):
    return encode_json({"schema_version": 1, "attempt_id": idx, "holdout_sha256": c.holdout,
                        "candidate_commit": commit})


def spent_annotation(c, idx):
    return f"attempt-id {idx}\nholdout-sha256 {c.holdout}\n"


def spent_records(c):
    ref_prefix = "refs/tags/" + SPENT_TAG
    refs = git(c.root, "for-each-ref", "--format=%(refname)", "refs/tags", phase="state").decode().splitlines()
    tags = set()
    for ref in refs:
        if ref.startswith(ref_prefix):
            suffix = ref.removeprefix(ref_prefix)
            require(re.fullmatch(r"[0-9]{4,12}", suffix) and suffix == f"{int(suffix):04d}",
                    "S2", "state", "invalid-spent-tag-contact-owner")
            tags.add(int(suffix))
    directory = spent_directory(c)
    records = {}
    if directory is not None:
        for path in directory.iterdir():
            match = SPENT_FILE.fullmatch(path.name)
            if path.name.startswith("attempt_"):
                require(match and path.name == f"attempt_{int(match[1]):04d}.spent",
                        "S2", "state", "invalid-home-spent-record-contact-owner")
                records[int(match[1])] = path
    return tags, records


def verify_spent(c, idx, commit, home_record):
    tag_name = f"{SPENT_TAG}{idx:04d}"
    raw = git(c.root, "cat-file", "tag", f"refs/tags/{tag_name}", phase="state")
    header, _, annotation = raw.partition(b"\n\n")
    lines = header.splitlines()
    require(len(lines) == 4 and lines[:3] == [f"object {commit}".encode(), b"type commit",
                                             f"tag {tag_name}".encode()]
            and lines[3].startswith(b"tagger ") and annotation == spent_annotation(c, idx).encode()
            and read_file(home_record, private=True) == spent_payload(c, idx, commit),
            "S2", "state", "spent-record-mismatch-contact-owner")


def lock_identity(c, fd):
    private_dir(c.state)
    anchor = strict_json(read_file(c.state / "anchor.json", private=True))
    info = checked_stat(c.state / "ledger.lock")
    actual = os.fstat(fd)
    require(same_inode(info, actual) and actual.st_nlink == 1 and actual.st_uid == os.getuid()
            and stat.S_IMODE(actual.st_mode) == 0o600, "S2", "state", "lock-replaced")
    expected = {"schema_version": 1, "holdout_sha256": c.holdout, "checkout": str(c.root),
                "ledger": LEDGER, "uid": os.getuid(), "lock_device": info.st_dev, "lock_inode": info.st_ino}
    require(anchor.keys() == expected.keys() | {"candidate_tag", "candidate_commit", "manifest_sha256"}
            and all(type(anchor[key]) is type(value) and anchor[key] == value for key, value in expected.items()),
            "S2", "state", "anchor-mismatch")
    original = committed(c.root, anchor["candidate_commit"], MANIFEST)
    require(re.fullmatch(r"apk-candidate-[a-z0-9-]+", anchor["candidate_tag"]), "S2", "state", "anchor-tag")
    tag = git(c.root, "cat-file", "tag", "refs/tags/" + anchor["candidate_tag"]).decode()
    require(tag.startswith(f"object {anchor['candidate_commit']}\ntype commit\n")
            and re.findall(r"^manifest-sha256(?: .*|)$", tag.partition("\n\n")[2], re.M)
            == [f"manifest-sha256 {anchor['manifest_sha256']}"], "S2", "state", "anchor-tag-retargeted")
    require(sha(original) == anchor["manifest_sha256"]
            and strict_json(original)["candidate_tag"] == anchor["candidate_tag"]
            and strict_json(original)["registration"]["memberships"]["final_holdout"] == c.holdout
            and (c.tag != anchor["candidate_tag"] or (c.commit, c.digest) == (
                anchor["candidate_commit"], anchor["manifest_sha256"])),
            "S2", "state", "anchor-origin")
    return anchor


@contextmanager
def locked(c, *, read_only=False):
    private_dir(c.state)
    path = c.state / "ledger.lock"
    checked_stat(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_SH if read_only else fcntl.LOCK_EX)
        lock_identity(c, fd)
        yield fd
    finally:
        # Closing preserves the open-file-description lock while a child still holds its FD.
        os.close(fd)


def validate_row(row, idx, c):
    require(row.keys() == set(COLUMNS) and all(reason_text(value) for value in row.values()),
            "S2", "state", "ledger-cell")
    reserved = utc(row["reserved_utc"])
    require(row["id"] == str(idx) and row["reserved_utc"] == iso(reserved)
            and row["status"] in ("reserved", "complete", "failed")
            and row["kind"] == ("first" if idx == 1 else "again")
            and row["previous_id"] == (NA if idx == 1 else str(idx - 1))
            and row["run_date_ist"] == reserved.astimezone(IST).date().isoformat()
            and row["holdout_sha256"] == c.holdout and OID.fullmatch(row["candidate_commit"])
            and row["manifest_path"] == MANIFEST and row["report_path"] == REPORT
            and HEX.fullmatch(row["manifest_sha256"])
            and ((idx == 1 and row["rerun_reason"] == NA)
                 or (idx > 1 and row["rerun_reason"] == row["unlock_reason"]))
            and row["identities"] == "registration;models;files" and row["settings"] == settings_cell()
            and row["time_cache"] == f"reused:lv5:1:{B_SNAPSHOT_SHA}",
            "S2", "state", "ledger-row-identity")
    if row["status"] == "reserved":
        require(all(row[key] == NA for key in ("finished_utc", "headline_outcome", "cache_path", "cache_sha256")),
                "S2", "state", "reserved-fields")
        return
    finished = utc(row["finished_utc"])
    require(row["finished_utc"] == iso(finished) and finished >= reserved, "S2", "state", "finish-time")
    if row["status"] == "complete":
        require(row["cache_path"] == run_path(idx) and HEX.fullmatch(row["cache_sha256"])
                and row["headline_outcome"] != NA, "S4", "state", "complete-fields")
    else:
        require(re.fullmatch(r"failed:[a-z-]+:[a-z-]+", row["headline_outcome"])
                and row["cache_path"] == row["cache_sha256"] == NA, "S4", "state", "failed-fields")


@dataclass(frozen=True)
class Attempt:
    reserved: dict
    reserved_sha: str
    result: dict | None
    projected: dict | None


def worker_stage_name(attempt, reservation_sha):
    return f".stage-{attempt:04d}-{reservation_sha}"


def read_state(c, *, lag=None):
    scaffold = committed(c.root, c.commit, LEDGER)
    require(scaffold == SCAFFOLD and sha(scaffold) == c.manifest["paths"]["ledger_scaffold_sha256"],
            "S2", "state", "ledger-scaffold")
    raw = read_file(c.root / LEDGER)
    require(raw.startswith(scaffold), "S2", "state", "ledger-prefix")
    lines = raw[len(scaffold):].splitlines(keepends=True)
    files = {p.name for p in c.state.iterdir()}
    receipts, results = set(), set()
    for name in files:
        for prefix, expression, target in (("attempt_", MARKER, receipts), ("result_", TERMINAL, results)):
            if name.startswith(prefix):
                match = expression.fullmatch(name)
                require(match and name == numbered(prefix[:-1], int(match[1])),
                        "S2", "state", "receipt-name")
                target.add(int(match[1]))
    n = len(receipts)
    tags, home_records = spent_records(c)
    require(receipts == tags == home_records.keys(), "S2", "state", "missing-history-contact-owner")
    require(receipts == set(range(1, n + 1)) and results <= receipts
            and set(range(1, n)) <= results
            and (len(lines) == n or (lag in ("close", "inspect") and n and len(lines) == n - 1)),
            "S2", "state", "missing-history-use--close-reserved-or-contact-owner")
    attempts = []
    for idx in range(1, n + 1):
        raw_receipt = read_file(c.state / numbered("attempt", idx), private=True)
        receipt = strict_json(raw_receipt)
        require(receipt.keys() == {"schema_version", "row", "authorization_sha256"}
                and type(receipt["schema_version"]) is int and receipt["schema_version"] == 1
                and HEX.fullmatch(receipt["authorization_sha256"]), "S2", "state", "reservation-schema")
        reserved = receipt["row"]
        validate_row(reserved, idx, c)
        verify_spent(c, idx, reserved["candidate_commit"], home_records[idx])
        auth = reserved["authorization"]
        digest = receipt["authorization_sha256"]
        require(reserved["status"] == "reserved"
                and (auth == f"manifest:{digest}" and idx == 1 and digest == reserved["manifest_sha256"]
                     and reserved["run_date_ist"] == FIRST and reserved["unlock_reason"] == FIRST_REASON
                     or auth == f"receipt:{digest}" and (idx > 1 or reserved["run_date_ist"] == FALLBACK)),
                "S2", "state", "reservation-authorization")
        if auth.startswith("receipt:"):
            path = "fallback_0001.json" if idx == 1 else numbered("again", idx - 1)
            require(sha(read_file(c.state / path, private=True)) == digest,
                    "S2", "state", "missing-authorization-history")
        frozen = committed(c.root, reserved["candidate_commit"], MANIFEST)
        require(sha(frozen) == reserved["manifest_sha256"] and
                strict_json(frozen)["candidate_tag"] == reserved["candidate_tag"],
                "S2", "state", "missing-manifest-history")
        receipt_sha = sha(raw_receipt)
        terminal = None
        if idx in results:
            result = strict_json(read_file(c.state / numbered("result", idx), private=True))
            terminal = result["row"]
            validate_row(terminal, idx, c)
            abandoned = terminal["headline_outcome"] == "failed:recovery:abandoned"
            require(result.keys() == {"schema_version", "reservation_sha256", "row"}
                    | ({"closure_reason"} if abandoned else set())
                    and type(result["schema_version"]) is int and result["schema_version"] == 1
                    and result["reservation_sha256"] == receipt_sha
                    and terminal["status"] in ("complete", "failed")
                    and (not abandoned or reason_text(result["closure_reason"])),
                    "S4", "state", "result-schema")
            changed = {"status", "finished_utc", "headline_outcome", "cache_path", "cache_sha256"}
            if terminal["status"] == "complete":
                changed.add("counts")
            require(all(reserved[key] == terminal[key] for key in set(COLUMNS) - changed),
                    "S4", "state", "result-reservation-mismatch")
        line = lines[idx - 1] if idx <= len(lines) else None
        if terminal is not None and line == row_line(terminal):
            projected = terminal
        else:
            permits_lag = idx == n and ((lag in ("publish", "inspect") and terminal and terminal["status"] == "complete")
                                        or (lag in ("close", "inspect") and (not terminal or terminal["status"] == "failed")))
            require((terminal is None or permits_lag) and (line == row_line(reserved)
                    or (line is None and permits_lag and lag in ("close", "inspect")
                        and (terminal is None or terminal["status"] == "failed"))),
                    "S2", "state", "ledger-projection-mismatch")
            projected = None if line is None else reserved
        attempts.append(Attempt(reserved, receipt_sha, terminal, projected))
    return attempts


def settings_cell():
    return f"runtime;evaluation; shipped 5% raw={A_CUTOFFS['A_lightgbm']['5%']!r}; lookup off"


def ledger_replace(c, attempts, row):
    old = SCAFFOLD + b"".join(row_line(a.projected) for a in attempts if a.projected is not None)
    path = c.root / LEDGER
    require(read_file(path) == old, "S4", "state", "ledger-changed-during-operation")
    before = attempts[:int(row["id"]) - 1]
    require(len(attempts) in (len(before), len(before) + 1), "S4", "state", "nonterminal-projection-edit")
    atomic_file(path, SCAFFOLD + b"".join(row_line(a.projected) for a in before) + row_line(row), replace=True)


def check_receipt(c, raw, now, day, *, previous=None, reason=None):
    receipt = strict_json(raw)
    expected = {"schema_version": 1, "uid": os.getuid(), "candidate_commit": c.commit,
                "manifest_sha256": c.digest, "holdout_sha256": c.holdout, "run_date_ist": day}
    fields = {"approved_utc", "slip_reason"} if previous is None else {
        "approved_utc", "previous_id", "reason", "earlier_result_seen", "archive_commit"}
    require(receipt.keys() == expected.keys() | fields
            and all(type(receipt[key]) is type(value) and receipt[key] == value for key, value in expected.items())
            and utc(c.manifest["freeze_utc"]) <= utc(receipt["approved_utc"]) <= now
            and utc(receipt["approved_utc"]).astimezone(IST).date().isoformat() <= day,
            "S8", "authorization", "receipt-identity")
    if previous is None:
        require(day == FALLBACK and reason_text(receipt["slip_reason"]),
                "S8", "authorization", "fallback-slip")
    else:
        require(type(receipt["previous_id"]) is int and receipt["previous_id"] == previous
                and reason_text(receipt["reason"]) and receipt["reason"] == reason
                and type(receipt["earlier_result_seen"]) is bool and OID.fullmatch(receipt["archive_commit"]),
                "S8", "authorization", "repeat-approval")
    return receipt


def authorize(c, attempts, args, now):
    day = scoring_day(c, now)
    if args.again is None:
        approval = c.manifest["gates"]["first_authorization"]
        require(not attempts and args.reason == FIRST_REASON
                and approval == {"uid": os.getuid(), "reason": FIRST_REASON},
                "S8", "authorization", "first-approval-or-spent")
        if day == FIRST:
            return day, f"manifest:{c.digest}", FIRST_REASON
        require(day == FALLBACK, "S8", "date", "outside-first-window")
        raw = read_file(c.state / "fallback_0001.json", private=True)
        check_receipt(c, raw, now, day)
        return day, f"receipt:{sha(raw)}", FIRST_REASON
    require(attempts and attempts[-1].projected == attempts[-1].result and attempts[-1].result is not None
            and args.previous == len(attempts)
            and day >= FIRST
            and args.again not in {a.reserved["unlock_reason"] for a in attempts},
            "S2", "authorization", "repeat-history")
    raw = read_file(c.state / numbered("again", args.previous), private=True)
    approval = check_receipt(c, raw, now, day, previous=args.previous, reason=args.again)
    prior = attempts[-1].result
    require(utc(approval["approved_utc"]) >= utc(prior["finished_utc"]),
            "S8", "authorization", "repeat-before-completion")
    archived = approval["archive_commit"]
    require(committed(c.root, archived, LEDGER) == read_file(c.root / LEDGER),
            "S2", "authorization", "archive-ledger")
    local = c.root / REPORT
    listed = git(c.root, "ls-tree", "--name-only", archived, "--", REPORT)
    require((not listed and not os.path.lexists(local))
            or (listed == (REPORT + "\n").encode()
                and committed(c.root, archived, REPORT) == read_file(local)),
            "S2", "authorization", "archive-report")
    return day, f"receipt:{sha(raw)}", args.again


def reserve(c, attempts, day, authorization, reason, now, *, fault):
    idx = len(attempts) + 1
    row = dict(id=str(idx), status="reserved", kind="first" if idx == 1 else "again",
               previous_id=NA if idx == 1 else str(idx - 1), reserved_utc=iso(now), finished_utc=NA,
               run_date_ist=day, candidate_tag=c.tag, candidate_commit=c.commit, manifest_path=MANIFEST,
               manifest_sha256=c.digest, holdout_sha256=c.holdout, identities="registration;models;files",
               settings=settings_cell(), authorization=authorization, unlock_reason=reason,
               counts=counts_cell(A_COUNTS, B_COUNTS), headline_outcome=NA, cache_path=NA, cache_sha256=NA,
               time_cache=f"reused:lv5:1:{B_SNAPSHOT_SHA}", report_path=REPORT,
               rerun_reason=NA if idx == 1 else reason)
    validate_row(row, idx, c)
    raw = encode_json({"schema_version": 1, "row": row, "authorization_sha256": authorization.split(":")[1]})
    fault("before-reservation")
    directory = spent_directory(c, create=True)
    git(c.root, "-c", "core.fsync=all", "-c", "core.fsyncMethod=fsync",
        "-c", "user.name=Scam Shield Lv7", "-c", "user.email=lv7@localhost",
        "tag", "--annotate", "--no-sign", "--cleanup=verbatim", "-m", spent_annotation(c, idx),
        f"{SPENT_TAG}{idx:04d}", c.commit, phase="reservation")
    sync_dir(c.common / "refs" / "tags")
    fault("after-spent-tag")
    atomic_file(directory / f"attempt_{idx:04d}.spent", spent_payload(c, idx, c.commit))
    fault("after-home-spent")
    atomic_file(c.state / numbered("attempt", idx), raw)
    fault("after-reservation")
    ledger_replace(c, attempts, row)
    fault("after-reserved-projection")
    return Attempt(row, sha(raw), None, row)


def terminalize(c, attempts, terminal, *, fault, closure_reason=None):
    last = attempts[-1]
    require(last.result is None, "S4", "state", "terminal-already-exists")
    idx = int(terminal["id"])
    validate_row(terminal, idx, c)
    payload = {"schema_version": 1, "reservation_sha256": last.reserved_sha, "row": terminal}
    if closure_reason is not None:
        payload["closure_reason"] = closure_reason
    atomic_file(c.state / numbered("result", idx), encode_json(payload))
    fault("after-terminal-receipt")
    ledger_replace(c, attempts, terminal)


def no_fault(_boundary):
    pass


def child_environment(c):
    return {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "PYTHONPATH": str(c.root / "src"),
            "PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONSAFEPATH": "1",
            DATA_ENV: str(c.root), "SHIELD_APK_MODEL": "1", "SHIELD_APK_CLASSIFIER": "1", **THREAD_CAPS}


def check_runtime(c, env):
    m = c.manifest
    expected = {"interpreter": str(interpreter(c.root)), "python": platform.python_version(),
                "os": platform.system(), "arch": platform.machine(), "packages": LIBRARIES,
                "import_roots": [str(c.root / "src"), str(c.root / "scripts")],
                "environment": child_environment(c), "worker_deadline_seconds": DEADLINE}
    runtime = m["runtime"]
    require(all(runtime[k] == value for k, value in expected.items())
            and Path(sys.executable) == interpreter(c.root)
            and SAFETY_ENV not in env and not env.get("SHIELD_HASH_API_KEY")
            and all(importlib.metadata.version(name) == pin for name, pin in LIBRARIES.items()),
            "S1", "runtime", "runtime-identity")
    verify_settings(c)
    evaluation = m["evaluation"]
    require(evaluation == evaluation_fields(), "S10", "runtime", "registered-settings")


def verify_settings(c):
    settings = c.manifest["runtime"]["product"]
    require(settings == PRODUCT_SETTINGS, "S1", "runtime", "product-settings")


def evaluation_fields():
    return {"seed": SEED, "draws": DRAWS, "cache_schema": 1, "india_schema": 1, "report_schema": 1,
            "argv": {"first": [*PYTHON_FLAGS, SCRIPT, "--real", "--reason", FIRST_REASON],
                     "again": [*PYTHON_FLAGS, SCRIPT, "--real", "--again", "<reason>", "--previous", "<id>"],
                     "preflight": [*PYTHON_FLAGS, SCRIPT, "--preflight-only"],
                     "publish": [*PYTHON_FLAGS, SCRIPT, "--publish-only", "--attempt", "<id>"],
                     "close": [*PYTHON_FLAGS, SCRIPT, "--close-reserved", "--attempt", "<id>", "--reason", "<reason>"]}}


def reporter_hashes(c):
    return {key: sha(c.bytes(path)) for key, path in {**MODULES, LV5_SCRIPT: LV5_SCRIPT}.items()}


class VerifiedSources:
    """Load the scorer and its local dependencies directly from the pinned source bytes."""

    def __init__(self, candidate):
        self.candidate = candidate

    @staticmethod
    def handles(name):
        return name == "shield" or name.startswith(("shield.", "apk_"))

    def find_spec(self, name, path=None, target=None):
        if not self.handles(name):
            return None
        base = "src/" + name.replace(".", "/")
        files = self.candidate.manifest["files"]
        for relative, package in ((LV5_SCRIPT, False),) if name == "apk_lv5_score_devtest" else (
                (base + ".py", False), (base + "/__init__.py", True)):
            entry = files.get(relative)
            if entry and entry["required"] and entry["git_status"] == "tracked":
                return importlib.util.spec_from_file_location(
                    name, self.candidate.root / relative, loader=self,
                    submodule_search_locations=[] if package else None)
        raise Refusal("S1", "runtime", "unpinned-project-source")

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        path = Path(module.__file__).relative_to(self.candidate.root).as_posix()
        raw = self.candidate.bytes(path)
        exec(compile(raw, module.__file__, "exec", dont_inherit=True), module.__dict__)


def import_helpers(c):
    sys.dont_write_bytecode = True
    loader = next((item for item in sys.meta_path if isinstance(item, VerifiedSources)), None)
    if loader is None:
        loader = VerifiedSources(c)
        sys.meta_path.insert(0, loader)
    require(loader.candidate == c and all(
        getattr(module, "__loader__", None) is loader for name, module in sys.modules.items()
        if loader.handles(name)), "S1", "runtime", "loaded-module-origin")
    helper = importlib.import_module("apk_lv5_score_devtest")
    helper.registered_bootstrap(DRAWS, SEED)
    return helper


_AUDIT_CONTEXTS = []
_AUDIT_INSTALLED = False


def audit_dispatch(event, args):
    for context in _AUDIT_CONTEXTS:
        context.check(event, args)


@contextmanager
def audited(context):
    global _AUDIT_INSTALLED
    if not _AUDIT_INSTALLED:
        sys.addaudithook(audit_dispatch)
        _AUDIT_INSTALLED = True
    _AUDIT_CONTEXTS.append(context)
    try:
        yield context
    finally:
        _AUDIT_CONTEXTS.remove(context)
        require(not context.violated, "S6", "isolation", "audit-denial")


class Offline:
    violated = False

    def deny(self):
        self.violated = True
        raise Refusal("S6", "isolation", "audit-denial")

    def check(self, event, args):
        if event.startswith("socket."):
            self.deny()


class WorkerReads(Offline):
    def __init__(self, root, allowed, stage=None, *, runtime_roots=()):
        self.root = root
        self.allowed = allowed
        self.stage = stage
        self.runtime_roots = runtime_roots
        self.once = None
        self.used = False
        self.opened = []

    @contextmanager
    def authorize_holdout(self, loader):
        require(not self.used and self.once is None and SAFETY_ENV not in os.environ,
                "S3", "worker", "holdout-window")
        self.once = loader.__code__
        os.environ[SAFETY_ENV] = "1"
        try:
            yield
        finally:
            os.environ.pop(SAFETY_ENV, None)
            self.once = None

    def check(self, event, args):
        super().check(event, args)
        if event in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn"):
            self.deny()
        if event != "open" or isinstance(args[0], int):
            return
        path, _, flags = args
        absolute = Path(os.path.abspath(os.fsdecode(path)))
        if real_path(absolute):
            self.deny()
        resolved = absolute.resolve()
        readonly = not flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
        if (absolute == Path("/usr/share/zoneinfo/UTC")
                and resolved.is_relative_to(Path("/usr/share/zoneinfo").resolve())
                and readonly):
            # A numerical dependency reads the system UTC timezone, a symlink on macOS.
            return
        if absolute == Path("/proc/self/maps") and readonly and (
                resolved == Path(f"/proc/{os.getpid()}/maps")
                or (sys.platform == "darwin" and resolved == absolute and not Path("/proc").exists())):
            # Sklearn's estimator discovery imports optional Torch, which probes the process map.
            return
        if absolute != resolved or real_path(resolved):
            self.deny()
        if protected_membership(absolute) and absolute != self.root / HOLDOUT:
            self.deny()
        if any(resolved.is_relative_to(p) for p in self.runtime_roots):
            if not readonly:
                self.deny()
            return
        if self.stage is not None and absolute.parent == self.stage:
            return
        if not absolute.is_relative_to(self.root):
            self.deny()
        relative = absolute.relative_to(self.root).as_posix()
        if not readonly:
            self.deny()
        if relative == HOLDOUT:
            frame = sys._getframe(1)
            while frame and frame.f_code is not self.once:
                frame = frame.f_back
            if self.used or frame is None or os.environ.get(SAFETY_ENV) != "1":
                self.deny()
            self.used = True
            role = "protected-membership"
        else:
            role = self.allowed.get(relative)
            if role is None:
                self.deny()
        item = (relative, role)
        if item not in self.opened:
            self.opened.append(item)


def protected_inputs(c, helper, guard, loaded, bundles, reason, recheck):
    require(tuple(bundles) == A_STEMS and all(bundles[s]["protocol"] == "A" for s in A_STEMS),
            "S3", "worker", "bundle-split-pairing")
    sources = helper.models._sources()
    splits = helper.splits
    train = splits.load_split("train")
    train_frame, train_bits = checked_vectors(train, "train", sources, helper)
    checked_stat(c.root / HOLDOUT)
    recheck()
    with guard.authorize_holdout(splits.load_split):
        membership = splits.load_split("final_holdout", reason=reason)
    require(guard.used, "S3", "worker", "missing-protected-open")
    frame, bits = checked_vectors(membership, "final_holdout", sources, helper)
    keys = lambda f: set(zip(f.file, f.row_index))
    require(not (keys(train_frame) & keys(frame) or set(train_frame.group_id) & set(frame.group_id)
                 or set(train_frame.Package) & set(frame.Package)
                 or set(train_frame.loc[train_frame.label == 1, "MalFamily"])
                 & set(frame.loc[frame.label == 1, "MalFamily"])),
            "S3", "worker", "train-overlap")
    novel, profile = helper.profile_stats(train_bits, train_frame.label.to_numpy(), bits)
    rows = list(zip(frame.file, frame.row_index, frame.label, frame.group_id,
                    bits.sum(axis=1).astype(int), novel.astype(int)))
    payload = {"rows_A.csv": encode_rows(rows)}
    parse_rows(payload["rows_A.csv"], "A", A_COUNTS)
    for stem in A_STEMS:
        payload[f"scores_{stem}.csv"] = encode_scores(helper.bundle_scores(bundles[stem], loaded[stem], bits))
    return payload, {"training_prior": float(train_frame.label.mean()), "train_profiles": profile}


def checked_vectors(members, side, sources, helper):
    import numpy as np

    columns = ("file", "row_index", "side", "group_id")
    require(tuple(members.columns) == columns and len(members) and members.side.eq(side).all()
            and members.index.is_unique, "S3", "worker", "membership-schema")
    for column in ("row_index", "group_id"):
        require(members[column].dtype.kind in "iu" and members[column].ge(0).all(),
                "S3", "worker", "membership-integer")
    keys = list(zip(members.file, members.row_index))
    require(keys == sorted(set(keys)) and all(member in SOURCES and member in sources
                and index < len(sources[member][0]) for member, index in keys),
            "S3", "worker", "membership-keys")
    frame, bits = helper.models._select(members, sources)
    require(bits.shape == (len(keys), WIDTH) and ((bits == 0) | (bits == 1)).all()
            and list(zip(frame.file, frame.row_index)) == keys
            and np.array_equal(frame.label, [SOURCES[member] for member, _ in keys])
            and frame.Package.ne("").all(), "S3", "worker", "selected-vectors")
    mapping = set()
    for label, subset in frame.groupby("label"):
        field = "MalFamily" if label else "Package"
        pairs = set(zip(subset.group_id, subset[field]))
        require(subset[field].ne("").all()
                and len(pairs) == subset.group_id.nunique() == subset[field].nunique(),
                "S3", "worker", "unit-mapping")
        mapping.update((unit, label) for unit, _ in pairs)
    require(len(mapping) == frame.group_id.nunique() and set(frame.label) == {0, 1},
            "S3", "worker", "unit-label")
    return frame, bits


def installed_smoke(c, bundles, loaded, helper):
    import numpy as np
    from types import SimpleNamespace

    model = bundles["A_lightgbm"]
    metadata = c.bytes(INSTALL + ".meta.json")
    installed_sha = c.manifest["models"]["installed"]["meta_sha256"]
    require(sha(metadata) == installed_sha and strict_json(metadata) == model["meta"]
            and c.bytes(INSTALL + ".lgbm.txt") == model["raw"],
            "S1", "smoke", "installed-model-equivalence")
    acceptance = strict_json(c.bytes(INSTALL + ".accept.json"))
    require(acceptance.get("acceptance") == "owner_override" and acceptance.get("gate_passed") is False
            and acceptance.get("model_sha256") == model["meta"]["model_sha256"]
            and acceptance.get("ledger_line") == 1 and acceptance.get("ledger_cache_sha256") == B_SNAPSHOT_SHA
            and acceptance.get("deviation_commit") == DEVIATION and acceptance.get("operating_point") == "5%",
            "S1", "smoke", "P1-A-acceptance")
    helper.pm._validate_acceptance(acceptance)
    threshold = helper.pm._accepted_threshold(model["meta"]["decision"], acceptance)
    require(exact_number(threshold, A_CUTOFFS["A_lightgbm"]["5%"])
            and helper.pm.MODEL_BASE == c.root / INSTALL, "S1", "smoke", "app-cutoff")
    adapted = helper.pm.PermissionModel(loaded["A_lightgbm"].booster_, helper.recipe, "lightgbm", threshold)
    probe = np.array([np.arange(WIDTH) % 2], dtype=np.float64)
    manifest = SimpleNamespace(permissions={feature["full_name"] for feature, flag in zip(
        helper.recipe.FEATURES, probe[0]) if flag}, unreadable=False)
    require(np.array_equal(adapted.raw_scores(probe), helper.bundle_scores(model, loaded["A_lightgbm"], probe)),
            "S6", "smoke", "app-margin-parity")

    class Boundary:
        def predict(self, matrix, *, raw_score, num_threads):
            require(np.array_equal(matrix, probe) and raw_score is True and num_threads == 1,
                    "S6", "smoke", "app-probe-route")
            return np.array([threshold])

    boundary = helper.pm.PermissionModel(Boundary(), helper.recipe, "lightgbm", threshold).score(manifest)
    require(boundary is True, "S6", "smoke", "app-boundary")


def verify_worker_lock(c, fd):
    lock_identity(c, fd)
    # A competing open must be blocked, and the inherited open-file description must own the lock.
    rival = os.open(c.state / "ledger.lock", os.O_RDONLY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(rival, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            require(error.errno in (errno.EACCES, errno.EAGAIN), "S3", "worker", "lock-probe")
        else:
            raise Refusal("S3", "worker", "unlocked-descriptor")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        os.close(rival)


def task_from_pipe(pipe):
    with os.fdopen(pipe, "rb") as stream:
        require(stat.S_ISFIFO(os.fstat(stream.fileno()).st_mode), "S3", "worker", "invalid-session-pipe")
        raw = stream.read(8193)
    require(len(raw) <= 8192, "S3", "worker", "invalid-session-size")
    task = strict_json(raw)
    require(task["parent"] == os.getppid(), "S3", "worker", "invalid-parent-session")
    return task


def validate_task(c, task, lock, clock):
    require(task["commit"] == c.commit and task["manifest_sha256"] == c.digest,
            "S3", "worker", "task-candidate")
    if lock is None:
        require(task.keys() == {"parent", "commit", "manifest_sha256"} and "stage" not in task,
                "S3", "worker", "smoke-task")
        return None, None
    require(task.keys() == {"parent", "commit", "manifest_sha256", "attempt_id", "reservation_sha256", "stage"},
            "S3", "worker", "protected-task")
    verify_worker_lock(c, lock)
    attempts = read_state(c)
    require(attempts and attempts[-1].result is None and attempts[-1].reserved_sha == task["reservation_sha256"],
            "S3", "worker", "reservation-mismatch")
    row = attempts[-1].reserved
    idx = int(row["id"])
    require(type(task["attempt_id"]) is int and task["attempt_id"] == idx,
            "S3", "worker", "reservation-attempt")
    require((row["candidate_tag"], row["candidate_commit"], row["manifest_sha256"]) == (c.tag, c.commit, c.digest),
            "S3", "worker", "reservation-candidate")
    day = scoring_day(c, clock())
    require(row["run_date_ist"] == day and row["reserved_utc"] <= iso(clock()),
            "S8", "worker", "ist-day-rollover")
    args = argparse.Namespace(again=row["rerun_reason"] if row["kind"] == "again" else None,
                              previous=int(row["id"]) - 1, reason=row["unlock_reason"])
    checked = authorize_worker(c, attempts, args, clock(), day)
    require(checked == row["authorization"], "S3", "worker", "reservation-approval")
    name = worker_stage_name(idx, task["reservation_sha256"])
    require(task["stage"] == name,
            "S3", "worker", "staging-path")
    stage = c.root / CACHE_ROOT / name
    private_dir(stage)
    require(not any(stage.iterdir()), "S3", "worker", "staging-not-empty")
    consume_worker_authorization(c, idx, task["reservation_sha256"], name)
    return row, stage


def consume_worker_authorization(c, idx, reservation_sha, stage):
    path = c.state / f"worker_{idx:04d}.used"
    identity = encode_json({"attempt_id": idx, "reservation_sha256": reservation_sha, "stage": stage})
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        raise Refusal("S3", "worker", "authorization-already-consumed") from None
    with os.fdopen(fd, "wb") as output:
        output.write(identity)
        output.flush()
        os.fsync(output.fileno())
    sync_dir(path.parent)


def authorize_worker(c, attempts, args, now, day):
    row = attempts[-1].reserved
    check = row["authorization"]
    if row["kind"] == "first" and day == FIRST:
        require(args.reason == FIRST_REASON and c.manifest["gates"]["first_authorization"]
                == {"uid": os.getuid(), "reason": FIRST_REASON},
                "S8", "worker", "first-approval")
        return f"manifest:{c.digest}"
    previous = args.previous if row["kind"] == "again" else None
    if previous is not None:
        require(len(attempts) == previous + 1 and attempts[-2].result is not None
                and args.again not in {a.reserved["unlock_reason"] for a in attempts[:-1]},
                "S8", "worker", "repeat-history")
    name = "fallback_0001.json" if previous is None else numbered("again", previous)
    raw = read_file(c.state / name, private=True)
    check_receipt(c, raw, now, day, previous=previous, reason=args.again)
    require(check == f"receipt:{sha(raw)}", "S8", "worker", "receipt-replaced")
    return check


def worker_main(args, *, clock=now_utc):
    root = ROOT
    require(SAFETY_ENV not in os.environ and all(os.environ.get(k) == v for k, v in THREAD_CAPS.items()),
            "S6", "worker", "unsafe-startup-environment")
    require(len(args) in (2, 3) and args[0] == "--_worker", "S3", "worker", "private-argv")
    pipe = int(args[1])
    lock = int(args[2]) if len(args) == 3 else None
    require(pipe >= 3 and (lock is None or (lock >= 3 and lock != pipe)), "S3", "worker", "private-fd")
    task = task_from_pipe(pipe)
    c = candidate(root, clock)
    env = dict(os.environ)
    if sys.platform == "darwin":
        # macOS supplies this locale value to an exec with a scrubbed environment.
        encoding = env.pop("__CF_USER_TEXT_ENCODING", "")
        require(not encoding or re.fullmatch(r"0x[0-9a-fA-F]+:0x[0-9a-fA-F]+:0x[0-9a-fA-F]+", encoding),
                "S6", "worker", "environment-drift")
    require(env in (child_environment(c), {**child_environment(c), "LC_CTYPE": "UTF-8"}),
            "S6", "worker", "environment-drift")
    check_runtime(c, os.environ)
    row, stage = validate_task(c, task, lock, clock)
    raw_freeze = c.bytes(FREEZE)
    require(raw_freeze == committed(c.root, B_COMMIT, FREEZE) and sha(raw_freeze) == FREEZE_SHA,
            "S1", "worker", "freeze-bytes")
    ledger_bytes = c.bytes(LV5_LEDGER)
    require(ledger_bytes == committed(c.root, c.commit, LV5_LEDGER), "S1", "worker", "P1-A-ledger")
    lv5_entry(ledger_bytes)
    # The protected worker never opens B payloads, including old cached A rows.
    allowed = {path: "verified-code" for path, info in c.manifest["files"].items()
               if path.startswith(("src/", "scripts/")) and path.endswith((".py", ".json")) and info["required"]}
    allowed.update({path: "bundle" for stem in A_STEMS for path in (model_path(stem), meta_path(stem))})
    allowed.update({INSTALL + suffix: "installed-bundle" for suffix in (".meta.json", ".accept.json", ".lgbm.txt")})
    allowed.update({FREEZE: "freeze", LV5_LEDGER: "provenance", REGISTRATION: "registration",
                    AMENDMENT: "registration", "data/sources.yaml": "source-metadata"})
    if row is not None:
        allowed.update(dict.fromkeys(ARCHIVES, "source-archive"))
        allowed[f"{MEMBERSHIP_DIR}/train.csv"] = "train-membership"
    guard = WorkerReads(root, allowed, stage, runtime_roots=(
        (root / ".venv").resolve(), Path(sys.base_prefix).resolve(), Path("/usr/lib"), Path("/System/Library"),
    ))
    with audited(guard):
        for path in (REGISTRATION, AMENDMENT, "data/sources.yaml"):
            c.bytes(path)
        helper = import_helpers(c)
        freeze = helper.parse_freeze(raw_freeze.decode(), real=True)
        # Model specs have been checked by the issuing parent. Revalidate metadata and native bytes here.
        pinned_specs = c.manifest["models"]["bundles"]
        for stem in A_STEMS:
            spec = pinned_specs[stem]
            locked_bundle = freeze["bundles"][stem]
            require(locked_bundle["final_holdout_eligible"] is True
                    and spec["final_holdout_eligible"] is True
                    and spec["model_path"] == model_path(stem) and spec["meta_path"] == meta_path(stem)
                    and spec["model_sha256"] == locked_bundle["model_sha256"]
                    and spec["meta_sha256"] == locked_bundle["meta_sha256"]
                    and spec["model_sha256"] == c.manifest["files"][model_path(stem)]["sha256"]
                    and spec["meta_sha256"] == c.manifest["files"][meta_path(stem)]["sha256"]
                    and exact_cuts(spec["thresholds"], A_CUTOFFS[stem]),
                    "S1", "worker", "bundle-freeze-identity")
        bundles = {stem: bundle_buffer(c, stem, pinned_specs[stem], helper) for stem in A_STEMS}
        loaded = helper.smoke_bundles(bundles)
        installed_smoke(c, bundles, loaded, helper)
        if row is None:
            return

        def recheck():
            require(scoring_day(c, clock()) == row["run_date_ist"], "S8", "worker", "ist-day-rollover")

        payload, stats = protected_inputs(c, helper, guard, loaded, bundles, row["unlock_reason"], recheck)
    for name, raw in {**payload, "worker.json": encode_json({**stats, "opened": guard.opened})}.items():
        atomic_file(stage / name, raw)


def spawn_worker(c, *, reservation=None, lock=None, stage=None, timeout=DEADLINE):
    read_fd, write_fd = os.pipe()
    process = None
    try:
        task = {"parent": os.getpid(), "commit": c.commit, "manifest_sha256": c.digest}
        argv = [str(interpreter(c.root)), *PYTHON_FLAGS, str(c.root / SCRIPT), "--_worker", str(read_fd)]
        inherited = (read_fd,)
        if reservation is not None:
            task.update(reservation_sha256=reservation.reserved_sha, stage=stage.name)
            task["attempt_id"] = int(reservation.reserved["id"])
            inherited += (lock,)
            argv.append(str(lock))
        process = subprocess.Popen(argv, cwd=c.root, env=child_environment(c), pass_fds=inherited,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, shell=False)
        os.close(read_fd)
        read_fd = None
        raw = encode_json(task)
        require(len(raw) <= 4096 and os.write(write_fd, raw) == len(raw), "S6", "worker", "task-write")
        os.close(write_fd)
        write_fd = None
        require(process.wait(timeout=timeout) == 0, "S6", "worker", "worker-failed")
    except subprocess.TimeoutExpired:
        raise Refusal("S6", "worker", "timeout") from None
    finally:
        for fd in (read_fd, write_fd):
            if fd is not None:
                os.close(fd)
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def cache_identity(c, row, india_sha):
    return {"schema_version": 1, "attempt_id": int(row["id"]), "kind": row["kind"],
            "candidate_tag": c.tag, "candidate_commit": c.commit, "candidate_manifest_sha256": c.digest,
            "holdout_sha256": c.holdout, "scorer_sha256": sha(c.bytes(SCRIPT)),
            "helper_sha256": reporter_hashes(c), "bundles": {
                stem: {key: c.manifest["models"]["bundles"][stem][key]
                       for key in ("model_sha256", "meta_sha256", "thresholds")} for stem in A_STEMS},
            "india_receipt_sha256": india_sha, "time_cache": lv5_reference(), "seed": SEED, "draws": DRAWS}


def opened_paths(c):
    allowed = {path: "verified-code" for path, info in c.manifest["files"].items()
               if info["required"] and path.startswith(("src/", "scripts/")) and path.endswith((".py", ".json"))}
    allowed.update({FREEZE: "freeze", LV5_LEDGER: "provenance", REGISTRATION: "registration",
                    AMENDMENT: "registration", "data/sources.yaml": "source-metadata",
                    f"{MEMBERSHIP_DIR}/train.csv": "train-membership", HOLDOUT: "protected-membership"})
    allowed.update(dict.fromkeys(ARCHIVES, "source-archive"))
    allowed.update({path: "bundle" for stem in A_STEMS for path in (meta_path(stem), model_path(stem))})
    allowed.update({f"{INSTALL}{ext}": "installed-bundle" for ext in (".meta.json", ".lgbm.txt", ".accept.json")})
    return allowed


def validate_cache(c, row, files, india_sha):
    require(files.keys() == A_FILES, "S5", "cache", "file-set")
    manifest = strict_json(files["manifest.json"])
    expected = cache_identity(c, row, india_sha)
    require(manifest.keys() == expected.keys() | {"counts", "training_prior", "train_profiles", "opened", "files"}
            and encode_json({k: manifest[k] for k in expected}) == encode_json(expected)
            and all(exact_cuts(manifest["bundles"][s]["thresholds"], expected["bundles"][s]["thresholds"])
                    for s in A_STEMS), "S5", "cache", "manifest-identity")
    require(manifest["files"] == {p: sha(raw) for p, raw in files.items() if p != "manifest.json"},
            "S5", "cache", "file-digest")
    tables = read_tables(files, "A", A_COUNTS, A_STEMS)
    require(encode_json(manifest["counts"]) == encode_json(tables.counts)
            and 0 < manifest["training_prior"] < 1, "S5", "cache", "counts-or-training-prior")
    profile = manifest["train_profiles"]
    require(profile.keys() == {"distinct_train_vectors", "share_of_rows_in_10_largest", "vectors_with_both_labels"}
            and type(profile["distinct_train_vectors"]) is int and type(profile["vectors_with_both_labels"]) is int
            and 0 <= profile["vectors_with_both_labels"] <= profile["distinct_train_vectors"]
            and profile["distinct_train_vectors"] > 0 and number(profile["share_of_rows_in_10_largest"])
            and 0 < profile["share_of_rows_in_10_largest"] <= 1, "S5", "cache", "training-profile-schema")
    allowed = opened_paths(c)
    opened = dict(manifest["opened"])
    require(len(opened) == len(manifest["opened"]) and all(allowed.get(path) == role for path, role in opened.items())
            and {HOLDOUT, f"{MEMBERSHIP_DIR}/train.csv", *ARCHIVES} <= opened.keys(),
            "S5", "cache", "opened-path-schema")
    india = strict_json(files["india.json"])
    require(india.keys() == {"schema_version", "cases"} and type(india["schema_version"]) is int
            and india["schema_version"] == 1 and isinstance(india["cases"], dict),
            "S5", "cache", "india-schema")
    return manifest, tables, india


def exclusive_rename(source, destination):
    """Atomically move a file or directory into an unused name."""
    import ctypes

    library = ctypes.CDLL(None, use_errno=True)
    before, after = os.fsencode(source), os.fsencode(destination)
    if sys.platform == "darwin":
        result = library.renamex_np(before, after, 4)  # RENAME_EXCL
    elif sys.platform == "linux":
        result = library.renameat2(-100, before, -100, after, 1)  # AT_FDCWD, RENAME_NOREPLACE
    else:
        raise Refusal("S4", "seal", "unsupported-atomic-rename")
    if result:
        raise OSError(ctypes.get_errno(), "Exclusive rename failed")


def seal(c, reservation, stage, india, india_sha, fault):
    staged = directory_snapshot(stage, A_PAYLOAD | {"worker.json"}, private=True)
    worker = strict_json(staged.pop("worker.json"))
    require(worker.keys() == {"training_prior", "train_profiles", "opened"}, "S5", "seal", "worker-schema")
    counts = read_tables(staged, "A", A_COUNTS, A_STEMS).counts
    (stage / "worker.json").unlink()
    staged["india.json"] = encode_json(india)
    atomic_file(stage / "india.json", staged["india.json"])
    manifest = {**cache_identity(c, reservation, india_sha), **worker, "counts": counts,
                "files": {name: sha(raw) for name, raw in staged.items()}}
    staged["manifest.json"] = encode_json(manifest)
    fault("before-cache-manifest")
    atomic_file(stage / "manifest.json", staged["manifest.json"])
    fault("after-cache-manifest")
    snapshot = directory_snapshot(stage, A_FILES, private=True)
    require(snapshot == staged, "S5", "seal", "staging-changed")
    verified = validate_cache(c, reservation, snapshot, india_sha)
    sync_dir(stage)
    fault("before-cache-rename")
    target = c.root / run_path(int(reservation["id"]))
    exclusive_rename(stage, target)
    fault("after-cache-rename")
    sync_dir(target.parent)
    fault("after-cache-sync")
    return snapshot_digest(snapshot), verified


def point_headline(tables, india, helper):
    import numpy as np
    from sklearn.metrics import average_precision_score, roc_auc_score

    y = np.array([r[2] for r in tables.rows])
    raw = np.array(tables.scores["A_lightgbm"])
    cuts = A_CUTOFFS["A_lightgbm"]
    effective_flags = (raw >= cuts["5%"]) & np.array([r[4] >= 2 for r in tables.rows])
    fields = [f"roc_auc={roc_auc_score(y, raw):.6f}", f"ap={average_precision_score(y, raw):.6f}"]
    for rule in ("5%", "1%"):
        rates = helper.exact_rates(y, raw >= cuts[rule])
        fields.extend((f"recall_{rule}={rates['recall']:.6f}", f"fpr_{rule}={rates['fpr']:.6f}"))
    effective = helper.exact_rates(y, effective_flags)
    cases = india["cases"].values()
    fields.extend((f"sparse={sum(r[4] < 2 for r in tables.rows)}/{len(y)}",
                   f"sparse_gate_recall_5%={effective['recall']:.6f}", f"sparse_gate_fpr_5%={effective['fpr']:.6f}",
                   f"fixture_cant_judge={sum(case['actual'] == 'cant_judge' for case in cases)}/{len(cases)}",
                   f"india_policy_matches={sum(case['policy_match'] for case in cases)}/{len(cases)}"))
    return "; ".join(fields)


def india_count(india):
    cases = india["cases"].values()
    return "/".join(map(str, (len(cases), sum(case["policy_match"] for case in cases),
                              sum(case["status"] == "known limit" for case in cases),
                              sum(case["status"] == "gap" for case in cases))))


@dataclass(frozen=True)
class Admission:
    time: Tables
    india: dict
    india_sha: str
    helper: object


def admit(c):
    check_inventory(c, "admit")
    check_runtime(c, os.environ)
    helper = import_helpers(c)
    freeze = lv5_freeze(c, helper)
    source_pins(c, freeze)
    specs = model_specs(c, freeze)
    verify_release_gates(c)
    time = admit_time_cache(c, freeze, specs, read_models=True, helper=helper)
    india, india_sha = evidence_gate(c)
    return Admission(time, india, india_sha, helper)


def close_reserved(c, attempt, reason, clock, fault):
    attempts = read_state(c, lag="close")
    require(attempts and attempt == len(attempts), "S4", "recovery", "not-latest-attempt")
    last = attempts[-1]
    require(last.reserved["candidate_commit"] == c.commit and last.reserved["manifest_sha256"] == c.digest,
            "S4", "recovery", "candidate-mismatch")
    require(last.result is None or (last.result["status"] == "failed" and last.projected != last.result),
            "S4", "recovery", "already-terminal")
    if last.result is not None:
        ledger_replace(c, attempts, last.result)
        return
    row = dict(last.reserved, status="failed", finished_utc=iso(clock()),
               headline_outcome="failed:recovery:abandoned")
    terminalize(c, attempts, row, fault=fault, closure_reason=reason)


INDIA_TEST = "tests/test_apk_india_suite.py"
INDIA_SOURCE = "tests/fixtures_apk_india.py"
WIRING_TEST = "tests/test_apk_lv5b.py"
FIXTURE_HELPERS = ("tests/conftest.py", "tests/test_apk.py", "tests/dex_helpers.py",
                   "tests/test_api.py", "tests/tricky_inputs.py", "tests/fixtures_apk_lv6a.py")
APK_PROOF_MODULES = (
    "src/pii.py", "src/shield/apps/advice.py", "src/shield/apps/apk.py", "src/shield/apps/apk_assessment.py",
    "src/shield/apps/apk_bundle.py",
    "src/shield/apps/apk_format.py", "src/shield/apps/apk_signature.py", "src/shield/apps/apk_summary.py",
    "src/shield/apps/behaviour_signals.py", "src/shield/apps/behaviour_terms.py", "src/shield/apps/catalog.py",
    "src/shield/apps/context.py", "src/shield/apps/dex_opcodes.py", "src/shield/apps/dex_strings.py",
    "src/shield/apps/dex_structure.py", "src/shield/apps/engine.py", "src/shield/apps/evidence.py",
    "src/shield/apps/features_v2.py", "src/shield/apps/features_v2_columns.json", "src/shield/apps/framework_apis.py",
    "src/shield/apps/gambling.py", "src/shield/apps/gambling_content.py", "src/shield/apps/gambling_terms.py",
    "src/shield/apps/hash_reputation.py", "src/shield/apps/lending.py", "src/shield/apps/manifest_signals.py",
    "src/shield/apps/permission_classifier.py", "src/shield/apps/permission_model.py",
    "src/shield/apps/sdk_namespaces.json", "src/shield/apps/threat_labels.py", "src/shield/config.py",
    "src/shield/contracts.py",
    "src/shield/apps/brand_identity.py", "src/shield/core/fold.py",
    "docs/reference/owner_bank_upi_packages.csv", "docs/reference/apk_brand_aliases.json", SCHEDULE_PATH,
)
POOL_MODULES = ("src/shield/apps/pool.py", "src/shield/apps/worker.py")
INDIA_MODULES = (INDIA_TEST, INDIA_SOURCE, *FIXTURE_HELPERS, "tests/test_apk_l1a.py",
                 "tests/test_apk_lv4c.py", "tests/test_apk_lv6a.py", "tests/test_gambling_content.py", *APK_PROOF_MODULES)
WIRING_MODULES = (WIRING_TEST, *FIXTURE_HELPERS, "tests/test_apk_l1a.py", "tests/test_apk_lv4c.py", "tests/test_apk_lv5a.py",
                  "scripts/apk_lv5b_install.py", "scripts/apk_lv5b_checks.py", *APK_PROOF_MODULES, *POOL_MODULES)
UPLOAD_MODULES = (*FIXTURE_HELPERS, "tests/test_apk_l1a.py", "tests/test_apk_lv3d.py", "tests/test_apk_lv3e1.py",
                  "tests/test_apk_lv4a.py", "tests/test_apk_lv4b.py", "tests/apk_signing.py", "tests/worker_faults.py",
                  "src/shield/api/main.py", "src/shield/api/upload.py", "src/shield/apps/catalog.json",
                  *APK_PROOF_MODULES, *POOL_MODULES)
PROOF_MODULES = {"india": INDIA_MODULES, "wiring": WIRING_MODULES, "upload_api": UPLOAD_MODULES}
WIRING_CASES = {"test_five_percent_override_flags_at_inclusive_boundary",
                "test_owner_override_loads_and_scores_through_check_apk",
                "test_pinned_owner_override_loads_with_matching_ledger",
                "test_spawned_workers_match_direct_reports_with_bundle"}
UPLOAD_CASES = {
    "test_apk": {"test_upload_api[kind=apk-200]", "test_upload_api[kind=apk&loan_access=yes-200]",
                 "test_upload_rejections[oversize]", "test_upload_rejections[declared_oversize]",
                 "test_no_network_no_writes_no_execution"},
    "test_apk_lv4b": {"test_disconnect_during_upload_sends_no_report",
                      "test_disconnect_while_waiting_sends_no_report", "test_disconnect_while_running_sends_no_report",
                      "test_result_wins_tie_and_watch_ends", "test_handler_cancellation_cancels_job",
                      "test_in_process_mode_has_no_cancellation", "test_uvicorn_socket_close_cancels_running_job"},
}
INDIA_MODEL_SUFFIXES = (".meta.json", ".accept.json", ".skops", ".lgbm.txt")
LEVELS = ("no_warning_signs", "suspicious", "likely_scam", "cant_judge")
CATEGORY_REASONS = {
    "loan_predatory": "Lending policy fixtures.",
    "gambling_real_money": "Wording and policy fixtures.",
    "phishing_impersonation": "Package and label policy with limited reference coverage.",
    "sms_otp_theft": "Static permission and code clues.",
    "spyware_data_theft": "Static collection clues.",
    "banking_overlay": "Static accessibility and overlay clues.",
    "dropper_loader": "Static loading and install clues.",
    "device_control": "Static control clues.",
    "adware_riskware": "Dataset category only, with no eligible category fit.",
    "code_not_visible": "Static coverage limitation.",
}
EVIDENCE_TIERS = {"info", "suspicious", "likely"}
EVIDENCE_SOURCES = {"manifest", "certificate", "dex_strings", "resources", "bundled_text", "archive_layout",
                    "answers", "rbi_list", "catalogue", "model", "hash_reputation", "signature", "brand_reference"}
EVIDENCE_SCOPES = {"app_code", "sdk_code", "unreferenced", "unknown"}
COVERAGE_PARTS = {"manifest", "certificate", "dex_strings", "resources", "bundled_text", "native_libraries",
                  "signature_verification", "dex_structure", "bundle"}
COVERAGE_STATES = {"complete", "partial", "not_assessed"}
COVERAGE_REASONS = {"malformed", "unsupported_opcode", "unsupported", "budget", "deadline"}
INDIA_ISOLATION = {"model_path": "fixture-local-missing", "lists": "fixture-local", "lookup": False,
                   "generated_in_memory": True, "offline": True}
ANALYSIS_SETTINGS = {"model": True, "classifier": True, "lookup": False, "secret_unset": True,
                     "content_seconds": 30, "dex_seconds": 15, "signature_seconds": 5}
POOL_SETTINGS = {"workers": 2, "queue": 4, "timeout_seconds": 60, "memory_mib": 1536}
PRODUCT_SETTINGS = {**ANALYSIS_SETTINGS, **POOL_SETTINGS}
POOL_ENV = ("SHIELD_APK_WORKERS", "SHIELD_APK_QUEUE", "SHIELD_APK_WORKER_TIMEOUT", "SHIELD_APK_WORKER_MEMORY_MB")
BUDGET_ENV = ("SHIELD_APK_SCAN_SECONDS", "SHIELD_APK_DEX_WALK_SECONDS", "SHIELD_APK_SIGNATURE_SECONDS")
DEPLOYMENT_PROPERTY = "lv7_deployment_settings"
ROUTE_PROPERTY = "lv7_route_settings"


def tagged_india_cases(raw):
    """Read the declarations in the tagged fixture without importing the APK analysis route."""
    import ast

    tree = ast.parse(raw.decode("utf-8"))
    values = {}
    cases = None
    for item in tree.body:
        if not isinstance(item, ast.Assign):
            continue
        if any(isinstance(t, ast.Name) and t.id == "CASES" for t in item.targets):
            cases = item.value
            break
        try:
            literal = ast.literal_eval(item.value)
        except (ValueError, SyntaxError):
            continue
        for target in item.targets:
            if isinstance(target, ast.Name):
                values[target.id] = literal
            elif isinstance(target, ast.Tuple) and isinstance(literal, tuple):
                for name, value in zip(target.elts, literal, strict=True):
                    if isinstance(name, ast.Name):
                        values[name.id] = value

    def literal(value):
        return values[value.id] if isinstance(value, ast.Name) else ast.literal_eval(value)

    require(isinstance(cases, ast.Tuple) and bool(cases.elts), "S9", "evidence", "fixture-case-registry")
    expected = {}
    for call in cases.elts:
        require(isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "Case"
                and 8 <= len(call.args) <= 10 and not call.keywords and isinstance(call.args[0], ast.Name),
                "S9", "evidence", "fixture-case-declaration")
        key = call.args[0].id.upper()
        comparator, target, current, categories, ids, forbidden = map(literal, call.args[2:8])
        status = literal(call.args[8]) if len(call.args) > 8 else "pass"
        require(re.fullmatch(r"[A-Z][0-9]+", key) and key not in expected, "S9", "evidence", "fixture-id")
        expected[key] = {"id": key, "pinned": current, "current": current, "comparator": comparator,
                         "target": target, "status": status, "expected_categories": list(categories),
                         "required_ids": {"apps." + name for name in ids.split()},
                         "forbidden_ids": {"apps." + name for name in forbidden.split()}}
    return expected


def policy_matches(comparator, actual, target):
    if comparator == "exactly":
        return actual == target
    return actual in LEVELS[:3] and target in LEVELS[:3] and LEVELS.index(actual) >= LEVELS.index(target)


def validate_india_case(case, expected):
    required_ids = expected["required_ids"]
    pinned = {key: value for key, value in expected.items() if not key.endswith("_ids")}
    fields = {"actual", "policy_match", "actual_categories", "evidence_ids", "evidence", "coverage"}
    require(case.keys() == pinned.keys() | fields and all(case[key] == value for key, value in pinned.items())
            and case["actual"] == case["pinned"] and case["actual"] in LEVELS
            and case["comparator"] in ("exactly", "at least") and case["target"] in LEVELS
            and case["status"] in ("pass", "known limit", "gap")
            and case["policy_match"] is policy_matches(case["comparator"], case["actual"], case["target"])
            and case["policy_match"] is (case["status"] == "pass")
            and case["actual_categories"] == case["expected_categories"]
            and set(case["actual_categories"]) <= CATEGORY_REASONS.keys(),
            "S9", "evidence", "fixture-expectation")
    ids = case["evidence_ids"]
    require(len(ids) == len(set(ids)) and set(ids) == required_ids and not set(ids) & expected["forbidden_ids"]
            and [record["id"] for record in case["evidence"]] == ids,
            "S9", "evidence", "fixture-evidence-ids")
    for record in case["evidence"]:
        require(record.keys() == {"id", "category", "tier", "source", "scope", "coverage"}
                and re.fullmatch(r"apps\.[a-z][a-z_0-9]*", record["id"])
                and (record["category"] in CATEGORY_REASONS or record["category"] is None)
                and record["tier"] in EVIDENCE_TIERS and record["source"] in EVIDENCE_SOURCES
                and record["scope"] in EVIDENCE_SCOPES
                and record["coverage"] in COVERAGE_STATES | {None},
                "S9", "evidence", "fixture-evidence-schema")
    coverage = case["coverage"]
    require(len({item["part"] for item in coverage}) == len(coverage),
            "S9", "evidence", "duplicate-coverage")
    for item in coverage:
        require(item.keys() == {"part", "status", "reason"} and item["part"] in COVERAGE_PARTS
                and item["status"] in COVERAGE_STATES
                and (item["reason"] is None or (item["status"] == "partial" and item["reason"] in COVERAGE_REASONS)),
                "S9", "evidence", "fixture-coverage-schema")


def junit_cases(raw, count):
    from xml.etree import ElementTree

    require(b"<!DOCTYPE" not in raw and b"<!ENTITY" not in raw, "S9", "evidence", "nonlocal-xml")
    root = ElementTree.fromstring(raw)
    suites = [root] if root.tag == "testsuite" else list(root)
    require(root.tag in ("testsuite", "testsuites") and bool(suites)
            and all(s.tag == "testsuite" and all(s.get(key, "0") == "0" for key in ("errors", "failures", "skipped"))
                    for s in suites), "S9", "evidence", "failed-or-skipped-assertions")
    cases = root.findall(".//testcase")
    require(type(count) is int and count > 0 and len(cases) == count
            and sum(int(s.attrib["tests"]) for s in suites) == count
            and len({(item.get("classname"), item.get("name")) for item in cases}) == count
            and all(not any(case.find(tag) is not None for tag in ("failure", "error", "skipped")) for case in cases),
            "S9", "evidence", "assertion-count")
    return cases, suites


def junit_property(nodes, name, refusal):
    properties = [prop for node in nodes for prop in node.findall("./properties/property")
                  if prop.get("name") == name]
    require(len(properties) == 1 and "value" in properties[0].attrib, "S9", "evidence", refusal)
    return strict_json((properties[0].attrib["value"] + "\n").encode())


def case_key(case):
    return case.attrib["classname"].removeprefix("tests."), case.attrib["name"]


def proof_sources(root, product, paths, *, read=None):
    hashes = {}
    for path in sorted(paths):
        raw = read(path) if read is not None else read_file(root / path)
        require(raw == committed(root, product, path), "S9", "evidence", "proof-source-mismatch")
        hashes[path] = sha(raw)
    return hashes


def gate_log(c, path, *, junit=False):
    path = relpath(path)
    entry = c.manifest["files"].get(path)
    require(entry is not None and entry["required"] is True and entry["role"] == "review"
            and (path.startswith(EVIDENCE) and entry["git_status"] == "tracked"
                 or path.startswith(CACHE_ROOT + "/freeze_evidence/") and entry["git_status"] == "ignored")
            and (not junit or path.endswith(".xml")),
            "S9", "evidence", "unapproved-receipt-path")
    return c.bytes(path, limit=4 * 1024 * 1024 if junit else CAP)


def evidence_receipt(c, name, paths, settings):
    entry = c.manifest["gates"][name]
    require(entry.keys() == {"path", "sha256", "exit_code", "count", "product_commit", "versions", "settings", "modules"}
            and type(entry["exit_code"]) is int and entry["exit_code"] == 0
            and entry["product_commit"] == c.product and entry["settings"] == settings
            and entry["versions"] == c.manifest["runtime"]["packages"]
            and set(paths) == entry["modules"].keys(),
            "S9", "evidence", "receipt-metadata")
    for path in paths:
        source = c.manifest["files"].get(path)
        roles = ("fixture", "review") if path.startswith("tests/") else ("runtime",)
        require(source is not None and source["required"] is True and source["git_status"] == "tracked"
                and source["role"] in roles, "S9", "evidence", "unapproved-proof-source")
    require(proof_sources(c.root, c.product, paths, read=c.bytes) == entry["modules"],
            "S9", "evidence", "proof-source-mismatch")
    raw = gate_log(c, entry["path"], junit=True)
    require(sha(raw) == entry["sha256"], "S9", "evidence", "receipt-digest")
    return raw, entry


def verify_release_gates(c):
    gates = c.manifest["gates"]
    expected = {"baseline", "default"}
    require(gates["backend"].keys() == gates["goldens"].keys() == expected,
            "S1", "gates", "text-head-coverage")
    for key in sorted(expected):
        for kind in ("backend", "goldens"):
            gate = gates[kind][key]
            require(gate["tested_commit"] == c.product and type(gate["exit_code"]) is int
                    and gate["exit_code"] == 0 and gate["environment"]["text_head"] == key
                    and gate["environment"]["offline"] is True
                    and type(gate["count"]) is int and gate["count"] >= (69 if kind == "goldens" else 1)
                    and sha(gate_log(c, gate["path"])) == gate["sha256"],
                    "S1", "gates", "failed-release-gate")
        golden = gates["goldens"][key]
        require(golden["message_link_count"] == 69 and golden["message_link_differences"] == 0
                and golden["network_attempts"] == 0
                and all(OID.fullmatch(diff["approval_commit"]) and reason_text(diff["reason"])
                        for diff in golden["approved_apk_differences"]), "S1", "gates", "golden-disposition")
    if gates["frontend_applicable"] is True:
        frontend = gates["frontend"]
        require(frontend.keys() == {"test", "build", "apps", "axe", "contrast"},
                "S1", "gates", "frontend-proof-set")
        for gate in frontend.values():
            require(gate["tested_commit"] == c.product and type(gate["exit_code"]) is int
                    and gate["exit_code"] == 0 and sha(gate_log(c, gate["path"])) == gate["sha256"],
                    "S1", "gates", "frontend-proof")
    else:
        require(gates["frontend_applicable"] is False, "S1", "gates", "frontend-applicability")


def evidence_gate(c):
    raw, entry = evidence_receipt(c, "india", INDIA_MODULES, INDIA_ISOLATION)
    expected = tagged_india_cases(c.bytes(INDIA_SOURCE))
    require(entry["count"] == len(expected), "S9", "evidence", "tagged-case-count")
    india_tests, india_suites = junit_cases(raw, entry["count"])
    case_property = "lv7_india_case"
    bad_property_count = "expected one lv7_india_case per testcase, collect with -p scripts.apk_lv7_score_holdout"
    require(sum(prop.get("name") == case_property for suite in india_suites for prop in suite.iter("property"))
            == len(expected), "S9", "evidence", bad_property_count)
    found = {}
    for test in india_tests:
        case = junit_property([test], case_property, bad_property_count)
        key = case["id"]
        expected_suffix = key if case["status"] == "pass" else (
            f"{key}-{case['status'].replace(' ', '_')}-documents_current_behaviour")
        require(key in expected and key not in found
                and case_key(test) == ("test_apk_india_suite", f"test_india_fixture[{expected_suffix}]"),
                "S9", "evidence", "unknown-or-duplicate-case")
        validate_india_case(case, expected[key])
        found[key] = case
    require(found.keys() == expected.keys(), "S9", "evidence", "incomplete-fixture-projection")
    product_settings = c.manifest["runtime"]["product"]
    wiring, proof = evidence_receipt(c, "wiring", WIRING_MODULES, product_settings)
    wiring_tests, wiring_suites = junit_cases(wiring, proof["count"])
    wiring_tests = {case_key(case)[1]: case for case in wiring_tests if case_key(case)[0] == "test_apk_lv5b"}
    require(WIRING_CASES <= wiring_tests.keys(),
            "S9", "evidence", "missing-wiring-routes")
    upload, gate = evidence_receipt(c, "upload_api", UPLOAD_MODULES, product_settings)
    upload_tests, upload_suites = junit_cases(upload, gate["count"])
    upload_tests = {case_key(case): case for case in upload_tests}
    required_upload = {(module, name) for module, names in UPLOAD_CASES.items() for name in names}
    require(required_upload <= upload_tests.keys(),
            "S9", "evidence", "missing-upload-api-routes")
    require(junit_property(upload_suites, DEPLOYMENT_PROPERTY, "missing-separate-deployment-settings-check")
            == product_settings == PRODUCT_SETTINGS, "S9", "evidence", "deployment-settings-mismatch")
    for name, suites, receipt in (("india", india_suites, entry), ("wiring", wiring_suites, proof),
                                  ("upload_api", upload_suites, gate)):
        require(junit_property(suites, f"lv7_{name}_sources", "missing-proof-source-identity")
                == {"product_commit": receipt["product_commit"], "modules": receipt["modules"]},
                "S9", "evidence", "proof-source-identity-mismatch")
    for module, test in ([("test_apk_india_suite", test) for test in india_tests]
                         + [("test_apk_lv5b", wiring_tests[name]) for name in sorted(WIRING_CASES)]
                         + [(module, upload_tests[module, name]) for module, name in sorted(required_upload)]):
        require(junit_property([test], ROUTE_PROPERTY, "missing-observed-route-settings")
                == expected_route_settings(module, test.attrib["name"]),
                "S9", "evidence", "observed-route-settings-mismatch")
    return {"schema_version": 1, "cases": found}, entry["sha256"]


def pool_settings(config):
    return {"workers": config.workers, "queue": config.queue, "timeout_seconds": config.timeout,
            "memory_mib": config.memory_mb}


def analysis_settings():
    from shield import config
    from shield.apps import apk_signature, dex_structure, gambling_content

    return {"model": config.APK_MODEL, "classifier": os.environ.get("SHIELD_APK_CLASSIFIER", "1") == "1",
            "lookup": os.environ.get("SHIELD_HASH_LOOKUP_ENABLED") == "1",
            "secret_unset": "SHIELD_HASH_API_KEY" not in os.environ,
            "content_seconds": gambling_content.scan_seconds(), "dex_seconds": dex_structure.walk_seconds(),
            "signature_seconds": apk_signature.signature_seconds()}


def pool_run(settings, job):
    return {"settings": settings, "job": job,
            "overrides": {key: value for key, value in settings.items() if value != POOL_SETTINGS[key]}}


def expected_route_settings(module, name):
    run = {"analysis": ANALYSIS_SETTINGS, "model_path": "fixture-local-missing",
           "direct": False, "upload_in_process": None, "pools": [],
           "upload_max_bytes_override": None, "dev_endpoints_override": False}
    if module == "test_apk_india_suite":
        run["direct"] = True
    elif module == "test_apk_lv5b":
        run["model_path"] = "fixture-local-synthetic"
        run["direct"] = name in ("test_owner_override_loads_and_scores_through_check_apk",
                                 "test_spawned_workers_match_direct_reports_with_bundle")
        if name == "test_spawned_workers_match_direct_reports_with_bundle":
            run["pools"] = [pool_run(POOL_SETTINGS, "apk")]
    elif module == "test_apk":
        if name.startswith("test_upload_rejections["):
            run["upload_max_bytes_override"] = 10
        else:
            run.update(direct=True, upload_in_process="apk")
    elif name == "test_in_process_mode_has_no_cancellation":
        run["upload_in_process"] = "stub"
    elif name == "test_uvicorn_socket_close_cancels_running_job":
        run.update(direct=True, dev_endpoints_override=True, pools=[
            pool_run(dict(POOL_SETTINGS, workers=1, timeout_seconds=10, memory_mib=128), "fault")])
    else:
        if name == "test_result_wins_tie_and_watch_ends":
            run.update(direct=True, upload_in_process="apk")
        queue = 1 if name == "test_disconnect_while_waiting_sends_no_report" else 2
        run["pools"] = [pool_run(dict(workers=1, queue=queue, timeout_seconds=5, memory_mib=128), "fault")]
    return run


def proof_route(module, name):
    if module == "test_apk_india_suite" and name.startswith("test_india_fixture["):
        return "india"
    if module == "test_apk_lv5b" and name in WIRING_CASES:
        return "wiring"
    if name in UPLOAD_CASES.get(module, ()):
        return "upload_api"
    return None


def proof_origins(root, paths):
    for path in paths:
        module = Path(path)
        if module.suffix != ".py":
            continue
        parts = module.with_suffix("").parts
        names = (".".join(parts[1:]),) if parts[0] == "src" else (parts[-1], ".".join(parts))
        loaded = [sys.modules[name] for name in names if name in sys.modules]
        if parts[0] == "scripts":
            loaded += [getattr(sys.modules[name], parts[-1].removeprefix("apk_lv5b_"))
                       for name in ("test_apk_lv5b", "tests.test_apk_lv5b") if name in sys.modules]
        require(all(Path(item.__file__).resolve() == root / path for item in loaded),
                "S9", "evidence", "proof-module-origin")


def pytest_load_initial_conftests(early_config):
    """Keep the proof tests and their spawned workers off pre-existing project bytecode."""
    from tempfile import TemporaryDirectory
    from unittest.mock import patch

    cache = TemporaryDirectory(prefix="lv7-proof-")
    process = patch.object(sys, "pycache_prefix", cache.name)
    environment = patch.dict(os.environ, PYTHONPYCACHEPREFIX=cache.name)
    early_config.add_cleanup(cache.cleanup)
    process.start()
    early_config.add_cleanup(process.stop)
    environment.start()
    early_config.add_cleanup(environment.stop)


def pytest_configure(config):
    """Optional owner JUnit collector. The tagged tests and assertions remain unchanged."""
    import pytest
    from _pytest.junitxml import xml_key
    from contextlib import ExitStack
    from unittest.mock import patch

    class RouteProjection:
        def __init__(self):
            self.sources = {}
            self.deployment = None

        def pytest_collection_finish(self, session):
            routes = {proof_route(item.path.stem, item.name) for item in session.items} - {None}
            self.root = config.rootpath.resolve()
            if not routes:
                return
            self.xml = config.stash.get(xml_key, None)
            if self.xml is None or config.getini("junit_family") != "xunit1":
                pytest.exit("Lv7 proof requires --junitxml and -o junit_family=xunit1", returncode=1)
            try:
                self.product = git(self.root, "rev-parse", "HEAD").decode().strip()
                for route in sorted(routes):
                    paths = PROOF_MODULES[route]
                    self.sources[route] = proof_sources(self.root, self.product, paths)
                    proof_origins(self.root, paths)
                if "upload_api" in routes:
                    from shield.apps.pool import PoolConfig

                    with patch.dict(os.environ):
                        for key in (*POOL_ENV, *BUDGET_ENV):
                            os.environ.pop(key, None)
                        self.deployment = {**analysis_settings(), **pool_settings(PoolConfig.from_env())}
                    require(self.deployment == PRODUCT_SETTINGS, "S9", "evidence", "shipped-deployment-settings")
            except Refusal as error:
                pytest.exit(str(error), returncode=1)

        @pytest.hookimpl(tryfirst=True)
        def pytest_sessionfinish(self, session, exitstatus):
            if exitstatus != 0 or not self.sources:
                return
            try:
                require(git(self.root, "rev-parse", "HEAD").decode().strip() == self.product,
                        "S9", "evidence", "proof-product-commit-changed")
                for route, hashes in self.sources.items():
                    paths = PROOF_MODULES[route]
                    proof_origins(self.root, paths)
                    require(proof_sources(self.root, self.product, paths) == hashes,
                            "S9", "evidence", "proof-source-mismatch")
                    self.xml.add_global_property(f"lv7_{route}_sources",
                                                 encode_json({"product_commit": self.product,
                                                              "modules": hashes}).decode().strip())
                if self.deployment is not None:
                    self.xml.add_global_property(DEPLOYMENT_PROPERTY, encode_json(self.deployment).decode().strip())
            except Refusal as error:
                session.exitstatus = 1
                reporter = config.pluginmanager.get_plugin("terminalreporter")
                if reporter:
                    reporter.write_line(str(error))

        @pytest.hookimpl(wrapper=True, tryfirst=True)
        def pytest_runtest_call(self, item):
            module, name = item.path.stem, item.name
            route = proof_route(module, name)
            if route is None:
                return (yield)
            from shield import config as product_config
            from shield.apps import apk, apk_format, catalog

            analysis = analysis_settings()
            base = product_config.APK_MODEL_BASE
            tmp = item.funcargs["tmp_path"]
            assert base.parent == tmp and not os.path.lexists(base), "Expected a fixture-local model path"
            if route in ("india", "wiring"):
                assert apk.RBI_PATH.parent == catalog.CATALOG_PATH.parent == tmp, "Expected fixture-local lists"
            suffixes = [suffix for suffix in INDIA_MODEL_SUFFIXES if os.path.lexists(base.with_name(base.name + suffix))]
            model_path = "fixture-local-synthetic" if suffixes else "fixture-local-missing"
            original = apk.analyse_apk
            direct = False
            in_process = None
            pools = []
            upload_limit = None
            dev_endpoints = False

            def analyse(data, *args, **kwargs):
                nonlocal direct
                direct = True
                answers = kwargs.get("answers", args[0] if args else None)
                lookup = answers.hash_lookup if answers is not None else kwargs.get(
                    "hash_lookup", args[4] if len(args) > 4 else False)
                assert not lookup and analysis_settings() == analysis and product_config.APK_MODEL_BASE == base
                return original(data, *args, **kwargs)

            with ExitStack() as stack:
                stack.enter_context(patch.object(apk, "analyse_apk", analyse))
                if route != "india":
                    from shield.apps.pool import ApkPool

                    init, submit = ApkPool.__init__, ApkPool.submit

                    def observe_pool(pool, settings, job_path="shield.apps.apk.check_apk"):
                        nonlocal dev_endpoints
                        assert analysis_settings() == analysis and product_config.APK_MODEL_BASE == base
                        assert job_path in ("shield.apps.apk.check_apk", "worker_faults.check")
                        assert os.environ.get("SHIELD_APK_MODEL", "1") != "0"
                        dev_endpoints = os.environ.get("SHIELD_DEV_ENDPOINTS") == "1"
                        pools.append(pool_run(pool_settings(settings), "fault" if job_path == "worker_faults.check"
                                              else "apk"))
                        return init(pool, settings, job_path)

                    def observe_submit(pool, data, options):
                        answers = options.get("answers") or {}
                        assert not options.get("hash_lookup") and not answers.get("hash_lookup")
                        return submit(pool, data, options)

                    stack.enter_context(patch.object(ApkPool, "__init__", observe_pool))
                    stack.enter_context(patch.object(ApkPool, "submit", observe_submit))
                if route == "upload_api":
                    from shield.api import main as api

                    check, run_in_threadpool, read_part = apk.check_apk, api.run_in_threadpool, api.read_part

                    async def observe_inline(function, *args, **kwargs):
                        nonlocal in_process
                        if function is apk.check_apk:
                            in_process = "apk" if function is check else "stub"
                        return await run_in_threadpool(function, *args, **kwargs)

                    async def observe_upload(request, field, max_bytes, **kwargs):
                        nonlocal upload_limit
                        if field == "apk" and max_bytes != apk_format.MAX_BYTES:
                            upload_limit = max_bytes
                        return await read_part(request, field, max_bytes, **kwargs)

                    stack.enter_context(patch.object(api, "run_in_threadpool", observe_inline))
                    stack.enter_context(patch.object(api, "read_part", observe_upload))
                result = yield
            # A wiring test writes its bundle in the test body. Check its path again after the assertions.
            if route == "wiring" and any(os.path.lexists(base.with_name(base.name + suffix))
                                         for suffix in INDIA_MODEL_SUFFIXES):
                model_path = "fixture-local-synthetic"
            observed = {"analysis": analysis, "model_path": model_path, "direct": direct,
                        "upload_in_process": in_process, "pools": pools,
                        "upload_max_bytes_override": upload_limit, "dev_endpoints_override": dev_endpoints}
            assert observed == expected_route_settings(module, name), ("Unexpected Lv7 route settings", observed)
            item.user_properties.append((ROUTE_PROPERTY, encode_json(observed).decode().strip()))
            return result

    class IndiaProjection:
        @pytest.hookimpl(wrapper=True)
        def pytest_runtest_call(self, item):
            if item.path.name != "test_apk_india_suite.py" or item.originalname != "test_india_fixture":
                return (yield)
            from shield.apps import apk

            case = item.funcargs["case"]
            original = apk.analyse_apk
            analyses = []
            expected_base = item.funcargs["tmp_path"] / "absent_permission_model"

            def verify_isolation():
                base = apk.permission_classifier.config.APK_MODEL_BASE
                assert base == expected_base, "India model path must be fixture-local"
                assert not any(os.path.lexists(base.with_name(base.name + suffix))
                               for suffix in ("", *INDIA_MODEL_SUFFIXES)), "India model bundle must be absent"

            def analyse(data, *args, **kwargs):
                verify_isolation()
                assert isinstance(data, bytes)
                assert kwargs.get("hash_lookup", False) is False and not (len(args) > 4 and args[4])
                result = original(data, *args, **kwargs)
                analyses.append(result)
                return result

            verify_isolation()
            with audited(Offline()), patch.object(apk, "analyse_apk", analyse):
                result = yield
            assert analyses and analyses[0].report.level.value == case.current
            analysis = analyses[0]
            actual = analysis.report.level.value
            projection = {"id": case.id, "pinned": case.current, "current": case.current, "actual": actual,
                          "comparator": case.policy_kind, "target": case.policy_level, "status": case.status,
                          "policy_match": policy_matches(case.policy_kind, actual, case.policy_level),
                          "expected_categories": list(case.categories), "actual_categories": list(analysis.categories),
                          "evidence_ids": [record.id for record in analysis.records],
                          "evidence": [{key: getattr(record, key) for key in
                                        ("id", "category", "tier", "source", "scope", "coverage")}
                                       for record in analysis.records],
                          "coverage": [{key: getattr(row, key) for key in ("part", "status", "reason")}
                                       for row in analysis.coverage]}
            item.user_properties.append(("lv7_india_case", encode_json(projection).decode().rstrip("\n")))
            return result

    config.pluginmanager.register(RouteProjection(), "lv7-route-projection")
    config.pluginmanager.register(IndiaProjection(), "lv7-india-projection")


def publish_attempt(c, attempt):
    check_inventory(c, "publish")
    check_runtime(c, os.environ)
    helper = import_helpers(c)
    freeze = lv5_freeze(c, helper)
    source_pins(c, freeze)
    specs = model_specs(c, freeze)
    time = admit_time_cache(c, freeze, specs)
    expected_india, india_sha = evidence_gate(c)
    publish_completed(c, attempt, time, specs, expected_india, india_sha, helper)


def publish_completed(c, attempt, time, specs, expected_india, india_sha, helper, *, render=None):
    attempts = read_state(c, lag="publish")
    require(0 < attempt <= len(attempts), "S4", "publish", "unknown-attempt")
    selected = attempts[attempt - 1]
    row = selected.result
    require(row is not None and row["status"] == "complete"
            and row["candidate_commit"] == c.commit and row["manifest_sha256"] == c.digest
            and all(a.projected == a.result or i == attempt or a.result is None
                    for i, a in enumerate(attempts, 1)), "S4", "publish", "ineligible-attempt")
    files = directory_snapshot(c.root / row["cache_path"], A_FILES, private=True)
    require(snapshot_digest(files) == row["cache_sha256"], "S5", "publish", "cache-digest")
    manifest, data, india = validate_cache(c, row, files, india_sha)
    require(india == expected_india and row["counts"] == counts_cell(data.counts, time.counts, india_count(india))
            and row["headline_outcome"] == point_headline(data, india, helper),
            "S5", "publish", "cache-to-ledger")
    if selected.projected != row:
        ledger_replace(c, attempts, row)
    if render is None:
        render = report_block
    block = render(c, row, manifest, data, time, specs, india, helper)
    publish_block(c, attempt, block, attempts)


def publish_block(c, attempt, block, attempts):
    path = c.root / REPORT
    current = read_file(path) if os.path.lexists(path) else None
    header = REPORT_HEADER.encode()
    raw = current or header
    require(raw.startswith(header), "S4", "publish", "report-header")
    encoded = block.encode()
    pattern = re.compile(rb"^<!-- lv7-attempt ([1-9][0-9]*) (begin|end) -->\n", re.M)
    tail_pattern = re.compile(rb"^## Lv7c error analysis(?:\n|$)", re.M)
    matches = list(pattern.finditer(raw))
    requested = [mark for mark in matches if int(mark[1]) == attempt]
    if len(requested) < 2:
        # A byte cut can abut the next block or the editorial tail without a line break.
        # Treat such a boundary as a line start only after verifying the complete fragment.
        suffixes = re.compile(rb"<!-- lv7-attempt [1-9][0-9]* begin -->\n|## Lv7c error analysis(?:\n|\Z)")
        fragments = []
        if requested and requested[0][2] == b"begin":
            start = requested[0]
            suffix = suffixes.search(raw, start.end())
            fragments.append((start.start(), suffix.start() if suffix else len(raw)))
        elif not requested:
            for stop in [*(match.start() for match in suffixes.finditer(raw)), len(raw)]:
                start = raw.rfind(b"\n", len(header) - 1, stop) + 1
                if start >= len(header) and raw[start:stop].startswith(b"<"):
                    fragments.append((start, stop))
        if fragments:
            require(len(fragments) == 1, "S4", "publish", "interrupted-block-mismatch")
            start, stop = fragments[0]
            require(0 < stop - start < len(encoded) and encoded.startswith(raw[start:stop]),
                    "S4", "publish", "interrupted-block-mismatch")
            raw = raw[:start] + encoded + raw[stop:]
        matches = list(pattern.finditer(raw))

    utf8(raw)
    require(len(matches) % 2 == 0 and raw.count(b"<!-- lv7-") == len(matches),
            "S4", "publish", "report-marker-integrity")
    previous = 0
    found = False
    tail = tail_pattern.search(raw)
    location = tail.start() if tail else len(raw)
    for start, end in zip(matches[::2], matches[1::2]):
        idx = int(start[1])
        require(start[2] == b"begin" and end[2] == b"end" and start[1] == end[1]
                and previous < idx <= len(attempts) and attempts[idx - 1].result is not None
                and attempts[idx - 1].result["status"] == "complete"
                and (tail is None or end.end() <= tail.start()), "S4", "publish", "report-marker-order")
        if idx == attempt:
            require(raw[start.start():end.end()] == encoded, "S4", "publish", "generated-block-changed")
            found = True
        if idx > attempt:
            location = min(location, start.start())
        previous = idx
    if not found:
        raw = raw[:location] + encoded + raw[location:]
    if raw == current:
        return
    require((read_file(path) if os.path.lexists(path) else None) == current,
            "S4", "publish", "report-changed-during-operation")
    atomic_file(path, raw, replace=current is not None)


def estimate(value, interval, valid):
    """The width is computed at full precision before formatting."""
    value_text = "undefined" if value is None or not math.isfinite(value) else f"{value:.6f}"
    if interval is None:
        bounds = "undefined"
    else:
        low, high = interval
        bounds = f"[{low:.6f}, {high:.6f}], width {high - low:.6f}"
    return f"{value_text} ({bounds}, {valid}/{DRAWS} valid, {DRAWS - valid} undefined)"


def rate_point(rows, flags, helper):
    import numpy as np

    y = rows.label.to_numpy(dtype=int)
    flags = np.asarray(flags, dtype=bool)
    if rows.label.nunique() < 2:
        tp, fp = int((flags & (y == 1)).sum()), int((flags & (y == 0)).sum())
        return dict(tp=tp, fp=fp, fn=int(y.sum()) - tp, tn=int((1 - y).sum()) - fp,
                    recall=None, fpr=None, precision=None, f1=None)
    out = helper.exact_rates(y, flags)
    if out["tp"] + out["fp"] == 0:
        out["precision"] = None
    return out


def cohort_metrics(rows, scores, cuts, helper):
    import numpy as np

    has_classes = rows.label.nunique() == 2
    if has_classes:
        ranks = helper.rankings(rows, scores, DRAWS)
        operating, flags, sampled, _, _ = helper.operating_readout(rows, scores, cuts, DRAWS)
        for key, value in operating.items():
            if value["tp"] + value["fp"] == 0:
                value["precision"] = None
    else:
        ranks = {"pooled": {stem: dict(roc=None, ap=None, roc_ci=None, ap_ci=None) for stem in scores},
                 "paired_ap": {}, "valid": 0}
        flags = {(stem, rule): np.zeros(len(rows), dtype=bool) if cut is None else scores[stem] >= cut
                 for stem, points in cuts.items() for rule, cut in points.items()}
        sampled = {key: {metric: np.array([]) for metric in ("recall", "fpr", "precision", "f1")}
                   for key in flags}
        operating = {f"{stem} {rule}": {**rate_point(rows, flag, helper), "threshold": cuts[stem][rule],
                     "ci": dict.fromkeys(sampled[stem, rule]), "valid": dict.fromkeys(sampled[stem, rule], 0)}
                     for (stem, rule), flag in flags.items()}
    return ranks, operating, flags, sampled


def paired_operating(first, second, point, metric, operating, sampled, helper):
    import numpy as np

    x, y = (operating[f"{stem} {point}"][metric] for stem in (first, second))
    first_draw, second_draw = (sampled[stem, point][metric] for stem in (first, second))
    both = np.isfinite(first_draw) & np.isfinite(second_draw)
    return None if x is None or y is None else x - y, helper.trainer._interval(
        first_draw[both] - second_draw[both]), int(both.sum())


def family_macro(rows, scores, cuts, helper, families):
    """Use full cohort draws and weight the original eligible families by sampled copies."""
    import numpy as np

    y = rows.label.to_numpy(dtype=int)
    units = rows.group_id.to_numpy()
    negative = y == 0
    if not families or not negative.any():
        return [None] * 4, [None] * 4, 0
    _, ranks = np.unique(scores, return_inverse=True)
    highest = int(ranks.max()) + 1
    groups = []
    for family in families:
        indices = np.flatnonzero((units == family) & ~negative)
        bins, freq = np.unique(ranks[indices], return_counts=True)
        recalls = [0.0 if cut is None else float(np.mean(scores[indices] >= cut))
                   for cut in (cuts["5%"], cuts["1%"])]
        groups.append((indices[0], bins, freq, np.cumsum(freq[::-1])[::-1], recalls))

    def read(weights):
        neg = np.bincount(ranks[negative], weights=weights[negative], minlength=highest)
        total = neg.sum()
        if not total:
            return None
        below = np.cumsum(neg) - neg
        samples = []
        copies = []
        for index, bins, freq, above, recalls in groups:
            count = weights[index]
            if count == 0:
                continue
            roc = np.average((below[bins] + neg[bins] / 2) / total, weights=freq)
            ap = np.average(count * above / (count * above + total - below[bins]), weights=freq)
            samples.append([roc, ap, *recalls])
            copies.append(count)
        return np.average(samples, axis=0, weights=copies) if samples else None

    point = read(np.ones(len(y), dtype=int))
    samples = [result for weights in helper.trainer._draws(rows, DRAWS) if (result := read(weights)) is not None]
    intervals = [helper.trainer._interval(values) for values in zip(*samples)] if samples else [None] * 4
    return point, intervals, len(samples)


def table(columns, rows):
    return "\n".join(["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns),
                      *("| " + " | ".join(map(str, row)) + " |" for row in rows)])


def family_tables(rows, scores, cuts, helper):
    supports = rows[rows.label.eq(1)].groupby("group_id").size().to_dict()
    eligible = [key for key, support in supports.items() if support >= 20]
    negatives = int(rows.label.eq(0).sum())
    fitted = {stem: scores[stem] for stem in A_STEMS}
    family = helper.family_readout(rows, fitted, {s: (cuts[s]["5%"], cuts[s]["1%"]) for s in fitted},
                                   draws=DRAWS) if negatives and supports else {}
    details, macros = [], []
    labels = ("ROC AUC", "AP", "Recall 5%", "Recall 1%")
    for stem in fitted:
        for key, support in supports.items():
            found = next((row for row in family.get(stem, {}).get("per_family", []) if row["group_id"] == key), None)
            prior = support / (support + negatives)
            if found is None:
                values = [estimate(None, None, 0)] * 4
            else:
                values = [estimate(value, bounds, found["valid"])
                          for value, bounds in zip(found["metrics"], zip(*found["ci"]))]
            details.append([stem, int(key), support, negatives, f"{prior:.6f}", *values,
                            "One-family recall interval is degenerate." if found and found["valid"] else "Undefined"])
    macro_prior = (sum(supports[key] / (supports[key] + negatives) for key in eligible) / len(eligible)
                   if eligible and negatives else None)
    for stem in scores:
        point, intervals, valid = family_macro(rows, scores[stem], cuts[stem], helper, eligible)
        macros.append([stem, len(eligible) if negatives else 0, len(supports),
                       "undefined" if macro_prior is None else f"{macro_prior:.6f}",
                       *[estimate(p, ci, valid) for p, ci in zip(point, intervals)],
                       "One-family recall interval is degenerate." if len(eligible) == 1 and valid else "—"])
    return [
        table(["Model", "Family ID", "Positive support", "Benign pool", "Malware prior", *labels, "Interval caveat"],
              details),
        table(["Model", "Contributing families (support ≥20)", "Retained families", "Mean prior", *labels,
               "Interval caveat"], macros),
    ]


def report_side(side, data, models, training_prior, helper):
    import numpy as np
    import pandas as pd

    frame = pd.DataFrame(data.rows, columns=ROW_COLUMNS)
    stems = (*A_STEMS, "A_training_prior") if side == "A" else (
        "B_lightgbm", "B_baseline_count", "B_baseline_recipe", "B_lr", "B_hgb")
    raw_scores = {stem: np.asarray(data.scores[stem]) for stem in stems if stem in data.scores}
    scores = dict(raw_scores)
    rules = ("5%", "1%", "best_f1") if side == "A" else ("5%", "1%")
    cuts = {stem: {rule: models[stem]["thresholds"][rule] for rule in rules} for stem in raw_scores}
    if side == "A":
        scores["A_training_prior"] = np.full(len(frame), training_prior)
        cuts["A_training_prior"] = {"5%": None, "1%": None}
    views = [("Pooled", np.ones(len(frame), dtype=bool)),
             ("Novel", frame.novel.to_numpy(dtype=bool)), ("Seen", ~frame.novel.to_numpy(dtype=bool))]
    sections = []
    for view, mask in views:
        rows = frame.loc[mask]
        subset = {stem: values[mask] for stem, values in scores.items()}
        ranks, points, _, samples = cohort_metrics(rows, subset, cuts, helper)
        positives = int(rows.label.sum())
        prior = f"{positives / len(rows):.6f}" if len(rows) else "undefined"
        sections.extend([f"### {side} · {view}",
                         f"Rows {len(rows)}, malware {positives}, benign {len(rows) - positives}, "
                         f"bootstrap units {rows.group_id.nunique()}.",
                         table(["Model", "Role", "ROC AUC", "Evaluation malware prior", "AP"],
                               [[stem, "context" if stem in ("A_training_prior", "B_lr", "B_hgb") else "primary",
                                 estimate(ranks["pooled"][stem]["roc"], ranks["pooled"][stem]["roc_ci"], ranks["valid"]),
                                 prior, estimate(ranks["pooled"][stem]["ap"], ranks["pooled"][stem]["ap_ci"],
                                                 ranks["valid"])] for stem in stems])])
        body = []
        for rule in rules:
            for stem in stems:
                if rule not in cuts[stem]:
                    continue
                values = points[f"{stem} {rule}"]
                body.append([stem, rule, "all-negative" if cuts[stem][rule] is None else repr(cuts[stem][rule]),
                             *[values[key] for key in ("tp", "fp", "fn", "tn")],
                             *[estimate(values[key], values["ci"][key], values["valid"][key])
                               for key in ("recall", "fpr", "precision", "f1")]])
        sections.append(table(["Model", "Validation point", "Raw cutoff", "TP", "FP", "FN", "TN",
                               "Recall", "Achieved FPR", "Precision", "F1"], body))
        comparisons = []
        for second in (f"{side}_baseline_count", f"{side}_baseline_recipe"):
            first = f"{side}_lightgbm"
            label = f"{first} minus {second}"
            ap = ranks["paired_ap"].get(f"{first} - {second}", {"point": None, "ci": None})
            comparisons.append([label, "AP", estimate(ap["point"], ap["ci"], ranks["valid"])])
            if side == "A":
                for rule, metric in (("best_f1", "f1"), ("5%", "recall"), ("5%", "fpr"),
                                     ("1%", "recall"), ("1%", "fpr")):
                    comparisons.append([label, f"{rule} {metric}", estimate(*paired_operating(
                        first, second, rule, metric, points, samples, helper))])
        sections.append(table(["Paired comparison", "Readout", "Difference and interval"], comparisons))
        if side == "A":
            sections.extend(family_tables(rows, subset, cuts, helper))

    if side == "A":
        sparse = frame["count"].lt(2).to_numpy()
        raw = scores["A_lightgbm"] >= cuts["A_lightgbm"]["5%"]
        y = frame.label.to_numpy(dtype=int)
        samples, _, _ = helper.threshold_draws(frame, {"effective": raw & ~sparse}, DRAWS)
        rates = rate_point(frame, raw & ~sparse, helper)
        share = [float(np.average(sparse, weights=w)) for w in helper.trainer._draws(frame, DRAWS)]
        sections.extend(["### A · Sparse eligibility proxy",
                         f"Fewer than two aligned bits in {int(sparse.sum())}/{len(y)} rows "
                         f"({int((sparse & (y == 1)).sum())} malware, {int((sparse & (y == 0)).sum())} benign).",
                         f"Group-bootstrap share {estimate(float(sparse.mean()), helper.trainer._interval(share), len(share))}.",
                         "The app also requires manifest eligibility, bundle availability and at most "
                         "4,096 distinct permission declarations.",
                         table(["View", "TP", "FP", "FN", "TN", "Recall", "Achieved FPR", "Precision", "F1"],
                               [["5% with sparse rows unflagged", *[rates[k] for k in ("tp", "fp", "fn", "tn")],
                                 *[estimate(rates[k], helper.trainer._interval(samples["effective"][k]),
                                     int(np.isfinite(samples["effective"][k]).sum()))
                                   for k in ("recall", "fpr", "precision", "f1")]]]),
                         "### A · Permission-count shortcuts"])
        shortcuts = helper.shortcut_intervals(frame, raw_scores, DRAWS)
        sections.append(table(["Model", "Within-count pair-weighted AUC", "Malware Spearman", "Benign Spearman"],
                              [[stem, estimate(v["S2_count_stratified_roc"], v["s2_ci"], v["s2_valid"]),
                                *[estimate(v["S3_spearman_score_count"][k], v["s3_ci"][k], v["s3_valid"][k])
                                  for k in ("malware", "benign")]] for stem, v in shortcuts.items()]))
    return sections


def report_india(india):
    cases = list(india["cases"].values())
    abstain = [case for case in cases if case["actual"] == "cant_judge"]
    coverage = sorted({(part["part"], part["status"], part["reason"] or "—")
                       for case in cases for part in case["coverage"]})
    scopes = sorted({record["scope"] for case in cases for record in case["evidence"]})
    display = lambda items: ", ".join(items) or "—"
    return [
        "## India · Fixture policy and abstention",
        "The tagged direct suite used in-memory fixtures and a missing model. "
        "Separate model-enabled direct, spawned worker and API gates verified deployment wiring.",
        table(["Case", "Pinned", "Actual", "Policy", "Status", "Policy match", "Expected categories",
               "Observed categories", "Evidence IDs"],
              [[case["id"], case["pinned"], case["actual"], f"{case['comparator']} {case['target']}",
                case["status"], "yes" if case["policy_match"] else "no",
                display(case["expected_categories"]), display(case["actual_categories"]), display(case["evidence_ids"])]
               for case in cases]),
        f"Can't judge {len(abstain)}/{len(cases)} cases.",
        table(["Case", "Evidence and coverage reasons"],
              [[case["id"], display(case["evidence_ids"] + sorted({part["reason"] for part in case["coverage"]
               if part["reason"]}))] for case in abstain]),
        table(["Coverage part", "Status", "Reason", "Fixture cases"],
              [[*entry, sum(any((part["part"], part["status"], part["reason"] or "—") == entry
                                for part in case["coverage"]) for case in cases)] for entry in coverage]),
        table(["Evidence scope", "Fixture cases"],
              [[scope, sum(any(record["scope"] == scope for record in case["evidence"]) for case in cases)]
               for scope in scopes] + [["no evidence", sum(not case["evidence"] for case in cases)]]),
        "Coverage strata overlap. Population uncertainty for fixture counts is unavailable. "
        "Unobserved no-code, protected and budget-limited strata have no support estimate.",
        table(["Category", "Default stage", "Evidence and limitation"],
              [[key, "indicator", reason + " No labelled category evaluation."]
               for key, reason in CATEGORY_REASONS.items()]),
    ]


def report_block(c, row, manifest, data, time, specs, india, helper):
    identity = int(row["id"])
    reason = row["kind"]
    if reason == "again":
        receipt = strict_json(read_file(c.state / numbered("again", int(row["previous_id"])), private=True))
        reason += f" after attempt {row['previous_id']}. Earlier results seen: {str(receipt['earlier_result_seen']).lower()}."
    registration = c.manifest["registration"]
    parts = [f"<!-- lv7-attempt {identity} begin -->",
             f"## Attempt {identity} · {reason}",
             f"Candidate {c.tag} at `{c.commit}`. Product `{c.product}`. Manifest `{c.digest}`.",
             f"Ledger reservation {row['reserved_utc']}, finished {row['finished_utc']}, IST date {row['run_date_ist']}.",
             f"Sealed cache `{row['cache_sha256']}`. {row['counts']}.",
             f"Seed {SEED}, {DRAWS} sorted-unit bootstrap draws, percentile 95% intervals, unit row weights, "
             "and malware as positive.",
             "Run 2 shipped LightGBM under the 25 November owner override after the OD15 dev-test gate "
             "failed (recipe paired F1 lower bound −0.0003, `gate_passed: false`). On 26 November the "
             "owner adopted the already-locked 5% validation point after seeing dev-test results. Validation "
             f"tuning recorded KEEP_CURRENT. P1-A pins Lv5 ledger row 1 and deviation `{DEVIATION}`.",
             table(["Registered input", "SHA-256"],
                   [[key, f"`{registration[key]}`"] for key in ("recipe_sha256", "prereg_sha256", "amendment_sha256")]
                   + [[f"Membership {key}", f"`{digest}`"]
                      for key, digest in sorted(registration["memberships"].items())]
                   + [[f"Archive {i + 1} {kind}", f"`{item[key]}`"]
                      for i, (_, item) in enumerate(sorted(registration["archives"].items()))
                      for kind, key in (("ZIP", "sha256"), ("member", "member_sha256"))]),
             table(["Fit", "Model SHA-256", "Metadata SHA-256", "Validation Platt a", "Validation Platt b"],
                   [[stem, f"`{specs[stem]['model_sha256']}`", f"`{specs[stem]['meta_sha256']}`",
                     f"{specs[stem]['platt']['a']:.6f}", f"{specs[stem]['platt']['b']:.6f}"]
                    for stem in (*A_STEMS, *B_STEMS)]),
             f"Fit provenance `{FREEZE_SHA}`. Reporter `{manifest['scorer_sha256']}`. "
             f"India receipt `{manifest['india_receipt_sha256']}`.",
             table(["Slice", "Cutoff disposition"],
                   [[key, f"`{value['merge_commit']}`" if "merge_commit" in value else value["exclusion_reason"]]
                    for key, value in sorted(c.manifest["scope"].items())]),
             "## A · Family final holdout",
             "The headline uses A LightGBM at the 5% validation target. The 1% target and locked best-F1 "
             "comparison follow. Decisions use the inclusive raw margin boundary.",
             f"A training prior {manifest['training_prior']:.6f}. Training profile summary "
             f"{manifest['train_profiles']['distinct_train_vectors']} distinct vectors, "
             f"{manifest['train_profiles']['share_of_rows_in_10_largest']:.6f} share in the ten largest, "
             f"{manifest['train_profiles']['vectors_with_both_labels']} with both labels."]
    parts += report_side("A", data, specs, manifest["training_prior"], helper)
    parts += ["## B · Time side",
              f"Reused verified Lv5 run 1 from `{B_COMMIT}`, manifest `{B_MANIFEST_SHA}`, snapshot "
              f"`{B_SNAPSHOT_SHA}`. HighestModDate is a time proxy. Metrics are report-only. "
              "LR and HGB provide context. Platt coefficients are recorded for provenance."]
    parts += report_side("B", time, specs, None, helper)
    parts += [f"Missing finite vector margins per model: A 0/{data.counts['rows']}, B 0/{time.counts['rows']}.",
              *report_india(india),
              "## Limitations",
              "KronoDroid covers a 2008–2020 global collection. Its sources and malware priors differ, "
              "and the family holdout caps families and excludes packages seen on other A sides. Novelty "
              "uses exact ordered permission profiles. Permission count can act as a shortcut.",
              "Group-bootstrap intervals describe these cohorts. A groups malware families and benign packages. "
              "B uses packages, including mixed-label packages. A degenerate family recall interval reflects "
              "replication of one sampled family.",
              "A/B supply binary permission-vector labels. Indian category truth, SDK attribution, full "
              "static scanner coverage and app-level Can't judge rates are unavailable for A/B. Fixture "
              "results describe policy and coverage for the tagged cases.",
              f"<!-- lv7-attempt {identity} end -->"]
    return "\n\n".join(parts) + "\n"


def operations(args, resolve, *, clock=now_utc, admission=admit, launch=spawn_worker, fault=no_fault,
               publish=publish_attempt, log=print):
    c = resolve("close" if args.close_reserved else ("publish" if args.publish_only else "preflight"))
    if args.close_reserved or args.publish_only:
        with locked(c):
            if args.publish_only:
                publish(c, args.attempt)
            else:
                close_reserved(c, args.attempt, args.reason, clock, fault)
        return
    if args.preflight_only:
        with locked(c, read_only=True):
            attempts = read_state(c, lag="inspect")
            admission(c)
            launch(c)
            date_ok = False
            try:
                authorize(c, attempts, argparse.Namespace(again=None, reason=FIRST_REASON), clock())
                date_ok = True
            except (Refusal, OSError, ValueError, KeyError, TypeError):
                pass
            log(f"Preflight passed. Manifest {c.digest}. Holdout {c.holdout}. Lv5 cache {B_SNAPSHOT_SHA}. "
                f"Spent={bool(attempts)}. Date and approval eligible={date_ok}.")
        return

    with locked(c) as lock:
        # Re-resolve the candidate and inputs while holding the persistent lock.
        current = resolve("preflight")
        require((current.commit, current.digest, current.common) == (c.commit, c.digest, c.common),
                "S1", "preflight", "candidate-changed-under-lock")
        c = current
        lock_identity(c, lock)
        attempts = read_state(c)
        authorize(c, attempts, args, clock())
        inputs = admission(c)
        launch(c)  # Smoke worker on fixed synthetic probes before any durable reservation.
        current = resolve("preflight")
        require((current.commit, current.digest, current.common) == (c.commit, c.digest, c.common),
                "S1", "preflight", "candidate-changed-after-smoke")
        lock_identity(c, lock)
        require(read_state(c) == attempts, "S2", "state", "history-changed-after-smoke")
        now = clock()
        day, authorization, reason = authorize(c, attempts, args, now)
        cache_root = c.root / CACHE_ROOT
        private_dir(cache_root)
        require(not os.path.lexists(c.root / run_path(len(attempts) + 1)),
                "S4", "seal", "cache-already-exists")
        reservation = reserve(c, attempts, day, authorization, reason, now, fault=fault)
        attempts.append(reservation)
        stage = None
        try:
            directory = cache_root / worker_stage_name(int(reservation.reserved["id"]), reservation.reserved_sha)
            directory.mkdir(mode=0o700)
            stage = directory
            fault("before-protected-worker")
            launch(c, reservation=reservation, lock=lock, stage=stage)
            fault("after-protected-worker")
            digest, (_, tables, india) = seal(c, reservation.reserved, stage, inputs.india, inputs.india_sha, fault)
            headline = point_headline(tables, india, inputs.helper)
            row = reservation.reserved
            complete = dict(row, status="complete", finished_utc=iso(clock()), headline_outcome=headline,
                            counts=counts_cell(tables.counts, inputs.time.counts, india_count(india)),
                            cache_path=run_path(int(row["id"])), cache_sha256=digest)
        except Exception as error:
            phase, code = ((error.phase, error.code) if isinstance(error, Refusal) else ("scoring", "failed"))
            failed = dict(reservation.reserved, status="failed", finished_utc=iso(clock()),
                          headline_outcome=f"failed:{phase}:{code}")
            terminalize(c, attempts, failed, fault=fault)
            raise
        finally:
            if stage is not None and stage.is_dir():
                shutil.rmtree(stage)
        terminalize(c, attempts, complete, fault=fault)
        fault("after-completion")
        try:
            publish(c, int(complete["id"]))
        except Exception:
            log(f"Attempt {complete['id']} completed. Recover with --publish-only --attempt {complete['id']}.")
            raise Refusal("S4", "publish", "completed-attempt-report-failed") from None
        log(f"Attempt {complete['id']} completed and published.")


def parse_cli(argv):
    def checked_reason(value):
        if not reason_text(value):
            raise argparse.ArgumentTypeError("Use a nonblank single-line reason without pipes or control characters.")
        return value

    def positive_id(value):
        if not re.fullmatch(r"[1-9][0-9]{0,8}", value):
            raise argparse.ArgumentTypeError("Use a positive decimal attempt ID.")
        return int(value)

    class ModeParser(argparse.ArgumentParser):
        def error(self, _message):
            super().error("S3 entry invalid-mode-arguments")

    parser = ModeParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--real", action="store_true")
    modes.add_argument("--preflight-only", action="store_true")
    modes.add_argument("--publish-only", action="store_true")
    modes.add_argument("--close-reserved", action="store_true")
    parser.add_argument("--reason", type=checked_reason)
    parser.add_argument("--again", type=checked_reason)
    parser.add_argument("--previous", type=positive_id)
    parser.add_argument("--attempt", type=positive_id)
    args = parser.parse_args(argv)
    options = (args.reason is not None, args.again is not None, args.previous is not None, args.attempt is not None)
    allowed = ({(True, False, False, False), (False, True, True, False)} if args.real else
               {(args.close_reserved, False, False, args.close_reserved or args.publish_only)})
    if options not in allowed or len(set(a.split("=", 1)[0] for a in argv if a.startswith("--"))) != sum(
            a.startswith("--") for a in argv):
        parser.error("Invalid arguments for the selected mode.")
    return args


def main(argv=None, *, resolve=None, operate=operations, env=os.environ, clock=now_utc):
    args = list(sys.argv[1:] if argv is None else argv)
    if SAFETY_ENV in env:
        print("S3 entry inherited-authorization", file=sys.stderr)
        return 1
    try:
        if args[:1] == ["--_worker"]:
            with audited(Offline()):
                worker_main(args, clock=clock)
            return 0
        parsed = parse_cli(args)
        resolve = resolve or (lambda mode: candidate(ROOT, clock, env=env, mode=mode))
        with audited(Offline()):
            operate(parsed, resolve, clock=clock)
    except SystemExit as error:
        return error.code
    except Refusal as error:
        print(error, file=sys.stderr)
        return 1
    except Exception:
        # Exception messages from CSV, estimator and platform code can include local identifiers.
        print("S1 operation input-or-runtime-failure", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    if Path(sys.executable) != interpreter(ROOT):
        sys.exit("S1 entry wrong-interpreter")
    # With -S, add the pinned venv's packages explicitly without executing .pth or site hooks.
    packages = ROOT / ".venv" / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages"
    sys.path.append(str(packages.resolve()))
    sys.exit(main())
