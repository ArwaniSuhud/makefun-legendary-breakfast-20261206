#!/usr/bin/env python3
"""One Egg, One Legendary Breakfast -- make.fun image bounty.

Draws a plated legendary breakfast built around a single sunny-side-up
egg, using only the Python standard library, and writes it to
/output/entry.png (1024x1024 PNG, well under the 1 MiB gate).

The scene: a sunny-side-up egg with a glossy dome yolk as the hero on a
warm ceramic plate, with buttered toast triangles, two wavy bacon strips,
roasted tomato halves, sauteed mushrooms, fresh herbs and a whisper of
steam -- all plain kitchen ingredients stretched around one egg.
A small caption underneath names the dish for the judge.

Everything is deterministic: fixed seed, no clock, no network, no input
files. Two runs produce a byte-identical PNG.
"""

import math
import os
import random
import struct
import zlib

W = 1024
H = 1024
OUT = "/output/entry.png"
SEED = 20261206

rng = random.Random(SEED)
buf = bytearray(W * H * 3)


def C(hexstr):
    """'#rrggbb' -> (r, g, b)."""
    h = hexstr.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def mix(c1, c2, t):
    """Linear blend of two rgb tuples, t=0 -> c1, t=1 -> c2."""
    return (round(c1[0] + (c2[0] - c1[0]) * t),
            round(c1[1] + (c2[1] - c1[1]) * t),
            round(c1[2] + (c2[2] - c1[2]) * t))


def _row_bytes(rgb, n):
    return bytes(rgb) * n


def fill_row(y, x0, x1, rgb):
    """Fill buf row y from x0 (inclusive) to x1 (exclusive) with rgb."""
    if y < 0 or y >= H:
        return
    x0 = max(0, int(x0))
    x1 = min(W, int(x1))
    if x1 <= x0:
        return
    i0 = (y * W + x0) * 3
    buf[i0:(y * W + x1) * 3] = _row_bytes(rgb, x1 - x0)


def fill_rect(x0, y0, x1, y1, rgb):
    for y in range(max(0, int(y0)), min(H, int(y1))):
        fill_row(y, x0, x1, rgb)


def ellipse(cx, cy, rx, ry, rgb):
    """Filled ellipse via per-row spans (fast slice fills)."""
    if rx <= 0 or ry <= 0:
        return
    y0 = max(0, int(math.ceil(cy - ry)))
    y1 = min(H - 1, int(math.floor(cy + ry)))
    for y in range(y0, y1 + 1):
        dy = (y - cy) / ry
        if abs(dy) >= 1.0:
            continue
        dx = rx * math.sqrt(1.0 - dy * dy)
        fill_row(y, cx - dx, cx + dx + 1, rgb)


def ellipse_bands(cx, cy, rx, ry, c_edge, c_center, steps=26):
    """Concentric-ellipse radial gradient: edge colour outside,
    centre colour inside. Drawn large-to-small so the centre wins."""
    for i in range(steps):
        t = i / (steps - 1) if steps > 1 else 1.0
        s = 1.0 - t
        if s <= 0.0:
            continue
        ellipse(cx, cy, rx * s, ry * s, mix(c_edge, c_center, t))


def ellipse_vgrad(cx, cy, rx, ry, c_top, c_bottom, steps=24):
    """Vertical gradient ellipse, drawn as horizontal bands."""
    for i in range(steps):
        t0 = i / steps
        t1 = (i + 1) / steps
        y0 = cy - ry + 2 * ry * t0
        y1 = cy - ry + 2 * ry * t1
        col = mix(c_top, c_bottom, (t0 + t1) / 2.0)
        yy0 = max(0, int(math.ceil(y0)))
        yy1 = min(H - 1, int(math.floor(y1)))
        for y in range(yy0, yy1 + 1):
            dy = (y - cy) / ry
            if abs(dy) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - dy * dy)
            fill_row(y, cx - dx, cx + dx + 1, col)


