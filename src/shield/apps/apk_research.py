"""Closed, input-free projection for the private APK research worker."""
from datetime import datetime
import json
import math
import os
from pathlib import Path
import time
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator

from shield.apps import apk, evidence, permission_classifier, threat_labels
from shield.apps.framework_apis import TERMS
from shield.contracts import SCHEMA_VERSION

MAX_BYTES = 128 * 1024
FLAG = "SHIELD_APK_RESEARCH_EXPORT"
HOLDOUT = "SHIELD_APK_FINAL_HOLDOUT"
IST = ZoneInfo("Asia/Kolkata")


def _exam_days():
    schedule = json.loads(Path(__file__).with_name("apk_lv7_schedule.json").read_text(encoding="utf-8"))
    return frozenset((schedule["first_day"], schedule["fallback_day"]))


EXAM_DAYS = _exam_days()
LEVELS = ("no_warning_signs", "cant_judge", "suspicious", "likely_scam")
LevelToken = Literal["no_warning_signs", "cant_judge", "suspicious", "likely_scam"]
CoverageStatus = evidence.CoverageStatus
CoverageReason = Literal["malformed", "unsupported_opcode", "unsupported", "budget", "deadline"]
ModelState = Literal["eligible", "manifest_unavailable", "disabled", "bundle_unavailable",
                     "permission_cap", "fewer_than_two_recipe_bits", "scoring_error"]
Count = Annotated[int, Field(ge=0, le=2_147_483_647)]
Time = Annotated[int, Field(ge=0, le=120_000, multiple_of=10)]
AnalysisID = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$", min_length=32, max_length=32)]
DEX_IDS = frozenset("apps." + key for key in TERMS)
DEX_COUNTS = frozenset(("app_sites", "method_refs", "sdk_libraries", "sdk_sites", "string_hits"))
COVERAGE_COUNTS = {
    "manifest": ("components", "permissions"),
    "certificate": ("certificates",),
    "dex_strings": ("files", "strings", "truncated"),
    "resources": ("tables",),
    "bundled_text": ("binary", "eligible", "scanned", "unclassified"),
    "native_libraries": ("abis", "distinct_names", "files", "total_bytes"),
    "signature_verification": ("schemes_failed", "schemes_stripped", "schemes_unchecked", "schemes_verified", "signers_checked"),
    "dex_structure": (),
    "bundle": ("apk_entries", "configuration_splits", "data_files"),
}


def allowed(now=None, *, environ=None):
    env = os.environ if environ is None else environ
    date = (datetime.now(IST) if now is None else now.astimezone(IST)).date()
    return env.get(FLAG) == "1" and HOLDOUT not in env and date.isoformat() not in EXAM_DAYS


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate research field")
        result[key] = value
    return result


def _not_finite(_):
    raise ValueError("Nonfinite research value")


def strict_json(raw, *, maximum=MAX_BYTES):
    if len(raw) > maximum:
        raise ValueError("Research data exceeds the limit")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_not_finite)


class ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)


class Finding(ClosedModel):
    id: str
    category: str | None
    tier: evidence.Tier
    source: evidence.Source
    scope: evidence.Scope
    coverage: CoverageStatus | None
    counts: Annotated[dict[str, Count], Field(max_length=8)]
    folded_under: Annotated[list[str], Field(max_length=1)]

    @model_validator(mode="after")
    def check_vocabulary(self):
        if (self.id == "apps.hash_malicious" or self.source == "hash_reputation"
                or self.source not in evidence.ID_SOURCES.get(self.id, ())
                or (self.id in threat_labels.TIER_RULES
                    and self.tier not in threat_labels.TIER_RULES[self.id])
                or self.category != threat_labels.category_of(self.id, self.tier)):
            raise ValueError("Invalid research evidence vocabulary")
        if self.counts.keys() - (DEX_COUNTS if self.id in DEX_IDS else ()):
            raise ValueError("Invalid research evidence counters")
        return self


class Coverage(ClosedModel):
    part: str
    status: CoverageStatus
    reason: CoverageReason | None
    counts: Annotated[dict[str, Count], Field(max_length=8)]

    @model_validator(mode="after")
    def check_part(self):
        if (self.part not in COVERAGE_COUNTS or self.counts.keys() - COVERAGE_COUNTS[self.part]
                or (self.reason is not None and self.status != "partial")):
            raise ValueError("Invalid research coverage")
        return self


class ModelDecision(ClosedModel):
    state: ModelState
    raw_score: float | None
    cutoff_raw: float | None
    flagged: bool | None

    @model_validator(mode="before")
    @classmethod
    def check_number_types(cls, value):
        if isinstance(value, dict):
            for key in ("raw_score", "cutoff_raw"):
                number = value.get(key)
                if number is not None and (type(number) is not float or not math.isfinite(number)):
                    raise ValueError("Expected a finite binary64 value")
        return value

    @model_validator(mode="after")
    def check_decision(self):
        if self.state == "eligible":
            if (self.raw_score is None or self.cutoff_raw is None
                    or self.flagged is not (self.raw_score >= self.cutoff_raw)):
                raise ValueError("Inconsistent research model decision")
        elif any(value is not None for value in (self.raw_score, self.cutoff_raw, self.flagged)):
            raise ValueError("Unexpected research model decision")
        return self


