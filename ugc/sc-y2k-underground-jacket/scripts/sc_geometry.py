"""
SC — SPACE CLUB / Y2K Underground Archive
Oversized cropped hooded track jacket — parametric garment geometry.

Pure numpy (no bpy) so the garment can be generated, inspected and unit-checked
outside Blender. Every garment piece is a parametric surface sampled on a grid.
UVs are computed as *flattened pattern pieces*: u = arc length around the piece
(measured from an anchor line), v = arc length along the piece. That keeps
texel density uniform and makes graphics (text, stripes, logos) undistorted on
the 3D surface, exactly like a real sewing pattern.

Units: 1 Blender unit = 1 stud. Z up. Avatar faces -Y.
Wearer's LEFT side = +X (appears on the right of a front-view image).

Two levels of detail are produced from the same functions:
  * "hero"  – dense mesh for close-up renders (zipper teeth, raised stripes …)
  * "game"  – low-poly mesh for Roblox Layered Clothing (triangle budget)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

# --------------------------------------------------------------------------------------
# Generic helpers
# --------------------------------------------------------------------------------------


def catmull(keys: np.ndarray, counts: list[int]) -> np.ndarray:
    """Sample a Catmull-Rom spline through `keys` (K x D).
    counts[i] = number of samples on segment i (end point excluded, last key appended)."""
    K = len(keys)
    out = []
    for i in range(K - 1):
        p0 = keys[max(i - 1, 0)]
        p1 = keys[i]
        p2 = keys[i + 1]
        p3 = keys[min(i + 2, K - 1)]
        n = counts[i]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(
                0.5
                * (
                    2 * p1
                    + (-p0 + p2) * t
                    + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                    + (-p0 + 3 * p1 - 3 * p2 + p3) * t3
                )
            )
    out.append(keys[-1])
    return np.array(out)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def bump(x, c, w):
    return np.exp(-(((x - c) / w) ** 2))


def superellipse(theta, a, b, n, yc=0.0):
    """theta=0 -> front centre (-Y); theta=+90deg -> +X (wearer's left)."""
    s, c = np.sin(theta), np.cos(theta)
    x = a * np.sign(s) * np.abs(s) ** (2.0 / n)
    y = yc - b * np.sign(c) * np.abs(c) ** (2.0 / n)
    return x, y


def resample_ring(a, b, n, yc, cols, start=0.0):
    """Ring of `cols` points evenly spaced by arc length, quarter by quarter, so
    columns 0, cols/4, cols/2, 3cols/4 sit exactly on front/left/back/right."""
    q = cols // 4
    pts = []
    for quarter in range(4):
        th = np.linspace(start + quarter * math.pi / 2, start + (quarter + 1) * math.pi / 2, 200)
        x, y = superellipse(th, a, b, n, yc)
        seg = np.hypot(np.diff(x), np.diff(y))
        s = np.concatenate([[0], np.cumsum(seg)])
        tgt = np.linspace(0, s[-1], q + 1)[:-1]
        pts.append(np.stack([np.interp(tgt, s, x), np.interp(tgt, s, y), np.interp(tgt, s, th)], 1))
    return np.concatenate(pts, 0)  # (cols, 3): x, y, theta


def grid_normals(P, closed_u):
    """Vertex normals of a (rows, cols, 3) grid via central differences."""
    if closed_u:
        du = np.roll(P, -1, 1) - np.roll(P, 1, 1)
    else:
        du = np.gradient(P, axis=1)
    dv = np.gradient(P, axis=0)
    n = np.cross(du, dv)
    n /= np.linalg.norm(n, axis=2, keepdims=True) + 1e-12
    return n


# --------------------------------------------------------------------------------------
# Part container
# --------------------------------------------------------------------------------------


@dataclass
class Part:
    name: str
    verts: list = field(default_factory=list)  # list of (x,y,z)
    faces: list = field(default_factory=list)  # list of tuples of vertex indices
    uvs: list = field(default_factory=list)  # per face: list of (u,v) phys coords
    islands: list = field(default_factory=list)  # per face: island name
    mats: list = field(default_factory=list)  # per face: material slot name
    groups: dict = field(default_factory=dict)  # vertex group -> np.array weights (len verts)
    uflip: dict = field(default_factory=dict)  # island -> True if u was mirrored

    def add_verts(self, V):
        base = len(self.verts)
        self.verts.extend(map(tuple, np.asarray(V).reshape(-1, 3)))
        return base

    def tris(self):
        return sum(len(f) - 2 for f in self.faces)


def add_grid(part: Part, P, U, V, island, mat, closed_u=False, cols=None,
             outward=None, face_mask=None):
    """Add a (rows, ncols, 3) grid to `part`.

    U, V: (rows, len(cols)) pattern coordinates for the island columns (cols is a
    list of column indices in order, may wrap). `outward(P_face_centre) -> vec` is
    used to orient faces; UVs are mirrored if needed so prints never read backwards.
    """
    rows, ncols, _ = P.shape
    base = part.add_verts(P)
    if cols is None:
        cols = list(range(ncols)) + ([0] if closed_u else [])
    faces, fuv = [], []
    for r in range(rows - 1):
        for k in range(len(cols) - 1):
            c0, c1 = cols[k], cols[k + 1]
            if face_mask is not None and not face_mask(r, c0):
                continue
            idx = [base + r * ncols + c0, base + r * ncols + c1,
                   base + (r + 1) * ncols + c1, base + (r + 1) * ncols + c0]
            uv = [(U[r, k], V[r, k]), (U[r, k + 1], V[r, k + 1]),
                  (U[r + 1, k + 1], V[r + 1, k + 1]), (U[r + 1, k], V[r + 1, k])]
            faces.append(idx)
            fuv.append(uv)
    # orientation
    Vv = np.array(part.verts)
    flip_votes = 0
    for f in faces:
        p = Vv[f]
        n = np.cross(p[1] - p[0], p[3] - p[0]) + np.cross(p[2] - p[1], p[0] - p[1]) * 0
        if outward is not None and np.dot(n, outward(p.mean(0))) < 0:
            flip_votes += 1
    flip = flip_votes > len(faces) / 2
    if flip:
        faces = [f[::-1] for f in faces]
        fuv = [u[::-1] for u in fuv]
    # UV handedness (positive signed area == not mirrored for CCW-outward faces)
    area = 0.0
    for u in fuv:
        a = np.array(u)
        area += 0.5 * np.sum(a[:, 0] * np.roll(a[:, 1], -1) - np.roll(a[:, 0], -1) * a[:, 1])
    if area < 0:
        fuv = [[(-x, y) for x, y in u] for u in fuv]
    part.uflip[island] = bool(area < 0)
    part.faces.extend(faces)
    part.uvs.extend(fuv)
    part.islands.extend([island] * len(faces))
    part.mats.extend([mat] * len(faces))
    return base


def pattern_uv(P, cols, anchor_k, v_anchor_cols=None):
    """Flattened pattern coordinates for a grid restricted to `cols`.
    u = arc length along each row from the anchor column; v = arc length along
    each column from row 0."""
    Q = P[:, cols, :]
    seg = np.linalg.norm(np.diff(Q, axis=1), axis=2)
    s = np.concatenate([np.zeros((Q.shape[0], 1)), np.cumsum(seg, 1)], 1)
    U = s - s[:, anchor_k:anchor_k + 1]
    segv = np.linalg.norm(np.diff(Q, axis=0), axis=2)
    V = np.concatenate([np.zeros((1, Q.shape[1])), np.cumsum(segv, 0)], 0)
    return U, V


# --------------------------------------------------------------------------------------
# Design parameters
# --------------------------------------------------------------------------------------

LOD = {
    # ring columns must be a multiple of 4
    "game": dict(body_cols=36, body_rows=[1, 1, 1, 2, 2, 2, 2, 1, 1, 1], sleeve_cols=20,
                 sleeve_rows=16, hood_cols=20, hood_rows=[2, 2, 2, 2, 1], cuff_cols=16,
                 detail=False),
    "hero": dict(body_cols=160, body_rows=[3, 3, 4, 10, 16, 18, 14, 8, 6, 5], sleeve_cols=112,
                 sleeve_rows=140, hood_cols=112, hood_rows=[10, 12, 12, 10, 8], cuff_cols=128,
                 detail=True),
}

# Stand-in avatar (smooth Roblox-proportioned mannequin). Replace with the official
# Roblox mannequin when caging (see docs/ROBLOX_LAYERED_CLOTHING.md).
ARM_ANGLE = math.radians(28.0)  # A-pose, from vertical
SHOULDER_JOINT = np.array([0.88, 0.0, 3.72])
ARM_DIR = np.array([math.sin(ARM_ANGLE), 0.0, -math.cos(ARM_ANGLE)])
UPPER_ARM, FORE_ARM, HAND = 0.98, 0.90, 0.42
HEAD_C, HEAD_R = np.array([0.0, 0.0, 4.78]), np.array([0.52, 0.52, 0.56])

TORSO_KEYS = np.array([  # z, a, b, n
    [2.00, 0.64, 0.40, 2.6],
    [2.45, 0.60, 0.38, 2.6],
    [3.00, 0.72, 0.42, 2.6],
    [3.45, 0.80, 0.45, 2.6],
    [3.84, 0.84, 0.42, 2.6],
    [3.97, 0.70, 0.37, 2.4],
    [4.06, 0.40, 0.29, 2.2],
    [4.13, 0.24, 0.22, 2.0],
    [4.36, 0.22, 0.21, 2.0],
])

# Jacket body profile from inside the hem facing, round the hem, up to the neckline.
BODY_KEYS = np.array([  # z, a, b, n, yc
    [2.86, 0.950, 0.585, 2.7, 0.0],
    [2.725, 0.962, 0.596, 2.7, 0.0],
    [2.715, 0.990, 0.618, 2.7, 0.0],
    [2.80, 1.005, 0.628, 2.7, 0.0],
    [3.00, 1.020, 0.640, 2.7, 0.0],
    [3.35, 1.020, 0.645, 2.7, 0.0],
    [3.75, 1.030, 0.630, 2.7, 0.0],
    [3.97, 1.000, 0.585, 2.7, 0.0],
    [4.045, 0.820, 0.500, 2.4, 0.01],
    [4.11, 0.580, 0.410, 2.2, 0.02],
    [4.165, 0.405, 0.352, 2.0, 0.03],
])
HEM_INNER_ROWS = 2  # rows that belong to the folded-in hem facing (game LOD)
NECK_FRONT_DROP = 0.11
ARMHOLE = dict(c=np.array([0.97, 0.0, 3.66]), ry=0.27, rz=0.27)

STRIPE_W, STRIPE_GAP = 0.058, 0.042
STRIPE_PHI = math.radians(18.0)  # stripe centre, rotated slightly to the front

HOOD_KEYS = np.array([  # z, a, b, cy, psi_max(deg)
    [4.175, 0.430, 0.385, 0.03, 162],
    [4.330, 0.560, 0.470, 0.17, 150],
    [4.590, 0.670, 0.530, 0.36, 124],
    [4.830, 0.650, 0.490, 0.53, 100],
    [4.990, 0.500, 0.390, 0.62, 74],
    [5.075, 0.150, 0.270, 0.67, 42],
])

CUFF_LEN = 0.25
SLEEVE_END_L = 1.60  # along arm, where sleeve gathers into the cuff


# --------------------------------------------------------------------------------------
# Body
# --------------------------------------------------------------------------------------


def body_rows(lod):
    keys = BODY_KEYS
    return catmull(keys, LOD[lod]["body_rows"])


def body_grid(lod):
    L = LOD[lod]
    cols = L["body_cols"]
    R = body_rows(lod)
    nrows = len(R)
    P = np.zeros((nrows, cols, 3))
    TH = np.zeros((nrows, cols))
    total = len(R) - 1
    for j, (z, a, b, n, yc) in enumerate(R):
        ring = resample_ring(a, b, n, yc, cols)
        P[j, :, 0], P[j, :, 1], TH[j] = ring[:, 0], ring[:, 1], ring[:, 2]
        P[j, :, 2] = z
    tparam = np.linspace(0, 1, nrows)[:, None] * np.ones((1, cols))
    th = TH
    # front neckline scoop
    top_w = smoothstep(0.78, 1.0, tparam)
    P[:, :, 2] -= NECK_FRONT_DROP * top_w * np.clip(np.cos(th), 0, None) ** 2
    # fabric displacement along the horizontal normal
    nx, ny = P[:, :, 0], P[:, :, 1]
    nrm = np.stack([nx, ny], -1)
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True) + 1e-9
    z = P[:, :, 2]
    hem = 1 - smoothstep(2.74, 2.98, z)
    d = 0.013 * np.sin(th * 18 + 0.4) * hem  # drawcord gathers
    if L["detail"]:
        d += 0.006 * np.sin(th * 41 + 1.1) * hem
        d += 0.006 * np.sin(th * 6 + z * 9) * (1 - top_w)  # loose drape
        d += 0.004 * np.sin(th * 13 - z * 17) * (1 - top_w)
    P[:, :, 0] += nrm[..., 0] * d
    P[:, :, 1] += nrm[..., 1] * d
    return P, TH