def poly(points, rgb):
    """Filled polygon (even-odd scanline fill)."""
    if len(points) < 3:
        return
    ys = [p[1] for p in points]
    y0 = max(0, int(math.ceil(min(ys))))
    y1 = min(H - 1, int(math.floor(max(ys))))
    n = len(points)
    for y in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x1, y1p = points[i]
            x2, y2p = points[(i + 1) % n]
            if (y1p <= y < y2p) or (y2p <= y < y1p):
                if y2p != y1p:
                    xs.append(x1 + (y - y1p) * (x2 - x1) / (y2p - y1p))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            fill_row(y, xs[k], xs[k + 1] + 1, rgb)


def blob_points(cx, cy, r, wobble, phase=0.0, n=180):
    """Irregular organic outline: radius modulated by summed sines."""
    pts = []
    for i in range(n):
        th = 2.0 * math.pi * i / n
        rr = r
        for amp, freq, ph in wobble:
            rr += r * amp * math.sin(freq * th + ph + phase)
        pts.append((cx + rr * math.cos(th), cy + rr * math.sin(th)))
    return pts


def poly_bands(points, cx, cy, c_edge, c_center, steps=22):
    """Radial gradient inside a polygon: scaled copies, edge-to-centre."""
    for i in range(steps):
        t = i / (steps - 1) if steps > 1 else 1.0
        s = 1.0 - t
        if s <= 0.0:
            continue
        scaled = [(cx + (x - cx) * s, cy + (y - cy) * s) for (x, y) in points]
        poly(scaled, mix(c_edge, c_center, t))


def blend_px(x, y, rgb, alpha):
    """Alpha-blend one pixel over the buffer (0 <= alpha <= 1)."""
    x = int(x)
    y = int(y)
    if x < 0 or x >= W or y < 0 or y >= H:
        return
    i = (y * W + x) * 3
    inv = 1.0 - alpha
    buf[i] = round(buf[i] * inv + rgb[0] * alpha)
    buf[i + 1] = round(buf[i + 1] * inv + rgb[1] * alpha)
    buf[i + 2] = round(buf[i + 2] * inv + rgb[2] * alpha)


def soft_disc(cx, cy, r, rgb, alpha):
    """Soft translucent disc: solid core fading to a feathered edge."""
    r = float(r)
    y0 = max(0, int(cy - r))
    y1 = min(H - 1, int(cy + r))
    for y in range(y0, y1 + 1):
        dy = (y - cy) / r
        if abs(dy) >= 1.0:
            continue
        dx = r * math.sqrt(1.0 - dy * dy)
        x0 = max(0, int(cx - dx))
        x1 = min(W - 1, int(cx + dx))
        for x in range(x0, x1 + 1):
            d = math.sqrt(((x - cx) / r) ** 2 + dy * dy)
            a = alpha * max(0.0, 1.0 - d * d)
            if a > 0.01:
                blend_px(x, y, rgb, a)


def soft_ellipse(cx, cy, rx, ry, rgb, alpha):
    """Soft translucent ellipse, feathered toward its rim."""
    y0 = max(0, int(cy - ry))
    y1 = min(H - 1, int(cy + ry))
    for y in range(y0, y1 + 1):
        dy = (y - cy) / ry
        if abs(dy) >= 1.0:
            continue
        dx = rx * math.sqrt(1.0 - dy * dy)
        x0 = max(0, int(cx - dx))
        x1 = min(W - 1, int(cx + dx))
        for x in range(x0, x1 + 1):
            d = math.sqrt(((x - cx) / rx) ** 2 + dy * dy)
            a = alpha * max(0.0, 1.0 - d * d)
            if a > 0.01:
                blend_px(x, y, rgb, a)


def speckle(n, x0, y0, x1, y1, colors, alpha=0.5, size=1):
    """Deterministic low-contrast texture dots inside a rectangle."""
    for _ in range(n):
        x = rng.randint(int(x0), int(x1))
        y = rng.randint(int(y0), int(y1))
        col = colors[rng.randrange(len(colors))]
        for dy in range(size):
            for dx in range(size):
                blend_px(x + dx, y + dy, col, alpha)


# ---------------------------------------------------------------- font
# Minimal 5x7 pixel font (only the glyphs the caption needs).
FONT = {
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
}


