"""
Golf Feed Frenzy - procedural golf club generator for Blender.

Builds one golf club per rarity (Common -> Divine), each with its own head
design, exports them as FBX + OBJ for the Roblox Studio 3D Importer and
renders preview images.

Run from the command line (Blender 4.2+ / 5.x):

    blender -b -P generate_clubs.py -- --out ../assets

or with the `bpy` Python module:

    python generate_clubs.py --out ../assets

Every club is built with its grip at the origin and the shaft going down -Z,
the head pointing toward +Y. In Studio, put the imported MeshPart/Model in
ReplicatedStorage.ClubMeshes and name it after the club id (e.g. FrostIron).
"""

import argparse
import math
import os
import sys

import bpy
from mathutils import Vector

CLUBS = [
    # id, rarity, primary RGB, secondary RGB
    ("RustyPutter", "Common", (0.78, 0.78, 0.78), (0.55, 0.47, 0.39)),
    ("MeadowWood", "Uncommon", (0.33, 0.86, 0.35), (0.12, 0.55, 0.16)),
    ("FrostIron", "Rare", (0.27, 0.67, 1.0), (0.78, 0.94, 1.0)),
    ("ArcaneDriver", "Epic", (0.67, 0.31, 1.0), (1.0, 0.47, 1.0)),
    ("Thunderstrike", "Legendary", (1.0, 0.78, 0.16), (1.0, 1.0, 0.7)),
    ("InfernoReaper", "Mythic", (1.0, 0.2, 0.16), (1.0, 0.59, 0.12)),
    ("CelestialSovereign", "Divine", (1.0, 1.0, 1.0), (0.47, 1.0, 1.0)),
]

SHAFT = 3.2


# --------------------------------------------------------------------------- helpers

def srgb_to_linear(c):
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)


_mat_cache = {}


def material(name, color, metallic=0.0, roughness=0.5, emission=0.0, transmission=0.0):
    key = (name, color, metallic, roughness, emission, transmission)
    if key in _mat_cache:
        return _mat_cache[key]
    mat = bpy.data.materials.new(name)
    try:
        mat.use_nodes = True
    except (AttributeError, TypeError):
        pass
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    lin = srgb_to_linear(color) + (1.0,)
    mat.diffuse_color = lin
    if bsdf:
        bsdf.inputs["Base Color"].default_value = lin
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if emission > 0:
            bsdf.inputs["Emission Color"].default_value = lin
            bsdf.inputs["Emission Strength"].default_value = emission
        if transmission > 0 and "Transmission Weight" in bsdf.inputs:
            bsdf.inputs["Transmission Weight"].default_value = transmission
    _mat_cache[key] = mat
    return mat


def finish(obj, name, mat, parent, smooth=True, bevel=0.0, subsurf=0):
    obj.name = name
    obj.data.name = name
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    if smooth:
        for poly in obj.data.polygons:
            poly.use_smooth = True
    if bevel > 0:
        m = obj.modifiers.new("Bevel", "BEVEL")
        m.width = bevel
        m.segments = 3
    if subsurf > 0:
        m = obj.modifiers.new("Subsurf", "SUBSURF")
        m.levels = subsurf
        m.render_levels = subsurf
    obj.parent = parent
    return obj


def cylinder(name, mat, parent, radius, depth, loc, rot=(0, 0, 0), verts=24, **kw):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    return finish(bpy.context.active_object, name, mat, parent, **kw)


def cone(name, mat, parent, r1, r2, depth, loc, rot=(0, 0, 0), verts=16, **kw):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r1, radius2=r2, depth=depth, location=loc, rotation=rot)
    return finish(bpy.context.active_object, name, mat, parent, **kw)


def sphere(name, mat, parent, radius, loc, scale=(1, 1, 1), rot=(0, 0, 0), **kw):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=radius, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.scale = scale
    return finish(obj, name, mat, parent, **kw)


def ico(name, mat, parent, radius, loc, subdiv=1, scale=(1, 1, 1), rot=(0, 0, 0), **kw):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=radius, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.scale = scale
    return finish(obj, name, mat, parent, smooth=False, **kw)


def box(name, mat, parent, size, loc, rot=(0, 0, 0), **kw):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.scale = size
    return finish(obj, name, mat, parent, smooth=False, **kw)


