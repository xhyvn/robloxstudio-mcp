"""SHADOW VELOCITY - surface design as functions of the garment's design
position P0 (studs), its panel-planar coords (u, v) and panel id.

Returns PBR channels: albedo (sRGB), roughness, metallic and a height field
(studs) that becomes the tangent-space normal map. Everything is analytic,
so the same functions drive the 3D texture atlas AND the classic 2D template.

Design language (original, no third-party marks):
  * "Velocity yoke": black technical mesh over the shoulders, ending in a
    swept chevron at the chest, outlined by a silver cord piping + a thin
    silver pin-line.
  * Silver-grey mesh side panels that sweep forward toward the cropped hem,
    edged with a white contrast piping.
  * White rib hem band, white crew-neck binding, silver sleeve bands and a
    white under-sleeve layer that peeks out of the short sleeve.
  * "Split-prism" emblem: a forward-leaning diamond split in two - the rear
    half drawn as an outline (the shadow), the front half solid (velocity).
"""
import numpy as np
from sv_params import *

F = PANEL


def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def lerp(a, b, t):
    return a + (b - a) * t[..., None] if a.ndim == 2 else a + (b - a) * t


# ---------------------------------------------------------------- curves ----
def zb_front(ax):
    """Yoke boundary on the front: chevron dip at the sternum, rising over
    the collarbone, then sweeping down toward the sleeve end."""
    a = 3.52 + 0.28 * np.sin(0.5 * np.pi * np.clip(ax / 1.15, 0, 1))
    b = 3.80 - 0.22 * np.clip((ax - 1.15) / 0.99, 0, None) ** 1.5
    return np.where(ax <= 1.15, a, b)


ZB_BACK_LIFT = 0.10


def _slope(fn, x, h=1e-3):
    return (fn(x + h) - fn(x - h)) / (2 * h)


def xs_side(z):
    """Side-panel front edge: sweeps from the armpit forward toward the hem."""
    t = np.clip((Z_SLV - z) / (Z_SLV - Z_HEM), 0, 1)
    below = 0.96 - 0.46 * t ** 1.5
    above = 0.96 + 0.6 * np.clip(z - Z_SLV, 0, None)  # taper to a point
    return np.where(z <= Z_SLV, below, above)


# --------------------------------------------------------------- emblem -----
EMB = dict(L=(-0.23, 0.0), T=(0.03, 0.14), R=(0.23, 0.0), B=(-0.03, -0.14))


def _edge(px, py, a, b):
    ex, ey = b[0] - a[0], b[1] - a[1]
    l = np.hypot(ex, ey)
    return (px - a[0]) * (ey / l) + (py - a[1]) * (-ex / l)  # >0 outside (CCW poly)


def emblem(u, v, scale, aa):
    """Returns (ink mask, patch mask, raised height 0..1)."""
    px, py = u / scale, v / scale
    a = aa / scale
    Lp, T, Rp, B = EMB["L"], EMB["T"], EMB["R"], EMB["B"]
    dL = np.maximum(np.maximum(_edge(px, py, Lp, B), _edge(px, py, B, T)), _edge(px, py, T, Lp))
    w, gap = 0.026, 0.024
    outline = sstep(-a, a, -dL) * sstep(-a, a, dL + w)
    d_rb = np.maximum(_edge(px, py, B, Rp), _edge(px, py, Rp, T))
    dR = np.maximum(d_rb, _edge(px, py, T, B) + gap)
    solid = sstep(-a, a, -dR)
    ink = np.maximum(outline, solid)
    d_union = np.minimum(dL, np.maximum(d_rb, _edge(px, py, T, B)))
    patch = sstep(-a, a, 0.035 - d_union)
    return ink, patch


# --------------------------------------------------------------- patterns ---
def hex_holes(u, v, pitch, radius, aa):
    h = pitch * np.sqrt(3) / 2
    au = np.mod(u, pitch) - pitch / 2
    av = np.mod(v, 2 * h) - h
    bu = np.mod(u - pitch / 2, pitch) - pitch / 2
    bv = np.mod(v - h, 2 * h) - h
    d = np.minimum(np.hypot(au, av), np.hypot(bu, bv))
    return 1 - sstep(radius - aa, radius + aa, d), d


