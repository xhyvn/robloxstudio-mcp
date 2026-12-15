"""
Blender (bpy) side of the SC pipeline: meshes, UVs, modifiers, materials,
lighting, cameras, rig/skin, cages, bakes and export.

Run inside Blender 4.2+/5.x:
    blender -b -P scripts/run_pipeline.py -- --out ./build
or with the `bpy` PyPI module:
    python scripts/run_pipeline.py --out ./build
"""
from __future__ import annotations

import math
import os

import bpy  # noqa: F401  (must come first when used as a PyPI module)
import bmesh
import bpy
import numpy as np
from mathutils import Vector

import sc_geometry as G
import sc_layout as LY

HERO_COLL = "SC_Jacket_HERO"
GAME_COLL = "SC_Jacket_ROBLOX"
STUDIO_COLL = "Studio"
REF_COLL = "Avatar_Reference"


# ------------------------------------------------------------------------------ scene

def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0
    return sc


def collection(name, parent=None):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    c = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(c)
    return c


# ------------------------------------------------------------------------------ meshes

def part_to_object(part: G.Part, layout, coll, merge=True, smooth=True):
    me = bpy.data.meshes.new(part.name)
    verts = [tuple(v) for v in part.verts]
    faces = [tuple(int(i) for i in f) for f in part.faces]
    me.from_pydata(verts, [], faces)
    me.update()
    uvl = me.uv_layers.new(name="UVMap")
    flat = []
    for isl, uvs in zip(part.islands, part.uvs):
        for (u, v) in uvs:
            flat.extend(LY.phys_to_uv(layout, isl, u, v))
    uvl.data.foreach_set("uv", flat)
    # material slots by name
    names = sorted(set(part.mats))
    for n in names:
        me.materials.append(get_material(n))
    idx = [names.index(m) for m in part.mats]
    me.polygons.foreach_set("material_index", idx)
    if smooth:
        me.shade_smooth()
    ob = bpy.data.objects.new(part.name, me)
    coll.objects.link(ob)
    if merge:
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bm.to_mesh(me)
        bm.free()
    me.validate()
    return ob


def get_material(name):
    m = bpy.data.materials.get("SC_" + name)
    if m is None:
        m = bpy.data.materials.new("SC_" + name)
        m.use_nodes = True
    return m


def add_mod(ob, kind, **kw):
    m = ob.modifiers.new(kind.title(), kind)
    for k, v in kw.items():
        setattr(m, k, v)
    return m


def hero_modifiers(ob):
    """Fabric thickness + selective smoothing. Order: Solidify -> Subsurf -> WeightedNormal."""
    n = ob.name
    k = G.KS  # sizes below are in design units; meshes are in template studs
    if n.startswith(("01_", "02_", "03_", "04_", "05_", "06_", "07_")):
        thick = {"04_Hood_Outer": 0.010, "05_Hood_Inner": 0.006}.get(n, 0.014)
        sol = add_mod(ob, "SOLIDIFY", thickness=thick * k, offset=-1.0, use_even_offset=False,
                      use_quality_normals=True)
        if n.startswith(("01_", "02_", "03_")):  # inner wall: plain fabric, not the prints
            ob.data.materials.append(get_material("inside"))
            sol.material_offset = len(ob.data.materials) - 1
            sol.material_offset_rim = len(ob.data.materials) - 1
    elif n.startswith(("10_",)):
        add_mod(ob, "BEVEL", width=0.0025 * k, segments=2, limit_method="ANGLE")
    elif n.startswith("09_"):
        add_mod(ob, "SUBSURF", levels=1, render_levels=2)
    elif n.startswith("11_"):
        add_mod(ob, "SOLIDIFY", thickness=0.003 * k, offset=-1.0)
    wn = add_mod(ob, "WEIGHTED_NORMAL", keep_sharp=True)
    wn.weight = 50


# ------------------------------------------------------------------------------ build

def build_garment(layout, parts_by_lod):
    hero = collection(HERO_COLL)
    game = collection(GAME_COLL)
    objs = {"hero": {}, "game": {}}
    for lod, coll in (("hero", hero), ("game", game)):
        for name, part in parts_by_lod[lod].items():
            ob = part_to_object(part, layout, coll)
            if lod == "hero":
                hero_modifiers(ob)
            else:
                ob.name = "GAME_" + name
            objs[lod][name] = ob
    return objs