def torus(name, mat, parent, major, minor, loc, rot=(0, 0, 0), **kw):
    bpy.ops.mesh.primitive_torus_add(major_radius=major, minor_radius=minor, major_segments=48, minor_segments=12, location=loc, rotation=rot)
    return finish(bpy.context.active_object, name, mat, parent, **kw)


def bend(obj, angle, axis="X"):
    m = obj.modifiers.new("Bend", "SIMPLE_DEFORM")
    m.deform_method = "BEND"
    m.angle = angle
    m.deform_axis = axis


def wing(prefix, mat, parent, side, base, feathers=5, length=1.0, spread=14, tip_mat=None):
    """A fan of tapered feathers - side = -1 (left) or 1 (right)."""
    for j in range(feathers):
        ang = math.radians(12 + j * spread)
        fl = length * (1 - j * 0.09)
        dx, dz = math.cos(ang), math.sin(ang)
        cx = base[0] + side * dx * fl * 0.5
        cz = base[2] + dz * fl * 0.5
        sphere(f"{prefix}Feather{j}", mat, parent, 0.5, (cx, base[1] + j * 0.015, cz),
               scale=(fl, 0.05, 0.16 - j * 0.01), rot=(0, -side * ang, 0))
        if tip_mat is not None:
            tx = base[0] + side * dx * fl * 0.92
            tz = base[2] + dz * fl * 0.92
            sphere(f"{prefix}Tip{j}", tip_mat, parent, 0.5, (tx, base[1] + j * 0.015 - 0.01, tz),
                   scale=(fl * 0.22, 0.055, 0.13 - j * 0.01), rot=(0, -side * ang, 0))


# --------------------------------------------------------------------------- club parts

def base_club(root, cid, primary, secondary, order):
    grip = material(f"{cid}_Grip", (0.08, 0.08, 0.09), roughness=0.9)
    cylinder(f"{cid}_Grip", grip, root, 0.13, 1.0, (0, 0, -0.5), verts=16)
    # grip wrap ridges
    for i in range(5):
        torus(f"{cid}_Wrap{i}", grip, root, 0.135, 0.018, (0, 0, -0.12 - i * 0.18))
    if order >= 5:
        shaft_mat = material(f"{cid}_Shaft", primary, metallic=0.9, roughness=0.2, emission=1.5)
    elif order >= 3:
        shaft_mat = material(f"{cid}_Shaft", (0.86, 0.88, 0.92), metallic=1.0, roughness=0.15)
    else:
        shaft_mat = material(f"{cid}_Shaft", (0.66, 0.66, 0.68), metallic=1.0, roughness=0.35)
    cylinder(f"{cid}_Shaft", shaft_mat, root, 0.055, SHAFT - 0.9, (0, 0, -1.0 - (SHAFT - 0.9) / 2), verts=16)
    # hosel (where shaft meets head)
    cone(f"{cid}_Hosel", shaft_mat, root, 0.1, 0.06, 0.35, (0, 0.05, -SHAFT - 0.05))


def head_iron(root, cid, mat):
    return box(f"{cid}_Head", mat, root, (0.3, 1.2, 0.7), (0, 0.45, -SHAFT - 0.25), rot=(math.radians(-8), 0, 0), bevel=0.06)


def head_driver(root, cid, mat, scale=1.0):
    return sphere(f"{cid}_Head", mat, root, 0.62 * scale, (0, 0.45 * scale, -SHAFT - 0.25),
                  scale=(0.8, 1.2, 0.62))


def build_common(root, cid, p, s):
    head_iron(root, cid, material(f"{cid}_Head", (0.6, 0.55, 0.5), metallic=0.8, roughness=0.7))
    rust = material(f"{cid}_Rust", s, roughness=1.0)
    for i in range(4):
        ico(f"{cid}_RustSpot{i}", rust, root, 0.06 + i * 0.01, (0.11, 0.15 + i * 0.18, -SHAFT - 0.12 - (i % 2) * 0.15), scale=(0.3, 1, 1))


