"""
Sample the body shape of a Roblox clothing-cage template with rays, so the SC
jacket can be proportioned around the official mannequin. Only a compact
summary of fitted numbers is written (superellipse per torso slice, mean arm
radii, head extents, shoulder line); the template mesh itself is not copied.

    blender -b -Y Combined-Template.blend -P scripts/measure_profile.py -- summary.json [CageName]

Frame: template world space, Z up, avatar faces -Y, wearer's left = +X.
Read-only: never saves the template.
"""
import json
import math
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
out = argv[0]
cage_name = argv[1] if len(argv) > 1 else None

cage = bpy.data.objects.get(cage_name) if cage_name else None
if cage is None:
    cage = next(o for o in bpy.data.objects if o.type == "MESH" and o.name.endswith("_InnerCage"))
mw = cage.matrix_world
verts = [mw @ v.co for v in cage.data.vertices]
polys = [tuple(p.vertices) for p in cage.data.polygons]
bvh = BVHTree.FromPolygons(verts, polys)  # world space

arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
bones = {b.name: (np.array(arm.matrix_world @ b.head_local), np.array(arm.matrix_world @ b.tail_local))
         for b in arm.data.bones}


def cast(o, d, far=4.0):
    d = Vector(d).normalized()
    hit = bvh.ray_cast(Vector(o), d, far)
    return None if hit[0] is None else (np.array(hit[0]), hit[3])


def r3(a):
    return [round(float(x), 4) for x in a]


summary = {"cage": cage.name, "cage_verts": len(verts),
           "bones": {k: {"head": r3(h), "tail": r3(t)} for k, (h, t) in bones.items()}}

# ---- torso slices: superellipse envelope (a, b, yc, n) per height ----------------------
y_axis = float(bones["UpperTorso"][0][1])
N = 72
ang = np.linspace(0, 2 * np.pi, N, endpoint=False)  # 0 = front (-Y), +90deg = +X
z0 = float(bones["LowerTorso"][0][2]) - 0.30
z1 = float(bones["Head"][0][2]) + 0.06
torso = []
for z in np.linspace(z0, z1, 31):
    pts = []
    for a in ang:
        h = cast((0.0, y_axis, z), (math.sin(a), -math.cos(a), 0.0), 3.0)
        if h is not None:
            pts.append(h[0][:2])
    pts = np.array(pts)
    if len(pts) < N * 0.8:
        continue
    xs, ys = pts[:, 0], pts[:, 1]
    a_ = float(np.max(np.abs(xs)))
    yf, yb = float(ys.min()), float(ys.max())
    yc, b_ = (yf + yb) / 2, (yb - yf) / 2
    # smallest exponent whose superellipse encloses every hit
    n_enc = 6.0
    for n in np.arange(1.6, 6.01, 0.05):
        F = (np.abs(xs) / a_) ** n + (np.abs(ys - yc) / b_) ** n
        if F.max() <= 1.0005:
            n_enc = float(n)
            break
    r30 = []
    for a in np.radians(np.arange(0, 360, 30)):
        h = cast((0.0, y_axis, z), (math.sin(a), -math.cos(a), 0.0), 3.0)
        r30.append(round(float(np.linalg.norm(h[0][:2] - np.array([0.0, y_axis]))), 3) if h is not None else None)
    torso.append({"z": round(float(z), 3), "a": round(a_, 3), "yf": round(yf, 3), "yb": round(yb, 3),
                  "n": round(n_enc, 2), "r30": r30})
summary["torso"] = torso
summary["torso_axis_y"] = round(y_axis, 4)

# ---- shoulder / top line: highest surface below z=3.2 at (x, y_axis + dy) --------------
top = []
for x in np.arange(0.0, 1.66, 0.05):
    row = {"x": round(float(x), 2)}
    for tag, dy in (("c", 0.0), ("f", -0.12), ("b", 0.12)):
        h = cast((x, y_axis + dy, 3.2), (0, 0, -1), 7.0)
        row[tag] = round(float(h[0][2]), 3) if h is not None else None
    top.append(row)
