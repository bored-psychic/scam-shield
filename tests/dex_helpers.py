"""Synthetic DEX builders for static parser tests."""
import hashlib
import struct
import zlib


def uleb(value):
    result = bytearray()
    while value >= 128:
        result.append((value & 127) | 128)
        value >>= 7
    result.append(value)
    return bytes(result)


def mutf(value):
    units = value.encode('utf-16le', 'surrogatepass')
    output = bytearray()
    for i in range(0, len(units), 2):
        n = int.from_bytes(units[i:i+2], 'little')
        if 0 < n < 128:
            output.append(n)
        elif n < 2048:
            output.extend((0xc0 | n >> 6, 0x80 | n & 63))
        else:
            output.extend((0xe0 | n >> 12, 0x80 | n >> 6 & 63, 0x80 | n & 63))
    return uleb(len(units) // 2) + output + b'\0'


def dex(values=(), *, raw=None, version=b'039', classes=0):
    items = [mutf(value) for value in values] if raw is None else list(raw)
    header = bytearray(112)
    ids = bytearray(4 * len(items))
    data = bytearray()
    class_table = bytearray(32 * classes)
    start = 112 + len(ids) + len(class_table)
    for i, item in enumerate(items):
        struct.pack_into('<I', ids, 4 * i, start + len(data))
        data.extend(item)
    data.extend(b'\0' * (-len(data) % 4))
    map_off = start + len(data)
    entries = [(0, 1, 0)]
    if items:
        entries += [(1, len(items), 112)]
    if classes:
        entries += [(6, classes, 112 + len(ids))]
    if items:
        entries += [(0x2002, len(items), start)]
    entries += [(0x1000, 1, map_off)]
    data.extend(struct.pack('<I', len(entries)))
    for kind, count, off in entries:
        data.extend(struct.pack('<HHII', kind, 0, count, off))
    header[:8] = b'dex\n' + version + b'\0'
    struct.pack_into('<III', header, 32, 112 + len(ids) + len(class_table) + len(data), 112, 0x12345678)
    struct.pack_into('<III', header, 52, map_off, len(items), 112 if items else 0)
    struct.pack_into('<II', header, 96, classes, 112 + len(ids) if classes else 0)
    struct.pack_into('<II', header, 104, len(data), start)
    return bytes(header + ids + class_table + data)


def _minimal_dex():
    """An empty DEX with a valid header, signature and checksum, and no instructions."""
    data = bytearray(dex())
    data[12:32] = hashlib.sha1(data[32:]).digest()
    struct.pack_into('<I', data, 8, zlib.adler32(data[12:]))
    return bytes(data)


MINIMAL_DEX = _minimal_dex()


def id_dex(names=('loadUrl',), owner='Landroid/webkit/WebView;', contacts=False, overload=False):
    """Two defined classes, a shared prototype with one parameter, and external method IDs."""
    types = ['Lcom/example/app/Main;', 'Lorg/vendor/Helper;', owner, 'V', 'Ljava/lang/String;']
    if contacts:
        types.append('Landroid/provider/ContactsContract$Contacts;')
    strings = types + ['VL'] + list(names)
    # Start with the existing string-table builder, relocating its data after the ID tables.
    raw = dex(strings)
    old_start, = struct.unpack_from('<I', raw, 108)
    old_map, = struct.unpack_from('<I', raw, 52)
    string_data = raw[old_start:old_map]
    header = bytearray(raw[:112])
    body = bytearray(len(strings) * 4)
    entries = [(0, 1, 0), (1, len(strings), 112)]

    def table(kind, rows):
        offset = 112 + len(body)
        entries.append((kind, len(rows), offset))
        struct.pack_into('<II', header, 48 + kind * 8, len(rows), offset)
        body.extend(b''.join(rows))
        return offset

    table(2, [struct.pack('<I', i) for i in range(len(types))])
    protos = [struct.pack('<III', len(types), 3, 0)]
    if overload:
        protos.append(struct.pack('<III', 3, 3, 0))
    proto = table(3, protos)
    table(5, [struct.pack('<HHI', 2, proto_idx, len(types) + 1 + i)
              for i in range(len(names)) for proto_idx in range(len(protos))])
    table(6, [struct.pack('<8I', i, 1, 0xffffffff, 0, 0xffffffff, 0, 0, 0) for i in range(2)])
    start = 112 + len(body)
    entries.append((0x1001, 1, start))
    body.extend(struct.pack('<IHH', 1, 4, 0))
    struct.pack_into('<I', body, proto - 112 + 8, start)
    string_start = 112 + len(body)
    entries.append((0x2002, len(strings), string_start))
    for i in range(len(strings)):
        old, = struct.unpack_from('<I', raw, 112 + 4 * i)
        struct.pack_into('<I', body, i * 4, old + string_start - old_start)
    body.extend(string_data)
    map_off = 112 + len(body)
    entries.append((0x1000, 1, map_off))
    body.extend(struct.pack('<I', len(entries)))
    for kind, count, offset in entries:
        body.extend(struct.pack('<HHII', kind, 0, count, offset))
    struct.pack_into('<I', header, 32, 112 + len(body))
    struct.pack_into('<I', header, 52, map_off)
    struct.pack_into('<II', header, 104, 112 + len(body) - start, start)
    return bytes(header + body)


def code_dex(classes, *, strings=(), external=(), version=b'039', custom=False,
             class_data=None, code_offsets=None, fields=False):
    """Emit class data and code. Methods contain raw units or (opcode, reference) pairs."""
    class_data = class_data or {}
    code_offsets = code_offsets or {}
    defined = {(owner, f'm{n:06}') for owner, methods in classes.items() for n in range(len(methods))}
    methods = sorted(defined | set(external))
    types = sorted({'V', *classes, *(owner for owner, _ in external)} | ({'I'} if fields else set()))
    pool = sorted({*types, *(name for _, name in methods), *strings} | ({'f'} if fields else set()))
    strings_by_name = {name: i for i, name in enumerate(pool)}
    types_by_name = {name: i for i, name in enumerate(types)}
    method_ids = {method: i for i, method in enumerate(methods)}
    header = bytearray(112)
    body = bytearray()
    entries = [(0, 1, 0)]

    def offset():
        return 112 + len(body)

    def table(kind, count, raw):
        if not count:
            return 0
        start = offset()
        entries.append((kind, count, start))
        struct.pack_into('<II', header, 48 + kind * 8, count, start)
        body.extend(raw)
        return start

    string_ids = table(1, len(pool), bytes(4 * len(pool)))
    table(2, len(types), b''.join(struct.pack('<I', strings_by_name[t]) for t in types))
    if methods:
        table(3, 1, struct.pack('<III', strings_by_name['V'], types_by_name['V'], 0))
    if fields:
        table(4, len(classes), b''.join(struct.pack('<HHI', types_by_name[c], types_by_name['I'],
                                                    strings_by_name['f']) for c in sorted(classes)))
    table(5, len(methods), b''.join(struct.pack('<HHI', types_by_name[owner], 0, strings_by_name[name])
                                   for owner, name in methods))
    owners = sorted(classes)
    class_defs = table(6, len(owners), b''.join(
        struct.pack('<8I', types_by_name[c], 1, 0xffffffff, 0, 0xffffffff, 0, 0, 0) for c in owners))
    data_start = offset()
    if custom:
        entries.append((7, 1, offset()))
        body.extend(struct.pack('<I', offset() + 4))
        entries.append((0x2005, 1, offset()))
        body.extend(b'\0' * 4)

    def insns(code):
        for item in code:
            if isinstance(item, int):
                yield item
                continue
            opcode, reference = item
            yield opcode
            if opcode in (0x1a, 0x1b):
                index = strings_by_name[reference]
                yield index & 0xffff
                if opcode == 0x1b:
                    yield index >> 16
            else:
                yield method_ids[reference]
                yield 0
                if opcode in (0xfa, 0xfb):
                    yield 0

    code_start = offset()
    positions = {}
    for owner in owners:
        for n, code in enumerate(classes[owner]):
            if code is None:
                continue
            body.extend(b'\0' * (-offset() % 4))
            positions[owner, n] = offset()
            units = tuple(insns(code))
            body.extend(struct.pack('<4HII', 2, 0, 2, 0, 0, len(units)))
            body.extend(struct.pack(f'<{len(units)}H', *units))
    if positions:
        entries.append((0x2001, len(positions), code_start))

    class_start = offset()
    class_items = 0
    for row, owner in enumerate(owners):
        count = len(classes[owner])
        if not (count or fields or owner in class_data):
            continue
        class_items += 1
        struct.pack_into('<I', body, class_defs - 112 + 32 * row + 24, offset())
        if owner in class_data:
            body.extend(class_data[owner])
            continue
        direct = min(count, 1)
        body.extend(bytes((int(fields), 0, direct)) + uleb(count - direct))
        if fields:
            body.extend(uleb(row) + b'\x08')
        for group in (range(direct), range(direct, count)):
            previous = 0
            for n in group:
                index = method_ids[owner, f'm{n:06}']
                code = code_offsets.get((owner, n), positions.get((owner, n), 0))
                body.extend(uleb(index - previous) + b'\x01' + uleb(code))
                previous = index
    if class_items:
        entries.append((0x2000, class_items, class_start))

    entries.append((0x2002, len(pool), offset()))
    for i, value in enumerate(pool):
        struct.pack_into('<I', body, string_ids - 112 + 4 * i, offset())
        body.extend(mutf(value))
    body.extend(b'\0' * (-offset() % 4))
    map_off = offset()
    entries.append((0x1000, 1, map_off))
    body.extend(struct.pack('<I', len(entries)))
    for kind, count, start in entries:
        body.extend(struct.pack('<HHII', kind, 0, count, start))
    header[:8] = b'dex\n' + version + b'\0'
    struct.pack_into('<III', header, 32, offset(), 112, 0x12345678)
    struct.pack_into('<I', header, 52, map_off)
    struct.pack_into('<II', header, 104, offset() - data_start, data_start)
    return bytes(header + body)
