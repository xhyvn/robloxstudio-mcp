"""
Layered tee (variant "men_tee"): a boxy, washed-black short-sleeve T-shirt worn over a
white long-sleeve tee, built as ONE Roblox layered-clothing item on the same avatar
fit as the racing jacket (rj_geometry: template joints, design space, shoulder-pivot
sleeves, collisions).

Pieces (game and hero LOD):
  01_Main_Body           black body with crew-neck rib; the white layer's neckline
                         (collar lining + rim) and its hem band showing below the black hem
  02/03 *_Sleeve         black short sleeves to just above the elbow, turned-in hem
                         with a deep inner wall (no see-through into the wide opening)
  04/05 *_Inner_Sleeve   white long sleeves from inside the black ones to the wrist
  06/07 *_Cuff           white rib cuffs
"""
from __future__ import annotations

import numpy as np

import rj_geometry as G
from rj_geometry import LOD, Part, add_grid, catmull, pattern_uv, smoothstep

BLACK_SLEEVE_END = 0.95   # L along the arm (elbow at 1.01): black sleeve hem
BLACK_HEM_DEPTH = 0.32    # L: the black sleeve's turned-in hem runs this far back inside
WHITE_SLEEVE_START = 0.40  # L: the white sleeve starts well inside the black one

# White layer hem band (z, a, b): hidden top inside the black body, the visible band
# below the black hem (2.08), the bottom edge, the rim and the turned-in inner wall.
HEM_LAYER = np.array([
    [2.30, 0.742, 0.522],
    [2.10, 0.758, 0.538],
    [1.94, 0.766, 0.546],
    [1.928, 0.757, 0.537],
    [2.00, 0.748, 0.528],
])
HEM_N, HEM_YC = 2.7, -0.11


def s_for_L(Lt, side=1):
    """Sleeve-axis parameter s whose point lies at arc length Lt along the arm."""
    s = np.linspace(0, 1, 801)
    A, _ = G.sleeve_axis(side, s)
    Ls = np.array([G.arm_project(a, side)[0] for a in A])
    Ls = np.maximum.accumulate(Ls) + np.linspace(0, 1e-6, len(Ls))
    return float(np.interp(Lt, Ls, s))


def L_of_s(s, side=1):
    A, _ = G.sleeve_axis(side, np.atleast_1d(s))
    return np.array([G.arm_project(a, side)[0] for a in A])


def sleeve_rings(side, s, r, phi, detail, underarm=0.06, ripple=1.0):
    """Rings around the sleeve axis: s (rows,), r (rows,), phi (cols,) -> (rows, cols, 3)."""
    A, T, N, F = G.sleeve_frame(side, np.asarray(s, float))
    ph = np.tile(phi, (len(s), 1))
    ang = ph + G.STRIPE_PHI
    rr = np.asarray(r, float)[:, None] * np.ones_like(ph)
    if detail:
        rr = rr + ripple * (0.006 * np.sin(3 * ph + 7 * np.asarray(s)[:, None])
                            + 0.004 * np.sin(5 * ph - 11 * np.asarray(s)[:, None] + 1.0))
    else:
        rr = rr + ripple * 0.006 * np.sin(3 * ph + 5 * np.asarray(s)[:, None])
    # flatter underarm, clear of the torso (not at the root)
    inner = np.clip(-np.cos(ph), 0, None) ** 2
    rr = rr - underarm * inner * smoothstep(0.04, 0.2, np.asarray(s))[:, None]
    return A[:, None, :] + rr[..., None] * (np.cos(ang)[..., None] * N[:, None, :]
                                             + np.sin(ang)[..., None] * F[:, None, :])


def _sleeve_uv(P):
    cols = P.shape[1]
    half = cols // 2
    icols = list(range(half, cols)) + list(range(0, half + 1))  # underarm seam round the top
    U, V = pattern_uv(P, icols, icols.index(0))
    return icols, U, V


