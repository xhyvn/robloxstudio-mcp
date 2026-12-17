"""
Y2K Racing Cropped Jacket (burgundy / black / off-white)
Cropped motorsport track jacket with a stand collar, full-length zip and balloon
sleeves — parametric garment geometry.

Pure numpy (no bpy) so the garment can be generated, inspected and unit-checked
outside Blender. Every garment piece is a parametric surface sampled on a grid.
UVs are computed as *flattened pattern pieces*: u = arc length around the piece
(measured from an anchor line), v = arc length along the piece. That keeps
texel density uniform and makes graphics (text, stripes, logos) undistorted on
the 3D surface, exactly like a real sewing pattern.

Units: 1 Blender unit = 1 stud. Z up. Avatar faces -Y.
Wearer's LEFT side = +X (appears on the right of a front-view image).

Two levels of detail are produced from the same functions:
  * "hero"  – dense mesh for close-up renders (zipper teeth, rib, straps …)
  * "game"  – low-poly mesh for Roblox Layered Clothing (triangle budget)
"""
from __future__ import annotations

import functools
import math
from dataclasses import dataclass, field

import os

import numpy as np

# "women": the cropped original. "men": hip-length, straighter body, straight sleeves
# (same colour blocking, graphics, shoulder and skinning fixes). "men_open": the men's
# cut worn unzipped, the fronts hanging open over whatever is worn underneath.
# "men_tee": not a jacket: a boxy black T-shirt layered over a white long-sleeve tee
# (one layered-clothing item, built by rj_tee.py on the same avatar fit). Set with
# run_pipeline.py --variant, which exports RJ_VARIANT before this module loads.
VARIANT = os.environ.get("RJ_VARIANT", "women")
if VARIANT not in ("women", "men", "men_open", "men_tee"):
    raise ValueError("RJ_VARIANT must be 'women', 'men', 'men_open' or 'men_tee', not %r" % VARIANT)
MEN = VARIANT.startswith("men")
OPEN = VARIANT.endswith("_open")
TEE = VARIANT.endswith("_tee")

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
                 sleeve_rows=16, collar_rows=2, cuff_cols=16,
                 detail=False),
    "hero": dict(body_cols=160, body_rows=[3, 3, 4, 10, 16, 16, 12, 8, 6, 5, 4], sleeve_cols=112,
                 sleeve_rows=140, collar_rows=14, cuff_cols=128,
                 detail=True),
}
if MEN:  # one more body segment (BODY_KEYS below), longer lower body
    LOD["game"]["body_rows"] = [1, 1, 1, 1, 2, 2, 2, 2, 1, 1, 1, 1]
    LOD["hero"]["body_rows"] = [3, 3, 4, 10, 24, 16, 16, 12, 8, 6, 5, 4]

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
if MEN:
    # Hip length: the hem sits on the hips, above the leg joints (z 1.69). Straight,
    # slightly boxy body (~0.2 ease at the sides, ~0.1 front and back at the hem),
    # same chest, shoulders and neckline as the women's cut.
    BODY_KEYS = np.array([  # z, a, b, n, yc
        [2.125, 0.775, 0.548, 2.7, -0.11],
        [1.99, 0.787, 0.560, 2.7, -0.11],
        [1.98, 0.815, 0.585, 2.7, -0.11],
        [2.065, 0.822, 0.592, 2.7, -0.11],
        [2.30, 0.822, 0.592, 2.7, -0.11],
        [2.90, 0.822, 0.590, 2.7, -0.11],
        [3.30, 0.850, 0.590, 2.7, -0.10],
        [3.68, 0.890, 0.565, 2.7, -0.06],
        [3.87, 0.890, 0.550, 2.7, -0.05],
        [4.00, 0.800, 0.515, 2.5, -0.04],
        [4.115, 0.655, 0.458, 2.3, -0.03],
        [4.18, 0.540, 0.400, 2.1, -0.03],
        [4.24, 0.440, 0.360, 2.0, -0.03],
    ])
