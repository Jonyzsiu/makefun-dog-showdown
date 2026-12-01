#!/usr/bin/env python3
"""Cutest Dog Picture Showdown -- make.fun entry.

Draws one AI-generated picture of a cute dog (procedural vector art, pure
stdlib: no network, no external files, no third-party packages) and writes
it to $MAKEFUN_OUTPUT_DIR/entry.png (default /output/entry.png).

Scene: Biscuit, a golden retriever puppy, sitting up in a sunny garden
with his head tilted, big glossy eyes on the viewer, tongue out in a happy
pant, red polka-dot bandana and a name tag, a butterfly perched on his
head, daisies at his paws. One clear subject, warm light, nothing
distracting.

Deterministic: the same PNG bytes on every run.
"""

import math
import os
import struct
import zlib

W = H = 768
OUT = os.path.join(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"),
                   "entry.png")

# ---------------------------------------------------------------- pixels

buf = bytearray(W * H * 3)


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def set_px(x, y, rgb, alpha=1.0):
    if 0 <= x < W and 0 <= y < H and alpha > 0.0:
        i = (y * W + x) * 3
        if alpha >= 1.0:
            buf[i] = rgb[0]
            buf[i + 1] = rgb[1]
            buf[i + 2] = rgb[2]
        else:
            a = alpha
            buf[i] = int(buf[i] * (1.0 - a) + rgb[0] * a + 0.5)
            buf[i + 1] = int(buf[i + 1] * (1.0 - a) + rgb[1] * a + 0.5)
            buf[i + 2] = int(buf[i + 2] * (1.0 - a) + rgb[2] * a + 0.5)


def hspan(y, x0, x1, rgb, alpha=1.0):
    """Fill integer pixels x0..x1 inclusive on row y (clipped)."""
    if y < 0 or y >= H or alpha <= 0.0:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 1.0:
        buf[i:i + n * 3] = bytes(rgb) * n
    else:
        a = alpha
        for k in range(n):
            j = i + k * 3
            buf[j] = int(buf[j] * (1.0 - a) + rgb[0] * a + 0.5)
            buf[j + 1] = int(buf[j + 1] * (1.0 - a) + rgb[1] * a + 0.5)
            buf[j + 2] = int(buf[j + 2] * (1.0 - a) + rgb[2] * a + 0.5)


def ellipse(cx, cy, rx, ry, rgb, alpha=1.0):
    """Filled ellipse with antialiased edges."""
    y0 = max(0, int(cy - ry) - 1)
    y1 = min(H - 1, int(cy + ry) + 1)
    for y in range(y0, y1 + 1):
        dy = (y + 0.5 - cy) / ry
        if abs(dy) >= 1.0:
            continue
        dx = rx * math.sqrt(1.0 - dy * dy)
        xl, xr = cx - dx, cx + dx
        li = int(math.floor(xl))
        ri = int(math.floor(xr))
        # interior fully covered
        hspan(y, li + 1, ri - 1, rgb, alpha)
        # edge pixels by coverage
        set_px(li, y, rgb, alpha * _clamp(li + 1 - xl, 0.0, 1.0))
        if ri != li:
            set_px(ri, y, rgb, alpha * _clamp(xr - ri, 0.0, 1.0))


def circle(cx, cy, r, rgb, alpha=1.0):
    ellipse(cx, cy, r, r, rgb, alpha)


def polygon(points, rgb, alpha=1.0):
    """Filled polygon (scanline, no AA)."""
    if len(points) < 3:
        return
    ys = [p[1] for p in points]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(H - 1, int(math.ceil(max(ys))))
    n = len(points)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, y1p = points[i]
            x2, y2p = points[(i + 1) % n]
            if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                t = (yc - y1p) / (y2p - y1p)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            hspan(y, int(math.ceil(xs[k])), int(math.floor(xs[k + 1])), rgb, alpha)


def rrect(x0, y0, x1, y1, r, rgb, alpha=1.0):
    """Filled rounded rectangle."""
    r = min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0)
    # middle band
    for y in range(int(y0 + r), int(y1 - r) + 1):
        hspan(y, x0, x1, rgb, alpha)
    # top and bottom caps: ellipse rows
    for y in range(int(y0), int(y0 + r) + 1):
        dy = (y + 0.5 - (y0 + r)) / r
        if abs(dy) < 1.0:
            dx = r * math.sqrt(1.0 - dy * dy)
            hspan(y, x0 + r - dx, x1 - r + dx, rgb, alpha)
    for y in range(int(y1 - r), int(y1) + 1):
        dy = (y + 0.5 - (y1 - r)) / r
        if abs(dy) < 1.0:
            dx = r * math.sqrt(1.0 - dy * dy)
            hspan(y, x0 + r - dx, x1 - r + dx, rgb, alpha)


