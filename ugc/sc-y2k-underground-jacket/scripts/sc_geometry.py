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

import functools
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
             outward=None, face_mask=None, flip=None, diag=None):
    """Add a (rows, ncols, 3) grid to `part`.

    U, V: (rows, len(cols)) pattern coordinates for the island columns (cols is a
    list of column indices in order, may wrap). `outward(P_face_centre) -> vec` is
    used to orient faces; UVs are mirrored if needed so prints never read backwards.
    diag: optional (rows-1, len(cols)-1) bools -> emit triangles, splitting each quad
    along a->c (True) or b->d, so two offset layers (shell / lining) share diagonals.
    """
    rows, ncols, _ = P.shape
    base = part.add_verts(P)
    if cols is None:
        cols = list(range(ncols)) + ([0] if closed_u else [])
    faces, fuv, fk = [], [], []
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
            fk.append((r, k))
    # orientation
    Vv = np.array(part.verts)
    flip_votes = 0
    for f in faces:
        p = Vv[f]
        n = np.cross(p[1] - p[0], p[3] - p[0]) + np.cross(p[2] - p[1], p[0] - p[1]) * 0
        if outward is not None and np.dot(n, outward(p.mean(0))) < 0:
            flip_votes += 1
    if flip is None:
        flip = flip_votes > len(faces) / 2
    if diag is not None:
        tf, tu = [], []
        for f, u, (r, k) in zip(faces, fuv, fk):
            sel = ((0, 1, 2), (0, 2, 3)) if diag[r, k] else ((0, 1, 3), (1, 2, 3))
            for t in sel:
                tf.append([f[i] for i in t])
                tu.append([u[i] for i in t])
        faces, fuv = tf, tu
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
    "game": dict(body_cols=36, body_rows=[1, 1, 1, 2, 2, 2, 2, 1, 1, 1, 1], sleeve_cols=20,
                 sleeve_rows=16, hood_cols=16, hood_rows=10, cuff_cols=16,
                 detail=False),
    "hero": dict(body_cols=160, body_rows=[3, 3, 4, 10, 16, 16, 12, 8, 6, 5, 4], sleeve_cols=112,
                 sleeve_rows=140, hood_cols=112, hood_rows=84, cuff_cols=128,
                 detail=True),
}

# --- Avatar: the official Roblox layered-clothing mannequin ---------------------------
# R15 joint positions of Roblox's Combined-Template / Clothing_Cage_Template in
# *template space* (origin at the hips, Z up, avatar faces -Y, 1 unit = 1 stud), as
# measured by scripts/measure_template.py. Body proportions further down come from
# scripts/measure_profile.py (rays cast against the template's clothing InnerCage).
TEMPLATE_BONES = {  # name: (head, tail)
    "Root": ((0.0, 0.0, 0.0), (0.0, 0.0, 0.01)),
    "HumanoidRootNode": ((0.0, 0.0, 0.0), (0.0, 0.0, 0.01)),
    "LowerTorso": ((0.0, 0.0, 0.0), (0.0, 0.0, 0.3311)),
    "UpperTorso": ((0.0, -0.0561, 0.3051), (0.0, -0.0561, 1.5398)),
    "Head": ((0.0, -0.0197, 1.6627), (0.0, -0.0197, 2.8973)),
    "LeftUpperArm": ((0.4696, -0.0121, 1.379), (0.8852, -0.0121, 0.8089)),
    "LeftLowerArm": ((0.8852, -0.0121, 0.8089), (1.3504, -0.193, 0.1213)),
    "LeftHand": ((1.3504, -0.193, 0.1213), (1.583, -0.2835, -0.2225)),
    "LeftUpperLeg": ((0.3122, -0.0633, -0.1232), (0.4943, -0.0213, -1.4365)),
    "LeftLowerLeg": ((0.4943, -0.0213, -1.4365), (0.6508, 0.0744, -2.7519)),
    "LeftFoot": ((0.6508, 0.0744, -2.9222), (0.6508, -0.4256, -2.9222)),
}
for _n in [k for k in TEMPLATE_BONES if k.startswith("Left")]:  # right side = mirror in X
    _h, _t = TEMPLATE_BONES[_n]
    TEMPLATE_BONES["Right" + _n[4:]] = ((-_h[0], _h[1], _h[2]), (-_t[0], _t[1], _t[2]))

# --- Design space ------------------------------------------------------------------
# The garment is modelled in a design space = template space scaled by 1/KS and lifted
# by Z_OFF. Pattern sizes, stitch pitch, hardware and print sizes are written in these
# units. build_all() maps every vertex back with to_template(): a uniform scale, so
# UVs and prints are not distorted.
KS = 0.70     # template studs per design unit
Z_OFF = 1.86  # design height of the template origin (hips)


def to_design(p):
    return np.asarray(p, float) / KS + np.array([0.0, 0.0, Z_OFF])


def to_template(p):
    return (np.asarray(p, float) - np.array([0.0, 0.0, Z_OFF])) * KS


def _bone(name):
    h, t = TEMPLATE_BONES[name]
    return to_design(h), to_design(t)


SHOULDER_JOINT, ELBOW = _bone("LeftUpperArm")
WRIST = _bone("LeftLowerArm")[1]
HAND_TIP = _bone("LeftHand")[1]
UPPER_ARM = float(np.linalg.norm(ELBOW - SHOULDER_JOINT))
FORE_ARM = float(np.linalg.norm(WRIST - ELBOW))
HAND = float(np.linalg.norm(HAND_TIP - WRIST))
ARM_DIR = (ELBOW - SHOULDER_JOINT) / UPPER_ARM  # upper arm: A-pose, ~36 deg from vertical
FORE_DIR = (WRIST - ELBOW) / FORE_ARM  # forearm: bent ~12 deg forward at the elbow
# arm radius along the arm (design units), from the template's arm cross-sections
ARM_R_KEYS = np.array([
    [0.0, 0.240], [0.2 * UPPER_ARM, 0.210], [0.4 * UPPER_ARM, 0.180], [UPPER_ARM, 0.150],
    [UPPER_ARM + 0.4 * FORE_ARM, 0.137], [UPPER_ARM + 0.8 * FORE_ARM, 0.100],
    [UPPER_ARM + FORE_ARM, 0.087], [UPPER_ARM + FORE_ARM + 0.3 * HAND, 0.120],
    [UPPER_ARM + FORE_ARM + HAND, 0.050],
])
HEAD_C = to_design([0.0, -0.11, 2.15])
HEAD_R = np.array([0.235, 0.33, 0.36]) / KS

