"""Bounded, offline gambling-content clues. Retain canonical labels only."""
from dataclasses import dataclass, field
import codecs
import math
import os
import time
import re
import struct
import unicodedata
from contextvars import ContextVar

from shield.apps import gambling

GAME = re.compile(r'\b(?:place (?:a )?bet|bet amount|bet history|stake amount|sports betting|real money betting|colour prediction|color prediction|casino|satta|matka|crash game|rummy cash|cash rummy|teen patti|teenpatti|real money rummy)\b')
MONEY = re.compile(r'\b(?:deposit to play|withdraw winnings|cash out winnings|real money betting|withdrawal amount|minimum deposit)\b')
EXCLUDE = re.compile(r'\b(?:no gambling|gambling prohibited|responsible gambling|gambling addiction|terms and conditions|privacy policy|news article|book review|free chips|virtual coins|demo only)\b')

RUMMY_NAME = re.compile(r'\brummy\b')
EDUCATIONAL_NAME = re.compile(r'\b(?:book|review|rules|tutorial|guide|scorekeeper)\b')
RUMMY_CLUE = 'Rummy-related app name; real-money play is unconfirmed.'

BETTING_CLUE = "Betting or money-game wording"
MONEY_CLUE = "Deposit or winnings-withdrawal wording"
APP_TEXT = frozenset(("Bundled text", "Resource text"))
_DUAL_PHRASE = 'real money betting'
_worker_deadline = ContextVar('apk_worker_deadline', default=math.inf)
# Leave room for report assembly, serialization and the parent to read the reply.
_REPLY_RESERVE_SECONDS = 0.25


def _window(value):
    text = unicodedata.normalize('NFKC', value)
    text = re.sub(r'([a-z])([A-Z])', r'\1 \2', text)
    return re.sub(r'[_\W]+', ' ', text.casefold())


def _phrase_support(text):
    return {(kind if match.group() != _DUAL_PHRASE else 'both', match.group())
            for kind, pattern in (('betting', GAME), ('payment', MONEY)) for match in pattern.finditer(text)}

@dataclass
class Clues:
    hits: set[str] = field(default_factory=set)
    sources: set[str] = field(default_factory=set)
    strong: bool = False
    partial: bool = False
    deadline: float = math.inf
    scanned: int = 0
    eligible: int = 0
    binary: int = 0
    unclassified: int = 0
    reasons: set[str] = field(default_factory=set)
    work: int = 0

    hit_sources: dict[str, set[str]] = field(default_factory=dict)
    resource_status: str = 'absent'   # Lv1b coverage only: 'absent' | 'complete' | 'partial'; never in coverage() or summary()

    def record(self, clue, source):
        self.hits.add(clue)
        self.sources.add(source)
        self.hit_sources.setdefault(clue, set()).add(source)

    def coverage(self):
        status = 'Partial' if self.partial else 'Complete'
        result = f'{status}. Text members scanned: {self.scanned}/{self.eligible}. Binary members skipped: {self.binary}.'
        if self.unclassified:
            result += f' Members awaiting classification: {self.unclassified}.'
        if self.partial:
            result += ' Reason: ' + ', '.join(sorted(self.reasons or {'decode failure'})) + '.'
        return result

    def check_time(self):
        if time.monotonic() >= self.deadline:
            raise TimeoutError()

    def add(self, value, source, *, new_chars=None):
        # Fixed windows prevent unrelated strings from being combined into strong evidence.
        charge = len(value) if new_chars is None else new_chars
        if self.work + charge > 250 * 1024 * 1024:
            self.reasons.add("budget")
            self.partial = True
            if math.isfinite(self.deadline):
                raise OverflowError()
            return
        self.work += charge
        for start in range(0, len(value), 512):
            self.check_time()
            text = unicodedata.normalize('NFKC', value[start:start + 768])
            text = re.sub(r'([a-z])([A-Z])', r'\1 \2', text)
            text = re.sub(r'[_\W]+', ' ', text.casefold())
            if EXCLUDE.search(text):
                continue
            if (source in ('App label', 'Package name') and RUMMY_NAME.search(text)
                    and not EDUCATIONAL_NAME.search(text)):
                self.record(RUMMY_CLUE, source)
            game, money = bool(GAME.search(text)), bool(MONEY.search(text))
            if game:
                self.record(BETTING_CLUE, source)
            if money:
                self.record(MONEY_CLUE, source)
            # DEX strings can belong to SDKs/examples; they cannot establish strong evidence alone.
            if game and money and source in APP_TEXT:
                self.strong = True

    def merge(self, other):
        self.reasons.update(other.reasons)
        self.hits.update(other.hits); self.sources.update(other.sources)
        for clue, sources in other.hit_sources.items():
            self.hit_sources.setdefault(clue, set()).update(sources)
        self.strong |= other.strong; self.partial |= other.partial

    resource_phrases = None

    def support(self, sources, kinds, name_keys):
        """Use timed source hits and exact resource phrases for a resolved label alias."""
        result = set()
        for source in sources:
            if source == 'Resource text' and self.resource_phrases is not None:
                label, independent = self.resource_phrases
                for kind, phrase in label | independent:
                    if kind not in kinds:
                        continue
                    if (kind, phrase) in label:
                        name_cues = gambling.name_cues('', phrase)
                        if RUMMY_NAME.search(phrase):
                            name_cues |= {('same_gambling_name', 'label:rummy')}
                        overlap = name_cues & name_keys
                        result.update(overlap)
                        if overlap and (kind, phrase) not in independent:
                            continue
                    result.add(('gambling_text', f'{source}:{kind}:{phrase}'))
                continue
            observed = '+'.join(kind for kind, clue in (('betting', BETTING_CLUE), ('payment', MONEY_CLUE))
                                if kind in kinds and source in self.hit_sources.get(clue, ()))
            if observed:
                result.add(('gambling_text', f'{source}:{observed}'))
        return frozenset(result)

    def summary(self):
        if BETTING_CLUE in self.hits or RUMMY_CLUE in self.hits:
            return 'Strong gambling clues' if self.strong else 'Possible gambling clues'
        return 'Could not fully assess gambling content' if self.partial else 'No clear gambling clues in supported content'