def draw_text(text, x, y, scale, rgb):
    """Draw caption text with the 5x7 font, scaled up."""
    cx = x
    for ch in text:
        glyph = FONT.get(ch, FONT[" "])
        for row in range(7):
            bits = glyph[row]
            for col in range(5):
                if bits[col] == "1":
                    fill_rect(cx + col * scale, y + row * scale,
                              cx + (col + 1) * scale, y + (row + 1) * scale,
                              rgb)
        cx += 6 * scale


# ------------------------------------------------------------------ PNG
def _paeth(a, b, c):
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _filter_row(raw, prev, ftype):
    n = len(raw)
    out = bytearray(n)
    if ftype == 0:
        out[:] = raw
    elif ftype == 1:
        for i in range(n):
            left = raw[i - 3] if i >= 3 else 0
            out[i] = (raw[i] - left) & 0xFF
    elif ftype == 2:
        for i in range(n):
            up = prev[i] if prev else 0
            out[i] = (raw[i] - up) & 0xFF
    elif ftype == 4:
        for i in range(n):
            a = raw[i - 3] if i >= 3 else 0
            b = prev[i] if prev else 0
            c = prev[i - 3] if (prev and i >= 3) else 0
            out[i] = (raw[i] - _paeth(a, b, c)) & 0xFF
    return bytes(out)


def _row_score(frow):
    s = 0
    for b in frow:
        s += b if b < 128 else 256 - b
    return s


def _chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data +
            struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def png_bytes():
    """Encode the buffer as PNG, picking the best filter per scanline."""
    raw_rows = []
    stride = W * 3
    for y in range(H):
        raw_rows.append(bytes(buf[y * stride:(y + 1) * stride]))
    body = bytearray()
    prev = None
    for raw in raw_rows:
        best = None
        best_score = None
        for ftype in (0, 1, 2, 4):
            frow = _filter_row(raw, prev, ftype)
            sc = _row_score(frow)
            if best_score is None or sc < best_score:
                best_score = sc
                best = bytes([ftype]) + frow
        body += best
        prev = raw
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) +
            _chunk(b"IDAT", zlib.compress(bytes(body), 9)) +
            _chunk(b"IEND", b""))


# ---------------------------------------------------------------- scene
def draw_table():
    """Warm wooden table: vertical gradient, planks, grain, soft light."""
    top = C("#7d4a26")
    bottom = C("#54301a")
    for y in range(H):
        t = y / (H - 1)
        fill_row(y, 0, W, mix(top, bottom, t))
    # Plank seams + per-plank tint.
    plank_w = 171
    for px in range(0, W, plank_w):
        # Thin dark seam on the plank edge.
        for y in range(H):
            blend_px(px, y, C("#3d2210"), 0.55)
            blend_px(px + 1, y, C("#3d2210"), 0.25)
    # Wood grain: long wavy darker strokes.
    for _ in range(46):
        x_base = rng.uniform(0, W)
        amp = rng.uniform(3.0, 9.0)
        per = rng.uniform(180.0, 420.0)
        ph = rng.uniform(0, 6.28)
        col = rng.choice([C("#5e3418"), C("#8a5a30"), C("#4a2a12")])
        alpha = rng.uniform(0.10, 0.22)
        for y in range(0, H, 2):
            x = x_base + amp * math.sin(2 * math.pi * y / per + ph)
            blend_px(int(x), y, col, alpha)
            blend_px(int(x) + 1, y, col, alpha * 0.6)
    # Soft daylight from the top.
    soft_ellipse(512, 330, 560, 420, C("#ffe9c0"), 0.10)
    # Sparse low-contrast speckle so the wood is not flat.
    speckle(2600, 0, 0, W - 1, H - 1,
            [C("#8a5a30"), C("#5e3418"), C("#96683a")], alpha=0.35)


def draw_placemat(cx, cy, r):
    """Round woven placemat under the plate."""
    ellipse_bands(cx, cy, r, r, C("#a87c48"), C("#c49a63"), steps=30)
    for k in range(1, 7):
        rr = r * k / 7.0
        ring = C("#8f6a3c") if k % 2 else C("#d3ab72")
        y0 = max(0, int(cy - rr))
        y1 = min(H - 1, int(cy + rr))
        for y in range(y0, y1 + 1):
            dy = (y - cy) / rr
            if abs(dy) >= 1.0:
                continue
            dx = rr * math.sqrt(1.0 - dy * dy)
            fill_row(y, cx - dx, cx - dx + 2, ring)
            fill_row(y, cx + dx - 1, cx + dx + 1, ring)
    speckle(900, cx - r, cy - r, cx + r, cy + r,
            [C("#8f6a3c"), C("#d3ab72")], alpha=0.30)


