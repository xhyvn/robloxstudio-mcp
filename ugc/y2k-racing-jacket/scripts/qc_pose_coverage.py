"""Pose QC: how much of the avatar's arm / shoulder shows through the jacket.

blender -b -P scripts/qc_pose_coverage.py -- build/Racing_Jacket.blend OUT_PREFIX [render] [pose,pose,...]

The mannequin (template proportions) is posed rigidly per R15 part, like a Roblox
R15 body. The jacket deforms with its own skin. A mannequin vertex counts as
EXPOSED when a ray from it along its (posed) outward normal does not hit the jacket
within 0.5 studs; only vertices that are covered in the rest pose are counted.
Torso vertices below the cropped hem show in some poses by design.

Poses: rest, arms_up, arms_forward, arms_fwd_up, arms_back, arms_side_T, arms_down,
arms_across, arms_side_up45. With "render", front and back images per pose
(jacket dark red, mannequin skin orange) are written next to OUT_PREFIX.
"""
import bpy, sys, os, math, json
import numpy as np
from mathutils import Vector, Matrix, Quaternion
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rj_geometry as G

argv = sys.argv[sys.argv.index("--") + 1:]
blend, out = argv[0], argv[1]
do_render = len(argv) > 2 and argv[2] == "render"
bpy.ops.wm.open_mainfile(filepath=blend)
jk = bpy.data.objects["Racing_Jacket"]
rig = bpy.data.objects["RJ_R15_Rig"]
man = bpy.data.objects["Mannequin_RobloxTemplateProportions"]
sc = bpy.context.scene

BONES = [b.name for b in rig.data.bones if b.name not in ("Root", "HumanoidRootNode")]


def seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
    return (p - (a + ab * t)).length


# rigid assignment of mannequin vertices (armature space)
inv_rig = rig.matrix_world.inverted()
M2A = inv_rig @ man.matrix_world
mv = [M2A @ v.co for v in man.data.vertices]
mn = [(M2A.to_3x3() @ v.normal).normalized() for v in man.data.vertices]
assign = []
def t_along(p, n):
    b = rig.data.bones[n]
    ab = b.tail_local - b.head_local
    return (p - b.head_local).dot(ab) / ab.length_squared

for p in mv:
    best = min(BONES, key=lambda n: seg_dist(p, rig.data.bones[n].head_local, rig.data.bones[n].tail_local))
    # R15: the upper arm is its own rigid part that starts at the shoulder joint;
    # the torso side wall / armpit stays on the torso
    if best.endswith("UpperArm"):
        d = G.to_design(np.array(p[:]))
        a, b, n, yc = G.torso_profile(d[2])
        inside = (abs(d[0]) / a) ** n + (abs(d[1] - yc) / b) ** n < 1.0
        if t_along(p, best) < 0.0 or inside:
            best = "UpperTorso"
    assign.append(best)
if do_render:
    # R15 parts are separate meshes: drop the faces that join two parts (they only
    # stretch into fins when the parts turn)
    import bmesh
    bm = bmesh.new(); bm.from_mesh(man.data)
    bm.verts.ensure_lookup_table()
    kill = [f for f in bm.faces if len({assign[v.index] for v in f.verts}) > 1]
    bmesh.ops.delete(bm, geom=kill, context="FACES_ONLY")
    bm.to_mesh(man.data); bm.free(); man.data.update()
ARMISH = {"LeftUpperArm", "RightUpperArm", "LeftLowerArm", "RightLowerArm"}


def set_pose(spec):
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
    bpy.context.view_layer.update()
    for bname, target, elbow in spec:
        pb = rig.pose.bones[bname]
        b = pb.bone
        d0 = (b.tail_local - b.head_local).normalized()
        R = d0.rotation_difference(Vector(target).normalized())
        # local rotation = rest^-1 * R * rest
        rest = b.matrix_local.to_quaternion()
        pb.rotation_quaternion = rest.inverted() @ R @ rest
        if elbow:
            lb = rig.pose.bones[bname.replace("Upper", "Lower")]
            ax = Vector((0, 0, 1)).cross(Vector(target)).normalized()
            Rl = Quaternion(ax if ax.length > 0 else Vector((1, 0, 0)), math.radians(elbow))
            lrest = lb.bone.matrix_local.to_quaternion()
            # relative to parent: apply in world then convert
            lb.rotation_quaternion = lrest.inverted() @ Rl @ lrest
    bpy.context.view_layer.update()


def posed_mannequin():
    P, N = [], []
    for p, n, bn in zip(mv, mn, assign):
        pb = rig.pose.bones[bn]
        T = pb.matrix @ pb.bone.matrix_local.inverted()
        P.append(T @ p)
        N.append((T.to_3x3() @ n).normalized())
    return P, N


