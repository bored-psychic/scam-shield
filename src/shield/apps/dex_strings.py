"""Bounded classic DEX string tables. No instructions, raw excerpts or execution.

Format reference: https://source.android.com/docs/core/runtime/dex-format
Only little-endian standalone versions 035/037/038/039/040 are supported.
"""
import codecs
import ipaddress
from dataclasses import dataclass, field
import re
import struct
import zlib
from urllib.parse import urlsplit
from shield.apps import dex_structure
from shield.apps.behaviour_terms import SHORTENERS
from shield.apps.framework_apis import TERMS
from shield.apps.gambling_content import Clues

MAX_FILES = 8
MAX_FILE_BYTES = 32 * 1024 * 1024
MAX_TOTAL_BYTES = 96 * 1024 * 1024
MAX_STRINGS = 500_000
MAX_STRING_BYTES = 4096
MAX_STRING_WORK = 32 * 1024 * 1024
MAX_MAP_ITEMS = 128
BLOCK = 64 * 1024
VERSIONS = (b'035', b'037', b'038', b'039', b'040')

# Fixed examples only: never retain an APK substring, URL, token or credential.
# These are extraction markers, not evidence of calls/behaviour or verdict rules.
MARKERS = (
    'api.telegram.org/bot', 'InMemoryDexClassLoader', 'DexClassLoader', 'PathClassLoader',
    'loadLibrary', 'SmsManager', 'sendTextMessage', 'Telephony$Sms', 'SMS_RECEIVED',
    'ClipboardManager', 'upi://', 'upi.pay', 'AccessibilityService',
    'TYPE_APPLICATION_OVERLAY', 'SYSTEM_ALERT_WINDOW', 'getInstalledPackages',
    'setComponentEnabledSetting', 'DevicePolicyManager', 'lockNow', 'wipeData',
    '/system/bin/sh', 'Runtime.exec', 'WebView', 'loadUrl', 'ContactsContract',
    'okhttp', 'HttpURLConnection', 'https://', 'http://', 'java/net/URLConnection',
    'java/net/Socket', 'java/lang/Runtime', 'java/lang/System', 'System.loadLibrary',
    '/sdcard/', '/storage/', '/data/user/', 'onAccessibilityEvent', 'AccessibilityEvent',
)
_MARKER_PATTERN = re.compile('|'.join(re.escape(s) for s in sorted(MARKERS, key=len, reverse=True)))
_SU = re.compile(r'(?<![A-Za-z0-9_])su(?![A-Za-z0-9_])')
_FOUR_BYTE = re.compile(b'[\xf0-\xff]')
_MEMBER = re.compile(r'classes(?:[2-9][0-9]*|1[0-9]+)?\.dex')
_URL = re.compile(r'''https?://[^\s<>"'\x00]{1,4096}''', re.I)
URL_HTTPS, URL_IP, URL_SHORTENER, URL_TELEGRAM = 1, 2, 4, 8
TELEGRAM_MARKER = 'api.telegram.org/bot'
HIT_KEYS = frozenset(MARKERS) | {'su', 'exec', 'load', 'raw_ip_url', 'shortener_url', 'https_url'}
MARKER_GROUPS = {marker: tuple(group for group, terms in TERMS.items() if marker in terms)
                 for marker in HIT_KEYS}


class DexUnreadable(ValueError):
    def __init__(self):
        super().__init__('Could not read this file.')


def _require(condition):
    if not condition:
        raise DexUnreadable()


def member_name(name):
    return _MEMBER.fullmatch(name) is not None


@dataclass
class Budget:
    resolved: int = 0
    bytes_read: int = 0
    strings: int = 0
    work: int = 0
    walk: dex_structure.WalkBudget = field(default_factory=dex_structure.WalkBudget)

    def charge_bytes(self, amount):
        self.bytes_read += amount
        _require(self.bytes_read <= MAX_TOTAL_BYTES)

    def charge_work(self, amount):
        self.work += amount
        _require(self.work <= MAX_STRING_WORK)


