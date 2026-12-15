"""Generate the Lv4c row ledger from matching offline replay and report projections."""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re

from scripts.apk_lv4c_diff import (
    ACCESSIBILITY, APK_GOLDEN_TEST, GAMBLING_SOURCE, HEADS, SOURCE_DETAILS, copy_changes, digest,
    named_companions, reason_list,
)


ATTENTION = "NEEDS OWNER ATTENTION"
ACCEPTED = "Accepted by owner: cap displacement"
DISTINCT = "Distinct finding kept visible"
FOLDED = "Duplicate folded into a stronger reason"
INFO = "Information moved to Other observations"
COPY = "Accessibility detail clarified"
COPY_OTHER = "Delivery or fallback copy clarified"
ORDER = "Order only"
GROUPS = (ATTENTION, ACCEPTED, DISTINCT, FOLDED, INFO, COPY, COPY_OTHER, ORDER)
DISTINCT_IDS = {
    "apps.sms", "apps.overlay", "apps.contacts_sms", "apps.packed_library",
    "apps.permission_profile", "apps.gambling_content",
}
WARNING_EFFECTS = {"caution", "danger"}
WARNING_LEVELS = {"suspicious", "likely_scam"}
PRETEXT = "apps.ap11_context"
SIGNED_CAP = ("apps.signature_invalid", "apps.advance_fee_answer", "apps.deposit_answer")
QUESTIONNAIRE_CAP = ("apps.advance_fee_answer", "apps.loan_answer", "apps.deposit_answer")
ACCEPTED_CAPS = {
    "L4C-280d1efa40be95": QUESTIONNAIRE_CAP, "L4C-bc0309da01e3bc": QUESTIONNAIRE_CAP,
    "L4C-d5e81484c944b6": SIGNED_CAP, "L4C-793ece63da5ed1": SIGNED_CAP,
}

# Reviewed pairs still need a matching fold trace and a representative in Why.
COVERAGE = {
    ("apps.sms", "apps.contacts_sms"): "sms_permission",
    ("apps.sms", ACCESSIBILITY): "sms_permission",
    ("apps.overlay", ACCESSIBILITY): "overlay_permission",
    ("apps.accessibility", ACCESSIBILITY): "accessibility_service",
    ("apps.accessibility", "apps.dex_accessibility_overlay"): "accessibility_service",
    ("apps.gambling_keywords", "apps.gambling_disguised"): "same_gambling_name",
    ("apps.gambling_keywords", "apps.gambling_source"): "same_gambling_name",
    ("apps.gambling_keywords", "apps.gambling_content"): "same_gambling_name",
    ("apps.delivery", "apps.gambling_source"): "delivery_source",
    ("apps.label_package_mismatch", "apps.gambling_disguised"): "same_label_mismatch",
    ("apps.label_package_mismatch", "apps.loan_disguised"): "same_label_mismatch",
    ("apps.no_launcher", "apps.hidden_sensitive"): "no_launcher",
    ("apps.no_launcher", "apps.admin_hidden"): "no_launcher",
}


def verified_cover(finding, representatives, support, new):
    titles = dict(new["reasons"])
    keys = {tuple(key) for key in support}
    if not keys:
        return None
    for rep, rep_support in representatives:
        family = COVERAGE.get((finding, rep))
        if (rep not in titles or family is None or any(key[0] != family for key in keys)
                or not keys <= {tuple(key) for key in rep_support}):
            continue
        if rep == ACCESSIBILITY and finding in ("apps.sms", "apps.overlay"):
            named = named_companions(new.get("accessibility_copy", {}).get("detail", ""))
            if not keys <= named:
                continue
        if rep in ("apps.gambling_disguised", "apps.gambling_content") and finding == "apps.gambling_keywords":
            if any(not value.startswith("label:") for _, value in keys):
                continue
        if finding == "apps.delivery":
            detail = new.get("gambling_source_copy", {}).get("detail")
            if len(keys) != 1 or not detail or any(SOURCE_DETAILS.get(value) != detail for _, value in keys):
                continue
        return rep
    return None


def table_rows(markdown, heading):
    section = markdown.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]
    return [[cell.replace(r"\|", "|") for cell in re.split(r"(?<!\\) \| ", line[2:-2])]
            for line in section.splitlines() if line.startswith("| L4C-")]


def load_capture(directory, head, side):
    capture = json.loads((directory / f"{head}-{side}.json").read_text())
    rows = {tuple(key): value for key, value in capture["rows"]}
    effects = {tuple(key): value for key, value in capture["effects"]}
    assert len(rows) == len(capture["rows"]) and rows.keys() == effects.keys()
    return capture, rows, effects


def csv_why(rendered):
    return re.sub(r"`([^`]+)` ", r"\1 — ", rendered).replace("<br>", " | ")


