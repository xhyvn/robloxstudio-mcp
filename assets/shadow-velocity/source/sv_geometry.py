"""SHADOW VELOCITY - garment geometry (pure numpy, no bpy).

The shirt's outer surface is built as the boundary of a union of grid cells
(an upside-down T: wide shoulder/sleeve band + narrower cropped body), which
gives an all-quad, predictable topology. Then:
  1. the neck hole is warped from a rectangle to an ellipse,
  2. vertices are projected onto rounded boxes (soft fabric edges),
  3. low-frequency shaping (chest volume, hem/sleeve flare, shoulder drop),
  4. a fabric thickness shell + rim is generated (own solidify, sharp rims).

Every vertex keeps its pre-rounding "design position" P0. Textures are
evaluated from P0, so prints and seams stay continuous across UV seams.
"""
import numpy as np
from sv_params import *


def sstep(e0, e1, x):
    t = np.clip((np.asarray(x, dtype=float) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


class Surface:
    """Single-sided quad surface with per-corner attributes."""

    def __init__(self):
        self.P = None        # (N,3) final positions
        self.P0 = None       # (N,3) design positions
        self.faces = []      # list of 4-tuples (vertex ids)
        self.panel = []      # per face panel id
        self.island = []     # per face island id
        self.uv0 = []        # per face: 4x2 unfolded island coords (studs)
        self.duv = []        # per face: 4x2 panel design coords (studs)


# -----------------------------------------------------------------------------
# outer shell
# -----------------------------------------------------------------------------
def _knots():
    xk = sorted(set([-v for v in X_KNOTS_POS] + [0.0] + X_KNOTS_POS))
    return np.array(xk), np.array(Y_KNOTS, float), np.array(Z_KNOTS, float)


def _island_uv(panel, cy, p):
    """Unfolded island coordinates. Front island = front sheet + front halves of
    top / sleeve end walls; back island likewise. Rotations only, no mirroring."""
    X, Y, Z = p
    if panel == PANEL["FRONT"]:
        return 0, (X, Z)
    if panel == PANEL["BACK"]:
        return 1, (-X, Z)
    if panel == PANEL["TOP"]:
        return (0, (X, Z_TOP + (Y + D))) if cy < 0 else (1, (-X, Z_TOP + (D - Y)))
    if panel == PANEL["END_L"]:
        return (0, (W_S + (Y + D), Z)) if cy < 0 else (1, (-W_S - (D - Y), Z))
    if panel == PANEL["END_R"]:
        return (0, (-W_S - (Y + D), Z)) if cy < 0 else (1, (W_S + (D - Y), Z))
    if panel == PANEL["SIDE_L"]:
        return 2, (Y, Z)
    if panel == PANEL["SIDE_R"]:
        return 3, (-Y, Z)
    raise ValueError(panel)


def _design_uv(panel, p):
    """Panel-proper planar coords as seen from outside (u right, v up)."""
    X, Y, Z = p
    return {
        PANEL["FRONT"]: (X, Z), PANEL["BACK"]: (-X, Z), PANEL["TOP"]: (X, Y),
        PANEL["END_L"]: (Y, Z), PANEL["SIDE_L"]: (Y, Z),
        PANEL["END_R"]: (-Y, Z), PANEL["SIDE_R"]: (-Y, Z),
    }[panel]


def build_shell():
    xk, yk, zk = _knots()
    nx, ny, nz = len(xk) - 1, len(yk) - 1, len(zk) - 1

    def solid(i, j, k):
        if not (0 <= i < nx and 0 <= j < ny and 0 <= k < nz):
            return False
        cx = 0.5 * (xk[i] + xk[i + 1])
        cz = 0.5 * (zk[k] + zk[k + 1])
        if abs(cx) < W_B and Z_HEM < cz < Z_TOP:
            return True
        return abs(cx) < W_S and Z_SLV < cz < Z_TOP

    vid, P0 = {}, []

    def V(g):
        g = tuple(g)
        if g not in vid:
            vid[g] = len(P0)
            P0.append((xk[g[0]], yk[g[1]], zk[g[2]]))
        return vid[g]

    raw = []  # (quad grid pts, axis, sign, center)
    for i in range(nx):
        for j in range(ny):
            for k in range(nz):
                if not solid(i, j, k):
                    continue
                c = (0.5 * (xk[i] + xk[i + 1]), 0.5 * (yk[j] + yk[j + 1]),
                     0.5 * (zk[k] + zk[k + 1]))
                for axis in range(3):
                    for sgn in (-1, 1):
                        nb = [i, j, k]
                        nb[axis] += sgn
                        if solid(*nb):
                            continue
                        if axis == 2 and sgn < 0:
                            continue  # hem + sleeve openings stay open
                        if (axis == 2 and sgn > 0 and abs(c[0]) < HOLE_X
                                and abs(c[1]) < HOLE_Y):
                            continue  # neck opening
                        base = [i, j, k]
                        if sgn > 0:
                            base[axis] += 1
                        a1, a2 = [a for a in range(3) if a != axis]
                        quad = []
                        for d1, d2 in ((0, 0), (1, 0), (1, 1), (0, 1)):
                            g = list(base)
                            g[a1] += d1
                            g[a2] += d2
                            quad.append(V(g))
                        raw.append((quad, axis, sgn, c))

    P0 = np.array(P0, float)
    S = Surface()
    cys = []
    for quad, axis, sgn, c in raw:
        p = P0[quad]
        n = np.cross(p[1] - p[0], p[2] - p[0])
        if n[axis] * sgn < 0:
            quad = quad[::-1]
        if axis == 1:
            panel = PANEL["FRONT"] if sgn < 0 else PANEL["BACK"]
        elif axis == 2:
            panel = PANEL["TOP"]
        else:
            x = P0[quad[0], 0]
            if abs(abs(x) - W_S) < 1e-6:
                panel = PANEL["END_L"] if x > 0 else PANEL["END_R"]
            else:
                panel = PANEL["SIDE_L"] if x > 0 else PANEL["SIDE_R"]
        S.faces.append(tuple(quad))
        S.panel.append(panel)
        cys.append(c[1])

    global _GRID_FACES
    _GRID_FACES = S.faces

    # ---- 1. neck warp (top sheet only) ------------------------------------
    top = np.abs(P0[:, 2] - Z_TOP) < 1e-6
    u = P0[:, 0] / HOLE_X
    v = P0[:, 1] / HOLE_Y
    nb = np.maximum(np.abs(u), np.abs(v))
    nbs = np.maximum(nb, 1e-9)
    sx, sy = u / nbs, v / nbs
    sl = np.sqrt(sx * sx + sy * sy) + 1e-12
    tx, ty = nb * NECK_A * sx / sl, nb * NECK_B * sy / sl
    f = 1.0 - sstep(1.0, 1.45, nb)
    f[~top] = 0.0
    f[np.abs(P0[:, 1]) >= D - 1e-6] = 0.0
    f[nb < 1.0 - 1e-6] = 0.0
    P0[:, 0] += f * (tx - P0[:, 0])
    P0[:, 1] += f * (ty - P0[:, 1])
    neck_ring = top & (np.abs(nb - 1.0) < 1e-6)

    # ---- 2. rounded-box projection ---------------------------------------
    P = P0.copy()
    band = P0[:, 2] >= Z_SLV - 1e-6
    hx = np.where(band, W_S, W_B)
    r = np.where(band, R, R * (1.0 - sstep(2.70, 3.05, P0[:, 2])))
    q = P0.copy()
    q[:, 0] = np.clip(P0[:, 0], -(hx - r), hx - r)
    q[:, 1] = np.clip(P0[:, 1], -(D - r), D - r)
    q[:, 2] = np.minimum(P0[:, 2], np.where(band, Z_TOP - r, 1e9))
    d = P0 - q
    L = np.linalg.norm(d, axis=1)
    m = L > 1e-9
    P[m] = q[m] + (r[m] / L[m])[:, None] * d[m]

    # ---- 3. shaping --------------------------------------------------------
    X0, Y0, Z0 = P0.T
    ax0 = np.abs(X0)
    fb = np.abs(np.abs(Y0) - D) < 1e-6
    wl = np.where(band, W_S, W_B)
    fx = np.clip(1 - (ax0 / wl) ** 2, 0, 1)
    fz = np.clip(1 - ((Z0 - 3.15) / 1.05) ** 2, 0, 1)
    P[:, 1] += np.where(fb, np.sign(Y0) * 0.028 * fx * fz, 0.0)        # chest/back volume
    sleeve_bulge = np.exp(-((ax0 - 1.59) / 0.32) ** 2) * band * fb
    P[:, 1] += np.sign(Y0) * 0.012 * sleeve_bulge * np.clip((Z0 - 3.05) / 0.4, 0, 1)
    hem = (~band) & (Z0 < 2.44)
    s = 1 + 0.025 * np.clip((2.44 - Z0) / 0.30, 0, 1)                    # boxy hem flare
    P[hem, 0] *= s[hem]
    P[hem, 1] *= s[hem]
    slv = band & (ax0 > W_B + 1e-6) & (Z0 < 3.38)
    s = 1 + 0.03 * np.clip((3.38 - Z0) / 0.33, 0, 1)                     # sleeve flare
    cx = np.sign(X0) * 1.59
    P[slv, 0] = cx[slv] + (P[slv, 0] - cx[slv]) * s[slv]
    P[slv, 1] *= s[slv]
    sh = Z0 > 3.38                                                       # dropped shoulder slope
    P[sh, 2] -= 0.03 * sstep(0.7, 2.14, ax0[sh]) * (Z0[sh] - 3.38) / (Z_TOP - 3.38)
    front_neck = neck_ring & (Y0 < 0)                                    # crew-neck front dip
    P[front_neck, 2] -= 0.025 * (-Y0[front_neck] / NECK_B) ** 2
    P = cloth_displacement(P, P0, band)

    S.P, S.P0 = P, P0
    for fi, quad in enumerate(S.faces):
        isl, _ = _island_uv(S.panel[fi], cys[fi], P0[quad[0]])
        S.island.append(isl)
        S.uv0.append(np.array([_island_uv(S.panel[fi], cys[fi], P0[v])[1] for v in quad]))
        S.duv.append(np.array([_design_uv(S.panel[fi], P0[v]) for v in quad]))
    return S


def cloth_displacement(P, P0, band):
    """Low-frequency drape that matches the normal-map folds (sv_design)."""
    from sv_design import FOLDS_FRONT, FOLDS_BACK, _seg, vnoise
    X0, Y0, Z0 = P0.T
    ax = np.abs(X0)
    N = _vertex_normals_from_grid(P)
    front = np.abs(Y0 + D) < 1e-6
    back = np.abs(Y0 - D) < 1e-6
    side_wall = (~band) & (np.abs(ax - W_B) < 1e-6) & (np.abs(Y0) < D - 1e-6)
    d = np.zeros(len(P))
    for folds, mask in ((FOLDS_FRONT, front), (FOLDS_BACK, back)):
        for a, b, amp, w in folds:
            dist, t = _seg(ax, Z0, a, b)
            prof = (1 - t) ** 1.1 * sstep(0.0, 0.2, t)
            d += np.where(mask, 2.0 * amp * prof * np.exp(-(dist / 0.17) ** 2), 0.0)
    sleeve = band & (ax > W_B + 1e-6)
    s = np.where(np.abs(ax - W_S) < 1e-6, Y0 * 1.3, ax) + 0.4 * np.sign(X0)
    d += np.where(sleeve, 0.016 * np.sin(2 * np.pi * s / 0.62 + 1.1) * (1 - sstep(3.05, 3.50, Z0)), 0.0)
    u = np.where(np.abs(ax - W_B) < 1e-6, Y0, X0)
    d += np.where(~band, 0.016 * np.sin(2 * np.pi * u / 0.74 + 0.5) * (1 - sstep(2.14, 2.62, Z0)), 0.0)
    d += 0.008 * vnoise(P0, 1.7, 7)
    d[side_wall] = 0.0
    d[(np.abs(ax - W_B) < 0.05) & (np.abs(Z0 - Z_SLV) < 0.3)] *= 0.3   # keep the armpit tidy
    P = P + N * d[:, None]
    top = np.abs(Z0 - Z_TOP) < 0.08
    sag = 0.022 * np.sin(np.pi * np.clip((ax - 0.72) / 1.42, 0, 1))
    P[top, 2] -= sag[top] * np.clip(1 - np.abs(Y0[top]) / D, 0.35, 1)
    return P


_GRID_FACES = None


def _vertex_normals_from_grid(P):
    return vertex_normals(P, _GRID_FACES)


# -----------------------------------------------------------------------------
# layered under-sleeve tubes
# -----------------------------------------------------------------------------
def _rounded_rect_ring(hx, hy, rr, n_side=(1, 2, 2, 2, 1), n_arc=3):
    """CCW (seen from +Z) ring starting at the east-side middle."""
    pts = []
    ex, ny_ = hx - rr, hy - rr

    def line(a, b, n):
        for t in np.arange(n) / n:
            pts.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))

    def arc(c, a0, n):
        for t in np.arange(n) / n:
            ang = a0 + 0.5 * np.pi * t
            pts.append((c[0] + rr * np.cos(ang), c[1] + rr * np.sin(ang)))

    line((hx, 0), (hx, ny_), n_side[0])
    arc((ex, ny_), 0.0, n_arc)
    line((ex, hy), (-ex, hy), n_side[1])
    arc((-ex, ny_), 0.5 * np.pi, n_arc)
    line((-hx, ny_), (-hx, -ny_), n_side[2])
    arc((-ex, -ny_), np.pi, n_arc)
    line((-ex, -hy), (ex, -hy), n_side[3])
    arc((ex, -ny_), 1.5 * np.pi, n_arc)
    line((hx, -ny_), (hx, 0), n_side[4])
    return np.array(pts)


