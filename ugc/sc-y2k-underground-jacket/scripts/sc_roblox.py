"""
Roblox Layered Clothing preparation for the SC jacket (bpy).

What this does (automatable parts):
  * joins the low-poly pieces into one MeshPart-ready object `SC_Jacket`
    with a single atlas material (one SurfaceAppearance in Roblox)
  * bakes ambient occlusion for the atlas
  * builds an R15-named armature and skins the jacket (<=4 influences/vertex)
  * builds `SC_Jacket_InnerCage` / `SC_Jacket_OuterCage` (same topology, the
    outer one pushed out to enclose the garment) and skins them
  * exports FBX

IMPORTANT — what this does NOT replace (see docs/ROBLOX_LAYERED_CLOTHING.md):
Roblox requires the cages to come from Roblox's official template files (their
vertex count / order / UVs must match). The cages generated here are *fitting
placeholders* built on a stand-in mannequin. Before upload, import the official
template, keep its InnerCage untouched, and fit its OuterCage to this jacket
(`fit_official_outer_cage()` automates the shrink-wrap part).
"""
from __future__ import annotations

import math

import bpy  # noqa: F401
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import sc_geometry as G

R15 = ["LowerTorso", "UpperTorso", "Head",
       "LeftUpperArm", "LeftLowerArm", "LeftHand",
       "RightUpperArm", "RightLowerArm", "RightHand",
       "LeftUpperLeg", "LeftLowerLeg", "LeftFoot",
       "RightUpperLeg", "RightLowerLeg", "RightFoot"]


def join_game_mesh(objs, coll, material):
    """Join GAME_* objects into a single mesh named SC_Jacket with one material."""
    for o in bpy.context.selected_objects:
        o.select_set(False)
    obs = list(objs)
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = "SC_Jacket"
    ob.data.name = "SC_Jacket"
    ob.data.materials.clear()
    ob.data.materials.append(material)
    for p in ob.data.polygons:
        p.material_index = 0
    # Merge coincident seam vertices again after joining (UV seams are kept per loop)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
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
    img = bpy.data.images.new("SC_AO_bake", res, res, alpha=False, float_buffer=False)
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

def bone_points():
    J = G.SHOULDER_JOINT
    D = G.ARM_DIR
    pts = {
        "LowerTorso": ((0, 0, 2.0), (0, 0, 2.45)),
        "UpperTorso": ((0, 0, 2.45), (0, 0, 4.10)),
        "Head": ((0, 0, 4.20), (0, 0, 5.30)),
    }
    for side, pre in ((1, "Left"), (-1, "Right")):  # wearer's left = +X
        s = np.array([side, 1, 1])
        j = J * s
        d = D * s
        pts[pre + "UpperArm"] = (tuple(j), tuple(j + d * G.UPPER_ARM))
        pts[pre + "LowerArm"] = (tuple(j + d * G.UPPER_ARM), tuple(j + d * (G.UPPER_ARM + G.FORE_ARM)))
        pts[pre + "Hand"] = (tuple(j + d * (G.UPPER_ARM + G.FORE_ARM)), tuple(j + d * (G.UPPER_ARM + G.FORE_ARM + G.HAND)))
        h = np.array([0.34 * side, 0, 2.0])
        pts[pre + "UpperLeg"] = (tuple(h), tuple(h + np.array([0, 0, -0.95])))
        pts[pre + "LowerLeg"] = (tuple(h + np.array([0, 0, -0.95])), tuple(h + np.array([0, 0, -1.85])))
        pts[pre + "Foot"] = (tuple(h + np.array([0, 0, -1.85])), tuple(h + np.array([0, -0.3, -2.0])))
    return pts


def build_armature(coll):
    arm = bpy.data.armatures.new("SC_R15_Rig")
    ob = bpy.data.objects.new("SC_R15_Rig", arm)
    coll.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.edit_bones
    root = eb.new("Root")
    root.head, root.tail = (0, 0, 0), (0, 0, 0.5)
    hrn = eb.new("HumanoidRootNode")
    hrn.head, hrn.tail = (0, 0, 2.0), (0, 0, 2.3)
    hrn.parent = root
    parents = {"LowerTorso": "HumanoidRootNode", "UpperTorso": "LowerTorso", "Head": "UpperTorso",
               "LeftUpperArm": "UpperTorso", "LeftLowerArm": "LeftUpperArm", "LeftHand": "LeftLowerArm",
               "RightUpperArm": "UpperTorso", "RightLowerArm": "RightUpperArm", "RightHand": "RightLowerArm",
               "LeftUpperLeg": "LowerTorso", "LeftLowerLeg": "LeftUpperLeg", "LeftFoot": "LeftLowerLeg",
               "RightUpperLeg": "LowerTorso", "RightLowerLeg": "RightUpperLeg", "RightFoot": "RightLowerLeg"}
    for name, (h, t) in bone_points().items():
        b = eb.new(name)
        b.head, b.tail = h, t
    for name, par in parents.items():
        eb[name].parent = eb[par]
    bpy.ops.object.mode_set(mode="OBJECT")
    return ob


