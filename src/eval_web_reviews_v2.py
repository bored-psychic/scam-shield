"""Choose on the tune half, then score the frozen query wording pilot offline."""

from collections import Counter
import csv
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html import escape
from itertools import combinations
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from eval_web_reviews import evaluate
from review_eval import Domain, ManifestError, attempt_error
from review_eval_v2 import NEW_WORDINGS, WORDINGS, load_sample, lock_results
from review_warning_v2 import label_publishers, warning_publishers
from shield.links.lookalike import link_domain

COMBINATIONS = tuple("".join(group) for size in range(1, len(WORDINGS) + 1)
                     for group in combinations(WORDINGS, size))
WARNING_CANDIDATES = {"W": "W", "Production rule OR W": "AW"}
CANDIDATES = (*COMBINATIONS, *WARNING_CANDIDATES)
RUN_LOG = "\n## Run log\n\n"
LOG_COLUMNS = "| Date (UTC) | Run | Reason | Tune scored | Holdout scored |\n|---|---|---|---:|---:|\n"
LOG_INITIAL_ROW = re.compile(r"\| ([^|]+) \| Initial \| [^|]+ \| (\d+) \| (\d+) \|")
REPORT_EXISTS = "The v2 report already exists. Holdout scoring is a one-time run."


@dataclass
class Half:
    floors: dict[Domain, frozenset[str]]
    failures: list[tuple[Domain, str, str]]
    warning_sources: dict[Domain, set[str]] = field(default_factory=dict)

    def counts(self):
        return Counter(domain.label for domain in self.floors)


@dataclass(frozen=True)
class Score:
    wordings: str
    false_warnings: int
    caught: int


def read_half(shops, split, raw_dirs):
    half = Half({}, [])
    for shop in shops:
        if shop.split != split:
            continue
        results = {wording: evaluate(shop.domain, directory) for wording, directory in raw_dirs.items()}
        _, registered = link_domain(shop.domain.name)
        publishers = set().union(*(warning_publishers(registered, result.payload) for result in results.values()
                                   if result.review is not None))
        if publishers:
            half.warning_sources[shop.domain] = publishers
        failures = [(shop.domain, wording, result.status)
                    for wording, result in results.items() if result.review is None]
        if failures:
            half.failures.extend(failures)
        else:
            floors = {wording for wording, result in results.items() if result.review.floor}
            if publishers:
                floors.add("W")
            half.floors[shop.domain] = frozenset(floors)
    return half


def score(half, candidates=COMBINATIONS):
    rows = []
    for candidate in candidates:
        signals = WARNING_CANDIDATES.get(candidate, candidate)
        flagged = Counter(domain.label for domain, floors in half.floors.items() if not floors.isdisjoint(signals))
        rows.append(Score(candidate, flagged["real"], flagged["scam"]))
    return rows


def choose(scores):
    def rank(row):
        wording_count = len(WORDINGS) if row.wordings in WARNING_CANDIDATES else len(row.wordings)
        return -row.caught, wording_count, row.wordings.casefold()

    passing = (row for row in scores if row.false_warnings == 0)
    return min(passing, key=rank, default=None)


def adoption_met(candidate, baseline):
    return candidate.caught - baseline.caught >= 2 and candidate.false_warnings <= 1


def results_table(rows, real_count, scam_count):
    lines = [
        f"| Candidate | False warnings (of {real_count}) | Caught scams (of {scam_count}) |",
        "|---|---:|---:|",
    ]
    lines.extend(f"| {row.wordings} | {row.false_warnings} | {row.caught} |" for row in rows)
    return lines


def read_source_notes(path):
    with path.open(encoding="utf-8", newline="") as file:
        return {row["domain"].strip(): row["source_note"] for row in csv.DictReader(file, strict=True)}


def recall(domains, caught):
    if not domains:
        return "N/A (0 scam shops)"
    hits = len(domains & caught)
    return f"{hits} / {len(domains)} ({hits / len(domains):.1%})"