def build_uncommon(root, cid, p, s):
    wood = material(f"{cid}_Wood", (0.45, 0.28, 0.14), roughness=0.6)
    head_driver(root, cid, wood)
    leaf = material(f"{cid}_Leaf", p, roughness=0.5, emission=0.3)
    for i in range(6):
        a = i / 6 * math.tau
        sphere(f"{cid}_Leaf{i}", leaf, root, 0.18, (math.cos(a) * 0.32, 0.4 + math.sin(a) * 0.4, -SHAFT + 0.05),
               scale=(0.25, 1.0, 0.45), rot=(0, 0, a))
    cylinder(f"{cid}_Vine", material(f"{cid}_Vine", s), root, 0.065, 1.3, (0, 0, -SHAFT + 0.8), verts=12)


def build_rare(root, cid, p, s):
    ice = material(f"{cid}_Ice", s, metallic=0.1, roughness=0.05, transmission=0.6, emission=0.4)
    head_iron(root, cid, material(f"{cid}_Head", p, metallic=0.6, roughness=0.15, emission=0.6))
    for i, (x, y, z, rx, rz) in enumerate([(0, 0.0, -SHAFT - 0.1, -50, 0), (0.05, 0.3, -SHAFT + 0.05, -30, 20),
                                            (-0.05, 0.65, -SHAFT + 0.05, -20, -20), (0, 0.85, -SHAFT - 0.4, 40, 0)]):
        cone(f"{cid}_Crystal{i}", ice, root, 0.12, 0.0, 0.7 - i * 0.08, (x, y, z),
             rot=(math.radians(rx), 0, math.radians(rz)), verts=6, smooth=False)


def build_epic(root, cid, p, s):
    head_driver(root, cid, material(f"{cid}_Head", (0.25, 0.08, 0.4), metallic=0.5, roughness=0.2))
    glow = material(f"{cid}_Rune", s, emission=6)
    torus(f"{cid}_Ring", material(f"{cid}_RingMat", p, emission=4), root, 0.75, 0.035, (0, 0.4, -SHAFT - 0.22),
          rot=(math.radians(90), 0, 0))
    for i in range(6):
        a = i / 6 * math.tau
        ico(f"{cid}_Rune{i}", glow, root, 0.08, (math.cos(a) * 0.75, 0.4, -SHAFT - 0.22 + math.sin(a) * 0.75),
            subdiv=0, rot=(a, a, 0))
    ico(f"{cid}_Gem", glow, root, 0.14, (0.36, 0.45, -SHAFT - 0.15), subdiv=0, scale=(0.4, 1, 1))


def build_legendary(root, cid, p, s):
    gold = material(f"{cid}_Gold", p, metallic=1.0, roughness=0.15)
    head_driver(root, cid, gold, 1.05)
    feather = material(f"{cid}_Feather", s, emission=2.5)
    for side in (-1, 1):
        wing(f"{cid}_Wing{'L' if side < 0 else 'R'}", feather, root, side, (side * 0.25, 0.3, -SHAFT + 0.2), length=1.1, tip_mat=material(f"{cid}_FeatherTip", p, metallic=1.0, roughness=0.2))
    torus(f"{cid}_Collar", gold, root, 0.09, 0.03, (0, 0, -SHAFT + 0.6))
    # lightning bolt emblem
    bolt = material(f"{cid}_Bolt", (1, 1, 0.85), emission=8)
    pts = [(0.0, 0.25, 0.12), (0.0, 0.42, -0.02), (0.0, 0.35, -0.03), (0.0, 0.52, -0.18)]
    for i in range(len(pts) - 1):
        a, b = Vector(pts[i]), Vector(pts[i + 1])
        mid = (a + b) / 2
        d = b - a
        box(f"{cid}_Bolt{i}", bolt, root, (0.03, d.length, 0.04),
            (0.39, mid.y + 0.15, mid.z - SHAFT - 0.2), rot=(math.atan2(d.z, d.y), 0, 0))