# Template torso (fitting-preview mannequin and placeholder cage), design space.
TORSO_KEYS = np.array([  # z, a, b, n, yc
    [1.624, 0.737, 0.406, 3.0, -0.068],
    [1.817, 0.696, 0.469, 2.7, -0.060],
    [2.201, 0.596, 0.470, 3.1, -0.111],
    [2.587, 0.574, 0.449, 3.4, -0.145],
    [2.973, 0.593, 0.455, 3.4, -0.138],
    [3.357, 0.661, 0.464, 3.4, -0.102],
    [3.454, 0.684, 0.459, 3.4, -0.092],
    [3.743, 0.714, 0.419, 3.2, -0.052],
    [3.936, 0.671, 0.352, 2.8, -0.015],
    [4.031, 0.600, 0.301, 2.6, 0.003],
    [4.129, 0.470, 0.245, 2.4, 0.019],
    [4.224, 0.346, 0.236, 2.2, -0.019],
    [4.321, 0.261, 0.228, 2.0, -0.056],
    [4.431, 0.250, 0.214, 2.0, -0.071],
])

# Jacket body profile from inside the hem facing, round the hem, up to the neckline.
# Relaxed (not ballooning) fit for layered clothing: ~0.12-0.15 ease front and back,
# ~0.17-0.2 at the sides (the first, boxy version had up to 0.37 and read as puffed
# up on Roblox avatars); cropped hem just below the natural waist; the shoulder line
# slopes from the neck down to a seam dropped onto the upper arm.
BODY_KEYS = np.array([  # z, a, b, n, yc
    [2.72, 0.745, 0.540, 2.7, -0.12],
    [2.585, 0.757, 0.551, 2.7, -0.12],
    [2.575, 0.785, 0.573, 2.7, -0.12],
    [2.66, 0.795, 0.580, 2.7, -0.12],
    [2.90, 0.795, 0.580, 2.7, -0.12],
    [3.30, 0.840, 0.585, 2.7, -0.10],
    [3.68, 0.880, 0.560, 2.7, -0.06],
    [3.87, 0.880, 0.545, 2.7, -0.05],
    [4.00, 0.790, 0.510, 2.5, -0.04],
    [4.115, 0.650, 0.455, 2.3, -0.03],
    [4.18, 0.540, 0.400, 2.1, -0.03],
    [4.24, 0.440, 0.360, 2.0, -0.03],
])
HEM_Z = float(BODY_KEYS[2, 0])  # lowest point of the outer hem fold
NECK_Z = float(BODY_KEYS[-1, 0])  # neckline (back), where the hood is sewn on


def design_z(z):
    """Print / label heights are drawn on a reference block (hem 2.715, neckline
    4.165). Map them onto the current body so the artwork keeps its composition."""
    return HEM_Z + (z - 2.715) * (NECK_Z - HEM_Z) / (4.165 - 2.715)

HEM_INNER_ROWS = 2  # rows that belong to the folded-in hem facing (game LOD)
# Worn OPEN: the front zip is undone and the two front panels hang apart, a little
# wider at the hem. Gap between the two zip edges, by height:
FRONT_GAP = np.array([[2.575, 0.30], [3.20, 0.23], [3.90, 0.15], [4.30, 0.13]])
FACING_W = 0.12  # facing turned in behind each front edge (visible when open)
FACING_INSET = 0.035  # facing distance behind the shell
NECK_FRONT_DROP = 0.11
# deep dropped-shoulder armhole: the arm leaves the boxy body ~0.5 down the upper arm.
# c is the sleeve root (on the avatar's upper-arm axis, inside the side wall): the open
# root ring stays ~0.04 inside the body, its top just under the shoulder corner.
# The hole (y/z ellipse centred where the sleeve axis crosses the side wall) stays inside
# the sleeve's footprint on the wall, so no opening shows around the seam.
ARMHOLE = dict(c=np.array([0.80, -0.06, 3.48]), hz=3.445, ry=0.25, rz=0.34)
# The body wall is NOT cut open under the sleeve: when an emote lifts the arm, the
# sleeve root swings away from the body and the closed wall (jacket fabric) shows
# instead of a hole onto the avatar. Hidden while the arm hangs.
ARMHOLE_CUT = False
SLEEVE_ROOT_DIR = np.array([0.25, 0.0, -0.065])  # leaves the body ~15 deg below level

STRIPE_W, STRIPE_GAP = 0.058, 0.042
STRIPE_PHI = math.radians(18.0)  # stripe centre, rotated slightly to the front

# Hood, worn DOWN and collapsed into a pouch on the upper back (how a hood actually
# lies once pushed off the head): from the neck seam it stands up as a collar, folds
# over backwards, runs down the back (inner layer, lying on the jacket), turns at the
# bottom and comes back up on the outside (outer layer: the top of the hood, which
# is what you see from behind). The face opening becomes a crescent behind the neck,
# its edge running from the front of the neck round the neck sides to the tip.
# Every row of the hood grid is an arc from the left opening edge (rim) through the
# centre seam to the right rim.
HOOD_C_KEYS = np.array([  # v, depth off the jacket back (neckline back above it), z
    [0.00, 0.015, 4.250],  # neck seam                      -- centre seam (x = 0)
    [0.10, 0.060, 4.400],
    [0.18, 0.120, 4.470],  # collar top, folds over
    [0.26, 0.110, 4.385],
    [0.36, 0.045, 4.140],  # inner layer, on the back
    [0.48, 0.040, 3.880],
    [0.56, 0.065, 3.745],  # bottom of the pouch
    [0.64, 0.115, 3.760],
    [0.76, 0.130, 3.960],  # outer layer, coming back up
    [0.88, 0.160, 4.200],
    [1.00, 0.200, 4.380],  # tip (front of the hood when worn), just under the fold
])
HOOD_R_KEYS = np.array([  # v, x, y, z, psi  -- opening edge (rim), wearer's left;
    [0.00, 0.142, -0.387, 4.250, 162],  # front end of the neck seam  psi: angular
    [0.10, 0.270, -0.300, 4.360, 148],  # extent of the row arc (> 90: the row wraps
    [0.18, 0.400, -0.100, 4.400, 124],  # round the neck, wider than at its ends)
    [0.30, 0.480, 0.180, 4.330, 100],
    [0.45, 0.470, 0.400, 4.280, 90],  # over the shoulder blades
    [0.60, 0.420, 0.500, 4.290, 90],
    [0.75, 0.320, 0.540, 4.330, 90],
    [0.90, 0.170, 0.545, 4.365, 90],
    [1.00, 0.025, 0.535, 4.385, 90],
])
HOOD_REST = 0.035  # fabric rests this far off the jacket / the neck
HOOD_LINING = 0.022  # shell-to-lining distance
# The hood is sewn into the jacket's neckline: its first row IS the open neckline,
# zip edge to zip edge (front scoop included); the correction fades over these rows.
HOOD_SEAM_BLEND = 0.16
# Drawcord exit eyelets: on the hood shell, this far up the hood (v) and in from the
# opening edge (design units); the cords hang from them down over the chest.
EYELET_V, EYELET_IN = 0.06, 0.045
HOOD_CORD_LEN = 0.46