def in_armhole(p):
    c = ARMHOLE["c"]
    return (abs(p[0]) > 0.75 and ((p[1] - c[1]) / ARMHOLE["ry"]) ** 2
            + ((p[2] - c[2]) / ARMHOLE["rz"]) ** 2 < 1.0)


def build_body(lod):
    P, TH = body_grid(lod)
    rows, cols, _ = P.shape
    q = cols // 4
    part = Part("01_Main_Body")

    def outward(c):
        return np.array([c[0], c[1], 0.0])

    def mask(r, c0):
        quad = P[r:r + 2, [c0, (c0 + 1) % cols]].reshape(-1, 3).mean(0)
        return not in_armhole(quad)

    # front island: columns 3q..cols-1, 0..q (anchor = column 0 = centre front)
    fcols = list(range(3 * q, cols)) + list(range(0, q + 1))
    U, V = pattern_uv(P, fcols, fcols.index(0))
    add_grid(part, P, U, V, "front", "shell", cols=fcols, outward=outward, face_mask=mask)
    # The grid vertices were added once per island; merge happens in Blender.
    bcols = list(range(q, 3 * q + 1))
    U, V = pattern_uv(P, bcols, bcols.index(2 * q))
    add_grid(part, P, U, V, "back", "shell", cols=bcols, outward=outward, face_mask=mask)
    return part, P


