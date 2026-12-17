"""
Roblox Layered Clothing preparation for the racing jacket (bpy).

What this does (automatable parts):
  * joins the low-poly pieces into one MeshPart-ready object `Racing_Jacket`
    with a single atlas material (one SurfaceAppearance in Roblox)
  * bakes ambient occlusion for the atlas
  * builds an R15-named armature and skins the jacket (<=4 influences/vertex)
  * builds `Racing_Jacket_InnerCage` / `Racing_Jacket_OuterCage` (same topology, the
    outer one pushed out to enclose the garment) and skins them
  * exports FBX

The garment, rig and placeholder cages are in Roblox *template space*: the joint
positions and body proportions of Roblox's official layered-clothing template.
Roblox requires the cages themselves to come from the official template files
(vertex count / order / UVs must match). The cages generated here are fitting
placeholders; scripts/fit_official_cages.py (run in Blender next to the official
template) swaps in the template InnerCage untouched and fits its OuterCage.
"""
from __future__ import annotations

import math

import bpy  # noqa: F401
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import rj_geometry as G

R15 = ["LowerTorso", "UpperTorso", "Head",
       "LeftUpperArm", "LeftLowerArm", "LeftHand",
       "RightUpperArm", "RightLowerArm", "RightHand",
       "LeftUpperLeg", "LeftLowerLeg", "LeftFoot",
       "RightUpperLeg", "RightLowerLeg", "RightFoot"]


# Parts that hang off the torso only. They are skinned 100 % to UpperTorso: giving
# the body's side panels arm weights made them stretch and tear open when an emote
# lifted the arms (found on the previous jacket in Studio). Only sleeves and cuffs
# (with their straps) follow the arm bones.
TORSO_ONLY_PARTS = ("01_Main_Body", "08_Front_Zipper", "09_Zipper_Hardware", "10_Chest_Patches")
TORSO_GROUP = "_rj_torso_only"
# Sleeves and cuffs follow the arm bones over their whole length: the sleeve root sits
# on the shoulder joint, so it turns with the arm about the same pivot.
ARM_PARTS = ("02_Left_Sleeve", "03_Right_Sleeve", "06_Left_Cuff", "07_Right_Cuff",
             "04_Left_Inner_Sleeve", "05_Right_Inner_Sleeve")  # (layered tee's white sleeves)
ARM_GROUP = "_rj_arm"
# men's variant: LowerTorso share of the body under the waist joint (design z 2.30):
# 0 above z1, rising to `share` at z0 and below
HIP_BLEND = (2.10, 2.55, 0.6)


def join_game_mesh(objs, coll, material):
    """Join GAME_* objects into a single mesh named Racing_Jacket with one material.
    Vertices of TORSO_ONLY_PARTS are tagged with the TORSO_GROUP vertex group."""
    for o in bpy.context.selected_objects:
        o.select_set(False)
    obs = list(objs)
    for o in obs:
        g = o.vertex_groups.new(name=TORSO_GROUP)
        if o.name.removeprefix("GAME_") in TORSO_ONLY_PARTS:
            g.add(list(range(len(o.data.vertices))), 1.0, "REPLACE")
        g = o.vertex_groups.new(name=ARM_GROUP)
        if o.name.removeprefix("GAME_") in ARM_PARTS:
            g.add(list(range(len(o.data.vertices))), 1.0, "REPLACE")
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = "Racing_Jacket"
    ob.data.name = "Racing_Jacket"
    ob.data.materials.clear()
    ob.data.materials.append(material)
    for p in ob.data.polygons:
        p.material_index = 0
    # Merge coincident seam vertices again after joining (UV seams are kept per loop)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bmesh.ops.triangulate(bm, faces=bm.faces, quad_method="BEAUTY", ngon_method="BEAUTY")
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.shade_smooth()
    ob.select_set(False)
    return ob


