"""generate_starforge.py - procedural geometry for STARFORGE X1 - NOIR LUXE.

Builds an editable LEFT shoe from parametric construction (lofted upper with
grid-aligned overlay panels, faceted platform sole, swept straps/laces, chrome
hardware, removable chain), then mirrors it into an independent RIGHT shoe.

The upper is built around a body profile (see sf_common.BODY_PRESETS); the
default is the requester's avatar (estimated). Override with a params JSON.

Run inside Blender:   blender -b -P generate_starforge.py -- [params.json]
Run with bpy module:  python generate_starforge.py [params.json]
"""
import math
import os
import sys

import bpy
import bmesh
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sf_common as C  # noqa: E402
from sf_common import catmull, clamp, lerp, smoothstep  # noqa: E402

TAU = 2.0 * math.pi
ZUP = Vector((0.0, 0.0, 1.0))

# --------------------------------------------------------------------------
# The "last" (the shoe's inner form) is derived from a BODY PROFILE: the size of
# the wearer's foot and lower leg (sf_common.BODY_PRESETS / body_from_sizes).
#
# Geometry is built in DESIGN units, in which the upper is DESIGN_LEN long: all
# detail constants below (panel build-up, straps, hardware, chain, sole bands)
# were drawn at that size. Each finished mesh is then scaled by
# K = real shoe length / DESIGN_LEN, so details keep their proportions while
# the last itself follows the body.
#
# Control tables sit on 11 uniform knots of the height parameter v. The front
# profile (yf, zf) runs toe -> vamp -> throat, the back profile (yb, zb) runs
# heel -> achilles -> collar. Widths are half-widths (lateral / medial,
# forefoot / heel). EXP shapes each quadrant (front-lateral, back-lateral,
# back-medial, front-medial) as a superellipse quarter.
# --------------------------------------------------------------------------
DESIGN_LEN = 1.745
EXP_BOX = [   # squared-off last for block feet and legs (Classic-style R15)
    [2.4, 2.5, 2.8, 3.2, 3.8, 4.4, 5.0, 5.5, 6.0, 6.0, 6.0],   # front-lateral
    [3.0, 3.4, 3.8, 4.2, 4.6, 5.0, 5.5, 6.0, 6.0, 6.0, 6.0],   # back-lateral
    [3.0, 3.4, 3.8, 4.2, 4.6, 5.0, 5.5, 6.0, 6.0, 6.0, 6.0],   # back-medial
    [2.6, 2.8, 3.0, 3.4, 4.0, 4.6, 5.2, 5.6, 6.0, 6.0, 6.0],   # front-medial
]
EXP_ROUND = [  # rounded shaft for human-shaped legs
    [2.2, 2.2, 2.3, 2.4, 2.5, 2.6, 2.6, 2.6, 2.6, 2.6, 2.6],
    [2.3, 2.4, 2.5, 2.6, 2.7, 2.7, 2.6, 2.6, 2.6, 2.6, 2.6],
    [2.5, 2.6, 2.7, 2.8, 2.8, 2.8, 2.7, 2.7, 2.7, 2.7, 2.7],
    [2.5, 2.6, 2.7, 2.8, 2.8, 2.8, 2.7, 2.7, 2.7, 2.7, 2.7],
]

# Panel build-up (design units above the canvas surface)
LV1, LV2, LV3 = 0.012, 0.010, 0.014
TOP_PRIMARY = LV1 + LV2                 # toe cap, eyestays, side panels, heel counter
TOP_ACCENT = LV1 + LV2 + LV3            # split toe, heel layer 2


def make_last(P):
    """Turn the body profile + fitting parameters into last tables (real studs)."""
    body = C.resolve_body(P)
    st = body["style"]
    FW, FH, FL = body["foot"]
    LW, LD, _LH = body["lower_leg"]
    cy = body.get("leg_cy", 0.0)
    toe, heel = st["toe_room"], st["heel_room"]
    if P.get("shoe_length"):
        extra = P["shoe_length"] - (FL + toe + heel)
        toe = max(toe + 0.8 * extra, 0.02)
        heel = max(heel + 0.2 * extra, 0.02)
    S = FL + toe + heel
    side_l, side_m = st["side_lat"], st["side_med"]
    if P.get("shoe_width"):
        extra = P["shoe_width"] - (FW + side_l + side_m)
        side_l = max(side_l + 0.5 * extra, 0.01)
        side_m = max(side_m + 0.5 * extra, 0.01)
    CH = P.get("collar_height") or st["collar_height"]

    y_toe, y_heel = -FL / 2 - toe, FL / 2 + heel
    y_tb = y_toe + 0.086 * S                       # toe-box crown
    y_sf = cy - LD / 2 - st["shaft_fb"]            # shaft front (throat)
    y_sb = min(cy + LD / 2 + st["shaft_fb"], y_heel - 0.01 * S)
    z0, z_tb, chf = 0.034 * S, FH + 0.075 * S, 0.875 * CH

    yf = [y_toe + 0.057 * S, y_toe + 0.006 * S, y_toe, y_toe + 0.029 * S, y_tb]
    yf += [lerp(y_tb, y_sf, f) for f in (0.426, 0.72, 0.885, 0.967, 1.0, 1.0)]
    zf = [z0 + (z_tb - z0) * f for f in (0.0, 0.244, 0.514, 0.784)]
    zf += [z_tb + (chf - z_tb) * f for f in (0.0, 0.145, 0.309, 0.491, 0.673, 0.836, 1.0)]
    yb = [y_heel - 0.083 * S, y_heel - 0.026 * S, y_heel - 0.003 * S, y_heel]
    yb += [lerp(y_heel, y_sb, f) + g * S for f, g in zip((0.3, 0.6, 0.85, 1, 1, 1, 1),
                                                       (0, 0, 0, 0, 0.002, 0.006, 0.010))]
    zb = [z0 + (CH - z0) * f for f in (0, .085, .189, .292, .387, .481, .585, .689, .792, .896, 1)]

    hw = FW / 2
    hh = hw * body.get("heel_width_ratio", 1.0)
    w_fl, w_fm = hw + side_l, hw + side_m                 # forefoot
    w_hl, w_hm = hh + 0.6 * side_l, hh + side_m           # heel
    w_sl, w_sm = LW / 2 + st["shaft_lat"], LW / 2 + st["shaft_med"]   # shaft
    taper, htaper = (0.825, 0.952, 0.992, 1, 1), (0.80, 0.94, 0.983, 1, 1)
    blend = (0.25, 0.55, 0.8, 0.95, 1, 1)
    last = {
        "S": S, "K": S / DESIGN_LEN, "collar_height": CH, "body": body,
        "yf": yf, "zf": zf, "yb": yb, "zb": zb,
        "latf": [w_fl * t for t in taper] + [lerp(w_fl, w_sl, f) for f in blend],
        "medf": [w_fm * t for t in taper] + [lerp(w_fm, w_sm, f) for f in blend],
        "lath": [w_hl * t for t in htaper] + [lerp(w_hl, w_sl, f) for f in blend],
        "medh": [w_hm * t for t in htaper] + [lerp(w_hm, w_sm, f) for f in blend],
        "exp": EXP_BOX if body.get("leg_shape") == "box" else EXP_ROUND,
        "width": w_fl + w_fm,
        "pair_spacing": P.get("pair_spacing") or body.get("leg_spacing", 1.0),
        "ground_sink": P.get("ground_sink") or 0.06 * S / DESIGN_LEN,
    }
    return last


