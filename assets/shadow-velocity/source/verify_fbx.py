"""Re-import the exported FBX into an empty scene and check it against the
Roblox layered-clothing constraints this asset targets."""
import os
import sys
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
FBX = os.path.join(os.path.dirname(HERE), "export", "ShadowVelocityShirt.fbx")

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=FBX)
ok = True


def check(cond, msg):
    global ok
    print(("  PASS  " if cond else "  FAIL  ") + msg)
    ok &= bool(cond)


meshes = [o for o in bpy.data.objects if o.type == 'MESH']
arms = [o for o in bpy.data.objects if o.type == 'ARMATURE']
print(f"objects: {[o.name for o in bpy.data.objects]}")
check(len(meshes) == 1, f"single mesh object ({len(meshes)})")
check(len(arms) == 1, f"one armature ({len(arms)})")
me = meshes[0].data
tris = sum(len(p.vertices) - 2 for p in me.polygons)
check(tris <= 4000, f"triangles {tris} <= 4000")
check(len(me.materials) == 1, f"single material ({len(me.materials)})")
check(len(me.uv_layers) >= 1, f"uv layers: {[u.name for u in me.uv_layers]}")
uv = [c for d in me.uv_layers[0].data for c in d.uv]
check(min(uv) >= 0.0 and max(uv) <= 1.0, f"UVs inside 0..1 (min {min(uv):.4f}, max {max(uv):.4f})")
bones = [b.name for b in arms[0].data.bones]
need = ["HumanoidRootNode", "LowerTorso", "UpperTorso", "Head", "LeftUpperArm", "LeftLowerArm", "LeftHand",
        "RightUpperArm", "RightLowerArm", "RightHand", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot",
        "RightUpperLeg", "RightLowerLeg", "RightFoot"]
check(all(n in bones for n in need), f"R15 bone names present ({len(bones)} bones)")
groups = {g.index: g.name for g in meshes[0].vertex_groups}
maxinf = max(sum(1 for g in v.groups if g.weight > 1e-4) for v in me.vertices)
check(maxinf <= 4, f"max influences per vertex = {maxinf}")
unweighted = sum(1 for v in me.vertices if sum(g.weight for g in v.groups) < 0.99)
check(unweighted == 0, f"all vertices fully weighted (under-weighted: {unweighted})")
check(any(m.type == 'ARMATURE' for m in meshes[0].modifiers), "mesh skinned to armature")
imgs = [i for i in bpy.data.images if i.size[0] > 0]
print(f"  info  images: {[(i.name, tuple(i.size)) for i in imgs]}")
check(any(i.size[0] == 1024 for i in imgs), "embedded 1024 texture maps load")
dims = meshes[0].dimensions
print(f"  info  imported dimensions (Blender units): {tuple(round(d, 3) for d in dims)}")
print("RESULT:", "ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED")
sys.exit(0 if ok else 1)
