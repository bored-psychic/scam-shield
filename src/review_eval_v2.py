"""Pre-registered inputs shared by the offline D39 query wording scripts."""

import csv
from contextlib import contextmanager
from dataclasses import dataclass
from fcntl import LOCK_EX, LOCK_NB, flock
from hashlib import sha256

from review_eval import Domain, ManifestError, load_manifest
from shield.config import ROOT

SPLIT_PATH = ROOT / "docs" / "review_eval" / "split_v2.csv"
RAW_V2_DIR = ROOT / "data" / "review_eval" / "raw_v2"
REPORT_V2_PATH = ROOT / "reports" / "web_reviews_eval_v2.md"
WORDINGS = {
    "A": "{domain} reviews",
    "B": "{domain} scam",
    "C": "{domain} complaints",
    "D": "is {domain} legit",
}
NEW_WORDINGS = ("B", "C", "D")
SPLIT_COLUMNS = ["domain", "label", "split"]
SEED = 39
FIXTURE_DOMAIN = "msretro.com"
SHOPS_PER_LABEL = 15
MAX_QUERIES_PER_WORDING = 2 * SHOPS_PER_LABEL
MAX_QUERIES = len(NEW_WORDINGS) * MAX_QUERIES_PER_WORDING


@dataclass(frozen=True)
class Shop:
    domain: Domain
    split: str


def seeded_sample(domains):
    eligible = [domain for domain in domains if domain.target and FIXTURE_DOMAIN not in (domain.name, domain.target)]
    sample = []
    for label, tune_count in (("real", 7), ("scam", 8)):
        ranked = sorted(
            (domain for domain in eligible if domain.label == label),
            key=lambda domain: (sha256(f"{SEED}:{domain.name}".encode("ascii")).hexdigest(), domain.name),
        )
        if len(ranked) < SHOPS_PER_LABEL:
            raise ManifestError(f"The v2 experiment requires {SHOPS_PER_LABEL} eligible {label} shops.")
        sample.extend(
            Shop(domain, "tune" if index < tune_count else "holdout")
            for index, domain in enumerate(ranked[:SHOPS_PER_LABEL])
        )
    return sample


def load_sample(domains_path, split_path):
    manifest = load_manifest(domains_path)
    if blocker := manifest.collection_blocker():
        raise ManifestError(blocker)
    sample = seeded_sample(manifest.domains)
    with split_path.open(encoding="utf-8", newline="") as file:
        rows = csv.reader(file, strict=True)
        expected = [[shop.domain.name, shop.domain.label, shop.split] for shop in sample]
        if next(rows, None) != SPLIT_COLUMNS or list(rows) != expected:
            raise ManifestError("The v2 split does not match the pre-registered sample.")
    return sample


@contextmanager
def lock_results(raw_dir):
    with (raw_dir / ".collect.lock").open("a", encoding="utf-8") as lock:
        try:
            flock(lock, LOCK_EX | LOCK_NB)
        except BlockingIOError:
            raise ManifestError("Another v2 collection or evaluation is using the raw directory.") from None
        yield
