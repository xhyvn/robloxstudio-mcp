"""
Texture painter for the SC jacket atlas (numpy + Pillow).

Produces, per colourway:
  basecolor.png  (sRGB)     normal.png (OpenGL, +Y up)
  roughness.png  (linear)   metalness.png (linear)
  back_print_4k.png (RGBA decal for 12_Back_Graphic, hero renders)
AO is baked later in Blender and multiplied in by sc_bake.

All graphics are placed in *pattern space* (studs on the flattened garment
piece) and mapped through the atlas layout, so nothing stretches on the mesh.
"""
from __future__ import annotations

import math
import os
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import sc_geometry as G
import sc_graphics as GX
import sc_layout as LY

COLORWAYS = {
    "A_WashedBlack": dict(main="#171719", sec="#29282B", stripe="#D5D2CF", hood="#171719",
                          hw=(0.46, 0.46, 0.48), hw_name="dark silver"),
    "B_DarkMaroon": dict(main="#4A1726", sec="#29141D", stripe="#B8AEB1", hood="#161517",
                         hw=(0.60, 0.56, 0.50), hw_name="antique silver"),
    "C_DirtyWhite": dict(main="#D1CEC5", sec="#77736F", stripe="#252326", hood="#171719",
                         hw=(0.46, 0.46, 0.48), hw_name="dark silver"),
}
LINING = "#0F0F10"


def hexrgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)])


# ----------------------------------------------------------------------------- noise

def fbm(h, w, seed, base=8, octaves=6, persistence=0.55):
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        n = base * 2 ** o
        g = rng.random((n, n)).astype(np.float32)
        im = Image.fromarray((g * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
        out += amp * (np.asarray(im, np.float32) / 255.0 - 0.5)
        tot += amp
        amp *= persistence
    return out / tot + 0.5


def blur(a, r):
    im = Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(r)), np.float32) / 255.0


# ----------------------------------------------------------------------------- painter