def body_point(theta, z_or_row, lod="hero"):
    """Surface point & normal of the hero body grid at angle theta and row index."""
    P, TH = body_grid(lod)
    j = int(z_or_row)
    th = TH[j]
    k = int(np.argmin(np.abs(np.angle(np.exp(1j * (th - theta))))))
    return P[j, k]


# --------------------------------------------------------------------------------------
# Sleeves
# --------------------------------------------------------------------------------------


def bezier(P0, P1, P2, P3, t):
    t = t[:, None]
    return ((1 - t) ** 3) * P0 + 3 * ((1 - t) ** 2) * t * P1 + 3 * (1 - t) * t * t * P2 + t ** 3 * P3


def bezier_d(P0, P1, P2, P3, t):
    t = t[:, None]
    return 3 * ((1 - t) ** 2) * (P1 - P0) + 6 * (1 - t) * t * (P2 - P1) + 3 * t * t * (P3 - P2)


def arm_point(L):
    return SHOULDER_JOINT + ARM_DIR * L


def sleeve_axis(side, s):
    P0 = ARMHOLE["c"] + np.array([0.0, 0, 0])
    P1 = P0 + np.array([0.30, 0, -0.02])
    P2 = arm_point(0.86) + np.array([0.02, 0, 0.10])
    P3 = arm_point(SLEEVE_END_L)
    A = bezier(P0, P1, P2, P3, s)
    T = bezier_d(P0, P1, P2, P3, s)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    A[:, 0] *= side
    T[:, 0] *= side
    return A, T


def sleeve_radius(s):
    keys_s = np.array([0.0, 0.10, 0.32, 0.55, 0.78, 0.90, 0.965, 1.0])
    keys_r = np.array([0.340, 0.425, 0.485, 0.505, 0.490, 0.430, 0.360, 0.305])
    # smooth monotone-ish interpolation
    r = np.interp(s, keys_s, keys_r)
    return r


def sleeve_frame(side, s):
    A, T = sleeve_axis(side, s)
    N = np.stack([-T[:, 2] * side, np.zeros_like(s), T[:, 0] * side], 1)  # outward/up
    N[:, 0] *= 1
    N /= np.linalg.norm(N, axis=1, keepdims=True)
    F = np.tile(np.array([0.0, -1.0, 0.0]), (len(s), 1))  # front
    return A, T, N, F


def sleeve_offset(s, phi, detail):
    """Radial fold displacement (bunching at elbow and above the cuff)."""
    seam_fade = smoothstep(0.0, 0.08, s)
    if detail:
        A = 0.010 + 0.026 * bump(s, 0.55, 0.11) + 0.036 * bump(s, 0.87, 0.07)
        # diagonal, irregular compression folds (not uniform rings)
        w1 = 2 * np.pi * 6.0 * s + 2.2 * np.sin(phi + 0.7) + 0.9 * np.sin(2 * phi)
        w2 = 2 * np.pi * 9.5 * s - 2.6 * np.cos(phi) + 1.3 * np.sin(3 * phi + 1)
        m1 = 0.6 + 0.4 * np.sin(2 * phi + 6 * s)
        m2 = 0.5 + 0.5 * np.sin(-3 * phi + 9 * s + 2)
        d = A * (0.6 * m1 * np.sin(w1) + 0.45 * m2 * np.sin(w2)
                 + 0.15 * np.sin(2 * np.pi * 15 * s + 4 * phi))
        d += 0.024 * np.sin(3 * phi + 5 * s) + 0.014 * np.sin(5 * phi - 9 * s + 1)
    else:
        A = 0.012 + 0.022 * bump(s, 0.55, 0.12) + 0.03 * bump(s, 0.87, 0.08)
        d = A * np.sin(2 * np.pi * 2.0 * s + 1.4 * np.sin(phi) + 0.6)
        d += 0.022 * np.sin(3 * phi + 5 * s)
    # inner (underarm) side is flatter so it clears the torso
    inner = np.clip(-np.cos(phi), 0, None) ** 2
    return d * seam_fade - 0.10 * inner * smoothstep(0.05, 0.3, s) * (1 - smoothstep(0.85, 1.0, s))


