"""Turns a picture made by render.py (SVG) into a PNG, without another program or library.
It knows only what those pictures use: rectangles, simple paths and text in one font, which
is taken from this computer."""
import functools
import math
import os
import re
import struct
import xml.etree.ElementTree as ET
import zlib

from model import DataError

PLACES = ["/System/Library/Fonts/Supplemental", "/Library/Fonts", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
          "/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.local/share/fonts")]
# (normal, bold), the best first. The later ones also step in for signs that the first does not have.
FONTS = [("Arial.ttf", "Arial Bold.ttf"), ("arial.ttf", "arialbd.ttf"), ("LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf"),
         ("Arimo-Regular.ttf", "Arimo-Bold.ttf"), ("NotoSans-Regular.ttf", "NotoSans-Bold.ttf"), ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
         ("FreeSans.ttf", "FreeSansBold.ttf"), ("Ubuntu-R.ttf", "Ubuntu-B.ttf"), ("segoeui.ttf", "segoeuib.ttf"), ("Arial Unicode.ttf", "Arial Unicode.ttf")]


# ---------------------------------------------------------------- font

class Font:
    """The outlines in a TrueType file."""
    def __init__(self, path):
        with open(path, "rb") as file:
            self.data = file.read()
        self.tables = {}
        for i in range(self.u16(4)):
            name, _, start, size = struct.unpack_from(">4sIII", self.data, 12 + 16 * i)
            self.tables[name.decode("latin-1")] = (start, size)
        head = self.tables["head"][0]
        self.units, self.long = self.u16(head + 18), self.u16(head + 50)
        self.wide = self.u16(self.tables["hhea"][0] + 34)
        self.glyf = self.tables["glyf"][0]
        self.signs = self.read_signs()

    def u16(self, at):
        return struct.unpack_from(">H", self.data, at)[0]

    def read_signs(self):
        start, signs = self.tables["cmap"][0], {}
        for i in range(self.u16(start + 2)):
            platform, _, offset = struct.unpack_from(">HHI", self.data, start + 4 + 8 * i)
            at = start + offset
            if platform not in (0, 3) or self.u16(at) not in (4, 12):
                continue
            if self.u16(at) == 12:
                for n in range(struct.unpack_from(">I", self.data, at + 12)[0]):
                    first, last, glyph = struct.unpack_from(">III", self.data, at + 16 + 12 * n)
                    signs.update(zip(range(first, last + 1), range(glyph, glyph + last - first + 1)))
                continue
            count = self.u16(at + 6) // 2
            ends, starts, deltas, offsets = (at + 14, at + 16 + 2 * count, at + 16 + 4 * count, at + 16 + 6 * count)
            for n in range(count):
                move, delta, first = self.u16(offsets + 2 * n), self.u16(deltas + 2 * n), self.u16(starts + 2 * n)
                for sign in range(first, min(self.u16(ends + 2 * n), 0xFFFE) + 1):
                    glyph = self.u16(offsets + 2 * n + move + 2 * (sign - first)) if move else sign
                    if glyph:
                        signs.setdefault(sign, (glyph + delta) & 0xFFFF)
        return signs

    def advance(self, glyph):
        return self.u16(self.tables["hmtx"][0] + 4 * min(glyph, self.wide - 1)) / self.units

    def outline(self, glyph, depth=0):
        """[[(x, y, is it on the line?)]] in font units"""
        loca = self.tables["loca"][0]
        start, end = struct.unpack_from(">II", self.data, loca + 4 * glyph) if self.long else (2 * n for n in struct.unpack_from(">HH", self.data, loca + 2 * glyph))
        if start == end or depth > 5:
            return []
        at = self.glyf + start
        count = struct.unpack_from(">h", self.data, at)[0]
        return self.parts(at + 10, depth) if count < 0 else self.simple(at + 10, count)

    def parts(self, at, depth):
        found, more = [], True
        while more:
            flags, glyph = struct.unpack_from(">HH", self.data, at)
            at += 4
            dx, dy = struct.unpack_from(">hh" if flags & 1 else ">bb", self.data, at) if flags & 2 else (0, 0)
            at += 4 if flags & 1 else 2
            a, b, c, d = 1, 0, 0, 1
            size = 1 if flags & 8 else 2 if flags & 0x40 else 4 if flags & 0x80 else 0
            if size:
                values = [v / 16384 for v in struct.unpack_from(f">{size}h", self.data, at)]
                a, b, c, d = (values[0], 0, 0, values[-1]) if size < 4 else values
                at += 2 * size
            found += [[(a * x + c * y + dx, b * x + d * y + dy, on) for x, y, on in line] for line in self.outline(glyph, depth + 1)]
            more = flags & 0x20
        return found

    def simple(self, at, count):
        ends = struct.unpack_from(f">{count}H", self.data, at)
        at += 2 * count
        at += 2 + self.u16(at)
        flags = []
        while len(flags) <= ends[-1]:
            flag = self.data[at]
            at += 1
            flags.append(flag)
            if flag & 8:
                flags += [flag] * self.data[at]
                at += 1
        both = []
        for short, same in ((2, 16), (4, 32)):
            value, values = 0, []
            for flag in flags:
                if flag & short:
                    value += self.data[at] if flag & same else -self.data[at]
                    at += 1
                elif not flag & same:
                    value += struct.unpack_from(">h", self.data, at)[0]
                    at += 2
                values.append(value)
            both.append(values)
        points = [(x, y, flag & 1) for x, y, flag in zip(*both, flags)]
        return [points[start:end + 1] for start, end in zip((0, *(e + 1 for e in ends)), ends)]


