"""Loan-app takedown list (D50). Local, curated, no network. See loan_blocklist.json's _about for the rules.

A package entry matches only the exact package ID (a Play Store link is reduced to its id= by catalog.parse_query). A name entry matches only an
exact name after the same normalisation apk.name_keys uses, and never raises a level. Wording never says "fake" or "illegal": it says who named the
app, when, and who reported it."""
import json, re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

PATH = Path(__file__).with_name("loan_blocklist.json")
MAX_BYTES = 256 * 1024
STALE_DAYS = 180
SOURCE_TYPES = frozenset({"government", "police", "parliament", "news"})
_PACKAGE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_KEYS = {"match", "value", "source_type", "authority", "action_date", "source", "reported_date", "url", "note"}


@dataclass(frozen=True)
class Entry:
    match: str
    value: str
    source_type: str
    authority: str
    action_date: str
    source: str
    reported_date: str
    url: str
    note: str


def _fmt(d):
    y, m, dd = map(int, d.split("-"))
    d = date(y, m, dd)
    return f"{d.day} {d:%b %Y}"


def validate(data):
    """The list of problems in a parsed list file (empty = valid). Used by the loader and by scripts/check_loan_blocklist.py."""
    bad = []
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list) or not _DATE.match(str(data.get("reviewed", ""))):
        return ["top level needs 'reviewed' (YYYY-MM-DD) and an 'entries' list"]
    seen = set()
    for i, e in enumerate(data["entries"]):
        where = f"entry {i + 1}"
        if not isinstance(e, dict) or set(e) != _KEYS:
            bad.append(f"{where}: keys must be exactly {sorted(_KEYS)}")
            continue
        if e["match"] not in ("package", "name"):
            bad.append(f"{where}: match must be 'package' or 'name'")
        if e["match"] == "package" and not _PACKAGE.match(e["value"]):
            bad.append(f"{where}: not an Android package ID")
        if e["match"] == "name" and not (2 <= len(e["value"].strip()) <= 80):
            bad.append(f"{where}: name must be 2-80 characters")
        if e["source_type"] not in SOURCE_TYPES:
            bad.append(f"{where}: source_type must be one of {sorted(SOURCE_TYPES)}")
        for k in ("action_date", "reported_date"):
            if not _DATE.match(e[k]):
                bad.append(f"{where}: {k} must be YYYY-MM-DD")
        if not e["url"].startswith("https://") or not e["source"].strip() or not e["authority"].strip():
            bad.append(f"{where}: needs an https source URL, a source and an authority (no entry without a source)")
        if not bad and len(describe(Entry(**e))) > 120:
            bad.append(f"{where}: the sentence shown to the user is over 120 characters; shorten source or authority")
        key = (e["match"], e["value"].lower())
        if key in seen:
            bad.append(f"{where}: duplicate {e['match']} {e['value']}")
        seen.add(key)
    return bad


def load(path=PATH):
    """(entries, reviewed date string) or (None, None) when the file is missing, too large or invalid: the lookup then says the list was not checked."""
    try:
        raw = path.read_bytes()
        if len(raw) > MAX_BYTES:
            return None, None
        data = json.loads(raw)
    except (OSError, ValueError):
        return None, None
    if validate(data):
        return None, None
    return [Entry(**e) for e in data["entries"]], data["reviewed"]


def stale(reviewed, today=None):
    y, m, d = map(int, reviewed.split("-"))
    return ((today or date.today()) - date(y, m, d)).days > STALE_DAYS


def find(query_kind, query_value, name_keys, entries):
    """(package entry or None, name entry or None) for one lookup query."""
    pkg = name = None
    if query_kind in ("package", "play_store"):
        pkg = next((e for e in entries if e.match == "package" and e.value == query_value), None)
    if query_kind == "name":
        keys = name_keys(query_value)
        name = next((e for e in entries if e.match == "name" and name_keys(e.value) & keys), None)
    return pkg, name


def describe(e):
    """One sentence for the user, without the words 'fake' or 'illegal'."""
    who = f", reported by {e.source} ({_fmt(e.reported_date)})" if e.source_type == "news" else f" ({e.source})"
    return f"Named in a takedown direction by {e.authority} ({_fmt(e.action_date)}){who}."
