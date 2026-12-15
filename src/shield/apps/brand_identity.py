"""Offline comparison of the declared application label and exact package ID."""

import csv
from dataclasses import dataclass
from datetime import date
from enum import Enum
import io
import json
import os
from pathlib import Path
import re
import stat
import unicodedata
from urllib.parse import parse_qs, urlsplit

from shield.apps.catalog import PACKAGE
from shield.core.fold import _fold_chars

_REFERENCE = Path(__file__).resolve().parents[3] / 'docs/reference'
OWNER_PATH = _REFERENCE / 'owner_bank_upi_packages.csv'
ALIASES_PATH = _REFERENCE / 'apk_brand_aliases.json'
MAX_REFERENCE_BYTES = 1024 * 1024
OWNER_FIELDS = ('app_name', 'package_id', 'developer_on_page', 'category', 'source_url', 'access_date', 'how_checked')
GROUP_FIELDS = {'id', 'display', 'aliases', 'owner_packages', 'rbi_pairs'}
METHODS = {'page_fetched', 'seen_in_search_result'}
_CSV_FIELD = r'"(?:[^"\r\n]|"")*"|[^,"\r\n]*'
_CSV_ROW = re.compile(rf'(?:{_CSV_FIELD})(?:,(?:{_CSV_FIELD})){{6}}')


class Coverage(Enum):
    NO_REFERENCE = 'no_reference'
    NO_METADATA = 'no_metadata'
    COMPLETE = 'complete'
    PARTIAL = 'partial'
    INCOMPLETE = 'incomplete'


@dataclass(frozen=True)
class Group:
    id: str
    display: str
    aliases: tuple[tuple[str, ...], ...]
    packages: frozenset[str]
    ready: bool


@dataclass(frozen=True)
class Comparison:
    coverage: Coverage
    mismatches: tuple[tuple[str, str], ...] = ()
    exact_hits: tuple[str, ...] = ()


def tokens(text):
    folded = ''.join(_fold_chars(text)[0]).casefold()
    buffer = []
    words = []
    for char in folded:
        if unicodedata.category(char)[0] in 'LMN':
            buffer.append(char)
        elif buffer:
            words.append(''.join(buffer))
            buffer.clear()
    if buffer:
        words.append(''.join(buffer))
    return tuple(words)