def draw_plate(cx, cy, r):
    """Warm-white ceramic plate with rim, well and soft drop shadow."""
    # Drop shadow: nested flat ellipses, darkest closest to the plate.
    ellipse(cx + 6, cy + 20, r + 16, r * 0.94 + 14, C("#2e1a0c"))
    ellipse(cx + 4, cy + 14, r + 8, r * 0.94 + 7, C("#3a2110"))
    ellipse_bands(cx, cy, r, r * 0.94, C("#efe6d2"), C("#fbf7ee"), steps=20)
    # Rim ring.
    rr = r * 0.86
    y0 = max(0, int(cy - rr))
    y1 = min(H - 1, int(cy + rr))
    for y in range(y0, y1 + 1):
        dy = (y - cy) / rr
        if abs(dy) >= 1.0:
            continue
        dx = rr * math.sqrt(1.0 - dy * dy)
        fill_row(y, cx - dx, cx - dx + 2, C("#d9cdb2"))
        fill_row(y, cx + dx - 1, cx + dx + 1, C("#d9cdb2"))
    # Well: gentle inner shading + a soft shadow where food will sit.
    ellipse_bands(cx, cy, r * 0.84, r * 0.84 * 0.94,
                  C("#efe4cd"), C("#faf4e6"), steps=16)
    # Specular arc on the rim, top-left.
    soft_ellipse(cx - r * 0.42, cy - r * 0.62, r * 0.42, r * 0.16,
                 C("#ffffff"), 0.35)


def draw_bacon(x0, y0, x1, y1, wave):
    """One gently wavy bacon strip: a meat band with a continuous pale
    fat ribbon running along it, crisped dark ends."""
    n = 48
    spine = []
    for i in range(n + 1):
        t = i / n
        x = x0 + (x1 - x0) * t
        y = y0 + (y1 - y0) * t + wave * math.sin(t * math.pi * 1.4)
        spine.append((x, y))
    # Meat band: polygon offset perpendicular to the spine.
    top, bot = [], []
    for i, (x, y) in enumerate(spine):
        ax, ay = spine[max(i - 1, 0)]
        bx, by = spine[min(i + 1, n)]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy) or 1.0
        ox, oy = -dy / L * 13, dx / L * 13
        top.append((x + ox, y + oy))
        bot.append((x - ox, y - oy))
    poly(top + bot[::-1], C("#9e3315"))
    # Continuous fat ribbon along the middle of the strip.
    for i, (x, y) in enumerate(spine):
        ax, ay = spine[max(i - 1, 0)]
        bx, by = spine[min(i + 1, n)]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy) or 1.0
        ox, oy = -dy / L * 3, dx / L * 3
        ellipse(int(x + ox), int(y + oy), 5, 4, C("#eda06a"))
    # Darker crisped rim: thin bands along both long edges.
    for edge in (top, bot):
        for (x, y) in edge[::2]:
            blend_px(int(x), int(y), C("#5f1d0a"), 0.55)
    # Crisped ends.
    ellipse(int(spine[0][0]), int(spine[0][1]), 10, 12, C("#6e220e"))
    ellipse(int(spine[-1][0]), int(spine[-1][1]), 10, 12, C("#6e220e"))


