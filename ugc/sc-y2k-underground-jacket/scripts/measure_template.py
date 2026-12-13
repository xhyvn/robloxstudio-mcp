"""
Measure a Roblox avatar / clothing-cage template (.blend or .fbx) so the SC
jacket can be rebuilt in the template's frame (scale, joint positions, pose).

    blender -b -Y <template.blend> -P scripts/measure_template.py -- out.json
    blender -b -Y --python scripts/measure_template.py -- out.json --fbx <template.fbx>

Writes a JSON report: unit settings, every object (type, parent, vertex count,
world-space bounding box) and every armature bone (world-space head/tail).
Read-only: never saves the template.
"""
import json
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
out = argv[0] if argv else None
if "--fbx" in argv:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=argv[argv.index("--fbx") + 1])


def bbox(o):
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return [[round(min(p[i] for p in pts), 4) for i in range(3)],
            [round(max(p[i] for p in pts), 4) for i in range(3)]]


sc = bpy.context.scene
report = {
    "file": bpy.data.filepath,
    "blender": bpy.app.version_string,
    "unit_system": sc.unit_settings.system,
    "unit_scale_length": sc.unit_settings.scale_length,
    "objects": [],
    "bones": {},
}
for o in sorted(bpy.data.objects, key=lambda o: o.name):
    row = {"name": o.name, "type": o.type, "parent": o.parent.name if o.parent else None,
           "parent_bone": o.parent_bone or None}
    if o.type == "MESH":
        row.update(verts=len(o.data.vertices), polys=len(o.data.polygons), bbox=bbox(o),
                   vgroups=len(o.vertex_groups), uv_layers=len(o.data.uv_layers),
                   materials=[m.name for m in o.data.materials if m])
    else:
        row["location"] = [round(v, 4) for v in o.matrix_world.translation]
    report["objects"].append(row)
    if o.type == "ARMATURE":
        for b in o.data.bones:
            report["bones"][b.name] = {
                "head": [round(v, 4) for v in o.matrix_world @ b.head_local],
                "tail": [round(v, 4) for v in o.matrix_world @ b.tail_local],
                "parent": b.parent.name if b.parent else None,
                "armature": o.name,
            }
text = json.dumps(report, indent=1)
if out:
    with open(out, "w") as f:
        f.write(text)
print("SC_MEASURE_DONE", len(report["objects"]), "objects", len(report["bones"]), "bones", out)