if TEE:
    # Boxy black tee: hem on the hips (the white layer shows below it), ~0.10-0.13 ease
    # at the sides and front / back (room for the jacket over it), broad dropped
    # shoulders, crew neckline. Rows 0-2: the hem turned in, as on the jacket.
    BODY_KEYS = np.array([  # z, a, b, n, yc
        [2.20, 0.768, 0.540, 2.7, -0.11],
        [2.09, 0.780, 0.552, 2.7, -0.11],
        [2.08, 0.800, 0.568, 2.7, -0.11],
        [2.15, 0.805, 0.572, 2.7, -0.11],
        [2.40, 0.800, 0.570, 2.7, -0.11],
        [2.90, 0.800, 0.568, 2.7, -0.11],
        [3.30, 0.822, 0.566, 2.7, -0.10],
        [3.68, 0.850, 0.540, 2.7, -0.06],
        [3.88, 0.840, 0.522, 2.7, -0.05],
        [4.01, 0.740, 0.478, 2.5, -0.04],
        [4.12, 0.580, 0.410, 2.3, -0.03],
        [4.19, 0.450, 0.350, 2.1, -0.03],
        [4.23, 0.380, 0.322, 2.0, -0.03],
    ])
HEM_Z = float(BODY_KEYS[2, 0])  # lowest point of the outer hem fold
NECK_Z = float(BODY_KEYS[-1, 0])  # neckline (back), where the stand collar is sewn on


PRINT_HEM_Z = 2.575  # the women's (cropped) hem: prints keep their chest heights


def design_z(z):
    """Print / label heights are drawn on a reference block (hem 2.715, neckline
    4.165). Map them onto the chest of the current body so the artwork keeps its
    composition (the men's longer body adds length below it)."""
    return PRINT_HEM_Z + (z - 2.715) * (NECK_Z - PRINT_HEM_Z) / (4.165 - 2.715)

HEM_INNER_ROWS = 2  # rows that belong to the folded-in hem facing (game LOD)
# Worn CLOSED: the full-length zip is done up to the top of the collar. The two zip
# edges stay this far apart; the zip tapes and teeth fill the gap.
FRONT_GAP = np.array([[HEM_Z, 0.034], [4.60, 0.034]])
if OPEN:
    # Worn OPEN: the fronts hang apart, a little narrower at the hem (they fall in
    # toward the hips) and wider up the chest; the unzipped stand collar splays out.
    FRONT_GAP = np.array([[HEM_Z, 0.30], [3.00, 0.32], [3.80, 0.36], [4.10, 0.40],
                          [4.30, 0.48], [4.60, 0.56]])
if TEE:  # closed crew neck, no zip
    FRONT_GAP = np.array([[HEM_Z, 0.0], [4.60, 0.0]])
COLLAR_LINING_INSET = 0.022  # open collar: inner wall this far inside the collar shell
FACING_W = 0.08  # facing turned in behind each front edge (inside of the zip)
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
# The sleeve starts this far BEHIND the shoulder joint (inside the body, over the top
# of the arm) and is skinned rigidly to the upper arm. It then turns about its own
# root, like the avatar's arm: in any emote the root stays inside the jacket body and
# the arm stays inside the sleeve. (The first version set a dropped sleeve ~0.4 below
# the joint: lifting the arm swung that root out of the body, opening a gap at the
# shoulder and showing the back of the upper arm.)
SLEEVE_ROOT_BACK = 0.12

# Sleeve pattern line: column 0 of every sleeve / cuff ring sits on the outer top of
# the arm, rotated slightly to the front (centre of the black racing panel).
STRIPE_PHI = math.radians(18.0)

# Stand collar: rises from the neckline and leans in a little toward the neck. It
# inherits the front neckline drop, so it is lower at the front (clear of the chin).
COLLAR_H = 0.25
COLLAR_TOP = dict(a=0.365, b=0.315, n=2.0, yc=-0.04)  # top ring (neck clearance ~0.05)
if OPEN:
    # Worn open, the full-height stand collar rose to the jaw on a Roblox avatar: a
    # lower collar (60 %), dipping more at the front, with a little more neck room.
    COLLAR_H = 0.15
    NECK_FRONT_DROP = 0.16
    COLLAR_TOP = dict(a=0.385, b=0.335, n=2.0, yc=-0.04)
if TEE:  # crew neck rib: short, dipping at the front
    COLLAR_H = 0.075
    NECK_FRONT_DROP = 0.17
    COLLAR_TOP = dict(a=0.350, b=0.300, n=2.0, yc=-0.04)

