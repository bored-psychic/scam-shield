"""Offline, blind development-pool review. No models, scoring, or real-test reads.

    .venv/bin/python src/review_pool.py --reviewer prajval
    .venv/bin/python src/review_pool.py --reviewer reviewer2 --sample second --first-reviewer prajval
    .venv/bin/python src/review_pool.py --reviewer prajval --revisit-groups 1,2
    .venv/bin/python src/review_pool.py --reviewer prajval --revisit-unsure
    .venv/bin/python src/review_pool.py --reviewer prajval --tag-gambling

Only the owner runs these commands on private inputs. Development/tests use invented
CSVs. The screen projects masked text and allowlisted metadata only. Local integer
groups reproduce the normalized char-5 Jaccard >= .70 transitive merging in
score_pool_muril_relabel_v1, including short-string and empty-string behavior.

One JSONL entry covers a group or one variant; latest entry per row wins. A variant
batch is saved only after every variant has both answers. Back reopens the previous
group without revealing earlier answers. Unsure means insufficient evidence.
Press x at either answer prompt to pause and resume later with the same command.
Session manifests lock input fingerprints and order. The second-review sample is
created once and reused even if the first reviewer later makes corrections.
Pool-only revisit passes start the selected groups again on each invocation.
Gambling tags use a separate log and resume at the next untagged candidate.
"""
import argparse
import csv
import fcntl
import hashlib
import io
import json
import math
import os
from pathlib import Path
import random
import re
import stat
import subprocess
import sys
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone

from neardup import normalise
from pii import MASKS_V2

ROOT = Path(__file__).absolute().parents[1]
POOL = ROOT / "data/collected/phones/pool.csv"
SCORED = ROOT / "data/collected/phones/pool_scored_v1.csv"
REVIEW_DIR = ROOT / "data/collected/phones/review"
FRESH_DIR = ROOT / "data/collected/fresh_v1"
FRESH = FRESH_DIR / "fresh.csv"
SEED = 20261110
FRAUD = {"f": "fraud", "1": "fraud", "n": "non-fraud", "2": "non-fraud", "u": "unsure"}
PURPOSE = {"s": "service", "q": "service", "p": "promotion", "w": "promotion", "m": "personal", "o": "other"}
LANGUAGES = {"en", "hi", "kn", "hinglish", "mixed", "unknown"}
SENDERS = {"dlt_header", "short_code", "mobile_number", "other", "n/a"}
LEVELS = {"suspicious", "likely_scam", "promotional", "no_warning_signs", "cant_judge"}
GAMBLING_PATTERN = re.compile(
    r"rummy|ludo|jackpot|casino|poker|teen ?patti|betting|\bbet\b|spin|real cash|win cash|"
    r"fantasy|dream11|my11circle|jeeto|satta|matka|lottery", re.IGNORECASE)


class ReviewError(Exception):
    """Only source-defined, non-private messages may be shown to the operator."""


def require(condition, message="Local input is invalid or inconsistent."):
    if not condition:
        raise ReviewError(message)


def lexical_path(value):
    """Pure path-name check, including protected components hidden by '..'."""
    path = Path(value).expanduser()
    absolute = Path(os.path.abspath(path))
    for candidate in (path, absolute):
        parts = tuple(p.lower() for p in candidate.parts)
        require(not any(a == "data" and b == "real" for a, b in zip(parts, parts[1:])),
                "Protected real-test paths are refused.")
        require("real_test_v1.csv" not in parts, "Protected real-test paths are refused.")
    return absolute


def checked_path(value):
    """Reject protected names first, then symlinks without following targets."""
    path = lexical_path(value)
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current /= part
        require(not current.is_symlink(), "Symlink paths are refused.")
    return path


def reviewer_id(value):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}", value),
            "Reviewer id must use 1–40 ASCII letters, numbers, underscores or hyphens.")
    return value


