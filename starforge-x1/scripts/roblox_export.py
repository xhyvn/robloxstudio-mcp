"""roblox_export.py - FBX export of the STARFORGE X1 shoe meshes for Roblox Studio.

Export settings follow Roblox's Blender guidance (creator-docs: art/blender.md,
art/modeling/export-requirements.md):
  * Apply Scalings = FBX Unit Scale, every other scale left at 1.0 (1 BU = 1 stud)
  * Forward = Z Forward, Up = Y Up (Blender's front, -Y, becomes Roblox's front, -Z)
  * Path Mode = Copy + Embed Textures
  * Add Leaf Bones off, Bake Animation off

The files carry plain meshes, one per shoe, with no armature or cages. In
Studio, Avatar Setup turns each imported Model into a layered Accessory and
generates the rig weights, inner/outer cages and attachments (see
ROBLOX_IMPORT_GUIDE.md). The meshes are written in shoe space: the origin is
the bottom centre of the foot the shoe was built around.

Run on a built file:  python roblox_export.py export/STARFORGE_X1.blend
"""
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sf_common as C  # noqa: E402

FBX_SETTINGS = dict(
    use_selection=True,
    object_types={"MESH"},
    apply_unit_scale=True,
    apply_scale_options="FBX_SCALE_UNITS",
    global_scale=1.0,
    axis_forward="Z",
    axis_up="Y",
    bake_space_transform=False,
    use_mesh_modifiers=True,
    mesh_smooth_type="FACE",
    use_tspace=True,
    add_leaf_bones=False,
    bake_anim=False,
    path_mode="COPY",
    embed_textures=True,
)


def blender_to_roblox(v):
    """Blender (x, y, z) -> Roblox (x, y, z) under Forward=Z / Up=Y export."""
    return Vector((-v[0], v[2], v[1]))


def export_fbx(ob, path):
    for o in bpy.context.view_layer.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob
    saved = ob.matrix_world.copy()
    ob.matrix_world.identity()  # export in shoe space
    bpy.ops.export_scene.fbx(filepath=path, **FBX_SETTINGS)
    ob.matrix_world = saved
    return path


def verify_fbx(path, ref):
    """Re-import the FBX into a temporary collection and compare with the source mesh."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path, axis_forward="Z", axis_up="Y", global_scale=1.0)
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == "MESH"]
    res = {"file": os.path.basename(path), "bytes": os.path.getsize(path), "objects": [o.name for o in new]}
    if len(meshes) == 1:
        imp = meshes[0]
        mw = imp.matrix_world
        pts = [mw @ v.co for v in imp.data.vertices]
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        rpts = [v.co for v in ref.data.vertices]
        rlo = Vector((min(p.x for p in rpts), min(p.y for p in rpts), min(p.z for p in rpts)))
        rhi = Vector((max(p.x for p in rpts), max(p.y for p in rpts), max(p.z for p in rpts)))
        res.update({
            "mesh_name": imp.data.name,
            "triangles": C.tri_count(imp.data), "source_triangles": C.tri_count(ref.data),
            "uv_layers": len(imp.data.uv_layers),
            "bbox_error": round(max((lo - rlo).length, (hi - rhi).length), 6),
            "materials": [m.name for m in imp.data.materials if m],
            "embedded_images": sorted({n.image.name for m in imp.data.materials if m and m.node_tree
                                       for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image}),
        })
        res["round_trip_ok"] = res["bbox_error"] < 1e-3 and res["triangles"] == res["source_triangles"]
    else:
        res["round_trip_ok"] = False
    for o in new:
        me = o.data if o.type == "MESH" else None
        bpy.data.objects.remove(o, do_unlink=True)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)
    return res


def placement(ob):
    """Where the imported MeshPart's centre sits relative to the foot-bottom centre (Roblox axes)."""
    pts = [v.co for v in ob.data.vertices]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    c = blender_to_roblox((lo + hi) * 0.5)
    size = hi - lo
    return {"center_offset": [round(x, 4) for x in c],
            "size_roblox": [round(size.x, 4), round(size.z, 4), round(size.y, 4)]}


def export_all(objects, out_dir):
    """objects: {"STARFORGE_LEFT": ob, ...} -> exported + verified."""
    report = {}
    for stem, ob in objects.items():
        path = export_fbx(ob, os.path.join(out_dir, stem + ".fbx"))
        report[stem] = {"verify": verify_fbx(path, ob), "placement": placement(ob)}
    return report


def main():
    args = C.script_args()
    path = args[0] if args else os.path.join(C.EXPORT_DIR, "STARFORGE_X1.blend")
    bpy.ops.wm.open_mainfile(filepath=path)
    objs = {"STARFORGE_LEFT": bpy.data.objects["LeftShoe"], "STARFORGE_RIGHT": bpy.data.objects["RightShoe"]}
    for k in ("LeftShoe_NoChain", "RightShoe_NoChain"):
        if k in bpy.data.objects:
            objs["STARFORGE_%s_NOCHAIN" % ("LEFT" if k.startswith("Left") else "RIGHT")] = bpy.data.objects[k]
    rep = export_all(objs, C.EXPORT_DIR)
    C.save_json(os.path.join(C.EXPORT_DIR, "EXPORT_REPORT.json"), rep)
    for k, v in rep.items():
        print(k, v["verify"].get("round_trip_ok"), v["verify"].get("triangles"), v["placement"])


if __name__ == "__main__":
    main()