@dataclass
class StringHits:
    structure: dex_structure.DexStructure = field(default_factory=dex_structure.DexStructure)
    gambling: Clues = field(default_factory=Clues)
    files: int = 0
    strings: int = 0
    classes: int = 0
    truncated: int = 0
    counts: dict[str, int] = field(default_factory=dict)
    url_masks: set[int] = field(default_factory=set)
    telegram_outside_url: bool = False

    @property
    def examples(self):
        # Canonical vocabulary, never a raw or partially masked string excerpt.
        return tuple(sorted(self.counts)[:3])


def local_extent(archive_bytes, info, directory_start):
    """The [start, end) range of one member's compressed data, after checking that its local header matches the
    central entry (flags, method, name, CRC and sizes) and that the data lies before the central directory."""
    p = info.header_offset
    _require(0 <= p and p + 30 <= directory_start and archive_bytes[p:p+4] == b'PK\x03\x04')
    flags, method = struct.unpack_from('<HH', archive_bytes, p + 6)
    crc, compressed, uncompressed = struct.unpack_from('<III', archive_bytes, p + 14)
    name_len, extra_len = struct.unpack_from('<HH', archive_bytes, p + 26)
    start = p + 30 + name_len + extra_len
    end = start + info.compress_size
    _require(flags == info.flag_bits and method == info.compress_type and method in (0, 8))
    # UTF-8 names, data descriptors and deflate option bits only. Do not bypass
    # ZipExtFile's rejection of encrypted/patched/strong-encryption features.
    _require(flags & ~0x080e == 0 and (method == 8 or flags & 6 == 0))
    _require(start <= end <= directory_start)
    _require(archive_bytes[p+30:p+30+name_len] == info.filename.encode('utf-8' if flags & 0x800 else 'cp437'))
    if not flags & 8:
        _require((crc, compressed, uncompressed) == (info.CRC, info.compress_size, info.file_size))
    else:
        _require(crc in (0, info.CRC) and compressed in (0, info.compress_size)
                 and uncompressed in (0, info.file_size))
    return start, end


def read_member(archive_bytes, info, directory_start, budget, *, file_limit=None, total_limit=None, sniff=None):
    """Inflate from bounded memory ranges, independently of ZipExtFile's size cap.

    ZipExtFile can stop at a false central-directory uncompressed size. Reading
    the compressed extent directly lets us require a complete deflate stream,
    exact uncompressed size and CRC, with live limits on bytes actually produced.
    """
    file_limit = MAX_FILE_BYTES if file_limit is None else file_limit
    total_limit = MAX_TOTAL_BYTES if total_limit is None else total_limit
    _require(info.file_size <= file_limit)
    start, end = local_extent(archive_bytes, info, directory_start)
    method = info.compress_type
    if sniff:
        file_limit = info.file_size
    output = bytearray()
    inflater = zlib.decompressobj(-15) if method == 8 else None
    def retain(value):
        _require(len(output) + len(value) <= file_limit)
        budget.charge_bytes(len(value))
        output.extend(value)
        if sniff and len(output) == min(4096, info.file_size) and value:
            sniff(output)

    def block_limit():
        size = 4096 - len(output) if sniff and len(output) < 4096 else BLOCK
        limit = min(size, file_limit - len(output) + 1, total_limit - budget.bytes_read + 1)
        _require(limit > 0)
        return limit
    for offset in range(start, end, BLOCK):
        pending = memoryview(archive_bytes)[offset:min(end, offset + BLOCK)]
        if inflater is None:
            if sniff and not output and len(pending) > 4096:
                retain(pending[:4096])
                pending = pending[4096:]
            retain(pending)
        else:
            while pending:
                try:
                    value = inflater.decompress(pending, block_limit())
                except zlib.error:
                    raise DexUnreadable() from None
                retain(value)
                pending = inflater.unconsumed_tail
                _require(not inflater.unused_data)
    # max_length may leave output buffered even with no unconsumed input.
    # Drain using the same cap; flush(length) is not an output-size limit.
    while inflater is not None and not inflater.eof:
        try:
            value = inflater.decompress(b'', block_limit())
        except zlib.error:
            raise DexUnreadable() from None
        if not value:
            break
        retain(value)
    _require(inflater is None or (inflater.eof and not inflater.unconsumed_tail and not inflater.unused_data))
    _require(len(output) == info.file_size and zlib.crc32(output) == info.CRC)
    return output