class UpperSurface:
    """Continuous parametric surface S(u, v) of the upper, in design units.

    u in [0,1): 0 toe-centre, 0.25 lateral, 0.5 heel-centre, 0.75 medial
    (arc-length parametrised per quadrant). v in [0,1]: base -> collar line.
    """

    N_DENSE = 400

    def __init__(self, P, last=None):
        last = last or make_last(P)
        self.last = last
        self.K = K = last["K"]
        ao = P["ankle_opening"]
        nk = len(last["yf"])

        def wk(k):
            v = k / (nk - 1)
            return (1.0 + (ao - 1.0) * 0.5 * smoothstep(0.55, 1.0, v)) / K

        self.yf = [y / K for y in last["yf"]]
        self.yb = [y / K for y in last["yb"]]
        self.zf = [z / K for z in last["zf"]]
        self.zb = [z / K for z in last["zb"]]
        self.latf = [w * wk(k) for k, w in enumerate(last["latf"])]
        self.lath = [w * wk(k) for k, w in enumerate(last["lath"])]
        self.medf = [w * wk(k) for k, w in enumerate(last["medf"])]
        self.medh = [w * wk(k) for k, w in enumerate(last["medh"])]
        self.exp = last["exp"]
        b = last["body"]
        box = b.get("leg_shape") == "box"
        self.leg = (b["lower_leg"][0] / 2 / K, b["lower_leg"][1] / 2 / K, b.get("leg_cy", 0.0) / K,
                    b.get("leg_exp", 10.0 if box else 2.0))
        self.y_toe = min(self.yf)
        self.y_heel = max(self.yb[:5])
        self.ground_sink = last["ground_sink"] / K
        self.cache = {}

    def _ring(self, v):
        key = round(v, 6)
        hit = self.cache.get(key)
        if hit:
            return hit
        yf, yb = catmull(self.yf, v), catmull(self.yb, v)
        zf, zb = catmull(self.zf, v), catmull(self.zb, v)
        latf, lath = catmull(self.latf, v), catmull(self.lath, v)
        medf, medh = catmull(self.medf, v), catmull(self.medh, v)
        ex = [catmull(e, v) for e in self.exp]
        n = self.N_DENSE
        pts = []
        for k in range(n):
            th = TAU * k / n
            c, s = math.cos(th), math.sin(th)
            q = min(int(th / (math.pi / 2)), 3)
            e = ex[q]
            ct = math.copysign(abs(c) ** (2.0 / e), c)
            st = math.copysign(abs(s) ** (2.0 / e), s)
            t = 0.5 - 0.5 * ct
            y = yf + t * (yb - yf)
            z = zf + t * (zb - zf)
            if st >= 0:
                w = lerp(latf, lath, smoothstep(0.30, 0.90, t))
            else:
                w = lerp(medf, medh, smoothstep(0.30, 0.90, t))
            pts.append(Vector((st * w, y, z)))
        cum = [0.0]
        for k in range(1, n + 1):
            cum.append(cum[-1] + (pts[k % n] - pts[k - 1]).length)
        ring = (pts, cum)
        self.cache[key] = ring
        return ring

    def leg_contains(self, p, margin=0.0):
        a, b, cy, e = self.leg
        return abs(p.x / (a + margin)) ** e + abs((p.y - cy) / (b + margin)) ** e <= 1.0

    def leg_room(self, p, d):
        """Horizontal distance from p along d to the leg outline (design units)."""
        a, b, cy, e = self.leg

        def inside(t):
            x, y = p.x + d.x * t, p.y + d.y * t - cy
            return abs(x / a) ** e + abs(y / b) ** e <= 1.0
        if inside(0.0):
            return 0.0
        lo, hi = 0.0, 0.0
        for k in range(1, 200):
            hi = 0.01 * k
            if inside(hi):
                break
        else:
            return 1.0
        for _ in range(30):
            mid = 0.5 * (lo + hi)
            lo, hi = (lo, mid) if inside(mid) else (mid, hi)
        return lo

    def point(self, u, v):
        pts, cum = self._ring(v)
        n = self.N_DENSE
        u = u % 1.0
        q = min(int(u * 4.0), 3)
        f = u * 4.0 - q
        k0, k1 = q * n // 4, (q + 1) * n // 4
        target = cum[k0] + f * (cum[k1] - cum[k0])
        lo, hi = k0, k1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if cum[mid] <= target:
                lo = mid
            else:
                hi = mid
        seg = cum[lo + 1] - cum[lo]
        t = 0.0 if seg <= 1e-12 else (target - cum[lo]) / seg
        return pts[lo % n].lerp(pts[(lo + 1) % n], t)

    def normal(self, u, v):
        du, dv = 1e-3, 1e-3
        pu = self.point(u + du, v) - self.point(u - du, v)
        va, vb = max(v - dv, 0.0), min(v + dv, 1.0)
        pv = self.point(u, vb) - self.point(u, va)
        n = pu.cross(pv)
        return n.normalized()

    def frame(self, u, v, off=0.0):
        """Local frame on the surface: origin, X (toward heel along ring), Y (up), N."""
        p = self.point(u, v)
        n = self.normal(u, v)
        tu = (self.point(u + 1e-3, v) - self.point(u - 1e-3, v)).normalized()
        y = n.cross(tu).normalized()
        x = y.cross(n).normalized()
        return p + n * off, x, y, n


