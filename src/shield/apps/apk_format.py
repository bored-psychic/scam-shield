"""Bounded ZIP, Android binary XML and DER readers. No extraction or execution.

Static checks read the manifest, supported DEX and resource tables, bundled
text candidates, certificate metadata and native library directory entries.
v1, v2, v3 and v3.1 signatures are verified in memory by apk_signature (Lv3b);
nothing is extracted, installed or run.
"""
from dataclasses import dataclass, field
import hashlib
import io
import re
import struct
import zipfile
from shield.apps import behaviour_terms, dex_strings
from shield.apps.dex_structure import DexStructure

MAX_BYTES = 100 * 1024 * 1024
MAX_ENTRIES = 10000
MAX_TOTAL = 250 * 1024 * 1024
MAX_MANIFEST = 2 * 1024 * 1024
MAX_SIGNATURE = 1024 * 1024
MAX_SIGNING_BLOCK = 2 * 1024 * 1024
MAX_SIGNING_PAIRS = 64
MAX_SIGNERS_PER_SCHEME = 10
MAX_CERTIFICATES_PER_SIGNER = 10
MAX_NATIVE_LIBRARIES = 1024
MAX_COMPONENTS = 1024
MAX_FILTERS = 2048
MAX_FILTER_ITEMS = 8192  # actions and categories combined, including duplicates
MAX_DER_NODES = 8192
MAX_DER_WORK = 16 * 1024 * 1024  # cumulative bytes visited across all containers
MAX_SUBJECT_ATTRIBUTES = 64
MAX_CN_BYTES = 1024
ANDROID = 'http://schemas.android.com/apk/res/android'
SIGNING_BLOCK_MAGIC = b'APK Sig Block 42'
SIGNING_SCHEMES = {0x7109871a: 'v2', 0xf05368c0: 'v3', 0x1b93ad61: 'v3.1'}


class Unreadable(ValueError):
    def __init__(self):
        super().__init__('Could not read this file.')


class DexFailure(Unreadable):
    """A selected DEX could not be fully inspected."""

    def __init__(self, structure=None):
        super().__init__()
        self.structure = structure or DexStructure()
        self.structure.mark_partial('malformed')


class ArchiveBudgetExceeded(Unreadable):
    pass


def require(condition):
    if not condition:
        raise Unreadable()


def u16(b, p):
    return struct.unpack_from('<H', b, p)[0]


def u32(b, p):
    return struct.unpack_from('<I', b, p)[0]


@dataclass(frozen=True)
class Value:
    """Typed manifest value; missing and unresolved are never false/zero/blank."""
    kind: str = 'absent'
    value: str | int | None = None

    def text(self):
        return str(self.value) if self.kind in ('string', 'integer', 'boolean') else ''

    def boolean(self, default=None):
        if self.kind == 'absent':
            return default
        if self.kind == 'boolean':
            return bool(self.value)
        if self.kind == 'string' and self.value in ('true', 'false'):
            return self.value == 'true'
        return None

    def integer(self):
        if self.kind == 'integer':
            return self.value
        if self.kind == 'string' and re.fullmatch(r'-?[0-9]{1,10}', self.value):
            value = int(self.value)
            return value if -(2**31) <= value < 2**31 else None
        return None


ABSENT = Value()


@dataclass
class IntentFilter:
    priority: Value = ABSENT
    actions: set[str] = field(default_factory=set)
    categories: set[str] = field(default_factory=set)
    unresolved: bool = False


@dataclass
class Component:
    kind: str
    name: Value = ABSENT
    enabled: Value = ABSENT
    exported: Value = ABSENT
    permission: Value = ABSENT
    target: Value = ABSENT
    icon: Value = ABSENT
    read_permission: Value = ABSENT
    write_permission: Value = ABSENT
    filters: list[IntentFilter] = field(default_factory=list)


@dataclass
class Application:
    enabled: Value = ABSENT
    permission: Value = ABSENT
    icon: Value = ABSENT
    label: Value = ABSENT
    debuggable: Value = ABSENT
    test_only: Value = ABSENT
    cleartext: Value = ABSENT
    allow_backup: Value = ABSENT


@dataclass
class NativeLibraries:
    by_abi: dict[str, list[tuple[str, int]]] = field(default_factory=dict)
    files: int = 0
    total_bytes: int = 0
    partial: bool = False

    def add(self, abi, name, size):
        if self.files == MAX_NATIVE_LIBRARIES:
            self.partial = True
            return
        self.by_abi.setdefault(abi, []).append((name, size))
        self.files += 1
        self.total_bytes += size

    @property
    def distinct_names(self):
        return len({name for entries in self.by_abi.values() for name, _ in entries})


