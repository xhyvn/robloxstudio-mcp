"""
Texture painter for the racing jacket atlas (numpy + Pillow).

Produces, per colourway:
  basecolor.png  (sRGB)     normal.png (OpenGL, +Y up)
  roughness.png  (linear)   metalness.png (linear)   height.png
AO is baked later in Blender and multiplied into the Roblox colour map.

All graphics are placed in *pattern space* (studs on the flattened garment
piece) and mapped through the atlas layout, so nothing stretches on the mesh.
"""
from __future__ import annotations

import math
import os
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import rj_geometry as G
import rj_graphics as GX
import rj_layout as LY

COLORWAYS = {
    "Burgundy": dict(burg="#791F32", black="#151519", offw="#E9E7E2", red="#B9283D", silver="#B7B7B7"),
}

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

        self.neck_row = len(G.body_rows("hero")) - 1 - j0  # first collar row in the tables

    def v_at(self, isl, u, z):
        U, V, Z = self.tables[isl]
        k = int(np.argmin(np.abs(U[U.shape[0] // 2] - u)))
        zc = Z[:, k]
        order = np.argsort(zc)
        return float(np.interp(z, zc[order], V[order, k]))

    def z_map(self, isl, Up, Vp):
        """Per-pixel body height z and collar fraction (0 below the neckline seam,
        0..1 up the collar) from pattern coordinates."""
        U, V, Z = self.tables[isl]
        um = U[U.shape[0] // 2]
        order = np.argsort(um)
        k = order[np.clip(np.searchsorted(um[order], Up), 0, len(um) - 1)]
        z = np.zeros_like(Up)
        col = np.zeros_like(Up)
        nr = self.neck_row
        for kk in np.unique(k):
            m = k == kk
            z[m] = np.interp(Vp[m], V[:, kk], Z[:, kk])
            v0, v1 = V[nr, kk], V[-1, kk]
            col[m] = np.clip((Vp[m] - v0) / max(v1 - v0, 1e-6), -1, 1)
        return z, col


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

    def s_map(self, isl, Vp):
        return np.interp(Vp, self.tables[isl][0], self.s)

    def front_sign(self, isl):
        return self.tables[isl][1]


# ----------------------------------------------------------------------------- main painter

def pattern_coords(A, isl):
    """Pattern coordinates (u, v) of every pixel in the island's slice."""
    sl = A.island_slice(isl)
    I = A.L["islands"][isl]
    k = I["scale"] * A.res
    X, Y = A.xx[sl], A.yy[sl]
    U = (X - I["rect"][0] * A.res) / k + I["phys_min"][0]
    V = ((A.res - Y) - I["rect"][1] * A.res) / k + I["phys_min"][1]
    return sl, U, V


# colour-block heights on the body (design units, garment z)
Z_OFFW = 3.555      # top of the burgundy / bottom of the off-white chest panel
PIPE_W = 0.026      # black piping between them
Z_STRIPE, STRIPE_H = 3.20, 0.058  # off-white racing stripe across the body
Z_BAND = G.HEM_Z + 0.16  # top of the waistband


def yoke_z(isl, au):
    """Black raglan yoke: starts just under the collar seam at centre front/back and
    runs down to the sleeve's black top panel at the side."""
    top = 4.06 if isl == "front" else 4.17
    return top - (top - 3.74) * G.smoothstep(0.22, 1.05, au)


SLEEVE_PANEL = 0.55  # half-width (pattern u, around the arm) of the black sleeve panel
SLEEVE_PANEL_FWD = 0.14  # panel centre turned this far (u) toward the front of the arm


def sleeve_panel_w(s):
    # all black at the root, where the sleeve meets the black shoulder yoke (no seam
    # line between two colours on the shoulder), narrowing into the outer panel
    return (SLEEVE_PANEL - 0.22 * G.smoothstep(0.60, 0.88, s)
            + 0.60 * (1.0 - G.smoothstep(0.10, 0.24, s)))


def paint(cw_name, layout, parts_hero, parts_game, res, outdir, seed=7, decal_res=None):
    cw = COLORWAYS[cw_name]
    burg, black, offw, red, silver = (hexrgb(cw[k]) for k in ("burg", "black", "offw", "red", "silver"))
    A = Atlas(layout, res)
    os.makedirs(outdir, exist_ok=True)

    masks = island_masks(A, [parts_hero, parts_game])
    body = BodyMap(parts_hero)
    slv = SleeveMap(parts_hero)

    n_low = fbm(res, res, seed + 1, base=4, octaves=4)
    n_mid = fbm(res, res, seed + 2, base=24, octaves=4)
    n_hi = fbm(res, res, seed + 3, base=160, octaves=3, persistence=0.7)
    x, y = A.xx, A.yy
    p = 3.0  # fine polyester twill (px)
    twill = 0.5 + 0.5 * np.sin(2 * np.pi * (x + y) / p) * (0.75 + 0.25 * np.sin(2 * np.pi * (x - y) / (p * 2.3)))
    nylon = 0.5 + 0.5 * np.sin(2 * np.pi * x / 2.2) * np.sin(2 * np.pi * y / 2.2)  # ripstop-like grid
    sat = 0.5 + 0.5 * np.sin(2 * np.pi * (x * 0.8 - y * 0.6) / 2.4)  # satin-stitch direction

    A.col[:] = burg
    region = {}  # island -> dict of named bool maps (slice-shaped)

    def fabric(c, sl, weave, amount=0.05):
        out = c * (1 + amount * (n_low[sl] - 0.5) * 2)[..., None]
        out = out * (1 + 0.03 * (n_mid[sl] - 0.5) * 2)[..., None]
        return np.clip(out * (1 + 0.04 * (weave[sl] - 0.5))[..., None], 0, 1)

    # --- body: colour blocks ----------------------------------------------------
    for isl in ("front", "back"):
        sl, U, V = pattern_coords(A, isl)
        m = masks[isl][sl] > 0.5
        z, col = body.z_map(isl, U, V)
        au = np.abs(U)
        collar = col > 0.0
        yoke = (z > yoke_z(isl, au)) & ~collar
        offw_p = (z > Z_OFFW) & ~yoke & ~collar
        pipe = (z > Z_OFFW - PIPE_W) & (z <= Z_OFFW)
        stripe = np.abs(z - Z_STRIPE) < STRIPE_H / 2
        band_pipe = (z > Z_BAND) & (z < Z_BAND + 0.016)
        band = z <= Z_BAND
        C = np.broadcast_to(burg, U.shape + (3,)).copy()
        C[band] = burg * 0.9
        for mm, c in ((stripe, offw), (pipe, black), (band_pipe, black), (offw_p, offw), (yoke, black), (collar, black)):
            C[mm] = c
        A.col[sl] = fabric(C, sl, twill)
        A.h[sl] = 0.30 * twill[sl] + 0.20 * n_hi[sl] + 0.25 * (n_low[sl] - 0.5)
        A.rough[sl] = 0.82 + 0.06 * (n_mid[sl] - 0.5) * 2
        # collar: 2x2 rib knit, standing up
        rib = 0.5 + 0.5 * np.cos(2 * np.pi * x[sl] / max(4.0, 0.03 * A.ppu(isl)))
        A.h[sl] = np.where(collar, 0.9 * rib, A.h[sl])
        A.col[sl] = np.where(collar[..., None], A.col[sl] * (1 - 0.22 * (1 - rib))[..., None], A.col[sl])
        A.rough[sl] = np.where(collar, 0.88, A.rough[sl])
        region[isl] = dict(sl=sl, m=m, z=z, U=U, collar=collar,
                           blocks=[offw_p | yoke, band])  # narrow stripe / piping: no topstitch

    # --- sleeves: black outer panel on burgundy ---------------------------------
    for isl in ("sleeve_L", "sleeve_R"):
        sl, U, V = pattern_coords(A, isl)
        s_ = slv.s_map(isl, V)
        w = sleeve_panel_w(s_)
        Uc = U - slv.front_sign(isl) * SLEEVE_PANEL_FWD
        panel = np.abs(Uc) < w
        pipe = np.abs(np.abs(Uc) - w) < 0.008
        pin = np.abs(np.abs(Uc) - (w - 0.035)) < 0.0045
        C = np.broadcast_to(burg, U.shape + (3,)).copy()
        C[panel] = black
        C[pipe | pin] = offw
        A.col[sl] = fabric(C, sl, nylon, 0.04)
        A.h[sl] = 0.20 * nylon[sl] + 0.15 * n_hi[sl] + 0.35 * (n_low[sl] - 0.5) + 0.5 * pipe
        A.rough[sl] = 0.52 + 0.06 * (n_mid[sl] - 0.5) * 2  # slightly glossy technical nylon
        region[isl] = dict(sl=sl, U=U, s=s_, blocks=[panel])

    # --- cuffs: black rib with a burgundy band ------------------------------------
    for isl in ("cuff_L", "cuff_R"):
        sl, U, V = pattern_coords(A, isl)
        k = A.ppu(isl)
        band = (V > 0.10) & (V < 0.15)
        C = np.broadcast_to(black, U.shape + (3,)).copy()
        C[band] = burg
        rib = 0.5 + 0.5 * np.cos(2 * np.pi * x[sl] / max(4.0, 0.03 * k))
        A.col[sl] = fabric(C, sl, twill) * (1 - 0.2 * (1 - rib))[..., None]
        A.h[sl] = 0.9 * rib
        A.rough[sl] = 0.88

    # --- straps, facings, zipper tape, swatches ------------------------------------
    # facings: burgundy behind the closed zip; worn open they continue the black collar
    # and yoke down the front edges (and line the collar)
    fc = black if G.OPEN else burg
    for isl, c, r in (("strap_L", black, 0.7), ("strap_R", black, 0.7), ("facing_L", fc, 0.85),
                      ("facing_R", fc, 0.85), ("zipper", black, 0.75), ("collar_lining", black, 0.88)):
        if isl not in layout["islands"]:
            continue
        sl = A.island_slice(isl)
        A.col[sl] = fabric(np.broadcast_to(c, A.col[sl].shape).copy(), sl, twill)
        A.h[sl] = 0.3 * twill[sl]
        A.rough[sl] = r
    for cell, base in (("metal", silver), ("cord", black * 1.3), ("patch_edge", offw * 0.9)):
        sl = A.swatch_slice(cell)
        A.col[sl] = base
        A.rough[sl] = 0.28 if cell == "metal" else 0.8
        A.metal[sl] = 1.0 if cell == "metal" else 0.0
        if cell == "metal":
            A.col[sl] *= (1 + 0.10 * (n_hi[sl] - 0.5))[..., None]
        if cell == "cord":
            A.h[sl] = 0.5 + 0.5 * np.sin(2 * np.pi * (x[sl] * 0.7 + y[sl]) / 5)

    # --- seams: topstitching along every colour block and pattern edge -------------
    def stitch(mask_full, isl, thread, r0=0.010, r1=0.016, strength=0.75, along=None):
        """Topstitch inside the edge of mask_full; along='x' / 'y': dashes for seams
        running across / down the island (diagonal dashes for mixed edges)."""
        k = A.ppu(isl)
        band = edge_band(mask_full, r0 * k, r1 * k)
        coord = {"x": x, "y": y}.get(along, x + y * 0.999)
        dash = ((np.floor(coord / max(3, 0.016 * k)) % 2) > 0).astype(np.float32)
        st = band * dash
        A.col[:] = A.col * (1 - st[..., None] * strength) + thread * st[..., None] * strength
        A.h[:] += st * 0.5 - band * 0.25

    for isl, R in region.items():
        sl = R["sl"]
        for blk in R["blocks"]:
            full = np.zeros((res, res), np.float32)
            full[sl] = blk.astype(np.float32)
            full *= masks[isl]
            stitch(full, isl, np.array([0.13, 0.12, 0.13]), r0=0.011, r1=0.0135, strength=0.5,
                   along="y" if isl.startswith("sleeve") else "x")
        stitch(masks[isl], isl, np.array([0.12, 0.11, 0.12]), 0.012, 0.018, 0.6)

    # --- embroidery helpers ----------------------------------------------------------
    def embroider(mask, isl, u, v, width, color, rot=0.0, height=0.7, rough=0.55):
        ys, xs, a = A.stamp(mask, isl, u, v, width, color, 1.0, rot=rot, height=0.0)
        rip = sat[ys, xs]
        A.col[ys, xs] *= (1 - 0.10 * a * (1 - rip))[..., None]
        A.h[ys, xs] += a * (height + 0.25 * rip)
        A.rough[ys, xs] = A.rough[ys, xs] * (1 - a) + rough * a
        # thread edge shadow (satin border)
        ring = np.clip(blur(a, 1.2) - a, 0, 1)
        A.col[ys, xs] *= (1 - 0.25 * ring)[..., None]

    vb = lambda u, z: body.v_at("front", u, z)  # noqa: E731

    # star across the off-white / burgundy line, wearer's right chest (as in the reference)
    st_fill, st_line = GX.star5(1024, outline=0.05)
    u_s, z_s = -0.50, Z_OFFW + 0.02
    embroider(st_line, "front", u_s, vb(u_s, z_s), 0.44, offw, height=0.6)
    embroider(st_fill, "front", u_s, vb(u_s, z_s), 0.44, red, height=0.8)
    # crest on the wearer's left chest
    sh = GX.shield(600, 700)
    u_c, z_c = 0.46, 3.86
    for key, c in (("fill", red), ("border", offw), ("ink", offw)):
        embroider(sh[key], "front", u_c, vb(u_c, z_c), 0.20, c, height=0.6 if key == "fill" else 0.9)
    # script line under the crest, just above the piping
    u_t = 0.46 if G.OPEN else 0.40  # open: clear of the turned-back front edge
    A.stamp(GX.chest_script(220), "front", u_t, vb(u_t, Z_OFFW + 0.10), 0.46, black * 1.2, 0.95,
            height=0.35, rough=0.6)
    # varsity letter on the wearer's left, level with the checkered patch
    vs = GX.varsity("A", 900)
    u_a, z_a = 0.46, G.design_z(G.PATCH_CHECK["z"])
    for key, c in (("outer", black), ("inner", offw), ("fill", black * 1.15)):
        embroider(vs[key], "front", u_a, vb(u_a, z_a), 0.30, c, height=0.9 if key == "fill" else 0.7, rough=0.8)

    # --- back print -----------------------------------------------------------------
    vbk = lambda u, z: body.v_at("back", u, z)  # noqa: E731
    A.stamp(GX.back_title(2000), "back", 0.0, vbk(0.0, 3.385), 1.10, offw, 0.96, height=0.35, rough=0.62)
    A.stamp(GX.back_sub(2000), "back", 0.0, vbk(0.0, 3.07), 0.80, offw, 0.92, height=0.25, rough=0.62)
    bs_fill, bs_line = GX.star5(1024, outline=0.05)
    embroider(bs_line, "back", 0.0, vbk(0.0, 3.86), 0.36, black, height=0.5)
    embroider(bs_fill, "back", 0.0, vbk(0.0, 3.86), 0.36, red, height=0.8)
    for uu in (-0.55, 0.55):
        A.stamp(GX.star5(256), "back", uu, vbk(uu, 3.07), 0.07, offw, 0.95, height=0.2)

    # --- sleeve typography, arrows, stars --------------------------------------------
    for isl in ("sleeve_L", "sleeve_R"):
        line = GX.sleeve_line(160)
        rot = 90 if isl == "sleeve_L" else -90
        uc = slv.front_sign(isl) * SLEEVE_PANEL_FWD
        A.stamp(line, isl, uc, slv.v_at(isl, 0.40), 0.95, offw, 0.95, rot=rot, height=0.3, rough=0.5)
        chev = GX.chevrons(300, 300, 3)
        if rot == 90:
            chev = chev.transpose(Image.FLIP_TOP_BOTTOM)
        A.stamp(chev, isl, uc, slv.v_at(isl, 0.79), 0.26, offw, 0.95, height=0.3, rough=0.5)
        A.stamp(GX.star5(256), isl, uc, slv.v_at(isl, 0.20), 0.09, offw, 0.95, height=0.2)

    # --- checkered patch ---------------------------------------------------------------
    I = layout["islands"]["patch_check"]
    lo, hi = I["phys_min"], I["phys_max"]
    w, h = hi[0] - lo[0], hi[1] - lo[1]
    art = GX.checker(1200, int(1200 * h / w))
    sl = A.island_slice("patch_check")
    A.col[sl] = offw
    A.rough[sl] = 0.7
    cu, cv = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    A.stamp(art["black"], "patch_check", cu, cv, w, black, 1.0, height=0.5)
    A.stamp(art["border"], "patch_check", cu, cv, w, black, 1.0, height=0.6)
    A.h[sl] += 0.25 * sat[sl]

    # --- straps: edge stitching -----------------------------------------------------------
    for isl in ("strap_L", "strap_R"):
        stitch(masks[isl], isl, offw * 0.85, 0.008, 0.012, 0.7)

    # --- zipper teeth on the tape -----------------------------------------------------------
    m = masks["zipper"]
    k = A.ppu("zipper")
    cx, _ = A.px("zipper", 0.0, 0.0)
    pitch = 0.0145 * k
    teeth = (np.abs(x - cx) < 0.0105 * k) * (np.mod(y, pitch) < pitch * 0.62)
    centreline = (np.abs(x - cx) < 0.0016 * k)
    t = (teeth & ~centreline).astype(np.float32) * m
    A.col = A.col * (1 - t[..., None]) + (silver * (0.85 + 0.25 * n_hi[..., None])) * t[..., None]
    A.metal = np.maximum(A.metal, t)
    A.rough = A.rough * (1 - t) + 0.28 * t
    A.h += t * 1.0

    # --- finish ------------------------------------------------------------------------------
    col = np.clip(A.col, 0, 1)
    save_rgb(col, os.path.join(outdir, "basecolor.png"))
    save_gray(np.clip(A.rough, 0.04, 1), os.path.join(outdir, "roughness.png"))
    save_gray(A.metal, os.path.join(outdir, "metalness.png"))
    nrm = height_to_normal(A.h, strength=2.0)
    save_rgb(nrm, os.path.join(outdir, "normal.png"))
    save_gray(np.clip(0.5 + A.h - blur(np.clip(A.h, 0, 1), 3), 0, 1), os.path.join(outdir, "height.png"))
    return layout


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