def build_back_graphic_decal(hero_body_obj, layout, graphic_path):
    """12_Back_Graphic: a screen-print decal mesh cut from the back panel, lifted
    0.8 mm, carrying the 4K graphic with alpha. (The same artwork is also baked
    into the atlas so the single-texture Roblox mesh keeps it.)"""
    src = hero_body_obj.data
    I = layout["islands"]["back"]
    # graphic area in UV: centred on the back, from the hem band to the header
    gx0, gy0, gx1, gy1 = layout["back_graphic_uv"]
    bm = bmesh.new()
    bm.from_mesh(src)
    uv = bm.loops.layers.uv.active
    keep = set()
    for f in bm.faces:
        c = sum((l[uv].uv for l in f.loops), Vector((0, 0))) / len(f.loops)
        if gx0 - 0.01 <= c.x <= gx1 + 0.01 and gy0 - 0.01 <= c.y <= gy1 + 0.01:
            keep.add(f)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f not in keep], context="FACES")
    bm.normal_update()
    for v in bm.verts:
        v.co += v.normal * 0.0008 * G.KS
    # decal UVs: remap the graphic rectangle to 0..1 of the decal image
    for f in bm.faces:
        for l in f.loops:
            u, v = l[uv].uv
            l[uv].uv = ((u - gx0) / (gx1 - gx0), (v - gy0) / (gy1 - gy0))
    me = bpy.data.meshes.new("12_Back_Graphic")
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    ob = bpy.data.objects.new("12_Back_Graphic", me)
    hero_body_obj.users_collection[0].objects.link(ob)
    mat = bpy.data.materials.new("SC_back_graphic_decal")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(graphic_path, check_existing=True)
    tex.extension = "CLIP"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = 0.62
    mat.blend_method = "HASHED" if hasattr(mat, "blend_method") else None
    me.materials.append(mat)
    return ob


# ------------------------------------------------------------------------------ materials