CUFF_LEN = 0.25
SLEEVE_END_L = 2.00  # along the arm from the shoulder joint, where the sleeve meets the cuff
if TEE:  # white long sleeve to just short of the wrist, a short rib cuff
    CUFF_LEN = 0.13
    SLEEVE_END_L = 2.04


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
    nb = len(R)
    nc = L["collar_rows"]
    nrows = nb + nc
    P = np.zeros((nrows, cols, 3))
    TH = np.zeros((nrows, cols))
    for j, (z, a, b, n, yc) in enumerate(R):
        ring = resample_ring(a, b, n, yc, cols)
        P[j, :, 0], P[j, :, 1], TH[j] = ring[:, 0], ring[:, 1], ring[:, 2]
        P[j, :, 2] = z
    # stand collar: rings from the neckline ring to COLLAR_TOP, straight up
    z0, a0, b0, n0, yc0 = R[-1]
    for k in range(1, nc + 1):
        t = k / nc
        e = smoothstep(0.0, 0.6, t)  # leans in over the lower part, then stands
        ring = resample_ring(a0 + (COLLAR_TOP["a"] - a0) * e, b0 + (COLLAR_TOP["b"] - b0) * e,
                             n0 + (COLLAR_TOP["n"] - n0) * e, yc0 + (COLLAR_TOP["yc"] - yc0) * e, cols)
        j = nb - 1 + k
        P[j, :, 0], P[j, :, 1], TH[j] = ring[:, 0], ring[:, 1], ring[:, 2]
        P[j, :, 2] = z0 + COLLAR_H * t
    tparam = np.concatenate([np.linspace(0, 1, nb), np.ones(nc)])[:, None] * np.ones((1, cols))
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
    d = 0.005 * np.sin(th * 18 + 0.4) * hem  # structured waistband: light gathers only
    if L["detail"]:
        d += 0.003 * np.sin(th * 41 + 1.1) * hem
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
    if OPEN:
        build_collar_lining(part, Po, Re, lod)
    return part, Po