CUFF_LEN = 0.25
SLEEVE_END_L = 2.00  # along the arm from the shoulder joint, where the sleeve meets the cuff


def arm_point(L, side=1):
    """Point on the (bent) arm axis at arc length L from the shoulder joint."""
    m = np.array([side, 1.0, 1.0])
    if L <= UPPER_ARM:
        return (SHOULDER_JOINT + ARM_DIR * L) * m
    if L <= UPPER_ARM + FORE_ARM:
        return (ELBOW + FORE_DIR * (L - UPPER_ARM)) * m
    hd = (HAND_TIP - WRIST) / HAND
    return (WRIST + hd * (L - UPPER_ARM - FORE_ARM)) * m


def arm_dir(L, side=1):
    d = ARM_DIR if L <= UPPER_ARM else FORE_DIR
    return d * np.array([side, 1.0, 1.0])


def arm_radius(L):
    return float(np.interp(L, ARM_R_KEYS[:, 0], ARM_R_KEYS[:, 1]))


def arm_project(p, side=None):
    """Closest point on the arm polyline (upper arm, forearm, hand) of p's side:
    returns (L along the arm, distance from the axis, closest point)."""
    sd = side if side is not None else (1.0 if p[0] >= 0 else -1.0)
    m = np.array([sd, 1.0, 1.0])
    best = None
    L0 = 0.0
    for a, b in ((SHOULDER_JOINT, ELBOW), (ELBOW, WRIST), (WRIST, HAND_TIP)):
        a, b = a * m, b * m
        seg = b - a
        ln = float(np.linalg.norm(seg))
        t = float(np.clip(np.dot(p - a, seg) / (ln * ln), 0.0, 1.0))
        c = a + seg * t
        d = float(np.linalg.norm(p - c))
        if best is None or d < best[1]:
            best = (L0 + t * ln, d, c)
        L0 += ln
    return best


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
    hem = 1 - smoothstep(HEM_Z + 0.025, HEM_Z + 0.265, z)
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
    return (abs(p[0]) > 0.72 and ((p[1] - c[1]) / ARMHOLE["ry"]) ** 2
            + ((p[2] - ARMHOLE["hz"]) / ARMHOLE["rz"]) ** 2 < 1.0)


def front_gap(z):
    return float(np.interp(z, FRONT_GAP[:, 0], FRONT_GAP[:, 1]))


def front_open_dx(theta, z):
    """x shift that opens the front: each panel swings out to its zip edge at
    +-gap/2, fading to nothing at the side seam (theta = +-90 deg)."""
    t = np.angle(np.exp(1j * np.asarray(theta, float)))  # -pi..pi, 0 = centre front
    w = np.clip(1 - np.abs(t) / (np.pi / 2), 0, 1) ** 1.2
    g = np.interp(z, FRONT_GAP[:, 0], FRONT_GAP[:, 1])
    return np.sign(t + 1e-12) * 0.5 * g * w


def open_front(P, TH):
    """Closed body grid -> open one. Column 0 (centre front) becomes the left zip
    edge; the returned column is the right zip edge."""
    Po = P.copy()
    Re = P[:, 0].copy()
    Po[:, :, 0] += front_open_dx(TH, P[:, :, 2])
    Po[:, 0, 0] = P[:, 0, 0] + 0.5 * np.interp(P[:, 0, 2], FRONT_GAP[:, 0], FRONT_GAP[:, 1])
    Re[:, 0] = P[:, 0, 0] - 0.5 * np.interp(P[:, 0, 2], FRONT_GAP[:, 0], FRONT_GAP[:, 1])
    return Po, Re


def open_body_grid(lod):
    P, TH = body_grid(lod)
    Po, Re = open_front(P, TH)
    return Po, Re, TH


def front_panels(Po, Re):
    """(left panel grid, right panel grid): columns from the zip edge to the side seam
    (left) / from the side seam to the zip edge (right)."""
    cols = Po.shape[1]
    q = cols // 4
    left = Po[:, :q + 1]
    right = np.concatenate([Po[:, 3 * q:], Re[:, None]], 1)
    return left, right


def build_body(lod):
    P, TH = body_grid(lod)
    Po, Re = open_front(P, TH)
    rows, cols, _ = P.shape
    q = cols // 4
    part = Part("01_Main_Body")
    gap = np.interp(P[:, 0, 2], FRONT_GAP[:, 0], FRONT_GAP[:, 1])[:, None]

    def outward(c):
        return np.array([c[0], c[1], 0.0])

    def mask(Pg):
        def m(r, c0):
            # cut a face only if all its corners are in the hole: the opening never
            # grows past the ellipse (and the sleeve covering it) at coarse LODs
            if not ARMHOLE_CUT:
                return True
            quad = Pg[r:r + 2, [c0, c0 + 1]].reshape(-1, 3)
            return not all(in_armhole(qq) for qq in quad)
        return m

    # front panels: u measured from a virtual centre front (the closed zip line), so
    # the front prints keep their places
    Lg, Rg = front_panels(Po, Re)
    icl = list(range(Lg.shape[1]))
    U, V = pattern_uv(Lg, icl, 0)
    add_grid(part, Lg, U + gap / 2, V, "front", "shell", cols=icl, outward=outward, face_mask=mask(Lg))
    icr = list(range(Rg.shape[1]))
    U, V = pattern_uv(Rg, icr, len(icr) - 1)
    add_grid(part, Rg, U - gap / 2, V, "front", "shell", cols=icr, outward=outward, face_mask=mask(Rg))
    # back panel
    bcols = list(range(q, 3 * q + 1))
    U, V = pattern_uv(Po, bcols, bcols.index(2 * q))
    Pm = Po

    def mask_b(r, c0):
        if not ARMHOLE_CUT:
            return True
        quad = Pm[r:r + 2, [c0, c0 + 1]].reshape(-1, 3)
        return not all(in_armhole(qq) for qq in quad)
    add_grid(part, Po, U, V, "back", "shell", cols=bcols, outward=outward, face_mask=mask_b)
    # facings turned in behind the zip edges (seen when the jacket hangs open)
    j0 = 3 if lod == "hero" else HEM_INNER_ROWS
    for Pg, isl, edge, step in ((Lg, "facing_L", 0, 1), (Rg, "facing_R", Rg.shape[1] - 1, -1)):
        nrm = grid_normals(Pg, False)
        nrm[..., 2] = 0
        nrm /= np.linalg.norm(nrm, axis=2, keepdims=True) + 1e-12
        out_ = np.sign(np.sum(nrm[:, :, :2] * Pg[:, :, :2], axis=2, keepdims=True))
        nrm *= out_  # outward
        seg = np.linalg.norm(Pg[j0:, edge + step, :] - Pg[j0:, edge, :], axis=1).mean()
        k = max(1, int(round(FACING_W / max(seg, 1e-6))))
        cols_f = [edge + step * i for i in range(k + 1)]
        F = [Pg[j0:, edge]] + [Pg[j0:, c] - nrm[j0:, c] * FACING_INSET for c in cols_f[1:]]
        Fg = np.stack(F, 1)
        icf = list(range(Fg.shape[1]))
        U, V = pattern_uv(Fg, icf, 0)
        add_grid(part, Fg, U, V, isl, "shell", cols=icf, outward=lambda c: -np.array([c[0], c[1] + 0.1, 0.0]))
    return part, Po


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


