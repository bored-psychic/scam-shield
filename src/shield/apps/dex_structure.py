"""Bounded descriptor metadata and static instruction reference attribution."""
from collections import Counter
from dataclasses import dataclass, field
from functools import cache
import json
import math
import os
from pathlib import Path
import re
import struct
from time import monotonic

from shield.apps import dex_opcodes
from shield.apps.framework_apis import API_GROUP

# Array dimensions and individual input strings are bounded by the format and reader.
_DESCRIPTOR = re.compile(r'\[{0,255}(?:[ZBSCIJFD]|L[^.;/\[\x00]+(?:/[^.;/\[\x00]+)*;)')
MAX_IDS = 65_536
MAX_RESOLVED = 262_144  # distinct needed string indices across selected files
MAX_LISTS = 65_536
MAX_LIST_TYPES = 262_144  # total type_list elements per DEX
MAX_CODE_CLASSES = 65_536
MAX_ENCODED_METHODS = 262_144
MAX_WALK_UNITS = 64 * 1024 * 1024
MAX_METHOD_UNITS = 1024 * 1024
MAX_REFERENCE_SITES = 65_536
DEFAULT_WALK_SECONDS = 15
SDK_NAMESPACES = Path(__file__).with_name('sdk_namespaces.json')


class InvalidStructure(ValueError):
    def __init__(self, reason='malformed'):
        self.reason = reason
        super().__init__(reason)


class WalkStopped(Exception):
    """The shared instruction walk budget or deadline was reached."""


def require(condition, reason='malformed'):
    if not condition:
        raise InvalidStructure(reason)


def read_uleb(data, offset, end, charge=None):
    value = 0
    for i in range(5):
        require(offset < end)
        byte = data[offset]
        offset += 1
        if charge is not None:
            charge(1)
        require(i < 4 or byte < 16)
        value |= (byte & 127) << (7 * i)
        if byte < 128:
            return value, offset
    raise InvalidStructure()


@cache
def _sdk_prefixes():
    rows = json.loads(SDK_NAMESPACES.read_text(encoding='utf-8'))
    return tuple((row['prefix'], row['library']) for row in
                 sorted(rows, key=lambda row: len(row['prefix']), reverse=True))


def library_of(descriptor):
    """Use the longest listed package boundary."""
    return next((library for prefix, library in _sdk_prefixes() if descriptor.startswith(prefix)), None)


def walk_seconds():
    try:
        seconds = float(os.environ.get('SHIELD_APK_DEX_WALK_SECONDS', DEFAULT_WALK_SECONDS))
    except ValueError:
        return DEFAULT_WALK_SECONDS
    return seconds if math.isfinite(seconds) and seconds > 0 else DEFAULT_WALK_SECONDS


@dataclass
class WalkBudget:
    deadline: float | None = None
    units: int = 0
    sites: int = 0
    stopped: bool = False

    def check_time(self):
        if self.deadline is None:
            self.deadline = monotonic() + walk_seconds()
        if monotonic() >= self.deadline:
            raise WalkStopped('deadline')

    def charge_units(self, size):
        if size > MAX_METHOD_UNITS or self.units + size > MAX_WALK_UNITS:
            raise WalkStopped('budget')
        self.units += size

    def keep(self, groups, library, summary):
        for group in groups:
            if self.sites >= MAX_REFERENCE_SITES:
                raise WalkStopped('budget')
            self.sites += 1
            if library is None:
                summary.app_sites[group] += 1
            else:
                summary.sdk_sites[group] += 1
                summary.libraries.setdefault(group, set()).add(library)


@dataclass
class DexStructure:
    files: int = 0
    partial: bool = False
    classes: int = 0
    namespaces: Counter = field(default_factory=Counter)
    inside: int = 0
    outside: int = 0
    methods: int = 0
    # Rows retain a prototype (return descriptor, shared parameter descriptor tuple).
    references: dict = field(default_factory=dict)
    group_counts: Counter = field(default_factory=Counter)
    reason: str | None = None
    app_sites: Counter = field(default_factory=Counter)
    sdk_sites: Counter = field(default_factory=Counter)
    libraries: dict[str, set[str]] = field(default_factory=dict)
    custom_invokes: int = 0

    @property
    def status(self):
        return 'partial' if self.partial else 'complete' if self.files else 'not_assessed'

    def mark_partial(self, reason):
        self.partial = True
        if self.reason is None or reason in ('budget', 'deadline'):
            self.reason = reason

    def scope(self, group):
        if self.partial:
            return 'unknown'
        if self.app_sites[group]:
            return 'app_code'
        return 'sdk_code' if self.sdk_sites[group] else 'unreferenced'


