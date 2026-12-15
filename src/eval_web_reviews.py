"""Score saved D39 review results offline and sweep the production warning thresholds."""

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from itertools import product
import json

from review_eval import DOMAINS_PATH, RAW_DIR, REPORT_PATH, Domain, ManifestError, attempt_error, error_label, load_manifest
from review_eval_v2 import RAW_V2_DIR, REPORT_V2_PATH, SPLIT_PATH
from shield.contracts import ReviewStatus
from shield.links import web_reviews

MAX_FALSE_WARNINGS = 1
PASS_RULE = (
    f"Pre-registered pass rule. Allow at most {MAX_FALSE_WARNINGS} false warning among scored eligible real shops. "
    "A warning means the production review floor is true. Among passing settings, choose the one that catches "
    "the most scored eligible scam shops. Prefer the current setting when it is tied for the most catches. "
    "For other ties, use the first setting in the table's ascending threshold order."
)
EXCLUSION_RULE = (
    "Exclusion rule (2026-12-06). An eligible domain with no usable response after one retry goes in the "
    "Excluded domains table with its failure category. Exclusions are counted by label and do not count "
    "for or against the pass rule."
)
INVESTIGATION_HEADING = "\n## Saved-response investigation\n"


@dataclass
class Result:
    domain: Domain
    status: str
    review: ReviewStatus | None = None
    payload: object = None
    excluded: bool = False


def has_prior_failure(path, document):
    if document.get("prior_uncertain") is True:
        return True
    # The retry flag covers uncertain dispatches. History also records other retries.
    for archive in (path.parent / "history").glob(f"{path.stem}.*.json"):
        try:
            prior = json.loads(archive.read_text(encoding="utf-8"))
            category = attempt_error(prior)
        except (OSError, ValueError, KeyError, RecursionError):
            continue
        if category and (prior.get("collected_at") or prior.get("error_category")):
            return True
    return False


def evaluate(domain, raw_dir):
    if not domain.target:
        return Result(domain, "skipped")
    path = domain.raw_file(raw_dir)
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        category = attempt_error(document)
    except FileNotFoundError:
        return Result(domain, "missing raw file")
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return Result(domain, "bad_response (invalid raw file)")
    if category:
        return Result(domain, error_label(category, document), excluded=has_prior_failure(path, document))
    payload = document["response"]
    try:
        review = web_reviews.parse(domain.target, payload)
    except (ValueError, TypeError, KeyError, RecursionError):
        return Result(domain, "bad_response (invalid provider payload)", excluded=has_prior_failure(path, document))
    return Result(domain, "scored", review, payload)


@dataclass(frozen=True)
class SweepRow:
    thresholds: web_reviews.ReviewThresholds
    false_warnings: int
    caught: int


def sweep(scored):
    for values in product((1, 2), (1, 2, 3), (10, 20, 50), (2.0, 2.5, 3.0)):
        thresholds = web_reviews.ReviewThresholds(*values)
        warnings = Counter(
            row.domain.label for row in scored
            if web_reviews.parse(row.domain.target, row.payload, thresholds=thresholds).floor
        )
        yield SweepRow(thresholds, warnings["real"], warnings["scam"])


def choose_setting(sweep_rows, current):
    passing = (row for row in sweep_rows if row.false_warnings <= MAX_FALSE_WARNINGS)
    return min(passing, key=lambda row: (-row.caught, row.thresholds != current), default=None)


def domain_table(results):
    lines = [
        "| Domain | Label | Eligible | Result | Strong | Question | Publishers | Trustpilot | Signals | Floor |",
        "|---|---|---|---|---:|---:|---:|---|---|---|",
    ]
    for result in results:
        domain, review = result.domain, result.review
        values = ["—"] * 6
        if review is not None:
            counts, rating = review.counts, review.trustpilot
            values = [
                counts.strong_titles, counts.question_titles, counts.discussion_publishers,
                f"{rating.value:g} ({rating.votes} votes)" if rating else "—",
                ", ".join(review.signals), str(review.floor).lower(),
            ]
        lines.append("| " + " | ".join(map(str, [
            f"`{domain.name}`", domain.label, domain.eligible, result.status, *values,
        ])) + " |")
    return "\n".join(lines)


def failure_table(results):
    lines = ["| Domain | Label | Failure category |", "|---|---|---|"]
    lines.extend(f"| `{row.domain.name}` | {row.domain.label} | {row.status} |" for row in results)
    return "\n".join(lines)