def _outward_from_axis(side, s):
    A, _ = G.sleeve_axis(side, np.asarray(s, float))

    def outward(c):
        k = np.argmin(np.linalg.norm(A - c, axis=1))
        return c - A[k]
    return outward


def black_radius(s, sB):
    # narrow cap at the root (inside the body, turns with the arm), then a wide boxy
    # short sleeve, slightly flared at the hem
    return np.interp(s, [0.0, 0.035, 0.08, 0.16, sB], [0.215, 0.265, 0.300, 0.325, 0.345])


def build_black_sleeve(side, lod):
    L = LOD[lod]
    cols = L["sleeve_cols"]
    sB = s_for_L(BLACK_SLEEVE_END, side)
    s_in = s_for_L(BLACK_SLEEVE_END - BLACK_HEM_DEPTH, side)
    n_out = max(6, int(round(L["sleeve_rows"] * sB * (1.0 if L["detail"] else 0.7))))
    s_out = np.linspace(0.0, sB, n_out + 1)
    r_out = black_radius(s_out, sB)
    rB = float(r_out[-1])
    # turned-in hem: rim, then the inner wall back up inside the sleeve
    s_fold = np.array([sB, sB - 0.35 * (sB - s_in), s_in])
    r_fold = np.array([rB - 0.016, rB - 0.024, rB - 0.040])
    s_all = np.concatenate([s_out, s_fold])
    r_all = np.concatenate([r_out, r_fold])
    phi = np.linspace(0, 2 * np.pi, cols, endpoint=False)
    P = sleeve_rings(side, s_all, r_all, phi, L["detail"])
    P_out = G.collide_sleeve(P[: len(s_out)].copy(), s_out)
    # the fold follows the outer wall's collision shift at the hem
    shift = P_out[-1] - P[len(s_out) - 1]
    P[: len(s_out)] = P_out
    P[len(s_out):] += shift[None]
    part = Part("02_Left_Sleeve" if side > 0 else "03_Right_Sleeve")
    icols, U, V = _sleeve_uv(P)
    add_grid(part, P, U, V, "sleeve_L" if side > 0 else "sleeve_R", "shell", cols=icols,
             outward=_outward_from_axis(side, s_out))
    return part


def white_radius(Ls):
    return np.interp(Ls, [0.40, 0.80, 1.00, 1.40, 1.80, G.SLEEVE_END_L],
                     [0.250, 0.232, 0.215, 0.190, 0.172, 0.166])


def build_white_sleeve(side, lod):
    L = LOD[lod]
    cols = L["sleeve_cols"]
    s0 = s_for_L(WHITE_SLEEVE_START, side)
    n = max(7, int(round(L["sleeve_rows"] * (1 - s0) * (1.0 if L["detail"] else 0.65))))
    s = np.linspace(s0, 1.0, n + 1)
    r = white_radius(L_of_s(s, side))
    phi = np.linspace(0, 2 * np.pi, cols, endpoint=False)
    P = sleeve_rings(side, s, r, phi, L["detail"], underarm=0.03, ripple=0.8)
    P = G.collide_sleeve(P, s)
    part = Part("04_Left_Inner_Sleeve" if side > 0 else "05_Right_Inner_Sleeve")
    icols, U, V = _sleeve_uv(P)
    add_grid(part, P, U, V, "isleeve_L" if side > 0 else "isleeve_R", "shell", cols=icols,
             outward=_outward_from_axis(side, s))
    return part