def image(path, colorspace="sRGB"):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def setup_texture_material(mat_names, tex_paths, hero=True, layout=None):
    """All jacket slots share one texture set (atlas). The "inside" slot (inner wall
    of the solidified hero shell) reads plain fabric from the facing island instead
    of the prints on the outside."""
    for n in mat_names:
        m = get_material(n)
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (-300, 0)
        out.location = (100, 0)
        nt.links.new(bsdf.outputs[0], out.inputs[0])
        col = nt.nodes.new("ShaderNodeTexImage"); col.name = "BaseColor"
        col.image = image(tex_paths["basecolor"]); col.location = (-900, 300)
        rgh = nt.nodes.new("ShaderNodeTexImage"); rgh.name = "Roughness"
        rgh.image = image(tex_paths["roughness"], "Non-Color"); rgh.location = (-900, 0)
        met = nt.nodes.new("ShaderNodeTexImage"); met.name = "Metalness"
        met.image = image(tex_paths["metalness"], "Non-Color"); met.location = (-900, -300)
        nrm = nt.nodes.new("ShaderNodeTexImage"); nrm.name = "Normal"
        nrm.image = image(tex_paths["normal"], "Non-Color"); nrm.location = (-900, -600)
        if n == "inside" and layout is not None and "facing_L" in layout["phys_bb"]:
            lo, hi = layout["phys_bb"]["facing_L"]
            a0 = LY.phys_to_uv(layout, "facing_L", lo[0], lo[1])
            a1 = LY.phys_to_uv(layout, "facing_L", hi[0], hi[1])
            x0, x1 = sorted((a0[0], a1[0]))
            y0, y1 = sorted((a0[1], a1[1]))
            mx, my = 0.25 * (x1 - x0), 0.1 * (y1 - y0)
            tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-1400, 0)
            mp = nt.nodes.new("ShaderNodeMapping"); mp.location = (-1200, 0)
            mp.inputs["Location"].default_value = (x0 + mx, y0 + my, 0)
            mp.inputs["Scale"].default_value = (x1 - x0 - 2 * mx, y1 - y0 - 2 * my, 1)
            nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
            for tex in (col, rgh, met, nrm):
                nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
        nmap = nt.nodes.new("ShaderNodeNormalMap"); nmap.location = (-550, -600)
        nmap.inputs["Strength"].default_value = 1.0
        nt.links.new(col.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(rgh.outputs["Color"], bsdf.inputs["Roughness"])
        nt.links.new(met.outputs["Color"], bsdf.inputs["Metallic"])
        nt.links.new(nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
        # textile response: a little sheen, no clear-coat, no plastic spec
        if "Sheen Weight" in bsdf.inputs and n not in ("metal",):
            bsdf.inputs["Sheen Weight"].default_value = 0.12
            bsdf.inputs["Sheen Roughness"].default_value = 0.5
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = 0.35 if n != "metal" else 0.5
        if n == "lining":
            bsdf.inputs["Sheen Weight"].default_value = 0.08


def setup_flat_material(name, color, rough=0.6, metal=0.0):
    m = get_material(name)
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    return m


# ------------------------------------------------------------------------------ studio

def studio(bg=(0.012, 0.012, 0.014)):
    coll = collection(STUDIO_COLL)
    w = bpy.data.worlds.new("SC_Studio_World")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (*bg, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 1.0
    bpy.context.scene.world = w
    # cyclorama
    bpy.ops.mesh.primitive_plane_add(size=1)
    cyc = bpy.context.object
    cyc.name = "Cyclorama"
    for c in cyc.users_collection:
        c.objects.unlink(cyc)
    coll.objects.link(cyc)
    me = cyc.data
    bm = bmesh.new()
    prof = [(-10.0, 0.0)] + [(3.0 + 2.0 * math.sin(a), 2.0 - 2.0 * math.cos(a)) for a in np.linspace(0, math.pi / 2, 12)] + [(5.0, 12.0)]
    rows = []
    for x in (-14, 14):
        rows.append([bm.verts.new((x, y + 0.0, z)) for y, z in prof])
    for i in range(len(prof) - 1):
        bm.faces.new((rows[0][i], rows[1][i], rows[1][i + 1], rows[0][i + 1]))
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    cm = bpy.data.materials.new("SC_Cyclorama")
    cm.use_nodes = True
    b = cm.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.010, 0.010, 0.012, 1)
    b.inputs["Roughness"].default_value = 0.55
    me.materials.append(cm)

    def area(name, loc, rot, size, energy, color=(1, 1, 1)):
        ld = bpy.data.lights.new(name, "AREA")
        ld.size = size
        ld.energy = energy
        ld.color = color
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        lo.rotation_euler = rot
        coll.objects.link(lo)
        return lo

    def aim(ob, target=(0, 0, 3.4)):
        d = Vector(target) - ob.location
        ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()

    k = area("Key", (-3.2, -4.6, 5.6), (0, 0, 0), 2.5, 520, (1.0, 0.97, 0.93)); aim(k)
    f = area("Fill", (4.5, -3.5, 3.4), (0, 0, 0), 4.0, 110, (0.9, 0.93, 1.0)); aim(f)
    r1 = area("RimL", (-3.8, 3.6, 5.0), (0, 0, 0), 1.2, 420, (0.85, 0.9, 1.0)); aim(r1)
    r2 = area("RimR", (3.8, 3.8, 4.6), (0, 0, 0), 1.2, 420, (0.85, 0.9, 1.0)); aim(r2)
    t = area("Top", (0, -0.6, 8.0), (0, 0, 0), 2.0, 160); aim(t, (0, 0, 3.6))
    # The studio is laid out in design units; move it into template space with the
    # garment (uniform scale), keeping the same exposure (irradiance ~ power / d^2).
    M = design_to_template_matrix()
    for ob in coll.objects:  # unparented: matrix_basis is the (not yet evaluated) world matrix
        ob.matrix_world = M @ ob.matrix_basis
        if ob.type == "LIGHT":
            ob.data.energy *= G.KS ** 2
    return coll


def design_to_template_matrix():
    from mathutils import Matrix
    return Matrix.Translation((0.0, 0.0, -G.Z_OFF * G.KS)) @ Matrix.Scale(G.KS, 4)


def camera(name, loc, target, lens=85, ortho=None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    if ortho:
        cd.type = "ORTHO"
        cd.ortho_scale = ortho
    co = bpy.data.objects.new(name, cd)
    co.location = loc
    d = Vector(target) - Vector(loc)
    co.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    collection(STUDIO_COLL).objects.link(co)
    return co


def render_settings(res=1400, samples=64):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    try:
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    sc.cycles.max_bounces = 6
    sc.render.resolution_x = res
    sc.render.resolution_y = res
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast" if "AgX - Medium High Contrast" in [
        i.identifier for i in sc.view_settings.bl_rna.properties["look"].enum_items] else "None"
    sc.render.image_settings.file_format = "PNG"


def render(cam, path, res=None):
    sc = bpy.context.scene
    sc.camera = cam
    if res:
        sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def set_visible(coll_name, visible):
    c = bpy.data.collections.get(coll_name)
    if c:
        c.hide_render = not visible
        c.hide_viewport = not visible