def sleeve_axis(side, s):
    P0 = ARMHOLE["c"].copy()
    P1 = P0 + SLEEVE_ROOT_DIR  # leaves the body almost level, then drops
    P3 = cuff_axis(1, SLEEVE_END_L)
    P2 = P3 - FORE_DIR * 0.95  # near the elbow; end tangent = forearm, lines up with the cuff
    A = bezier(P0, P1, P2, P3, s)
    T = bezier_d(P0, P1, P2, P3, s)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    A[:, 0] *= side
    T[:, 0] *= side
    return A, T


def sleeve_radius(s):
    keys_s = np.array([0.0, 0.10, 0.32, 0.55, 0.78, 0.90, 0.965, 1.0])
    keys_r = np.array([0.300, 0.322, 0.330, 0.318, 0.298, 0.270, 0.240, 0.212])
    return np.interp(s, keys_s, keys_r)


def sleeve_root_oval(s):
    """Sleeve cross-section is taller than wide where it joins the deep armhole."""
    return 0.17 * (1.0 - smoothstep(0.0, 0.3, s))


def sleeve_frame(side, s):
    A, T = sleeve_axis(side, s)
    N = np.stack([-T[:, 2] * side, np.zeros_like(s), T[:, 0] * side], 1)  # outward/up, normal to T
    N /= np.linalg.norm(N, axis=1, keepdims=True)
    F = np.tile(np.array([0.0, -1.0, 0.0]), (len(s), 1))  # front, made normal to T
    F -= T * np.sum(T * F, axis=1, keepdims=True)
    F /= np.linalg.norm(F, axis=1, keepdims=True)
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
    # phi measured from the stripe line; local angle relative to N/F frame
    ang = phi + STRIPE_PHI
    r = (sleeve_radius(s)[:, None] * (1.0 + sleeve_root_oval(s)[:, None] * np.cos(2 * ang))
         + sleeve_offset(s[:, None], phi, detail) + extra)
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
    """Template torso at height z (design space): a, b, n, yc."""
    K = TORSO_KEYS
    return [float(np.interp(z, K[:, 0], K[:, i])) for i in (1, 2, 3, 4)]


def body_profile_at(z):
    """Jacket shell at height z: a, b, n, yc."""
    K = BODY_KEYS[3:]  # outer shell rows only
    return [float(np.interp(z, K[:, 0], K[:, i])) for i in (1, 2, 3, 4)]


def push_out_superellipse(p, a, b, n, margin, yc=0.0):
    F = (np.abs(p[0]) / a) ** n + (np.abs(p[1] - yc) / b) ** n
    lim = (1 + margin) ** n
    if F < lim:
        k = (lim / max(F, 1e-6)) ** (1.0 / n)
        p = p.copy()
        p[0] *= k
        p[1] = yc + (p[1] - yc) * k
    return p


def collide_sleeve(P, s):
    """Keep sleeves outside the jacket body (fabric resting on the torso) and
    outside the avatar arm."""
    rows, cols, _ = P.shape
    z_lo, z_hi = BODY_KEYS[2, 0] - 0.015, BODY_KEYS[7, 0] + 0.01
    for j in range(rows):
        w = smoothstep(0.10, 0.25, s[j])
        if w <= 0:
            continue
        for i in range(cols):
            p = P[j, i]
            if z_lo < p[2] < z_hi:
                a, b, n, yc = body_profile_at(p[2])
                q = push_out_superellipse(p, a, b, n, 0.012, yc)
                P[j, i] = p + (q - p) * w
    # avatar arm clearance; the root rows sit inside the jacket body (hidden), and
    # pushing them off the shoulder joint would lift the root ring out through the body
    for j in range(rows):
        wc = smoothstep(0.03, 0.12, s[j])
        if wc <= 0:
            continue
        for i in range(cols):
            P[j, i] = P[j, i] + (push_from_capsule(P[j, i], 0.09) - P[j, i]) * wc
    return P


def push_from_capsule(p, clearance):
    """Keep p at least arm radius + clearance away from the arm axis."""
    L, d, c = arm_project(p)
    rmin = arm_radius(max(L, 0.0)) + clearance
    if 1e-6 < d < rmin:
        return c + (p - c) / d * rmin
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


def cuff_axis(side, l):
    """Cuff centre line: the forearm line, so the cuff lines up with the sleeve end."""
    m = np.array([side, 1.0, 1.0])
    return (ELBOW + FORE_DIR * (l - UPPER_ARM)) * m


