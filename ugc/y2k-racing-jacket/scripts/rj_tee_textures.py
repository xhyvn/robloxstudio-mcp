"""
Texture painter for the layered tee (variant "men_tee"): washed black jersey with
cracked grey prints over a white long-sleeve layer. Same atlas / output contract as
rj_textures.paint (basecolor, roughness, metalness, normal, height).

Artwork is original (no brand marks): a four-point sparkle with speed streaks on the
chest, a five-point star with a comet tail on the back, small stars on the white
forearms. All prints are cracked / faded like a worn screen print.
"""
from __future__ import annotations

import math
import os

import numpy as np
from PIL import Image, ImageDraw

import rj_geometry as G
import rj_graphics as GX
from rj_textures import (Atlas, BodyMap, blur, fbm, height_to_normal, hexrgb, island_masks,
                         pattern_coords, save_gray, save_rgb)

COLORWAYS = {
    "Black": dict(black="#18181A", wash="#4A4A4E", white="#E4E2DD", print="#A9A9AC", stain="#B9B6AE"),
}


# ----------------------------------------------------------------------------- artwork

def sparkle_points(cx, cy, r, waist=0.16, rot=0.0):
    """Four-point sparkle: long points on the axes, pinched in between."""
    pts = []
    for k in range(8):
        a = math.radians(rot + 45 * k)
        rr = r if k % 2 == 0 else r * waist
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


def chest_mark(w):
    """Sparkle at the right of a wide panel, three speed streaks trailing to its left."""
    h = int(w * 0.46)
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    cx, cy, r = w * 0.70, h * 0.50, h * 0.47
    d.polygon(sparkle_points(cx, cy, r, 0.17), fill=255)
    for k, (dy, x0, th) in enumerate(((-0.20, 0.10, 0.060), (0.0, 0.02, 0.075), (0.20, 0.14, 0.060))):
        y = cy + dy * h
        t = th * h
        x1 = cx - r * (0.55 if k != 1 else 0.40)
        d.rounded_rectangle([w * x0, y - t / 2, x1, y + t / 2], radius=t / 2, fill=255)
    return m


def back_mark(w):
    """Five-point star, tilted, with a comet tail of three tapering streaks."""
    h = w
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    cx, cy, r = w * 0.60, h * 0.42, w * 0.30
    d.polygon(GX.star5_points(cx, cy, r, inner=0.42, rot=-90 + 14), fill=255)
    # tail toward the lower left, each streak a tapered quad
    ang = math.radians(215)
    ux, uy = math.cos(ang), -math.sin(ang)
    px, py = -uy, ux
    for off, length, th in ((-0.11, 0.42, 0.055), (0.0, 0.55, 0.070), (0.11, 0.38, 0.050)):
        bx, by = cx + px * off * w + ux * r * 0.45, cy + py * off * w + uy * r * 0.45
        ex, ey = bx + ux * length * w, by + uy * length * w
        t = th * w
        d.polygon([(bx + px * t / 2, by + py * t / 2), (ex, ey), (bx - px * t / 2, by - py * t / 2)], fill=255)
    return m


def small_star(size):
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).polygon(GX.star5_points(size / 2, size * 0.53, size * 0.46, inner=0.42), fill=255)
    return m


# ----------------------------------------------------------------------------- painter

def sleeve_front_sign(parts_hero, name, isl):
    return -1.0 if parts_hero[name].uflip.get(isl) else 1.0


