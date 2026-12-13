"""
UV atlas layout: one 0-1 texture set for the whole jacket (Roblox layered
clothing uses a single SurfaceAppearance per MeshPart).

Pattern-space island coordinates (studs) from sc_geometry are packed into fixed
rectangles at a *uniform texel density* (except the hood lining, which is plain
and gets less space). Tiny solid-colour pieces (metal, cord, label edges, hood
rim, zipper teeth) are squeezed into swatch cells along the bottom row.
"""
from __future__ import annotations

import json

import numpy as np

# Islands that carry graphics/fabric and keep true proportions.
DENSITY = {
    "front": 1.0, "back": 1.0, "sleeve_L": 1.0, "sleeve_R": 1.0, "hood_out": 1.0,
    "hood_in": 0.55, "cuff_L": 1.0, "cuff_R": 1.0, "zipper": 1.0,
    "facing_L": 0.55, "facing_R": 0.55,
    "patch_club": 2.4, "patch_tech": 2.4, "patch_sleeve": 2.0,
}
# Islands that borrow another island's transform (hero-only overlay geometry).
ALIASES = {"stripe_L": "sleeve_L", "stripe_R": "sleeve_R"}
# Solid swatches: island -> swatch cell name
SWATCH = {
    "hardware": "metal", "zipper_teeth": "metal", "cord": "cord",
    "patch_club_edge": "patch_edge", "patch_tech_edge": "patch_edge",
    "patch_sleeve_edge": "patch_edge", "hood_rim": "lining_solid",
}
SWATCH_CELLS = ["metal", "cord", "patch_edge", "lining_solid"]
PAD = 0.010  # UV padding between islands


def island_bboxes(part_sets):
    bb = {}
    for parts in part_sets:
        for p in parts.values():
            for isl, uv in zip(p.islands, p.uvs):
                a = np.array(uv)
                lo, hi = a.min(0), a.max(0)
                if isl in bb:
                    bb[isl] = (np.minimum(bb[isl][0], lo), np.maximum(bb[isl][1], hi))
                else:
                    bb[isl] = (lo, hi)
    return bb


def shelf_pack(sizes, width=1.0 - 2 * PAD):
    """sizes: list of (name, w, h). Returns positions and total height."""
    order = sorted(sizes, key=lambda t: -t[2])
    x = y = shelf_h = 0.0
    pos = {}
    for name, w, h in order:
        if x + w > width + 1e-9:
            y += shelf_h + PAD
            x = 0.0
            shelf_h = 0.0
        pos[name] = (x, y)
        x += w + PAD
        shelf_h = max(shelf_h, h)
    return pos, y + shelf_h


def make_layout(part_sets):
    bb = island_bboxes(part_sets)
    names = [n for n in DENSITY if n in bb]
    swatch_h = 0.035
    lo_s, hi_s = 0.01, 1.0
    for _ in range(40):  # binary-search the largest uniform scale that fits
        s = 0.5 * (lo_s + hi_s)
        sizes = [(n, (bb[n][1][0] - bb[n][0][0]) * s * DENSITY[n],
                  (bb[n][1][1] - bb[n][0][1]) * s * DENSITY[n]) for n in names]
        if any(w > 1 for _, w, _ in sizes):
            hi_s = s
            continue
        pos, H = shelf_pack(sizes)
        if H <= 1.0 - swatch_h - 2 * PAD:
            lo_s = s
        else:
            hi_s = s
    s = lo_s
    sizes = [(n, (bb[n][1][0] - bb[n][0][0]) * s * DENSITY[n],
              (bb[n][1][1] - bb[n][0][1]) * s * DENSITY[n]) for n in names]
    pos, H = shelf_pack(sizes)
    islands = {}
    for n, w, h in sizes:
        x, y = pos[n]
        # shelves grow downward in image space: v = 1 - y
        v_top = 1.0 - PAD - y
        k = s * DENSITY[n]
        islands[n] = dict(scale=k, rect=[x + PAD, v_top - h, x + PAD + w, v_top],
                          phys_min=list(map(float, bb[n][0])), phys_max=list(map(float, bb[n][1])))
    cw = (1.0 - PAD * (len(SWATCH_CELLS) + 1)) / len(SWATCH_CELLS)
    cells = {}
    for i, c in enumerate(SWATCH_CELLS):
        x0 = PAD + i * (cw + PAD)
        cells[c] = [x0, PAD, x0 + cw, PAD + swatch_h]
    return dict(texel_scale=s, islands=islands, swatches=cells,
                phys_bb={k: [list(map(float, v[0])), list(map(float, v[1]))] for k, v in bb.items()})


def phys_to_uv(layout, island, u, v):
    island = ALIASES.get(island, island)
    if island in SWATCH:
        cell = layout["swatches"][SWATCH[island]]
        lo, hi = layout["phys_bb"][island]
        fu = (u - lo[0]) / max(hi[0] - lo[0], 1e-6)
        fv = (v - lo[1]) / max(hi[1] - lo[1], 1e-6)
        m = 0.15
        return (cell[0] + (m + fu * (1 - 2 * m)) * (cell[2] - cell[0]),
                cell[1] + (m + fv * (1 - 2 * m)) * (cell[3] - cell[1]))
    if island not in layout["islands"]:  # non-garment helper geometry (mannequin, cages)
        return (u * 0.05 % 1.0, v * 0.05 % 1.0)
    I = layout["islands"][island]
    k = I["scale"]
    return (I["rect"][0] + (u - I["phys_min"][0]) * k, I["rect"][1] + (v - I["phys_min"][1]) * k)


def save(layout, path):
    with open(path, "w") as f:
        json.dump(layout, f, indent=1)