@functools.cache
def fonts(bold):
    there = {}
    for place in PLACES:
        for folder, _, files in os.walk(place):
            for name in files:
                there.setdefault(name, os.path.join(folder, name))
    found = []
    for pair in FONTS:
        if pair[bold] in there:
            try:
                found.append(Font(there[pair[bold]]))
            except (KeyError, struct.error, OSError):
                continue  # not a TrueType file after all
    if not found:
        raise DataError('No font was found to draw a PNG with, such as Arial, Liberation Sans or DejaVu Sans. Use "--as svg", or have the person save it '
                        'with "Image" on the page to click on.')
    return found


def curved(points):
    """A glyph's outline as short straight lines."""
    full = []
    for n, (x, y, on) in enumerate(points):  # between two points beside the line there is one on it
        px, py, was_on = points[n - 1]
        if not on and not was_on:
            full.append(((x + px) / 2, (y + py) / 2, 1))
        full.append((x, y, on))
    first = next((n for n, p in enumerate(full) if p[2]), 0)
    full = full[first:] + full[:first + 1]
    line, n = [full[0][:2]], 1
    while n < len(full):
        x, y, on = full[n]
        if on:
            line.append((x, y))
            n += 1
        else:
            (x0, y0), (x1, y1, _) = line[-1], full[n + 1]
            line += [((1 - t) ** 2 * x0 + 2 * t * (1 - t) * x + t * t * x1, (1 - t) ** 2 * y0 + 2 * t * (1 - t) * y + t * t * y1) for t in (.2, .4, .6, .8, 1)]
            n += 2
    return line


# ---------------------------------------------------------------- paths

def arc(x0, y0, r, large, sweep, x1, y1):
    """Points on a part of a circle, as in SVG."""
    half = math.dist((x0, y0), (x1, y1)) / 2
    r = max(r, half)
    away = math.sqrt(max(r * r - half * half, 0)) * (1 if large != sweep else -1) / (2 * half)
    cx, cy = (x0 + x1) / 2 - away * (y1 - y0), (y0 + y1) / 2 + away * (x1 - x0)
    start, turn = math.atan2(y0 - cy, x0 - cx), (math.atan2(y1 - cy, x1 - cx) - math.atan2(y0 - cy, x0 - cx)) % (2 * math.pi)
    turn = turn or 2 * math.pi
    turn = turn if sweep else turn - 2 * math.pi
    steps = max(4, int(abs(turn) * 8))
    return [(cx + r * math.cos(start + turn * n / steps), cy + r * math.sin(start + turn * n / steps)) for n in range(1, steps + 1)]