def build_collar_lining(part, Po, Re, lod):
    """Unzipped, the inside of the stand collar faces the viewer at its front ends:
    an inner wall from the neckline seam to the top, closed by a rim on the top edge
    (the closed jacket never shows it)."""
    nc = LOD[lod]["collar_rows"]
    full = np.concatenate([Po, Re[:, None]], 1)  # left zip edge -> round the back -> right zip edge
    C = full[-(nc + 1):]  # neckline row + collar rows
    nrm = grid_normals(C, False)
    nrm[..., 2] = 0
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True) + 1e-12
    nrm *= np.sign(np.sum(nrm[:, :, :2] * C[:, :, :2], axis=2, keepdims=True))  # outward
    I = C - nrm * COLLAR_LINING_INSET
    icl = list(range(C.shape[1]))
    U, V = pattern_uv(I, icl, C.shape[1] // 2)
    add_grid(part, I, U, V, "collar_lining", "shell", cols=icl,
             outward=lambda c: -np.array([c[0], c[1] + 0.04, 0.0]))
    # rim: outer top edge -> inner top edge, facing up
    Rg = np.stack([C[-1], I[-1]], 0)
    Vr = np.array([[0.0], [COLLAR_LINING_INSET]]) * np.ones((1, C.shape[1])) + V.max() + 0.03
    Ur = np.stack([U[-1], U[-1]], 0)
    add_grid(part, Rg, Ur, Vr, "collar_lining", "shell", cols=icl, outward=lambda c: np.array([0, 0, 1.0]))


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
    # The sleeve is set on the avatar's shoulder joint and follows the upper arm, so it
    # turns about the same pivot as the arm (see SLEEVE_ROOT_BACK).
    P0 = SHOULDER_JOINT - ARM_DIR * SLEEVE_ROOT_BACK
    P1 = SHOULDER_JOINT + ARM_DIR * 0.45
    P3 = cuff_axis(1, SLEEVE_END_L)
    P2 = P3 - FORE_DIR * 0.95  # near the elbow; end tangent = forearm, lines up with the cuff
    A = bezier(P0, P1, P2, P3, s)
    T = bezier_d(P0, P1, P2, P3, s)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    A[:, 0] *= side
    T[:, 0] *= side
    return A, T


def sleeve_radius(s):
    # balloon sleeve: full through the forearm, then gathered into the cuff. Kept
    # moderate (peak 0.345) so it doesn't read as puffed up on Roblox avatars. The
    # root (behind the shoulder joint) is a narrower cap over the top of the arm, so its
    # open end stays inside the jacket body whichever way the arm turns.
    keys_s = np.array([0.0, 0.035, 0.08, 0.16, 0.32, 0.55, 0.74, 0.86, 0.95, 1.0])
    keys_r = np.array([0.215, 0.265, 0.300, 0.318, 0.330, 0.342, 0.345, 0.318, 0.250, 0.190])
    if MEN:  # straight sleeve, gentle taper to the cuff
        keys_r = np.array([0.215, 0.265, 0.300, 0.306, 0.306, 0.298, 0.282, 0.262, 0.232, 0.200])
    return np.interp(s, keys_s, keys_r)


def sleeve_root_oval(s):
    """Round sleeve cross-section (the root turns with the arm, no armhole shaping)."""
    return 0.0 * s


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
        # only the lower sleeve, hanging beside the body: the upper sleeve keeps its
        # round section around the arm (flattening it onto the body would let the arm
        # through when it turns)
        w = smoothstep(0.30, 0.45, s[j])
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
        [SLEEVE_END_L - 0.06, 0.188],
        [SLEEVE_END_L + 0.04, 0.180],
        [SLEEVE_END_L + CUFF_LEN - 0.02, 0.172],
        [SLEEVE_END_L + CUFF_LEN, 0.162],
        [SLEEVE_END_L + CUFF_LEN - 0.02, 0.150],
        [SLEEVE_END_L + 0.02, 0.158],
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
    build_cuff_strap(part, side, lod, prof[: outer_rows])
    return part


CUFF_STRAP = dict(ang=math.radians(70.0), arc=0.34, w=0.075, lift=0.012)


def build_cuff_strap(part, side, lod, outer_prof):
    """Adjustable strap across the outside of the cuff, ending in a metal snap."""
    detail = LOD[lod]["detail"]
    D = FORE_DIR * np.array([side, 1, 1])
    N = np.array([-D[2] * side, 0, D[0] * side])
    N /= np.linalg.norm(N)
    F = np.array([0, -1.0, 0]) - D * (-D[1])
    F /= np.linalg.norm(F)
    lc = SLEEVE_END_L + CUFF_LEN * 0.5
    r = float(np.interp(lc, outer_prof[:, 0], outer_prof[:, 1]))
    S = CUFF_STRAP

    def f(u, v):
        ang = S["ang"] + (u - 0.5) * S["arc"] / r
        l = lc + (v - 0.5) * S["w"]
        n = math.cos(ang) * N + math.sin(ang) * F
        return cuff_axis(side, l) + n * r, n

    lift = S["lift"] if detail else 0.02
    surface_patch(part, f, (S["arc"], S["w"]), (8, 2) if detail else (2, 1), lift,
                  "strap_L" if side > 0 else "strap_R", "patch")
    p, n = f(0.88, 0.5)
    tip = p + n * (lift + 0.004)
    tube_along([tip - n * 0.006, tip + n * 0.010], 0.019, 12 if detail else 4, "hardware", "metal", part)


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
    """Separating zip, hem to collar top: one tape along each front edge, the teeth
    meeting in the middle when closed (hero). Returns the part and, per side, (edge
    points, outward normals, across-tape dirs)."""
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
    # closed zip: retainer box / insertion pin at the bottom of each tape, slider at the
    # top of the collar with its pull hanging down over the zip
    for side in (1, -1):
        E, n, t = zip_sides[side]
        b0 = E[0] + n[0] * 0.012
        ax = np.array([t[0], n[0], [0, 0, 1.0]])
        box(part, b0 + np.array([0, 0, 0.022]), ax, (0.014, 0.008, 0.022), "hardware", "metal")
    E, n, t = zip_sides[-1]
    El, nl, _ = zip_sides[1]
    if OPEN:
        # open separating zip: the slider waits at the bottom of the right-hand tape,
        # on top of its retainer box, the pull hanging down past the hem
        s_ = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(E, axis=0), axis=1))])
        k = int(np.clip(np.searchsorted(s_, 0.075), 1, len(E) - 2))
        c = E[k] + n[k] * 0.016
        nn = n[k] / np.linalg.norm(n[k])
    else:
        k = len(E) - 2
        c = 0.5 * (E[k] + El[k]) + 0.5 * (n[k] + nl[k]) * 0.016
        nn = 0.5 * (n[k] + nl[k])
        nn /= np.linalg.norm(nn)
    up = E[k + 1] - E[k]
    up /= np.linalg.norm(up)
    across = np.cross(up, nn)
    box(part, c - up * 0.02, np.array([across, nn, up]), (0.026, 0.011, 0.032), "hardware", "metal")
    pull = [c - up * 0.045 + nn * (0.016 + 0.006 * math.sin(tt * 3)) - up * (0.11 * tt)
            for tt in np.linspace(0, 1, 6 if detail else 3)]
    tube_along(pull, 0.012 if detail else 0.015, 6 if detail else 4, "hardware", "metal", part)
    # hem drawcord exits at the sides: metal grommet, short cord, stopper toggle
    for side in (1, -1):
        th = math.radians(68) * side
        z_g = BODY_KEYS[2, 0] + 0.045  # just above the hem fold
        a, b, n_, yc = body_profile_at(z_g)
        x, y = superellipse(th, a, b, n_, yc)
        x += float(front_open_dx(th, z_g))
        base = np.array([x, y, z_g])
        out = np.array([math.sin(th), -math.cos(th), 0])
        ring = [base + out * 0.012 + 0.020 * np.array([math.cos(a) * math.cos(th), math.cos(a) * math.sin(th), math.sin(a)])
                for a in np.linspace(0, 2 * np.pi, 9 if detail else 6)]
        if detail:
            tube_along(ring, 0.006, sides, "hardware", "metal", part, cap=False)
        cord = [base + out * (0.02 + 0.02 * math.sin(t * math.pi)) + np.array([0, 0, -0.13 * t]) for t in np.linspace(0, 1, 8 if detail else 4)]
        tube_along(cord, 0.011, sides, "cord", "cord", part)
        end = cord[-1]
        tube_along([end + np.array([0, 0, 0.02]), end - np.array([0, 0, 0.04])], 0.024, sides, "hardware", "metal", part)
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