def build_mythic(root, cid, p, s):
    dark = material(f"{cid}_Obsidian", (0.12, 0.04, 0.04), metallic=0.3, roughness=0.3)
    head_driver(root, cid, dark, 1.08)
    lava = material(f"{cid}_Lava", s, emission=10)
    sphere(f"{cid}_Core", lava, root, 0.16, (0.33, 0.45, -SHAFT - 0.2))
    # cracks
    for i in range(5):
        a = i / 5 * math.tau
        box(f"{cid}_Crack{i}", lava, root, (0.02, 0.35, 0.025), (0.35, 0.45 + math.cos(a) * 0.18, -SHAFT - 0.2 + math.sin(a) * 0.12),
            rot=(a, 0, 0))
    horn = material(f"{cid}_Horn", (0.08, 0.03, 0.03), roughness=0.6)
    for side in (-1, 1):
        h = cone(f"{cid}_Horn{'L' if side < 0 else 'R'}", horn, root, 0.1, 0.0, 0.8, (side * 0.25, 0.5, -SHAFT + 0.25),
                 rot=(math.radians(-25), math.radians(side * 30), 0))
        bend(h, math.radians(side * 60), "Y")
    blade = material(f"{cid}_Blade", p, metallic=0.6, emission=3)
    b = box(f"{cid}_Scythe", blade, root, (0.03, 1.4, 0.22), (0, -0.4, -SHAFT - 0.05), rot=(math.radians(20), 0, 0), bevel=0.01)
    bend(b, math.radians(70), "Z")


def build_divine(root, cid, p, s):
    crystal = material(f"{cid}_Crystal", (0.9, 1.0, 1.0), roughness=0.02, transmission=0.8, emission=1.0)
    head = head_driver(root, cid, crystal, 1.1)
    head.modifiers.new("Facets", "DECIMATE").ratio = 0.25
    halo = material(f"{cid}_Halo", (1.0, 0.94, 0.7), emission=10)
    torus(f"{cid}_Halo", halo, root, 0.9, 0.04, (0, 0.4, -SHAFT - 0.22), rot=(math.radians(90), 0, 0))
    torus(f"{cid}_Halo2", material(f"{cid}_Halo2", s, emission=6), root, 1.05, 0.02, (0, 0.4, -SHAFT - 0.22),
          rot=(math.radians(90), math.radians(15), 0))
    feather = material(f"{cid}_AngelFeather", (1, 1, 1), emission=3)
    for side in (-1, 1):
        wing(f"{cid}_Wing{'L' if side < 0 else 'R'}", feather, root, side, (side * 0.3, 0.3, -SHAFT + 0.3), feathers=7, length=1.5, spread=11, tip_mat=material(f"{cid}_FeatherTip", s, emission=5))
    star = material(f"{cid}_Star", (1, 1, 0.9), emission=15)
    for i in range(4):
        cone(f"{cid}_StarRay{i}", star, root, 0.06, 0.0, 0.45, (0, 0.4, -SHAFT + 0.85),
             rot=(i * math.pi / 2, 0, 0), verts=4, smooth=False)
    ico(f"{cid}_StarCore", star, root, 0.09, (0, 0.4, -SHAFT + 0.85), subdiv=2)


BUILDERS = {
    "Common": build_common,
    "Uncommon": build_uncommon,
    "Rare": build_rare,
    "Epic": build_epic,
    "Legendary": build_legendary,
    "Mythic": build_mythic,
    "Divine": build_divine,
}


def build_club(cid, rarity, primary, secondary, order, offset):
    root = bpy.data.objects.new(cid, None)
    bpy.context.collection.objects.link(root)
    base_club(root, cid, primary, secondary, order)
    BUILDERS[rarity](root, cid, primary, secondary)
    root.location = offset
    return root


# --------------------------------------------------------------------------- export / render

def select_hierarchy(root):
    bpy.ops.object.select_all(action="DESELECT")
    root.select_set(True)
    for child in root.children_recursive:
        child.select_set(True)
    bpy.context.view_layer.objects.active = root


def export_club(root, out_dir, want_obj=False):
    old = root.location.copy()
    root.location = (0, 0, 0)
    bpy.context.view_layer.update()
    select_hierarchy(root)
    fbx_ok = False
    try:
        bpy.ops.export_scene.fbx(
            filepath=os.path.join(out_dir, f"{root.name}.fbx"),
            use_selection=True,
            object_types={"EMPTY", "MESH"},
            use_mesh_modifiers=True,
            apply_scale_options="FBX_SCALE_ALL",
            axis_forward="-Z",
            axis_up="Y",
        )
        fbx_ok = True
    except Exception as exc:  # FBX add-on may be missing in some bpy builds
        print(f"  FBX export failed for {root.name}: {exc}")
    if not want_obj:
        root.location = old
        bpy.context.view_layer.update()
        return fbx_ok
    bpy.ops.wm.obj_export(
        filepath=os.path.join(out_dir, f"{root.name}.obj"),
        export_selected_objects=True,
        apply_modifiers=True,
        export_materials=True,
        forward_axis="NEGATIVE_Z",
        up_axis="Y",
    )
    root.location = old
    bpy.context.view_layer.update()
    return fbx_ok