def path_lines(d):
    """[[(x, y)]] of a path"""
    words, lines, at, x, y, order = re.findall(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)", d), [], 0, 0.0, 0.0, ""

    def take(count):
        nonlocal at
        at += count
        return [float(w) for w in words[at - count:at]]
    while at < len(words):
        if words[at].isalpha():
            order = words[at]
            at += 1
        bx, by = (x, y) if order.islower() else (0, 0)
        kind = order.upper()
        if kind == "Z":
            lines[-1].append(lines[-1][0])
            x, y = lines[-1][0]
        elif kind == "M":
            dx, dy = take(2)
            x, y = bx + dx, by + dy
            lines.append([(x, y)])
            order = "l" if order == "m" else "L"
        elif kind == "A":
            r, _, _, large, sweep, dx, dy = take(7)
            lines[-1] += arc(x, y, r, bool(large), bool(sweep), bx + dx, by + dy)
            x, y = bx + dx, by + dy
        elif kind in "LHV":
            if kind != "V":
                x = bx + take(1)[0]
            if kind != "H":
                y = by + take(1)[0]
            lines[-1].append((x, y))
        else:
            raise DataError(f'drawing.py does not know "{order}" in a path.')
    return lines


def outlined(line, thick):
    """The area that a pen of this width covers along a line."""
    left, right = [], []
    for n, (x, y) in enumerate(line):
        (ax, ay), (bx, by) = line[max(n - 1, 0)], line[min(n + 1, len(line) - 1)]
        if line[0] == line[-1] and n in (0, len(line) - 1):
            (ax, ay), (bx, by) = line[-2], line[1]
        long = math.dist((ax, ay), (bx, by)) or 1
        dx, dy = -(by - ay) / long * thick / 2, (bx - ax) / long * thick / 2
        left.append((x + dx, y + dy))
        right.append((x - dx, y - dy))
    return left + right[::-1]


def rounded(x, y, w, h, r):
    line = [(x + r, y), (x + w - r, y)]
    for x1, y1, x2, y2 in ((x + w, y + r, x + w, y + h - r), (x + w - r, y + h, x + r, y + h), (x, y + h - r, x, y + r), (x + r, y, x + r, y)):
        line += arc(*line[-1], r, False, True, x1, y1) + [(x2, y2)] if r else [(x1, y1), (x2, y2)]
    return line


# ---------------------------------------------------------------- pixels

def coverage(lines, holes=False):
    """(left, top, width, rows): how much of each pixel is inside. Adds up what every edge has to its right.
    holes: what is inside twice counts as outside."""
    xs, ys = [p[0] for line in lines for p in line], [p[1] for line in lines for p in line]
    left, top = math.floor(min(xs)), math.floor(min(ys))
    wide, high = math.ceil(max(xs)) - left + 2, math.ceil(max(ys)) - top + 1
    rows = [[0.0] * wide for _ in range(high)]
    for line in lines:
        for n in range(len(line)):
            x0, y0, x1, y1 = line[n - 1][0] - left, line[n - 1][1] - top, line[n][0] - left, line[n][1] - top
            if y0 == y1:
                continue
            way = 1 if y0 < y1 else -1
            if way < 0:
                x0, y0, x1, y1 = x1, y1, x0, y0
            slope, x = (x1 - x0) / (y1 - y0), x0
            for y in range(int(y0), math.ceil(y1)):
                part = min(y + 1, y1) - max(y, y0)
                after = x + slope * part
                low, up, share, row = max(min(x, after), 0), max(x, after, 0), part * way, rows[y]
                first, last = int(low), max(math.ceil(up), int(low) + 1)
                before = 0.0
                for pixel in range(first, last):  # how much of this pixel lies to the right of the edge
                    a, b = max(low, pixel), min(up, pixel + 1)
                    if last - first == 1:
                        inside = pixel + 1 - (low + up) / 2
                    else:
                        inside = ((a - low) + (b - a) * (pixel + 1 - (a + b) / 2)) / (up - low)
                    row[pixel] += share * (inside - before)
                    before = inside
                row[last] += share * (1 - before)
                x = after
    for row in rows:
        total = 0.0
        for n, value in enumerate(row):
            total += value
            inside = abs(total)
            row[n] = min(inside, 1.0) if not holes else inside if inside <= 1 else max(2 - inside, 0.0)
    return left, top, wide, rows


