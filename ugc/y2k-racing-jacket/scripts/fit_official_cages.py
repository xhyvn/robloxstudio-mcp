"""
Put the racing jacket on Roblox's *official* layered-clothing template and export the
upload FBX with the official cages.

Run with Blender (4.2+ / 5.x) next to the template you downloaded from Roblox:

    blender -b -Y --factory-startup -P scripts/fit_official_cages.py -- \
        --template <Combined-Template.blend> \
        --jacket   build/Racing_Jacket.blend \
        --out      build/roblox_official \
        [--textures build/textures]

The template file is opened read-only (the result is saved under --out).
Steps:
  1. append Racing_Jacket (game mesh, R15 skin, atlas material) from the jacket .blend
  2. check that the template armature's joints match the ones the jacket was built
     on, then bind the jacket to the template armature (same R15 bone names)
  3. Racing_Jacket_InnerCage = the template's *_InnerCage, unchanged; with --inner-ease
     its hem-band vertices move out toward the inside of the jacket (the hem then sits
     like a waistband instead of flaring over bulky clothes worn under it), with
     --waist-room its waist vertices move in (more room at the waist)
  4. Racing_Jacket_OuterCage = the template's *_OuterCage, inflated region by region (arm
     cage around the sleeves and cuffs, torso / head cage around body and collar), every vertex
     moving away from its bone, until it encloses the jacket by GAP (same vertex
     count / order / UVs)
  5. export FBX + save a .blend + fit report + preview renders
"""
import argparse
import json
import os
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rj_geometry as G  # noqa: E402  (numpy only: joint positions the jacket was built on)
import rj_roblox as R  # noqa: E402  (export_fbx: Studio-scale FBX)