def thick_line(x0, y0, x1, y1, r, rgb, alpha=1.0):
    """Line drawn as a chain of filled circles (round caps)."""
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(1, int(dist / max(0.6, r * 0.7)) + 1)
    for s in range(steps + 1):
        t = s / steps
        circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, rgb, alpha)


def arc(cx, cy, r, a0, a1, w, rgb, alpha=1.0):
    """Thick arc (angles in radians)."""
    span = abs(a1 - a0)
    steps = max(2, int(span * r / max(0.8, w * 0.6)) + 1)
    for s in range(steps + 1):
        a = a0 + (a1 - a0) * s / steps
        circle(cx + r * math.cos(a), cy + r * math.sin(a), w, rgb, alpha)


def bezier(points, r, rgb, alpha=1.0, steps=60):
    """Quadratic/cubic bezier as a chain of circles."""
    n = len(points) - 1
    prev = None
    for s in range(steps + 1):
        t = s / steps
        # de Casteljau
        pts = list(points)
        while len(pts) > 1:
            pts = [(pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t,
                    pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t)
                   for i in range(len(pts) - 1)]
        if prev is not None:
            thick_line(prev[0], prev[1], pts[0][0], pts[0][1], r, rgb, alpha)
        prev = pts[0]


# ------------------------------------------------------------------ font
# Minimal 5x7 bitmap font (rows of 5 bits, '1' = ink).

FONT = {
    'A': ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    'B': ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    'C': ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    'D': ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    'E': ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    'F': ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    'G': ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    'H': ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    'I': ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    'K': ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    'L': ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    'M': ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    'N': ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    'O': ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    'P': ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    'R': ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    'S': ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    'T': ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    'U': ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    'W': ("10001", "10001", "10001", "10101", "10101", "10101", "01010"),
    'X': ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    '1': ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    ' ': ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
    '.': ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    '-': ("00000", "00000", "00000", "01110", "00000", "00000", "00000"),
    '^': ("00100", "01110", "10101", "00100", "00100", "00100", "00100"),
}


def draw_text(cx, y, text, scale, rgb):
    """Draw text centred on cx, top at y."""
    adv = 6 * scale
    total = len(text) * adv - scale
    x = cx - total / 2.0
    for ch in text:
        glyph = FONT.get(ch, FONT[' '])
        for row in range(7):
            bits = glyph[row]
            for col in range(5):
                if bits[col] == '1':
                    for yy in range(int(y + row * scale),
                                   int(y + (row + 1) * scale)):
                        hspan(yy, int(x + col * scale),
                              int(x + (col + 1) * scale) - 1, rgb)
        x += adv


def sparkle(cx, cy, r, rgb, alpha=1.0):
    """Small 4-point star."""
    polygon([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28), (cx + r, cy),
             (cx + r * 0.28, cy + r * 0.28), (cx, cy + r),
             (cx - r * 0.28, cy + r * 0.28), (cx - r, cy),
             (cx - r * 0.28, cy - r * 0.28)], rgb, alpha)


# ---------------------------------------------------------------- palette

GOLD = (232, 176, 96)        # golden retriever coat
GOLD_D = (206, 142, 62)       # darker gold (ears, shading)
GOLD_DD = (178, 118, 52)      # inner ear
GOLD_L = (246, 204, 132)      # light gold (forehead, brows)
MUZZLE = (247, 222, 172)      # pale muzzle / chest
CREAM = (250, 232, 196)       # chest and paws
DARK = (46, 30, 20)           # eyes, nose, outlines
NOSE = (52, 34, 24)
MOUTH = (96, 44, 34)
TONGUE = (240, 120, 120)
TONGUE_D = (200, 90, 90)
PINK = (244, 150, 150)        # blush
RED = (216, 74, 66)           # bandana
RED_D = (188, 52, 48)
TAG = (240, 196, 90)          # name tag
TAG_INK = (90, 60, 20)
WHITE = (255, 255, 255)
SKY_TOP = (178, 222, 244)
SKY_BOT = (255, 238, 205)
GRASS_TOP = (168, 208, 130)
GRASS_BOT = (126, 178, 102)
LEAF = (96, 150, 82)
DAISY = (255, 255, 255)
DAISY_C = (248, 196, 80)
BUTTER = (240, 140, 60)       # butterfly wings
BUTTER_D = (216, 110, 40)

# ---------------------------------------------------------------- scene


