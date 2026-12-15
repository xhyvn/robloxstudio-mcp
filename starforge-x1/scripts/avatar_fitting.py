"""avatar_fitting.py - fit checks and re-targeting for STARFORGE X1.

What it does
  * builds a simple proxy of a body's foot + lower leg (rounded foot and an
    elliptic ankle for human-shaped bodies, boxes for block bodies);
  * tests the generated LEFT shoe against it:
      - every foot point must be inside the closed shoe volume (Upper + Sole),
        with a measured clearance to the visible outer surface;
      - lower-leg points either sit inside the shoe volume or pass through the
        collar opening; anything else is reported as poke-through;
  * repeats that for estimated comparison bodies, each with a shoe REBUILT from
    its own profile (what the fitting parameters can do), and reports how much a
    single published shoe would have to stretch to reach each of them through
    Roblox's cage fitting (an estimate; Roblox's real fitting was not run here);
  * re-targets the generator to an exact avatar from Roblox Studio part sizes.

These are geometric checks against PROXIES. They are not Roblox's own fitting
and they do not replace trying the shoe on the real avatars in Studio.

Usage
  python avatar_fitting.py                       # report for the default body + proxies
  python avatar_fitting.py --sizes FW FH FL LW LH LD SPACING [--box]
        Studio sizes: LeftFoot.Size (X Y Z) -> FW FH FL, LeftLowerLeg.Size (X Y Z)
        -> LW LH LD, SPACING = X distance between LeftFoot and RightFoot.
        Writes export/params_my_avatar.json, usable by build_all.py --params.
"""
import json
import math
import os
import sys

import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sf_common as C  # noqa: E402
import generate_starforge as G  # noqa: E402

TAU = 2.0 * math.pi
RAY_DIRS = [Vector((0.123, 0.211, 0.970)).normalized(),
            Vector((-0.671, 0.402, 0.623)).normalized(),
            Vector((0.288, -0.857, 0.427)).normalized()]
TIGHT = 0.008          # studs: closer than this to the outside counts as "tight"


# ------------------------------------------------------------------ proxies
def _superellipse(n, e):
    out = []
    for k in range(n):
        th = TAU * k / n
        c, s = math.cos(th), math.sin(th)
        out.append((math.copysign(abs(c) ** (2.0 / e), c), math.copysign(abs(s) ** (2.0 / e), s)))
    return out


def proxy_rings(body, n=40):
    """Closed ring stacks (foot, leg) in shoe-local studs, origin = foot-bottom centre."""
    FW, FH, FL = body["foot"]
    LW, LD, LH = body["lower_leg"]
    cy = body.get("leg_cy", 0.0)
    box = body.get("leg_shape") == "box"
    hwr = body.get("heel_width_ratio", 1.0)
    e_foot = 10.0 if box else 3.0
    prof = _superellipse(n, e_foot)
    if box:
        levels = [(0.0, 0.985), (0.04, 1.0), (0.5, 1.0), (0.96, 1.0), (1.0, 0.985)]
    else:
        levels = [(0.0, 0.92), (0.08, 0.99), (0.25, 1.0), (0.55, 1.0), (0.8, 0.95), (0.93, 0.86), (1.0, 0.74)]
    foot = []
    for zf, s in levels:
        ring = []
        for ct, st in prof:
            y = -ct * FL / 2.0                      # ct=+1 -> toe (-Y)
            w = FW / 2.0 * (1.0 if y <= 0 else 1.0 + (hwr - 1.0) * (y / (FL / 2.0)))
            ring.append(Vector((st * w * s, y * (1.0 - (1.0 - s) * 0.35), zf * FH)))
        foot.append(ring)
    leg_prof = _superellipse(n, 10.0 if box else 2.0)
    z0, z1 = FH * 0.6, FH + LH
    nz = max(int((z1 - z0) / 0.04), 4)
    leg = []
    for k in range(nz + 1):
        z = z0 + (z1 - z0) * k / nz
        leg.append([Vector((st * LW / 2.0, cy - ct * LD / 2.0, z)) for ct, st in leg_prof])
    return foot, leg


def _rings_to_bmesh(bm, rings):
    vs = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(vs[0])
    for a, b in zip(vs[:-1], vs[1:]):
        for k in range(n):
            bm.faces.new([a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]])
    bm.faces.new(list(reversed(vs[0])))
    bm.faces.new(vs[-1])