# ---------------------------------------------------------------- grid design
NU = 20  # columns around the upper


def _lat_col(c, v):
    if c == 0:
        return 0.0
    if c == 1:   # split-toe edge: opens into a V toward the throat
        return 0.012 + 0.030 * smoothstep(0.33, 0.565, v)
    if c in (5, 6, 7):  # raked side-panel edges
        a, b = {5: (0.195, 0.250), 6: (0.252, 0.305), 7: (0.312, 0.365)}[c]
        return lerp(a, b, clamp((v - 0.3) / 0.7))
    return {2: 0.060, 3: 0.110, 4: 0.160, 8: 0.395, 9: 0.445, 10: 0.5}[c]


def col_u(i, v):
    i %= NU
    return _lat_col(i, v) if i <= 10 else 1.0 - _lat_col(NU - i, v)


ROWS = [0.0, 0.14, 0.24, 0.33, 0.43, None, 0.62, 0.71, 0.80, 0.89, 1.0]


def row_v(j, u):
    if j == 5:  # toe-cap top edge: peaks at the centre line
        du = min(u % 1.0, 1.0 - (u % 1.0))
        return 0.565 - 0.075 * smoothstep(0.0, 0.17, du)
    return ROWS[j]


def grid_uv(i, j):
    v = ROWS[j] if ROWS[j] is not None else 0.53
    u = col_u(i, v)
    for _ in range(3):
        v = row_v(j, u)
        u = col_u(i, v)
    return u, v


def panel_of(i, j):
    if j == 2:
        return "LeatherAccent", "mudguard"
    if j in (3, 4) and i in (19, 0):
        return "LeatherAccent", "split"
    if j in (3, 4) and (i >= 16 or i <= 3):
        return "LeatherPrimary", "toecap"
    if 5 <= j <= 9 and i in (2, 17):
        return "LeatherPrimary", "eyestay"
    if (i in (5, 14) and 3 <= j <= 6) or (i in (6, 13) and 4 <= j <= 7):
        return "LeatherPrimary", "sidepanel"
    if j in (3, 4) and i in (9, 10):
        return "LeatherAccent", "heel2"
    if 3 <= j <= 5 and 8 <= i <= 11:
        return "LeatherPrimary", "heelcounter"
    if 7 <= j <= 9 and i in (9, 10):
        return "LeatherAccent", "heelspine"
    return "Canvas", "upper"


LEVELS = [
    (LV1, {"mudguard", "split", "toecap", "eyestay", "sidepanel", "heel2", "heelcounter", "heelspine"}),
    (LV2, {"split", "toecap", "eyestay", "sidepanel", "heel2", "heelcounter", "heelspine"}),
    (LV3, {"split", "heel2"}),
]


def _vkey(co):
    return (round(co.x, 6), round(co.y, 6), round(co.z, 6))


def extrude_region(mb, faces, delta):
    """Extrude a face region along its own (region-only) vertex normals."""
    bm = mb.bm
    bm.normal_update()
    acc = {}
    for f in faces:
        w = f.calc_area()
        for v in f.verts:
            k = _vkey(v.co)
            acc[k] = acc.get(k, Vector()) + f.normal * w
    ret = bmesh.ops.extrude_face_region(bm, geom=faces)
    tops = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMFace)]
    # bmesh keeps the source faces; remove them (interior edges/verts go too)
    bmesh.ops.delete(bm, geom=faces, context="FACES")
    vset = {v for f in tops for v in f.verts}
    for v in vset:
        v.co += acc[_vkey(v.co)].normalized() * delta
    tset = set(tops)
    walls = {f for v in vset for f in v.link_faces if f not in tset}
    for f in walls:
        src = None
        for e in f.edges:
            if e.verts[0] in vset and e.verts[1] in vset:
                for lf in e.link_faces:
                    if lf in tset:
                        src = lf
        if src is not None:
            f.material_index = src.material_index
            f[mb.l_part] = src[mb.l_part]
        f[mb.l_wall] = 1
        f.smooth = False
    return tops


def build_upper(P, surf):
    mb = C.MeshBuilder()
    nrow = len(ROWS)
    grid = [[None] * nrow for _ in range(NU)]
    uvs = [[None] * nrow for _ in range(NU)]
    for i in range(NU):
        for j in range(nrow):
            u, v = grid_uv(i, j)
            uvs[i][j] = (u, v)
            grid[i][j] = mb.vert(surf.point(u, v))

    # padded collar + recessed lining above the collar line
    k_open = 1.0 / clamp(P["ankle_opening"], 0.6, 1.6)
    # The lining steps inward from the collar line, but must stay clear of the
    # leg, including along the flat chords between columns (matters for block legs).
    base = []
    for i in range(NU):
        u, v = uvs[i][nrow - 1]
        p = grid[i][nrow - 1].co.copy()
        n = surf.normal(u, 1.0)
        d = Vector((-n.x, -n.y, 0.0)).normalized()
        base.append((u, p, n, d))
    insets = [min(0.10, 0.72 * surf.leg_room(p, d)) * k_open for _u, p, _n, d in base]
    margin = 0.012 / surf.K
    for _ in range(40):
        changed = False
        for i in range(NU):
            i2 = (i + 1) % NU
            pa = base[i][1] + base[i][3] * insets[i]
            pb = base[i2][1] + base[i2][3] * insets[i2]
            if any(surf.leg_contains(pa.lerp(pb, t), margin) for t in (0.25, 0.5, 0.75)):
                insets[i] *= 0.8
                insets[i2] *= 0.8
                changed = True
        if not changed:
            break
    rings = []
    for (u, p, n, d), inset in zip(base, insets):
        du = min(u, 1.0 - u)
        roll = 0.03 * smoothstep(0.04, 0.12, du)  # no roll bulge behind the tongue
        rings.append([
            p + n * roll + ZUP * 0.04,
            p + d * (0.30 * inset) + ZUP * 0.078,
            p + d * (0.85 * inset) + ZUP * 0.05,
            p + d * inset - ZUP * 0.30,
        ])
    collar = [[mb.vert(rings[i][r]) for r in range(4)] for i in range(NU)]

    for i in range(NU):
        i2 = (i + 1) % NU
        for j in range(nrow - 1):
            role, part = panel_of(i, j)
            mb.face([grid[i][j], grid[i2][j], grid[i2][j + 1], grid[i][j + 1]], role, part, ij=i * 100 + j)
        cols = [grid[i][nrow - 1]] + collar[i]
        cols2 = [grid[i2][nrow - 1]] + collar[i2]
        for r in range(4):
            role, part = ("Lining", "lining") if r == 3 else ("Collar", "collar")
            mb.face([cols[r], cols2[r], cols2[r + 1], cols[r + 1]], role, part, ij=i * 100 + 10 + r)
    mb.cap([grid[i][0] for i in reversed(range(NU))], "Canvas", "hidden")
    mb.cap([collar[i][3] for i in range(NU)], "Lining", "hidden")
    # remembered for fit checks (design units; scaled with the mesh in build_left)
    mb.collar_info = {"opening": [tuple(r[2]) for r in rings], "lining_bottom": [tuple(r[3]) for r in rings],
                      "top": [tuple(r[1]) for r in rings]}

    for delta, parts in LEVELS:
        ids = {C.PART[p] for p in parts}
        faces = [f for f in mb.bm.faces if f[mb.l_part] in ids and f[mb.l_wall] == 0]
        extrude_region(mb, faces, delta)
    bmesh.ops.recalc_face_normals(mb.bm, faces=mb.bm.faces)
    return mb