def sleeve_surface(side, s, phi, detail, extra=0.0):
    """s: (rows,), phi: (cols,) or (rows, cols) — returns (rows, cols, 3)."""
    A, T, N, F = sleeve_frame(side, s)
    if phi.ndim == 1:
        phi = np.tile(phi, (len(s), 1))
    r = sleeve_radius(s)[:, None] + sleeve_offset(s[:, None], phi, detail) + extra
    # phi measured from the stripe line; local angle relative to N/F frame
    ang = phi + STRIPE_PHI
    P = A[:, None, :] + r[..., None] * (np.cos(ang)[..., None] * N[:, None, :]
                                        + side * np.sin(ang)[..., None] * F[:, None, :] * side)
    return P


def build_sleeve(side, lod):
    L = LOD[lod]
    cols, rows = L["sleeve_cols"], L["sleeve_rows"]
    s = np.linspace(0, 1, rows + 1)
    phi = np.linspace(0, 2 * np.pi, cols, endpoint=False) - 0.0  # col 0 = stripe centre
    P = sleeve_surface(side, s, phi, L["detail"])
    P = collide_sleeve(P, s)
    name = "02_Left_Sleeve" if side > 0 else "03_Right_Sleeve"
    part = Part(name)
    half = cols // 2
    # island columns from the underarm seam (half) round through the stripe (0) back
    icols = list(range(half, cols)) + list(range(0, half + 1))
    U, V = pattern_uv(P, icols, icols.index(0))
    A, _ = sleeve_axis(side, s)

    def outward(c):
        k = np.argmin(np.linalg.norm(A - c, axis=1))
        return c - A[k]

    add_grid(part, P, U, V, "sleeve_L" if side > 0 else "sleeve_R", "shell", cols=icols,
             outward=outward)
    return part, P, s, phi


# --------------------------------------------------------------------------------------
# Collision (garment vs garment, garment vs avatar)
# --------------------------------------------------------------------------------------


def torso_profile(z):
    K = TORSO_KEYS
    return [np.interp(z, K[:, 0], K[:, i]) for i in (1, 2, 3)]


def body_profile_at(z):
    K = BODY_KEYS[3:]  # outer shell rows only
    return [np.interp(z, K[:, 0], K[:, i]) for i in (1, 2, 3)]


def push_out_superellipse(p, a, b, n, margin):
    F = (np.abs(p[0]) / a) ** n + (np.abs(p[1]) / b) ** n
    lim = (1 + margin) ** n
    if F < lim:
        k = (lim / max(F, 1e-6)) ** (1.0 / n)
        p = p.copy()
        p[0] *= k
        p[1] *= k
    return p


def collide_sleeve(P, s):
    """Keep sleeves outside the jacket body (fabric resting on the torso) and
    outside the avatar arm."""
    rows, cols, _ = P.shape
    for j in range(rows):
        w = smoothstep(0.10, 0.25, s[j])
        if w <= 0:
            continue
        for i in range(cols):
            p = P[j, i]
            if 2.70 < p[2] < 3.98:
                a, b, n = body_profile_at(p[2])
                q = push_out_superellipse(p, a, b, n, 0.012)
                P[j, i] = p + (q - p) * w
    # avatar arm clearance
    for j in range(rows):
        for i in range(cols):
            P[j, i] = push_from_capsule(P[j, i], 0.32)
    return P


def push_from_capsule(p, rmin, side=None):
    sd = 1.0 if p[0] >= 0 else -1.0
    J = SHOULDER_JOINT * np.array([sd, 1, 1])
    D = ARM_DIR * np.array([sd, 1, 1])
    t = np.clip(np.dot(p - J, D), 0.0, UPPER_ARM + FORE_ARM)
    c = J + D * t
    v = p - c
    d = np.linalg.norm(v)
    if d < rmin and d > 1e-6:
        return c + v / d * rmin
    return p


def push_from_head(p, margin=0.06):
    v = (p - HEAD_C) / (HEAD_R + margin)
    d = np.linalg.norm(v)
    if d < 1.0:
        return HEAD_C + (p - HEAD_C) / d
    return p


# --------------------------------------------------------------------------------------
# Cuffs (ribbed, folded: outer wall, rim, inner wall)
# --------------------------------------------------------------------------------------