def _u32(data, offset):
    return struct.unpack_from('<I', data, offset)[0]


def _string(data, offset, end, budget):
    try:
        expected, offset = dex_structure.read_uleb(data, offset, end, budget.charge_work)
    except dex_structure.InvalidStructure:
        raise DexUnreadable() from None
    # A C-level bounded search charges every visited byte, including repeated
    # offsets. An adversarial suffix cannot force an unbounded rescan.
    stop = data.find(b'\0', offset, min(end, offset + MAX_STRING_WORK - budget.work + 1))
    _require(stop >= 0)
    budget.charge_work(stop - offset + 1)
    decoder = codecs.getincrementaldecoder('utf-8')('surrogatepass')
    units = 0; retained = ''; pending = b''
    for p in range(offset, stop, MAX_STRING_BYTES):
        raw = pending + bytes(data[p:min(stop, p + MAX_STRING_BYTES)])
        pending = b'\xc0' if raw.endswith(b'\xc0') else b''
        if pending:
            raw = raw[:-1]
        _require(_FOUR_BYTE.search(raw) is None)
        try:
            decoded = decoder.decode(raw.replace(b'\xc0\x80', b'\0'))
        except UnicodeError:
            raise DexUnreadable() from None
        units += len(decoded)
        if p == offset:
            retained = decoded
    try:
        decoded = decoder.decode(pending, final=True)
    except UnicodeError:
        raise DexUnreadable() from None
    units += len(decoded)
    _require(units == expected)
    # Combine paired UTF-16 surrogates; isolated surrogates are valid DEX string
    # code units and remain internal, never JSON text or examples.
    retained = retained.encode('utf-16le', 'surrogatepass').decode('utf-16le', 'surrogatepass')
    return retained, stop - offset > MAX_STRING_BYTES


