"""Local manifest and paths for the D39 web reviews evaluation."""

import csv
from dataclasses import dataclass
import re

from shield.config import ROOT
from shield.links import web_reviews

DOMAINS_PATH = ROOT / "docs" / "review_eval" / "domains_v1.csv"
RAW_DIR = ROOT / "data" / "review_eval" / "raw"
REPORT_PATH = ROOT / "reports" / "web_reviews_eval_v1.md"
COLUMNS = ["domain", "label", "source_note", "eligible"]
PLACEHOLDER = "OWNER: add about 20 scam shop domains here"
MIN_SCAM_DOMAINS = 10
BARE_HOST = re.compile(r"[a-z0-9.:[\]-]{1,253}")
SAFE_RETRY_ERRORS = frozenset({"not_configured", "refused_before_send", "auth_failed"})
UNCERTAIN_ERRORS = frozenset({
    "http_error", "timeout", "bad_response", "provider_error", "transport_error", "dispatch_unconfirmed",
})
LEGACY_ERROR = "legacy_unclassified"


def attempt_error(document):
    """Return a fixed category for a saved failure, or None for a saved response."""
    if not isinstance(document, dict):
        raise ValueError
    payload = document["response"]
    category = document.get("error_category")
    if category is None:
        return LEGACY_ERROR if payload is None else None
    if (payload is not None or not isinstance(category, str)
            or category not in SAFE_RETRY_ERRORS | UNCERTAIN_ERRORS):
        raise ValueError
    return category


def status_code(value, low, high):
    """Accept only numeric status codes, even when reading a local raw file."""
    return value if type(value) is int and low <= value <= high else None


def error_label(category, document):
    details = []
    if http := status_code(document.get("http_status"), 100, 599):
        details.append(f"HTTP {http}")
    if provider := status_code(document.get("provider_status"), 10_000, 99_999):
        details.append(f"provider {provider}")
    if category == LEGACY_ERROR:
        details.append("old collector recorded no error")
    return f"{category} ({', '.join(details)})" if details else category


class ManifestError(ValueError):
    """A manifest problem safe to display in the terminal."""


@dataclass(frozen=True)
class Domain:
    name: str
    label: str
    target: str | None
    exclusion: str | None

    @property
    def eligible(self):
        return "yes" if self.target else f"skipped: {self.exclusion}"

    def raw_file(self, raw_dir):
        return raw_dir / f"{self.name}.json"


@dataclass
class Manifest:
    domains: list[Domain]
    has_placeholder: bool

    def collection_blocker(self):
        if self.has_placeholder:
            return f"Remove the placeholder after filling the scam block. {PLACEHOLDER}."
        if sum(domain.label == "scam" for domain in self.domains) < MIN_SCAM_DOMAINS:
            return f"The domain list requires at least {MIN_SCAM_DOMAINS} scam domains."
        return None


def load_manifest(path):
    if not web_reviews.load_lists().has_tranco:
        raise ManifestError("The app's local Tranco list is required for eligibility.")

    domains, names, targets = [], set(), set()
    has_placeholder = False
    with path.open(encoding="utf-8", newline="") as file:
        rows = csv.DictReader(file, strict=True)
        if rows.fieldnames != COLUMNS:
            raise ManifestError("Expected the domain, label, source_note and eligible columns.")
        for row in rows:
            line = rows.line_num
            if None in row or None in row.values():
                raise ManifestError(f"Expected four columns on line {line}.")
            name, label, note, recorded = (row[column].strip() for column in COLUMNS)
            if note == PLACEHOLDER and not name:
                has_placeholder = True
                continue
            if not BARE_HOST.fullmatch(name) or label not in {"real", "scam"} or not note:
                raise ManifestError(f"Expected a bare lowercase host, label and source note on line {line}.")
            if name in names:
                raise ManifestError(f"Duplicate domain on line {line}.")
            target, exclusion = web_reviews.review_target(name)
            domain = Domain(name, label, target, exclusion)
            if recorded and recorded != domain.eligible:
                raise ManifestError(f"Recorded eligibility disagrees with the local app lists on line {line}.")
            if target and target in targets:
                raise ManifestError(f"Duplicate production search target on line {line}.")
            names.add(name)
            if target:
                targets.add(target)
            domains.append(domain)
    return Manifest(domains, has_placeholder)