def build_cuff(side, lod):
    L = LOD[lod]
    cols = L["cuff_cols"]
    D = ARM_DIR * np.array([side, 1, 1])
    J = SHOULDER_JOINT * np.array([side, 1, 1])
    # profile along the arm: (L, radius)
    prof = np.array([
        [SLEEVE_END_L - 0.06, 0.300],
        [SLEEVE_END_L + 0.04, 0.292],
        [SLEEVE_END_L + CUFF_LEN - 0.02, 0.282],
        [SLEEVE_END_L + CUFF_LEN, 0.266],
        [SLEEVE_END_L + CUFF_LEN - 0.02, 0.252],
        [SLEEVE_END_L + 0.02, 0.262],
    ])
    if L["detail"]:
        prof = catmull(prof, [3, 10, 3, 3, 10])
    N = np.array([-D[2] * side, 0, D[0] * side])
    N /= np.linalg.norm(N)
    F = np.array([0, -1.0, 0])
    phi = np.linspace(0, 2 * np.pi, cols, endpoint=False)
    rib = 0.0
    P = np.zeros((len(prof), cols, 3))
    for j, (l, r) in enumerate(prof):
        rr = r + (0.006 * np.sin(phi * 52) if L["detail"] else np.zeros(cols))
        ang = phi + STRIPE_PHI
        P[j] = (J + D * l) + rr[:, None] * (np.cos(ang)[:, None] * N + np.sin(ang)[:, None] * F)
    part = Part("06_Left_Cuff" if side > 0 else "07_Right_Cuff")
    icols = list(range(cols)) + [0]
    U, V = pattern_uv(P, icols, 0)
    centre = J + D * (SLEEVE_END_L + CUFF_LEN / 2)
    outer_rows = 4 if not L["detail"] else 3 + 10 + 3 + 1

    def outward(c):
        v = c - centre
        return v - D * np.dot(v, D)

    # outer + rim + inner as one strip: orient using the outer rows
    add_grid(part, P, U, V, "cuff_L" if side > 0 else "cuff_R", "rib", cols=icols, outward=outward)
    return part


# --------------------------------------------------------------------------------------
# Hood
# --------------------------------------------------------------------------------------


def hood_grid(lod, inset=0.0):
    L = LOD[lod]
    K = catmull(HOOD_KEYS, L["hood_rows"])
    cols = L["hood_cols"] + 1
    u = np.linspace(-1, 1, cols)
    P = np.zeros((len(K), cols, 3))
    for j, (z, a, b, cy, pm) in enumerate(K):
        psi = u * math.radians(pm)
        P[j, :, 0] = a * np.sin(psi)
        P[j, :, 1] = cy + b * np.cos(psi)
        P[j, :, 2] = z
    v = np.linspace(0, 1, len(K))[:, None]
    if L["detail"]:
        # soft folds of a heavy oversized hood
        uu = u[None, :]
        n = grid_normals(P, False)
        d = (0.018 * np.sin(uu * 7.0 + v * 3.0) * smoothstep(0.05, 0.4, v)
             + 0.010 * np.sin(uu * 15 - v * 8) * smoothstep(0.1, 0.5, v)
             + 0.022 * np.sin(v * 9 + uu * 2) * (np.abs(uu) > 0.6) * smoothstep(0.0, 0.3, v))
        P += n * d[..., None]
    else:
        uu = u[None, :]
        n = grid_normals(P, False)
        P += n * (0.018 * np.sin(uu * 7.0 + v * 3.0) * smoothstep(0.05, 0.4, v))[..., None]
    # keep clear of the head
    for j in range(P.shape[0]):
        for i in range(P.shape[1]):
            P[j, i] = push_from_head(P[j, i], 0.07)
    if inset:
        n = grid_normals(P, False)
        # outward normal of the shell points away from the hood centre line
        cen = np.stack([np.zeros(len(K)), K[:, 3], K[:, 0]], 1)[:, None, :]
        sgn = np.sign(np.sum(n * (P - cen), axis=2, keepdims=True))
        P = P - n * sgn * inset
    return P, K