# ------------------------------------------------------------------- the sole
SOLE_KU_LAT = [0.05, 0.11, 0.17, 0.24, 0.31, 0.38, 0.44]
SOLE_KU = [0.0] + SOLE_KU_LAT + [0.5] + [1.0 - x for x in reversed(SOLE_KU_LAT)]
SOLE_ROWS = [  # (anchor, dz, outward offset) ; anchor 'bot' = ground, 'top' = sole top
    ("bot", 0.000, -0.022),
    ("bot", 0.020, 0.000),
    ("bot", 0.058, 0.000),
    ("bot", 0.058, -0.032),
    ("bot", 0.090, -0.032),
    ("bot", 0.090, 0.012),
    ("bot", 0.118, 0.022),
    ("top", -0.040, 0.022),
    ("top", 0.000, -0.012),
]
SOLE_BANDS = ["Outsole", "Outsole", "Gap", "Gap", "Gap", "Midsole", "Midsole", "Midsole"]
SOLE_PARTS = ["outsole", "outsole", "gap", "gap", "gap", "midsole", "midsole", "midsole"]
WINDOW_FACES = [2, 4, 6, 9, 11, 13]
BADGE_FACE = 3


def sole_margin(u):
    du = min(u, 1.0 - u)
    side = 0.05 if u < 0.5 else 0.03
    if du <= 0.25:
        return lerp(0.05, side, du / 0.25)
    return lerp(side, 0.06, (du - 0.25) / 0.25)


def build_sole(P, surf):
    mb = C.MeshBuilder()
    gs = surf.ground_sink
    toe_start = surf.y_toe + 0.39 * DESIGN_LEN       # toe spring starts here
    heel_start = surf.y_heel - 0.165                  # heel rise starts here
    K = len(SOLE_KU)
    base, ztop = [], []
    for u in SOLE_KU:
        p = surf.point(u, 0.24)
        base.append(Vector((p.x, p.y, 0.0)))
        ztop.append(p.z - 0.004)
    dirs = []
    for k in range(K):
        a, b, c = base[k - 1], base[k], base[(k + 1) % K]
        e1, e2 = (b - a).normalized(), (c - b).normalized()
        n1, n2 = Vector((e1.y, -e1.x, 0)), Vector((e2.y, -e2.x, 0))
        dirs.append((n1 + n2) / max(1.0 + n1.dot(n2), 0.35))
    foot = [base[k] + dirs[k] * sole_margin(SOLE_KU[k]) for k in range(K)]
    ymin = min(f.y for f in foot)

    def zbot(y):
        toe = 0.0
        if y < toe_start:
            toe = 0.055 * ((toe_start - y) / max(toe_start - ymin, 1e-3)) ** 2 * 1.25
        heel = 0.02 * clamp((y - heel_start) / 0.2) ** 2
        return -gs + toe + heel

    rows = []
    for anchor, dz, off in SOLE_ROWS:
        ring = []
        for k in range(K):
            xy = foot[k] + dirs[k] * off
            z = (zbot(foot[k].y) + dz) if anchor == "bot" else (ztop[k] + dz)
            ring.append(mb.vert((xy.x, xy.y, z)))
        rows.append(ring)
    band_faces = {}
    for b in range(len(rows) - 1):
        for k in range(K):
            k2 = (k + 1) % K
            f = mb.face([rows[b][k], rows[b][k2], rows[b + 1][k2], rows[b + 1][k]],
                        SOLE_BANDS[b], SOLE_PARTS[b], station=k, smooth=False)
            band_faces[(b, k)] = f
    mb.cap([v for v in reversed(rows[0])], "Outsole", "outsole")
    mb.cap(rows[-1], "Midsole", "hidden")

    # badge anchor on the lateral midsole wall
    bf = band_faces[(6, BADGE_FACE)]
    mb.bm.normal_update()
    badge = (bf.calc_center_median().copy(), bf.normal.copy(),
             (bf.verts[1].co - bf.verts[0].co).normalized())

    # angular "floating" windows cut into the midsole wall
    wins = [band_faces[(6, k)] for k in WINDOW_FACES]
    bmesh.ops.inset_individual(mb.bm, faces=wins, thickness=0.026, depth=-0.016, use_even_offset=True)
    for f in wins:
        mb.tag(f, role="Gap", part="window")
        top = sorted(f.verts, key=lambda v: v.co.z)[2:]
        dirn = (top[1].co - top[0].co).normalized()
        if dirn.y < 0:
            dirn = -dirn
        for v in top:  # rake the top edge toward the heel
            v.co += dirn * 0.03
    bmesh.ops.recalc_face_normals(mb.bm, faces=mb.bm.faces)
    return mb, {"badge": badge, "footprint": [tuple(f) for f in foot]}