summary["top_line"] = top

# ---- head: centre and extents -------------------------------------------------------
hb_h, hb_t = bones["Head"]
hc = hb_h + 0.30 * (hb_t - hb_h)
head = {"centre_guess": r3(hc)}
for tag, d in (("+x", (1, 0, 0)), ("-x", (-1, 0, 0)), ("front", (0, -1, 0)), ("back", (0, 1, 0)),
               ("top", (0, 0, 1)), ("front_up30", (0, -math.cos(0.52), math.sin(0.52))),
               ("back_up30", (0, math.cos(0.52), math.sin(0.52))), ("x_up30", (math.cos(0.52), 0, math.sin(0.52)))):
    h = cast(tuple(hc), d, 2.0)
    head[tag] = r3(h[0]) if h is not None else None
hs = []
for z in np.arange(1.50, 2.55, 0.08):
    row = {"z": round(float(z), 3)}
    for tag, d in (("x", (1, 0, 0)), ("yf", (0, -1, 0)), ("yb", (0, 1, 0))):
        h = cast((0.0, float(hc[1]), float(z)), d, 2.0)
        row[tag] = round(float(h[0][0] if tag == "x" else h[0][1]), 3) if h is not None else None
    hs.append(row)
head["slices"] = hs
summary["head"] = head

# ---- arms: mean / min / max radius of rings around each bone --------------------------
arms = {}
for seg in ("LeftUpperArm", "LeftLowerArm", "LeftHand"):
    a0, a1 = bones[seg]
    axis = a1 - a0
    t_dir = axis / np.linalg.norm(axis)
    ref = np.array([0, 1.0, 0]) if abs(t_dir[1]) < 0.9 else np.array([1.0, 0, 0])
    e1 = np.cross(t_dir, ref)
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(t_dir, e1)
    rings = []
    for t in np.linspace(0.0, 1.0, 6):
        c = a0 + axis * t
        rr = []
        for a in np.linspace(0, 2 * np.pi, 24, endpoint=False):
            d = e1 * math.cos(a) + e2 * math.sin(a)
            h = cast(tuple(c), tuple(d), 1.0)
            if h is not None:
                rr.append(float(np.linalg.norm(h[0] - c)))
        rr = np.array(rr) if rr else np.array([np.nan])
        rings.append({"t": round(float(t), 2), "mean": round(float(rr.mean()), 3),
                      "min": round(float(rr.min()), 3), "max": round(float(rr.max()), 3), "hits": int(len(rr))})
    arms[seg] = {"len": round(float(np.linalg.norm(axis)), 4), "dir": r3(t_dir), "rings": rings}
summary["arms"] = arms

# ---- legs (for the fitting preview mannequin only) -----------------------------------
legs = {}
for seg in ("LeftUpperLeg", "LeftLowerLeg"):
    a0, a1 = bones[seg]
    axis = a1 - a0
    rings = []
    for t in np.linspace(0.0, 1.0, 5):
        c = a0 + axis * t
        rr = []
        for a in np.linspace(0, 2 * np.pi, 16, endpoint=False):
            d = np.array([math.cos(a), math.sin(a), 0.0])
            h = cast(tuple(c), tuple(d), 1.0)
            if h is not None:
                rr.append(float(np.linalg.norm((h[0] - c)[:2])))
        rings.append({"t": round(float(t), 2), "mean": round(float(np.mean(rr)), 3) if rr else None})
    legs[seg] = rings
summary["legs"] = legs

V = np.array([tuple(v) for v in verts])
summary["cage_bbox"] = [r3(V.min(0)), r3(V.max(0))]

with open(out, "w") as f:
    json.dump(summary, f, separators=(",", ":"))
print("SC_PROFILE_DONE", cage.name, len(torso), "torso slices ->", out)