def dashes(along, period=0.032, duty=0.62):
    f = np.mod(along / period, 1.0)
    return sstep(0.0, 0.1, f) * (1 - sstep(duty - 0.1, duty, f))


def line(dist, center, half, aa):
    return 1 - sstep(half - aa, half + aa, np.abs(dist - center))


def _hash3(ix, iy, iz, seed):
    h = (ix * 73856093) ^ (iy * 19349663) ^ (iz * 83492791) ^ (seed * 2654435761)
    h = h & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h = h ^ (h >> 16)
    return (h & 0xFFFF) / 65535.0


def vnoise(P, freq, seed=0):
    q = P * freq
    i = np.floor(q).astype(np.int64)
    f = q - i
    u = f * f * (3 - 2 * f)
    out = 0.0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (u[:, 0] if dx else 1 - u[:, 0]) * (u[:, 1] if dy else 1 - u[:, 1]) * \
                    (u[:, 2] if dz else 1 - u[:, 2])
                out = out + w * _hash3(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz, seed)
    return out * 2 - 1


def _seg(px, pz, a, b):
    abx, abz = b[0] - a[0], b[1] - a[1]
    t = np.clip(((px - a[0]) * abx + (pz - a[1]) * abz) / (abx * abx + abz * abz), 0, 1)
    return np.hypot(px - (a[0] + t * abx), pz - (a[1] + t * abz)), t


FOLDS_FRONT = [((1.00, 3.02), (0.52, 2.32), 0.010, 0.050),
               ((1.00, 3.00), (0.28, 2.64), 0.008, 0.045),
               ((1.02, 3.08), (0.55, 3.40), 0.006, 0.040)]
FOLDS_BACK = [((1.00, 3.00), (0.60, 2.34), 0.009, 0.050),
              ((1.00, 3.05), (0.40, 3.30), 0.006, 0.045)]