def build_inner_sleeves():
    S = Surface()
    P, P0 = [], []
    base = _rounded_rect_ring(INNER_HX, INNER_HY, INNER_R)
    n = len(base)
    for side in (+1, -1):
        ring = base.copy()
        if side > 0:  # left sleeve: start seam on the inner (torso-facing, -X) side
            start = int(np.argmin(np.abs(ring[:, 0] + INNER_HX) + np.abs(ring[:, 1])))
            ring = np.roll(ring, -start, axis=0)
        seg = np.linalg.norm(np.roll(ring, -1, axis=0) - ring, axis=1)
        arcl = np.concatenate([[0.0], np.cumsum(seg)])  # n+1 values (closing)
        cx = side * INNER_CX
        off = len(P)
        for zi, z in enumerate(INNER_Z):
            flare = 1.0 + 0.02 * (zi == 0)
            for (x, y) in ring:
                p = (cx + x * flare, y * flare, z)
                P.append(p)
                P0.append(p)
        panel = PANEL["INNER_L"] if side > 0 else PANEL["INNER_R"]
        isl = 4 if side > 0 else 5
        for zi in range(len(INNER_Z) - 1):
            for i in range(n):
                j = (i + 1) % n
                a, b = off + zi * n + i, off + zi * n + j
                c, d = off + (zi + 1) * n + j, off + (zi + 1) * n + i
                S.faces.append((a, b, c, d))
                S.panel.append(panel)
                S.island.append(isl)
                z0, z1 = INNER_Z[zi], INNER_Z[zi + 1]
                uv = np.array([(arcl[i], z0), (arcl[i + 1], z0), (arcl[i + 1], z1), (arcl[i], z1)])
                S.uv0.append(uv)
                S.duv.append(uv.copy())
    S.P = np.array(P, float)
    S.P0 = np.array(P0, float)
    return S