class Atlas:
    def __init__(self, layout, res):
        self.L = layout
        self.res = res
        self.col = np.zeros((res, res, 3), np.float32)
        self.h = np.zeros((res, res), np.float32)  # height for normal map
        self.rough = np.full((res, res), 0.85, np.float32)
        self.metal = np.zeros((res, res), np.float32)
        self.yy, self.xx = np.mgrid[0:res, 0:res].astype(np.float32)

    # mapping
    def px(self, island, u, v):
        U, V = LY.phys_to_uv(self.L, island, u, v)
        return U * self.res, (1 - V) * self.res

    def ppu(self, island):  # pixels per stud
        return self.L["islands"][LY.ALIASES.get(island, island)]["scale"] * self.res

    def rect_px(self, rect, pad=0.006):
        x0, y0, x1, y1 = rect
        return (int(max(0, (x0 - pad) * self.res)), int(max(0, (1 - y1 - pad) * self.res)),
                int(min(self.res, (x1 + pad) * self.res)), int(min(self.res, (1 - y0 + pad) * self.res)))

    def island_slice(self, island):
        x0, y0, x1, y1 = self.rect_px(self.L["islands"][island]["rect"])
        return np.s_[y0:y1, x0:x1]

    def swatch_slice(self, cell):
        x0, y0, x1, y1 = self.rect_px(self.L["swatches"][cell], pad=0.004)
        return np.s_[y0:y1, x0:x1]

    def stamp(self, mask_img, island, u, v, width_studs, color, alpha=1.0, rot=0.0,
              height=0.0, rough=None, distress=None, flip_lr=False):
        """Composite an L-mask graphic centred at pattern coords (u, v)."""
        k = self.ppu(island)
        m = mask_img
        if flip_lr:
            m = m.transpose(Image.FLIP_LEFT_RIGHT)
        wpx = max(2, int(width_studs * k))
        hpx = max(2, int(m.height * wpx / m.width))
        m = m.resize((wpx, hpx), Image.LANCZOS)
        if rot:
            m = m.rotate(rot, expand=True, resample=Image.BICUBIC)
        cx, cy = self.px(island, u, v)
        x0, y0 = int(round(cx - m.width / 2)), int(round(cy - m.height / 2))
        a = np.asarray(m, np.float32) / 255.0 * alpha
        ys, xs = slice(max(0, y0), min(self.res, y0 + m.height)), slice(max(0, x0), min(self.res, x0 + m.width))
        a = a[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
        if distress is not None:
            a = a * distress[ys, xs]
        c = np.asarray(color, np.float32)
        self.col[ys, xs] = self.col[ys, xs] * (1 - a[..., None]) + c * a[..., None]
        self.h[ys, xs] += a * height
        if rough is not None:
            self.rough[ys, xs] = self.rough[ys, xs] * (1 - a) + rough * a
        return (ys, xs, a)


def island_masks(atlas, part_sets):
    """Rasterise UV faces of every island (union of LODs) -> dict of bool masks."""
    res = atlas.res
    imgs = {}
    for parts in part_sets:
        for p in parts.values():
            for isl, uvs in zip(p.islands, p.uvs):
                if isl not in atlas.L["islands"]:
                    continue
                im = imgs.get(isl)
                if im is None:
                    im = imgs[isl] = Image.new("L", (res, res), 0)
                    imgs[isl + "_draw"] = ImageDraw.Draw(im)
                pts = [atlas.px(isl, u, v) for u, v in uvs]
                imgs[isl + "_draw"].polygon(pts, fill=255)
    return {k: np.asarray(v, np.float32) / 255.0 for k, v in imgs.items() if not k.endswith("_draw")}


def edge_band(mask, r_in, r_out):
    """Band between r_in and r_out pixels inside the island border (stitch lines)."""
    b1 = blur(mask, r_in)
    b2 = blur(mask, r_out)
    return np.clip((b1 > 0.92).astype(np.float32) - (b2 > 0.985).astype(np.float32), 0, 1) * mask


# ----------------------------------------------------------------------------- body helpers

class BodyMap:
    """Pattern coordinates on the hero body: (island, u) + world z -> v."""

    def __init__(self, parts_hero):
        P, TH = G.body_grid("hero")
        cols = P.shape[1]
        q = cols // 4
        self.tables = {}
        for isl, icols, anchor in (("front", list(range(3 * q, cols)) + list(range(0, q + 1)), 0),
                                   ("back", list(range(q, 3 * q + 1)), 2 * q)):
            U, V = G.pattern_uv(P, icols, icols.index(anchor))
            if parts_hero["01_Main_Body"].uflip.get(isl):
                U = -U
            Z = P[:, icols, 2]
            j0 = int(np.argmin(Z[:, len(icols) // 2]))  # hem fold row
            self.tables[isl] = (U[j0:], V[j0:], Z[j0:])

    def v_at(self, isl, u, z):
        U, V, Z = self.tables[isl]
        k = int(np.argmin(np.abs(U[U.shape[0] // 2] - u)))
        zc = Z[:, k]
        order = np.argsort(zc)
        return float(np.interp(z, zc[order], V[order, k]))


class SleeveMap:
    def __init__(self, parts_hero):
        rows = G.LOD["hero"]["sleeve_rows"]
        self.s = np.linspace(0, 1, rows + 1)
        self.tables = {}
        for side, isl, name in ((1, "sleeve_L", "02_Left_Sleeve"), (-1, "sleeve_R", "03_Right_Sleeve")):
            _, P, s, phi = G.build_sleeve(side, "hero")
            cols = P.shape[1]
            half = cols // 2
            icols = list(range(half, cols)) + list(range(0, half + 1))
            U, V = G.pattern_uv(P, icols, icols.index(0))
            front = -1.0 if parts_hero[name].uflip.get(isl) else 1.0
            self.tables[isl] = (V[:, icols.index(0)], front, U, V)

    def v_at(self, isl, s):
        return float(np.interp(s, self.s, self.tables[isl][0]))

    def front_sign(self, isl):
        return self.tables[isl][1]


# ----------------------------------------------------------------------------- main painter

def paint(cw_name, layout, parts_hero, parts_game, res, outdir, seed=7, decal_res=4096):
    cw = COLORWAYS[cw_name]
    main, sec, stripe, hood = (hexrgb(cw[k]) for k in ("main", "sec", "stripe", "hood"))
    lining = hexrgb(LINING)
    hw = np.array(cw["hw"], np.float32)
    A = Atlas(layout, res)
    rnd = random.Random(seed)
    os.makedirs(outdir, exist_ok=True)

    masks = island_masks(A, [parts_hero, parts_game])
    body = BodyMap(parts_hero)
    slv = SleeveMap(parts_hero)

    # --- global fabric fields -------------------------------------------------
    n_low = fbm(res, res, seed + 1, base=4, octaves=4)
    n_mid = fbm(res, res, seed + 2, base=24, octaves=4)
    n_hi = fbm(res, res, seed + 3, base=160, octaves=3, persistence=0.7)
    x, y = A.xx, A.yy
    p = 3.4  # twill period (px) ~ 0.013 stud at default density
    twill = 0.5 + 0.5 * np.sin(2 * np.pi * (x + y) / p) * (0.75 + 0.25 * np.sin(2 * np.pi * (x - y) / (p * 2.3)))
    jersey = 0.5 + 0.5 * np.sin(2 * np.pi * x / 2.6) * np.sin(2 * np.pi * y / 3.1)

    def fabric(base, sl, weave, wash=0.10, dirt=0.05):
        c = base[None, None, :] * (1 + wash * (n_low[sl] - 0.5) * 2)[..., None]
        c = c * (1 + 0.05 * (n_mid[sl] - 0.5) * 2)[..., None]
        c = c * (1 + 0.035 * (weave[sl] - 0.5))[..., None]
        # washed-out sun fade: lift dark colours, mute light ones (vintage)
        lum = base.mean()
        fade = smooth(n_low[sl], 0.55, 0.85)[..., None]
        c = c + (0.06 if lum < 0.4 else -0.03) * fade
        c = c * (1 - dirt * smooth(n_mid[sl], 0.6, 0.9))[..., None]
        return np.clip(c, 0, 1)

    # background (bleed for unused space)
    A.col[:] = main
    island_base = {
        "front": (main, twill), "back": (main, twill), "sleeve_L": (main, twill), "sleeve_R": (main, twill),
        "hood_out": (hood, twill), "hood_in": (lining, jersey), "cuff_L": (sec, twill), "cuff_R": (sec, twill),
        "zipper": (sec * 0.55, twill), "patch_club": (sec, twill), "patch_tech": (sec * 0.8, jersey),
        "patch_sleeve": (sec, twill), "facing_L": (main, twill), "facing_R": (main, twill),
    }
    for isl, (base, weave) in island_base.items():
        if isl not in layout["islands"]:
            continue
        sl = A.island_slice(isl)
        A.col[sl] = fabric(base, sl, weave)
        A.h[sl] = 0.35 * weave[sl] + 0.25 * n_hi[sl]
        A.rough[sl] = 0.84 + 0.08 * (n_mid[sl] - 0.5) * 2 + 0.03 * weave[sl]
    for cell, base in (("metal", hw), ("cord", main * 0.5 + 0.02), ("patch_edge", sec), ("lining_solid", lining)):
        sl = A.swatch_slice(cell)
        A.col[sl] = base
        A.rough[sl] = 0.32 if cell == "metal" else 0.8
        A.metal[sl] = 1.0 if cell == "metal" else 0.0
        if cell == "metal":
            A.col[sl] *= (1 + 0.12 * (n_hi[sl] - 0.5))[..., None]
        if cell == "cord":
            A.h[sl] = 0.5 + 0.5 * np.sin(2 * np.pi * (x[sl] * 0.7 + y[sl]) / 5)

    # --- worn edges + topstitching along every pattern piece ------------------
    for isl in ("front", "back", "sleeve_L", "sleeve_R", "hood_out", "cuff_L", "cuff_R"):
        m = masks.get(isl)
        if m is None:
            continue
        k = A.ppu(isl)
        base = hood if isl == "hood_out" else main  # the hood is black in every colourway
        near_edge = np.clip(1 - blur(m, 0.05 * k) * 1.0, 0, 1) * m
        lift = 0.10 if base.mean() < 0.4 else -0.06
        A.col += (lift * smooth(near_edge * (0.6 + 0.8 * n_mid), 0.15, 0.6))[..., None] * m[..., None]
        if isl.startswith("cuff"):
            continue
        band = edge_band(m, 0.018 * k, 0.026 * k)
        dash = ((np.floor((x + y * 0.999) / max(3, 0.018 * k)) % 2) > 0).astype(np.float32)
        st = band * dash
        thread = np.clip(base * 0.75 + 0.18 if base.mean() < 0.4 else base * 0.72, 0, 1)
        A.col = A.col * (1 - st[..., None] * 0.8) + thread * st[..., None] * 0.8
        A.h += st * 0.5 - band * 0.25  # thread raised, seam allowance pressed down

    # --- body: hem channel, prints, symbols ------------------------------------
    print_col = stripe
    crack = smooth(fbm(res, res, seed + 9, base=180, octaves=3, persistence=0.7), 0.33, 0.42) * (0.45 + 0.55 * smooth(fbm(res, res, seed + 19, base=24, octaves=4), 0.30, 0.45))  # screen-print cracking
    distress = np.clip(1 - 0.85 * (1 - crack) - 0.25 * smooth(n_mid, 0.6, 0.8), 0.05, 1)
    soft = 0.65 + 0.35 * distress  # small type stays legible

    for isl in ("front", "back"):
        sl = A.island_slice(isl)
        m = masks[isl]
        k = A.ppu(isl)
        for z in (G.HEM_Z + 0.085, G.HEM_Z + 0.07):
            v = body.v_at(isl, 0.0, z)
            _, py = A.px(isl, 0.0, v)
            yy = int(py)
            line = np.zeros_like(m)
            line[max(0, yy - 1):yy + 1, :] = 1.0
            dash = ((np.floor(x / max(3, 0.018 * k)) % 2) > 0).astype(np.float32)
            line *= m * dash
            A.col = A.col * (1 - line[..., None] * 0.7) + (np.clip(main * 0.7 + 0.2, 0, 1) if main.mean() < 0.4 else main * 0.7) * line[..., None] * 0.7
            A.h += line * 0.4
        # channel shadow above the hem (drawcord tunnel)
        v_top = body.v_at(isl, 0.0, G.HEM_Z + 0.085)
        _, py = A.px(isl, 0.0, v_top)
        ramp = np.clip((y - py) / (0.03 * k), 0, 1) * np.clip((py + 0.08 * k - y) / (0.05 * k), 0, 1)
        A.h += ramp * m * 0.3

    # FRONT graphics ------------------------------------------------------------
    mono = GX.monogram(1024)
    A.stamp(mono, "front", 0.50, body.v_at("front", 0.50, G.design_z(3.71)), 0.30, print_col, 0.95, height=0.25, rough=0.62, distress=soft)
    A.stamp(GX.text_mask("SPACE CLUB", "display_xb", 200, 0.3), "front", 0.50, body.v_at("front", 0.50, G.design_z(3.56)), 0.26, print_col, 0.9, height=0.15, rough=0.65, distress=soft)
    for (u, z, s_) in ((-0.62, 3.84, 0.05), (-0.38, 3.86, 0.035), (0.80, 3.80, 0.04), (0.30, 3.08, 0.03)):
        A.stamp(GX.star4(256), "front", u, body.v_at("front", u, G.design_z(z)), s_, print_col, 0.8, height=0.1, distress=distress)
    A.stamp(GX.text_mask("UNDERGROUND ARCHIVE // 026", "mono", 120, 0.15).convert("L"), "front", -0.55, body.v_at("front", -0.55, G.design_z(2.90)), 0.42, print_col, 0.55, height=0.08, distress=distress)
    A.stamp(GX.text_mask("SC/Y2K", "mono", 120, 0.1), "front", 0.62, body.v_at("front", 0.62, G.design_z(2.90)), 0.13, print_col, 0.5, distress=distress)

    # BACK graphics (also rendered to the 4K decal) -----------------------------
    back_specs = back_graphic_specs(body)

    for spec in back_specs:
        A.stamp(spec["mask"], "back", spec["u"], spec["v"], spec["w"], print_col, spec["a"],
                height=0.3, rough=0.6, distress=distress if spec.get("hard") else soft, rot=spec.get("rot", 0))
    gx0, gy0 = LY.phys_to_uv(layout, "back", -0.95, body.v_at("back", 0, G.design_z(2.81)))
    gx1, gy1 = LY.phys_to_uv(layout, "back", 0.95, body.v_at("back", 0, G.design_z(3.68)))
    layout["back_graphic_uv"] = [gx0, gy0, gx1, gy1]
    render_back_decal(back_specs, layout, print_col, (gx0, gy0, gx1, gy1), decal_res, seed,
                      os.path.join(outdir, "back_print_4k.png"))

    # --- sleeves: three stripes, serials, wear -------------------------------
    for isl in ("sleeve_L", "sleeve_R"):
        m = masks[isl]
        k = A.ppu(isl)
        fs = slv.front_sign(isl)
        for c in (-1, 0, 1):
            uc = c * (G.STRIPE_W + G.STRIPE_GAP)
            x0, _ = A.px(isl, uc - G.STRIPE_W / 2, 0)
            x1, _ = A.px(isl, uc + G.STRIPE_W / 2, 0)
            band = np.clip(np.minimum(x - x0, x1 - x), 0, 1.0) * m
            tape = stripe[None, None, :] * (1 + 0.08 * (n_mid - 0.5))[..., None]
            tape = tape * (1 - 0.12 * smooth(n_low, 0.55, 0.8))[..., None]
            worn = band * (0.82 + 0.18 * crack)
            A.col = A.col * (1 - worn[..., None]) + tape * worn[..., None]
            A.h += band * 0.45
            A.rough = A.rough * (1 - band) + 0.72 * band
            for e in (x0 + 0.008 * k, x1 - 0.008 * k):  # edge stitching on each tape
                line = (np.abs(x - e) < 0.8).astype(np.float32) * m * ((np.floor(y / max(3, 0.018 * k)) % 2) > 0)
                A.col = A.col * (1 - line[..., None] * 0.5) + (stripe * 0.75) * line[..., None] * 0.5
                A.h += line * 0.3
        # printed serial numbers along the front of the sleeve, near the cuff
        txt = GX.text_mask("SC/UGD-026  N°0001  —  SPACE CLUB", "mono", 120, 0.12)
        u = fs * 0.24
        A.stamp(txt, isl, u, slv.v_at(isl, 0.70), 0.75, print_col, 0.75, rot=90, height=0.1, distress=soft)
        A.stamp(GX.star4(256), isl, u, slv.v_at(isl, 0.47), 0.05, print_col, 0.8, distress=distress)
        # scratches / abrasion
        scratches(A, m, rnd, k, main)

    # --- hood: centre back seam, eyelet ring stitch, small emblem -------------
    m = masks["hood_out"]
    k = A.ppu("hood_out")
    cx, _ = A.px("hood_out", 0.0, 0.0)
    seam = (np.abs(x - cx) < 1.2).astype(np.float32) * m
    A.h -= seam * 0.4
    for off in (-0.012 * k, 0.012 * k):
        line = (np.abs(x - cx - off) < 0.8).astype(np.float32) * m * ((np.floor(y / max(3, 0.018 * k)) % 2) > 0)
        A.col = A.col * (1 - line[..., None] * 0.5) + np.clip(hood * 0.8 + 0.15, 0, 1) * line[..., None] * 0.5
        A.h += line * 0.3
    hv = layout["phys_bb"]["hood_out"]
    A.stamp(GX.star4(256), "hood_out", 0.0, hv[1][1] * 0.82, 0.07, print_col, 0.75, distress=distress)

    # --- cuffs: 1x1 rib ----------------------------------------------------------
    for isl in ("cuff_L", "cuff_R"):
        m = masks[isl]
        k = A.ppu(isl)
        per = max(4.0, 0.034 * k)
        rib = 0.5 + 0.5 * np.cos(2 * np.pi * x / per)
        A.h += rib * m * 0.9
        A.col *= (1 - 0.18 * (1 - rib) * m)[..., None]
        A.rough = A.rough * (1 - m) + (0.88 - 0.04 * rib) * m

    # --- zipper tape + teeth -----------------------------------------------------
    m = masks["zipper"]
    k = A.ppu("zipper")
    cx, _ = A.px("zipper", 0.0, 0.0)
    pitch = 0.0145 * k
    teeth = (np.abs(x - cx) < 0.0105 * k) * (np.mod(y, pitch) < pitch * 0.62)
    centreline = (np.abs(x - cx) < 0.0016 * k)
    t = (teeth & ~centreline).astype(np.float32) * m
    A.col = A.col * (1 - t[..., None]) + (hw * (0.85 + 0.25 * n_hi[..., None])) * t[..., None]
    A.metal = np.maximum(A.metal, t)
    A.rough = A.rough * (1 - t) + 0.3 * t
    A.h += t * 1.0
    for e in (0.032, -0.032):
        line = (np.abs(x - cx - e * k) < 0.8).astype(np.float32) * m * ((np.floor(y / max(3, 0.018 * k)) % 2) > 0)
        A.col = A.col * (1 - line[..., None] * 0.6) + (sec * 1.4) * line[..., None] * 0.6

    # --- labels -------------------------------------------------------------------
    for isl, fn, ink, rot in (("patch_club", GX.label_club, stripe, 0), ("patch_tech", GX.label_tech, stripe, 0),
                              ("patch_sleeve", GX.label_sleeve, stripe, 180)):
        I = layout["islands"][isl]
        lo, hi = I["phys_min"], I["phys_max"]
        w, h = hi[0] - lo[0], hi[1] - lo[1]
        art = fn(int(1200), int(1200 * h / w))
        if rot:
            art = art.rotate(rot)
        A.stamp(art, isl, (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, w * 0.98, ink, 0.92, height=0.35, rough=0.7)

    # --- finish -------------------------------------------------------------------
    col = np.clip(A.col, 0, 1)
    save_rgb(col, os.path.join(outdir, "basecolor.png"))
    save_gray(np.clip(A.rough, 0.04, 1), os.path.join(outdir, "roughness.png"))
    save_gray(A.metal, os.path.join(outdir, "metalness.png"))
    nrm = height_to_normal(A.h, strength=2.2)
    save_rgb(nrm, os.path.join(outdir, "normal.png"))
    save_gray(np.clip(0.5 + A.h - blur(np.clip(A.h, 0, 1), 3), 0, 1), os.path.join(outdir, "height.png"))
    return layout


def back_graphic_specs(body):
    # composition heights on the reference block (design_z maps them onto the body);
    # it sits between the hem channel and the hood lying on the upper back
    vb = lambda z: body.v_at("back", 0.0, G.design_z(z))  # noqa: E731
    specs = [
        dict(mask=GX.back_header(1600), u=0.0, v=vb(3.585), w=0.74, a=0.95),
        dict(mask=GX.emblem(2048), u=0.0, v=vb(3.235), w=0.60, a=0.97, hard=True),
        dict(mask=GX.back_footer(1600), u=0.0, v=vb(2.900), w=0.64, a=0.95),
    ]
    for (u, z, s) in ((-0.48, 3.585, 0.045), (0.48, 3.585, 0.045), (-0.62, 3.36, 0.035), (0.64, 3.12, 0.03),
                      (-0.58, 2.99, 0.025), (0.58, 3.44, 0.025)):
        specs.append(dict(mask=GX.star4(256), u=u, v=vb(z), w=s, a=0.9))
    specs.append(dict(mask=GX.text_mask("SC-UGD/026 — ARCHIVE N°0001 — LOT 07", "mono", 120, 0.15), u=-0.86, v=vb(3.22), w=0.52, a=0.6, rot=90))
    specs.append(dict(mask=GX.text_mask("Y2K UNDERGROUND // ORBIT SERIES", "mono", 120, 0.15), u=0.86, v=vb(3.22), w=0.52, a=0.6, rot=-90))
    return specs


def render_back_decal(specs, layout, color, uvrect, res, seed, path):
    """Same artwork as in the atlas, at 4K, for the hero decal mesh."""
    gx0, gy0, gx1, gy1 = uvrect
    aspect = (gy1 - gy0) / (gx1 - gx0)
    W, H = res, int(res * aspect)
    alpha = np.zeros((H, W), np.float32)
    hard = np.zeros((H, W), np.float32)
    k = layout["islands"]["back"]["scale"]
    ppu = W / ((gx1 - gx0) / k)  # decal pixels per stud
    for s in specs:
        m = s["mask"]
        wpx = max(2, int(s["w"] * ppu))
        m = m.resize((wpx, max(2, int(m.height * wpx / m.width))), Image.LANCZOS)
        if s.get("rot"):
            m = m.rotate(s["rot"], expand=True, resample=Image.BICUBIC)
        U, V = LY.phys_to_uv(layout, "back", s["u"], s["v"])
        cx = (U - gx0) / (gx1 - gx0) * W
        cy = (1 - (V - gy0) / (gy1 - gy0)) * H
        x0, y0 = int(cx - m.width / 2), int(cy - m.height / 2)
        a = np.asarray(m, np.float32) / 255.0 * s["a"]
        ys = slice(max(0, y0), min(H, y0 + m.height))
        xs = slice(max(0, x0), min(W, x0 + m.width))
        tgt = hard if s.get("hard") else alpha
        tgt[ys, xs] = np.maximum(tgt[ys, xs], a[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0])
    crack = smooth(fbm(H, W, seed + 9, base=360, octaves=3, persistence=0.7), 0.33, 0.42) * (0.45 + 0.55 * smooth(fbm(H, W, seed + 19, base=24, octaves=5), 0.30, 0.45))
    dist = np.clip(1 - 0.85 * (1 - crack), 0.05, 1)
    alpha = np.maximum(alpha * (0.65 + 0.35 * dist), hard * dist)
    rgba = np.zeros((H, W, 4), np.uint8)
    rgba[..., :3] = (np.clip(color, 0, 1) * 255).astype(np.uint8)
    rgba[..., 3] = (alpha * 255).astype(np.uint8)
    Image.fromarray(rgba, "RGBA").save(path, optimize=True)


def scratches(A, m, rnd, k, main):
    lighten = 0.10 if main.mean() < 0.4 else -0.08
    im = Image.new("L", (A.res, A.res), 0)
    d = ImageDraw.Draw(im)
    ys, xs = np.nonzero(m[::16, ::16])
    if len(xs) == 0:
        return
    for _ in range(60):
        i = rnd.randrange(len(xs))
        x0, y0 = xs[i] * 16, ys[i] * 16
        ang = rnd.uniform(0, math.pi)
        ln = rnd.uniform(0.03, 0.12) * k
        d.line((x0, y0, x0 + ln * math.cos(ang), y0 + ln * math.sin(ang)), fill=rnd.randint(60, 160), width=1)
    s = np.asarray(im.filter(ImageFilter.GaussianBlur(0.6)), np.float32) / 255.0 * m
    A.col += (lighten * s)[..., None]
    A.h -= s * 0.3
    A.rough += s * 0.05


def smooth(a, e0, e1):
    t = np.clip((a - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def height_to_normal(h, strength=2.0):
    hx = np.gradient(h, axis=1)
    hy = np.gradient(h, axis=0)
    nx = -hx * strength
    ny = hy * strength  # image y is down; OpenGL green = +V (up)
    nz = np.ones_like(h)
    l = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx / l, ny / l, nz / l], -1) * 0.5 + 0.5


def save_rgb(a, path):
    Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8), "RGB").save(path, optimize=False)


def save_gray(a, path):
    Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8), "L").save(path)