def _bounded_text(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as file:
        if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
            raise ValueError('brand reference is not a regular file')
        raw = file.read(MAX_REFERENCE_BYTES + 1)
    if len(raw) > MAX_REFERENCE_BYTES:
        raise ValueError('brand reference exceeds size limit')
    return raw.decode('utf-8')


def _text(value, max_chars):
    if (not isinstance(value, str) or not value.strip() or len(value) > max_chars
            or any(unicodedata.category(c) in {'Cc', 'Cf', 'Cs'} for c in value)):
        raise ValueError('invalid brand reference field')
    return value


def _package(value):
    return isinstance(value, str) and len(value) <= 255 and re.fullmatch(PACKAGE, value) is not None


def _play_id(url, package):
    parts = urlsplit(_text(url, 2048))
    query = parse_qs(parts.query, strict_parsing=True, keep_blank_values=True, max_num_fields=2)
    return (parts.scheme == 'https' and parts.netloc == 'play.google.com'
            and parts.path == '/store/apps/details' and not parts.fragment
            and set(query) <= {'id', 'hl'} and query.get('id') == [package]
            and ('hl' not in query or len(query['hl']) == 1
                 and re.fullmatch(r'[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{2,8})*', query['hl'][0])))


def _owner_rows(raw):
    if any(not _CSV_ROW.fullmatch(line.removesuffix('\r')) for line in raw.removesuffix('\n').split('\n')):
        raise ValueError('invalid owner CSV quoting or field count')
    reader = csv.reader(io.StringIO(raw, newline=''), strict=True)
    if tuple(next(reader, ())) != OWNER_FIELDS:
        raise ValueError('invalid owner CSV header')
    rows = {}
    for row in reader:
        title, package, developer, category, url, checked_on, method = row
        _text(title, 255)
        _text(developer, 255)
        if (not _package(package) or package in rows or category not in {'bank', 'upi_wallet'}
                or not _play_id(url, package) or date.fromisoformat(checked_on).isoformat() != checked_on
                or method not in METHODS or len(rows) >= 5000):
            raise ValueError('invalid owner CSV row')
        rows[package] = method
    if not rows:
        raise ValueError('empty owner CSV')
    return rows


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate key in brand alias JSON')
        result[key] = value
    return result


def _collection(value, maximum, *, minimum=0):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise ValueError('invalid brand reference collection')
    return value


def _rbi_pair(row):
    if not isinstance(row, dict) or not _package(row.get('package')):
        raise ValueError('invalid RBI package')
    label = tokens(_text(row.get('label'), 255))
    if not label:
        raise ValueError('invalid RBI label')
    return row['package'], label


def _rbi_index(entries):
    result = {}
    for row in _collection(entries, 5000, minimum=1):
        package, label = _rbi_pair(row)
        if package in result:
            raise ValueError('duplicate RBI package')
        result[package] = label
    return result


def _groups(raw, owner, rbi):
    document = json.loads(raw, object_pairs_hook=_unique_object)
    if (not isinstance(document, dict) or set(document) != {'version', 'groups'}
            or type(document['version']) is not int or document['version'] != 1):
        raise ValueError('invalid brand alias version')
    groups = {}
    alias_keys = set()
    package_groups = {}
    assigned_owner = set()
    anchor_count = 0
    for row in _collection(document['groups'], 256, minimum=1):
        if not isinstance(row, dict) or set(row) != GROUP_FIELDS:
            raise ValueError('invalid brand group')
        group_id = _text(row['id'], 48)
        display = _text(row['display'], 40)
        if not re.fullmatch(r'[a-z][a-z0-9_]*', group_id) or group_id in groups:
            raise ValueError('invalid brand group ID')
        aliases = []
        for value in _collection(row['aliases'], 16, minimum=1):
            phrase = tokens(_text(value, 80))
            if not phrase or phrase in alias_keys:
                raise ValueError('duplicate or empty brand alias')
            aliases.append(phrase)
            alias_keys.add(phrase)

        owner_packages = _collection(row['owner_packages'], 5000)
        rbi_pairs = _collection(row['rbi_pairs'], 5000)
        anchor_count += len(owner_packages) + len(rbi_pairs)
        if not (owner_packages or rbi_pairs) or anchor_count > 5000:
            raise ValueError('invalid brand anchor count')
        for package in owner_packages:
            if not _package(package) or package in assigned_owner:
                raise ValueError('invalid or repeated owner assignment')
            assigned_owner.add(package)
        lender_packages = {}
        for pair in rbi_pairs:
            if not isinstance(pair, dict) or set(pair) != {'package', 'label'}:
                raise ValueError('invalid RBI anchor')
            package, label = _rbi_pair(pair)
            if package in lender_packages:
                raise ValueError('duplicate RBI anchor')
            lender_packages[package] = label

        packages = frozenset(owner_packages) | lender_packages.keys()
        for package in packages:
            if package_groups.setdefault(package, group_id) != group_id:
                raise ValueError('package assigned to several brands')
        ready = (all(owner.get(package) == 'page_fetched' for package in owner_packages)
                 and all(rbi.get(package) == label for package, label in lender_packages.items()))
        groups[group_id] = Group(group_id, display, tuple(aliases), frozenset(packages), ready)

    if not owner.keys() <= assigned_owner:
        raise ValueError('unassigned owner CSV row')
    return tuple(groups[group_id] for group_id in sorted(groups))


def load_index(rbi_entries):
    """Return one immutable comparison snapshot, or None on unavailable references."""
    try:
        owner = _owner_rows(_bounded_text(OWNER_PATH))
        return _groups(_bounded_text(ALIASES_PATH), owner, _rbi_index(rbi_entries))
    except (OSError, ValueError, csv.Error, RecursionError):
        return None


def _matches(words, aliases):
    for alias in aliases:
        size = len(alias)
        if any(words[start:start + size] == alias for start in range(len(words) - size + 1)):
            return True
    return False


def compare(label, package, index):
    if index is None:
        return Comparison(Coverage.NO_REFERENCE)
    if not isinstance(label, str) or len(label) > 512 or not _package(package):
        return Comparison(Coverage.NO_METADATA)
    words = tokens(label)
    if not words:
        return Comparison(Coverage.NO_METADATA)
    ready = []
    unresolved = False
    for group in index:
        if _matches(words, group.aliases):
            if group.ready:
                ready.append(group)
            else:
                unresolved = True
    coverage = Coverage.COMPLETE
    if unresolved:
        coverage = Coverage.PARTIAL if ready else Coverage.INCOMPLETE
    return Comparison(
        coverage,
        tuple((group.id, group.display) for group in ready if package not in group.packages),
        tuple(group.id for group in ready if package in group.packages),
    )
