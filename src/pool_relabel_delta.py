"""Offline counts-only comparison of old labels, latest reviews and saved verdicts.

Run only after the blind revisit, gambling tagging and adjudication passes:
    .venv/bin/python src/pool_relabel_delta.py

No model is loaded or scored. Only load_cohort handles masked text for the fixed
grouping algorithm; this module projects pool metadata to id, group_id and label.
No message, row identity, original group name or input path enters the report.
"""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass
import io
import math
import os
from pathlib import Path
import sys
import tempfile

import review_pool as r

AMENDMENT = r.ROOT / "docs/plans/sms_v2_prereg_amendment_1.md"
REPORT = r.ROOT / "reports/pool_relabel_delta_v1.md"
FRAUD = ("fraud", "non-fraud", "unsure")
PURPOSE = ("service", "personal", "promotion", "other")
STRATA = ("Fraud", "Gambling", "Unsure", "Genuine")
HEADS = ("muril", "baseline")
FLAGGED = frozenset({"suspicious", "likely_scam"})


@dataclass(frozen=True)
class Unit:
    group_id: int
    old: int
    fraud: str
    purpose: str
    stratum: str
    levels: dict


@dataclass(frozen=True)
class Delta:
    fingerprints: dict
    groups: tuple
    rows: tuple
    tagged_groups: int
    mixed_fraud_groups: int
    mixed_purpose_groups: int
    mixed_old_groups: int


def stratum(fraud, gambling):
    if fraud == "fraud":
        return "Fraud"
    if fraud == "unsure":
        return "Unsure"
    return "Gambling" if gambling else "Genuine"


def wilson(successes, total):
    if not total:
        return None
    z = 1.959963984540054
    p = successes / total
    divisor = 1 + z*z / total
    centre = (p + z*z / (2*total)) / divisor
    half = z * math.sqrt(p*(1-p)/total + z*z/(4*total*total)) / divisor
    return max(0.0, centre - half), min(1.0, centre + half)


def load_delta(pool=r.POOL, scored=r.SCORED, labels=None, adjudicated=None, gambling=None):
    # Amendment existence is checked before any cohort or review data is read.
    amendment = r.checked_path(AMENDMENT)
    r.require(amendment.is_file(), "Pre-registration amendment 1 is required before label-delta reporting.")
    amendment_hash = r.digest(r.read_bytes(amendment))
    paths = [r.checked_path(path) for path in (
        pool, scored, labels if labels is not None else r.reviewer_path("prajval"),
        adjudicated if adjudicated is not None else r.reviewer_path("adjudicated"),
        gambling if gambling is not None else r.gambling_path("prajval"))]
    pool, scored, labels, adjudicated, gambling = paths
    # Check every path, including optional ones, before reading any input.
    r.require(labels.is_file(), "Prajval's complete review file is required.")
    cohort = r.load_cohort(pool, scored)
    first = r.read_log(labels)
    r.validate_log(first, cohort, "prajval")
    r.require(all(g.id in first.members and first.complete(g.id) for g in cohort.groups),
              "Prajval must complete both review questions for every group before reporting.")
    fingerprints = {"amendment_1": amendment_hash, "pool": cohort.pool_sha256,
                    "scored": cohort.scored_sha256, "labels_prajval": first.file_sha256}
    latest = dict(first.latest)
    if adjudicated.exists():
        overrides = r.read_log(adjudicated)
        r.validate_log(overrides, cohort, "adjudicated")
        latest.update(overrides.latest)
        fingerprints["labels_adjudicated"] = overrides.file_sha256
    tags = {}
    if gambling.exists():
        tag_payload = r.read_bytes(gambling)
        tags = r.read_gambling_log(gambling, cohort, "prajval")
        r.require(tag_payload == r.read_bytes(gambling), "Gambling tags changed during reporting; retry locally.")
        fingerprints["gambling_prajval"] = r.digest(tag_payload)

    raw_pool, raw_scored = r.read_bytes(pool), r.read_bytes(scored)
    r.require(r.digest(raw_pool) == cohort.pool_sha256 and r.digest(raw_scored) == cohort.scored_sha256,
              "Pool inputs changed during reporting; retry locally.")
    reader = csv.DictReader(io.StringIO(raw_pool.decode("utf-8-sig"), newline=""))
    # Deliberate projection: never access the text column here.
    metadata = [{key: row[key] for key in ("id", "group_id", "label")} for row in reader]
    row_groups = {row_id: g.id for g in cohort.groups for row_id in g.ids}
    original_map = {}
    original = [original_map.setdefault(row["group_id"], len(original_map)) for row in metadata]
    levels = {head: {} for head in HEADS}
    observations = r.csv_rows(raw_scored, {"head", "row_id", "label", "group_id", "level", "status"})
    for observation in observations:
        head = observation["head"]
        if head not in levels:
            continue
        index = int(observation["row_id"])
        r.require(0 <= index < len(metadata) and index not in levels[head],
                  "Saved head verdicts must have unique complete coverage.")
        r.require(int(observation["group_id"]) == original[index]
                  and observation["label"] == metadata[index]["label"],
                  "Saved head verdicts do not align with this pool.")
        r.require(observation["status"] == "ok" and observation["level"] in r.LEVELS,
                  "Both saved heads must have complete successful verdicts.")
        levels[head][index] = observation["level"]
    r.require(all(len(values) == len(metadata) for values in levels.values()),
              "Both saved heads must have complete successful verdicts.")
    rows, by_group = [], {}
    for index, row in enumerate(metadata):
        gid = row_groups[row["id"]]
        answer = latest[(gid, row["id"])]
        fraud, purpose = answer["fraud"], answer["purpose"]
        unit = Unit(gid, int(row["label"]), fraud, purpose,
                    stratum(fraud, tags.get(gid, {}).get("gambling", False)),
                    {head: frozenset({levels[head][index]}) for head in HEADS})
        rows.append(unit)
        by_group.setdefault(gid, []).append(unit)
    groups = []
    mixed_fraud = mixed_purpose = mixed_old = 0
    for gid, members in by_group.items():
        frauds = {row.fraud for row in members}
        purposes = {row.purpose for row in members}
        mixed_fraud += len(frauds) > 1
        mixed_purpose += len(purposes) > 1
        mixed_old += len({row.old for row in members}) > 1
        fraud = next(value for value in ("fraud", "unsure", "non-fraud") if value in frauds)
        purpose = next(iter(purposes)) if len(purposes) == 1 else "other"
        groups.append(Unit(gid, max(row.old for row in members), fraud, purpose,
            stratum(fraud, tags.get(gid, {}).get("gambling", False)),
            {head: frozenset().union(*(row.levels[head] for row in members)) for head in HEADS}))
    return Delta(fingerprints, tuple(groups), tuple(rows), len(tags), mixed_fraud, mixed_purpose, mixed_old)