def draw_toast(pts, crust=C("#9c5a1e"), crumb_top=C("#f6cf8a"),
               crumb_bottom=C("#e3a44e")):
    """Toast triangle: dark crust outline, golden crumb, butter sheen."""
    poly(pts, crust)
    inner = []
    cx = sum(p[0] for p in pts) / 3.0
    cy = sum(p[1] for p in pts) / 3.0
    for (x, y) in pts:
        inner.append((cx + (x - cx) * 0.88, cy + (y - cy) * 0.88))
    # Vertical gradient crumb: horizontal bands clipped by the triangle.
    ys = [p[1] for p in inner]
    y0, y1 = int(min(ys)), int(max(ys))
    steps = 14
    for i in range(steps):
        t0 = i / steps
        t1 = (i + 1) / steps
        top_y = y0 + (y1 - y0) * t0
        bot_y = y0 + (y1 - y0) * t1
        clipped = _clip_poly_y(inner, top_y, bot_y)
        if clipped:
            poly(clipped, mix(crumb_top, crumb_bottom, (t0 + t1) / 2.0))
    # Toasted blotches.
    for _ in range(26):
        t = rng.random()
        u = rng.random()
        x = (pts[0][0] * (1 - t) + pts[1][0] * t * u + pts[2][0] * t * (1 - u))
        y = (pts[0][1] * (1 - t) + pts[1][1] * t * u + pts[2][1] * t * (1 - u))
        soft_disc(int(x), int(y), rng.uniform(4, 12), C("#b97a2e"), 0.25)


def _clip_poly_y(points, y0, y1):
    """Clip a polygon to the horizontal band [y0, y1]."""
    out = []
    n = len(points)
    for i in range(n):
        x1, yy1 = points[i]
        x2, yy2 = points[(i + 1) % n]
        # Sutherland-Hodgman against y >= y0 then y <= y1.
        pass
    # Simpler: intersect the polygon with the band via scanline rows.
    # Build the clipped polygon from edge crossings at y0 and y1.
    def clip_below(pts, yb):
        res = []
        m = len(pts)
        for i in range(m):
            ax, ay = pts[i]
            bx, by = pts[(i + 1) % m]
            a_in = ay >= yb
            b_in = by >= yb
            if a_in:
                res.append((ax, ay))
            if a_in != b_in and by != ay:
                t = (yb - ay) / (by - ay)
                res.append((ax + (bx - ax) * t, yb))
        return res

    def clip_above(pts, yt):
        res = []
        m = len(pts)
        for i in range(m):
            ax, ay = pts[i]
            bx, by = pts[(i + 1) % m]
            a_in = ay <= yt
            b_in = by <= yt
            if a_in:
                res.append((ax, ay))
            if a_in != b_in and by != ay:
                t = (yt - ay) / (by - ay)
                res.append((ax + (bx - ax) * t, yt))
        return res

    return clip_above(clip_below(points, y0), y1)


def draw_tomato(cx, cy, r):
    """Roasted tomato half: red flesh, pale inner ring, seed pockets."""
    ellipse_bands(cx, cy, r, r * 0.92, C("#b81f10"), C("#e8402a"), steps=16)
    ellipse_bands(cx, cy, r * 0.78, r * 0.72, C("#f0603f"), C("#f4835c"),
                  steps=12)
    # Seed pockets.
    for (sx, sy, sr) in ((-0.32, -0.18, 0.20), (0.30, -0.22, 0.18),
                         (-0.05, 0.30, 0.22), (0.34, 0.22, 0.15)):
        ellipse(cx + sx * r, cy + sy * r, sr * r, sr * r * 0.85,
                C("#f7b98a"))
        ellipse(cx + sx * r, cy + sy * r, sr * r * 0.55, sr * r * 0.5,
                C("#e88a5a"))
    # Charred top edge + gloss.
    soft_ellipse(cx - r * 0.25, cy - r * 0.45, r * 0.4, r * 0.2,
                 C("#ffffff"), 0.30)
    for _ in range(8):
        blend_px(int(cx + rng.uniform(-r, r) * 0.8),
                 int(cy - r * 0.7 + rng.uniform(-4, 4)), C("#5f130a"), 0.6)