# ------------------------------------------------------------- primitives
def sweep(mb, pts, ups, width, thick, role, part, closed=False, top_side=True, station0=0):
    """Rectangular-section sweep (straps, laces). Returns list of rings."""
    n = len(pts)
    rings = []
    for k in range(n):
        if closed:
            t = pts[(k + 1) % n] - pts[k - 1]
        else:
            t = pts[min(k + 1, n - 1)] - pts[max(k - 1, 0)]
        t.normalize()
        nn = ups[k] - t * ups[k].dot(t)
        nn.normalize()
        b = t.cross(nn)
        c = pts[k]
        hw, ht = width * 0.5, thick * 0.5
        rings.append([mb.vert(c + b * hw + nn * ht), mb.vert(c - b * hw + nn * ht),
                      mb.vert(c - b * hw - nn * ht), mb.vert(c + b * hw - nn * ht)])
    segs = n if closed else n - 1
    for k in range(segs):
        r0, r1 = rings[k], rings[(k + 1) % n]
        for s in range(4):
            s2 = (s + 1) % 4
            mb.face([r0[s], r1[s], r1[s2], r0[s2]], role, part,
                    side=1 if (s == 0 and top_side) else 0, station=station0 + k)
    if not closed:
        mb.face(rings[0], role, part, smooth=False)
        mb.face(list(reversed(rings[-1])), role, part, smooth=False)
    return rings


def torus(mb, center, a1, a2, axis, ra, rb, r, seg, sides, role, part, smooth=True):
    """Elliptic torus: centreline ra*a1*cos + rb*a2*sin, tube radius r."""
    rings = []
    for k in range(seg):
        th = TAU * k / seg
        c = center + a1 * (ra * math.cos(th)) + a2 * (rb * math.sin(th))
        radial = (a1 * (rb * math.cos(th)) + a2 * (ra * math.sin(th))).normalized()
        ring = []
        for s in range(sides):
            ph = TAU * s / sides
            ring.append(mb.vert(c + radial * (r * math.cos(ph)) + axis * (r * math.sin(ph))))
        rings.append(ring)
    for k in range(seg):
        r0, r1 = rings[k], rings[(k + 1) % seg]
        for s in range(sides):
            s2 = (s + 1) % sides
            mb.face([r0[s], r1[s], r1[s2], r0[s2]], role, part, smooth=smooth)


def star4(mb, o, x, y, n, r_long, r_short, r_in, h_front, z_front, z_back, role, part, back_apex=None):
    """Faceted four-point 'sparkle' star (the STARFORGE mark)."""
    d = 0.70710678
    outline = [(0, r_long), (r_in * d, r_in * d), (r_short, 0), (r_in * d, -r_in * d),
               (0, -r_long), (-r_in * d, -r_in * d), (-r_short, 0), (-r_in * d, r_in * d)]
    front = [mb.vert(o + x * a + y * b + n * z_front) for a, b in outline]
    back = [mb.vert(o + x * a + y * b + n * z_back) for a, b in outline]
    apex = mb.vert(o + n * h_front)
    bc = mb.vert(o + n * (back_apex if back_apex is not None else z_back))
    m = len(outline)
    for k in range(m):
        k2 = (k + 1) % m
        mb.face([apex, front[k], front[k2]], role, part, smooth=False)
        mb.face([front[k], back[k], back[k2], front[k2]], role, part, smooth=False)
        mb.face([bc, back[k2], back[k]], role, part, smooth=False)


def prism(mb, o, x, y, n, sides, r_out, r_in, z0, z1, role, part, rot=0.0):
    """n-gon prism, hollow (bezel ring) when r_in is given."""
    def ring(r, z):
        return [mb.vert(o + x * (r * math.cos(rot + TAU * k / sides)) + y * (r * math.sin(rot + TAU * k / sides)) + n * z)
                for k in range(sides)]
    ob, ot = ring(r_out, z0), ring(r_out, z1)
    for k in range(sides):
        k2 = (k + 1) % sides
        mb.face([ob[k], ob[k2], ot[k2], ot[k]], role, part, smooth=False)
    if r_in is None:
        mb.cap(list(reversed(ob)), role, part)
        mb.cap(ot, role, part)
        return
    ib, it = ring(r_in, z0), ring(r_in, z1)
    for k in range(sides):
        k2 = (k + 1) % sides
        mb.face([ot[k], ot[k2], it[k2], it[k]], role, part, smooth=False)
        mb.face([it[k], it[k2], ib[k2], ib[k]], role, part, smooth=False)
        mb.face([ib[k], ib[k2], ob[k2], ob[k]], role, part, smooth=False)


def extrude_poly(mb, o, x, y, n, poly, z0, z1, role, part):
    bot = [mb.vert(o + x * a + y * b + n * z0) for a, b in poly]
    top = [mb.vert(o + x * a + y * b + n * z1) for a, b in poly]
    m = len(poly)
    for k in range(m):
        k2 = (k + 1) % m
        mb.face([bot[k], bot[k2], top[k2], top[k]], role, part, smooth=False)
    mb.cap(list(reversed(bot)), role, part)
    mb.cap(top, role, part)


def box(mb, o, x, y, n, hx, hy, hz, role, part):
    extrude_poly(mb, o, x, y, n, [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)], -hz, hz, role, part)


def buckle(mb, o, t, b, n, length, width, bar, depth, part):
    """Chamfered-octagon chrome frame with a centre bar carrying a star."""
    def octo(hl, hw, ch):
        return [(hl - ch, -hw), (hl, -hw + ch), (hl, hw - ch), (hl - ch, hw),
                (-hl + ch, hw), (-hl, hw - ch), (-hl, -hw + ch), (-hl + ch, -hw)]
    outer = octo(length / 2, width / 2, 0.035)
    inner = octo(length / 2 - bar, width / 2 - bar, 0.022)
    z0, z1 = -depth / 2, depth / 2
    ob = [mb.vert(o + t * a + b * c + n * z0) for a, c in outer]
    ot = [mb.vert(o + t * a + b * c + n * z1) for a, c in outer]
    ib = [mb.vert(o + t * a + b * c + n * z0) for a, c in inner]
    it = [mb.vert(o + t * a + b * c + n * z1) for a, c in inner]
    for k in range(8):
        k2 = (k + 1) % 8
        for quad in ([ob[k], ob[k2], ot[k2], ot[k]], [ot[k], ot[k2], it[k2], it[k]],
                     [it[k], it[k2], ib[k2], ib[k]], [ib[k], ib[k2], ob[k2], ob[k]]):
            mb.face(quad, "Chrome", part, smooth=False)
    box(mb, o, t, b, n, bar * 0.45, width / 2 - bar * 0.5, depth * 0.42, "Chrome", part)
    star4(mb, o, b, t, n, 0.045, 0.032, 0.012, depth * 0.42 + 0.022, depth * 0.42 + 0.002,
          0.0, "Chrome", part)