def build_cuff(side, lod):
    L = LOD[lod]
    cols = L["cuff_cols"]
    D = FORE_DIR * np.array([side, 1, 1])
    # profile along the arm: (L, radius)
    prof = np.array([
        [SLEEVE_END_L - 0.06, 0.205],
        [SLEEVE_END_L + 0.04, 0.199],
        [SLEEVE_END_L + CUFF_LEN - 0.02, 0.191],
        [SLEEVE_END_L + CUFF_LEN, 0.180],
        [SLEEVE_END_L + CUFF_LEN - 0.02, 0.168],
        [SLEEVE_END_L + 0.02, 0.176],
    ])
    if L["detail"]:
        prof = catmull(prof, [3, 10, 3, 3, 10])
    N = np.array([-D[2] * side, 0, D[0] * side])  # normal to D, outward/up
    N /= np.linalg.norm(N)
    F = np.array([0, -1.0, 0]) - D * (-D[1])  # front, made normal to D
    F /= np.linalg.norm(F)
    phi = np.linspace(0, 2 * np.pi, cols, endpoint=False)
    P = np.zeros((len(prof), cols, 3))
    for j, (l, r) in enumerate(prof):
        rr = r + (0.006 * np.sin(phi * 52) if L["detail"] else np.zeros(cols))
        ang = phi + STRIPE_PHI
        P[j] = cuff_axis(side, l) + rr[:, None] * (np.cos(ang)[:, None] * N + np.sin(ang)[:, None] * F)
    part = Part("06_Left_Cuff" if side > 0 else "07_Right_Cuff")
    icols = list(range(cols)) + [0]
    U, V = pattern_uv(P, icols, 0)
    centre = cuff_axis(side, SLEEVE_END_L + CUFF_LEN / 2)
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


def jacket_back_y(x, z):
    """y of the jacket's outer back surface at (x, z) (z clamped to the neckline)."""
    a, b, n, yc = body_profile_at(min(z, NECK_Z))
    t = min(abs(x) / a, 1.0)
    return yc + b * (1.0 - t ** n) ** (1.0 / n)


def cubic_keys(K, v):
    """Smooth (Catmull-Rom style, non-uniform) interpolation of key rows K[:, 1:]
    at parameters v, K[:, 0] being the key parameters."""
    t, Y = K[:, 0], K[:, 1:]
    m = np.gradient(Y, t, axis=0)
    out = np.zeros((len(v), Y.shape[1]))
    for n_, x in enumerate(v):
        k = int(np.clip(np.searchsorted(t, x) - 1, 0, len(t) - 2))
        h = t[k + 1] - t[k]
        s_ = (x - t[k]) / h
        h00, h10 = 2 * s_ ** 3 - 3 * s_ ** 2 + 1, s_ ** 3 - 2 * s_ ** 2 + s_
        h01, h11 = -2 * s_ ** 3 + 3 * s_ ** 2, s_ ** 3 - s_ ** 2
        out[n_] = h00 * Y[k] + h10 * h * m[k] + h01 * Y[k + 1] + h11 * h * m[k + 1]
    return out


def neckline_curve(lod):
    """The open jacket's neckline (top row of the body grid), from the wearer's right
    zip edge round the back to the left one: x < 0 first, like the hood's columns."""
    Po, Re, _ = open_body_grid(lod)
    return np.concatenate([Po[-1], Re[-1][None]], 0)[::-1]


def resample_polyline(N, f):
    """Points at arc-length fractions f (0..1) along polyline N."""
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(N, axis=0), axis=1))])
    t = np.asarray(f) * s[-1]
    return np.stack([np.interp(t, s, N[:, k]) for k in range(3)], 1)


def hood_keep_clear(q, rest=HOOD_REST, body=True):
    """Keep a hood point outside the jacket shell, the neck and the head. body=False
    (the rows next to the neck seam): only the avatar's neck / chest, since the
    shell's profile ignores the front neckline scoop."""
    q = q.copy()
    if q[2] < NECK_Z and body:
        a_, b_, n_, yc_ = body_profile_at(q[2])
        F = (abs(q[0]) / a_) ** n_ + (abs(q[1] - yc_) / b_) ** n_
        if F < (1 + rest / a_) ** n_:
            if q[1] > yc_ + 0.3 * b_:  # over the back: straight back out
                q[1] = max(q[1], jacket_back_y(q[0], q[2]) + rest)
            else:
                q = push_out_superellipse(q, a_, b_, n_, rest / a_, yc_)
    elif q[2] < TORSO_KEYS[-1, 0]:  # the neck
        a_, b_, n_, yc_ = torso_profile(q[2])
        q = push_out_superellipse(q, a_, b_, n_, 0.06 / a_, yc_)
    return push_from_head(q, 0.07)


HOOD_RELAX = 0.02  # relaxation iterations per (rows - 1)^2: same smoothing at any LOD


def relax_grid(P, W, iters, fixed_rows=(0,)):
    """Masked Laplacian smoothing of a grid: interior points move toward the mean of
    their 4 neighbours (weight W in 0..1); the two edge columns only along themselves,
    so an opening edge keeps its line. fixed_rows stay put."""
    P = P.copy()
    fr = list(fixed_rows)
    keep = P[fr].copy()
    for _ in range(iters):
        S = np.zeros_like(P)
        c = np.zeros(P.shape[:2] + (1,))
        S[1:] += P[:-1]
        c[1:] += 1
        S[:-1] += P[1:]
        c[:-1] += 1
        S[:, 1:-1] += P[:, :-2] + P[:, 2:]
        c[:, 1:-1] += 2
        P += (S / c - P) * (0.5 * W)[..., None]
        P[fr] = keep
    return P


def smooth_normals(P, iters):
    """Grid normals (du x dv), blurred over the 4-neighbourhood `iters` times."""
    n = grid_normals(P, False)
    n[-1] = n[-2]
    for _ in range(iters):
        S = n.copy()
        S[1:] += n[:-1]
        S[:-1] += n[1:]
        S[:, 1:] += n[:, :-1]
        S[:, :-1] += n[:, 1:]
        n = S / (np.linalg.norm(S, axis=2, keepdims=True) + 1e-12)
    return n


def hood_grid(lod):
    """Shell P and lining Pi of the laid-down hood, rows x cols x 3, and the sign
    that turns grid_normals(P) into the shell's outward normal."""
    P, Pi, sgn = _hood_grid(lod)
    return P.copy(), Pi.copy(), sgn