def warning_audit(shops, tune, holdout, source_notes):
    sources = tune.warning_sources | holdout.warning_sources
    scored = tune.floors.keys() | holdout.floors.keys()
    groups = {split: {shop.domain for shop in shops if shop.split == split} for split in ("tune", "holdout")}
    groups["All"] = groups["tune"] | groups["holdout"]
    lines = [
        "## W audit", "",
        "W is unknown for a shop when no usable wording matches and at least one wording has no usable response.", "",
        "| Half | Sampled shops | W false warnings / sampled real shops | Real shops with unknown W outcome |",
        "|---|---:|---:|---:|",
    ]
    for split, domains in groups.items():
        real = {domain for domain in domains if domain.label == "real"}
        lines.append(f"| {split} | {len(domains)} | {len(real & sources.keys())} / {len(real)} | "
                     f"{len(real - scored - sources.keys())} |")

    lines.extend(["", "### Same-publisher labels for scam shops caught by W", "",
                  "Publisher attribution comes from `source_note` in the domain manifest.", "",
                  "| Half | Domain | W publishers | Same publisher in label source? |",
                  "|---|---|---|---|"])
    catches, overlapping = set(), set()
    for shop in shops:
        domain = shop.domain
        if domain.label != "scam" or domain not in sources:
            continue
        catches.add(domain)
        matches = sources[domain] & label_publishers(source_notes[domain.name])
        same = f"Yes ({', '.join(sorted(matches))})" if matches else "No"
        if matches:
            overlapping.add(domain)
        lines.append(f"| {shop.split} | `{domain.name}` | {', '.join(sorted(sources[domain]))} | {same} |")
    if not catches:
        lines.append("| — | No scam shops caught | — | — |")

    lines.extend(["", "### W scam recall", "",
                  "Sampled recall is an observed lower bound wherever a scam shop has an unknown W outcome. "
                  "Same-publisher exclusions remove the shop from both the numerator and denominator.", "",
                  "| Half | Cohort | W recall | W recall after same-publisher exclusions | Unknown W outcomes |",
                  "|---|---|---:|---:|---:|"])
    for split, domains in groups.items():
        scams = {domain for domain in domains if domain.label == "scam"}
        for cohort, cohort_scams in (("Scored", scams & scored), ("Sampled", scams)):
            lines.append(f"| {split} | {cohort} | {recall(cohort_scams, catches)} | "
                         f"{recall(cohort_scams - overlapping, catches)} | {len(cohort_scams - scored - catches)} |")
    return lines