def draw():
    # 1. Sunny sky gradient (row bands).
    for y in range(600):
        t = y / 599.0
        c = tuple(int(SKY_TOP[i] + (SKY_BOT[i] - SKY_TOP[i]) * t + 0.5)
                  for i in range(3))
        hspan(y, 0, W - 1, c)

    # 2. Warm halo behind the puppy's head.
    circle(384, 330, 250, (255, 244, 200), 0.35)
    circle(384, 330, 190, (255, 250, 220), 0.30)

    # 3. Soft bokeh dots in the sky.
    for (cx, cy, r, c, a) in [
            (140, 150, 34, WHITE, 0.20), (620, 120, 26, (255, 220, 150), 0.28),
            (90, 330, 22, (255, 200, 200), 0.22), (680, 300, 30, WHITE, 0.20),
            (560, 90, 18, (255, 210, 170), 0.25), (220, 90, 20, WHITE, 0.18)]:
        circle(cx, cy, r, c, a)

    # 4. Grass band.
    for y in range(600, H):
        t = (y - 600) / (H - 1 - 600)
        c = tuple(int(GRASS_TOP[i] + (GRASS_BOT[i] - GRASS_TOP[i]) * t + 0.5)
                  for i in range(3))
        hspan(y, 0, W - 1, c)

    # 5. Body (shoulders/chest), overlapping the head's bottom so the
    #    neck never shows background.
    ellipse(384, 620, 215, 160, GOLD)
    ellipse(384, 610, 120, 95, CREAM)
    #    soft shading on the body's right side (kept inside the body)
    ellipse(510, 620, 55, 110, GOLD_D, 0.15)

    # 6. Floppy ears (behind the head; left one flops lower = head tilt).
    ellipse(258, 350, 55, 115, GOLD_D)
    ellipse(510, 330, 55, 105, GOLD_D)
    ellipse(258, 356, 34, 82, GOLD_DD)
    ellipse(510, 336, 34, 74, GOLD_DD)
    #    ear highlights
    ellipse(238, 300, 16, 46, GOLD_L, 0.45)
    ellipse(492, 282, 16, 42, GOLD_L, 0.45)

    # 7. Head.
    circle(384, 330, 150, GOLD)
    #    light forehead patch + tuft
    ellipse(384, 262, 82, 56, GOLD_L, 0.55)
    ellipse(348, 192, 14, 22, GOLD_L)
    ellipse(384, 182, 14, 24, GOLD_L)
    ellipse(420, 192, 14, 22, GOLD_L)

    # 8. Muzzle.
    ellipse(384, 425, 100, 64, MUZZLE)

    # 9. Big glossy eyes (the charm): dark, with large catchlights.
    for (ex, ey) in ((316, 318), (452, 318)):
        circle(ex, ey, 27, DARK)
        circle(ex - 9, ey - 10, 9, WHITE)
        circle(ex + 8, ey + 8, 3.5, WHITE)
    #    eyebrows
    ellipse(316, 282, 20, 8, GOLD_L)
    ellipse(452, 282, 20, 8, GOLD_L)
    #    eyelashes (outer corners)
    thick_line(292, 300, 280, 290, 2.2, DARK, 0.9)
    thick_line(476, 300, 488, 290, 2.2, DARK, 0.9)

    # 10. Blush cheeks.
    ellipse(288, 392, 24, 14, PINK, 0.45)
    ellipse(480, 392, 24, 14, PINK, 0.45)

    # 11. Nose.
    ellipse(384, 402, 24, 14, NOSE)
    polygon([(362, 400), (406, 400), (398, 416), (384, 420), (370, 416)], NOSE)
    ellipse(372, 396, 7, 4, WHITE, 0.85)

    # 12. Happy open-mouth pant + tongue.
    ellipse(384, 448, 30, 22, MOUTH)
    ellipse(384, 458, 18, 15, TONGUE)
    thick_line(384, 448, 384, 468, 1.5, TONGUE_D, 0.9)
    #    smile curves from the nose down to the mouth corners
    bezier([(372, 416), (360, 436), (356, 446)], 2.5, DARK, 0.9, steps=20)
    bezier([(396, 416), (408, 436), (412, 446)], 2.5, DARK, 0.9, steps=20)

    # 13. Freckles on the muzzle.
    for (fx, fy) in ((350, 430), (368, 438), (400, 438), (418, 430)):
        circle(fx, fy, 2, DARK, 0.5)

    # 14. Red polka-dot bandana + knot.
    polygon([(292, 516), (476, 516), (384, 636)], RED)
    circle(384, 516, 16, RED_D)
    for (dx, dy) in ((350, 545), (418, 545), (384, 580)):
        circle(dx, dy, 6, WHITE, 0.9)

    # 15. Name tag hanging from the knot.
    thick_line(384, 530, 384, 542, 1.5, TAG_INK, 0.8)
    rrect(356, 542, 412, 570, 8, TAG)
    draw_text(384, 549, "BISCUIT", 1, TAG_INK)

    # 16. Front paws on the grass.
    ellipse(296, 712, 58, 32, CREAM)
    ellipse(472, 712, 58, 32, CREAM)
    ellipse(296, 712, 58, 32, GOLD_D, 0.12)
    ellipse(472, 712, 58, 32, GOLD_D, 0.12)
    #    toe lines + beans
    for cx in (296, 472):
        thick_line(cx - 16, 700, cx - 16, 726, 1.6, (214, 178, 140), 0.9)
        thick_line(cx + 16, 700, cx + 16, 726, 1.6, (214, 178, 140), 0.9)
        circle(cx - 12, 730, 4, PINK, 0.9)
        circle(cx + 12, 730, 4, PINK, 0.9)
        circle(cx, 732, 4.5, PINK, 0.9)

    # 17. Butterfly perched on the head (wide wings, gap at the body).
    polygon([(458, 196), (424, 164), (430, 202)], BUTTER)
    polygon([(466, 196), (500, 164), (494, 202)], BUTTER)
    polygon([(458, 202), (436, 210), (454, 220)], BUTTER_D)
    polygon([(466, 202), (488, 210), (470, 220)], BUTTER_D)
    circle(436, 184, 4, (255, 220, 150), 0.9)
    circle(488, 184, 4, (255, 220, 150), 0.9)
    thick_line(462, 190, 462, 208, 2.2, DARK)
    thick_line(460, 190, 450, 178, 1.2, DARK, 0.9)
    thick_line(464, 190, 474, 178, 1.2, DARK, 0.9)

    # 18. Daisies + grass blades at the edges.
    for (dx, dy) in ((110, 705), (655, 720), (90, 745)):
        for k in range(5):
            a = 2 * math.pi * k / 5.0 - math.pi / 2
            circle(dx + int(11 * math.cos(a)), dy + int(11 * math.sin(a)),
                   7, DAISY)
        circle(dx, dy, 6, DAISY_C)
    for (x0, y0, x1, y1) in [(60, 768, 52, 716), (700, 768, 712, 722),
                             (180, 768, 188, 730), (600, 768, 592, 734)]:
        thick_line(x0, y0, x1, y1, 2.5, LEAF, 0.9)

    # 19. Sparkles in the sky.
    sparkle(150, 240, 15, (255, 214, 120), 0.95)
    sparkle(620, 210, 12, (255, 214, 120), 0.95)
    sparkle(648, 320, 9, (255, 224, 150), 0.9)

    # 20. Gentle vignette.
    for y in range(H):
        dy = (y + 0.5 - H / 2) / (H / 2)
        for x in range(W):
            dx = (x + 0.5 - W / 2) / (W / 2)
            d2 = dx * dx + dy * dy
            if d2 > 0.72:
                f = 1.0 - 0.10 * min(1.0, (d2 - 0.72) / 0.5)
                i = (y * W + x) * 3
                buf[i] = int(buf[i] * f + 0.5)
                buf[i + 1] = int(buf[i + 1] * f + 0.5)
                buf[i + 2] = int(buf[i + 2] * f + 0.5)


