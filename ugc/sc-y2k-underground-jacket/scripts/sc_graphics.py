"""
Original SC — SPACE CLUB graphics (no third-party logos).

Every function returns a white-on-transparent RGBA "ink" layer (L mask packed
in alpha) that the texture painter tints per colourway and distresses.
  * emblem()          – oversized gothic SC crest: thorned halo, double-outlined
                        interlocked S/C monogram, four-point stars
  * monogram()        – compact SC mark for the chest and patches
  * text_block()      – tracked typography helper
  * label_club(), label_tech(), label_sleeve() – woven/rubber patch artwork
"""
from __future__ import annotations

import math
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

FONTS = {
    "serif": "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
    "serif_alt": "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "display": "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf",
    "display_xb": "/usr/share/fonts/opentype/inter/InterDisplay-ExtraBold.otf",
    "sans": "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
    "sans_med": "/usr/share/fonts/opentype/inter/Inter-Medium.otf",
    "mono": "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf",
    "mono_med": "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Medium.ttf",
}


def font(key, size):
    return ImageFont.truetype(FONTS[key], int(size))


def blank(w, h):
    return Image.new("L", (int(w), int(h)), 0)


def text_mask(txt, key, size, tracking=0.0, stroke=0):
    """Rendered text as an L mask, letter-spaced by `tracking` (em fraction)."""
    f = font(key, size)
    widths = [f.getlength(c) for c in txt]
    total = sum(widths) + tracking * size * (len(txt) - 1)
    asc, desc = f.getmetrics()
    m = blank(total + 2 * stroke + 4, asc + desc + 2 * stroke + 4)
    d = ImageDraw.Draw(m)
    x = stroke + 2
    for c, w in zip(txt, widths):
        d.text((x, stroke + 2), c, font=f, fill=255, stroke_width=stroke, stroke_fill=255)
        x += w + tracking * size
    return m.crop(m.getbbox() or (0, 0, 1, 1))


def paste_center(dst, src, cx, cy, op="add"):
    x = int(round(cx - src.width / 2))
    y = int(round(cy - src.height / 2))
    layer = blank(dst.width, dst.height)
    layer.paste(src, (x, y))
    if op == "add":
        return ImageChops.lighter(dst, layer)
    return ImageChops.subtract(dst, layer)


def star4(size, thin=0.18):
    """Four-point sparkle star (concave sides)."""
    m = blank(size, size)
    d = ImageDraw.Draw(m)
    c = size / 2
    pts = []
    for k in range(8):
        a = k * math.pi / 4 - math.pi / 2
        r = c if k % 2 == 0 else c * thin
        pts.append((c + r * math.cos(a), c + r * math.sin(a)))
    d.polygon(pts, fill=255)
    return m


def thorn_halo(size, spikes=24, r_in=0.36, r_out=0.5, ring=0.03):
    m = blank(size, size)
    d = ImageDraw.Draw(m)
    c = size / 2
    for k in range(spikes):
        a = 2 * math.pi * k / spikes
        long = k % 2 == 0
        ro = (r_out if long else r_out * 0.86) * size
        ri = r_in * size
        w = (math.pi / spikes) * (0.55 if long else 0.45)
        d.polygon([(c + ri * math.cos(a - w), c + ri * math.sin(a - w)),
                   (c + ro * math.cos(a), c + ro * math.sin(a)),
                   (c + ri * math.cos(a + w), c + ri * math.sin(a + w))], fill=255)
    # double ring
    for rr, t in ((r_in, ring), (r_in - 0.045, ring * 0.45)):
        R = rr * size
        d.ellipse((c - R, c - R, c + R, c + R), outline=255, width=max(2, int(t * size)))
    return m


