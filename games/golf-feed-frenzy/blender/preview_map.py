"""
Render a preview of the generated Roblox map in Blender.

1. Export the parts headlessly:   lune run tests/export_map.luau map.json
2. Render:                        python blender/preview_map.py map.json out_dir
   (or: blender -b -P blender/preview_map.py -- map.json out_dir)

Roblox space (Y up, -Z forward) is converted to Blender space (Z up).
"""

import json
import math
import os
import sys

import bpy  # must come before bmesh/mathutils when using the bpy module
import bmesh
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
src, out_dir = argv[0], argv[1]
os.makedirs(out_dir, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
parts = json.load(open(src))

# Roblox (x, y, z) -> Blender (x, -z, y)
C = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))


def to_bl(v):
    return Vector((v[0], -v[2], v[1]))


materials = {}


def mat_for(color, neon):
    key = (round(color[0], 2), round(color[1], 2), round(color[2], 2), neon)
    if key in materials:
        return materials[key]
    m = bpy.data.materials.new(f"m{len(materials)}")
    try:
        m.use_nodes = True
    except (AttributeError, TypeError):
        pass
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    lin = tuple(((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92 for c in key[:3]) + (1,)
    bsdf.inputs["Base Color"].default_value = lin
    bsdf.inputs["Roughness"].default_value = 0.55
    if neon:
        bsdf.inputs["Emission Color"].default_value = lin
        bsdf.inputs["Emission Strength"].default_value = 3
    materials[key] = (m, len(materials))
    return materials[key]


bm = bmesh.new()
mat_list = []
for p in parts:
    rx, ry, rz = p["r"]
    rot = Matrix.Rotation(rx, 4, "X") @ Matrix.Rotation(ry, 4, "Y") @ Matrix.Rotation(rz, 4, "Z")
    sx, sy, sz = p["s"]
    scale = Matrix.Diagonal((sx, sy, sz, 1))
    M = C @ Matrix.Translation(p["p"]) @ rot @ scale
    shape = p["shape"]
    if shape == "Ball":
        geom = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.5, matrix=M)
    elif shape == "Cylinder":
        geom = bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=0.5, radius2=0.5, depth=1,
                                     matrix=M @ Matrix.Rotation(math.pi / 2, 4, "Y"))
    else:
        geom = bmesh.ops.create_cube(bm, size=1, matrix=M)
    m, idx = mat_for(p["c"], p["neon"])
    if idx >= len(mat_list):
        mat_list.append(m)
    faces = {f for v in geom["verts"] for f in v.link_faces}
    for f in faces:
        f.material_index = idx

mesh = bpy.data.meshes.new("Map")
bm.to_mesh(mesh)
bm.free()
for m in sorted(materials.values(), key=lambda x: x[1]):
    mesh.materials.append(m[0])
obj = bpy.data.objects.new("Map", mesh)
bpy.context.collection.objects.link(obj)

scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 12
scene.cycles.use_denoising = True
scene.render.resolution_x = 1280
scene.render.resolution_y = 640
scene.render.image_settings.file_format = "JPEG"
scene.render.image_settings.quality = 88

world = bpy.data.worlds.new("Sky")
scene.world = world
try:
    world.use_nodes = True
except (AttributeError, TypeError):
    pass
bg = world.node_tree.nodes.get("Background")
bg.inputs["Color"].default_value = (0.25, 0.55, 1.0, 1)
bg.inputs["Strength"].default_value = 1.2

sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
sun.data.energy = 4
sun.rotation_euler = (math.radians(40), math.radians(15), math.radians(30))
bpy.context.collection.objects.link(sun)

cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
bpy.context.collection.objects.link(cam)
scene.camera = cam
cam.data.clip_end = 20000


def shot(name, pos, target, lens=24):
    cam.location = to_bl(pos)
    cam.rotation_euler = (to_bl(target) - to_bl(pos)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    scene.render.filepath = os.path.join(out_dir, name)
    bpy.ops.render.render(write_still=True)
    print("rendered", name)


shot("map_tee.jpg", (0, 18, 60), (0, 10, -300))
shot("map_canyon.jpg", (30, 14, -150), (-10, 18, -700))
shot("map_savanna.jpg", (0, 20, -520), (0, 14, -1100))
shot("map_aerial.jpg", (260, 260, 180), (0, 0, -250), lens=20)