def build_cuff(side, lod):
    """White rib cuff on the forearm line: outer wall, rim, inner wall."""
    L = LOD[lod]
    cols = L["cuff_cols"]
    D = G.FORE_DIR * np.array([side, 1, 1])
    e0, cl = G.SLEEVE_END_L, G.CUFF_LEN
    prof = np.array([
        [e0 - 0.05, 0.160],
        [e0 + 0.03, 0.150],
        [e0 + cl - 0.015, 0.142],
        [e0 + cl, 0.133],
        [e0 + cl - 0.015, 0.123],
        [e0 + 0.02, 0.128],
    ])
    if L["detail"]:
        prof = catmull(prof, [3, 8, 3, 3, 8])
    N = np.array([-D[2] * side, 0, D[0] * side])
    N /= np.linalg.norm(N)
    F = np.array([0, -1.0, 0]) - D * (-D[1])
    F /= np.linalg.norm(F)
    phi = np.linspace(0, 2 * np.pi, cols, endpoint=False)
    P = np.zeros((len(prof), cols, 3))
    for j, (l, r) in enumerate(prof):
        rr = r + (0.004 * np.sin(phi * 40) if L["detail"] else np.zeros(cols))
        ang = phi + G.STRIPE_PHI
        P[j] = G.cuff_axis(side, l) + rr[:, None] * (np.cos(ang)[:, None] * N + np.sin(ang)[:, None] * F)
    part = Part("06_Left_Cuff" if side > 0 else "07_Right_Cuff")
    icols = list(range(cols)) + [0]
    U, V = pattern_uv(P, icols, 0)
    centre = G.cuff_axis(side, e0 + cl / 2)

    def outward(c):
        v = c - centre
        return v - D * np.dot(v, D)
    add_grid(part, P, U, V, "cuff_L" if side > 0 else "cuff_R", "rib", cols=icols, outward=outward)
    return part


def build_hem_layer(part, lod):
    """White long-sleeve tee's hem band showing below the black hem."""
    L = LOD[lod]
    cols = L["body_cols"]
    K = HEM_LAYER
    if L["detail"]:
        K = catmull(K, [8, 10, 2, 4])
    P = np.zeros((len(K), cols, 3))
    for j, (z, a, b) in enumerate(K):
        ring = G.resample_ring(a, b, HEM_N, HEM_YC, cols, start=np.pi)  # seam at centre back
        P[j, :, 0], P[j, :, 1], P[j, :, 2] = ring[:, 0], ring[:, 1], z
    icols = list(range(cols)) + [0]
    U, V = pattern_uv(P, icols, 0)
    add_grid(part, P, U, V, "hem_layer", "shell", cols=icols,
             outward=lambda c: np.array([c[0], c[1] - HEM_YC, 0.0]))


def build_body(lod):
    P, TH = G.body_grid(lod)  # closed ring (FRONT_GAP 0), collar rows included
    rows, cols, _ = P.shape
    q = cols // 4
    part = Part("01_Main_Body")

    def outward(c):
        return np.array([c[0], c[1], 0.0])
    fcols = list(range(3 * q, cols)) + list(range(0, q + 1))  # side seam round the front
    U, V = pattern_uv(P, fcols, fcols.index(0))
    add_grid(part, P, U, V, "front", "shell", cols=fcols, outward=outward)
    bcols = list(range(q, 3 * q + 1))
    U, V = pattern_uv(P, bcols, bcols.index(2 * q))
    add_grid(part, P, U, V, "back", "shell", cols=bcols, outward=outward)
    # white layer: neckline (lining + rim of the crew neck) and hem band
    G.build_collar_lining(part, P, P[:, 0].copy(), lod)
    build_hem_layer(part, lod)
    return part, P


def build_all(lod):
    parts = {}
    body, _ = build_body(lod)
    parts[body.name] = body
    for side in (1, -1):
        for fn in (build_black_sleeve, build_white_sleeve, build_cuff):
            p = fn(side, lod)
            parts[p.name] = p
    for p in parts.values():
        G.part_to_template(p)
    return dict(sorted(parts.items()))


if __name__ == "__main__":
    for lod in ("game", "hero"):
        parts = build_all(lod)
        tot = 0
        for k, p in parts.items():
            print(f"{lod:5s} {k:24s} verts={len(p.verts):6d} tris={p.tris():6d}")
            tot += p.tris()
        print(lod, "TOTAL tris", tot)