def report_text(shops, tune, tune_scores, chosen, holdout, holdout_scores, source_notes):
    tune_counts, holdout_counts = tune.counts(), holdout.counts()
    baseline = next(row for row in holdout_scores if row.wordings == "A")
    lines = [
        "# Web reviews evaluation v2", "",
        "Protocol and query wordings are in the [pre-registration](../docs/review_eval/design_v2.md).",
        "Wording combinations use the production floor. W uses warning articles and low Trustpilot ratings "
        "across A through D. Production rule OR W combines A's production floor with W.", "",
        "## Coverage", "",
        "Each row counts shops with usable responses for all four wordings.", "",
        "| Half | Real scored / sampled | Scam scored / sampled |",
        "|---|---:|---:|",
    ]
    for split, counts in (("tune", tune_counts), ("holdout", holdout_counts)):
        sampled = Counter(shop.domain.label for shop in shops if shop.split == split)
        lines.append(f"| {split} | {counts['real']} / {sampled['real']} | {counts['scam']} / {sampled['scam']} |")
    lines.extend(["", "### Unusable responses", ""])
    if tune.failures or holdout.failures:
        lines.extend(["| Half | Domain | Label | Wording | Failure category |", "|---|---|---|---|---|"])
        for split, half in (("tune", tune), ("holdout", holdout)):
            lines.extend(f"| {split} | `{domain.name}` | {domain.label} | {wording} | {status} |"
                         for domain, wording, status in half.failures)
    else:
        lines.append("None.")

    lines.extend(["", "## Tune results", "", *results_table(tune_scores, tune_counts["real"], tune_counts["scam"]), ""])
    if not all(tune_counts[label] for label in ("real", "scam")):
        lines.append("The tune half requires scored shops of both labels to choose a candidate.")
    elif chosen is None:
        lines.append("No candidate passed the zero false warnings rule.")
    else:
        lines.append(f"Selected **{chosen.wordings}** using the pre-registered tune rule.")

    lines.extend(["", "## Holdout comparison", ""])
    comparison = [baseline]
    candidate = None
    if chosen is not None:
        candidate = next(row for row in holdout_scores if row.wordings == chosen.wordings)
        if candidate != baseline:
            comparison.append(candidate)
    lines.extend(results_table(comparison, holdout_counts["real"], holdout_counts["scam"]))
    lines.append("")
    if not all(counts[label] for counts in (tune_counts, holdout_counts) for label in ("real", "scam")):
        lines.append("Inconclusive. Both halves require scored shops of both labels.")
    elif candidate is None:
        lines.append("The tune rule produced no candidate for adoption.")
    else:
        delta = candidate.caught - baseline.caught
        verdict = "Meets" if adoption_met(candidate, baseline) else "Does not meet"
        lines.append(f"**{verdict} the pilot adoption rule.** The change in catches versus A was {delta:+d}. "
                     f"The selected candidate produced {candidate.false_warnings} false warnings.")
    lines.extend([
        "", "### All holdout candidates", "",
        "These results are descriptive. The tune half determined the selection.", "",
        *results_table(holdout_scores, holdout_counts["real"], holdout_counts["scam"]), "",
        "The holdout starts with seven scam shops. This is a pilot with scam labels of mixed quality. "
        "A was collected earlier, so differences may reflect collection time as well as wording. "
        "These data are insufficient to establish general recall or the false warning rate.", "",
        *warning_audit(shops, tune, holdout, source_notes), "",
    ])
    return "\n".join(lines)


def run_log_row(when, run_type, reason, tune_count, holdout_count):
    reason = escape(reason).replace("|", "&#124;")
    return f"| {when.isoformat()} | {run_type} | {reason} | {tune_count} | {holdout_count} |\n"


def prior_run(report_path):
    previous, heading, log = report_path.read_text(encoding="utf-8").partition(RUN_LOG)
    if heading:
        table, gap, notes = log.partition("\n\n")
        if not table.startswith(LOG_COLUMNS):
            raise ManifestError("The existing v2 run log could not be verified.")
        entries = table[len(LOG_COLUMNS):].splitlines()
        if len(entries) > 1:
            raise ManifestError("The one v2 rerun has already been logged.")
        match = LOG_INITIAL_ROW.fullmatch(entries[0]) if entries else None
        if match is None:
            raise ManifestError("The existing v2 run log could not be verified.")
        timestamp, tune_count, holdout_count = match.groups()
        try:
            when = datetime.fromisoformat(timestamp)
        except ValueError:
            raise ManifestError("The existing v2 run log has an invalid date.") from None
        if when.tzinfo is None:
            raise ManifestError("The existing v2 run log has an invalid date.")
        return previous, table.rstrip("\n") + "\n", gap + notes, when, int(tune_count) + int(holdout_count)

    # The original report predates the log. Its Coverage table records the counts,
    # and its publication time provides the cutoff for saved collection records.
    coverage = previous.partition("\n## Coverage\n")[2].partition("\n## ")[0]
    rows = re.findall(r"^\| (tune|holdout) \| (\d+) / \d+ \| (\d+) / \d+ \|$", coverage, re.MULTILINE)
    if sorted(split for split, _, _ in rows) != ["holdout", "tune"]:
        raise ManifestError("The existing v2 report has no verifiable coverage counts.")
    counts = {split: int(real) + int(scam) for split, real, scam in rows}
    when = datetime.fromtimestamp(report_path.stat().st_mtime, tz=timezone.utc)
    row = run_log_row(when, "Initial", "Initial offline evaluation (original report)", counts["tune"], counts["holdout"])
    return previous, LOG_COLUMNS + row, "", when, sum(counts.values())