@dataclass
class Tables:
    types: list
    protos: list
    methods: list
    classes: list
    lists: dict
    strings: dict


def prepare(data, sections, string_count, budget):
    """Called only after scan validates header ranges, map ordering and non-overlap."""
    def table(kind, header_offset, fmt):
        size, offset = struct.unpack_from('<II', data, header_offset)
        require(size <= MAX_IDS, 'budget')
        require(size == 0 or kind in sections)
        end = offset + size * struct.calcsize(fmt)
        require(end <= len(data))
        return list(struct.iter_unpack(fmt, memoryview(data)[offset:end]))

    types = [idx for idx, in table(2, 64, '<I')]
    protos = table(3, 72, '<III')
    methods = table(5, 88, '<HHI')
    classes = table(6, 96, '<I20xI4x')
    needed = set(types)
    lists = {0: ()}
    if 0x1001 in sections:
        count, pos, end = sections[0x1001]
        require(count <= MAX_LISTS, 'budget')
        require(pos % 4 == 0)
        elements = 0
        for _ in range(count):
            pos = (pos + 3) & ~3
            require(pos + 4 <= end)
            size, = struct.unpack_from('<I', data, pos)
            elements += size
            stop = pos + 4 + 2 * size
            require(elements <= MAX_LIST_TYPES, 'budget')
            require(stop <= end)
            indices = tuple(idx for idx, in struct.iter_unpack('<H', memoryview(data)[pos+4:stop]))
            require(all(idx < len(types) for idx in indices))
            lists[pos] = indices
            pos = stop
    for shorty, result, params in protos:
        require(shorty < string_count and result < len(types) and params in lists)
    for owner, proto, name in methods:
        require(owner < len(types) and proto < len(protos))
        needed.add(name)
    require(all(idx < len(types) for idx, _ in classes)
            and len({idx for idx, _ in classes}) == len(classes))
    require(all(idx < string_count for idx in needed))
    budget.resolved += len(needed)
    require(budget.resolved <= MAX_RESOLVED, 'budget')
    return Tables(types, protos, methods, classes, lists, dict.fromkeys(needed))


def finish(tables, package, summary):
    require(all(value is not None for value in tables.strings.values()))
    descriptors = [tables.strings[idx] for idx in tables.types]
    require(all(d == 'V' or _DESCRIPTOR.fullmatch(d) for d in descriptors))
    namespaces = Counter()
    for idx, _ in tables.classes:
        value = descriptors[idx]
        require(value.startswith('L'))
        parts = value[1:-1].rsplit('/', 1)
        namespace = '.'.join(parts[0].split('/', 2)[:2]) if len(parts) == 2 else ''
        namespaces[namespace] += 1
    contacts = any(d == 'Landroid/provider/ContactsContract;' or d.startswith('Landroid/provider/ContactsContract$')
                   for d in descriptors)
    parameters = {}
    method_groups = {}
    for index, (owner, proto, name) in enumerate(tables.methods):
        pair = descriptors[owner], tables.strings[name]
        group = API_GROUP.get(pair)
        if group is None or (group == 'dex_contacts_network' and not contacts):
            continue
        _, result, offset = tables.protos[proto]
        if offset not in parameters:
            parameters[offset] = tuple(descriptors[idx] for idx in tables.lists[offset])
        summary.references.setdefault(pair, []).append((descriptors[result], parameters[offset]))
        summary.group_counts[group] += 1
        method_groups[index] = (group,)
    inside = namespaces['.'.join(package.split('.', 2)[:2])]
    summary.namespaces.update(namespaces)
    summary.inside += inside
    summary.outside += len(tables.classes) - inside
    summary.classes += len(tables.classes)
    summary.methods += len(tables.methods)
    summary.files += 1
    return descriptors, method_groups