def setup_render(res=900, samples=48):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x = res
    scene.render.resolution_y = res
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 88
    scene.view_settings.look = "AgX - Punchy" if "AgX - Punchy" in [i.name for i in bpy.types.ColorManagedViewSettings.bl_rna.properties["look"].enum_items] else "None"

    world = bpy.data.worlds.new("World")
    scene.world = world
    try:
        world.use_nodes = True
    except (AttributeError, TypeError):
        pass
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.02, 0.02, 0.05, 1)
        bg.inputs["Strength"].default_value = 1.0

    def light(name, kind, loc, energy, color=(1, 1, 1), size=3.0):
        data = bpy.data.lights.new(name, kind)
        data.energy = energy
        data.color = color
        if kind == "AREA":
            data.size = size
        obj = bpy.data.objects.new(name, data)
        obj.location = loc
        obj.rotation_euler = (Vector((0, 0, -1.6)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        bpy.context.collection.objects.link(obj)
        return obj

    light("Key", "AREA", (4, -6, 3), 900, (1, 0.95, 0.9), 4)
    light("Rim", "AREA", (-5, 5, 2), 700, (0.6, 0.7, 1.0), 4)
    light("Fill", "AREA", (0, -4, -5), 250, (1, 0.8, 0.9), 6)

    cam_data = bpy.data.cameras.new("Cam")
    cam = bpy.data.objects.new("Cam", cam_data)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam
    return cam


def look_at(cam, target, distance, height=0.0, side=0.0):
    pos = Vector(target) + Vector((distance * 0.35 + side, -distance, height))
    cam.location = pos
    cam.rotation_euler = (Vector(target) - pos).to_track_quat("-Z", "Y").to_euler()


def render(path):
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets"))
    parser.add_argument("--no-render", action="store_true")
    parser.add_argument("--samples", type=int, default=48)
    parser.add_argument("--obj", action="store_true", help="also export .obj files")
    args = parser.parse_args(argv)

    out = os.path.abspath(args.out)
    clubs_dir = os.path.join(out, "clubs")
    prev_dir = os.path.join(out, "previews")
    os.makedirs(clubs_dir, exist_ok=True)
    os.makedirs(prev_dir, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)

    roots = []
    spacing = 2.9
    for i, (cid, rarity, p, s) in enumerate(CLUBS):
        offset = ((i - (len(CLUBS) - 1) / 2) * spacing, 0, 0)
        root = build_club(cid, rarity, p, s, i + 1, offset)
        roots.append(root)
        print(f"built {cid} ({rarity})")

    for root in roots:
        ok = export_club(root, clubs_dir, args.obj)
        print(f"exported {root.name} (fbx={'yes' if ok else 'no'}, obj={'yes' if args.obj else 'no'})")

    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "golf_clubs.blend"))
    backup = os.path.join(out, "golf_clubs.blend1")
    if os.path.exists(backup):
        os.remove(backup)

    if args.no_render:
        return

    cam = setup_render(samples=args.samples)
    for root in roots:
        root.rotation_euler = (0, 0, math.radians(-55))
    # Individual previews: hide every other club
    for root in roots:
        for other in roots:
            hide = other is not root
            other.hide_render = hide
            for c in other.children_recursive:
                c.hide_render = hide
        head = root.location + Vector((0, 0.4, -SHAFT - 0.1))
        cam.data.lens = 50
        look_at(cam, root.location + Vector((0, 0.0, -2.1)), 7.0, height=0.6)
        render(os.path.join(prev_dir, f"{root.name}.jpg"))
        print(f"rendered {root.name}")
        _ = head

    # Lineup render
    for root in roots:
        root.hide_render = False
        for c in root.children_recursive:
            c.hide_render = False
    bpy.context.scene.render.resolution_x = 1800
    bpy.context.scene.render.resolution_y = 900
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 21
    cam.location = (0, -20, -2.0)
    cam.rotation_euler = (math.radians(90), 0, 0)
    render(os.path.join(prev_dir, "lineup.jpg"))
    print("rendered lineup")


if __name__ == "__main__":
    main()