GAP = 0.025  # studs between the jacket's outer surface and the outer cage


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--template", required=True)
    p.add_argument("--jacket", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--renders", type=int, default=1)
    p.add_argument("--inner-ease", type=float, default=0.0,
                   help="0-1: move the hem-band inner cage this share of the way to the "
                        "inside of the jacket (a hem that does not flare over bulky clothes "
                        "worn under it); 0 keeps the template's inner cage")
    p.add_argument("--waist-room", type=float, default=0.0,
                   help="studs: move the waist inner cage in by this much (more room for the "
                        "jacket at the waist)")
    p.add_argument("--textures", default=None,
                   help="build/textures: also export one FBX per colourway with its "
                        "roblox_1024 maps embedded (Studio's importer then makes the "
                        "SurfaceAppearance itself)")
    return p.parse_args(argv)


def log(*a):
    print("[RJ-FIT]", *a, flush=True)


def append_object(blend, name):
    with bpy.data.libraries.load(blend, link=False) as (src, dst):
        if name not in src.objects:
            raise SystemExit("%s has no object %r" % (blend, name))
        dst.objects = [name]
    ob = dst.objects[0]
    bpy.context.scene.collection.objects.link(ob)
    return ob


def absolutize_images(lib_blend):
    """Appended image paths are relative to the jacket .blend; make them absolute
    so they survive saving the result somewhere else."""
    base = os.path.dirname(os.path.abspath(lib_blend))
    for img in bpy.data.images:
        fp = img.filepath
        if fp.startswith("//"):
            cand = os.path.normpath(os.path.join(base, fp[2:]))
            if os.path.exists(cand):
                img.filepath = cand


def world_verts(ob):
    mw = ob.matrix_world
    return [mw @ v.co for v in ob.data.vertices]


def neighbours(me):
    nb = [set() for _ in me.vertices]
    for e in me.edges:
        a, b = e.vertices
        nb[a].add(b)
        nb[b].add(a)
    return nb


def bone_class(name):
    """Garment / cage region of an R15 part: 'L' / 'R' arm (incl. hand), 'T' torso + head,
    'X' legs and feet (a cropped jacket never pushes those)."""
    for side, c in (("Left", "L"), ("Right", "R")):
        if name.startswith(side) and ("Arm" in name or "Hand" in name):
            return c
    if name.startswith(("UpperTorso", "LowerTorso", "Head")):
        return "T"
    return "X"


def part_locator(part_cages):
    """point -> (name of the nearest per-part cage of the template's std_cage_parts, distance)"""
    pts = []
    for ob in part_cages:
        part = ob.name[:-len("_OuterCage")]
        for v in world_verts(ob):
            pts.append((v, part))
    kd = KDTree(len(pts))
    for i, (v, _) in enumerate(pts):
        kd.insert(v, i)
    kd.balance()

    def locate(p):
        co, i, d = kd.find(p)
        return pts[i][1], d
    return locate


def cage_vertex_classes(outer, locate):
    """Region of every outer-cage vertex: the per-part cage nearest to it."""
    parts, dmax = [], 0.0
    for v in world_verts(outer):
        part, d = locate(v)
        parts.append(part)
        dmax = max(dmax, d)
    return [bone_class(p) for p in parts], parts, dmax


# Inner-cage shaping (template z, studs). Moving an inner-cage vertex OUT pulls the
# worn jacket IN there (Roblox binds the jacket to its inner cage and maps that cage
# onto what is underneath), and moving it IN gives the jacket more room. Studio tests
# on an avatar in a long oversized T-shirt: easing the whole lower body stopped the
# hem flaring but pinched the waist like a corset. So: hem band only, plus optional
# extra room at the waist.
HEM_BAND = (0.10, 0.30)  # full hem ease below the first, none above the second
WAIST_BAND = (0.22, 0.38, 0.62, 0.85)  # waist room: ramps up, full, ramps down
EASE_MARGIN = 0.03  # studs the eased inner cage stays inside the jacket
EASE_AXIS_Y = -0.06  # torso axis (template y) the ease is measured from
EASE_MAX = 0.30  # studs: never more room than this


def _ramp(z, a, b):
    return min(1.0, max(0.0, (z - a) / (b - a)))


def ease_inner(inner, jacket, locate, frac, waist_room=0.0):
    """Shape the torso inner cage (horizontally, from the torso axis):
      * hem band: move out toward the inside of the jacket, `frac` of the free room
        (minus EASE_MARGIN), so the hem sits like a bomber waistband and does not
        flare over bulky clothes worn under it
      * waist: move in by `waist_room` studs, so the jacket keeps room at the waist
    Same vertex count, order and UVs as the template's inner cage."""
    me = jacket.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    mw = jacket.matrix_world
    bvh = BVHTree.FromPolygons([mw @ v.co for v in me.vertices], [tuple(p.vertices) for p in me.polygons])
    jacket.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh_clear()
    zs = sorted((mw @ v.co).z for v in jacket.data.vertices)
    hem_z = zs[int(0.04 * len(zs))]  # skips the drawcords and zip pull hanging below the hem
    imw = inner.matrix_world
    inv = imw.inverted()
    out_n, in_n, dmax, dmin = 0, 0, 0.0, 0.0
    for v in inner.data.vertices:
        p = imw @ v.co
        part, _ = locate(p)
        if not part.startswith(("UpperTorso", "LowerTorso")):
            continue
        r = Vector((p.x, p.y - EASE_AXIS_Y, 0.0))
        if r.length < 1e-6:
            continue
        rad = r.length
        r.normalize()
        d = 0.0
        w_hem = 1.0 - _ramp(p.z, *HEM_BAND)
        if frac > 0 and w_hem > 0:
            # below the hem: measure the room at the hem (the jacket ends there)
            q = Vector((p.x, p.y, max(p.z, hem_z + 0.02)))
            hit = bvh.ray_cast(q, r, EASE_MAX + EASE_MARGIN)  # (a sleeve further out is not room)
            if hit[0] is not None:
                d += max(0.0, hit[3] - EASE_MARGIN) * frac * w_hem
        a, b, c, e = WAIST_BAND
        w_waist = min(_ramp(p.z, a, b), 1.0 - _ramp(p.z, c, e))
        if waist_room > 0 and w_waist > 0:
            d -= min(waist_room, 0.5 * rad) * w_waist
        if abs(d) <= 1e-5:
            continue
        v.co = inv @ (p + r * d)
        if d > 0:
            out_n += 1
        else:
            in_n += 1
        dmax, dmin = max(dmax, d), min(dmin, d)
    return dict(hem_ease_frac=frac, waist_room=waist_room, vertices_out=out_n, vertices_in=in_n,
                max_out=round(dmax, 4), max_in=round(-dmin, 4), hem_band_template_z=list(HEM_BAND),
                waist_band_template_z=list(WAIST_BAND), ease_margin=EASE_MARGIN)


def closest_on_segment(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / max(ab.length_squared, 1e-12)))
    return a + ab * t