def has_new_collection(shops, raw_dirs, since):
    # Only current collector records for inputs in the frozen sample can qualify.
    for directory in raw_dirs.values():
        for shop in shops:
            try:
                record = json.loads(shop.domain.raw_file(directory).read_text(encoding="utf-8"))
                attempt_error(record)
                collected = datetime.fromisoformat(record["collected_at"])
            except (FileNotFoundError, ValueError, KeyError, TypeError, RecursionError):
                continue
            if collected.tzinfo is not None and since < collected <= datetime.now(timezone.utc):
                return True
    return False


def write_report(report_path, report, *, rerun):
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=report_path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(report)
            file.close()
            if rerun:
                temporary.replace(report_path)
            else:
                os.link(temporary, report_path)
        finally:
            temporary.unlink(missing_ok=True)


def run(domains_path, split_path, raw_dir, raw_v2_dir, report_path, *, again=None):
    rerun = again is not None
    try:
        if rerun:
            again = " ".join(again.split())
            if not again:
                raise ManifestError("--again requires a nonblank reason.")
        elif report_path.exists():
            raise ManifestError(REPORT_EXISTS)
        if not raw_v2_dir.is_dir():
            raise ManifestError("Collection is incomplete. Collect B, C and D before scoring.")
        with lock_results(raw_v2_dir):
            if rerun:
                if not report_path.exists():
                    raise ManifestError("--again requires an existing v2 report.")
                previous, log, notes, last_run, scored = prior_run(report_path)
            elif report_path.exists():
                raise ManifestError(REPORT_EXISTS)
            shops = load_sample(domains_path, split_path)
            raw_dirs = {"A": raw_dir, **{wording: raw_v2_dir / wording for wording in NEW_WORDINGS}}
            if rerun and scored and not has_new_collection(shops, raw_dirs, last_run):
                raise ManifestError("The prior run scored shops and no newer collection is recorded.")
            missing = Counter(wording for wording in NEW_WORDINGS for shop in shops
                              if not shop.domain.raw_file(raw_dirs[wording]).is_file())
            if missing:
                counts = ", ".join(f"{wording}: {count}" for wording, count in missing.items())
                raise ManifestError(f"Collection is incomplete. Missing response or failure records ({counts}).")
            tune = read_half(shops, "tune", raw_dirs)
            tune_scores = score(tune, CANDIDATES)
            chosen = choose(tune_scores) if all(tune.counts()[label] for label in ("real", "scam")) else None
            holdout = read_half(shops, "holdout", raw_dirs)
            report = report_text(shops, tune, tune_scores, chosen, holdout, score(holdout, CANDIDATES),
                                 read_source_notes(domains_path))
            when = datetime.now(timezone.utc)
            counts = len(tune.floors), len(holdout.floors)
            if rerun:
                report = report.replace("# Web reviews evaluation v2\n", "# Web reviews evaluation v2 rerun\n", 1)
                row = run_log_row(when, "Rerun", again, *counts)
                updated = previous + "\n\n---\n\n" + report + RUN_LOG + log + row + notes
            else:
                row = run_log_row(when, "Initial", "Initial offline evaluation", *counts)
                updated = report + RUN_LOG + LOG_COLUMNS + row
            write_report(report_path, updated, rerun=rerun)
    except ManifestError as exc:
        print(f"Evaluation refused. {exc}")
        return 2
    except (OSError, UnicodeError, csv.Error):
        print("Evaluation failed. Could not read the local inputs or write the v2 report.")
        return 2
    print(report, end="")
    print(f"Wrote {report_path}")
    return 0