def merge(a, b):
    S = Surface()
    off = len(a.P)
    S.P = np.vstack([a.P, b.P])
    S.P0 = np.vstack([a.P0, b.P0])
    S.faces = list(a.faces) + [tuple(v + off for v in f) for f in b.faces]
    for k in ("panel", "island", "uv0", "duv"):
        setattr(S, k, list(getattr(a, k)) + list(getattr(b, k)))
    return S


# -----------------------------------------------------------------------------
# UV atlas (deterministic manual pack, uniform texel density, no mirroring)
# -----------------------------------------------------------------------------
def pack_uvs(S, border=0.03, gap=0.05):
    uv0 = np.array(S.uv0)            # (F,4,2)
    isl = np.array(S.island)
    boxes = {}
    for i in range(6):
        pts = uv0[isl == i].reshape(-1, 2)
        boxes[i] = (pts.min(0), pts.max(0))
    off = {}
    # tubes along the bottom
    y = border
    for i in (5, 4):
        lo, hi = boxes[i]
        off[i] = np.array([border, y]) - lo
        y += (hi - lo)[1] + gap
    # back island, then front island on top
    lo, hi = boxes[1]
    off[1] = np.array([border, y]) - lo
    y += (hi - lo)[1] + gap + 0.02
    lo, hi = boxes[0]
    off[0] = np.array([border, y]) - lo
    f_lo = lo
    top = y + (hi - lo)[1]
    # side walls tucked under the front island's sleeves
    for i, sgn in ((2, +1), (3, -1)):
        lo, hi = boxes[i]
        w, h = hi - lo
        u_left = (W_B + 0.04) if sgn > 0 else -(W_B + 0.04) - w
        v_top = Z_SLV - 0.02
        target = np.array([u_left, v_top - h]) + off[0]
        off[i] = target - lo
    width = max((boxes[0][1] - boxes[0][0])[0], (boxes[4][1] - boxes[4][0])[0]) + 2 * border
    size = max(width, top + border)
    uv = np.empty_like(uv0)
    for i in range(6):
        uv[isl == i] = (uv0[isl == i] + off[i]) / size
    S.uv = uv
    S.atlas_size = size            # studs covered by 0..1
    return S