def write_signoff(report_path, capture_dir):
    report = report_path.read_text()
    if "**Level changes: 0." not in report or table_rows(report, "Level changes"):
        raise SystemExit("STOP: level changes in the comparison report")
    assert "Unmatched: 0. Unexpected fields: 0." in report
    comparison = {cells[0]: cells[1:5] for cells in table_rows(report, "Reason and order changes")}
    pending_rows = table_rows(report, "Pending owner review")
    approved_rows = table_rows(report, "Recorded owner approvals")
    pending = dict(pending_rows)
    approved = {row: change for row, change, reference in approved_rows if reference.strip()}
    if "Stale approvals:" in report.split("## Stale or incomplete approvals\n", 1)[1]:
        raise SystemExit("STOP: the comparison contains stale or incomplete approvals")
    assert len(comparison) == len(table_rows(report, "Reason and order changes"))
    assert len(pending) == len(pending_rows) and len(approved) == len(approved_rows)
    assert not pending.keys() & approved.keys()
    assert pending.keys() | approved.keys() == comparison.keys()
    reviewed = pending | approved
    groups = {group: [] for group in GROUPS}
    problems = defaultdict(list)
    counts = Counter()
    seen = set()
    for head in HEADS:
        before, left, old_effects = load_capture(capture_dir, head, "before")
        after, right, new_effects = load_capture(capture_dir, head, "after")
        traces = {tuple(key): trace for key, trace in after["traces"]}
        assert len(traces) == len(after["traces"]) and traces.keys() <= right.keys()
        assert before["exit"] == 0
        if after["exit"] != 0:
            assert after["exit"] == 1 and after["pytest_failures"] == [APK_GOLDEN_TEST], head
            assert any(after["checked_in_goldens"][case] != row for (case, route, _), row in right.items()
                       if route == "frontend_golden"), head
        assert left.keys() == right.keys()
        for key, old in left.items():
            new = right[key]
            if old["level"] != new["level"]:
                raise SystemExit(f"STOP: level change on {head} at {key}")
            if old == new:
                continue
            row_id = "L4C-" + digest((head, key))[:14]
            assert row_id not in seen
            seen.add(row_id)
            counts[head] += 1
            assert old_effects[key].keys() == old["evidence_payload"].keys()
            assert old_effects[key] == new_effects[key]
            assert new_effects[key].keys() == new["evidence_payload"].keys()
            changed_payloads = {item_id for item_id, value in old["evidence_payload"].items()
                                if new["evidence_payload"][item_id] != value}
            copy_evidence, copy_facts, _ = copy_changes(old, new)
            assert changed_payloads == copy_evidence, row_id
            old_ids = tuple(item_id for item_id, _ in old["reasons"])
            new_ids = tuple(item_id for item_id, _ in new["reasons"])
            removed = [item_id for item_id in old_ids if item_id not in new_ids]
            added = set(new_ids) - set(old_ids)
            wrong_tier = [item_id for item_id in new_ids if new["level"] in WARNING_LEVELS
                          and new_effects[key][item_id] not in WARNING_EFFECTS]
            counts["warning_rows"] += new["level"] in WARNING_LEVELS
            counts["wrong_tier_rows"] += bool(wrong_tier)
            info_drops, covered, uncovered = [], [], []
            trace = {item_id: (reps, support) for item_id, reps, support in traces.get(key, ())}
            for item_id in removed:
                assert item_id in new["evidence_payload"], (row_id, item_id)
                effect = old_effects[key][item_id]
                if effect in {"neutral", "unknown"}:
                    info_drops.append(item_id)
                    continue
                assert effect in WARNING_EFFECTS, (row_id, item_id, effect)
                reps, support = trace.get(item_id, ([], []))
                if verified_cover(item_id, reps, support, new):
                    covered.append(item_id)
                else:
                    uncovered.append(item_id)
            counts["info_drops"] += len(info_drops)
            counts["covered"] += len(covered)
            if uncovered == [PRETEXT] and not wrong_tier and new_ids == ACCEPTED_CAPS.get(row_id):
                group = ACCEPTED
            elif wrong_tier or uncovered:
                group = ATTENTION
                for item_id in uncovered:
                    problems[f"`{item_id}` · no surviving Why reason verified"].append(row_id)
                for item_id in wrong_tier:
                    problems[f"`{item_id}` · reason outside the warning tiers"].append(row_id)
            elif added & DISTINCT_IDS or (added and not covered and not info_drops):
                group = DISTINCT
            elif covered:
                group = FOLDED
            elif info_drops:
                group = INFO
            elif ACCESSIBILITY in copy_evidence and ACCESSIBILITY in new_ids:
                group = COPY
            elif copy_evidence or copy_facts:
                group = COPY_OTHER
            else:
                assert not removed and set(old_ids) == set(new_ids), (row_id, old_ids, new_ids)
                group = ORDER
            case, route, ordinal = key
            identity = f"{case} · {route} #{ordinal}"
            level = f"{old['level']} → {new['level']}"
            copy_options = dict(show_detail=ACCESSIBILITY in copy_evidence, show_source=GAMBLING_SOURCE in copy_evidence)
            old_why = reason_list(old, **copy_options)
            new_why = reason_list(new, **copy_options)
            assert comparison[row_id] == [f"{head} · {identity}", level, old_why, new_why], row_id
            assert reviewed[row_id] == digest((old, new)), row_id
            groups[group].append({
                "row_id": row_id, "fixture_or_case": identity, "head": head,
                "old_reasons": csv_why(old_why),
                "new_reasons": csv_why(new_why),
                "group_name": group,
            })
    assert seen == comparison.keys()

    csv_path = report_path.with_name("apk_lv4c_row_signoff.csv")
    sheet = report_path.with_name("apk_lv4c_row_signoff.md")
    records = [row for group in GROUPS for row in groups[group]]
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    with csv_path.open(newline="", encoding="utf-8") as stream:
        assert list(csv.DictReader(stream)) == records
    lines = [
        "# Lv4c comparison row sign-off", "",
        f"The comparison contains {len(records):,} changed rows, {counts['default']:,} on the default head "
        f"and {counts['baseline']:,} on the baseline head. "
        "The CSV gives each row's fixture or test call and its exact ordered Why reasons. "
        f"[Comparison]({report_path.name}) · [CSV ledger]({csv_path.name})",
        "", f"## {ATTENTION} · {len(groups[ATTENTION]):,}", "",
    ]
    if problems:
        lines.extend(("| Warning requiring review | Rows | Row IDs |", "| --- | ---: | --- |"))
        for label, ids in sorted(problems.items()):
            lines.append(f"| {label} | {len(ids)} | " + ", ".join(f"`{row_id}`" for row_id in sorted(ids)) + " |")
    else:
        lines.append("None.")
    lines.extend((
        "", f"## {ACCEPTED} ({len(groups[ACCEPTED])})", "",
        "The owner accepted these `apps.ap11_context` displacements on 28 Nov 2026. "
        "The pretext warning remains in full evidence. The three Why reasons and every affected row appear below.",
        "", "| Row ID | Head | Why reason IDs |", "| --- | --- | --- |",
    ))
    for row in groups[ACCEPTED]:
        row_id = row["row_id"]
        reasons = ", ".join(f"`{item}`" for item in ACCEPTED_CAPS[row_id])
        lines.append(f"| `{row_id}` | {row['head']} | {reasons} |")
    descriptions = {
        DISTINCT: "A distinct warning enters Why. Any displaced reason is informational or covered in Why.",
        FOLDED: "At least one displaced warning has a verified representative in Why.",
        INFO: "One or more informational reasons move to Other observations.",
        COPY: "The accessibility detail names the declared permissions. The Why reason IDs stay the same.",
        COPY_OTHER: "The delivery detail names the source, or the threat category fallback points to the remaining warnings.",
        ORDER: "The set of Why reasons stays the same. The order of Why, evidence or permission lines changes.",
    }
    for group, description in descriptions.items():
        lines.extend(("", f"## {group} · {len(groups[group]):,}", "", description))
    lines.extend((
        "", "## Machine verification", "",
        f"- Compared levels for every paired Report and matched all {len(records):,} changed rows, exact Why values "
        f"and change digests to the comparison report ({len(approved):,} approved, {len(pending):,} pending).",
        f"- Warning-tier Why: {counts['warning_rows'] - counts['wrong_tier_rows']:,}/{counts['warning_rows']:,} "
        "applicable changed rows pass.",
        f"- Verified {counts['info_drops']:,} informational drops and {counts['covered']:,} covered warning drops. "
        f"{len(groups[ACCEPTED]):,} accepted cap displacements and {len(groups[ATTENTION]):,} rows need attention.",
        "- Every displaced reason remains in full evidence. The D12 accessibility copy is checked against the "
        "declared permission lines and the corresponding manifest fact.",
        "- A standalone SMS or overlay warning is covered by the combined reason only when it is in the fold trace, "
        "the representative is in Why, and its detail names every traced permission. For example, read SMS alone "
        "leaves the separate warning eligible when its trace also includes receive SMS.",
        "", "Owner sign-off: PENDING",
    ))
    sheet.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for group, rows in groups.items():
        print(f"{group} · {len(rows):,}")
    return int(bool(groups[ATTENTION]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("capture_dir", type=Path)
    args = parser.parse_args()
    raise SystemExit(write_signoff(args.report, args.capture_dir))