def build_proxy_object(body, name, collection, location=(0, 0, 0), mirror=False):
    foot, leg = proxy_rings(body)
    bm = bmesh.new()
    _rings_to_bmesh(bm, foot)
    _rings_to_bmesh(bm, leg)
    if mirror:
        for v in bm.verts:
            v.co.x = -v.co.x
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    ob.location = location
    collection.objects.link(ob)
    return ob


def sample_points(body, n=40):
    """Dense surface samples of the proxy: (point, 'foot'|'leg')."""
    foot, leg = proxy_rings(body, n)
    pts = []
    for rings, kind in ((foot, "foot"), (leg, "leg")):
        for a, b in zip(rings[:-1], rings[1:]):
            for k in range(n):
                pa, pb = a[k], b[k]
                pts.append((pa, kind))
                pts.append(((pa + pb) * 0.5, kind))
        pts.extend((p, kind) for p in rings[-1])
        # caps: a few interior points so a too-short shoe is caught at the sole
        for r in (rings[0], rings[-1]):
            c = sum(r, Vector()) / len(r)
            for f in (0.0, 0.5):
                pts.extend((c.lerp(p, f), kind) for p in r[::4])
    return pts


# -------------------------------------------------------------- shoe volume
def _mesh_arrays(ob):
    me = ob.data
    verts = [v.co.copy() for v in me.vertices]
    polys = [list(p.vertices) for p in me.polygons]
    parts = [0] * len(polys)
    attr = me.attributes.get("sf_part")
    if attr:
        parts = [a.value for a in attr.data]
    return verts, polys, parts


def _inside(bvh, p):
    votes = 0
    for d in RAY_DIRS:
        hits, o = 0, p.copy()
        for _ in range(64):
            loc, _n, _i, _d = bvh.ray_cast(o, d)
            if loc is None:
                break
            hits += 1
            o = loc + d * 1e-5
        votes += hits % 2
    return votes >= 2


class ShoeVolume:
    """Closed Upper + Sole volumes of one generated shoe (shoe-local coordinates)."""

    def __init__(self, upper_ob, sole_ob, collar):
        hidden = C.PART["hidden"]
        self.solids = []
        arrays = []
        for ob in (upper_ob, sole_ob):
            v, p, parts = _mesh_arrays(ob)
            arrays.append((v, p, parts))
            self.solids.append(BVHTree.FromPolygons(v, p))
        ext_v, ext_p = [], []
        for idx, (v, p, parts) in enumerate(arrays):
            other = self.solids[1 - idx]
            for poly, part in zip(p, parts):
                if part == hidden:
                    continue
                c = sum((v[i] for i in poly), Vector()) / len(poly)
                if _inside(other, c):
                    continue  # buried inside the other volume: never visible
                base = len(ext_v)
                ext_v.extend(v[i] for i in poly)
                ext_p.append(list(range(base, base + len(poly))))
        self.exterior = BVHTree.FromPolygons(ext_v, ext_p)
        all_v, all_p = [], []   # every real surface (the hidden caps are not walls)
        for v, p, parts in arrays:
            base = len(all_v)
            all_v.extend(v)
            all_p.extend([[i + base for i in poly] for poly, part in zip(p, parts) if part != hidden])
        self.all = BVHTree.FromPolygons(all_v, all_p)
        self.opening = [(x, y) for x, y, _z in collar["lining_bottom"]]
        self.opening_z = min(z for _x, _y, z in collar["lining_bottom"])
        self.top_z = max(z for _x, _y, z in collar["top"])

    def inside(self, p):
        return any(_inside(b, p) for b in self.solids)

    def in_opening(self, p):
        x, y = p.x, p.y
        poly, n, ins = self.opening, len(self.opening), False
        for k in range(n):
            (x1, y1), (x2, y2) = poly[k], poly[(k + 1) % n]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                ins = not ins
        return ins and p.z >= self.opening_z - 0.01


def check_fit(vol, body):
    """Classify proxy samples against the shoe volume."""
    res = {"points": 0, "poke_foot": 0, "poke_leg": 0, "tight": 0, "in_opening": 0,
           "min_clearance": None, "p05_clearance": None, "opening_min_clearance": None, "pokes": []}
    clear, open_clear = [], []
    for p, kind in sample_points(body):
        if kind == "leg" and p.z > vol.top_z:
            continue
        res["points"] += 1
        if vol.inside(p):
            loc, _n, _i, d = vol.exterior.find_nearest(p)
            clear.append(d)
            if d < TIGHT:
                res["tight"] += 1
        elif kind == "leg" and vol.in_opening(p):
            res["in_opening"] += 1
            loc, _n, _i, d = vol.all.find_nearest(p)
            open_clear.append(d)
        else:
            res["poke_" + kind] += 1
            if len(res["pokes"]) < 12:
                res["pokes"].append([round(c, 3) for c in p])
    if clear:
        clear.sort()
        res["min_clearance"] = round(clear[0], 4)
        res["p05_clearance"] = round(clear[int(0.05 * (len(clear) - 1))], 4)
    if open_clear:
        res["opening_min_clearance"] = round(min(open_clear), 4)
    res["pass"] = res["poke_foot"] == 0 and res["poke_leg"] == 0
    return res


