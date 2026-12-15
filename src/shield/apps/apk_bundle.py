"""Read bundle directory metadata and inflate only the manifest and selected base."""
from dataclasses import dataclass
import json
from zipfile import ZipInfo

from shield.apps import apk_format, dex_strings

MAX_APKS = 64
MAX_JSON_BYTES = 64 * 1024
MAX_JSON_DEPTH = 8
MANIFEST = 'manifest.json'
BASE_NAMES = ('base.apk', 'base-master.apk', 'splits/base-master.apk')


@dataclass
class BundleBudget:
    bytes_read: int = 0

    def charge_bytes(self, amount):
        self.bytes_read += amount
        if self.bytes_read > apk_format.MAX_TOTAL:
            raise apk_format.ArchiveBudgetExceeded()


@dataclass(frozen=True)
class Bundle:
    base: ZipInfo | None
    apk_count: int
    config_count: int
    data_count: int
    budget: BundleBudget


def _is_config(info):
    return info.filename.rpartition('/')[2].startswith('config.')


def _within_json_depth(value):
    # value is at most MAX_JSON_BYTES (decoded from the bounded member).
    depth = 0
    quoted = escaped = False
    for char in value:
        if quoted:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in '[{':
            depth += 1
            if depth > MAX_JSON_DEPTH:
                return False
        elif char in ']}':
            depth -= 1
            if depth < 0:
                return False
    return depth == 0 and not quoted


def _invalid_json_constant(_):
    raise ValueError()


def _manifest_base(data, info, cd_start, budget, candidates):
    if info is None or info.file_size > MAX_JSON_BYTES:
        return None
    try:
        raw = dex_strings.read_member(data, info, cd_start, budget,
                                      file_limit=info.file_size, total_limit=apk_format.MAX_TOTAL)
        value = raw.decode('utf-8-sig')
        parsed = json.loads(value, parse_constant=_invalid_json_constant) if _within_json_depth(value) else None
    except ValueError:
        return None
    splits = parsed.get('split_apks') if isinstance(parsed, dict) else None
    if isinstance(splits, list):
        # The JSON byte cap also bounds the number of list items.
        for split in splits:
            if isinstance(split, dict) and split.get('id') == 'base':
                name = split.get('file')
                if isinstance(name, str) and name in candidates:
                    return candidates[name]
    return None


def read_bundle(data, archive, cd_start):
    """Return a bundle listing, or None for a readable ZIP with no candidate APKs."""
    candidates = {}
    names = set()
    total = data_count = 0
    manifest = None
    # open_archive capped the central directory and the number of entries.
    for info in archive.infolist():
        total = apk_format.check_entry(info, names, total)
        if info.is_dir():
            continue
        directory, separator, basename = info.filename.rpartition('/')
        if info.filename == MANIFEST:
            manifest = info
        elif basename.lower().endswith('.apk') and (
                not separator or (directory not in ('', '.', '..') and '/' not in directory)):
            if len(candidates) == MAX_APKS:
                raise apk_format.ArchiveBudgetExceeded()
            candidates[info.filename] = info
        else:
            data_count += 1
    if not candidates:
        return None

    budget = BundleBudget()
    base = next((candidates[name] for name in BASE_NAMES if name in candidates), None)
    if base is None:
        base = _manifest_base(data, manifest, cd_start, budget, candidates)
    if base is None and len(candidates) == 1:
        base = next(iter(candidates.values()))
    config_count = sum(_is_config(info) for info in candidates.values() if info is not base)
    return Bundle(base, len(candidates), config_count, data_count, budget)


def read_base(data, bundle, cd_start):
    info = bundle.base
    if info.file_size > apk_format.MAX_BYTES:
        raise apk_format.ArchiveBudgetExceeded()
    return dex_strings.read_member(data, info, cd_start, bundle.budget,
                                   file_limit=info.file_size, total_limit=apk_format.MAX_TOTAL)