class AnalysisTime(ClosedModel):
    analysis: Time


class RecordTime(AnalysisTime):
    pool_roundtrip: Time

    @model_validator(mode="after")
    def check_order(self):
        if self.pool_roundtrip < self.analysis:
            raise ValueError("Inconsistent research timing")
        return self


class Projection(ClosedModel):
    schema_version: Literal["apk-research-1"]
    report_schema_version: Literal["6"]
    level: LevelToken
    ranked_reason_ids: Annotated[list[str], Field(max_length=3)]
    evidence: Annotated[list[Finding], Field(max_length=128)]
    coverage: Annotated[list[Coverage], Field(min_length=9, max_length=9)]
    timings_ms: AnalysisTime
    model: ModelDecision

    @model_validator(mode="after")
    def check_relationships(self):
        rows = {row.id: row for row in self.evidence}
        if len(rows) != len(self.evidence) or tuple(row.part for row in self.coverage) != evidence.PARTS:
            raise ValueError("Invalid research row sequence")
        seen = set()
        for row in self.evidence:
            if any(target not in seen or rows[target].folded_under for target in row.folded_under):
                raise ValueError("Invalid research fold reference")
            seen.add(row.id)
        if (len(set(self.ranked_reason_ids)) != len(self.ranked_reason_ids)
                or any(key not in rows or rows[key].folded_under for key in self.ranked_reason_ids)):
            raise ValueError("Invalid research reason reference")
        if ("apps.permission_profile" in rows) is not (self.model.flagged is True):
            raise ValueError("Inconsistent research model evidence")
        return self


class Record(Projection):
    analysis_id: AnalysisID
    timings_ms: RecordTime


class WorkerReply(ClosedModel):
    status: Literal["projected", "projection_refused"]
    level: LevelToken | None
    projection: Projection | None

    @model_validator(mode="after")
    def check_reply(self):
        if self.status == "projected":
            if self.projection is None or self.projection.level != self.level:
                raise ValueError("Inconsistent research reply")
        elif self.projection is not None:
            raise ValueError("Unexpected research projection")
        return self


def decode_reply(raw):
    return WorkerReply.model_validate(strict_json(raw))


def _counts(pairs):
    pairs_map = dict(pairs)
    if len(pairs_map) != len(pairs):
        raise ValueError("Duplicate research counter")
    return pairs_map


def elapsed_ms(start, end):
    elapsed = end - start
    if not 0 <= elapsed <= 120:
        raise ValueError("Invalid research elapsed time")
    return int(elapsed * 100) * 10


def project(level, ranked, records, folded_under, coverage, diagnostics, analysis_ms):
    """Select explicit fields. Report prose and facts do not enter this function."""
    rows = [
        dict(id=row.id, category=row.category, tier=row.tier, source=row.source, scope=row.scope,
             coverage=row.coverage, counts=_counts(row.counts), folded_under=list(folds))
        for row, folds in zip(records, folded_under, strict=True)
    ]
    parts = [dict(part=row.part, status=row.status, reason=row.reason, counts=_counts(row.counts)) for row in coverage]
    state = diagnostics["reason"]
    score, cutoff = diagnostics["raw_score"], diagnostics["cutoff_raw"]
    flags = score >= cutoff if type(score) is float and type(cutoff) is float and state == "eligible" else None
    return Projection.model_validate(dict(
        schema_version="apk-research-1", report_schema_version=SCHEMA_VERSION,
        level=level, ranked_reason_ids=list(ranked), evidence=rows, coverage=parts,
        timings_ms={"analysis": analysis_ms},
        model={"state": state, "raw_score": score, "cutoff_raw": cutoff, "flagged": flags},
    ))


def analyse_for_research(data, *, answers=None, **options):
    if not allowed():
        return WorkerReply(status="projection_refused", level=None, projection=None)
    options["hash_lookup"] = False
    if answers is not None:
        answers = answers.model_copy(update={"hash_lookup": False})
    start = time.monotonic()
    with permission_classifier.capture_diagnostics(include_cutoff=True) as diagnostics:
        result = apk.analyse_apk(data, answers=answers, **options)
    end = time.monotonic()
    records = result.records
    if any(row.id == "apps.hash_malicious" or row.source == "hash_reputation" for row in records):
        return WorkerReply(status="projection_refused", level=None, projection=None)
    level = result.report.level.value
    try:
        projection = project(level, result.ranked_reason_ids, records, result.folded_under,
                             result.coverage, diagnostics, elapsed_ms(start, end))
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
        return WorkerReply(status="projection_refused", level=level, projection=None)
    return WorkerReply(status="projected", level=level, projection=projection)