def report_text(manifest, results):
    eligible = Counter(row.domain.label for row in results if row.domain.target)
    scored = [row for row in results if row.review is not None]
    scored_counts = Counter(row.domain.label for row in scored)
    excluded = [row for row in results if row.excluded]
    excluded_counts = Counter(row.domain.label for row in excluded)
    unresolved = [row for row in results if row.domain.target and row.review is None and not row.excluded]
    blocker = manifest.collection_blocker()
    complete = blocker is None and not unresolved and scored_counts["real"] > 0 and scored_counts["scam"] > 0
    current = web_reviews.current_thresholds()
    sweep_rows = list(sweep(scored))
    scored_table = domain_table(row for row in results if not row.domain.target or row.review is not None)
    lines = [
        "# Web reviews evaluation v1", "", PASS_RULE, "", EXCLUSION_RULE, "",
        f"Scored {scored_counts['real']} of {eligible['real']} eligible real shops and "
        f"{scored_counts['scam']} of {eligible['scam']} eligible scam shops. "
        f"Exclusions by label were {excluded_counts['real']} real and {excluded_counts['scam']} scam.", "",
        "## Per-domain results at the current production setting", "", scored_table, "",
        "## Excluded domains", "", failure_table(excluded) if excluded else "None.", "",
    ]
    if unresolved:
        lines.extend(["## Unresolved eligible domains", "", failure_table(unresolved), ""])
    lines.extend([
        "## Threshold sweep", "",
        "The production few-reviews cutoff is fixed across the sweep and does not raise the floor.",
    ])
    if not complete:
        lines.append("The sweep is provisional until the manifest and retry dispositions are complete and both labels have scored shops.")
    lines.extend([
        "",
        "| Min strong | Min strong + question | Min votes | Max rating | False warnings | Caught scams | Pass | Setting |",
        "|---:|---:|---:|---:|---:|---:|---|---|",
    ])
    for row in sweep_rows:
        setting = row.thresholds
        decision = ("yes" if row.false_warnings <= MAX_FALSE_WARNINGS else "no") if complete else "pending"
        baseline = "current" if setting == current else "—"
        lines.append(f"| {setting.min_strong} | {setting.min_titles} | {setting.min_votes} | {setting.max_rating:.1f} "
                     f"| {row.false_warnings} | {row.caught} | {decision} | {baseline} |")

    lines.extend(["", "## Chosen setting", ""])
    chosen = choose_setting(sweep_rows, current) if complete else None
    if not complete:
        lines.append(blocker or ("Pending retry evidence for unresolved eligible domains." if unresolved
                                 else "At least one scored shop of each label is required."))
    elif chosen is None:
        lines.append("No setting met the pre-registered pass rule.")
    else:
        setting = chosen.thresholds
        selection = "Retained the current thresholds." if setting == current else "Selected a different grid setting."
        combinations = Counter((row.false_warnings, row.caught) for row in sweep_rows)
        outcomes = [
            f"| {false_warnings} | {caught} | {count} |"
            for (false_warnings, caught), count in sorted(combinations.items())
        ]
        lines.append(
            f"Pass. False warnings on scored real shops were {chosen.false_warnings} of {scored_counts['real']}. "
            f"{selection} Scam talk requires a minimum of {setting.min_strong} strong and {setting.min_titles} "
            f"total titles (strong plus question). Low rating requires at least {setting.min_votes} votes and "
            f"a rating of {setting.max_rating:.1f} or lower."
        )
        lines.extend([
            "", f"Results across all {len(sweep_rows)} grid settings", "",
            "| False warnings | Caught scams | Settings |", "|---:|---:|---:|", *outcomes,
            "", "## Recall and coverage", "",
            f"Measured recall was {chosen.caught} out of {scored_counts['scam']} scored scam shops "
            f"({chosen.caught / scored_counts['scam']:.1%}). The sweep tunes and scores on the same domains, "
            "so the measured catch rate is optimistic. The scam labels come from public warning pages of mixed quality.",
            "", "The web review signal is a precision-first safety net for shops people have already discussed "
            "publicly. Its reach depends on the discussions returned in the search results. "
            "General scam detection is outside the scope of this signal.",
        ])
    return "\n".join(lines) + "\n", complete


def main(argv=None, *, domains_path=DOMAINS_PATH, raw_dir=RAW_DIR, report_path=REPORT_PATH,
         split_path=SPLIT_PATH, raw_v2_dir=RAW_V2_DIR, report_v2_path=REPORT_V2_PATH):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v2", action="store_true", help="score the pre-registered query wording pilot offline")
    parser.add_argument("--again", metavar="REASON", help="request the one audited v2 rerun")
    args = parser.parse_args(argv)
    if args.again is not None and not args.v2:
        parser.error("--again requires --v2")
    if args.v2:
        from eval_web_reviews_v2 import run

        return run(domains_path, split_path, raw_dir, raw_v2_dir, report_v2_path, again=args.again)
    try:
        manifest = load_manifest(domains_path)
        results = [evaluate(domain, raw_dir) for domain in manifest.domains]
        report, complete = report_text(manifest, results)
        investigation = ""
        if report_path.is_file():
            _, heading, notes = report_path.read_text(encoding="utf-8").partition(INVESTIGATION_HEADING)
            investigation = heading + notes
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(report + investigation, encoding="utf-8")
    except ManifestError as exc:
        print(f"Evaluation refused. {exc}")
        return 2
    except (OSError, UnicodeError, csv.Error):
        print("Evaluation failed. Could not read the local inputs or write the report.")
        return 2
    print(report, end="")
    print(f"Wrote {report_path}")
    return int(not complete)


if __name__ == "__main__":
    raise SystemExit(main())