def atlas_material(name, tex):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(b.outputs[0], out.inputs[0])
    for key, socket, cs in (("basecolor", "Base Color", "sRGB"), ("roughness", "Roughness", "Non-Color"),
                            ("metalness", "Metallic", "Non-Color")):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.name = key
        n.image = bpy.data.images.load(tex[key], check_existing=True)
        n.image.colorspace_settings.name = cs
        nt.links.new(n.outputs["Color"], b.inputs[socket])
    n = nt.nodes.new("ShaderNodeTexImage")
    n.name = "normal"
    n.image = bpy.data.images.load(tex["normal"], check_existing=True)
    n.image.colorspace_settings.name = "Non-Color"
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(n.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    if "Sheen Weight" in b.inputs:
        b.inputs["Sheen Weight"].default_value = 0.1
    return m


def bake_ao(ob, path, res=2048, samples=96):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = samples
    sc.cycles.device = "CPU"
    img = bpy.data.images.new("RJ_AO_bake", res, res, alpha=False, float_buffer=False)
    img.colorspace_settings.name = "Non-Color"
    mats = [s.material for s in ob.material_slots]
    added = []
    for m in mats:
        n = m.node_tree.nodes.new("ShaderNodeTexImage")
        n.image = img
        m.node_tree.nodes.active = n
        added.append((m, n))
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    sc.render.bake.margin = 16
    sc.render.bake.use_clear = True
    bpy.ops.object.bake(type="AO")
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    for m, n in added:
        m.node_tree.nodes.remove(n)
    return path


# ------------------------------------------------------------------------------ rig

PARENTS = {"HumanoidRootNode": "Root", "LowerTorso": "HumanoidRootNode", "UpperTorso": "LowerTorso",
           "Head": "UpperTorso",
           "LeftUpperArm": "UpperTorso", "LeftLowerArm": "LeftUpperArm", "LeftHand": "LeftLowerArm",
           "RightUpperArm": "UpperTorso", "RightLowerArm": "RightUpperArm", "RightHand": "RightLowerArm",
           "LeftUpperLeg": "LowerTorso", "LeftLowerLeg": "LeftUpperLeg", "LeftFoot": "LeftLowerLeg",
           "RightUpperLeg": "LowerTorso", "RightLowerLeg": "RightUpperLeg", "RightFoot": "RightLowerLeg"}


def build_armature(coll):
    """R15 armature with the joint positions of Roblox's official template (template
    space), so the jacket's skin binds 1:1 to the template rig."""
    arm = bpy.data.armatures.new("RJ_R15_Rig")
    ob = bpy.data.objects.new("RJ_R15_Rig", arm)
    coll.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.edit_bones
    for name in ["Root", "HumanoidRootNode"] + R15:
        b = eb.new(name)
        b.head, b.tail = G.TEMPLATE_BONES[name]
    for name, par in PARENTS.items():
        eb[name].parent = eb[par]
    bpy.ops.object.mode_set(mode="OBJECT")
    return ob


def skin_weights(co, torso_only=False, arm=False):
    """Geometric skinning for a jacket vertex (template space) -> {bone: weight},
    <= 3 influences. Evaluated in design space, where the garment was modelled.
    torso_only: the vertex belongs to a part that never follows the arm bones.
    arm: the vertex belongs to a sleeve / cuff: fully on the arm bones."""
    p = G.to_design(co)
    side = 1 if p[0] >= 0 else -1
    pre = "Left" if side > 0 else "Right"
    m = np.array([side, 1, 1])
    t_raw = float(np.dot(p - G.SHOULDER_JOINT * m, G.ARM_DIR * m))
    L, radial, _ = G.arm_project(p, side)
    w = {}
    # how "arm-like" is this vertex: outside the armhole and close to the arm axis
    on_arm = G.smoothstep(0.80, 1.02, abs(p[0])) if p[2] < 3.95 else 0.0
    on_arm *= float(radial < 0.75)
    a = 0.0 if torso_only else on_arm * G.smoothstep(-0.05, 0.25, t_raw if t_raw < 0 else L)
    if arm:
        a = 1.0
    if a > 0:
        lower = G.smoothstep(G.UPPER_ARM - 0.15, G.UPPER_ARM + 0.15, L)
        hand = G.smoothstep(G.UPPER_ARM + G.FORE_ARM - 0.05, G.UPPER_ARM + G.FORE_ARM + 0.15, L)
        w[pre + "UpperArm"] = a * (1 - lower)
        w[pre + "LowerArm"] = a * lower * (1 - hand)
        if hand > 0:
            w[pre + "Hand"] = a * hand
    w["UpperTorso"] = 1 - a
    if G.MEN and p[2] < HIP_BLEND[1] and w["UpperTorso"] > 0:
        # hip-length body: below the waist joint the fabric follows the hips (LowerTorso)
        # in part, so the hem moves with them in dances instead of the chest
        k = HIP_BLEND[2] * (1 - G.smoothstep(HIP_BLEND[0], HIP_BLEND[1], p[2]))
        w["LowerTorso"] = w["UpperTorso"] * k
        w["UpperTorso"] *= 1 - k
    if p[2] > 4.62 and abs(p[0]) < 0.8:  # (nothing this high on the racing jacket)
        h = 0.35 * G.smoothstep(4.62, 5.05, p[2])
        w["Head"] = h
        w["UpperTorso"] *= 1 - h
    tot = sum(w.values())
    return {k: v / tot for k, v in w.items() if v / tot > 1e-3}


def skin(ob, rig):
    for name in ["Root", "HumanoidRootNode"] + R15:
        if name not in ob.vertex_groups:
            ob.vertex_groups.new(name=name)
    tg = ob.vertex_groups.get(TORSO_GROUP)
    ag = ob.vertex_groups.get(ARM_GROUP)
    for v in ob.data.vertices:
        torso = tg is not None and any(g.group == tg.index and g.weight > 0.5 for g in v.groups)
        arm = ag is not None and any(g.group == ag.index and g.weight > 0.5 for g in v.groups)
        for bone, wt in skin_weights(v.co, torso, arm).items():
            ob.vertex_groups[bone].add([v.index], wt, "REPLACE")
    for g in (tg, ag):
        if g is not None:
            ob.vertex_groups.remove(g)
    ob.parent = rig
    mod = ob.modifiers.new("R15", "ARMATURE")
    mod.object = rig


def cage_weights_body(co):
    """Weights for full-body cage vertices (template space; legs / head included)."""
    p = np.asarray(co)
    B = G.TEMPLATE_BONES
    pre = "Left" if p[0] > 0 else "Right"
    if p[2] < B["LeftUpperLeg"][0][2] and abs(p[0]) > 0.02:
        if p[2] > B["LeftLowerLeg"][0][2]:
            return {pre + "UpperLeg": 1.0}
        if p[2] > B["LeftLowerLeg"][1][2]:
            return {pre + "LowerLeg": 1.0}
        return {pre + "Foot": 1.0}
    if p[2] < B["UpperTorso"][0][2]:
        return {"LowerTorso": 1.0}
    if p[2] > B["Head"][0][2] and abs(p[0]) < 0.3:
        return {"Head": 1.0}
    return skin_weights(co)


# ------------------------------------------------------------------------------ cages

def build_inner_cage():
    """Placeholder inner cage: a low-res shell ~0.02 outside the template-proportion
    mannequin. Replaced by the official template cage in scripts/fit_official_cages.py."""
    part = G.Part("Racing_Jacket_InnerCage")
    cols = 16
    zs = np.linspace(G.TORSO_KEYS[0, 0], G.TORSO_KEYS[-1, 0], 10)
    P = np.zeros((len(zs), cols, 3))
    for j, z in enumerate(zs):
        a, b, n, yc = G.torso_profile(z)
        ring = G.resample_ring(a + 0.03, b + 0.03, n, yc, cols)
        P[j, :, 0], P[j, :, 1], P[j, :, 2] = ring[:, 0], ring[:, 1], z
    U, V = G.pattern_uv(P, list(range(cols)) + [0], 0)
    G.add_grid(part, P, U, V, "cage", "cage", closed_u=True, outward=lambda c: np.array([c[0], c[1], 0]))
    total = G.UPPER_ARM + G.FORE_ARM + G.HAND
    for side in (1, -1):
        L = np.linspace(-0.05, total, 12)
        pts = np.array([G.arm_point(max(l, 0.0), side) - (G.ARM_DIR * np.array([side, 1, 1]) * 0.05 if l < 0 else 0)
                        for l in L])
        r = np.array([G.arm_radius(max(l, 0.0)) for l in L]) + 0.03
        G.tube_along(pts, r, 8, "cage", "cage", part)
        pre = "Left" if side > 0 else "Right"
        hip, knee = G._bone(pre + "UpperLeg")
        ankle = G._bone(pre + "LowerLeg")[1]
        L2 = np.linspace(0, 1, 8)
        pts = np.array([hip + (knee - hip) * min(t * 2, 1) + (ankle - knee) * max(t * 2 - 1, 0) for t in L2])
        G.tube_along(pts, np.interp(L2, [0, 0.5, 1.0], [0.50, 0.24, 0.14]), 8, "cage", "cage", part)
    th = np.linspace(0.15, np.pi - 0.15, 7)
    ph = np.linspace(0, 2 * np.pi, 12, endpoint=False)
    H = G.HEAD_C + np.stack([np.sin(th)[:, None] * np.cos(ph)[None] * (G.HEAD_R[0] + 0.03),
                             np.sin(th)[:, None] * np.sin(ph)[None] * (G.HEAD_R[1] + 0.03),
                             np.cos(th)[:, None] * np.ones_like(ph)[None] * (G.HEAD_R[2] + 0.03)], -1)
    U, V = G.pattern_uv(H, list(range(12)) + [0], 0)
    G.add_grid(part, H, U, V, "cage", "cage", closed_u=True, outward=lambda c: c - G.HEAD_C)
    return G.part_to_template(part)


def outer_from_inner(inner_ob, garment_ob, name="Racing_Jacket_OuterCage", gap=0.025, reach=0.85):
    """Same topology as the inner cage; every vertex is pushed out along its normal
    until it sits `gap` outside the outermost garment surface (if the garment covers it)."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    bvh = BVHTree.FromObject(garment_ob, depsgraph)
    me = inner_ob.data.copy()
    me.name = name
    ob = bpy.data.objects.new(name, me)
    inner_ob.users_collection[0].objects.link(ob)
    moved = 0
    for v in me.vertices:
        n = v.normal.normalized()
        start = v.co + n * reach
        hit = bvh.ray_cast(start, -n, reach)
        if hit[0] is not None:
            d_out = (hit[0] - v.co).dot(n)
            if d_out > -0.02:
                v.co = v.co + n * (max(d_out, 0.0) + gap)
                moved += 1
    me.update()
    return ob, moved


def fit_official_outer_cage(template_outer, garment_ob, gap=0.025):
    """For the *official* Roblox template: shrink-wrap its OuterCage outward onto
    this jacket without changing vertex count/order/UVs. Apply manually after
    importing the template FBX (see docs)."""
    return outer_from_inner(template_outer, garment_ob, name=template_outer.name, gap=gap)


def export_fbx(path, objects, embed_textures=False):
    """FBX for Roblox Studio's 3D importer: 1 Blender unit = 1 stud.

    Studio applies the FBX node scale and reads the raw numbers as studs. A plain
    Blender export (metres, unit scale 1.0) writes a x100 node scale (metres -> FBX
    centimetres), and the jacket came into Studio 100x too big (297 studs wide).
    Exporting with the scene unit scale set to 0.01 writes node scale 1 and the raw
    vertex data in Blender units: the jacket came in at 2.975 studs (checked in
    Studio 0.750). The scene's own unit scale is restored afterwards."""
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objects:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    us = bpy.context.scene.unit_settings
    keep = us.scale_length
    us.scale_length = 0.01
    try:
        bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE", "MESH"},
                                 add_leaf_bones=False, bake_anim=False, use_mesh_modifiers=False,
                                 mesh_smooth_type="OFF", use_tspace=True,
                                 path_mode="COPY" if embed_textures else "STRIP",
                                 embed_textures=embed_textures,
                                 axis_forward="-Z", axis_up="Y", apply_unit_scale=True,
                                 apply_scale_options="FBX_SCALE_NONE", armature_nodetype="NULL")
    finally:
        us.scale_length = keep