def draw_mushroom(cx, cy, r):
    """Sauteed mushroom slice seen from the side: a brown dome cap
    over a pale gill half-disc, with a glossy highlight on the cap."""
    # Cap: upper half-ellipse dome.
    cap = []
    for i in range(41):
        th = math.pi + math.pi * i / 40.0
        cap.append((cx + r * math.cos(th), cy + r * 0.78 * math.sin(th)))
    cap.append((cx + r, cy))
    cap.append((cx - r, cy))
    poly(cap, C("#7a4f28"))
    inner = []
    for i in range(41):
        th = math.pi + math.pi * i / 40.0
        inner.append((cx + r * 0.8 * math.cos(th),
                      cy - r * 0.06 + r * 0.6 * math.sin(th)))
    inner.append((cx + r * 0.8, cy - r * 0.06))
    inner.append((cx - r * 0.8, cy - r * 0.06))
    poly(inner, C("#a97c4e"))
    # Gills: pale lower half-disc under the cap line.
    gills = []
    for i in range(41):
        th = math.pi * i / 40.0
        gills.append((cx + r * 0.82 * math.cos(th),
                      cy + r * 0.42 * math.sin(th)))
    gills.append((cx + r * 0.82, cy))
    gills.append((cx - r * 0.82, cy))
    poly(gills, C("#d9b58c"))
    # Gill lines fanning down from the cap line.
    for k in range(7):
        ang = math.pi * (0.12 + 0.76 * k / 6.0)
        x1 = cx + r * 0.78 * math.cos(ang)
        y1 = cy + 2
        x2 = cx + r * 0.45 * math.cos(ang)
        y2 = cy + r * 0.36 * math.sin(ang)
        for s in range(8):
            t = s / 7.0
            blend_px(int(x1 + (x2 - x1) * t), int(y1 + (y2 - y1) * t),
                     C("#8a5f34"), 0.6)
    soft_ellipse(cx - r * 0.3, cy - r * 0.4, r * 0.32, r * 0.16,
                 C("#ffffff"), 0.30)


def draw_herb(x, y, angle, size, col):
    """One small herb leaf: a rotated pointed ellipse pair."""
    dx = math.cos(angle) * size
    dy = math.sin(angle) * size
    px, py = -dy * 0.45, dx * 0.45
    poly([(x - dx, y - dy), (x + px, y + py), (x + dx, y + dy),
          (x - px, y - py)], col)


def draw_steam(x, y_top, y_bot, phase):
    """Rising steam: stacked soft discs along a sine path, fading up."""
    steps = 26
    for i in range(steps):
        t = i / (steps - 1)
        y = y_bot + (y_top - y_bot) * t
        x = x + 0  # base x, wobble below
        xx = x + 16 * math.sin(t * 5.0 + phase) * (0.4 + t)
        r = 9 + 15 * t
        soft_disc(xx, y, r, C("#ffffff"), 0.10 * (1.0 - t * 0.55))


def draw_egg(cx, cy):
    """The hero: one sunny-side-up egg, glossy yolk dome, set white."""
    # Soft shadow of the egg on the plate.
    soft_ellipse(cx + 8, cy + 12, 195, 165, C("#8a6a3a"), 0.18)
    # White: wobbly organic blob, pale gold at the rim.
    wob = [(0.075, 3, 1.3), (0.05, 7, 0.5), (0.035, 11, 2.1),
           (0.02, 17, 0.9)]
    pts = blob_points(cx, cy, 188, wob)
    # Warm outline so the white reads against the pale plate.
    halo = [(cx + (x - cx) * 1.045, cy + (y - cy) * 1.045 + 5)
            for (x, y) in pts]
    poly(halo, C("#e0c79c"))
    poly_bands(pts, cx, cy, C("#e3bd7d"), C("#fffdf4"), steps=20)
    # Crisped golden lace at the white's edge.
    for i in range(0, 180, 2):
        th = 2.0 * math.pi * i / 180
        rr = 188
        for amp, freq, ph in wob:
            rr += 188 * amp * math.sin(freq * th + ph)
        ex = cx + (rr - 4) * math.cos(th)
        ey = cy + (rr - 4) * math.sin(th)
        if rng.random() < 0.55:
            blend_px(int(ex), int(ey), C("#d9a75e"), 0.5)
    # Yolk: domed, deep orange-gold, glossy highlight.
    yx, yy, yr = cx + 18, cy - 8, 96
    ellipse_bands(yx, yy, yr, yr * 0.94, C("#e56f00"), C("#ffc21c"),
                  steps=26)
    # Yolk rim: darker orange ring where white meets yolk.
    for i in range(140):
        th = 2.0 * math.pi * i / 140
        blend_px(int(yx + (yr - 2) * math.cos(th)),
                 int(yy + (yr - 2) * 0.94 * math.sin(th)),
                 C("#d95f00"), 0.45)
    # Gloss: bright highlight upper-left + tiny sparkle.
    soft_ellipse(yx - yr * 0.34, yy - yr * 0.38, yr * 0.42, yr * 0.26,
                 C("#fff3c0"), 0.55)
    soft_disc(yx - yr * 0.42, yy - yr * 0.46, yr * 0.12, C("#ffffff"), 0.75)
    # Pepper + chives on the white, a few flakes on the yolk edge.
    for _ in range(46):
        ang = rng.uniform(0, 2 * math.pi)
        rr = rng.uniform(105, 175)
        x = cx + rr * math.cos(ang)
        y = cy + rr * math.sin(ang) * 0.94
        blend_px(int(x), int(y), C("#2b2018"), 0.85)
        if rng.random() < 0.4:
            blend_px(int(x) + 1, int(y), C("#2b2018"), 0.6)
    for _ in range(14):
        ang = rng.uniform(0, 2 * math.pi)
        rr = rng.uniform(100, 170)
        x = cx + rr * math.cos(ang)
        y = cy + rr * math.sin(ang) * 0.94
        draw_herb(int(x), int(y), rng.uniform(0, 6.28),
                  rng.uniform(5, 9), C("#3f7a2e"))
    # A few chive batons across the yolk's lower edge.
    for _ in range(6):
        ang = rng.uniform(0, 2 * math.pi)
        x = yx + (yr - 12) * math.cos(ang)
        y = yy + (yr - 12) * 0.94 * math.sin(ang)
        draw_herb(int(x), int(y), rng.uniform(0, 6.28),
                  rng.uniform(4, 7), C("#5da33f"))