# ------------------------------------------------------------ shoe components
EYELET_L = [(0.085, v) for v in (0.575, 0.658, 0.741, 0.824)]   # lateral eyestay
EYELET_M = [(0.915, v) for v in (0.616, 0.699, 0.782, 0.865)]   # medial (staggered up)
EYELET_LIFT = TOP_PRIMARY + 0.002


def front_bump(u, a=0.05, b=0.13):
    du = min(u % 1.0, 1.0 - (u % 1.0))
    return 1.0 - smoothstep(a, b, du)


def build_tongue(surf):
    mb = C.MeshBuilder()
    cols = [-0.058, -0.0193, 0.0193, 0.058]
    vrows = [0.53, 0.62, 0.71, 0.80, 0.90, 1.0]
    lo, hi = 0.006, 0.046
    top, bot = [], []
    for v in vrows + ["x1", "x2"]:
        rt, rb = [], []
        for cu in cols:
            u = cu % 1.0
            if isinstance(v, str):
                p = surf.point(u, 1.0)
                n = surf.normal(u, 1.0)
                lift, fwd = (0.07, 0.022) if v == "x1" else (0.13, 0.06)
                p = p + ZUP * lift + n * fwd
            else:
                p = surf.point(u, v)
                n = surf.normal(u, v)
            rt.append(mb.vert(p + n * hi))
            rb.append(mb.vert(p + n * lo))
        top.append(rt)
        bot.append(rb)
    R, Cn = len(top), len(cols)
    for r in range(R - 1):
        for c in range(Cn - 1):
            mb.face([top[r][c], top[r][c + 1], top[r + 1][c + 1], top[r + 1][c]], "Tongue", "tongue")
            mb.face([bot[r][c + 1], bot[r][c], bot[r + 1][c], bot[r + 1][c + 1]], "Tongue", "tongue")
    for r in range(R - 1):  # side walls
        mb.face([top[r][0], top[r + 1][0], bot[r + 1][0], bot[r][0]], "Tongue", "tongue", wall=1)
        mb.face([top[r + 1][-1], top[r][-1], bot[r][-1], bot[r + 1][-1]], "Tongue", "tongue", wall=1)
    for c in range(Cn - 1):  # bottom + top edges
        mb.face([top[0][c + 1], top[0][c], bot[0][c], bot[0][c + 1]], "Tongue", "tongue", wall=1)
        mb.face([top[-1][c], top[-1][c + 1], bot[-1][c + 1], bot[-1][c]], "Tongue", "tongue", wall=1)
    # chrome tongue star (sits on the upper flap of the tongue)
    a, b = top[-2][1].co, top[-2][2].co
    c2, d2 = top[-3][1].co, top[-3][2].co
    o = (a + b + c2 + d2) / 4.0
    x = (b - a).normalized()
    y = ((a + b) / 2 - (c2 + d2) / 2).normalized()
    n = x.cross(y).normalized()
    if n.dot(surf.normal(0.0, 1.0)) < 0:
        n = -n
    star4(mb, o, x, y, n, 0.07, 0.05, 0.018, 0.03, 0.006, -0.004, "Chrome", "tongue_star")
    bmesh.ops.recalc_face_normals(mb.bm, faces=mb.bm.faces)
    return mb


def eyelet_frames(surf):
    out = []
    for u, v in EYELET_L + EYELET_M:
        o, x, y, n = surf.frame(u, v, EYELET_LIFT)
        out.append((o, x, y, n))
    return out


def build_eyelets(surf):
    mb = C.MeshBuilder()
    for o, x, y, n in eyelet_frames(surf):
        torus(mb, o, x, y, n, 0.029, 0.029, 0.0105, 6, 3, "Chrome", "eyelet", smooth=False)
    bmesh.ops.recalc_face_normals(mb.bm, faces=mb.bm.faces)
    return mb


def _bezier(p0, p1, p2, p3, t):
    s = 1.0 - t
    return p0 * (s * s * s) + p1 * (3 * s * s * t) + p2 * (3 * s * t * t) + p3 * (t * t * t)


def build_laces(surf):
    """Flat criss-cross laces between staggered (asymmetric) eyelets + lateral tail."""
    mb = C.MeshBuilder()
    fr = eyelet_frames(surf)
    L, M = fr[:4], fr[4:]
    segs = [(L[0], M[0], 0.110)]
    for k in range(3):
        segs.append((M[k], L[k + 1], 0.112))
        segs.append((L[k], M[k + 1], 0.128))
    segs.append((L[3], M[3], 0.118))
    st = 0
    for (oa, _, _, na), (ob, _, _, nb), lift in segs:
        a, b = oa + na * 0.004, ob + nb * 0.004
        p1 = a + na * lift + (b - a) * 0.15
        p2 = b + nb * lift - (b - a) * 0.15
        ts = [0.0, 0.22, 0.5, 0.78, 1.0]
        pts = [_bezier(a, p1, p2, b, t) for t in ts]
        ups = [na.lerp(nb, t).normalized() for t in ts]
        sweep(mb, pts, ups, 0.062, 0.016, "Lace", "lace", station0=st)
        st += 10
    # asymmetric free end: leaves the top lateral eyelet and drapes over the side
    oa, _, _, na = L[3]
    pts, ups = [oa + na * 0.03], [na]
    for k, (u, v) in enumerate([(0.12, 0.80), (0.155, 0.75), (0.18, 0.69), (0.198, 0.635)]):
        o, _, _, n = surf.frame(u, v, TOP_PRIMARY + 0.012 + 0.006 * (3 - k))
        pts.append(o)
        ups.append(n)
    sweep(mb, pts, ups, 0.058, 0.016, "Lace", "lace", station0=st)
    tip_o, tip_n = pts[-1], ups[-1]
    tdir = (pts[-1] - pts[-2]).normalized()
    # aglet
    box(mb, tip_o + tdir * 0.03, tdir, tdir.cross(tip_n).normalized(), tip_n, 0.03, 0.034, 0.012, "Chrome", "lace")
    bmesh.ops.recalc_face_normals(mb.bm, faces=mb.bm.faces)
    return mb


STRAP_A_V = 0.945
STRAP_A_U_BUCKLE = 0.135
STRAP_B_U_BUCKLE = 0.168