def paint(cw_name, layout, parts_hero, parts_game, res, outdir, seed=11):
    cw = COLORWAYS[cw_name]
    black, wash, white, prnt, stain = (hexrgb(cw[k]) for k in ("black", "wash", "white", "print", "stain"))
    A = Atlas(layout, res)
    os.makedirs(outdir, exist_ok=True)
    masks = island_masks(A, [parts_hero, parts_game])
    body = BodyMap(parts_hero)

    n_low = fbm(res, res, seed + 1, base=4, octaves=4)
    n_mid = fbm(res, res, seed + 2, base=20, octaves=4)
    n_hi = fbm(res, res, seed + 3, base=150, octaves=3, persistence=0.7)
    n_crack = fbm(res, res, seed + 4, base=36, octaves=4)
    x, y = A.xx, A.yy
    knit = 0.5 + 0.5 * np.sin(2 * np.pi * x / 2.6) * (0.7 + 0.3 * np.sin(2 * np.pi * y / 3.4))
    # cracked, faded screen print: speckled loss + a network of hairline cracks
    cracks = (np.abs(n_crack - 0.5) > 0.018).astype(np.float32)
    distress = np.clip((n_hi - 0.16) * 4.0, 0, 1) * cracks * (0.80 + 0.20 * n_mid)

    def washed_black(sl):
        """Garment-dyed black: uneven fade, lighter on raised areas, vertical streaks."""
        fade = np.clip((n_low[sl] - 0.42) * 1.6, 0, 1) * 0.55 + 0.25 * np.clip((n_mid[sl] - 0.5) * 2, 0, 1)
        streak = 0.5 + 0.5 * np.sin(2 * np.pi * x[sl] / 37.0 + 3 * n_low[sl])
        f = np.clip(fade * (0.75 + 0.25 * streak), 0, 1)[..., None]
        c = black * (1 - f) + wash * f
        return c * (1 + 0.06 * (knit[sl] - 0.5))[..., None]

    def white_jersey(sl, smudge=0.18):
        s = np.clip((n_low[sl] - 0.55) * 2.2, 0, 1)[..., None] * smudge
        c = white * (1 - s) + stain * s
        return c * (1 + 0.035 * (knit[sl] - 0.5) + 0.02 * (n_hi[sl] - 0.5))[..., None]

    def rib(sl, k):
        return 0.5 + 0.5 * np.cos(2 * np.pi * x[sl] / max(4.0, 0.028 * k))

    A.col[:] = black
    # --- body: washed black, black crew-neck rib, hem topstitch --------------------
    for isl in ("front", "back"):
        sl, U, V = pattern_coords(A, isl)
        z, col = body.z_map(isl, U, V)
        collar = col > 0.0
        C = washed_black(sl)
        r = rib(sl, A.ppu(isl))
        C = np.where(collar[..., None], black * (0.9 + 0.2 * r)[..., None], C)
        hem_st = (np.abs(z - (G.HEM_Z + 0.045)) < 0.0045) & ((np.floor(x[sl] / 6) % 2) > 0)
        C[hem_st] = C[hem_st] * 0.6 + wash * 0.6
        A.col[sl] = np.clip(C, 0, 1)
        A.h[sl] = 0.25 * knit[sl] + 0.2 * (n_low[sl] - 0.5) + np.where(collar, 0.8 * r, 0.0)
        A.rough[sl] = 0.90 + 0.04 * (n_mid[sl] - 0.5)

    # --- black sleeves: washed, white piping down the outer front, topstitched hem ---
    for isl, name in (("sleeve_L", "02_Left_Sleeve"), ("sleeve_R", "03_Right_Sleeve")):
        sl, U, V = pattern_coords(A, isl)
        fs = sleeve_front_sign(parts_hero, name, isl)
        C = washed_black(sl)
        pipe = np.abs(U - fs * 0.24) < 0.012
        pipe &= V > 0.35  # from below the shoulder (the root is hidden in the body)
        C[pipe] = white * (0.85 + 0.15 * distress[sl][pipe])[..., None]
        A.col[sl] = np.clip(C, 0, 1)
        A.h[sl] = 0.25 * knit[sl] + 0.2 * (n_low[sl] - 0.5) + 0.4 * pipe
        A.rough[sl] = 0.90

    # --- white layer: sleeves, cuffs, neckline, hem band -----------------------------
    for isl in ("isleeve_L", "isleeve_R", "hem_layer", "collar_lining"):
        if isl not in layout["islands"]:
            continue
        sl = A.island_slice(isl)
        A.col[sl] = np.clip(white_jersey(sl), 0, 1)
        A.h[sl] = 0.25 * knit[sl] + 0.15 * (n_low[sl] - 0.5)
        A.rough[sl] = 0.88
    for isl in ("cuff_L", "cuff_R"):
        sl = A.island_slice(isl)
        r = rib(sl, A.ppu(isl))
        A.col[sl] = np.clip(white_jersey(sl, 0.10) * (0.88 + 0.12 * r)[..., None], 0, 1)
        A.h[sl] = 0.9 * r
        A.rough[sl] = 0.9
    sl = A.island_slice("collar_lining")
    r = rib(sl, A.ppu("collar_lining"))
    A.col[sl] = A.col[sl] * (0.9 + 0.1 * r)[..., None]
    A.h[sl] = 0.8 * r

    # --- prints ------------------------------------------------------------------------
    def print_(mask, isl, u, v, width, color, rot=0.0, alpha=0.92):
        ys, xs, a = A.stamp(mask, isl, u, v, width, color, alpha, rot=rot, height=0.0,
                            rough=0.72, distress=distress)
        A.h[ys, xs] += a * 0.35

    vb = lambda u, z: body.v_at("front", u, z)  # noqa: E731
    vbk = lambda u, z: body.v_at("back", u, z)  # noqa: E731
    # chest: big sparkle with speed streaks across the chest, small sparkle up on the wearer's right
    print_(chest_mark(1400), "front", 0.04, vb(0.04, 3.38), 1.40, prnt)
    spk = Image.new("L", (400, 400), 0)
    ImageDraw.Draw(spk).polygon(sparkle_points(200, 200, 190, 0.17), fill=255)
    print_(spk, "front", 0.42, vb(0.42, 3.82), 0.13, prnt)
    # back: large star with comet tail
    print_(back_mark(1400), "back", 0.0, vbk(0.0, 3.30), 1.45, prnt)
    # white forearms: small grey stars on the outer forearm (the ref's arm print)
    for isl in ("isleeve_L", "isleeve_R"):
        I = layout["islands"][isl]
        v0, v1 = I["phys_min"][1], I["phys_max"][1]
        for f, wdt, rot in ((0.55, 0.30, 12), (0.80, 0.17, -8)):
            print_(small_star(400), isl, 0.0, v0 + f * (v1 - v0), wdt, prnt * 0.85, rot=rot, alpha=0.85)

    # --- finish ----------------------------------------------------------------------
    for cell, base in (("metal", hexrgb("#B7B7B7")), ("cord", black * 1.3), ("patch_edge", white * 0.9)):
        s2 = A.swatch_slice(cell)
        A.col[s2] = base
        A.rough[s2] = 0.8
    col = np.clip(A.col, 0, 1)
    save_rgb(col, os.path.join(outdir, "basecolor.png"))
    save_gray(np.clip(A.rough, 0.04, 1), os.path.join(outdir, "roughness.png"))
    save_gray(A.metal, os.path.join(outdir, "metalness.png"))
    nrm = height_to_normal(A.h, strength=2.0)
    save_rgb(nrm, os.path.join(outdir, "normal.png"))
    save_gray(np.clip(0.5 + A.h - blur(np.clip(A.h, 0, 1), 3), 0, 1), os.path.join(outdir, "height.png"))
    return layout