def cage_stretch(src, dst):
    """Per-axis scale a cage fit would need to move a shoe from body src to dst."""
    (sw, sh, sl), (dw, dh, dl) = src["foot"], dst["foot"]
    (lw, ld, _), (mw, md, _) = src["lower_leg"], dst["lower_leg"]
    foot = (dw / sw, dl / sl, dh / sh)
    ankle = (mw / lw, md / ld)
    allr = list(foot[:2]) + list(ankle)
    aniso = max(allr) / min(allr)
    return {"foot_xyz": [round(f, 3) for f in foot], "ankle_xy": [round(a, 3) for a in ankle],
            "anisotropy": round(aniso, 3),
            "verdict": "close" if aniso < 1.25 else "noticeable stretch" if aniso < 1.6 else "heavy distortion likely"}


# ------------------------------------------------------------------- runner
def fit_body(P, body, collection_name):
    """Build a shoe for `body` with params P and test it against that body's proxy."""
    Pb = dict(P)
    Pb["body"] = body
    res = G.build_pair(Pb, collection_name)
    vol = ShoeVolume(res["L"]["Upper"], res["L"]["Sole"], res["info"]["collar"])
    out = check_fit(vol, body)
    last = res["info"]["last"]
    out["shoe"] = {"length": round(last["S"], 3), "width": round(last["width"], 3),
                   "collar_height": round(last["collar_height"], 3), "detail_scale_K": round(last["K"], 3),
                   "tris_left": sum(C.tri_count(o.data) for o in res["L"].values())}
    return res, out


def run_report(P, bodies=None, out_path=None):
    C.reset_scene()
    src = C.resolve_body(P)
    bodies = list(C.PROXY_BODIES) if bodies is None else bodies
    report = {"authored_body": src, "note": (
        "Geometric checks against simple proxies. Proxy sizes other than the authored body are "
        "estimates. Roblox's cage fitting was not run; 'cage_stretch' only estimates how far a single "
        "published shoe would have to deform to reach each body."), "bodies": {}}
    _, main = fit_body(P, src, "FIT_authored")
    report["bodies"]["authored"] = {"label": src["label"], "fit": main}
    for name in bodies:
        b = C.proxy_body(name)
        _, r = fit_body(P, b, "FIT_" + name)
        report["bodies"][name] = {"label": b["label"], "fit_rebuilt": r, "cage_stretch_from_authored": cage_stretch(src, b)}
    if out_path:
        C.save_json(out_path, report)
    return report


def main():
    args = C.script_args()
    if "--sizes" in args:
        i = args.index("--sizes")
        v = [float(a) for a in args[i + 1:i + 8]]
        body = C.body_from_sizes(v[0:3], v[3:6], v[6], label="My avatar (Studio sizes)", round_leg="--box" not in args)
        params = C.load_params(overrides={"body": body})
        path = os.path.join(C.ensure_dir(C.EXPORT_DIR), "params_my_avatar.json")
        C.save_json(path, params)
        print("wrote", path)
        rep = run_report(params, bodies=[], out_path=os.path.join(C.EXPORT_DIR, "FIT_REPORT_my_avatar.json"))
    else:
        params = C.load_params(args[0] if args and not args[0].startswith("--") else None)
        rep = run_report(params, out_path=os.path.join(C.ensure_dir(C.EXPORT_DIR), "FIT_REPORT.json"))
    for name, r in rep["bodies"].items():
        f = r.get("fit") or r.get("fit_rebuilt")
        print(f"{name:20s} pass={f['pass']} pokes={f['poke_foot']}/{f['poke_leg']} "
              f"min_clear={f['min_clearance']} p05={f['p05_clearance']} open={f['opening_min_clearance']} "
              f"tight={f['tight']}/{f['points']} stretch={r.get('cage_stretch_from_authored', {}).get('anisotropy')}")


if __name__ == "__main__":
    main()