@dataclass
class Manifest:
    package: str
    version: str = ''
    min_sdk: str = ''
    target_sdk: str = ''
    label: str = ''
    permissions: set[str] = field(default_factory=set)
    capabilities: set[str] = field(default_factory=set)
    application: Application = field(default_factory=Application)
    components: list[Component] = field(default_factory=list)
    min_sdk_value: Value = ABSENT
    target_sdk_value: Value = ABSENT
    debug_signer: bool = False
    dex: dex_strings.StringHits = field(default_factory=dex_strings.StringHits)
    packer_library: bool = False
    opaque_bytes: int = 0
    dex_bytes: int = 0
    resolved_label: str = ''
    gambling_content: object = None
    signer_schemes: dict[str, set[str]] = field(default_factory=dict)
    certificate_reason: str | None = None
    signing_block_debug: bool = False
    native_libraries: NativeLibraries = field(default_factory=NativeLibraries)
    signature: object = None   # Lv3b: an apk_signature.SignatureResult


def strings(chunk, header):
    require(header == 28 and len(chunk) >= 28)
    count, styles, flags, start, style_start = struct.unpack_from('<5I', chunk, 8)
    require(count <= 32768 and styles <= count and flags & ~0x101 == 0)
    require(header + 4 * (count + styles) <= start <= len(chunk))
    end = style_start or len(chunk)
    require(start <= end <= len(chunk))
    pool = chunk[start:end]
    utf8 = bool(flags & 0x100)
    result = []
    total = 0
    def length(p):
        if utf8:
            require(p < len(pool))
            n = pool[p]; p += 1
            if n & 0x80:
                require(p < len(pool)); n = ((n & 0x7f) << 8) | pool[p]; p += 1
        else:
            require(p + 2 <= len(pool)); n = u16(pool, p); p += 2
            if n & 0x8000:
                require(p + 2 <= len(pool)); n = ((n & 0x7fff) << 16) | u16(pool, p); p += 2
        return n, p
    for i in range(count):
        p = u32(chunk, header + 4*i)
        chars, p = length(p)
        size, p = length(p) if utf8 else (chars * 2, p)
        unit = 1 if utf8 else 2
        require(chars <= 8192 and size <= 32768 and p + size + unit <= len(pool))
        require(pool[p+size:p+size+unit] == b'\0' * unit)
        value = pool[p:p+size].decode('utf-8' if utf8 else 'utf-16le', errors='strict')
        require(len(value.encode('utf-16le')) // 2 == chars and '\0' not in value)
        total += len(value)
        require(total <= MAX_MANIFEST)
        result.append(value)
    return result


def parse_manifest(data):
    require(len(data) >= 8 and len(data) <= MAX_MANIFEST)
    require(u16(data, 0) == 3 and u16(data, 2) == 8 and u32(data, 4) == len(data))
    pool = None; stack = []; root = None; finished = False; nodes = 0
    singletons = set()
    component = None; intent = None; filters = 0; filter_items = 0
    def string(index):
        require(pool is not None and index < len(pool))
        return pool[index]
    p = 8
    while p < len(data):
        require(p + 8 <= len(data))
        kind, header, size = struct.unpack_from('<HHI', data, p)
        require(8 <= header <= size and size % 4 == 0 and p + size <= len(data))
        chunk = data[p:p+size]; p += size; nodes += 1
        require(nodes <= 32768)
        if kind == 1:
            require(pool is None and root is None); pool = strings(chunk, header)
        elif kind == 0x180:  # resource IDs; string names are used below
            require(pool is not None and root is None and header == 8)
        elif kind in (0x100, 0x101):
            require(header == 16 and size == 24)
            string(u32(chunk, 16)); string(u32(chunk, 20))
        elif kind == 0x102:
            require(not finished and pool is not None and header == 16 and size >= 36)
            ns, name = u32(chunk, 16), string(u32(chunk, 20))
            require(ns == 0xffffffff)  # Android manifest elements are unqualified
            offset, stride, count = struct.unpack_from('<HHH', chunk, 24)
            require(offset >= 20 and stride == 20 and count <= 256 and 16 + offset + stride*count <= size)
            attrs = {}
            for i in range(count):
                a = 16 + offset + i*stride
                ans, aname, raw = struct.unpack_from('<III', chunk, a)
                key = ('' if ans == 0xffffffff else string(ans), string(aname))
                require(key not in attrs and u16(chunk, a+12) == 8 and chunk[a+14] == 0)
                typ, value = chunk[a+15], u32(chunk, a+16)
                if typ == 3:
                    value = string(value)
                    require(raw == 0xffffffff or string(raw) == value)
                elif typ in (16, 17, 18):
                    value = Value('boolean' if typ == 18 else 'integer',
                                  value if typ == 18 or value < 2**31 else value - 2**32)
                elif typ in (0, 1, 2, 7, 8):
                    value = Value('null' if typ == 0 else 'resource', value)
                else:
                    raise Unreadable()
                attrs[key] = Value('string', value) if typ == 3 else value
            def attr(key):
                return attrs.get((ANDROID, key), ABSENT)
            if stack == ['manifest'] and name in ('application', 'uses-sdk'):
                require(name not in singletons)
                singletons.add(name)
            if not stack:
                require(root is None and name == 'manifest')
                package = attrs.get(('', 'package'), ABSENT).text()
                require(len(package) <= 255 and re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+', package))
                root = Manifest(package, attr('versionName').text() or attr('versionCode').text())
            elif name == 'uses-sdk' and stack == ['manifest']:
                root.min_sdk_value = attr('minSdkVersion')
                root.target_sdk_value = attr('targetSdkVersion')
                root.min_sdk = root.min_sdk_value.text()
                root.target_sdk = root.target_sdk_value.text()
            elif name == 'application' and stack == ['manifest']:
                root.application = Application(attr('enabled'), attr('permission'), attr('icon'), attr('label'),
                                               attr('debuggable'), attr('testOnly'), attr('usesCleartextTraffic'), attr('allowBackup'))
                root.label = attr('label').text() if attr('label').kind == 'string' else ''
            elif name in ('uses-permission', 'uses-permission-sdk-23', 'uses-permission-sdk-m') and stack == ['manifest']:
                permission = attr('name').text()
                require(0 < len(permission) <= 255)
                root.permissions.add(permission)
            elif name in ('activity', 'activity-alias', 'service', 'receiver', 'provider') and stack == ['manifest', 'application']:
                require(len(root.components) < MAX_COMPONENTS)
                component = Component(name, attr('name'), attr('enabled'), attr('exported'), attr('permission'),
                                      attr('targetActivity'), attr('icon'), attr('readPermission'), attr('writePermission'))
                root.components.append(component)
                permission = component.permission.text()
                # Preserve the older declaration signals as well as typed structure.
                if name in ('service', 'receiver') and permission in ('android.permission.BIND_ACCESSIBILITY_SERVICE', 'android.permission.BIND_DEVICE_ADMIN'):
                    root.capabilities.add(permission)
            elif name == 'intent-filter' and len(stack) == 3 and component is not None:
                filters += 1; require(filters <= MAX_FILTERS)
                intent = IntentFilter(attr('priority'))
                component.filters.append(intent)
            elif name in ('action', 'category') and len(stack) == 4 and stack[-1] == 'intent-filter' and intent is not None:
                filter_items += 1; require(filter_items <= MAX_FILTER_ITEMS)
                value = attr('name')
                if value.kind == 'string':
                    (intent.actions if name == 'action' else intent.categories).add(value.value)
                else:
                    intent.unresolved = True
            stack.append(name); require(len(stack) <= 64)
        elif kind == 0x103:
            require(header == 16 and size == 24 and stack and u32(chunk, 16) == 0xffffffff)
            closing = stack.pop()
            require(closing == string(u32(chunk, 20)))
            if closing == 'intent-filter' and len(stack) == 3:
                intent = None
            if len(stack) == 2:
                component = None
            if not stack:
                finished = True
        else:
            raise Unreadable()
    require(root is not None and finished and not stack)
    return root


@dataclass
class DerBudget:
    nodes: int = 0
    work: int = 0


class DerLimit(Unreadable):
    pass


def _der(data, budget):
    """One level of strict definite-length DER; callers have fixed depth."""
    budget.work += len(data)
    if budget.work > MAX_DER_WORK:
        raise DerLimit()
    out = []; p = 0
    while p < len(data):
        budget.nodes += 1
        if budget.nodes > MAX_DER_NODES:
            raise DerLimit()
        start = p; require(p+2 <= len(data)); tag, size = data[p:p+2]; p += 2
        require(tag & 31 != 31)
        if size & 128:
            n = size & 127
            require(1 <= n <= 4 and p+n <= len(data) and data[p] != 0)
            size = int.from_bytes(data[p:p+n], 'big'); p += n; require(size >= 128)
        require(p+size <= len(data))
        out.append((tag, data[p:p+size], data[start:p+size])); p += size
        require(len(out) <= 256)
    return out


def _sequence(data, budget):
    rows = _der(data, budget); require(len(rows) == 1 and rows[0][0] == 0x30)
    return _der(rows[0][1], budget)


def _debug_subject(subject, budget):
    """Return an exact supported subject CN match, never issuer or arbitrary bytes."""
    try:
        rdns = _der(subject, budget)
        count = 0; common_names = []
        for rdn in rdns:
            require(rdn[0] == 0x31)
            attributes = _der(rdn[1], budget)
            require(attributes)
            for attribute in attributes:
                count += 1
                if count > MAX_SUBJECT_ATTRIBUTES:
                    raise DerLimit()
                require(attribute[0] == 0x30)
                pair = _der(attribute[1], budget)
                require(len(pair) == 2 and pair[0][0] == 6)
                if pair[0][1] != b'\x55\x04\x03':
                    continue
                tag, raw, _ = pair[1]
                if len(raw) > MAX_CN_BYTES:
                    raise DerLimit()
                encoding = {12: 'utf-8', 19: 'ascii', 22: 'ascii', 30: 'utf-16be', 28: 'utf-32be'}.get(tag)
                require(encoding is not None)
                value = raw.decode(encoding, errors='strict')
                require('\0' not in value and not any(ord(c) < 32 for c in value))
                common_names.append(value)
        return common_names == ['Android Debug']
    except DerLimit:
        raise
    except (ValueError, IndexError):
        return False


def _certificate_tbs(cert, budget):
    fields = _sequence(cert, budget)
    require([tag for tag, _, _ in fields] == [0x30, 0x30, 3])
    tbs = _der(fields[0][1], budget)
    require(tbs)
    offset = int(tbs[0][0] == 0xa0)
    require(len(tbs) >= offset + 6 and tbs[offset][0] == 2
            and tbs[offset + 2][0] == 0x30 and tbs[offset + 4][0] == 0x30)
    return tbs[offset:]


def signer_metadata(block, budget):
    """Issuer+serial matching identifies certificates, without signature verification."""
    try:
        outer = _sequence(block, budget)
        require(len(outer) == 2 and outer[0][:2] == (6, bytes.fromhex('2a864886f70d010702')) and outer[1][0] == 0xa0)
        signed = _sequence(outer[1][1], budget)
        require(len(signed) in (5, 6) and [x[0] for x in signed[:4]] == [2, 0x31, 0x30, 0xa0] and signed[-1][0] == 0x31)
        certs = _der(signed[3][1], budget); signers = _der(signed[-1][1], budget)
        require(1 <= len(certs) <= 16 and 1 <= len(signers) <= 8)
        indexed = {}
        for cert in certs:
            require(cert[0] == 0x30)
            tbs = _certificate_tbs(cert[2], budget)
            key = (tbs[2][2], tbs[0][1]); require(key not in indexed)
            indexed[key] = (hashlib.sha256(cert[2]).hexdigest(), tbs[4][1])
        result = set(); subjects = []
        for signer in signers:
            require(signer[0] == 0x30)
            fields = _sequence(signer[2], budget); require(len(fields) >= 5 and fields[0][0] == 2 and fields[1][0] == 0x30)
            identity = _der(fields[1][1], budget); require(len(identity) == 2 and identity[0][0] == 0x30 and identity[1][0] == 2)
            digest, subject = indexed[(identity[0][2], identity[1][1])]
            result.add(digest); subjects.append(subject)
        debug = False
        for subject in subjects:
            debug |= _debug_subject(subject, budget)
        return sorted(result), debug
    except DerLimit:
        raise
    except (ValueError, IndexError, KeyError, struct.error):
        return [], False


def fingerprints(block):
    """Compatibility helper: certificate fingerprints only, under the same budgets."""
    return signer_metadata(block, DerBudget())[0]


class SigningBlockLimit(Unreadable):
    pass


class _SigningFields:
    """A cursor bounded by the current length-prefixed field."""

    def __init__(self, data):
        self.data = data
        self.offset = 0

    def __bool__(self):
        return self.offset < len(self.data)

    def take(self, size):
        start = self.offset
        require(0 <= size <= len(self.data) - start)
        self.offset += size
        return self.data[start:self.offset]

    def prefixed(self, width=4):
        return self.take(int.from_bytes(self.take(width), 'little'))


def _signing_items(data, limit, width=4):
    fields = _SigningFields(data)
    for _ in range(limit):
        if not fields:
            return
        yield fields.prefixed(width)
    if fields:
        raise SigningBlockLimit()


def _signing_records(data, *, has_value_length):
    """Check algorithm and attribute record boundaries; values remain opaque."""
    fields = _SigningFields(data)
    while fields:
        record = _SigningFields(fields.prefixed())
        record.take(4)  # algorithm or attribute ID
        if has_value_length:
            record.prefixed()
            require(not record)


def _signing_certificates(pair, scheme, budget):
    pair = _SigningFields(pair)
    signers = pair.prefixed()
    require(signers and not pair)
    for data in _signing_items(signers, MAX_SIGNERS_PER_SCHEME):
        signer = _SigningFields(data)
        signed = _SigningFields(signer.prefixed())
        digests = signed.prefixed()
        certificates = signed.prefixed()
        require(certificates)
        if scheme != 'v2':
            signed.take(8)  # min/max SDK in signed data
            signer.take(8)  # min/max SDK outside signed data
        attributes = signed.prefixed()
        if scheme == 'v2' and signed:
            # Android's v2 signer can append one empty length-prefixed field.
            require(not signed.prefixed())
        require(not signed)
        signatures = signer.prefixed()
        signer.prefixed()  # public key
        require(not signer)
        _signing_records(digests, has_value_length=True)
        _signing_records(signatures, has_value_length=True)
        _signing_records(attributes, has_value_length=False)
        for cert in _signing_items(certificates, MAX_CERTIFICATES_PER_SIGNER):
            der = bytes(cert)
            tbs = _certificate_tbs(der, budget)
            yield hashlib.sha256(der).hexdigest(), _debug_subject(tbs[4][1], budget)


def signing_block_range(data, cd_start):
    """Locate the APK Signing Block from the ZIP reader's directory offset, without reading its pairs.

    Returns (start, footer, reason): the block's first size word and its footer offset with reason None for a block
    whose footer, magic and two size words are consistent; (None, None, None) for an ordinary ZIP with no footer; and
    (None, None, 'malformed' | 'budget') for a damaged or oversized footer. Shared by Lv3d metadata and Lv3b verification.
    """
    if cd_start < 24:
        return None, None, None
    footer = cd_start - 24
    size = int.from_bytes(data[footer:footer + 8], 'little')
    start = cd_start - size - 8
    in_file = size >= 24 and start >= 4
    if data[footer + 8:cd_start] != SIGNING_BLOCK_MAGIC:
        # An ordinary ZIP has no footer. Two matching size words identify a
        # candidate with damaged magic without searching through ZIP members.
        reason = 'malformed' if in_file and data[start:start + 8] == data[footer:footer + 8] else None
        return None, None, reason
    if not in_file:
        return None, None, 'malformed'
    if size + 8 > MAX_SIGNING_BLOCK:
        return None, None, 'budget'
    if data[start:start + 8] != data[footer:footer + 8]:
        return None, None, 'malformed'
    return start, footer, None


def _signing_block_metadata(data, cd_start, budget):
    """Return metadata atomically for the block, using the ZIP reader's directory offset."""
    start, footer, reason = signing_block_range(data, cd_start)
    if start is None:
        return {}, False, reason
    try:
        found = {}
        debug = False
        seen = set()
        pairs = memoryview(data)[start + 8:footer]
        for pair in _signing_items(pairs, MAX_SIGNING_PAIRS, width=8):
            require(len(pair) >= 4)
            scheme = SIGNING_SCHEMES.get(u32(pair, 0))
            if scheme is None:
                continue
            require(scheme not in seen)
            seen.add(scheme)
            for digest, is_debug in _signing_certificates(pair[4:], scheme, budget):
                found.setdefault(digest, set()).add(scheme)
                debug |= is_debug
        return found, debug, None
    except (SigningBlockLimit, DerLimit):
        return {}, False, 'budget'
    except Unreadable:
        return {}, False, 'malformed'


def open_archive(data, *, allow_empty=False):
    local_header = data.startswith(b'PK\x03\x04')
    empty_header = allow_empty and data.startswith(b'PK\x05\x06')
    require(0 < len(data) <= MAX_BYTES and (local_header or empty_header))
    # Bound the central directory BEFORE ZipFile allocates one ZipInfo per entry.
    e = data.rfind(b'PK\x05\x06', max(0, len(data)-65557))
    require(e >= 0 and e+22 <= len(data) and e+22+u16(data, e+20) == len(data))
    disk, cd_disk, on_disk, count, cd_size, cd_start = struct.unpack_from('<4H2I', data, e+4)
    require(disk == cd_disk == 0 and count == on_disk <= MAX_ENTRIES)
    require((local_header and count > 0) or (empty_header and count == cd_start == 0))
    require(cd_size <= 4*1024*1024 and cd_start+cd_size == e)
    p = cd_start
    for _ in range(count):
        require(p+46 <= e and data[p:p+4] == b'PK\x01\x02')
        p += 46 + sum(struct.unpack_from('<3H', data, p+28))
        require(p <= e)
    require(p == e)
    return zipfile.ZipFile(io.BytesIO(data)), cd_start


def check_entry(info, names, total):
    require(info.filename not in names and '\x00' not in info.orig_filename)
    names.add(info.filename)
    total += info.file_size
    if total > MAX_TOTAL or info.file_size > max(1024*1024, info.compress_size * 200):
        raise ArchiveBudgetExceeded()
    require(info.compress_type in (0, 8) and not info.flag_bits & 1)
    return total


def read_apk(data):
    archive, cd_start = open_archive(data)
    with archive:
        return read_open_apk(data, archive, cd_start)


def read_open_apk(data, archive, cd_start):
    entries = archive.infolist(); names = set(); total = 0; signatures = []; dex_files = []
    packer_library = False; opaque_bytes = 0; native_libraries = NativeLibraries()
    for info in entries:
        total = check_entry(info, names, total)
        directory, _, basename = info.filename.rpartition('/')
        packer_library |= basename in behaviour_terms.PACKER_LIBRARIES
        if directory.startswith('lib/') and basename.endswith('.so') and len(basename) > 3:
            abi = directory[4:]
            if abi and '/' not in abi:
                native_libraries.add(abi, basename, info.file_size)
        if not info.is_dir() and info.filename.lower().endswith(('.dat', '.bin')):
            opaque_bytes += info.file_size
        if re.fullmatch(r'META-INF/[^/]+\.(RSA|DSA|EC)', info.filename, re.I):
            require(info.file_size <= MAX_SIGNATURE); signatures.append(info)
        if dex_strings.member_name(info.filename):
            if info.file_size > dex_strings.MAX_FILE_BYTES:
                raise DexFailure()
            dex_files.append(info)
    require('AndroidManifest.xml' in names and len(signatures) <= 8)
    if len(dex_files) > dex_strings.MAX_FILES or sum(info.file_size for info in dex_files) > dex_strings.MAX_TOTAL_BYTES:
        raise DexFailure()
    def bounded(info, cap):
        require(info.file_size <= cap)
        with archive.open(info) as stream:
            value = stream.read(cap+1)
        require(len(value) == info.file_size and len(value) <= cap)
        return value
    manifest = parse_manifest(bounded(archive.getinfo('AndroidManifest.xml'), MAX_MANIFEST))
    manifest.packer_library = packer_library
    manifest.native_libraries = native_libraries
    manifest.opaque_bytes = opaque_bytes
    manifest.dex_bytes = sum(info.file_size for info in dex_files)
    found = set(); unreadable = False; debug = False; budget = DerBudget()
    for info in signatures:
        current, current_debug = signer_metadata(bounded(info, MAX_SIGNATURE), budget)
        debug |= current_debug
        unreadable |= not current
        found.update(current)
    schemes, block_debug, reason = _signing_block_metadata(data, cd_start, budget)
    if not unreadable:
        for digest in found:
            schemes.setdefault(digest, set()).add('v1')
    manifest.signer_schemes = schemes
    manifest.certificate_reason = reason or ('malformed' if unreadable and schemes else None)
    manifest.signing_block_debug = block_debug
    manifest.debug_signer = (debug and not unreadable) or block_debug
    from shield.apps.apk_signature import verify
    manifest.signature = verify(data, archive, cd_start)
    dex_budget = dex_strings.Budget()
    try:
        for info in dex_files:
            value = dex_strings.read_member(data, info, cd_start, dex_budget)
            dex_strings.scan(value, dex_budget, manifest.dex, manifest.package)
            del value
    except (dex_strings.DexUnreadable, UnicodeError, ValueError, struct.error):
        raise DexFailure(manifest.dex.structure) from None
    from shield.apps.gambling_content import scan_archive
    manifest.gambling_content = scan_archive(data, archive, cd_start, manifest)
    return manifest, sorted(schemes)