def resource_text(data, label_id, clues):
    """Read global value strings and resolve a simple default-config label.

    Dense standard type entries only; sparse/compact/offset16 configurations and
    aliases are explicitly partial. No guess from raw strings is used as a label.
    """
    from shield.apps.apk_format import strings, require, u32
    require(len(data) >= 12)
    kind, header, size = struct.unpack_from('<HHI', data)
    require(kind == 2 and header >= 12 and size == len(data))
    pool = None; label = ''; chunks = 0
    def walk(start, end, package=None):
        nonlocal pool, label, chunks
        p = start
        while p < end:
            clues.check_time()
            require(p + 8 <= end)
            k, h, n = struct.unpack_from('<HHI', data, p)
            require(8 <= h <= n and n % 4 == 0 and p + n <= end)
            chunks += 1; require(chunks <= 4096)
            if k == 1 and package is None:
                require(pool is None)
                pool = strings(data[p:p+n], h)
                for value in pool:
                    clues.add(value, 'Resource text')
            elif k == 0x200:
                require(package is None and h >= 284)
                package_id = u32(data, p+8)
                require(0 < package_id <= 255)
                type_offset = u32(data, p+284) if h >= 288 else 0
                walk(p+h, p+n, (package_id, type_offset))
            elif k == 0x201 and package is not None:
                require(h >= 24)
                type_id, flags = data[p+8], data[p+9]
                require(0 < type_id + package[1] <= 255)
                count, entries = struct.unpack_from('<II', data, p+12)
                config_size = u32(data, p+20)
                require(4 <= config_size <= h-20 and count <= 65536)
                require(h <= entries <= n)
                if flags or pool is None:
                    clues.partial = True
                else:
                    require(h + 4*count <= entries)
                    default = not any(data[p+24:p+20+config_size])
                    for i in range(count):
                        offset = u32(data, p+h+4*i)
                        if offset == 0xffffffff:
                            continue
                        at = p+entries+offset
                        require(at + 8 <= p+n)
                        entry_size, entry_flags = struct.unpack_from('<HH', data, at)
                        require(entry_size >= 8 and at+entry_size <= p+n)
                        resource_id = (package[0] << 24) | ((type_id+package[1]) << 16) | i
                        if resource_id != label_id or not default:
                            continue
                        if entry_flags & ~2:
                            clues.partial = True; continue
                        at += entry_size
                        require(at+8 <= p+n and struct.unpack_from('<H', data, at)[0] == 8)
                        if data[at+3] == 3:
                            index = u32(data, at+4); require(index < len(pool))
                            require(not label or label == pool[index])
                            label = pool[index][:255]
                        else:
                            clues.partial = True
            p += n
        require(p == end)
    walk(header, len(data))
    require(pool is not None)
    if label_id and not label:
        clues.partial = True
    return label


BINARY_SUFFIXES = tuple('.' + ext for ext in (
    'png jpg jpeg webp gif bmp ico ogg mp3 wav m4a mp4 webm ttf otf woff woff2 so dex arsc bin dat zip jar apk'
).split())


def scan_seconds():
    try:
        seconds = float(os.environ.get('SHIELD_APK_SCAN_SECONDS', '30'))
    except ValueError:
        return 30
    return seconds if math.isfinite(seconds) and seconds > 0 else 30


class BinaryPrefix(Exception):
    pass


def encoding(raw):
    return 'utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8-sig'