def output_path(name, directory=None):
    directory = checked_path(REVIEW_DIR if directory is None else directory)
    require(directory in (checked_path(REVIEW_DIR), checked_path(FRESH_DIR)),
            "Review output must stay in a local review directory.")
    path = checked_path(directory / name)
    require(path.parent == directory, "Review output must stay in the local review directory.")
    ignored = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", "--", str(path)],
                             capture_output=True, check=False)
    require(ignored.returncode == 0, "Review output must be git-ignored.")
    return path


def reviewer_path(reviewer, directory=None):
    return output_path(f"labels_{reviewer_id(reviewer)}.jsonl", directory)


def gambling_path(reviewer, directory=None):
    return output_path(f"gambling_{reviewer_id(reviewer)}.jsonl", directory)


def read_bytes(path):
    path = checked_path(path)
    require(path.is_file(), "A required local input file is missing.")
    return path.read_bytes()


def csv_rows(payload, required):
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig"), newline=""))
    fields = reader.fieldnames or []
    require(len(fields) == len(set(fields)) and required <= set(fields),
            "Local CSV schema is invalid.")
    rows = list(reader)
    require(rows and all(None not in r and all(v is not None for v in r.values()) for r in rows),
            "Local CSV rows are invalid.")
    return rows


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def merged_ids(original, texts):
    """Exact prior merger, without importing an evaluator or model machinery."""
    parent = list(range(len(original)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        parent[root(j)] = root(i)

    first = {}
    for i, group in enumerate(original):
        if group in first:
            union(i, first[group])
        first[group] = i
    shingles = []
    for text in texts:
        t = normalise(text)
        shingles.append(frozenset(t[i:i+5] for i in range(len(t)-4)) if len(t) >= 5
                        else frozenset({t}) if t else frozenset())
    for i, a in enumerate(shingles):
        for j in range(i):
            b = shingles[j]
            if a and b and min(len(a), len(b)) >= .70 * max(len(a), len(b)):
                inter = len(a & b)
                if 10 * inter >= 7 * (len(a) + len(b) - inter):
                    union(i, j)
    ids = {}
    return [ids.setdefault(root(i), len(ids)) for i in range(len(original))]


@dataclass(frozen=True)
class Variant:
    id: str
    text: str
    language: str
    sender_kind: str


@dataclass(frozen=True)
class Group:
    id: int
    variants: tuple

    @property
    def ids(self):
        return tuple(v.id for v in self.variants)


@dataclass(frozen=True)
class Cohort:
    groups: tuple
    flagged: frozenset
    false_alarms: frozenset
    pool_sha256: str
    scored_sha256: str | None
    input_kind: str = "pool"


def load_cohort(pool=POOL, scored=SCORED):
    # Check BOTH paths before reading either, including explicit protected overrides.
    pool, scored = checked_path(pool), checked_path(scored)
    raw_pool, raw_scored = read_bytes(pool), read_bytes(scored)
    rows = csv_rows(raw_pool, {"id", "text", "group_id", "label", "language", "sender_kind"})
    require(all(r["id"] and r["group_id"] and r["label"] in {"0", "1"} for r in rows))
    require(len({r["id"] for r in rows}) == len(rows))
    original_map = {}
    original = [original_map.setdefault(r["group_id"], len(original_map)) for r in rows]
    merged = merged_ids(original, [r["text"] for r in rows])
    observations = csv_rows(raw_scored, {"head", "row_id", "label", "group_id", "level", "status"})
    seen, flagged, false_alarms = set(), set(), set()
    for observation in observations:
        if observation["head"] != "muril":
            continue
        i = int(observation["row_id"])
        require(0 <= i < len(rows) and i not in seen)
        seen.add(i)
        require(int(observation["group_id"]) == original[i]
                and observation["label"] == rows[i]["label"])
        require(observation["status"] == "ok" and observation["level"] in LEVELS,
                "MuRIL observations must have complete successful coverage.")
        for key in ("language", "sender_kind"):
            if key in observation:
                require(observation[key] == rows[i][key])
        if observation["level"] in {"suspicious", "likely_scam"}:
            flagged.add(merged[i])
            if rows[i]["label"] == "0":
                false_alarms.add(merged[i])
    require(len(seen) == len(rows), "MuRIL observations must have complete successful coverage.")
    groups = {}
    for gid, row in zip(merged, rows):
        # Whitelist projection: private annotation/prediction metadata is discarded.
        variant = Variant(row["id"], MASKS_V2(row["text"]),
                          row["language"] if row["language"] in LANGUAGES else "unknown",
                          row["sender_kind"] if row["sender_kind"] in SENDERS else "unknown")
        groups.setdefault(gid, []).append(variant)
    return Cohort(tuple(Group(gid, tuple(v)) for gid, v in groups.items()),
                  frozenset(flagged), frozenset(false_alarms), digest(raw_pool), digest(raw_scored))


def load_fresh(path=FRESH):
    """Selected fresh groups only; no pool, scored CSV, or overlap reference reads.

    Preserve the intake's groups rather than merging or splitting them again.
    The full file fingerprint anchors even unselected rows for later comparison.
    """
    payload = read_bytes(path)
    rows = csv_rows(payload, {"id", "text", "group_id", "group_size", "source", "sender_kind", "language",
                              "selected", "inclusion_prob", "overlap_pool", "overlap_train"})
    require(len({row["id"] for row in rows}) == len(rows))
    mapping, selected, groups = {}, {}, {}
    for row in rows:
        require(row["id"] and row["group_id"] and row["selected"] in {"0", "1"})
        gid = mapping.setdefault(row["group_id"], len(mapping))
        include = row["selected"] == "1"
        require(gid not in selected or selected[gid] == include,
                "Fresh selection must be consistent within each group.")
        selected[gid] = include
        if include:
            groups.setdefault(gid, []).append(Variant(row["id"], MASKS_V2(row["text"]),
                row["language"] if row["language"] in LANGUAGES else "unknown",
                row["sender_kind"] if row["sender_kind"] in SENDERS else "unknown"))
    require(groups, "The fresh file has no selected groups ready for review.")
    return Cohort(tuple(Group(gid, tuple(variants)) for gid, variants in groups.items()),
                  frozenset(), frozenset(), digest(payload), None, "fresh")


def terminal_text(text):
    """Mask again at the display boundary; neutralize terminal controls and links.

    No URL parsing, lookup, or requests. Defanging prevents ordinary terminals
    from turning a message URL into a clickable link. Bidi controls are removed.
    """
    masked = MASKS_V2(text)
    safe = "".join(c for c in masked if c == "\n" or not unicodedata.category(c).startswith("C"))
    return safe.replace("://", "[:]//").replace(".", "[.]")


def render_group(group, position, total):
    lines = [f"Group {group.id} | {position}/{total} | Variants: {len(group.variants)}"]
    for i, variant in enumerate(group.variants, 1):
        language = variant.language if variant.language in LANGUAGES else "unknown"
        sender = variant.sender_kind if variant.sender_kind in SENDERS else "unknown"
        experimental = " (experimental)" if language in {"hi", "kn", "hinglish"} else ""
        lines.extend([f"\nVariant {i} | language: {language}{experimental} | sender_kind: {sender}",
                      terminal_text(variant.text)])
    return "\n".join(lines)


def ordered_groups(cohort, selected=None):
    selected = set(selected) if selected is not None else {g.id for g in cohort.groups}
    first = sorted(selected & cohort.false_alarms)
    rest = sorted(selected - cohort.false_alarms)
    rng = random.Random(SEED)
    rng.shuffle(first)
    rng.shuffle(rest)
    return first + rest


@dataclass
class ReviewLog:
    reviewer: str | None
    pool_sha256: str | None
    members: dict
    latest: dict
    file_sha256: str | None = None

    def complete(self, group_id):
        return all((group_id, row_id) in self.latest for row_id in self.members[group_id])


def read_log(path):
    """Read only local review files; malformed/truncated lines fail closed."""
    path = checked_path(path)
    require(path.parent in (checked_path(REVIEW_DIR), checked_path(FRESH_DIR)),
            "Review files must be in a local review directory.")
    # Enforce the ignore rule for reads too; no review-file contents in errors.
    require(path == output_path(path.name, path.parent))
    log = ReviewLog(None, None, {}, {})
    if not path.exists():
        return log
    payload = read_bytes(path)
    log.file_sha256 = digest(payload)
    require(not payload or payload.endswith(b"\n"), "Review log has an incomplete line; no data were changed.")
    for line in payload.splitlines():
        record = json.loads(line)
        require(isinstance(record, dict))
        require(record.get("version") == 1)
        reviewer = reviewer_id(record.get("reviewer"))
        fingerprint = record.get("pool_sha256")
        require(isinstance(fingerprint, str) and re.fullmatch(r"[0-9a-f]{64}", fingerprint))
        require(log.reviewer in (None, reviewer) and log.pool_sha256 in (None, fingerprint))
        require(path.name == f"labels_{reviewer}.jsonl")
        log.reviewer, log.pool_sha256 = reviewer, fingerprint
        gid, ids, members = record.get("group_id"), record.get("ids"), record.get("group_ids")
        require(type(gid) is int and gid >= 0)
        require(isinstance(ids, list) and ids and all(isinstance(i, str) and i for i in ids))
        require(isinstance(members, list) and members and all(isinstance(i, str) and i for i in members))
        require(len(set(ids)) == len(ids) and len(set(members)) == len(members) and set(ids) <= set(members))
        require(gid not in log.members or log.members[gid] == tuple(members))
        log.members[gid] = tuple(members)
        require(record.get("fraud") in FRAUD.values() and record.get("purpose") in PURPOSE.values())
        seconds = record.get("seconds_spent")
        require(type(seconds) in (int, float) and math.isfinite(seconds) and seconds >= 0)
        timestamp = datetime.fromisoformat(record.get("utc_time", ""))
        require(timestamp.utcoffset() is not None and timestamp.utcoffset().total_seconds() == 0)
        for row_id in ids:
            log.latest[(gid, row_id)] = record
    return log


def validate_log(log, cohort, reviewer):
    require(log.reviewer in (None, reviewer) and log.pool_sha256 in (None, cohort.pool_sha256),
            "Review belongs to a different reviewer or pool snapshot.")
    members = {g.id: g.ids for g in cohort.groups}
    require(all(gid in members and ids == members[gid] for gid, ids in log.members.items()))


def revisit_order(cohort, log, requested=None, unsure=False):
    """Selection is never rendered; variant judgements retain latest-per-row semantics."""
    selected = set()
    if requested is not None:
        require(isinstance(requested, str) and re.fullmatch(r"[0-9]+(?:,[0-9]+)*", requested),
                "Revisit groups must be comma-separated local integer group ids.")
        selected.update(int(value) for value in requested.split(","))
    require(selected <= {g.id for g in cohort.groups}, "Revisit group ids are outside this cohort.")
    if unsure:
        selected.update(gid for (gid, _), record in log.latest.items() if record["fraud"] == "unsure")
    return ordered_groups(cohort, selected)


def gambling_candidates(cohort, log):
    require(all(g.id in log.members and log.complete(g.id) for g in cohort.groups),
            "Complete both review questions for every group before gambling tagging.")
    selected = set()
    for group in cohort.groups:
        purposes = {log.latest[(group.id, row_id)]["purpose"] for row_id in group.ids}
        if "other" in purposes or ("promotion" in purposes and any(
                GAMBLING_PATTERN.search(variant.text) for variant in group.variants)):
            selected.add(group.id)
    return ordered_groups(cohort, selected)


def read_gambling_log(path, cohort, reviewer):
    """A separate append-only group tag log; no change to the label schema."""
    path = checked_path(path)
    require(path == gambling_path(reviewer, path.parent))
    latest = {}
    if not path.exists():
        return latest
    payload = read_bytes(path)
    require(not payload or payload.endswith(b"\n"), "Gambling log has an incomplete line; no data were changed.")
    members = {g.id: list(g.ids) for g in cohort.groups}
    fields = {"version", "group_id", "ids", "gambling", "reviewer", "pool_sha256", "utc_time"}
    for line in payload.splitlines():
        record = json.loads(line)
        require(isinstance(record, dict) and set(record) == fields)
        gid = record["group_id"]
        require(type(record["version"]) is int and record["version"] == 1)
        require(type(gid) is int and gid in members and record["ids"] == members[gid])
        require(type(record["gambling"]) is bool)
        require(record["reviewer"] == reviewer and record["pool_sha256"] == cohort.pool_sha256,
                "Gambling review belongs to a different reviewer or pool snapshot.")
        timestamp = datetime.fromisoformat(record["utc_time"])
        require(timestamp.utcoffset() is not None and timestamp.utcoffset().total_seconds() == 0)
        latest[gid] = record
    return latest


def gambling_loop(cohort, reviewer, order, fd, latest, input_fn=input, output_fn=print):
    output_fn("Rubric: docs/plans/sms_v2_rubric_v1.md. Read it before labelling.")
    output_fn("Fraud = the text itself shows a cheat (F1-F6). A link alone is never enough. "
              "Offers and lead generation are non-fraud. Unsure only when the text cannot tell.")
    groups = {g.id: g for g in cohort.groups}
    done = set(latest) & set(order)
    index = next((i for i, gid in enumerate(order) if gid not in done), len(order))
    output_fn("Local blind gambling review. Judge whether the promotion involves real money.")
    while index < len(order):
        group = groups[order[index]]
        output_fn(render_group(group, index + 1, len(order)))
        answer = ask("Real-money gaming or betting promotion? [y]es / [n]o; [b] back; [x] quit",
                     {"y", "n"}, input_fn, output_fn)
        if answer == "x":
            output_fn("Gambling review paused. Run the same command to resume.")
            return
        if answer == "b":
            index = max(0, index - 1)
            continue
        append_records(fd, [dict(version=1, group_id=group.id, ids=list(group.ids),
            gambling=answer == "y", reviewer=reviewer, pool_sha256=cohort.pool_sha256,
            utc_time=datetime.now(timezone.utc).isoformat())])
        done.add(group.id)
        index = next((i for i in range(index + 1, len(order)) if order[i] not in done), len(order))
    output_fn(f"Gambling review complete: {len(done)} groups.")


def second_sample(cohort, first_log, size=60):
    """Seeded enrichment, then fill equally from flag strata where available.

    Reserve representation from each flag stratum, then >=15 fraud and >=15
    promotion groups when available (axes may overlap). Full first-review groups
    qualify if any variant has the answer. Fill toward half from each flag
    stratum; depleted strata yield their slots to the other stratum.
    """
    size = min(size, len(cohort.groups))
    require(size >= 0)
    population = sorted(g.id for g in cohort.groups)
    random.Random(SEED).shuffle(population)
    fraud, promo = set(), set()
    for group in cohort.groups:
        if group.id in first_log.members and first_log.complete(group.id):
            answers = [first_log.latest[(group.id, i)] for i in group.ids]
            if any(a["fraud"] == "fraud" for a in answers):
                fraud.add(group.id)
            if any(a["purpose"] == "promotion" for a in answers):
                promo.add(group.id)
    chosen = set()

    def add_from(candidates, count):
        while count > 0 and len(chosen) < size:
            available = [g for g in population if g in candidates and g not in chosen]
            if not available:
                break
            # Favor the currently underrepresented flag stratum; shuffled ties.
            counts = Counter(g in cohort.flagged for g in chosen)
            gid = min(available, key=lambda g: counts[g in cohort.flagged])
            chosen.add(gid)
            count -= 1

    for stratum in (set(cohort.flagged), set(population) - cohort.flagged):
        add_from(stratum, 1)
    add_from(fraud & promo, min(15, len(fraud & promo)))
    for category in (fraud, promo):
        add_from(category, min(15, len(category)) - len(chosen & category))
    add_from(set(population), size - len(chosen))
    require(len(chosen) == size)
    require(len(chosen & fraud) >= min(15, len(fraud), size))
    require(len(chosen & promo) >= min(15, len(promo), size))
    return ordered_groups(cohort, chosen)


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")


def create_manifest(path, value):
    """Exclusive creation only; manifests are never rewritten."""
    fd = os.open(output_path(path.name, path.parent), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(json_bytes(value))
        stream.flush()
        os.fsync(stream.fileno())


def sample_manifest(cohort, first_reviewer, directory=None):
    path = output_path("sample_second.json", directory)
    expected = dict(version=1, seed=SEED, pool_sha256=cohort.pool_sha256,
                    scored_sha256=cohort.scored_sha256, first_reviewer=first_reviewer)
    if not path.exists():
        source = reviewer_path(first_reviewer, directory)
        message = "The first reviewer must finish complete judgements for every group before creating the second-review sample."
        require(source.is_file(), message)
        log = read_log(source)
        validate_log(log, cohort, first_reviewer)
        require(cohort.groups and all(group.id in log.members and log.complete(group.id)
                                      for group in cohort.groups), message)
        value = dict(expected, groups=second_sample(cohort, log), first_review_sha256=log.file_sha256)
        try:
            create_manifest(path, value)
        except FileExistsError:
            pass  # Another local reviewer froze it first; verify below.
    value = json.loads(read_bytes(path))
    require(all(value.get(k) == v for k, v in expected.items()), "The fixed second-review sample belongs to different inputs.")
    groups = value.get("groups")
    require(isinstance(groups, list) and all(type(g) is int for g in groups))
    require(len(groups) == len(set(groups)) == min(60, len(cohort.groups)))
    require(set(groups) <= {g.id for g in cohort.groups})
    return groups


def session_order(cohort, reviewer, sample, first_reviewer, directory=None):
    path = output_path(f"session_{reviewer}.json", directory)
    expected = dict(version=1, seed=SEED, reviewer=reviewer, sample=sample,
                    pool_sha256=cohort.pool_sha256, scored_sha256=cohort.scored_sha256,
                    first_reviewer=first_reviewer if sample == "second" else None)
    order = sample_manifest(cohort, first_reviewer, directory) if sample == "second" else ordered_groups(cohort)
    value = dict(expected, groups=order)
    if path.exists():
        require(json.loads(read_bytes(path)) == value,
                "Session inputs changed. Resume with the original snapshot, reviewer and sample option.")
    else:
        create_manifest(path, value)
    return order


def judgement(group, ids, fraud, purpose, reviewer, fingerprint, seconds):
    return dict(version=1, ids=list(ids), group_ids=list(group.ids), group_id=group.id,
                fraud=fraud, purpose=purpose, reviewer=reviewer, pool_sha256=fingerprint,
                utc_time=datetime.now(timezone.utc).isoformat(), seconds_spent=round(seconds, 6))


def append_records(fd, records):
    payload = b"".join(json_bytes(r) for r in records)
    while payload:
        written = os.write(fd, payload)
        require(written > 0, "Review write failed.")
        payload = payload[written:]
    os.fsync(fd)


def ask(prompt, choices, input_fn, output_fn, variants=False):
    while True:
        try:
            key = input_fn(prompt).strip().lower()
        except (EOFError, KeyboardInterrupt):
            return "x"
        if key in choices or key in {"b", "x"} or (variants and key == "v"):
            return key
        output_fn("Please enter one of the displayed keys.")


def collect_answers(group, input_fn, output_fn, clock):
    started = clock()
    fraud_prompt = "Fraud status: [f/1]raud / [n/2]on-fraud / [u]nsure (insufficient evidence)"
    purpose_prompt = "Purpose: [s/q]ervice / [p/w]romotion / [m] personal / [o]ther"
    controls = "; [v] variants separately; [b] back; [x] quit: "
    fraud = ask(fraud_prompt + controls, FRAUD, input_fn, output_fn, variants=True)
    if fraud in {"b", "x"}:
        return fraud, [], 0
    purpose = None
    if fraud != "v":
        purpose = ask(purpose_prompt + controls, PURPOSE, input_fn, output_fn, variants=True)
        if purpose in {"b", "x"}:
            return purpose, [], 0
    if fraud != "v" and purpose != "v":
        elapsed = max(0, clock() - started)
        return "save", [(group.ids, FRAUD[fraud], PURPOSE[purpose], elapsed)], elapsed
    answers = []
    for i, variant in enumerate(group.variants, 1):
        output_fn(f"Variant {i}\n{terminal_text(variant.text)}")
        fraud = ask(fraud_prompt + "; [b] back; [x] quit: ", FRAUD, input_fn, output_fn)
        if fraud in {"b", "x"}:
            return fraud, [], 0
        purpose = ask(purpose_prompt + "; [b] back; [x] quit: ", PURPOSE, input_fn, output_fn)
        if purpose in {"b", "x"}:
            return purpose, [], 0
        answers.append(((variant.id,), FRAUD[fraud], PURPOSE[purpose]))
    elapsed = max(0, clock() - started)
    # Split total group time across rows: summing entry times recovers group time.
    return "save", [(*a, elapsed / len(answers)) for a in answers], elapsed


def review_loop(cohort, reviewer, order, fd, log, input_fn=input, output_fn=print, clock=time.monotonic,
                revisit=False):
    output_fn("Rubric: docs/plans/sms_v2_rubric_v1.md. Read it before labelling.")
    output_fn("Fraud = the text itself shows a cheat (F1-F6). A link alone is never enough. "
              "Offers and lead generation are non-fraud. Unsure only when the text cannot tell.")
    validate_log(log, cohort, reviewer)
    groups = {g.id: g for g in cohort.groups}
    require(len(order) == len(set(order)) and set(order) <= set(groups))
    done = set() if revisit else {gid for gid in log.members if log.complete(gid)}
    if not revisit:
        require(set(log.members) <= set(order), "Review log contains groups outside this session.")
    index = next((i for i, gid in enumerate(order) if gid not in done), len(order))
    output_fn("Local blind review. Judge both axes independently. Unsure means insufficient evidence.")
    if revisit:
        output_fn("Revisit pass: saved answers remain hidden. Re-running restarts this selected pass; latest answers win.")
    # Resume retains timing from the most recent complete judgements per group.
    timings = {}
    for gid in done:
        records = {id(log.latest[(gid, row_id)]): log.latest[(gid, row_id)] for row_id in groups[gid].ids}
        timings[gid] = sum(r["seconds_spent"] for r in records.values())
    timing_shown = False

    def timing():
        nonlocal timing_shown
        if len(done) >= 30 and not timing_shown:
            mean = sum(timings.values()) / len(timings)
            output_fn(f"Timing: {mean:.1f} seconds/group; estimated time for the rest: "
                      f"{mean * (len(order) - len(done)) / 60:.1f} minutes.")
            timing_shown = True

    timing()
    while index < len(order):
        group = groups[order[index]]
        output_fn(render_group(group, index + 1, len(order)))
        action, answers, elapsed = collect_answers(group, input_fn, output_fn, clock)
        if action == "x":
            if revisit:
                output_fn("Review paused. Saved judgements remain local. Run the same command to restart the selected revisit pass.")
            else:
                output_fn("Review paused. Use [x] quit to pause at either prompt. Saved judgements remain local. Run the same command to resume.")
            return
        if action == "b":
            index = max(0, index - 1)
            continue
        records = [judgement(group, ids, fraud, purpose, reviewer, cohort.pool_sha256, seconds)
                   for ids, fraud, purpose, seconds in answers]
        append_records(fd, records)
        done.add(group.id)
        timings[group.id] = elapsed
        timing()
        index = next((i for i in range(index + 1, len(order)) if order[i] not in done), len(order))
    output_fn(f"Review complete: {len(done)} groups.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reviewer", required=True)
    parser.add_argument("--sample", choices=["all", "second"], default="all")
    parser.add_argument("--first-reviewer", default="prajval")
    parser.add_argument("--input", choices=["pool", "fresh"], default="pool")
    parser.add_argument("--fresh-file", type=Path, default=FRESH)
    parser.add_argument("--pool", type=Path, default=POOL)
    parser.add_argument("--scored", type=Path, default=SCORED)
    parser.add_argument("--revisit-groups", help="Comma-separated local integer group ids; may combine with --revisit-unsure")
    parser.add_argument("--revisit-unsure", action="store_true")
    parser.add_argument("--tag-gambling", action="store_true")
    args = parser.parse_args(argv)
    fd = None
    try:
        reviewer, first = reviewer_id(args.reviewer), reviewer_id(args.first_reviewer)
        revisit = args.revisit_groups is not None or args.revisit_unsure
        special = revisit or args.tag_gambling
        require(not special or (args.input == "pool" and args.sample == "all"),
                "Revisit and gambling modes require pool input and the all sample.")
        require(not (revisit and args.tag_gambling), "Run revisit and gambling tagging as separate passes.")
        require(args.sample != "second" or reviewer != first, "Second reviewer must use a separate id.")
        cohort = load_fresh(args.fresh_file) if args.input == "fresh" else load_cohort(args.pool, args.scored)
        directory = FRESH_DIR if args.input == "fresh" else REVIEW_DIR
        # Preflight before creating even an empty second-reviewer file or session.
        if args.sample == "second":
            sample_manifest(cohort, first, directory)
        path = reviewer_path(reviewer, directory)
        log = read_log(path)
        validate_log(log, cohort, reviewer)
        if revisit:
            order = revisit_order(cohort, log, args.revisit_groups, args.revisit_unsure)
        elif args.tag_gambling:
            order = gambling_candidates(cohort, log)
            path = gambling_path(reviewer, directory)
            read_gambling_log(path, cohort, reviewer)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        require(stat.S_ISREG(os.fstat(fd).st_mode), "Review output must be a regular file.")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ReviewError("This reviewer is already active in another terminal.") from None
        if args.tag_gambling:
            gambling_loop(cohort, reviewer, order, fd, read_gambling_log(path, cohort, reviewer))
        else:
            log = read_log(path)
            validate_log(log, cohort, reviewer)
            if revisit:
                order = revisit_order(cohort, log, args.revisit_groups, args.revisit_unsure)
                review_loop(cohort, reviewer, order, fd, log, revisit=True)
            else:
                order = session_order(cohort, reviewer, args.sample, first, directory)
                review_loop(cohort, reviewer, order, fd, log)
        return 0
    except ReviewError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Review interrupted. Run the same command to resume saved judgements.", file=sys.stderr)
        return 130
    except Exception:
        # Parser/OS exceptions may contain private CSV values: never echo them.
        print("Review could not read or save local files. No existing lines were rewritten.", file=sys.stderr)
        return 1
    finally:
        if fd is not None:
            os.close(fd)


if __name__ == "__main__":
    raise SystemExit(main())
