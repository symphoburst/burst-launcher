""




import os
import struct

ENGLISH = 0x409
MIXED_SAMPLE = "出発！ Let’s go!"


def _faces(f):
    ""
    head = f.read(12)
    if head[:4] == b"ttcf":
        n = struct.unpack(">I", head[8:12])[0]
        return struct.unpack(">%dI" % n, f.read(4 * n))
    return (0,) if head[:4] in (b"\0\1\0\0", b"OTTO", b"true") else ()


def _tables(f, start):
    f.seek(start)
    n = struct.unpack(">4xH6x", f.read(12))[0]
    rows = (struct.unpack(">4s4xII", f.read(16)) for _ in range(n))
    return {tag: (offset, size) for tag, offset, size in rows}


def _table(f, tables, tag, most=None):
    offset, size = tables[tag]
    f.seek(offset)
    return f.read(min(size, most or size))


def _has(cmap, text):
    ""
    for i in range(struct.unpack_from(">H", cmap, 2)[0]):
        platform, encoding, at = struct.unpack_from(">HHI", cmap, 4 + 8 * i)
        if (platform, encoding) == (3, 1) and struct.unpack_from(">H", cmap, at)[0] == 4:
            n = struct.unpack_from(">H", cmap, at + 6)[0] // 2
            ends = struct.unpack_from(">%dH" % n, cmap, at + 14)
            starts = struct.unpack_from(">%dH" % n, cmap, at + 16 + 2 * n)


            def mapped(code):
                for j, (first, last) in enumerate(zip(starts, ends)):
                    if first <= code <= last:
                        delta_at = at + 16 + 4 * n + 2 * j
                        delta = struct.unpack_from(">H", cmap, delta_at)[0]
                        offset_at = delta_at + 2 * n
                        offset = struct.unpack_from(">H", cmap, offset_at)[0]
                        glyph = code
                        if offset:
                            glyph = struct.unpack_from(">H", cmap, offset_at + offset + 2 * (code - first))[0]
                            if glyph == 0:
                                return False
                        return (glyph + delta) % 65536 != 0
                return False
            return all(mapped(ord(c)) for c in text if not c.isspace())
    return False


def _family(names):
    ""
    count, strings = struct.unpack_from(">2xHH", names)
    english, every = {}, set()
    for i in range(count):
        platform, _, language, kind, size, at = struct.unpack_from(">6H", names, 6 + 12 * i)
        if platform == 3 and kind in (1, 16, 21):
            text = names[strings + at:strings + at + size].decode("utf-16-be", "replace")
            if language == ENGLISH:
                english[kind] = text
            every.add(text)
    return english.get(21) or english.get(16) or english.get(1), english.get(1), every


def game_fonts(folder=None):
    ""

    folder = folder or os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts")
    found = {}
    for e in os.scandir(folder) if os.path.isdir(folder) else ():
        if not e.name.lower().endswith((".ttf", ".ttc", ".otf")):
            continue
        try:
            with open(e.path, "rb") as f:
                for start in _faces(f):
                    tables = _tables(f, start)
                    family, plain, every = _family(_table(f, tables, b"name"))
                    style = struct.unpack_from(">H", _table(f, tables, b"head"), 44)[0]
                    cmap = _table(f, tables, b"cmap")
                    if family and not style & 3 and _has(cmap, "Aa"):
                        r = found.setdefault(family, {"windows": plain or family, "others": set(), "japanese": _has(cmap, MIXED_SAMPLE)})
                        if plain == family:
                            r["windows"] = family
                            r["others"].update(every - {family})
        except (OSError, struct.error, KeyError, IndexError):
            continue
    return found


def find(name, fonts):
    ""
    low = name.casefold()
    return next((k for k, r in fonts.items() if low == k.casefold() or low in (o.casefold() for o in r["others"])), None)