@functools.lru_cache(maxsize=None)
def _hood_grid(lod):
    L = LOD[lod]
    rows, cols = L["hood_rows"] + 1, L["hood_cols"] + 1
    v = np.linspace(0, 1, rows)
    C = cubic_keys(HOOD_C_KEYS, v)  # depth, z
    R = cubic_keys(HOOD_R_KEYS, v)  # x, y, z, psi
    uu1 = np.linspace(-1, 1, cols)
    P = np.zeros((rows, cols, 3))
    for j in range(rows):
        cz = C[j, 1]
        c = np.array([0.0, jacket_back_y(0.0, cz) + C[j, 0], cz])
        r, pm = R[j, :3], math.radians(R[j, 3])
        # elliptical arc from the centre seam (tangent along x) out to the rims:
        # c + A sin(psi) x + B (1 - cos psi) e, |psi| <= pm, through both rims
        psi = uu1 * pm
        A = r[0] / math.sin(pm)
        k = (1 - np.cos(psi)) / (1 - math.cos(pm))
        P[j, :, 0] = A * np.sin(psi)
        P[j, :, 1] = c[1] + (r[1] - c[1]) * k
        P[j, :, 2] = c[2] + (r[2] - c[2]) * k
    # sewn on: row 0 becomes the jacket's open neckline (same arc-length spacing), the
    # rows above follow it less and less -- the front ends start at the zip edges
    seg = np.linalg.norm(np.diff(P[0], axis=0), axis=1)
    N0 = resample_polyline(neckline_curve(lod), np.concatenate([[0], np.cumsum(seg)]) / seg.sum())
    P += (1 - smoothstep(0.0, HOOD_SEAM_BLEND, v))[:, None, None] * (N0 - P[0])[None]
    # the pouch bulges a little where it lies on the back (fabric volume)
    vv, uu = v[:, None], np.linspace(-1, 1, cols)[None, :]
    P[:, :, 1] += 0.03 * np.cos(uu * np.pi / 2) * bump(vv, 0.7, 0.18)
    def keep_clear_all(P):
        for j in range(1, rows):
            rest = HOOD_REST * smoothstep(0.0, 0.08, v[j])
            for i in range(cols):
                P[j, i] = hood_keep_clear(P[j, i], rest, body=v[j] >= 0.2)
        P[0] = N0

    keep_clear_all(P)
    # where the collar's fold runs out into the opening edge (over the shoulders) the
    # rows meet the edge almost tangentially and the sheet crumples: relax it there
    W = (smoothstep(0.03, 0.10, vv) * (1 - smoothstep(0.40, 0.55, vv))
         * smoothstep(0.20, 0.45, np.abs(uu)))
    P = relax_grid(P, W, max(1, int(round(HOOD_RELAX * (rows - 1) ** 2))))
    keep_clear_all(P)
    # soft folds (along smoothed normals, so they never crumple the sheet)
    nb = (rows - 1) / 84.0  # normal blur radius scales with the grid (hero: 84 rows)
    n = smooth_normals(P, int(round(4 * nb)))
    d = 0.014 * np.sin(uu * 6.0 + vv * 9.0) * smoothstep(0.05, 0.3, vv)
    if L["detail"]:
        d = d + (0.008 * np.sin(uu * 15 - vv * 21) * smoothstep(0.1, 0.4, vv)
                 + 0.012 * np.sin(vv * 25 + uu * 3) * smoothstep(0.4, 0.6, np.abs(uu)) * smoothstep(0.05, 0.3, vv))
    d *= 1 - smoothstep(0.85, 1.0, np.abs(uu))  # the rim stays clean
    # ... and so do the tight fold over the shoulders and the small tip row
    Wf = (smoothstep(0.05, 0.12, vv) * (1 - smoothstep(0.38, 0.50, vv))
          * smoothstep(0.30, 0.55, np.abs(uu)))
    Wb = bump(vv, 0.56, 0.07) * np.ones_like(uu)  # the pouch's bottom turn
    d *= (1 - 0.85 * Wf) * (1 - 0.6 * Wb) * (1 - smoothstep(0.88, 1.0, vv))
    P = P + n * d[..., None]
    # lining: offset to the inside of the pouch. du x dv points away from the inside
    # (checked at the collar's back centre, where outside = away from the neck).
    n = smooth_normals(P, int(round(6 * nb)))
    jc = int(round(0.10 * (rows - 1)))
    sgn = 1.0 if n[jc, cols // 2, 1] > 0 else -1.0
    # both layers close into the neck seam
    lw = (0.25 + 0.75 * smoothstep(0.0, 0.10, vv)) * (1 - 0.65 * Wf) * (1 - 0.6 * Wb) * (1 - 0.5 * smoothstep(0.9, 1.0, vv))
    Pi = P - sgn * n * HOOD_LINING * lw[..., None]
    return P, Pi, sgn


def build_hood(lod):
    P, Pi, sgn = hood_grid(lod)
    rows, cols, _ = P.shape
    icols = list(range(cols))
    flip = sgn < 0  # faces wind du x dv: keep them facing out of the pouch
    # shell and lining are split into triangles along the same diagonals (the shorter
    # one of the shell's quad): with independent splits a bent quad of the lining
    # can cross its shell twin
    ac = np.linalg.norm(P[:-1, :-1] - P[1:, 1:], axis=2)
    bd = np.linalg.norm(P[:-1, 1:] - P[1:, :-1], axis=2)
    diag = ac <= bd
    outer = Part("04_Hood_Outer")
    U, V = pattern_uv(P, icols, cols // 2)
    add_grid(outer, P, U, V, "hood_out", "shell", cols=icols, flip=flip, diag=diag)
    inner = Part("05_Hood_Inner")
    U, V = pattern_uv(Pi, icols, cols // 2)
    add_grid(inner, Pi, U, V, "hood_in", "lining", cols=icols, flip=not flip, diag=diag)
    # rim: stitch shell and lining along the opening edge (cols 0 and -1) and the
    # tip row, so the hood reads as a thick, double-layer piece.
    rim = Part("hood_rim")
    du = np.gradient(P, axis=1)
    for col, sd in ((0, -1.0), (cols - 1, 1.0)):
        Gr = np.stack([P[:, col], Pi[:, col]], 1)  # rows x 2
        U = np.stack([np.zeros(rows), np.full(rows, HOOD_LINING)], 1)
        segv = np.linalg.norm(np.diff(Gr[:, 0], axis=0), axis=1)
        Vv = np.concatenate([[0], np.cumsum(segv)])[:, None] * np.ones((1, 2))
        edge_out = du[:, col] * sd
        add_grid(rim, Gr, U, Vv, "hood_rim", "lining", cols=[0, 1],
                 outward=lambda c, e=edge_out, g=Gr: e[np.argmin(np.linalg.norm(g[:, 0] - c, axis=1))])
    Gr = np.stack([P[-1], Pi[-1]], 0)  # 2 x cols
    segu = np.linalg.norm(np.diff(Gr[0], axis=0), axis=1)
    Uu = np.concatenate([[0], np.cumsum(segu)])[None, :] * np.ones((2, 1))
    Vv = np.stack([np.zeros(cols), np.full(cols, HOOD_LINING)], 0) + 0.6
    tip_out = P[-1].mean(0) - P[-2].mean(0)
    add_grid(rim, Gr, Uu, Vv, "hood_rim", "lining", cols=list(range(cols)), outward=lambda c: tip_out)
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


def build_zipper(lod, Po, Re):
    """Open separating zip: one tape along each front edge, teeth on the edge (hero).
    Returns the part and, per side, (edge points, outward normals, across-tape dirs)."""
    detail = LOD[lod]["detail"]
    j0 = 3 if lod == "hero" else HEM_INNER_ROWS  # start at the hem edge
    Lg, Rg = front_panels(Po, Re)
    part = Part("08_Front_Zipper")
    off = 0.006
    sides = {}
    v_shift = 0.0
    for side, Pg, edge, step in ((1, Lg, 0, 1), (-1, Rg, Rg.shape[1] - 1, -1)):
        E = Pg[j0:, edge]
        t = Pg[j0:, edge + step] - E  # across the tape, into the panel
        t /= np.linalg.norm(t, axis=1, keepdims=True)
        T = np.gradient(E, axis=0)  # along the edge (up)
        T /= np.linalg.norm(T, axis=1, keepdims=True)
        n = np.cross(t, T) * side  # out of the shell
        if np.mean(n[:, 1]) > 0:
            n = -n
        G = np.stack([E - t * 0.010 + n * off, E + t * 0.010 + n * (off + 0.002), E + t * 0.040 + n * off], 1)
        U = np.tile(np.array([-0.010, 0.010, 0.040]) * side, (G.shape[0], 1))
        segv = np.linalg.norm(np.diff(E, axis=0), axis=1)
        Vv = np.concatenate([[0], np.cumsum(segv)])[:, None] * np.ones((1, 3)) + v_shift
        v_shift = Vv[-1, 0] + 0.06  # the second tape sits after the first in UV
        add_grid(part, G, U, Vv, "zipper", "zip_tape", cols=[0, 1, 2], outward=lambda c, nn=n.mean(0): nn)
        if detail:
            s_ = np.concatenate([[0], np.cumsum(segv)])
            pitch = 0.029
            start = 0.01 if side > 0 else 0.01 + pitch / 2
            for tt in np.arange(start, s_[-1] - 0.03, pitch):
                k = int(np.clip(np.searchsorted(s_, tt), 1, len(s_) - 1))
                f = (tt - s_[k - 1]) / (s_[k] - s_[k - 1])
                p = E[k - 1] * (1 - f) + E[k] * f
                ax = np.array([t[k], n[k], T[k]])
                box(part, p - t[k] * 0.001 + n[k] * (off + 0.004), ax, (0.0105, 0.0045, 0.0050),
                    "zipper_teeth", "metal")
        sides[side] = (E, n, t)
    return part, sides


def build_hardware(lod, zip_sides, body_P):
    detail = LOD[lod]["detail"]
    part = Part("09_Zipper_Hardware")
    sides = 10 if detail else 4
    # open separating zip: slider parked at the bottom of the wearer's right tape with
    # its pull hanging down; retainer box / insertion pin at the bottom of each tape
    for side in (1, -1):
        E, n, t = zip_sides[side]
        b0 = E[0] + n[0] * 0.012
        ax = np.array([t[0], n[0], [0, 0, 1.0]])
        box(part, b0 + np.array([0, 0, 0.022]), ax, (0.014, 0.008, 0.022), "hardware", "metal")
        if side < 0:
            z0 = b0 + np.array([0, 0, 0.075])
            box(part, z0 + n[0] * 0.006, ax, (0.024, 0.010, 0.030), "hardware", "metal")
            pull = [z0 + n[0] * (0.020 + 0.010 * math.sin(tt * 3)) + np.array([0, 0, -0.025 - 0.10 * tt])
                    for tt in np.linspace(0, 1, 6)]
            tube_along(pull, 0.011 if detail else 0.014, 6 if detail else 4, "hardware", "metal", part)
    # metal grommets + hem drawcord toggles with clips (as in the reference: hanging loops)
    for side in (1, -1):
        th = math.radians(38) * side
        z_g = BODY_KEYS[2, 0] + 0.045  # just above the hem fold
        a, b, n, yc = body_profile_at(z_g)
        x, y = superellipse(th, a, b, n, yc)
        x += float(front_open_dx(th, z_g))
        base = np.array([x, y, z_g])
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
    # hood drawcords: out through metal eyelets on the hood's front ends, hanging down
    # over the chest, aglet at the end
    for side, (c, nrm, t, X) in hood_cords().items():
        n_ = len(X)
        pts = X if detail else X[[0, 1, n_ // 3, 2 * n_ // 3, n_ - 1]].copy()
        if not detail:  # clear of the coarse game chest (cords were draped on the hero body)
            pts[2:, 1] -= 0.018
        tube_along(pts, HOOD_CORD_R, sides, "cord", "cord", part)
        d = X[-1] - X[-2]
        d /= np.linalg.norm(d)
        tube_along([X[-1] - d * 0.005, X[-1] + d * 0.07], 0.0145, sides, "hardware", "metal", part)
        if detail:
            b = np.cross(nrm, t)
            ring = [c + nrm * 0.004 + 0.017 * (math.cos(a) * t + math.sin(a) * b)
                    for a in np.linspace(0, 2 * np.pi, 13)]
            tube_along(ring, 0.0055, sides, "hardware", "metal", part, cap=False)
    return part


HOOD_CORD_R = 0.0125


def hood_eyelets():
    """Drawcord eyelets on the (hero) hood shell, per side: centre, outward normal,
    unit tangent along the hood row."""
    P, _, sgn = hood_grid("hero")
    rows, cols, _ = P.shape
    n = grid_normals(P, False) * sgn
    du = np.gradient(P, axis=1)
    j = int(round(EYELET_V * (rows - 1)))
    out = {}
    for side, rim, step in ((1, cols - 1, -1), (-1, 0, 1)):
        s, i = 0.0, rim
        while s < EYELET_IN:
            s += float(np.linalg.norm(P[j, i + step] - P[j, i]))
            i += step
        out[side] = (P[j, i], n[j, i], du[j, i] / np.linalg.norm(du[j, i]))
    return out


@functools.lru_cache(maxsize=None)
def hood_cords(nseg=24, iters=320):
    """Each drawcord leaves its eyelet along the hood's normal and hangs under gravity,
    resting on the hood's front and the chest: a small position-based simulation (chain
    of fixed-length links) against the front of the hero hood shell and open body.
    Returns {side: (eyelet centre, normal, tangent, cord polyline)}."""
    P, _, sgn = hood_grid("hero")
    Hn = grid_normals(P, False) * sgn
    k = int(0.35 * P.shape[0])  # the hood's front ends / collar
    Po, Re, _ = open_body_grid("hero")
    Bd = np.concatenate([Po, Re[:, None]], 1)
    Bn = grid_normals(Bd, False)
    Bn *= np.sign(np.sum(Bn[..., :2] * Bd[..., :2], axis=2, keepdims=True))  # outward
    sel = (Bd[..., 1] < -0.12) & (Bd[..., 2] > 3.2)
    CP = np.concatenate([P[:k].reshape(-1, 3), Bd[sel]])
    CN = np.concatenate([Hn[:k].reshape(-1, 3), Bn[sel]])
    clr = HOOD_CORD_R + 0.006
    seg = HOOD_CORD_LEN / nseg
    out = {}
    for side, (c, nrm, t) in hood_eyelets().items():
        p1 = c + nrm * 0.02
        X = np.array([c - nrm * 0.01, p1] + [p1 - np.array([0, 0, seg * m]) for m in range(1, nseg + 1)])
        x0 = p1[0]
        for _ in range(iters):
            X[2:, 2] -= 0.003  # gravity
            for _ in range(3):  # inextensible links; X[0], X[1] are held by the eyelet
                for m in range(1, len(X) - 1):
                    d = X[m + 1] - X[m]
                    ln = float(np.linalg.norm(d))
                    corr = d * (ln - seg) / max(ln, 1e-9)
                    if m == 1:
                        X[m + 1] -= corr
                    else:
                        X[m] += corr * 0.5
                        X[m + 1] -= corr * 0.5
            Q = X[2:]
            idx = np.argmin(np.sum((Q[:, None, :] - CP[None]) ** 2, axis=2), axis=1)
            sd = np.sum((Q - CP[idx]) * CN[idx], axis=1)
            Q += CN[idx] * np.clip(clr - sd, 0, None)[:, None]
            Q[:, 0] += (x0 - Q[:, 0]) * 0.05  # friction: no sliding round the chest
            X[2:] = Q
        out[side] = (c, nrm, t, X)
    return out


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
        f = body_surface_fn(P, math.radians(th), zrow(design_z(z)), w * stud_cols, h * stud_rows)
        # game: lifted clear of the coarse (undraped) game body
        surface_patch(part, f, (w, h), res, 0.006 if detail else 0.02, name, "patch")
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


def tube_polyline(part, pts, radii, samples, sides, island, mat):
    """Tube through a polyline (arc-length sampled) with radius keyed along it."""
    pts = np.asarray(pts, float)
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    t = np.linspace(0, s[-1], samples)
    P = np.stack([np.interp(t, s, pts[:, i]) for i in range(3)], 1)
    rk = np.asarray(radii, float)
    tube_along(P, np.interp(t / s[-1], rk[:, 0], rk[:, 1]), sides, island, mat, part)


def build_mannequin():
    """Fitting-preview stand-in for the official Roblox mannequin, rebuilt from the
    template measurements (torso slices, bone positions, limb radii). Template space."""
    part = Part("Mannequin_RobloxTemplateProportions")
    cols = 48
    zs = np.linspace(TORSO_KEYS[0, 0], TORSO_KEYS[-1, 0], 44)
    P = np.zeros((len(zs), cols, 3))
    for j, z in enumerate(zs):
        a, b, n, yc = torso_profile(z)
        ring = resample_ring(a, b, n, yc, cols)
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
    # arms (bent at the elbow), legs and feet along the template bones
    total = UPPER_ARM + FORE_ARM + HAND
    for side in (1, -1):
        m = np.array([side, 1.0, 1.0])
        pts = [(SHOULDER_JOINT - ARM_DIR * 0.12) * m, SHOULDER_JOINT * m, ELBOW * m, WRIST * m, HAND_TIP * m]
        rk = [[0.0, 0.06]] + [[(L + 0.12) / (total + 0.12), r] for L, r in ARM_R_KEYS]
        tube_polyline(part, pts, rk, 40, 20, "body", "skin")
        pre = "Left" if side > 0 else "Right"
        hip, knee = _bone(pre + "UpperLeg")
        ankle = _bone(pre + "LowerLeg")[1]
        tube_polyline(part, [hip + np.array([0, 0, 0.08]), hip, knee, ankle],
                      np.array([[0.0, 0.40], [0.03, 0.49], [0.25, 0.30], [0.45, 0.24], [0.5, 0.21],
                                [0.75, 0.17], [0.97, 0.12], [1.0, 0.08]]), 32, 20, "body", "skin")
        heel, toe = _bone(pre + "Foot")
        tube_polyline(part, [heel + np.array([0, 0.12, 0.02]), toe + np.array([0, 0, 0.02])],
                      [[0, 0.09], [0.5, 0.10], [1.0, 0.06]], 8, 14, "body", "skin")
    return part_to_template(part)


def part_to_template(part: Part) -> Part:
    """Design space -> Roblox template space (uniform scale + offset)."""
    if part.verts:
        part.verts = list(map(tuple, to_template(np.array(part.verts))))
    return part


# --------------------------------------------------------------------------------------
# Assembly
# --------------------------------------------------------------------------------------


def build_all(lod):
    parts = {}
    body, P = build_body(lod)  # P: the opened body grid
    hero_P = P if lod == "hero" else open_body_grid("hero")[0]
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
    _, Re = open_front(*body_grid(lod))
    zp, zsides = build_zipper(lod, P, Re)
    parts[zp.name] = zp
    hw = build_hardware(lod, zsides, P)
    parts[hw.name] = hw
    patches = build_patches(lod, hero_P, P)
    for sp in parts.pop("_sleeve_patches"):
        merge_into(patches, sp)
    parts[patches.name] = patches
    if lod == "hero":
        st = Part("11_Sleeve_Stripes")
        for side in (1, -1):
            merge_into(st, build_stripes(side, lod))
        parts[st.name] = st
    for p in parts.values():
        part_to_template(p)
    return parts


if __name__ == "__main__":
    for lod in ("game", "hero"):
        parts = build_all(lod)
        tot = 0
        for k, p in parts.items():
            print(f"{lod:5s} {k:22s} verts={len(p.verts):6d} tris={p.tris():6d}")
            tot += p.tris()
        print(lod, "TOTAL tris", tot)