def strap_a_path(surf, nstation=20):
    pts, ups = [], []
    for k in range(nstation):
        u = k / nstation
        n = surf.normal(u, STRAP_A_V)
        off = 0.042 + 0.033 * front_bump(u)
        pts.append(surf.point(u, STRAP_A_V) + n * off)
        ups.append(n)
    return pts, ups


def strap_b_uv(s):
    u = (0.80 + 0.40 * s) % 1.0
    v = lerp(0.36, 0.56, s) + 0.02 * math.sin(math.pi * s)
    return u, v


def strap_b_off(u):
    return 0.042 + 0.02 * front_bump(u)


def strap_b_path(surf, nstation=13):
    pts, ups = [], []
    for k in range(nstation):
        u, v = strap_b_uv(k / (nstation - 1))
        n = surf.normal(u, v)
        off = strap_b_off(u)
        pts.append(surf.point(u, v) + n * off)
        ups.append(n)
    return pts, ups


def build_straps(surf):
    mb = C.MeshBuilder()
    pa, ua = strap_a_path(surf)
    sweep(mb, pa, ua, 0.15, 0.032, "Strap", "strap_ankle", closed=True)
    pb, ub = strap_b_path(surf)
    sweep(mb, pb, ub, 0.13, 0.03, "Strap", "strap_instep")
    # strap tails emerging from the buckles (punched holes are painted on)
    tail_a = []
    for u in (STRAP_A_U_BUCKLE + 0.02, 0.105, 0.078):
        o, x, y, n = surf.frame(u, STRAP_A_V + 0.004, 0.042 + 0.033 * front_bump(u) + 0.026)
        tail_a.append((o, n))
    sweep(mb, [p for p, _ in tail_a], [n for _, n in tail_a], 0.13, 0.022, "Strap", "strap_tail")
    tail_b = []
    for s in (0.88, 0.95, 1.02):
        u, v = strap_b_uv(s)
        o, x, y, n = surf.frame(u, v + 0.01, strap_b_off(u) + 0.024)
        tail_b.append((o, n))
    sweep(mb, [p for p, _ in tail_b], [n for _, n in tail_b], 0.115, 0.02, "Strap", "strap_tail")
    bmesh.ops.recalc_face_normals(mb.bm, faces=mb.bm.faces)
    return mb


def build_buckles(surf):
    mb = C.MeshBuilder()
    # DUAL LOCK buckle A on the ankle strap
    u = STRAP_A_U_BUCKLE
    n = surf.normal(u, STRAP_A_V)
    o = surf.point(u, STRAP_A_V) + n * (0.042 + 0.033 * front_bump(u) + 0.03)
    t = (surf.point(u + 0.01, STRAP_A_V) - surf.point(u - 0.01, STRAP_A_V)).normalized()
    b = n.cross(t).normalized()
    buckle(mb, o, t, b, n, 0.17, 0.2, 0.028, 0.024, "buckle")
    # buckle B on the instep strap
    s = 0.86
    u, v = strap_b_uv(s)
    n = surf.normal(u, v)
    o = surf.point(u, v) + n * (strap_b_off(u) + 0.028)
    ua, va = strap_b_uv(s - 0.03)
    ub, vb = strap_b_uv(s + 0.03)
    t = (surf.point(ub, vb) - surf.point(ua, va)).normalized()
    b = n.cross(t).normalized()
    buckle(mb, o, t, b, n, 0.15, 0.18, 0.026, 0.022, "buckle")
    bmesh.ops.recalc_face_normals(mb.bm, faces=mb.bm.faces)
    return mb


STARCORE_UV = (0.255, 0.40)


def build_starcore(surf):
    """STARCORE: chrome 3D star in a hex bezel, embedded in the lateral panel."""
    mb = C.MeshBuilder()
    o, x, y, n = surf.frame(STARCORE_UV[0], STARCORE_UV[1], TOP_PRIMARY)
    prism(mb, o, x, y, n, 6, 0.15, 0.112, -0.012, 0.018, "Chrome", "starcore", rot=math.pi / 6)
    star4(mb, o, x, y, n, 0.17, 0.12, 0.04, 0.058, 0.014, -0.008, "Chrome", "starcore")
    bmesh.ops.recalc_face_normals(mb.bm, faces=mb.bm.faces)
    return mb


def build_emblems(surf, sole_info):
    """Signature heel glyph (chevron + star) and the hex badge on the midsole."""
    mb = C.MeshBuilder()
    o, x, y, n = surf.frame(0.5, 0.40, TOP_ACCENT)
    chevron = [(0.0, 0.028), (0.078, -0.045), (0.078, -0.072), (0.0, -0.004), (-0.078, -0.072), (-0.078, -0.045)]
    extrude_poly(mb, o - y * 0.012, x, y, n, chevron, -0.006, 0.014, "Chrome", "heel_symbol")
    star4(mb, o + y * 0.062, x, y, n, 0.052, 0.036, 0.013, 0.03, 0.01, -0.006, "Chrome", "heel_symbol")
    c, nrm, tang = sole_info["badge"]
    bx = tang
    by = nrm.cross(bx).normalized()
    if by.z < 0:
        by = -by
        bx = by.cross(nrm).normalized()
    prism(mb, c, bx, by, nrm, 6, 0.075, None, -0.012, 0.014, "Chrome", "badge", rot=math.pi / 6)
    star4(mb, c, bx, by, nrm, 0.056, 0.04, 0.012, 0.032, 0.016, 0.004, "Chrome", "badge")
    bmesh.ops.recalc_face_normals(mb.bm, faces=mb.bm.faces)
    return mb


def chain_path(surf, samples=120):
    pts, nrms = [], []
    for k in range(samples + 1):
        s = k / samples
        u = lerp(0.19, 0.43, s)
        v = lerp(0.915, 0.90, s) - 0.24 * 4.0 * s * (1.0 - s) * (1.0 - 0.25 * (s - 0.5))
        n = surf.normal(u, v)
        pts.append(surf.point(u, v) + n * 0.078)
        nrms.append(n)
    return pts, nrms


