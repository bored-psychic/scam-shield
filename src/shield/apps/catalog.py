"""Empty v1 catalog and string-only query classification. Never fetch a link."""
import json
from pathlib import Path
import re
from typing import NamedTuple

CATALOG_PATH = Path(__file__).with_name("catalog.json")
PACKAGE = r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+"


class Query(NamedTuple):
    kind: str
    value: str


def parse_query(text: str) -> Query:
    """Classify supported store syntax without URL resolution or fetching."""
    text = text.strip()
    store = re.fullmatch(r"(?:(?:https?://)?play\.google\.com/store/apps/details|market://details)\?([^\s#]+)(?:#[^\s]*)?", text, re.I)
    if store:
        ids = [part[3:] for part in store[1].split("&") if part.startswith("id=")]
        if len(ids) == 1 and re.fullmatch(PACKAGE, ids[0]):
            return Query("play_store", ids[0])
    if re.fullmatch(PACKAGE, text):
        return Query("package", text)
    if "://" in text or text.lower().startswith(("www.", "play.google.com/")):
        return Query("unrecognised_link", "")
    return Query("name", text)


def catalog_available() -> bool:
    """Only the empty format is supported in B1a. Fail closed on any other file.

    Adding catalog entries cannot enable trust claims or exemptions accidentally.
    Catalog adoption needs a separate policy and evidence review.
    """
    try:
        return json.loads(CATALOG_PATH.read_text(encoding="utf-8")) == {"version": 1, "apps": []}
    except (OSError, ValueError, UnicodeError):
        return False