class Canvas:
    def __init__(self, wide, high):
        self.wide, self.high, self.data = wide, high, bytearray(wide * high * 3)

    def paint(self, cover, color, dx=0, dy=0):
        left, top, _, rows = cover
        for y, row in enumerate(rows, top + dy):
            if not 0 <= y < self.high:
                continue
            for x, inside in enumerate(row, left + dx):
                if inside > .003 and 0 <= x < self.wide:
                    at = 3 * (y * self.wide + x)
                    for n in (0, 1, 2):
                        old = self.data[at + n]
                        self.data[at + n] = round(old + (color[n] - old) * inside)

    def block(self, x0, y0, x1, y1, color):
        for y in range(max(y0, 0), min(y1, self.high)):
            self.data[3 * (y * self.wide + x0):3 * (y * self.wide + x1)] = bytes(color) * (x1 - x0)

    def png(self):
        def part(kind, content):
            return struct.pack(">I", len(content)) + kind + content + struct.pack(">I", zlib.crc32(kind + content))
        size = 3 * self.wide
        rows = b"".join(b"\0" + self.data[at:at + size] for at in range(0, len(self.data), size))
        return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", self.wide, self.high, 8, 2, 0, 0, 0)) + part(b"sRGB", b"\0")
                + part(b"IDAT", zlib.compress(rows, 9)) + part(b"IEND", b""))


def rgb(color):
    return tuple(int(color[n:n + 2], 16) for n in (1, 3, 5))


def png(svg):
    """(content of the PNG, width, height), at twice the size, so that it stays sharp."""
    root = ET.fromstring(svg)
    wide, high = (int(root.get(n)) for n in ("width", "height"))
    scale = 2 if high <= 8000 else 1
    if high > 16000:  # more than most programs can open
        raise DataError(f'This picture would be {high} pixels high, too much for a PNG. Leave out "tools", or use "--as svg" or "--as html".')
    canvas, glyphs = Canvas(wide * scale, high * scale), {}

    def text(words, x, y, size, bold, color):
        for sign in words:
            font = next((f for f in fonts(bold) if ord(sign) in f.signs), fonts(bold)[0])
            glyph = font.signs.get(ord(sign), 0)
            whole, part = divmod(round(x * 4), 4)  # to a quarter of a pixel
            key = (id(font), glyph, size, part)
            if key not in glyphs:
                zoom = size / font.units
                lines = [[(px * zoom + part / 4, -py * zoom) for px, py in curved(line)] for line in font.outline(glyph) if len(line) > 1]
                glyphs[key] = coverage(lines) if lines else None
            if glyphs[key]:
                canvas.paint(glyphs[key], color, whole, round(y))
            x += font.advance(glyph) * size

    for el in root.iter():
        kind, fill, stroke = el.tag.rpartition("}")[2], el.get("fill", "none"), el.get("stroke", "none")
        if kind == "rect" and fill != "none":
            canvas.block(0, 0, wide * scale, high * scale, rgb(fill))
        elif kind == "rect":
            x, y, w, h, r = (float(el.get(n)) * scale for n in ("x", "y", "width", "height", "rx"))
            half = scale / 2
            canvas.paint(coverage([rounded(x - half, y - half, w + scale, h + scale, r + half), rounded(x + half, y + half, w - scale, h - scale, r - half)], holes=True), rgb(stroke))
        elif kind == "text":
            text(el.text or "", float(el.get("x")) * scale, float(el.get("y")) * scale, float(el.get("font-size")) * scale, int(el.get("font-weight")) >= 600, rgb(fill))
        elif kind == "path":
            move, zoom = re.search(r"translate\(([-\d.]+) ([-\d.]+)\)", el.get("transform", "")), re.search(r"scale\(([-\d.]+)\)", el.get("transform", ""))
            dx, dy = (float(n) * scale for n in move.groups()) if move else (0, 0)
            zoom = scale * (float(zoom[1]) if zoom else 1)
            lines = path_lines(el.get("d"))
            if stroke != "none":
                lines = [outlined(line, float(el.get("stroke-width", 1))) for line in lines]
            for group in ([lines] if stroke == "none" else [[line] for line in lines]):
                canvas.paint(coverage([[(x * zoom + dx, y * zoom + dy) for x, y in line] for line in group], holes=stroke == "none"), rgb(fill if stroke == "none" else stroke))
    return canvas.png(), wide * scale, high * scale