def build_hood(lod):
    P, K = hood_grid(lod)
    rows, cols, _ = P.shape
    cen = np.stack([np.zeros(len(K)), K[:, 3], K[:, 0]], 1)

    def outward(c):
        j = np.argmin(np.abs(cen[:, 2] - c[2]))
        return c - cen[j]

    outer = Part("04_Hood_Outer")
    icols = list(range(cols))
    U, V = pattern_uv(P, icols, cols // 2)
    add_grid(outer, P, U, V, "hood_out", "shell", cols=icols, outward=outward)

    Pi, _ = hood_grid(lod, inset=0.022)
    inner = Part("05_Hood_Inner")
    U, V = pattern_uv(Pi, icols, cols // 2)
    add_grid(inner, Pi, U, V, "hood_in", "lining", cols=icols, outward=lambda c: -outward(c))
    # rim: stitch outer and inner along the face opening (cols 0 and -1) and the
    # crown row, so the hood reads as a thick, double-layer piece.
    rim = Part("hood_rim")
    for col in (0, cols - 1):
        G = np.stack([P[:, col], Pi[:, col]], 1)  # rows x 2
        U = np.stack([np.zeros(rows), np.full(rows, 0.022)], 1)
        segv = np.linalg.norm(np.diff(G[:, 0], axis=0), axis=1)
        Vv = np.concatenate([[0], np.cumsum(segv)])[:, None] * np.ones((1, 2))
        add_grid(rim, G, U, Vv, "hood_rim", "lining", cols=[0, 1],
                 outward=lambda c: np.array([np.sign(c[0]) * 0.3, -1.0, 0.2]))
    G = np.stack([P[-1], Pi[-1]], 0)  # 2 x cols
    segu = np.linalg.norm(np.diff(G[0], axis=0), axis=1)
    Uu = np.concatenate([[0], np.cumsum(segu)])[None, :] * np.ones((2, 1))
    Vv = np.stack([np.zeros(cols), np.full(cols, 0.022)], 0) + 0.6
    add_grid(rim, G, Uu, Vv, "hood_rim", "lining", cols=list(range(cols)),
             outward=lambda c: np.array([0, 0.3, 1.0]))
    merge_into(inner, rim)
    return outer, inner, P, Pi


def merge_into(dst: Part, src: Part):
    base = len(dst.verts)
    dst.verts.extend(src.verts)
    dst.faces.extend([tuple(i + base for i in f) for f in src.faces])
    dst.uvs.extend(src.uvs)
    dst.islands.extend(src.islands)
    dst.mats.extend(src.mats)


# --------------------------------------------------------------------------------------
# Small solids: zipper, hardware, patches, cords
# --------------------------------------------------------------------------------------


def tube_along(points, radius, sides, island, mat, part: Part, cap=True, u_scale=1.0):
    """Swept circular tube (cords, toggles). points: (n,3)."""
    pts = np.asarray(points, float)
    n = len(pts)
    T = np.gradient(pts, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    ref = np.array([0, 0, 1.0]) if abs(T[0, 2]) < 0.9 else np.array([1.0, 0, 0])
    N0 = np.cross(T[0], ref)
    N0 /= np.linalg.norm(N0)
    Ns = [N0]
    for i in range(1, n):  # parallel transport
        b = np.cross(T[i - 1], T[i])
        if np.linalg.norm(b) < 1e-8:
            Ns.append(Ns[-1])
            continue
        b /= np.linalg.norm(b)
        ang = math.acos(np.clip(np.dot(T[i - 1], T[i]), -1, 1))
        v = Ns[-1]
        v = (v * math.cos(ang) + np.cross(b, v) * math.sin(ang) + b * np.dot(b, v) * (1 - math.cos(ang)))
        Ns.append(v / np.linalg.norm(v))
    Ns = np.array(Ns)
    Bs = np.cross(T, Ns)
    r = np.broadcast_to(np.asarray(radius, float), (n,))
    phi = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    G = pts[:, None, :] + r[:, None, None] * (np.cos(phi)[None, :, None] * Ns[:, None, :]
                                              + np.sin(phi)[None, :, None] * Bs[:, None, :])
    icols = list(range(sides)) + [0]
    U, V = pattern_uv(G, icols, 0)
    add_grid(part, G, U * u_scale, V * u_scale, island, mat, cols=icols,
             outward=lambda c: c - pts[np.argmin(np.linalg.norm(pts - c, axis=1))])
    if cap:
        for end, idx in ((0, 0), (1, n - 1)):
            ring = G[idx]
            base = part.add_verts(np.vstack([ring, pts[idx]]))
            c = base + sides
            for k in range(sides):
                f = [base + k, base + (k + 1) % sides, c]
                if end == 0:
                    f = f[::-1]
                part.faces.append(f)
                part.uvs.append([(0.0, 0.0), (0.01, 0.0), (0.005, 0.01)])
                part.islands.append(island)
                part.mats.append(mat)


def box(part: Part, centre, axes, half, island, mat):
    """Oriented box. axes: 3x3 rows = local x, y, z unit vectors."""
    c = np.asarray(centre, float)
    ax = np.asarray(axes, float)
    h = np.asarray(half, float)
    corners = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                corners.append(c + sx * h[0] * ax[0] + sy * h[1] * ax[1] + sz * h[2] * ax[2])
    base = part.add_verts(np.array(corners))
    quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    for q in quads:
        part.faces.append(tuple(base + i for i in q))
        part.uvs.append([(0, 0), (0.02, 0), (0.02, 0.02), (0, 0.02)])
        part.islands.append(island)
        part.mats.append(mat)


def build_zipper(lod, body_P):
    """Zipper tape following the centre-front column of the body; teeth on hero."""
    detail = LOD[lod]["detail"]
    rows = body_P.shape[0]
    j0 = 3 if lod == "hero" else HEM_INNER_ROWS  # start at the hem edge
    C = body_P[j0:, 0]  # centre-front column
    # use outer-normal estimate
    nrm = np.stack([np.zeros(len(C)), -np.ones(len(C)), np.zeros(len(C))], 1)
    X = np.array([1.0, 0, 0])
    w = 0.042
    off = 0.010
    G = np.stack([C - X * w + nrm * off, C + nrm * (off + 0.002), C + X * w + nrm * off], 1)
    part = Part("08_Front_Zipper")
    icols = [0, 1, 2]
    U, V = pattern_uv(G, icols, 1)
    add_grid(part, G, U, V, "zipper", "zip_tape", cols=icols, outward=lambda c: np.array([0, -1.0, 0]))
    if detail:
        seg = np.linalg.norm(np.diff(C, axis=0), axis=1)
        s = np.concatenate([[0], np.cumsum(seg)])
        pitch = 0.0145
        for k, t in enumerate(np.arange(0.01, s[-1] - 0.03, pitch)):
            p = np.array([np.interp(t, s, C[:, i]) for i in range(3)]) + nrm[0] * (off + 0.004)
            sx = 1 if k % 2 else -1
            box(part, p + X * sx * 0.004, np.eye(3)[[0, 1, 2]], (0.0105, 0.0045, 0.0050),
                "zipper_teeth", "metal")
    return part, C, nrm[0], off


def build_hardware(lod, zip_top, body_P):
    detail = LOD[lod]["detail"]
    part = Part("09_Zipper_Hardware")
    sides = 10 if detail else 4
    # slider at the top of the zipper + pull tab hanging down
    z0 = zip_top
    box(part, z0 + np.array([0, -0.020, -0.025]), np.eye(3), (0.028, 0.010, 0.032), "hardware", "metal")
    pull = [z0 + np.array([0, -0.034, -0.03 - 0.10 * t]) + np.array([0, -0.008 * math.sin(t * 3), 0])
            for t in np.linspace(0, 1, 6)]
    tube_along(pull, 0.011 if detail else 0.014, 6 if detail else 4, "hardware", "metal", part)
    # metal grommets + hem drawcord toggles with clips (as in the reference: hanging loops)
    for side in (1, -1):
        th = math.radians(38) * side
        x, y = superellipse(th, 1.005, 0.628, 2.7)
        base = np.array([x, y, 2.76])
        out = np.array([math.sin(th), -math.cos(th), 0])
        ring = [base + out * 0.012 + 0.020 * np.array([math.cos(a) * math.cos(th), math.cos(a) * math.sin(th), math.sin(a)])
                for a in np.linspace(0, 2 * np.pi, 9 if detail else 6)]
        if detail:
            tube_along(ring, 0.006, sides, "hardware", "metal", part, cap=False)
        cord = [base + out * (0.02 + 0.02 * math.sin(t * math.pi)) + np.array([0, 0, -0.17 * t]) for t in np.linspace(0, 1, 8 if detail else 4)]
        tube_along(cord, 0.011, sides, "cord", "cord", part)
        end = cord[-1]
        # stopper + teardrop clip
        tube_along([end + np.array([0, 0, 0.02]), end - np.array([0, 0, 0.035])], 0.022, sides, "hardware", "metal", part)
        loop = [end - np.array([0, 0, 0.05]) + 0.032 * np.array([math.sin(a) * math.cos(th), math.sin(a) * math.sin(th), -0.04 / 0.032 - math.cos(a) * 1.4])
                for a in np.linspace(0, 2 * np.pi, 11 if detail else 5)]
        tube_along(loop, 0.007, sides, "hardware", "metal", part, cap=False)
    # hood drawstrings with aglets, exit eyelets at the hood front edge near the neck
    for side in (1, -1):
        top = np.array([0.30 * side, -0.33, 4.16])
        pts = [top + np.array([0.02 * side * math.sin(t * 2), -0.05 * math.sin(t * math.pi) - 0.02 * t, -0.50 * t]) for t in np.linspace(0, 1, 10 if detail else 5)]
        tube_along(pts, 0.0125, sides, "cord", "cord", part)
        tip = pts[-1]
        tube_along([tip + np.array([0, 0, 0.005]), tip - np.array([0, 0, 0.07])], 0.0145, sides, "hardware", "metal", part)
        if detail:
            ring = [top + np.array([0, -0.004, 0.02]) + 0.02 * np.array([math.cos(a), -0.2, math.sin(a)]) for a in np.linspace(0, 2 * np.pi, 9)]
            tube_along(ring, 0.006, sides, "hardware", "metal", part, cap=False)
    return part


def surface_patch(part, P_func, rect, res, lift, island, mat, rim=0.008):
    """Raised label conforming to a surface. P_func(u, v) -> (point, normal) for
    u,v in [0,1] across `rect`. Builds a top face grid + side walls."""
    nu, nv = res
    U = np.linspace(0, 1, nu + 1)
    V = np.linspace(0, 1, nv + 1)
    top = np.zeros((nv + 1, nu + 1, 3))
    low = np.zeros_like(top)
    for j, v in enumerate(V):
        for i, u in enumerate(U):
            p, n = P_func(u, v)
            top[j, i] = p + n * lift
            low[j, i] = p - n * 0.004
    w, h = rect
    UU = (U[None, :] - 0.5) * w * np.ones((nv + 1, 1))
    VV = V[:, None] * h * np.ones((1, nu + 1))
    pn = P_func(0.5, 0.5)[1]
    add_grid(part, top, UU, VV, island, mat, cols=list(range(nu + 1)), outward=lambda c: pn)
    # walls along the border loop
    loop_t = list(top[0, :]) + list(top[1:, -1]) + list(top[-1, -2::-1]) + list(top[-2:0:-1, 0])
    loop_l = list(low[0, :]) + list(low[1:, -1]) + list(low[-1, -2::-1]) + list(low[-2:0:-1, 0])
    G = np.stack([np.array(loop_l), np.array(loop_t)], 0)
    cen = top.reshape(-1, 3).mean(0)
    icols = list(range(G.shape[1])) + [0]
    Uw, Vw = pattern_uv(G, icols, 0)
    add_grid(part, G, Uw * 0 + 0.001, Vw * 0 + 0.001, island + "_edge", mat, cols=icols,
             outward=lambda c: (c - cen) - pn * np.dot(c - cen, pn))
    return top


def body_surface_fn(body_P, theta0, row0, du_cols, dv_rows):
    """Bilinear sampler on the hero body grid around (theta0, row0) for patches."""
    rows, cols, _ = body_P.shape
    n = grid_normals(body_P, True)
    k0 = int(round(theta0 / (2 * math.pi) * cols)) % cols

    def f(u, v):
        cu = (u - 0.5) * du_cols
        cv = row0 + (v - 0.5) * dv_rows
        c = k0 + cu
        i0, j0 = int(math.floor(c)), int(math.floor(cv))
        fu, fv = c - i0, cv - j0
        pts = [body_P[j0 + dj, (i0 + di) % cols] for dj in (0, 1) for di in (0, 1)]
        nn = [n[j0 + dj, (i0 + di) % cols] for dj in (0, 1) for di in (0, 1)]
        wts = [(1 - fu) * (1 - fv), fu * (1 - fv), (1 - fu) * fv, fu * fv]
        p = sum(w * q for w, q in zip(wts, pts))
        m = sum(w * q for w, q in zip(wts, nn))
        m = m / np.linalg.norm(m)
        if np.dot(m, np.array([p[0], p[1], 0])) < 0:
            m = -m
        return p, m

    return f


def build_patches(lod, body_hero_P, body_lod_P):
    detail = LOD[lod]["detail"]
    part = Part("10_Chest_Patches")
    P = body_hero_P
    rows = P.shape[0]
    cols = P.shape[1]
    zrow = lambda z: int(np.argmin(np.abs(P[:, cols // 8, 2] - z)))  # noqa: E731
    res = (6, 4) if detail else (2, 1)
    # wearer's left chest: SPACE CLUB woven label (below the printed SC monogram)
    colw = cols / (2 * math.pi)  # columns per radian
    f = body_surface_fn(P, math.radians(31), zrow(3.50), 0.30 / 1.0 * colw / 0.95 * 1.0, 0)
    # approximate width in columns: arc ~ 1.0 stud per ~ (cols/4)/1.5 cols
    stud_cols = (cols / 4) / 1.55
    stud_rows = (rows - 1) / 1.75
    for name, th, z, w, h in (("patch_club", 31, 3.47, 0.36, 0.12),
                              ("patch_tech", -33, 3.63, 0.30, 0.17)):
        f = body_surface_fn(P, math.radians(th), zrow(z), w * stud_cols, h * stud_rows)
        surface_patch(part, f, (w, h), res, 0.006, name, "patch")
    return part


def build_sleeve_patch(lod, side, P_sleeve, s_arr, phi_arr):
    """Rectangular strap patch over the stripes on the upper sleeve."""
    detail = LOD[lod]["detail"]
    part = Part("sleeve_patch")
    s0, ds = 0.20, 0.10
    w = 0.30

    def f(u, v):
        s = np.array([s0 + (v - 0.5) * ds])
        r = sleeve_radius(s)[0] + 0.03
        phi = np.array([(u - 0.5) * w / r])
        p = sleeve_surface(side, s, phi, True, extra=0.0)[0, 0]
        p2 = sleeve_surface(side, s, phi, True, extra=0.05)[0, 0]
        n = (p2 - p) / np.linalg.norm(p2 - p)
        return p + n * 0.03, n

    surface_patch(part, f, (w, 0.22), (6, 4) if detail else (2, 1), 0.012,
                  "patch_sleeve", "patch")
    return part


def build_stripes(side, lod):
    """Raised taped stripes (hero only). Constant physical width along the sleeve."""
    part = Part("11_Sleeve_Stripes")
    rows = 140
    s = np.linspace(0.015, 0.995, rows)
    r = sleeve_radius(s)
    for k in (-1, 0, 1):
        centre = k * (STRIPE_W + STRIPE_GAP)
        cols = 4
        off = np.linspace(-STRIPE_W / 2, STRIPE_W / 2, cols)
        phi = (centre + off[None, :]) / (r[:, None] + 0.01)
        P = sleeve_surface(side, s, phi, True, extra=0.0035)
        P = collide_sleeve(P, s)
        icols = list(range(cols))
        U, V = pattern_uv(P, icols, 0)
        A, _ = sleeve_axis(side, s)
        add_grid(part, P, U + centre - STRIPE_W / 2, V, "stripe_L" if side > 0 else "stripe_R", "stripe", cols=icols,
                 outward=lambda c: c - A[np.argmin(np.linalg.norm(A - c, axis=1))])
    return part


# --------------------------------------------------------------------------------------
# Avatar stand-in (preview / fitting only)
# --------------------------------------------------------------------------------------


def build_mannequin():
    part = Part("Mannequin_RobloxProportions")
    cols = 48
    zs = np.linspace(TORSO_KEYS[0, 0], TORSO_KEYS[-1, 0], 40)
    P = np.zeros((len(zs), cols, 3))
    for j, z in enumerate(zs):
        a, b, n = torso_profile(z)
        ring = resample_ring(a, b, n, 0, cols)
        P[j, :, 0], P[j, :, 1], P[j, :, 2] = ring[:, 0], ring[:, 1], z
    U, V = pattern_uv(P, list(range(cols)) + [0], 0)
    add_grid(part, P, U, V, "body", "skin", closed_u=True, outward=lambda c: np.array([c[0], c[1], 0]))
    # head (ellipsoid)
    th = np.linspace(0, np.pi, 24)
    ph = np.linspace(0, 2 * np.pi, 40, endpoint=False)
    H = HEAD_C + np.stack([np.sin(th)[:, None] * np.cos(ph)[None] * HEAD_R[0],
                           np.sin(th)[:, None] * np.sin(ph)[None] * HEAD_R[1],
                           np.cos(th)[:, None] * np.ones_like(ph)[None] * HEAD_R[2]], -1)
    U, V = pattern_uv(H, list(range(40)) + [0], 0)
    add_grid(part, H, U, V, "body", "skin", closed_u=True, outward=lambda c: c - HEAD_C)
    # arms, legs
    for side in (1, -1):
        J = SHOULDER_JOINT * np.array([side, 1, 1])
        D = ARM_DIR * np.array([side, 1, 1])
        L = np.linspace(-0.12, UPPER_ARM + FORE_ARM + HAND, 30)
        r = np.interp(L, [-0.12, 0.0, 0.5, 0.98, 1.88, 1.95, 2.2, 2.3],
                      [0.05, 0.23, 0.23, 0.21, 0.165, 0.19, 0.17, 0.04])
        tube_along(J + D * L[:, None], r, 20, "body", "skin", part)
        hipJ = np.array([0.34 * side, 0, 2.05])
        L2 = np.linspace(0, 2.05, 20)
        pts = hipJ + np.array([0.03 * side, 0, -1]) * L2[:, None]
        tube_along(pts, np.interp(L2, [0, 0.9, 1.9, 2.05], [0.32, 0.25, 0.2, 0.1]), 20, "body", "skin", part)
    return part


# --------------------------------------------------------------------------------------
# Assembly
# --------------------------------------------------------------------------------------


def build_all(lod):
    parts = {}
    body, P = build_body(lod)
    hero_P = P if lod == "hero" else body_grid("hero")[0]
    parts[body.name] = body
    for side in (1, -1):
        sl, Ps, s, phi = build_sleeve(side, lod)
        patch = build_sleeve_patch(lod, side, Ps, s, phi)
        parts[sl.name] = sl
        key = "10_Chest_Patches"
        parts.setdefault("_sleeve_patches", []).append(patch)
        parts[build_cuff(side, lod).name] = build_cuff(side, lod)
    outer, inner, _, _ = build_hood(lod)
    parts[outer.name] = outer
    parts[inner.name] = inner
    zp, C, nrm, off = build_zipper(lod, P)
    parts[zp.name] = zp
    parts[build_hardware(lod, C[-1] + nrm * off, P).name] = build_hardware(lod, C[-1] + nrm * off, P)
    patches = build_patches(lod, hero_P, P)
    for sp in parts.pop("_sleeve_patches"):
        merge_into(patches, sp)
    parts[patches.name] = patches
    if lod == "hero":
        st = Part("11_Sleeve_Stripes")
        for side in (1, -1):
            merge_into(st, build_stripes(side, lod))
        parts[st.name] = st
    return parts


if __name__ == "__main__":
    for lod in ("game", "hero"):
        parts = build_all(lod)
        tot = 0
        for k, p in parts.items():
            print(f"{lod:5s} {k:22s} verts={len(p.verts):6d} tris={p.tris():6d}")
            tot += p.tris()
        print(lod, "TOTAL tris", tot)