MAX_PUSH = 1.0  # studs: safety cap on any outer-cage vertex's push
MIN_ALIGN = 0.5  # cos of the widest angle between a push and the cage vertex's radial
BODY_ROOM = 0.45  # share of the free distance to another body part a cage vertex may use
SPIKE = 0.15  # studs a cage vertex's push may exceed the mean push of its neighbours


def fit_outer(outer, inner, jacket, part_cages, arm):
    """Inflate the outer cage until it encloses the jacket by GAP.

    Everything is measured outward from the skeleton, never from face winding or
    nearest faces (neither is reliable on a concave full-body cage):
      * every outer-cage vertex belongs to one body part (nearest per-part cage of the
        template's std_cage_parts) and can only move along its radial direction, away
        from that part's bone segment;
      * every jacket vertex is tested by a ray from the closest point on *its* bone
        (dominant skin weight) through the vertex, against the cage faces of its own
        region (sleeves -> arm cage, body and collar -> torso / head cage). If the cage is
        nearer than the vertex + GAP, that cage face's vertices are pushed out by the
        difference;
      * pushes spread to neighbouring cage vertices with a falloff (never lowering a
        push), so the cage bulges smoothly instead of spiking;
      * a cage vertex may move at most BODY_ROOM of the way to the body (inner cage)
        along its radial: arm vertices in the armpit face the torso, and pushing them
        across it would fold the cage through the body;
      * two passes: jacket vertices the first pass cannot enclose (armpit crease of an
        oversized jacket, where torso and arm cage face each other) are left out of the
        second pass, so they cannot drag the cage into spikes; the report lists them.
    Leg / foot cage vertices never move. Vertex count, order and UVs are untouched."""
    me = outer.data
    mw = outer.matrix_world
    mwi = mw.inverted()
    nb = neighbours(me)
    n_v = len(me.vertices)
    base = [mw @ v.co for v in me.vertices]
    locate = part_locator(part_cages)
    cls, parts, class_d = cage_vertex_classes(outer, locate)
    bones = {b.name: (arm.matrix_world @ b.head_local, arm.matrix_world @ b.tail_local)
             for b in arm.data.bones}
    radial = []
    for i in range(n_v):
        h, t = bones.get(parts[i], bones["UpperTorso"])
        r = base[i] - closest_on_segment(base[i], h, t)
        radial.append(r.normalized() if r.length > 1e-6 else Vector((0, 0, 1)))
    movable = [c != "X" for c in cls]
    inner_bvh = BVHTree.FromPolygons(world_verts(inner), [tuple(p.vertices) for p in inner.data.polygons])
    cap = []
    for i in range(n_v):
        hit = inner_bvh.ray_cast(base[i] + radial[i] * 0.01, radial[i], 3 * MAX_PUSH)
        cap.append(MAX_PUSH if hit[0] is None else min(MAX_PUSH, BODY_ROOM * (hit[3] + 0.01)))
    polys = [tuple(p.vertices) for p in me.polygons]
    fsets = {c: [f for f in polys if any(cls[i] == c for i in f)] for c in "LRT"}

    jverts = world_verts(jacket)
    names = {g.index: g.name for g in jacket.vertex_groups}

    def ray_setup(g, bname):
        c = bone_class(bname)
        h, t = bones.get(bname, bones["UpperTorso"])
        return ("T" if c == "X" else c), closest_on_segment(g, h, t)

    # primary: the bone the vertex is skinned to most (keeps a sleeve hanging beside the
    # hip on the arm cage); fallback when that ray leaves its region's cage (dropped
    # shoulder skinned to the torso): the body part whose cage is nearest the vertex
    jrays = []
    for v, g in zip(jacket.data.vertices, jverts):
        grp = max(v.groups, key=lambda x: x.weight) if v.groups else None
        jrays.append((ray_setup(g, names[grp.group] if grp else "UpperTorso"),
                      ray_setup(g, locate(g)[0])))

    def deficits(pos, active=None):
        bv = {c: BVHTree.FromPolygons(pos, fsets[c]) for c in "LRT"}
        req = [0.0] * n_v
        sj = [None] * len(jverts)  # signed distance outside the cage, per jacket vertex
        missed, fallback = 0, 0
        for j, (g, rays) in enumerate(zip(jverts, jrays)):
            if active is not None and not active[j]:
                continue
            loc = None
            for k_ray, (c, a) in enumerate(rays):
                d = g - a
                L = d.length
                if L < 1e-6:
                    continue
                d /= L
                loc, n, idx, t = bv[c].ray_cast(a, d)
                if loc is not None:
                    break
            if loc is None:
                missed += 1
                continue
            fallback += k_ray
            s = L - t  # > 0: the jacket vertex is outside the cage
            sj[j] = s
            if s + GAP > 1e-4:
                for vi in fsets[c][idx]:
                    k = radial[vi].dot(d)
                    # a cage vertex only takes pushes that roughly follow its own outward
                    # direction: in the armpit crease the torso and arm cages face each
                    # other, and pushing them across would make spikes
                    if movable[vi] and k >= MIN_ALIGN:
                        req[vi] = max(req[vi], (s + GAP) / k)
        return req, sj, missed, fallback

    def solve(active):
        disp = [0.0] * n_v
        it = 0
        for it in range(1, 201):
            pos = [base[i] + radial[i] * disp[i] for i in range(n_v)]
            req = deficits(pos, active)[0]
            if max(req) < 1e-3:
                break
            disp = [min(cap[i], disp[i] + 0.7 * req[i]) for i in range(n_v)]
            for _ in range(3):  # smooth bulge: spread pushes to neighbours ...
                disp = [min(cap[i], max(disp[i], 0.8 * sum(disp[j] for j in nb[i]) / max(len(nb[i]), 1)))
                        if movable[i] else 0.0 for i in range(n_v)]
            # ... and no vertex stands out of its neighbours by more than SPIKE
            disp = [min(disp[i], sum(disp[j] for j in nb[i]) / max(len(nb[i]), 1) + SPIKE)
                    for i in range(n_v)]
        return disp, it

    def outside_by_region(sj):
        out = {"L": 0, "R": 0, "T": 0}
        for s, rays in zip(sj, jrays):
            if s is not None and s > 0:
                out[rays[0][0]] += 1
        return out

    sj0 = deficits(base)[1]
    # pass 1: everything. Jacket vertices still outside afterwards cannot be enclosed by
    # this cage topology (armpit crease of an oversized jacket); chasing them only grows
    # spikes, so pass 2 starts again without them and the report lists them.
    disp1, it1 = solve(None)
    sj1 = deficits([base[i] + radial[i] * disp1[i] for i in range(n_v)])[1]
    skipped = [s is not None and s > 0 for s in sj1]
    disp, it2 = solve([not k for k in skipped])
    pos = [base[i] + radial[i] * disp[i] for i in range(n_v)]
    for i, v in enumerate(me.vertices):
        v.co = mwi @ pos[i]
    me.update()
    _, sj, missed, fallback = deficits(pos)
    per_part = {}
    for i in range(n_v):
        per_part[parts[i]] = round(max(per_part.get(parts[i], 0.0), disp[i]), 3)
    left = [(s, j) for j, s in enumerate(sj) if s is not None and s > 0]
    left_bones, left_z = {}, [9e9, -9e9]
    for s, j in left:
        v = jacket.data.vertices[j]
        bn = names[max(v.groups, key=lambda x: x.weight).group] if v.groups else "-"
        left_bones[bn] = left_bones.get(bn, 0) + 1
        left_z = [min(left_z[0], jverts[j].z), max(left_z[1], jverts[j].z)]
    worst = max((s for s, _ in left), default=0.0)
    return dict(cage_vertices=n_v, cage_vertex_regions={c: cls.count(c) for c in "LRTX"},
                region_match_max_dist=round(class_d, 5),
                vertices_moved=sum(1 for d in disp if d > 1e-4), max_push=round(max(disp), 4),
                max_push_per_part=per_part, iterations=[it1, it2], jacket_vertices=len(jverts),
                jacket_vertices_outside_before=outside_by_region(sj0),
                jacket_vertices_outside_after=outside_by_region(sj),
                worst_outside_after=round(worst, 5),
                outside_after_by_bone=left_bones,
                outside_after_z_range=[round(z, 3) for z in left_z] if left else None,
                skipped_in_pass2=sum(skipped), jacket_rays_missed=missed,
                jacket_rays_nearest_part_fallback=fallback,
                max_push_cap=MAX_PUSH, min_align=MIN_ALIGN, body_room=BODY_ROOM, spike_limit=SPIKE,
                vertices_limited_by_body=sum(1 for i in range(n_v) if movable[i] and cap[i] < MAX_PUSH),
                vertices_at_their_limit=sum(1 for i in range(n_v) if movable[i] and disp[i] > cap[i] - 1e-4))