# ------------------------------------------------------------------- PNG


def write_png(path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)  # filter: None
        raw += buf[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(ctype, data):
        out = struct.pack(">I", len(data)) + ctype + data
        out += struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
           chunk(b"IDAT", comp) + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def validate_output(path):
    """Guard the gate: whole PNG, <= 1 MiB, <= 1024x1024 pixels.

    Returns the file size in bytes; raises SystemExit with a clear
    message on any failure so a bad image never ships silently.
    """
    import sys

    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as exc:
        print(f"validation failed: cannot read {path}: {exc}", file=sys.stderr)
        raise SystemExit(1)
    if len(data) > 1048576:
        print(f"validation failed: {path} is {len(data)} bytes (> 1 MiB)",
              file=sys.stderr)
        raise SystemExit(1)
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        print(f"validation failed: {path} is not a PNG", file=sys.stderr)
        raise SystemExit(1)
    if len(data) < 33 or data[12:16] != b"IHDR":
        print(f"validation failed: {path} has no IHDR chunk", file=sys.stderr)
        raise SystemExit(1)
    w, h = struct.unpack(">II", data[16:24])
    if w > 1024 or h > 1024:
        print(f"validation failed: {path} is {w}x{h} (> 1024x1024)",
              file=sys.stderr)
        raise SystemExit(1)
    if w != W or h != H:
        print(f"validation failed: {path} is {w}x{h}, expected {W}x{H}",
              file=sys.stderr)
        raise SystemExit(1)
    return len(data)


def main():
    draw()
    size = write_png(OUT)
    validate_output(OUT)
    print(f"wrote {OUT} ({W}x{H}, {size} bytes) -- gate checks passed")


if __name__ == "__main__":
    main()