def build_chain(surf):
    """ORBIT CHAIN: alternating chrome links along a draped path + star pendant."""
    mb = C.MeshBuilder()
    pts, nrms = chain_path(surf)
    cum = [0.0]
    for k in range(1, len(pts)):
        cum.append(cum[-1] + (pts[k] - pts[k - 1]).length)
    total = cum[-1]

    def at(s):
        for k in range(1, len(cum)):
            if cum[k] >= s:
                t = (s - cum[k - 1]) / max(cum[k] - cum[k - 1], 1e-9)
                return pts[k - 1].lerp(pts[k], t), nrms[k - 1].lerp(nrms[k], t).normalized(), (pts[k] - pts[k - 1]).normalized()
        return pts[-1], nrms[-1], (pts[-1] - pts[-2]).normalized()

    pitch, a, b, r = 0.1, 0.068, 0.038, 0.0115
    nlinks = int(total / pitch)
    start = (total - nlinks * pitch) * 0.5
    low = None
    for i in range(nlinks):
        c, n, t = at(start + (i + 0.5) * pitch)
        side = t.cross(n).normalized()
        if i % 2 == 0:
            torus(mb, c, t, side, n, a, b, r, 6, 3, "Chrome", "chain", smooth=False)
        else:
            torus(mb, c, t, n, side, a, b, r, 6, 3, "Chrome", "chain", smooth=False)
        if low is None or c.z < low[0].z:
            low = (c, n, t, side)
    # pendant hangs from the lowest link
    c, n, t, side = low
    down = Vector((0, 0, -1))
    down = (down - n * down.dot(n)).normalized()
    across = n.cross(down).normalized()
    ring_c = c + down * 0.07
    torus(mb, ring_c, down, n, across, 0.03, 0.03, 0.009, 6, 3, "Chrome", "pendant", smooth=False)
    star_c = c + down * 0.2
    star4(mb, star_c, across, -down, n, 0.11, 0.075, 0.024, 0.034, 0.005, -0.005, "Chrome", "pendant", back_apex=-0.03)
    bmesh.ops.recalc_face_normals(mb.bm, faces=mb.bm.faces)
    return mb


# ------------------------------------------------------------------ assembly
COMPONENTS = ["Upper", "Sole", "Tongue", "Eyelets", "Laces", "DualLock_Straps",
              "DualLock_Buckles", "Starcore", "Emblems", "OrbitChain"]


def build_left(P, col, root, last=None):
    surf = UpperSurface(P, last)
    K = surf.K
    sole_mb, sole_info = build_sole(P, surf)
    builders = {
        "Upper": build_upper(P, surf),
        "Sole": sole_mb,
        "Tongue": build_tongue(surf),
        "Eyelets": build_eyelets(surf),
        "Laces": build_laces(surf),
        "DualLock_Straps": build_straps(surf),
        "DualLock_Buckles": build_buckles(surf),
        "Starcore": build_starcore(surf),
        "Emblems": build_emblems(surf, sole_info),
    }
    if P.get("with_chain", True):
        builders["OrbitChain"] = build_chain(surf)
    objs = {}
    for name in COMPONENTS:
        if name not in builders:
            continue
        bm = builders[name].bm  # design units -> studs
        bmesh.ops.scale(bm, vec=Vector((K, K, K)), verts=bm.verts)
        ob = builders[name].to_object("L_" + name, col, parent=root)
        C.compact_material_slots(ob)
        ob["sf_component"] = name
        ob["sf_side"] = "L"
        objs[name] = ob
    objs["OrbitChain" if "OrbitChain" in objs else "Upper"]["sf_removable"] = "OrbitChain" in objs
    collar = {k: [tuple(c * K for c in p) for p in pts] for k, pts in builders["Upper"].collar_info.items()}
    return objs, {"footprint": [tuple(c * K for c in f) for f in sole_info["footprint"]],
                  "K": K, "S": surf.last["S"], "collar": collar}


def mirror_object(src, name, col, parent):
    me = src.data.copy()
    me.name = name
    me.transform(Matrix.Scale(-1.0, 4, (1.0, 0.0, 0.0)))
    me.flip_normals()
    me.update()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.parent = parent
    for k in ("sf_roles", "sf_component"):
        if k in src:
            ob[k] = src[k]
    ob["sf_side"] = "R"
    return ob


def apply_root_transform(root, P, side, spacing):
    sx = 1.0 if side == "L" else -1.0
    pos = P["position"]
    root.location = (sx * (spacing * 0.5 + pos[0]), pos[1], pos[2])
    rx, ry, rz = (math.radians(a) for a in P["rotation"])
    root.rotation_euler = (rx, sx * ry, sx * rz)
    root.scale = (P["scale"],) * 3


def build_pair(P, collection_name="STARFORGE_X1"):
    import json
    last = make_last(P)
    col = C.ensure_collection(collection_name)
    pair = C.new_empty("STARFORGE_X1_PAIR", col, display="ARROWS", size=0.5)
    rootL = C.new_empty("STARFORGE_X1_L", col, parent=pair, display="CUBE", size=0.08)
    rootR = C.new_empty("STARFORGE_X1_R", col, parent=pair, display="CUBE", size=0.08)
    for r, side in ((rootL, "L"), (rootR, "R")):
        apply_root_transform(r, P, side, last["pair_spacing"])
        r["sf_side"] = side
        r["sf_params"] = json.dumps(P)
        r["sf_body"] = json.dumps(last["body"])
        r["sf_K"] = last["K"]
    pair["sf_params"] = json.dumps(P)
    pair["sf_body"] = json.dumps(last["body"])
    pair["sf_K"] = last["K"]
    objsL, info = build_left(P, col, rootL, last)
    info["last"] = last
    objsR = {}
    for name, ob in objsL.items():
        objsR[name] = mirror_object(ob, "R_" + name, col, rootR)
    return {"pair": pair, "rootL": rootL, "rootR": rootR, "L": objsL, "R": objsR, "info": info}


def main():
    args = C.script_args()
    P = C.load_params(args[0] if args else None)
    C.reset_scene()
    res = build_pair(P)
    import materials  # noqa: E402
    materials.build_all_colorways(res["info"]["K"])
    materials.apply_colorway(P["colorway"])
    tris = {n: C.tri_count(o.data) for n, o in res["L"].items()}
    print("STARFORGE left-shoe source triangles:", tris, "total", sum(tris.values()))
    out = os.path.join(C.ensure_dir(C.EXPORT_DIR), "STARFORGE_X1_source.blend")
    bpy.ops.wm.save_as_mainfile(filepath=out)
    print("saved", out)


if __name__ == "__main__":
    main()