def _payload_width(data, pos, end, identifier):
    require(pos % 4 == 0 and pos + 4 <= end)
    size, = struct.unpack_from('<H', data, pos + 2)
    if identifier == 0x0100:
        return 4 + 2 * size
    if identifier == 0x0200:
        return 2 + 4 * size
    require(pos + 8 <= end and size in (1, 2, 4, 8))
    elements, = struct.unpack_from('<I', data, pos + 4)
    return 4 + (size * elements + 1) // 2


def _walk_code(data, offset, sections, totals, groups, library, summary, budget):
    _, start, end = sections.get(0x2001, (0, 0, 0))
    require(start <= offset and offset % 4 == 0 and offset + 16 <= end)
    size, = struct.unpack_from('<I', data, offset + 12)
    pos = offset + 16
    code_end = pos + 2 * size
    require(code_end <= end)
    budget.charge_units(size)
    method_count, string_count, call_site_count = totals
    method_groups, string_groups = groups
    version = data[4:7]
    while pos < code_end:
        unit, = struct.unpack_from('<H', data, pos)
        opcode = unit & 0xff
        if unit in (0x0100, 0x0200, 0x0300):
            width = _payload_width(data, pos, code_end, unit)
        else:
            width = dex_opcodes.WIDTHS[opcode]
            if (width == dex_opcodes.INVALID or (opcode == 0 and unit != 0)
                    or version < dex_opcodes.MIN_VERSION.get(opcode, b'035')):
                raise InvalidStructure('unsupported_opcode')
        require(pos + 2 * width <= code_end)
        if opcode in dex_opcodes.METHOD_OPS:
            index, = struct.unpack_from('<H', data, pos + 2)
            require(index < method_count)
            budget.keep(method_groups.get(index, ()), library, summary)
        elif opcode in dex_opcodes.STRING_OPS:
            index, = struct.unpack_from('<H' if opcode == 0x1a else '<I', data, pos + 2)
            require(index < string_count)
            budget.keep(string_groups.get(index, ()), library, summary)
        elif opcode in dex_opcodes.CUSTOM_OPS:
            index, = struct.unpack_from('<H', data, pos + 2)
            require(index < call_site_count)
            summary.custom_invokes += 1
        pos += 2 * width


def walk(data, sections, tables, descriptors, method_groups, string_count, string_groups, summary, budget):
    """Walk each class independently and keep aggregate reference sites across members."""
    if budget.stopped:
        return
    totals = len(tables.methods), string_count, sections.get(7, (0,))[0]
    groups = method_groups, string_groups
    _, class_start, class_end = sections.get(0x2000, (0, 0, 0))
    field_limit, = struct.unpack_from('<I', data, 80)
    classes = fields = methods = 0
    try:
        for owner, offset in tables.classes:
            if offset == 0:
                continue
            budget.check_time()
            classes += 1
            if classes > MAX_CODE_CLASSES:
                raise WalkStopped('budget')
            try:
                require(class_start <= offset < class_end)
                static, offset = read_uleb(data, offset, class_end)
                instance, offset = read_uleb(data, offset, class_end)
                direct, offset = read_uleb(data, offset, class_end)
                virtual, offset = read_uleb(data, offset, class_end)
                methods += direct + virtual
                if methods > MAX_ENCODED_METHODS:
                    raise WalkStopped('budget')
                # A field definition occupies at least two bytes and has one
                # field_id. Charge the declared counts once, including on error.
                fields += static + instance
                require(fields <= field_limit and 2 * (static + instance) <= class_end - offset)
                for n in range(2 * (static + instance)):
                    if n % 1024 == 0:
                        budget.check_time()
                    _, offset = read_uleb(data, offset, class_end)
                library = library_of(descriptors[owner])
                for size in (direct, virtual):
                    index = 0
                    for number in range(size):
                        budget.check_time()
                        delta, offset = read_uleb(data, offset, class_end)
                        _, offset = read_uleb(data, offset, class_end)
                        code_off, offset = read_uleb(data, offset, class_end)
                        index += delta
                        if ((number and not delta) or index >= len(tables.methods)
                                or tables.methods[index][0] != owner):
                            summary.mark_partial('malformed')
                            continue
                        if code_off:
                            try:
                                _walk_code(data, code_off, sections, totals, groups, library, summary, budget)
                            except InvalidStructure as exc:
                                summary.mark_partial(exc.reason)
            except InvalidStructure as exc:
                summary.mark_partial(exc.reason)
    except WalkStopped as exc:
        budget.stopped = True
        summary.mark_partial(str(exc))