def outlined(mask, gap, line):
    """Gothic double outline: letter body + separated outer contour line."""
    body = mask
    grown_gap = body.filter(ImageFilter.MaxFilter(_odd(gap)))
    grown_line = body.filter(ImageFilter.MaxFilter(_odd(gap + line)))
    contour = ImageChops.subtract(grown_line, grown_gap)
    return ImageChops.lighter(body, contour)


def _odd(n):
    n = int(n)
    return n + 1 if n % 2 == 0 else n


def monogram(size, with_outline=True):
    """Interlocked serif S over a large C, with a knocked-out gap where they cross."""
    W = size
    m = blank(W, W)
    C = text_mask("C", "serif", W * 0.92)
    S = text_mask("S", "serif", W * 0.70)
    m = paste_center(m, C, W * 0.42, W * 0.50)
    # knock a gap around the S so it interlocks visually
    S_gap = S.filter(ImageFilter.MaxFilter(_odd(W * 0.035)))
    pad = Image.new("L", (S_gap.width, S_gap.height), 0)
    pad.paste(S_gap, (0, 0))
    m = paste_center(m, S_gap, W * 0.60, W * 0.53, op="sub")
    m = paste_center(m, S, W * 0.60, W * 0.53)
    if with_outline:
        m = outlined(m, W * 0.018, W * 0.012)
    return m


def emblem(size=2048):
    """Oversized gothic SC crest for the back."""
    W = size
    m = blank(W, W)
    halo = thorn_halo(int(W * 0.98), spikes=28, r_in=0.335, r_out=0.5, ring=0.022)
    m = paste_center(m, halo, W / 2, W / 2)
    # cut the halo behind the monogram so the letters sit on a clear field
    disc = blank(W, W)
    R = W * 0.30
    ImageDraw.Draw(disc).ellipse((W / 2 - R, W / 2 - R, W / 2 + R, W / 2 + R), fill=255)
    m = ImageChops.subtract(m, disc)
    mono = monogram(int(W * 0.62))
    m = paste_center(m, mono, W / 2, W / 2 + W * 0.005)
    # sparkle stars
    for (fx, fy, s) in ((0.5, 0.045, 0.085), (0.14, 0.2, 0.045), (0.86, 0.2, 0.045),
                        (0.1, 0.78, 0.03), (0.9, 0.78, 0.03), (0.5, 0.955, 0.05)):
        m = paste_center(m, star4(int(W * s)), W * fx, W * fy)
    return m


def text_block(lines, width_px):
    """lines: list of (text, font_key, rel_height, tracking, gap_after) -> L mask
    fitted to width_px (each line scaled to fit if needed)."""
    rendered = []
    for txt, key, h, tr, gap in lines:
        size = h * width_px
        t = text_mask(txt, key, size, tr)
        if t.width > width_px:
            t = t.resize((int(width_px), max(1, int(t.height * width_px / t.width))), Image.LANCZOS)
        rendered.append((t, gap * width_px))
    H = int(sum(t.height + g for t, g in rendered)) + 2
    m = blank(width_px, H)
    y = 0
    for t, g in rendered:
        m.paste(t, (int((width_px - t.width) / 2), int(y)))
        y += t.height + g
    return m