def fraction(numerator, denominator):
    rate = f"{100*numerator/denominator:.2f}%" if denominator else "NA (zero denominator)"
    return f"{numerator}/{denominator} ({rate})"


def render_report(delta):
    # Only allowlisted categories, aggregate numbers, digests and local integer
    # group ids reach these strings. No serialization of an input row is used.
    lines = ["# Pool relabel delta v1", "", "SHA-256 fingerprints:", ""]
    lines.extend(f"- {key}: {value}" for key, value in delta.fingerprints.items())
    lines.extend(["", "Saved final verdicts only; no model fitting, scoring or gate decision.",
        "Latest Prajval answers are overridden per row by latest adjudicated answers, where present.",
        "Group rules: old=1 if any row was 1; fraud if any row is fraud, else unsure if any row is unsure; "
        "mixed purposes count as other. Row counts use each row's own labels and its group gambling tag.",
        "Group flag, Likely scam and Can't judge each mean at least one variant has that verdict; "
        "these events may overlap. Group strata are mutually exclusive.",
        "Gambling tags absent or unanswered count as untagged, never inferred from keywords.",
        f"Gambling coverage: {delta.tagged_groups}/{len(delta.groups)} groups tagged; "
        f"{len(delta.groups)-delta.tagged_groups} untagged.",
        f"Mixed groups: fraud={delta.mixed_fraud_groups}; purpose={delta.mixed_purpose_groups}; "
        f"old label={delta.mixed_old_groups}.", ""])
    for unit_name, units in (("groups", delta.groups), ("rows", delta.rows)):
        lines.extend([f"## Counts by {unit_name}", "", f"Total {unit_name}: {len(units)}", "",
                      "### Old label x new fraud", "", "| Old | fraud | non-fraud | unsure | Total |",
                      "|---|---:|---:|---:|---:|"])
        for old in (0, 1):
            counts = Counter(unit.fraud for unit in units if unit.old == old)
            lines.append(f"| {old} | " + " | ".join(str(counts[value]) for value in FRAUD)
                         + f" | {sum(counts.values())} |")
        lines.extend(["", "### Old label x new purpose", "",
                      "| Old | service | personal | promotion | other | Total |", "|---|---:|---:|---:|---:|---:|"])
        for old in (0, 1):
            counts = Counter(unit.purpose for unit in units if unit.old == old)
            lines.append(f"| {old} | " + " | ".join(str(counts[value]) for value in PURPOSE)
                         + f" | {sum(counts.values())} |")
        counts = Counter(unit.stratum for unit in units)
        lines.extend(["", "### M3 strata", "", "| Stratum | Count |", "|---|---:|"])
        lines.extend(f"| {value} | {counts[value]} |" for value in STRATA)
        lines.append(f"| Total | {sum(counts.values())} |")
        for head in HEADS:
            lines.extend(["", f"### {head}", "", "| Stratum | Flagged | Unflagged | Total | Flagged rate |",
                          "|---|---:|---:|---:|---|"])
            for value in STRATA:
                members = [unit for unit in units if unit.stratum == value]
                flagged = sum(bool(unit.levels[head] & FLAGGED) for unit in members)
                lines.append(f"| {value} | {flagged} | {len(members)-flagged} | {len(members)} | "
                             f"{fraction(flagged, len(members))} |")
            genuine = [unit for unit in units if unit.stratum == "Genuine"]
            lines.extend(["", "M4 genuine false alarms (gambling and unsure excluded):", "",
                          "| Purpose | Suspicious+ FA | Likely-scam FA | Can't judge |",
                          "|---|---|---|---|"])
            for purpose in ("pooled", *PURPOSE):
                members = genuine if purpose == "pooled" else [unit for unit in genuine if unit.purpose == purpose]
                flagged = sum(bool(unit.levels[head] & FLAGGED) for unit in members)
                likely = sum("likely_scam" in unit.levels[head] for unit in members)
                cant = sum("cant_judge" in unit.levels[head] for unit in members)
                lines.append(f"| {purpose} | {fraction(flagged, len(members))} | "
                             f"{fraction(likely, len(members))} | {fraction(cant, len(members))} |")
            fraud = [unit for unit in units if unit.stratum == "Fraud"]
            caught = sum(bool(unit.levels[head] & FLAGGED) for unit in fraud)
            lines.extend(["", f"Fraud recall: {fraction(caught, len(fraud))}."])
            if unit_name == "groups":
                interval = wilson(caught, len(fraud))
                value = (f"[{interval[0]:.6f}, {interval[1]:.6f}]" if interval is not None
                         else "NA (zero fraud groups)")
                lines.append(f"Wilson 95% interval for group fraud recall: {value}.")
            else:
                lines.append("Row rates are descriptive; the recall interval uses groups above.")
    lines.extend(["", "## Local integer group ids", ""])
    cells = (
        ("old=1 & new non-fraud", [g.group_id for g in delta.groups if g.old == 1 and g.fraud == "non-fraud"]),
        ("old=0 & new fraud", [g.group_id for g in delta.groups if g.old == 0 and g.fraud == "fraud"]),
        ("genuine-flagged-by-muril", [g.group_id for g in delta.groups
                                    if g.stratum == "Genuine" and g.levels["muril"] & FLAGGED]))
    for name, ids in cells:
        lines.append(f"- {name}: " + (", ".join(str(gid) for gid in sorted(ids)) or "none"))
    return "\n".join(lines) + "\n"


def write_report(report):
    path = r.checked_path(REPORT)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".pool-relabel-delta-", dir=path.parent)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(report)
            stream.flush()
            os.fsync(stream.fileno())
        r.checked_path(path)
        os.replace(temporary, path)
    finally:
        if temporary is not None and os.path.exists(temporary):
            os.unlink(temporary)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pool", type=Path, default=r.POOL)
    parser.add_argument("--scored", type=Path, default=r.SCORED)
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--adjudicated", type=Path)
    parser.add_argument("--gambling", type=Path)
    args = parser.parse_args(argv)
    try:
        r.checked_path(REPORT)
        delta = load_delta(args.pool, args.scored, args.labels, args.adjudicated, args.gambling)
        write_report(render_report(delta))
        print(f"Counts-only delta report written: {len(delta.groups)} groups; {len(delta.rows)} rows.")
        return 0
    except r.ReviewError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception:
        print("Delta report could not validate local inputs or save counts. No input files were changed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