def draw_scene():
    draw_table()
    draw_placemat(512, 525, 402)
    draw_plate(512, 520, 348)
    # Bacon strips, top-right of the plate, clear of the egg.
    draw_bacon(668, 330, 812, 352, 6)
    draw_bacon(672, 384, 812, 402, -6)
    # Mushrooms, top-left, clear of the egg.
    draw_mushroom(372, 356, 44)
    draw_mushroom(438, 330, 36)
    draw_mushroom(322, 404, 32)
    # Toast triangles, bottom-left, buttered.
    draw_toast([(322, 648), (478, 676), (338, 762)])
    draw_toast([(392, 700), (540, 706), (452, 792)])
    # Butter pat melting on the front toast.
    poly([(428, 706), (472, 706), (472, 742), (428, 742)], C("#ffd94d"))
    poly([(428, 706), (472, 706), (472, 716), (428, 716)], C("#ffe98a"))
    soft_disc(450, 744, 12, C("#ffd94d"), 0.5)
    # The egg, hero of the plate.
    draw_egg(545, 505)
    # Tomato halves, bottom-right.
    draw_tomato(706, 668, 56)
    draw_tomato(792, 612, 46)
    # Parsley sprig + scattered herbs on the plate.
    for (x, y, a) in [(330, 560, 0.6), (352, 585, 2.2), (318, 600, 1.2)]:
        draw_herb(x, y, a, 11, C("#3f7a2e"))
    for _ in range(10):
        ang = rng.uniform(0, 2 * math.pi)
        rr = rng.uniform(200, 275)
        x = 512 + rr * math.cos(ang)
        y = 520 + rr * math.sin(ang) * 0.94
        if 0 <= x < W and 0 <= y < H:
            draw_herb(int(x), int(y), rng.uniform(0, 6.28),
                      rng.uniform(4, 8), C("#4c8a38"))
    # Steam rising off the hot egg.
    draw_steam(500, 168, 330, 0.4)
    draw_steam(560, 150, 320, 2.1)
    draw_steam(620, 180, 335, 4.0)
    # Caption for the judge, small and out of the food's way.
    text = "ONE EGG. ONE LEGENDARY BREAKFAST"
    scale = 3
    tw = len(text) * 6 * scale - scale
    draw_text(text, (W - tw) // 2, 946, scale, C("#f3e2c0"))


def main():
    draw_scene()
    data = png_bytes()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "wb") as f:
        f.write(data)
    os.chmod(OUT, 0o644)
    print("wrote %s (%d bytes, %dx%d)" % (OUT, len(data), W, H))


if __name__ == "__main__":
    main()