def main():
    a = args()
    os.makedirs(a.out, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=a.template, load_ui=False)
    sc = bpy.context.scene
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    inner_t = next(o for o in bpy.data.objects if o.type == "MESH" and o.name.endswith("_InnerCage")
                   and "std" not in o.name)
    outer_t = next(o for o in bpy.data.objects if o.type == "MESH" and o.name.endswith("_OuterCage")
                   and o.name.startswith(inner_t.name[:-len("_InnerCage")]))
    log("template:", os.path.basename(a.template), "armature", arm.name, "cages", inner_t.name, outer_t.name)

    # joints must match the ones the jacket was modelled on
    dev = 0.0
    for b in arm.data.bones:
        if b.name in G.TEMPLATE_BONES:
            h, t = G.TEMPLATE_BONES[b.name]
            dev = max(dev, (arm.matrix_world @ b.head_local - Vector(h)).length)
            if b.name not in ("Root", "HumanoidRootNode"):
                dev = max(dev, (arm.matrix_world @ b.tail_local - Vector(t)).length)
    log("max joint deviation template vs jacket build: %.5f studs" % dev)
    if dev > 0.01:
        raise SystemExit("this template's joints differ from the ones the jacket was built on")

    jacket = append_object(a.jacket, "Racing_Jacket")
    absolutize_images(a.jacket)
    mw = jacket.matrix_world.copy()
    jacket.parent = None
    jacket.matrix_world = mw
    if any(abs(mw[i][j] - (1.0 if i == j else 0.0)) > 1e-6 for i in range(4) for j in range(4)):
        jacket.data.transform(mw)
        jacket.matrix_world.identity()
    for m in list(jacket.modifiers):
        jacket.modifiers.remove(m)
    for o in list(bpy.data.objects):  # rig appended as a dependency of the old modifier
        if o.name.startswith("RJ_R15_Rig") or o.name.startswith("RJ_Turntable"):
            bpy.data.objects.remove(o)
    missing = [g.name for g in jacket.vertex_groups if g.name not in arm.data.bones]
    if missing:
        raise SystemExit("jacket vertex groups without a template bone: %s" % missing)
    jacket.parent = arm
    jacket.matrix_parent_inverse = arm.matrix_world.inverted()
    mod = jacket.modifiers.new("R15", "ARMATURE")
    mod.object = arm

    # cages: official topology, renamed to the jacket
    def copy_cage(src, name):
        ob = src.copy()
        ob.data = src.data.copy()
        ob.name = ob.data.name = name
        sc.collection.objects.link(ob)
        w = src.matrix_world.copy()
        ob.parent = None
        ob.matrix_world = w
        return ob

    inner = copy_cage(inner_t, "Racing_Jacket_InnerCage")
    outer = copy_cage(outer_t, "Racing_Jacket_OuterCage")
    parts = [o for o in bpy.data.objects if o.type == "MESH" and o.name.endswith("_OuterCage")
             and o.parent is not None and o.parent.name == "std_cage_parts"]
    if not parts:
        raise SystemExit("no per-part cages (std_cage_parts) in the template")
    rep = fit_outer(outer, inner, jacket, parts, arm)
    if a.inner_ease > 0 or a.waist_room > 0:
        rep["inner_ease"] = ease_inner(inner, jacket, part_locator(parts), a.inner_ease, a.waist_room)
    inner_unchanged = all((p.co - q.co).length < 1e-9 for p, q in zip(inner.data.vertices, inner_t.data.vertices))
    log("outer cage:", json.dumps(rep))

    # the template's own objects stay in the file as hidden reference
    refc = bpy.data.collections.new("Template_Reference (do not export)")
    sc.collection.children.link(refc)
    for o in list(sc.collection.all_objects):
        if o in (arm, jacket, inner, outer) or o.name.startswith("RJ_"):
            continue
        for c in list(o.users_collection):
            c.objects.unlink(o)
        refc.objects.link(o)
    refc.hide_render = True
    for c in list(sc.collection.children):
        if c is not refc and not c.all_objects:
            bpy.data.collections.remove(c)

    # export -----------------------------------------------------------------------
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in (arm, jacket, inner, outer):
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = arm
    fbx = os.path.join(a.out, "Racing_Jacket_Roblox_LayeredClothing_OfficialCages.fbx")
    R.export_fbx(fbx, [arm, jacket, inner, outer])
    blend = os.path.join(a.out, "Racing_Jacket_OfficialTemplate_Fitted.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend, relative_remap=True, compress=True)
    textured = export_colourways(a.textures, a.out, [arm, jacket, inner, outer]) if a.textures else {}

    # validation ---------------------------------------------------------------------
    me = jacket.data
    infl = max(sum(1 for g in v.groups if g.weight > 1e-4) for v in me.vertices)
    unweighted = sum(1 for v in me.vertices if not any(g.weight > 1e-4 for g in v.groups))
    us = sc.unit_settings
    report = {
        "template_file": os.path.basename(a.template),
        "template_scene_units": {"system": us.system, "scale_length": us.scale_length,
                                 "length_unit": us.length_unit},
        "fbx": os.path.basename(fbx), "fbx_bytes": os.path.getsize(fbx),
        "fbx_scale": "1 Blender unit = 1 stud (scene unit scale 0.01 at export)",
        "fbx_textured": textured,
        "blend": os.path.basename(blend),
        "joint_deviation_studs": round(dev, 6),
        "jacket": {"vertices": len(me.vertices), "triangles": sum(len(p.vertices) - 2 for p in me.polygons),
                   "max_bone_influences": infl, "unweighted_vertices": unweighted,
                   "materials": [m.name for m in me.materials]},
        "inner_cage": {"name": inner.name, "vertices": len(inner.data.vertices),
                       "polygons": len(inner.data.polygons), "uv_layers": len(inner.data.uv_layers),
                       "identical_to_template": inner_unchanged},
        "outer_cage": dict(name=outer.name, vertices=len(outer.data.vertices),
                           polygons=len(outer.data.polygons), uv_layers=len(outer.data.uv_layers), **rep),
        "cage_topology_match": len(inner.data.vertices) == len(outer.data.vertices)
        and [tuple(p.vertices) for p in inner.data.polygons] == [tuple(p.vertices) for p in outer.data.polygons],
    }

    # re-import the FBX in an empty scene and count what came back
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=fbx)
    back = {}
    for o in bpy.data.objects:
        if o.type == "MESH":
            back[o.name] = {"vertices": len(o.data.vertices), "polygons": len(o.data.polygons),
                            "vertex_groups": len(o.vertex_groups), "uv_layers": len(o.data.uv_layers)}
        elif o.type == "ARMATURE":
            back[o.name] = {"bones": len(o.data.bones)}
    report["fbx_reimport"] = back
    with open(os.path.join(a.out, "fit_report.json"), "w") as f:
        json.dump(report, f, indent=2)
    log("report:", json.dumps(report))

    if a.renders:
        render_previews(blend, a.out)