def scan(data, budget, hits, package=""):
    """Validate relevant ranges and scan one classic DEX; retain only fixed hits."""
    _require(112 <= len(data) <= MAX_FILE_BYTES)
    _require(data[:4] == b'dex\n' and data[4:7] in VERSIONS and data[7] == 0)
    _require(_u32(data, 32) == len(data) and _u32(data, 36) == 112 and _u32(data, 40) == 0x12345678)
    data_size, data_off = struct.unpack_from('<II', data, 104)
    _require(data_size > 0 and data_size % 4 == 0 and data_off >= 112 and data_off % 4 == 0
             and data_off + data_size <= len(data))
    ranges = [(0, 112), (data_off, data_off + data_size)]
    count, strings_off = struct.unpack_from('<II', data, 56)
    _require(budget.strings + count <= MAX_STRINGS)
    for at, width in ((44, 1), (56, 4), (64, 4), (72, 12), (80, 8), (88, 8), (96, 32)):
        size, off = struct.unpack_from('<II', data, at)
        if not size:
            _require(off == 0)
            continue
        _require(off >= 112 and off + size * width <= len(data))
        _require(at == 44 or off % 4 == 0)
        _require(at not in (64, 72) or size <= 65536)
        ranges.append((off, off + size * width))
    ranges.sort()
    _require(all(left[1] <= right[0] for left, right in zip(ranges, ranges[1:])))
    end = data_off + data_size
    map_off = _u32(data, 52)
    _require(data_off <= map_off and map_off % 4 == 0 and map_off + 4 <= end)
    map_count = _u32(data, map_off)
    _require(0 < map_count <= MAX_MAP_ITEMS and map_off + 4 + 12 * map_count <= end)
    seen = set(); previous = -1; string_start = None; string_end = end
    entries = []
    for i in range(map_count):
        kind, unused, size, off = struct.unpack_from('<HHII', data, map_off + 4 + i * 12)
        _require(unused == 0 and kind not in seen and size > 0 and previous < off < len(data))
        entries.append((kind, size, off))
        seen.add(kind); previous = off
        if string_start is not None and off > string_start:
            string_end = min(string_end, off)
        # Fixed-size map entries must agree with the header; variable-size
        # sections are range checked, without interpreting executable content.
        if kind <= 6:
            size_at = {0: None, 1: 56, 2: 64, 3: 72, 4: 80, 5: 88, 6: 96}[kind]
            _require((size, off) == ((1, 0) if size_at is None else struct.unpack_from('<II', data, size_at)))
        else:
            _require(data_off <= off < end and size <= end - off)
        if kind in (7, 8):
            _require(off % 4 == 0 and off + size * (4 if kind == 7 else 8) <= end)
        if kind == 0x1000:
            _require(size == 1 and off == map_off)
        if kind == 0x2002:
            _require(size == count and count > 0)
            string_start = off
    _require(0 in seen and 0x1000 in seen and (not count or (1 in seen and 0x2002 in seen)))
    sections = {}
    section_end = end
    for kind, size, off in reversed(entries):
        sections[kind] = size, off, section_end
        section_end = off
    try:
        dex_structure.require(map_off + 4 + 12 * map_count <= sections[0x1000][2])
        plan = dex_structure.prepare(data, sections, count, budget)
    except dex_structure.InvalidStructure as exc:
        hits.structure.mark_partial(exc.reason)
        plan = None
    hits.files += 1
    hits.classes += _u32(data, 96)
    lowest_string = end
    string_groups = {}
    attribute = plan is not None and not budget.walk.stopped and any(
        offset for _, offset in plan.classes)
    for i in range(count):
        off = _u32(data, strings_off + i * 4)
        _require(string_start <= off < string_end and not map_off <= off < map_off + 4 + 12 * map_count)
        lowest_string = min(lowest_string, off)
        text, truncated = _string(data, off, string_end, budget)
        if plan and i in plan.strings and not truncated:
            plan.strings[i] = text
        budget.strings += 1; hits.strings += 1; hits.truncated += int(truncated)
        hits.gambling.add(text, 'DEX strings')
        if truncated:
            hits.gambling.partial = True
            hits.gambling.reasons.add('budget')
        found = {m.group() for m in _MARKER_PATTERN.finditer(text)}
        if _SU.search(text):
            found.add('su')
        if text in ('exec', 'load'):
            found.add(text)
        telegram_at = text.find(TELEGRAM_MARKER)
        for match in _URL.finditer(text):
            if 0 <= telegram_at < match.start():
                hits.telegram_outside_url = True
                telegram_at = text.find(TELEGRAM_MARKER, match.start())
            endpoint = match.start() <= telegram_at < match.end()
            if endpoint:
                telegram_at = text.find(TELEGRAM_MARKER, match.end())
            try:
                url = urlsplit(match.group())
                host = (url.hostname or '').lower()
                if not host:
                    hits.telegram_outside_url |= endpoint
                    continue
                mask = URL_TELEGRAM if endpoint else 0
                if url.scheme.lower() == 'https':
                    found.add('https_url')
                    mask |= URL_HTTPS
                try:
                    ipaddress.ip_address(host)
                    found.add('raw_ip_url')
                    mask |= URL_IP
                except ValueError:
                    if any(host == root or host.endswith('.' + root) for root in SHORTENERS):
                        found.add('shortener_url')
                        mask |= URL_SHORTENER
                if mask:
                    hits.url_masks.add(mask)
            except ValueError:
                hits.telegram_outside_url |= endpoint
        if telegram_at >= 0:
            hits.telegram_outside_url = True
        for marker in found:
            hits.counts[marker] = hits.counts.get(marker, 0) + 1
        if found and attribute:
            groups = {group for marker in found for group in MARKER_GROUPS[marker]}
            if groups:
                string_groups[i] = tuple(sorted(groups))
    _require(not count or lowest_string == string_start)
    if plan:
        try:
            descriptors, method_groups = dex_structure.finish(plan, package, hits.structure)
        except dex_structure.InvalidStructure as exc:
            hits.structure.mark_partial(exc.reason)
        else:
            if attribute:
                dex_structure.walk(data, sections, plan, descriptors, method_groups, count,
                                   string_groups, hits.structure, budget.walk)