def barcode(w, h, seed=26):
    rnd = random.Random(seed)
    m = blank(w, h)
    d = ImageDraw.Draw(m)
    x = 0
    while x < w:
        bw = rnd.choice((1, 1, 2, 3)) * max(1, w // 120)
        if rnd.random() < 0.6:
            d.rectangle((x, 0, x + bw - 1, h), fill=255)
        x += bw + max(1, w // 160)
    return m


def planet(size):
    """Ringed planet icon (SPACE CLUB signature)."""
    m = blank(size, size)
    d = ImageDraw.Draw(m)
    c = size / 2
    r = size * 0.22
    d.ellipse((c - r, c - r, c + r, c + r), outline=255, width=max(2, size // 22))
    ring = blank(size, size)
    dr = ImageDraw.Draw(ring)
    dr.ellipse((size * 0.04, c - size * 0.12, size * 0.96, c + size * 0.12), outline=255, width=max(2, size // 26))
    ring = ring.rotate(-18, resample=Image.BICUBIC)
    # hide the ring part behind the planet (upper half inside the disc)
    cut = blank(size, size)
    ImageDraw.Draw(cut).pieslice((c - r * 0.92, c - r * 0.92, c + r * 0.92, c + r * 0.92), 180, 360, fill=255)
    ring = ImageChops.subtract(ring, cut)
    return ImageChops.lighter(m, ring)


def border(w, h, inset, width, dash=None):
    m = blank(w, h)
    d = ImageDraw.Draw(m)
    if dash is None:
        d.rectangle((inset, inset, w - 1 - inset, h - 1 - inset), outline=255, width=width)
        return m
    on, off = dash
    for x0, y0, x1, y1 in ((inset, inset, w - inset, inset), (inset, h - inset, w - inset, h - inset)):
        x = x0
        while x < x1:
            d.line((x, y0, min(x + on, x1), y1), fill=255, width=width)
            x += on + off
    for x0, y0, x1, y1 in ((inset, inset, inset, h - inset), (w - inset, inset, w - inset, h - inset)):
        y = y0
        while y < y1:
            d.line((x0, y, x1, min(y + on, y1)), fill=255, width=width)
            y += on + off
    return m


def label_club(w, h):
    """Woven SPACE CLUB label (wide). Returns ink mask."""
    m = border(w, h, int(h * 0.08), max(2, int(h * 0.025)), dash=(int(h * 0.07), int(h * 0.05)))
    t = text_mask("SPACE CLUB", "display", h * 0.42, 0.14)
    s = t.resize((int(t.width * min(1, (w * 0.62) / t.width)), int(t.height * min(1, (w * 0.62) / t.width))), Image.LANCZOS)
    m = paste_center(m, s, w * 0.56, h * 0.50)
    m = paste_center(m, monogram(int(h * 0.62), False), w * 0.13, h * 0.5)
    return m


def label_tech(w, h):
    """Technical spec label for the right chest."""
    m = border(w, h, int(h * 0.06), max(2, int(h * 0.018)))
    lines = [("SC — SPACE CLUB", "display_xb", 0.105, 0.06, 0.03),
             ("Y2K UNDERGROUND ARCHIVE", "mono", 0.052, 0.04, 0.02),
             ("UGD-026  /  LOT 07  /  0001", "mono_med", 0.048, 0.02, 0.02),
             ("ORBIT SERIES — NOT FOR SALE", "mono_med", 0.040, 0.02, 0.0)]
    tb = text_block(lines, int(w * 0.62))
    m.paste(tb, (int(w * 0.08), int(h * 0.16)), tb)
    m = paste_center(m, planet(int(h * 0.62)), w * 0.83, h * 0.44)
    bc = barcode(int(w * 0.6), int(h * 0.13))
    m.paste(bc, (int(w * 0.08), int(h * 0.76)), bc)
    return m


def label_sleeve(w, h):
    m = border(w, h, int(h * 0.07), max(2, int(h * 0.022)), dash=(int(h * 0.06), int(h * 0.045)))
    m = paste_center(m, monogram(int(h * 0.62), True), w / 2, h * 0.42)
    t = text_mask("SPACE CLUB", "display_xb", h * 0.11, 0.25)
    m = paste_center(m, t, w / 2, h * 0.83)
    return m


def back_header(width_px):
    return text_mask("SC — SPACE CLUB", "display", width_px * 0.075, 0.28)


def back_footer(width_px):
    lines = [("SPACE CLUB", "serif", 0.155, 0.10, 0.065),
             ("UNDERGROUND DIVISION", "display_xb", 0.058, 0.42, 0.03),
             ("EST. 2026", "mono", 0.045, 0.6, 0.0)]
    return text_block(lines, int(width_px))
