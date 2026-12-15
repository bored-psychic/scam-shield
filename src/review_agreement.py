"""Compare two local reviewer JSONL files without reading message text or models.

    .venv/bin/python src/review_agreement.py \
        data/collected/phones/review/labels_prajval.jsonl \
        data/collected/phones/review/labels_reviewer2.jsonl

Latest judgements win per row. Only groups fully covered by both reviewers are
compared. Each shared group has total weight one; its variants share that weight.
This is ordinary group-level Cohen's kappa when group judgements are uniform and
also handles differing variant judgements without inventing a majority label.
The enriched second-review sample is an agreement audit, not a prevalence sample.
No report file is created; stdout contains aggregate counts and local group ids.
"""
import argparse
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import sys

from review_pool import ReviewError, read_log, require


def cohen_kappa(pairs):
    """Weighted observations (first category, second category, weight)."""
    total = sum(weight for _, _, weight in pairs)
    if not total:
        return None
    first, second = Counter(), Counter()
    observed = 0.0
    for a, b, weight in pairs:
        first[a] += weight
        second[b] += weight
        observed += weight * (a == b)
    expected = sum(first[c] * second[c] for c in first) / total**2
    if abs(1 - expected) < 1e-12:
        return None  # Single category for both reviewers: kappa is undefined.
    return (observed / total - expected) / (1 - expected)


@dataclass(frozen=True)
class Agreement:
    first_complete: int
    second_complete: int
    shared_groups: int
    shared_variants: int
    incomplete_shared: int
    counts: dict
    kappas: dict
    disagreements: dict


def compare(first, second):
    require(first.reviewer is not None and second.reviewer is not None,
            "Both reviewers must save judgements before comparison.")
    require(first.reviewer != second.reviewer, "Agreement needs two different reviewer ids.")
    require(first.pool_sha256 == second.pool_sha256, "Reviewers used different pool snapshots.")
    common = set(first.members) & set(second.members)
    require(all(first.members[g] == second.members[g] for g in common),
            "Reviewers used different group membership.")
    shared = sorted(g for g in common if first.complete(g) and second.complete(g))
    disagreements = {axis: [] for axis in ("fraud", "purpose")}
    pairs = {axis: [] for axis in disagreements}
    variant_count = 0
    for gid in shared:
        ids = first.members[gid]
        variant_count += len(ids)
        for axis in pairs:
            different = False
            for row_id in ids:
                a = first.latest[(gid, row_id)][axis]
                b = second.latest[(gid, row_id)][axis]
                different |= a != b
                pairs[axis].append((a, b, 1 / len(ids)))
            if different:
                disagreements[axis].append(gid)
    counts = {axis: len(shared) - len(ids) for axis, ids in disagreements.items()}
    return Agreement(sum(first.complete(g) for g in first.members),
                     sum(second.complete(g) for g in second.members), len(shared), variant_count,
                     len(common) - len(shared), counts,
                     {axis: cohen_kappa(values) for axis, values in pairs.items()}, disagreements)


def render_report(result):
    lines = [f"Complete groups: first={result.first_complete}; second={result.second_complete}",
             f"Shared complete groups: {result.shared_groups}; shared variants: {result.shared_variants}",
             f"Shared incomplete groups excluded: {result.incomplete_shared}",
             "Cohen's kappa: each shared group has total weight 1; variants share that weight."]
    for axis in ("fraud", "purpose"):
        kappa = result.kappas[axis]
        value = "NA (undefined)" if kappa is None else f"{kappa:.6f}"
        ids = ", ".join(map(str, result.disagreements[axis])) or "none"
        lines.extend([f"{axis}: agreeing groups={result.counts[axis]}; "
                      f"disagreeing groups={len(result.disagreements[axis])}; kappa={value}",
                      f"{axis} disagreeing local group ids: {ids}"])
    all_ids = sorted(set(result.disagreements["fraud"]) | set(result.disagreements["purpose"]))
    lines.append("Adjudicate local group ids: " + (", ".join(map(str, all_ids)) or "none"))
    lines.append("This enriched agreement sample does not estimate pool prevalence.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    args = parser.parse_args(argv)
    try:
        # Validate both paths before reading either (including protected overrides).
        from review_pool import checked_path
        first, second = checked_path(args.first), checked_path(args.second)
        require(first.parent == second.parent, "Reviewers must use the same input cohort directory.")
        require(first.is_file() and second.is_file(), "Both local reviewer files are required.")
        print(render_report(compare(read_log(first), read_log(second))))
        return 0
    except ReviewError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception:
        print("Agreement could not read local review files. No data were changed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