def export_colourways(tex_root, out, objects):
    """One FBX per colourway, its four Roblox maps embedded and wired into a
    Principled BSDF (base colour, roughness, metallic, normal map)."""
    jacket = objects[1]
    mat = jacket.data.materials[0]
    done = {}
    for colour in sorted(os.listdir(tex_root)):
        d = os.path.join(tex_root, colour, "roblox_1024")
        if not os.path.isfile(os.path.join(d, "Racing_Jacket_ColorMap.png")):
            continue
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs[0])

        def tex(name, srgb):
            n = nt.nodes.new("ShaderNodeTexImage")
            n.image = bpy.data.images.load(os.path.join(d, name), check_existing=False)
            n.image.colorspace_settings.name = "sRGB" if srgb else "Non-Color"
            return n.outputs["Color"]

        nt.links.new(tex("Racing_Jacket_ColorMap.png", True), bsdf.inputs["Base Color"])
        nt.links.new(tex("Racing_Jacket_RoughnessMap.png", False), bsdf.inputs["Roughness"])
        nt.links.new(tex("Racing_Jacket_MetalnessMap.png", False), bsdf.inputs["Metallic"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(tex("Racing_Jacket_NormalMap.png", False), nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
        mat.name = "Racing_Jacket_" + colour
        os.makedirs(os.path.join(out, colour), exist_ok=True)
        path = os.path.join(out, colour, "Racing_Jacket_%s.fbx" % colour)
        R.export_fbx(path, objects, embed_textures=True)
        done[colour] = os.path.relpath(path, out)
        log("textured FBX:", path)
    return done


def render_previews(blend, out):
    """Jacket on the template body (its InnerCage) + the fitted outer cage as wire."""
    bpy.ops.wm.open_mainfile(filepath=blend, load_ui=False)
    sc = bpy.context.scene
    inner = bpy.data.objects["Racing_Jacket_InnerCage"]
    outer = bpy.data.objects["Racing_Jacket_OuterCage"]
    body = inner.copy()
    body.data = inner.data.copy()
    body.name = "preview_body"
    sc.collection.objects.link(body)
    skin = bpy.data.materials.new("preview_skin")
    skin.use_nodes = True
    bs = skin.node_tree.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = (0.55, 0.52, 0.5, 1)
    bs.inputs["Roughness"].default_value = 0.6
    body.data.materials.clear()
    body.data.materials.append(skin)
    sub = body.modifiers.new("smooth", "SUBSURF")
    sub.levels = sub.render_levels = 2
    wire = outer.copy()
    wire.data = outer.data.copy()
    wire.name = "preview_outer_wire"
    sc.collection.objects.link(wire)
    wm = wire.modifiers.new("wire", "WIREFRAME")
    wm.thickness = 0.006
    em = bpy.data.materials.new("preview_wire")
    em.use_nodes = True
    nt = em.node_tree
    nt.nodes.clear()
    o_ = nt.nodes.new("ShaderNodeOutputMaterial")
    e_ = nt.nodes.new("ShaderNodeEmission")
    e_.inputs["Color"].default_value = (0.2, 0.85, 1.0, 1)
    e_.inputs["Strength"].default_value = 2.0
    nt.links.new(e_.outputs[0], o_.inputs[0])
    wire.data.materials.clear()
    wire.data.materials.append(em)
    for o in (inner, outer):
        o.hide_render = True
    w = bpy.data.worlds.new("preview_world")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.05, 0.05, 0.06, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 1.0
    sc.world = w
    for name, loc, energy in (("key", (-4, -6, 5), 3.0), ("rim", (4, 5, 4), 2.0), ("fill", (6, -3, 1), 1.0)):
        ld = bpy.data.lights.new(name, "SUN")
        ld.energy = energy
        lo = bpy.data.objects.new(name, ld)
        lo.rotation_euler = (Vector((0, 0, 0)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        sc.collection.objects.link(lo)
    cd = bpy.data.cameras.new("preview_cam")
    cd.lens = 70
    cam = bpy.data.objects.new("preview_cam", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 24
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 900, 1100
    sc.view_settings.view_transform = "AgX"

    def shot(name, loc, tgt, wire_on):
        wire.hide_render = not wire_on
        cam.location = loc
        cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(out, name + ".png")
        bpy.ops.render.render(write_still=True)

    shot("fit_on_template_front", (-3.2, -9.0, 1.6), (0, 0, 1.0), False)
    shot("fit_on_template_back", (3.2, 9.0, 1.6), (0, 0, 1.0), False)
    shot("outer_cage_wire_front", (0, -9.5, 1.3), (0, 0, 1.0), True)
    shot("outer_cage_wire_side", (9.5, 0, 1.3), (0, 0, 1.0), True)
    shot("fit_full_body", (-2.0, -15.0, 0.2), (0, 0, -0.25), False)


if __name__ == "__main__":
    main()
