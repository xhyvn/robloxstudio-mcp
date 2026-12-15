"""
Original racing graphics for the Y2K racing jacket (no third-party logos or
trademarks; all wording is fictional).

Every function returns an L mask (255 = ink) or a dict of masks, one per colour /
embroidery layer; the texture painter tints, embosses and places them.
  * star5()            – five-point racing star (fill + contour for two-tone embroidery)
  * shield()           – fictional "02" crest: shield, border, inner monogram
  * checker()          – checkered-flag patch artwork
  * varsity()          – varsity letter with a double outline
  * chevrons()         – stacked racing arrows
  * sleeve_line()      – sleeve typography with stars
  * chest_script()     – small slanted script line
  * back_title() etc.  – back print
"""
from __future__ import annotations

import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

FONTS = {
    "serif": "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
    "script": "/usr/share/fonts/truetype/freefont/FreeSerifBoldItalic.ttf",
    "display_it": "/usr/share/fonts/opentype/inter/InterDisplay-BlackItalic.otf",
    "display_xbit": "/usr/share/fonts/opentype/inter/InterDisplay-ExtraBoldItalic.otf",
    "display": "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf",
    "sans": "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
    "mono": "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf",
}

TITLE = "FULL THROTTLE"
DEPT = "RACING DEPT."
NUMBER = "02"
SCRIPT = "built for the fast lane"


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
    pad = int(size * 0.3) + 2 * stroke + 4  # italic overhang
    m = blank(total + 2 * pad, asc + desc + 2 * stroke + 4)
    d = ImageDraw.Draw(m)
    x = pad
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


def _odd(n):
    n = max(1, int(n))
    return n + 1 if n % 2 == 0 else n


def grow(mask, px):
    return mask.filter(ImageFilter.MaxFilter(_odd(2 * px + 1)))


def shrink(mask, px):
    return mask.filter(ImageFilter.MinFilter(_odd(2 * px + 1)))


def contour(mask, gap, width):
    """Outline ring around `mask`, `gap` px away, `width` px wide."""
    return ImageChops.subtract(grow(mask, gap + width), grow(mask, gap))


def fit(mask, w, h=None):
    """Scale mask to width w (and at most height h), keeping aspect."""
    k = w / mask.width
    if h is not None:
        k = min(k, h / mask.height)
    return mask.resize((max(1, int(mask.width * k)), max(1, int(mask.height * k))), Image.LANCZOS)


# ----------------------------------------------------------------------------- shapes

def star5_points(cx, cy, r, inner=0.40, rot=-90.0):
    pts = []
    for k in range(10):
        a = math.radians(rot + 36 * k)
        rr = r if k % 2 == 0 else r * inner
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


def star5(size, inner=0.40, outline=0.0):
    """Five-point star. outline > 0: returns (fill, contour) for two-tone embroidery."""
    m = blank(size, size)
    pad = size * (0.06 + outline)
    ImageDraw.Draw(m).polygon(star5_points(size / 2, size / 2 + size * 0.04, size / 2 - pad, inner), fill=255)
    if outline <= 0:
        return m
    return m, contour(m, 0, int(size * outline))


def shield(w, h):
    """Fictional crest: red shield, off-white border, '02' monogram + small star.
    Returns {'fill', 'border', 'ink'} masks (all w x h)."""
    def outline_pts(inset):
        x0, x1 = inset, w - inset
        y0 = inset
        top = [(x0, y0 + h * 0.06), (w * 0.5, y0), (x1, y0 + h * 0.06)]
        side = h * 0.52
        right = [(x1, y0 + side)]
        bottom = []
        for t in [i / 12 for i in range(13)]:  # curved point
            a = t * math.pi / 2
            bottom.append((w * 0.5 + (x1 - w * 0.5) * math.cos(a), y0 + side + (h - inset - y0 - side) * math.sin(a)))
        left = [(w - x, y) for x, y in reversed(bottom)]
        return top + right + bottom[1:] + left[1:] + [(x0, y0 + side)]

    outer = blank(w, h)
    ImageDraw.Draw(outer).polygon(outline_pts(w * 0.02), fill=255)
    inner = blank(w, h)
    ImageDraw.Draw(inner).polygon(outline_pts(w * 0.11), fill=255)
    border = ImageChops.subtract(outer, inner)
    ink = blank(w, h)
    num = fit(text_mask(NUMBER, "serif", h * 0.5, 0.02), w * 0.58, h * 0.40)
    ink = paste_center(ink, num, w * 0.5, h * 0.50)
    ink = paste_center(ink, star5(int(w * 0.20)), w * 0.5, h * 0.20)
    bar = blank(w, h)
    ImageDraw.Draw(bar).rectangle((w * 0.24, h * 0.73, w * 0.76, h * 0.765), fill=255)
    ink = ImageChops.lighter(ink, ImageChops.multiply(bar, inner))
    return {"fill": inner, "border": border, "ink": ImageChops.multiply(ink, inner)}