def jacket_bvh():
    dg = bpy.context.evaluated_depsgraph_get()
    ev = jk.evaluated_get(dg)
    me = ev.to_mesh()
    J2A = inv_rig @ jk.matrix_world
    verts = [J2A @ v.co for v in me.vertices]
    polys = [tuple(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    return BVHTree.FromPolygons(verts, polys, all_triangles=False), verts


def covered(P, N, bvh, mask):
    res = np.zeros(len(P), bool)
    for i in np.nonzero(mask)[0]:
        hit = bvh.ray_cast(P[i] + N[i] * 0.002, N[i], 0.5)
        res[i] = hit[0] is not None
    return res


L, R = "LeftUpperArm", "RightUpperArm"
def both(vec, elbow=0):
    x, y, z = vec
    return [(L, (x, y, z), elbow), (R, (-x, y, z), elbow)]

POSES = {
    "rest": [],
    "arms_up": both((0.25, 0.0, 1.0)),
    "arms_forward": both((0.15, -1.0, 0.0), 20),
    "arms_fwd_up": both((0.3, -1.0, 0.9)),
    "arms_back": both((0.3, 0.8, -0.55)),
    "arms_side_T": both((1.0, 0.0, 0.0)),
    "arms_down": both((0.12, 0.0, -1.0)),
    "arms_across": both((-0.55, -0.85, -0.1), 30),
    "arms_side_up45": both((1.0, 0.2, 0.9)),
}

if do_render:
    for o in sc.objects:
        if o.type in ("MESH", "CURVE"):
            o.hide_render = o not in (jk, man)
    def flat(name, col):
        m = bpy.data.materials.new(name); m.use_nodes = True
        bs = m.node_tree.nodes["Principled BSDF"]; bs.inputs["Base Color"].default_value = col
        bs.inputs["Roughness"].default_value = 0.7
        return m
    for c in bpy.data.collections:
        if jk.name in c.all_objects or man.name in c.all_objects:
            c.hide_render = False
    def unhide(lc):
        for c in lc.children:
            if jk.name in c.collection.all_objects or man.name in c.collection.all_objects:
                c.exclude = False; unhide(c)
    unhide(bpy.context.view_layer.layer_collection)
    jk.hide_render = False; man.hide_render = False
    sk, cl = flat("skin", (0.9, 0.45, 0.2, 1)), flat("cloth", (0.30, 0.03, 0.06, 1))
    for o, m in ((man, sk), (jk, cl)):
        if not o.material_slots:
            o.data.materials.append(m)
        for sl in o.material_slots:
            sl.link = "OBJECT"; sl.material = m
    w = sc.world or bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.6, 0.65, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 1.0
    sc.render.resolution_percentage = 35
    sc.cycles.samples = 12
    sc.render.resolution_x, sc.render.resolution_y = 1400, 1400
set_pose([])
P0, N0 = posed_mannequin()
bvh0, J0 = jacket_bvh()
region = np.array([a in ARMISH or a == "UpperTorso" for a in assign])
cov0 = covered(P0, N0, bvh0, region)
upper = np.array([a in ("LeftUpperArm", "RightUpperArm") for a in assign]) & cov0
# torso vertices whose normal faces the body axis are inside the shoulder socket of
# the mannequin mesh (never seen): left out
outward = np.array([Vector((p.x, p.y, 0)).dot(Vector((n.x, n.y, 0))) > 0 for p, n in zip(P0, N0)])
shoulder = np.array([a == "UpperTorso" for a in assign]) & cov0 & outward
report = {"rest_covered_upperarm": int(upper.sum()), "rest_covered_torso": int(shoulder.sum()), "poses": {}}
ONLY = argv[3].split(",") if len(argv) > 3 else None
for name, spec in POSES.items():
    if ONLY and name not in ONLY and name != "rest":
        continue
    set_pose(spec)
    P, N = posed_mannequin()
    bvh, J = jacket_bvh()
    cov = covered(P, N, bvh, upper | shoulder)
    exp_u = upper & ~cov
    exp_t = shoulder & ~cov
    report["poses"][name] = {"exposed_upperarm": int(exp_u.sum()), "exposed_torso": int(exp_t.sum()),
                             "exposed_upperarm_pct": round(100 * exp_u.sum() / max(upper.sum(), 1), 1)}
    if do_render:
        man.data.vertices.foreach_set("co", np.array([(M2A.inverted() @ p)[:] for p in P]).ravel())
        man.data.update()
        for vw, (az, el) in {"front": (0, 5), "back": (180, 5)}.items():
            cam = sc.camera
            tgt = rig.matrix_world @ Vector((0, 0, 1.0))
            dirv = Vector((math.sin(math.radians(az)) * -1, -math.cos(math.radians(az)), 0.15))
            cam.location = tgt + dirv.normalized() * 7.5
            cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
            sc.render.filepath = f"{out}_{name}_{vw}.png"
            bpy.ops.render.render(write_still=True)
        man.data.vertices.foreach_set("co", np.array([(M2A.inverted() @ p)[:] for p in mv]).ravel())
        man.data.update()
print("QCPOSE " + json.dumps(report))
json.dump(report, open(out + "_qc.json", "w"), indent=1)