def skin_weights(co):
    """Geometric skinning for a jacket vertex -> {bone: weight} (<= 3 influences)."""
    p = np.asarray(co)
    side = 1 if p[0] >= 0 else -1
    pre = "Left" if side > 0 else "Right"
    J = G.SHOULDER_JOINT * np.array([side, 1, 1])
    D = G.ARM_DIR * np.array([side, 1, 1])
    t = float(np.dot(p - J, D))
    radial = np.linalg.norm((p - J) - D * t)
    w = {}
    # how "arm-like" is this vertex: beyond the armhole and close to the arm axis
    on_arm = G.smoothstep(0.80, 1.02, abs(p[0])) if p[2] < 4.02 else 0.0
    on_arm *= float(radial < 0.75)
    a = on_arm * G.smoothstep(-0.05, 0.25, t)
    if a > 0:
        lower = G.smoothstep(G.UPPER_ARM - 0.15, G.UPPER_ARM + 0.15, t)
        hand = G.smoothstep(G.UPPER_ARM + G.FORE_ARM - 0.05, G.UPPER_ARM + G.FORE_ARM + 0.15, t)
        w[pre + "UpperArm"] = a * (1 - lower)
        w[pre + "LowerArm"] = a * lower * (1 - hand)
        if hand > 0:
            w[pre + "Hand"] = a * hand
    w["UpperTorso"] = 1 - a
    if p[2] > 4.55 and abs(p[0]) < 0.8:  # top of the hood follows the head a little
        h = 0.35 * G.smoothstep(4.55, 5.0, p[2])
        w["Head"] = h
        w["UpperTorso"] *= 1 - h
    tot = sum(w.values())
    return {k: v / tot for k, v in w.items() if v / tot > 1e-3}


def skin(ob, rig):
    for name in ["Root", "HumanoidRootNode"] + R15:
        if name not in ob.vertex_groups:
            ob.vertex_groups.new(name=name)
    for v in ob.data.vertices:
        for bone, wt in skin_weights(v.co).items():
            ob.vertex_groups[bone].add([v.index], wt, "REPLACE")
    ob.parent = rig
    mod = ob.modifiers.new("R15", "ARMATURE")
    mod.object = rig


def cage_weights_body(co):
    """Weights for full-body cage vertices (legs / head included)."""
    p = np.asarray(co)
    if p[2] < 2.05 and abs(p[0]) > 0.02:
        pre = "Left" if p[0] > 0 else "Right"
        if p[2] > 1.05:
            return {pre + "UpperLeg": 1.0}
        if p[2] > 0.15:
            return {pre + "LowerLeg": 1.0}
        return {pre + "Foot": 1.0}
    if p[2] < 2.45:
        return {"LowerTorso": 1.0}
    if p[2] > 4.25 and abs(p[0]) < 0.7:
        return {"Head": 1.0}
    return skin_weights(co)


# ------------------------------------------------------------------------------ cages

def build_inner_cage():
    """Placeholder inner cage: a low-res shell 0.02 outside the stand-in mannequin."""
    part = G.Part("SC_Jacket_InnerCage")
    cols = 16
    zs = np.linspace(2.0, 4.30, 10)
    P = np.zeros((len(zs), cols, 3))
    for j, z in enumerate(zs):
        a, b, n = G.torso_profile(z)
        ring = G.resample_ring(a + 0.02, b + 0.02, n, 0, cols)
        P[j, :, 0], P[j, :, 1], P[j, :, 2] = ring[:, 0], ring[:, 1], z
    U, V = G.pattern_uv(P, list(range(cols)) + [0], 0)
    G.add_grid(part, P, U, V, "cage", "cage", closed_u=True, outward=lambda c: np.array([c[0], c[1], 0]))
    for side in (1, -1):
        J = G.SHOULDER_JOINT * np.array([side, 1, 1])
        D = G.ARM_DIR * np.array([side, 1, 1])
        L = np.linspace(-0.05, G.UPPER_ARM + G.FORE_ARM + G.HAND, 10)
        r = np.interp(L, [-0.05, 0.0, 0.98, 1.88, 2.3], [0.2, 0.25, 0.23, 0.19, 0.08]) + 0.02
        G.tube_along(J + D * L[:, None], r, 8, "cage", "cage", part)
        hipJ = np.array([0.34 * side, 0, 2.05])
        L2 = np.linspace(0, 2.05, 8)
        G.tube_along(hipJ + np.array([0.03 * side, 0, -1]) * L2[:, None],
                     np.interp(L2, [0, 0.9, 1.9, 2.05], [0.34, 0.27, 0.22, 0.12]), 8, "cage", "cage", part)
    th = np.linspace(0.15, np.pi - 0.15, 7)
    ph = np.linspace(0, 2 * np.pi, 12, endpoint=False)
    H = G.HEAD_C + np.stack([np.sin(th)[:, None] * np.cos(ph)[None] * (G.HEAD_R[0] + 0.02),
                             np.sin(th)[:, None] * np.sin(ph)[None] * (G.HEAD_R[1] + 0.02),
                             np.cos(th)[:, None] * np.ones_like(ph)[None] * (G.HEAD_R[2] + 0.02)], -1)
    U, V = G.pattern_uv(H, list(range(12)) + [0], 0)
    G.add_grid(part, H, U, V, "cage", "cage", closed_u=True, outward=lambda c: c - G.HEAD_C)
    return part


def outer_from_inner(inner_ob, garment_ob, name="SC_Jacket_OuterCage", gap=0.035, reach=1.2):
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


def fit_official_outer_cage(template_outer, garment_ob, gap=0.03):
    """For the *official* Roblox template: shrink-wrap its OuterCage outward onto
    this jacket without changing vertex count/order/UVs. Apply manually after
    importing the template FBX (see docs)."""
    return outer_from_inner(template_outer, garment_ob, name=template_outer.name, gap=gap)


def export_fbx(path, objects):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objects:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE", "MESH"},
                             add_leaf_bones=False, bake_anim=False, use_mesh_modifiers=False,
                             mesh_smooth_type="OFF", use_tspace=True, path_mode="STRIP",
                             axis_forward="-Z", axis_up="Y", apply_unit_scale=True,
                             apply_scale_options="FBX_SCALE_NONE", armature_nodetype="NULL")