PATCH_CHECK = dict(th=-30.0, z=2.98, w=0.24, h=0.16)  # wearer's right, below the stripe


def build_patches(lod, body_hero_P, body_lod_P):
    """Raised embroidered checkered-flag patch (the star, shield and varsity letter
    are embroidery in the texture: flat enough to need no extra geometry)."""
    detail = LOD[lod]["detail"]
    part = Part("10_Chest_Patches")
    P = body_hero_P
    rows = P.shape[0]
    cols = P.shape[1]
    zrow = lambda z: int(np.argmin(np.abs(P[:, cols // 8, 2] - z)))  # noqa: E731
    stud_cols = (cols / 4) / 1.55
    stud_rows = (rows - 1) / 1.75
    c = PATCH_CHECK
    f = body_surface_fn(P, math.radians(c["th"]), zrow(design_z(c["z"])), c["w"] * stud_cols, c["h"] * stud_rows)
    # game: lifted clear of the coarse game body
    surface_patch(part, f, (c["w"], c["h"]), (6, 4) if detail else (2, 1), 0.006 if detail else 0.02,
                  "patch_check", "patch")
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
    if TEE:
        import rj_tee  # noqa: PLC0415  (imports this module)
        return rj_tee.build_all(lod)
    parts = {}
    body, P = build_body(lod)  # P: the (closed-zip) body grid, collar included
    hero_P = P if lod == "hero" else open_body_grid("hero")[0]
    parts[body.name] = body
    for side in (1, -1):
        sl, Ps, s, phi = build_sleeve(side, lod)
        parts[sl.name] = sl
        cf = build_cuff(side, lod)
        parts[cf.name] = cf
    _, Re = open_front(*body_grid(lod))
    zp, zsides = build_zipper(lod, P, Re)
    parts[zp.name] = zp
    hw = build_hardware(lod, zsides, P)
    parts[hw.name] = hw
    patches = build_patches(lod, hero_P, P)
    parts[patches.name] = patches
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