# --------------------------------------------------------------- evaluate ---
def evaluate(P0, DUV, panel, aa):
    X, Y, Z = P0[:, 0], P0[:, 1], P0[:, 2]
    U, V = DUV[:, 0], DUV[:, 1]
    ax = np.abs(X)
    front = panel == F["FRONT"]
    back = panel == F["BACK"]
    top = panel == F["TOP"]
    end = (panel == F["END_L"]) | (panel == F["END_R"])
    side = (panel == F["SIDE_L"]) | (panel == F["SIDE_R"])
    inner = (panel == F["INNER_L"]) | (panel == F["INNER_R"])
    fb = front | back
    body_fb = fb & (Z < Z_SLV + 0.15) & (ax <= W_B + 1e-6)
    zero = np.zeros_like(X)

    # ---- yoke (signed perpendicular distance, + inside) -------------------
    zb = zb_front(ax) + np.where(back, ZB_BACK_LIFT, 0.0)
    sl = _slope(zb_front, ax)
    d_y = (Z - zb) / np.sqrt(1 + sl * sl)
    zf, zbk = zb_front(W_S), zb_front(W_S) + ZB_BACK_LIFT
    zb_end = zf + (zbk - zf) * (Y + D) / (2 * D)
    d_y = np.where(end, Z - zb_end, d_y)
    d_y = np.where(top, 1.0, d_y)
    d_y = np.where(side | inner, -1.0, d_y)
    yoke = sstep(-aa, aa, d_y)
    along_y = np.where(end, U, ax)

    # ---- side panels ---------------------------------------------------------
    xs = xs_side(Z)
    sls = _slope(xs_side, Z)
    d_s = (ax - xs) / np.sqrt(1 + sls * sls)
    d_s = np.where(body_fb, d_s, -1.0)
    d_s = np.where(side, 1.0, d_s)
    sidep = sstep(-aa, aa, d_s)

    # ---- bands ---------------------------------------------------------------
    body_any = (fb | side) & (Z < Z_SLV)
    hem = np.where(body_any, sstep(-aa, aa, Z_HEM + 0.085 - Z), 0.0)
    sleeve = (fb & (ax > W_B)) | end
    sb_on = np.where(end, 1.0, sstep(1.07 - aa, 1.07 + aa, ax))
    sband = np.where(sleeve, sstep(-aa, aa, Z - 3.11) * sstep(-aa, aa, 3.25 - Z) * sb_on, 0.0)

    e = np.sqrt((X / NECK_A) ** 2 + (Y / NECK_B) ** 2) + 1e-9
    g = np.sqrt((X / NECK_A ** 2) ** 2 + (Y / NECK_B ** 2) ** 2) / e
    d_n = (e - 1) / np.maximum(g, 1e-6)
    binding = np.where(top, sstep(-aa, aa, 0.06 - d_n) * sstep(-aa, aa, d_n + 0.004), 0.0)
    neck_hole = np.where(top, sstep(-aa, aa, -0.004 - d_n), 0.0)   # inside (classic only)
    neck_along = np.arctan2(Y / NECK_B, X / NECK_A) * 0.6

    # ---- shoulder velocity stripe: collar -> shoulder ridge -> outer sleeve ----
    stripe_top = np.where(top, line(Y, 0.0, 0.08, aa) * sstep(-aa, aa, d_n - 0.11), 0.0)
    stripe_end = np.where(end, line(Y, 0.0, 0.08, aa) * yoke, 0.0)
    stripe = np.maximum(stripe_top, stripe_end)
    stripe_d = np.abs(Y)                     # distance from stripe center line
    inner_white = inner & (Z < 3.10)

    # ---- piping ----------------------------------------------------------------
    pipe_zone = fb | end
    cord = np.where(pipe_zone, line(d_y, 0.0, 0.020, aa), 0.0)
    cord_h = np.where(pipe_zone, np.sqrt(np.clip(1 - (d_y / 0.022) ** 2, 0, 1)), 0.0)
    pin = np.where(pipe_zone, line(d_y, -0.065, 0.0065, aa), 0.0)
    side_pipe = np.where(body_fb, line(d_s, -0.007, 0.007, aa), 0.0) * (1 - hem)

    # ---- emblem ----------------------------------------------------------------
    ink_f, patch_f = emblem(U, V - 3.24, 1.05, aa)
    ink_b, patch_b = emblem(U, V - 3.84, 0.50, aa)
    ink = np.where(front, ink_f, 0.0) + np.where(back, ink_b, 0.0)
    patch = np.where(front, patch_f, 0.0) + np.where(back, patch_b, 0.0)

    # ---- technical mesh ---------------------------------------------------------
    holes, _ = hex_holes(U, V, 0.05, 0.0135, aa)
    mesh_zone = np.maximum(yoke, sidep) * (1 - patch) * (1 - binding) * (1 - hem) * (1 - neck_hole)
    mesh_zone *= 1 - sstep(-aa, aa, 0.03 - np.abs(d_y))          # keep clear of the piping
    mesh_zone *= 1 - sstep(-aa, aa, 0.10 - stripe_d) * np.where(top | end, 1.0, 0.0) * yoke
    holes = holes * mesh_zone

    # ---- stitching ----------------------------------------------------------------
    st = np.zeros_like(X)
    st += np.where(pipe_zone, line(d_y, 0.036, 0.0028, aa) * dashes(along_y), 0)
    st += np.where(pipe_zone, line(d_y, -0.040, 0.0028, aa) * dashes(along_y + 0.01), 0)
    st += np.where(body_fb, line(d_s, -0.030, 0.0028, aa) * dashes(Z), 0)
    st += np.where(body_fb, line(d_s, 0.020, 0.0028, aa) * dashes(Z + 0.01), 0)
    st += np.where(body_any, (line(Z, Z_HEM + 0.103, 0.0028, aa) + line(Z, Z_HEM + 0.121, 0.0028, aa)) * dashes(U), 0)
    st += np.where(sleeve, (line(Z, 3.094, 0.0028, aa) + line(Z, 3.266, 0.0028, aa)) * dashes(U) * sb_on, 0)
    stripe_extent = np.where(top, sstep(-aa, aa, d_n - 0.11), yoke)
    st += np.where(top | end, line(stripe_d, 0.092, 0.0028, aa) * dashes(np.where(top, X, Z)) * stripe_extent, 0)
    st += np.where(top, line(d_n, 0.078, 0.0028, aa) * dashes(neck_along), 0)
    st += np.where(inner, line(Z, 2.955, 0.0028, aa) * dashes(U), 0)
    st = np.clip(st, 0, 1) * (1 - ink)

    # ---- folds / height ------------------------------------------------------------
    h = np.zeros_like(X)
    for folds, mask in ((FOLDS_FRONT, front), (FOLDS_BACK, back)):
        for a, b, amp, w in folds:
            d, t = _seg(ax, Z, a, b)
            prof = (1 - t) ** 1.2 * sstep(0.0, 0.18, t)
            h += np.where(mask, 1.4 * amp * prof * np.exp(-(d / (w + 0.04 * t)) ** 2), 0)
    sl_fold = 0.006 * np.sin(2 * np.pi * (Z + 0.08 * along_y) / 0.12) * \
        sstep(3.27, 3.34, Z) * (1 - sstep(3.47, 3.62, Z))
    h += np.where(sleeve, sl_fold, 0)
    hem_wave = 0.0045 * np.sin(2 * np.pi * U / 0.45 + 0.6) * (1 - sstep(2.30, 2.65, Z)) * sstep(2.22, 2.30, Z)
    h += np.where(fb, hem_wave, 0)
    h += 0.0022 * vnoise(P0, 3.0, 1) + 0.0008 * vnoise(P0, 11.0, 2)
    h += 0.0060 * cord_h * cord
    h += 0.0008 * pin
    h += 0.0011 * np.sin(2 * np.pi * U / 0.03) * hem
    h += 0.0011 * np.sin(2 * np.pi * neck_along / 0.03) * binding
    h += 0.0011 * np.sin(2 * np.pi * U / 0.028) * inner
    h += 0.0012 * stripe
    h -= 0.0035 * holes
    h += 0.0022 * ink
    h += 0.0016 * st
    h += 0.0006 * side_pipe

    # ---- albedo ----------------------------------------------------------------------
    col = np.tile(np.array(BLACK), (len(X), 1))
    col = lerp(col, np.array(BLACK_MESH)[None], yoke * (1 - patch))
    col = lerp(col, np.array(SILVER_MESH)[None], sidep)
    col = lerp(col, np.array(SILVER)[None], sband)
    col = lerp(col, np.array(HOLE)[None], holes)
    col = lerp(col, np.array(WHITE)[None], np.clip(hem + binding + inner_white.astype(float) + side_pipe, 0, 1))
    col = lerp(col, np.array(SILVER)[None], np.clip(cord + pin + stripe, 0, 1))
    col = lerp(col, np.array(BLACK)[None] * 0.6, neck_hole)
    lum = col @ np.array([0.2126, 0.7152, 0.0722])
    st_col = np.where((lum > 0.4)[:, None], col * 0.70, col + 0.20)
    col = col + (st_col - col) * st[:, None]
    col = lerp(col, np.array(EMBLEM_WHITE)[None], ink)
    col *= (1 + 0.035 * vnoise(P0, 26.0, 3))[:, None]
    col *= (1 + 0.6 * np.clip(h - 0.002, -0.01, 0.01) * 10)[:, None]  # tiny cavity shading
    col = np.clip(col, 0, 1)

    # ---- roughness / metallic ----------------------------------------------------------
    rough = np.full_like(X, 0.88)
    rough = lerp(rough, np.full_like(X, 0.80), yoke)
    rough = lerp(rough, np.full_like(X, 0.44), sidep)
    rough = lerp(rough, np.full_like(X, 0.38), sband)
    rough = lerp(rough, np.full_like(X, 0.95), holes)
    rough = lerp(rough, np.full_like(X, 0.78), np.clip(hem + binding + inner_white + side_pipe, 0, 1))
    rough = lerp(rough, np.full_like(X, 0.32), np.clip(cord + pin, 0, 1))
    rough = lerp(rough, np.full_like(X, 0.36), stripe)
    rough = lerp(rough, np.full_like(X, 0.72), st)
    rough = lerp(rough, np.full_like(X, 0.48), ink)
    rough = np.clip(rough + 0.04 * vnoise(P0, 20.0, 5), 0, 1)

    metal = np.zeros_like(X)
    metal = lerp(metal, np.full_like(X, 0.45), sidep)
    metal = lerp(metal, np.full_like(X, 0.55), sband)
    metal = lerp(metal, np.full_like(X, 0.65), np.clip(cord + pin, 0, 1))
    metal = lerp(metal, np.full_like(X, 0.55), stripe)
    metal = lerp(metal, zero, np.clip(holes + side_pipe + st + ink + hem, 0, 1))

    return dict(albedo=col, rough=rough, metal=metal, height=h)