def _scan_archive(data, archive, directory_start, manifest):
    from shield.apps import dex_strings
    from shield.apps.apk_format import MAX_TOTAL
    clues = Clues(deadline=time.monotonic() + scan_seconds())

    class Budget:
        bytes_read = 0

        def charge_bytes(self, amount):
            self.bytes_read += amount
            if self.bytes_read > MAX_TOTAL:
                raise OverflowError()
            clues.check_time()

    budget = Budget()
    resources, web, other = [], [], []
    for info in archive.infolist():
        name = info.filename
        if info.is_dir():
            continue
        if name == 'resources.arsc':
            resources.append(info)
        elif name.startswith(('lib/', 'META-INF/')) or name.lower().endswith(BINARY_SUFFIXES):
            clues.binary += 1
        elif name.lower().endswith(('.html', '.htm', '.js')):
            web.append(info)
        else:
            other.append(info)

    clues.unclassified = len(web) + len(other)
    for info in resources + web + other:
        resource = info.filename == 'resources.arsc'

        def sniff(prefix):
            decoder = codecs.getincrementaldecoder(encoding(prefix))()
            try:
                decoder.decode(prefix, final=len(prefix) == info.file_size)
            except UnicodeError:
                raise BinaryPrefix() from None
            clues.eligible += 1
            clues.unclassified -= 1

        try:
            clues.check_time()
            limit = 16 * 1024 * 1024 if resource else MAX_TOTAL
            if info.file_size > limit:
                raise OverflowError()
            raw = dex_strings.read_member(data, info, directory_start, budget, file_limit=limit,
                                          total_limit=MAX_TOTAL, sniff=None if resource else sniff)
            if resource:
                reference = manifest.application.label
                resolved = resource_text(raw, reference.value if reference.kind == 'resource' else 0, clues)
                if not manifest.label and resolved:
                    manifest.resolved_label = resolved
            else:
                if not raw:
                    sniff(raw)
                decoder = codecs.getincrementaldecoder(encoding(raw))()
                pending = ''
                for start in range(0, len(raw), 65536):
                    end = start + 65536
                    value = pending + decoder.decode(raw[start:end], final=end >= len(raw))
                    # Keep 256 characters of lookahead between adjacent 512-character steps.
                    consumed = len(value) if end >= len(raw) else max(0, (len(value)-256)//512*512)
                    for offset in range(0, consumed, 512):
                        window = value[offset:offset+768]
                        clues.add(window, 'Bundled text', new_chars=min(512, len(window)))
                    pending = value[consumed:]
                clues.scanned += 1
        except BinaryPrefix:
            clues.binary += 1
            clues.unclassified -= 1
        except TimeoutError:
            clues.partial = True
            clues.reasons.add('time limit')
            break
        except (ValueError, struct.error, IndexError, OverflowError) as exc:
            clues.partial = True
            clues.reasons.add('budget' if isinstance(exc, OverflowError) else 'decode failure')
            if budget.bytes_read > MAX_TOTAL:
                break
        finally:
            if resource:
                clues.resource_status = 'partial' if clues.partial else 'complete'
    if manifest.application.label.kind == 'resource' and not getattr(manifest, 'resolved_label', ''):
        clues.partial = True
        if not clues.reasons:
            clues.reasons.add('decode failure')
    clues.merge(manifest.dex.gambling)
    identity = Clues()
    identity.add(manifest.package, 'Package name')
    identity.add(manifest.label or getattr(manifest, 'resolved_label', ''), 'App label')
    clues.merge(identity)
    return clues


class _ResourcePhrases(Clues):
    """Replay the bounded resource table after the timed scan has fixed its results."""

    def __init__(self, label, deadline):
        super().__init__(deadline=deadline)
        self.label = label
        self.label_values = 0
        self.label_phrases = set()
        self.independent = set()

    def add(self, value, source):
        is_label = value[:255] == self.label
        self.label_values += is_label
        phrases = self.label_phrases if is_label else self.independent
        for start in range(0, len(value), 512):
            self.check_time()
            text = _window(value[start:start + 768])
            if not EXCLUDE.search(text):
                phrases.update(_phrase_support(text))


def scan_archive(data, archive, directory_start, manifest):
    clues = _scan_archive(data, archive, directory_start, manifest)
    # Bundled and DEX text cannot be a manifest label alias. Their timed
    # source hits suffice. Replay only the resource table for that provenance.
    if (clues.resource_status == 'complete' and not manifest.label
            and getattr(manifest, 'resolved_label', '') and
            'Resource text' in clues.hit_sources.get(BETTING_CLUE, ())):
        started = time.monotonic()
        deadline = min(started + scan_seconds(), _worker_deadline.get() - _REPLY_RESERVE_SECONDS)
        if started >= deadline:
            return clues

        from shield.apps import dex_strings

        label = manifest.resolved_label
        replay = _ResourcePhrases(label, deadline)

        class ReplayBudget(dex_strings.Budget):
            def charge_bytes(self, amount):
                replay.check_time()
                super().charge_bytes(amount)

        try:
            info = archive.getinfo('resources.arsc')
            raw = dex_strings.read_member(data, info, directory_start, ReplayBudget(),
                                          file_limit=16 * 1024 * 1024)
            replay.check_time()
            resource_text(raw, manifest.application.label.value, replay)
            replay.check_time()
        except (ValueError, struct.error, IndexError, OverflowError, TimeoutError):
            return clues
        label_text = _window(label)
        alias = (replay.label_phrases & _phrase_support(label_text)
                 if replay.label_values == 1 and not EXCLUDE.search(label_text) else set())
        clues.resource_phrases = alias, replay.independent | (replay.label_phrases - alias)
    return clues