# -----------------------------------------------------------------------------
# thickness (own solidify: inner shell + rim, rim edges sharp)
# -----------------------------------------------------------------------------
def vertex_normals(P, faces):
    N = np.zeros_like(P)
    for f in faces:
        p = P[list(f)]
        n = np.cross(p[2] - p[0], p[3] - p[1])  # quad normal (area weighted)
        for v in f:
            N[v] += n
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def solidify(S, t=THICK):
    n = len(S.P)
    N = vertex_normals(S.P, S.faces)
    P_in = S.P - t * N
    verts = np.vstack([S.P, P_in])
    P0 = np.vstack([S.P0, S.P0])
    faces, uvs, kind, src = [], [], [], []
    for fi, f in enumerate(S.faces):
        faces.append(tuple(f)); uvs.append(S.uv[fi]); kind.append(0); src.append(fi)
    for fi, f in enumerate(S.faces):
        faces.append(tuple(v + n for v in f[::-1])); uvs.append(S.uv[fi][::-1]); kind.append(1); src.append(fi)
    # boundary edges
    count = {}
    for fi, f in enumerate(S.faces):
        for c in range(4):
            a, b = f[c], f[(c + 1) % 4]
            key = (min(a, b), max(a, b))
            count.setdefault(key, []).append((fi, c, a, b))
    sharp = []
    for key, lst in count.items():
        if len(lst) != 1:
            continue
        fi, c, a, b = lst[0]
        ua, ub = S.uv[fi][c], S.uv[fi][(c + 1) % 4]
        faces.append((b, a, a + n, b + n))
        uvs.append(np.array([ub, ua, ua, ub]))
        kind.append(2); src.append(fi)
        sharp += [(a, b), (a + n, b + n)]
    return dict(verts=verts, P0=P0, faces=faces, uvs=uvs, kind=np.array(kind),
                src=np.array(src), sharp=sharp, n_outer=n)


def build_all():
    shell = build_shell()
    tubes = build_inner_sleeves()
    S = merge(shell, tubes)
    pack_uvs(S)
    return S