def checker(w, h, nx=8, ny=5):
    """Checkered flag: returns {'black', 'white', 'border'} masks."""
    bw = int(w * 0.07)
    black = blank(w, h)
    d = ImageDraw.Draw(black)
    x0, y0, x1, y1 = bw, bw, w - bw, h - bw
    cw, ch = (x1 - x0) / nx, (y1 - y0) / ny
    for j in range(ny):
        for i in range(nx):
            if (i + j) % 2 == 0:
                d.rectangle((x0 + i * cw, y0 + j * ch, x0 + (i + 1) * cw - 1, y0 + (j + 1) * ch - 1), fill=255)
    # small off-white tag in the middle with the race number
    tag = blank(w, h)
    tw, th = w * 0.34, h * 0.36
    ImageDraw.Draw(tag).rounded_rectangle((w / 2 - tw / 2, h / 2 - th / 2, w / 2 + tw / 2, h / 2 + th / 2),
                                          radius=int(th * 0.18), fill=255)
    black = ImageChops.subtract(black, grow(tag, max(1, int(h * 0.03))))
    num = fit(text_mask(NUMBER, "display_it", th * 0.9), tw * 0.7, th * 0.75)
    black = paste_center(black, num, w / 2, h / 2)
    border = blank(w, h)
    ImageDraw.Draw(border).rectangle((0, 0, w - 1, h - 1), outline=255, width=bw)
    full = blank(w, h)
    ImageDraw.Draw(full).rectangle((0, 0, w - 1, h - 1), fill=255)
    white = ImageChops.subtract(ImageChops.subtract(full, border), black)
    return {"black": black, "white": white, "border": border}


def varsity(letter, size):
    """Varsity letter: {'fill', 'inner', 'outer'} (fill, first and second contour)."""
    body = text_mask(letter, "serif", size, 0)
    pad = int(size * 0.16)
    m = blank(body.width + 2 * pad, body.height + 2 * pad)
    m.paste(body, (pad, pad))
    inner = contour(m, 0, int(size * 0.045))
    outer = contour(m, int(size * 0.045), int(size * 0.035))
    return {"fill": m, "inner": inner, "outer": outer}


def chevrons(w, h, n=3, thick=0.16):
    """n stacked arrow chevrons pointing down (towards +y)."""
    m = blank(w, h)
    d = ImageDraw.Draw(m)
    step = h / n
    t = step * thick * 2.2
    for i in range(n):
        y = i * step
        d.polygon([(0, y), (w / 2, y + step * 0.62), (w, y), (w, y + t), (w / 2, y + step * 0.62 + t), (0, y + t)],
                  fill=255)
    return m


def sleeve_line(height_px):
    """'★ FULL THROTTLE ★ RACING DEPT. ★' along the sleeve (horizontal; the painter
    rotates it)."""
    h = int(height_px)
    t1 = text_mask(TITLE, "display_it", h, 0.10)
    t2 = text_mask(DEPT, "display_xbit", h * 0.62, 0.16)
    s = star5(int(h * 0.95))
    gap = int(h * 0.45)
    parts = [s, t1, s, t2, s]
    W = sum(p.width for p in parts) + gap * (len(parts) - 1)
    H = max(p.height for p in parts)
    m = blank(W, H)
    x = 0
    for p in parts:
        m.paste(p, (x, int((H - p.height) / 2)))
        x += p.width + gap
    return m


def chest_script(height_px):
    return text_mask(SCRIPT, "script", height_px, 0.0)


def back_title(width_px):
    return fit(text_mask(TITLE, "display_it", width_px * 0.2, 0.04), width_px)


def back_sub(width_px):
    return fit(text_mask("%s  —  EST. 2002  —  No. %s" % (DEPT, NUMBER), "display_xbit", width_px * 0.1, 0.22), width_px)
