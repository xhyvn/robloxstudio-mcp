"""SHADOW VELOCITY - Blender scene: garment object, material, R15 rig,
blocky reference mannequin, studio lighting, cameras, renders, FBX export."""
import math
import numpy as np
import bpy
import bmesh
from mathutils import Vector
from sv_params import *
from sv_geometry import sstep

# ------------------------------------------------------------------ R15 rig ---
# name, head, tail, parent   (blocky R15 rest pose, arms straight down)
R15_BONES = [
    ("HumanoidRootNode", (0, 0, 2.0), (0, 0, 2.25), None),
    ("LowerTorso", (0, 0, 2.0), (0, 0, 2.4), "HumanoidRootNode"),
    ("UpperTorso", (0, 0, 2.4), (0, 0, 4.0), "LowerTorso"),
    ("Head", (0, 0, 4.0), (0, 0, 5.2), "UpperTorso"),
    ("LeftUpperArm", (1.5, 0, 3.75), (1.5, 0, 3.1), "UpperTorso"),
    ("LeftLowerArm", (1.5, 0, 3.1), (1.5, 0, 2.3), "LeftUpperArm"),
    ("LeftHand", (1.5, 0, 2.3), (1.5, 0, 2.0), "LeftLowerArm"),
    ("RightUpperArm", (-1.5, 0, 3.75), (-1.5, 0, 3.1), "UpperTorso"),
    ("RightLowerArm", (-1.5, 0, 3.1), (-1.5, 0, 2.3), "RightUpperArm"),
    ("RightHand", (-1.5, 0, 2.3), (-1.5, 0, 2.0), "RightLowerArm"),
    ("LeftUpperLeg", (0.5, 0, 2.0), (0.5, 0, 1.1), "LowerTorso"),
    ("LeftLowerLeg", (0.5, 0, 1.1), (0.5, 0, 0.3), "LeftUpperLeg"),
    ("LeftFoot", (0.5, 0, 0.3), (0.5, -0.3, 0.0), "LeftLowerLeg"),
    ("RightUpperLeg", (-0.5, 0, 2.0), (-0.5, 0, 1.1), "LowerTorso"),
    ("RightLowerLeg", (-0.5, 0, 1.1), (-0.5, 0, 0.3), "RightUpperLeg"),
    ("RightFoot", (-0.5, 0, 0.3), (-0.5, -0.3, 0.0), "RightLowerLeg"),
]

# blocky R15 body parts: bone, center, size
R15_PARTS = [
    ("UpperTorso", (0, 0, 3.2), (2, 1, 1.6)),
    ("LowerTorso", (0, 0, 2.2), (2, 1, 0.4)),
    ("LeftUpperArm", (1.5, 0, 3.55), (1, 1, 0.9)),
    ("LeftLowerArm", (1.5, 0, 2.7), (1, 1, 0.8)),
    ("LeftHand", (1.5, 0, 2.15), (1, 1, 0.3)),
    ("RightUpperArm", (-1.5, 0, 3.55), (1, 1, 0.9)),
    ("RightLowerArm", (-1.5, 0, 2.7), (1, 1, 0.8)),
    ("RightHand", (-1.5, 0, 2.15), (1, 1, 0.3)),
    ("LeftUpperLeg", (0.5, 0, 1.55), (1, 1, 0.9)),
    ("LeftLowerLeg", (0.5, 0, 0.7), (1, 1, 0.8)),
    ("LeftFoot", (0.5, 0, 0.15), (1, 1, 0.3)),
    ("RightUpperLeg", (-0.5, 0, 1.55), (1, 1, 0.9)),
    ("RightLowerLeg", (-0.5, 0, 0.7), (1, 1, 0.8)),
    ("RightFoot", (-0.5, 0, 0.15), (1, 1, 0.3)),
]


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = 'METRIC'
    sc.unit_settings.scale_length = 1.0


def new_collection(name):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


def _use_nodes(idblock):
    try:
        idblock.use_nodes = True
    except Exception:
        pass


# --------------------------------------------------------------- garment ------
def make_shirt(sol, coll, panels):
    me = bpy.data.meshes.new(NAME)
    me.from_pydata(sol["verts"].tolist(), [], [list(f) for f in sol["faces"]])
    uvl = me.uv_layers.new(name="UVMap")
    uvl.data.foreach_set("uv", np.concatenate([np.asarray(u, np.float32) for u in sol["uvs"]]).ravel())
    me.shade_smooth()
    sset = {tuple(sorted(p)) for p in sol["sharp"]}
    attr = me.attributes.new("sharp_edge", 'BOOLEAN', 'EDGE')
    attr.data.foreach_set("value", [tuple(sorted(e.vertices)) in sset for e in me.edges])
    pa = me.attributes.new("sv_panel", 'INT', 'FACE')
    pa.data.foreach_set("value", [int(panels[s]) if k < 2 else -1 for k, s in zip(sol["kind"], sol["src"])])
    me.update()
    ob = bpy.data.objects.new(NAME, me)
    coll.objects.link(ob)
    return ob


def skin_weights(P0):
    """Smooth R15 weights from the design position (<=4 influences/vertex)."""
    X, Y, Z = P0.T
    ax = np.abs(X)
    arm = sstep(0.98, 1.42, ax)
    lower_arm = arm * 0.22 * (1 - sstep(2.98, 3.30, Z))
    upper_arm = arm - lower_arm
    torso = 1 - arm
    lower_torso = torso * 0.35 * (1 - sstep(2.14, 2.62, Z))
    upper_torso = torso - lower_torso
    side = np.where(X >= 0, "Left", "Right")
    return dict(UpperTorso=upper_torso, LowerTorso=lower_torso,
                UpperArm=upper_arm, LowerArm=lower_arm, side=side)


def assign_weights(ob, P0):
    w = skin_weights(P0)
    groups = {n: ob.vertex_groups.new(name=n) for n, *_ in R15_BONES if "Leg" not in n and "Foot" not in n
              and n not in ("Head", "HumanoidRootNode") and "Hand" not in n}
    for i in range(len(P0)):
        s = w["side"][i]
        for key, bone in (("UpperTorso", "UpperTorso"), ("LowerTorso", "LowerTorso"),
                          ("UpperArm", s + "UpperArm"), ("LowerArm", s + "LowerArm")):
            val = float(w[key][i])
            if val > 1e-4:
                groups[bone].add([i], val, 'REPLACE')


# ------------------------------------------------------------------- rig --------
def make_rig(coll):
    arm = bpy.data.armatures.new("SV_R15_Rig")
    ob = bpy.data.objects.new("SV_R15_Rig", arm)
    coll.objects.link(ob)
    arm.display_type = 'STICK'
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    eb = {}
    for name, head, tail, parent in R15_BONES:
        b = arm.edit_bones.new(name)
        b.head, b.tail = head, tail
        if parent:
            b.parent = eb[parent]
            b.use_connect = False
        eb[name] = b
    bpy.ops.object.mode_set(mode='OBJECT')
    ob.show_in_front = True
    return ob


def bind(mesh_ob, rig):
    mesh_ob.parent = rig
    mod = mesh_ob.modifiers.new("R15_Skin", 'ARMATURE')
    mod.object = rig


def set_pose(rig, pose):
    for pb in rig.pose.bones:
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler = [math.radians(a) for a in pose.get(pb.name, (0, 0, 0))]
    bpy.context.view_layer.update()


# -------------------------------------------------------------- mannequin -------
def _part_bm(center, size, bevel):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0] + center[0], v.co.y * size[1] + center[1], v.co.z * size[2] + center[2]))
    bmesh.ops.bevel(bm, geom=list(bm.edges) + list(bm.verts), offset=bevel, segments=3,
                    profile=0.5, affect='EDGES', clamp_overlap=True)
    return bm


def _head_bm():
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=40, radius1=0.6, radius2=0.6, depth=1.2)
    rim = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-6
           and abs(abs(e.verts[0].co.z) - 0.6) < 1e-6]
    bmesh.ops.bevel(bm, geom=rim, offset=0.2, segments=5, profile=0.5, affect='EDGES', clamp_overlap=True)
    for v in bm.verts:
        v.co.z += 4.6
    return bm


def make_mannequin(coll, mat):
    verts, faces, groups, sharp_faces = [], [], [], []
    parts = [("Head", None, None)] + [(b, c, s) for b, c, s in R15_PARTS]
    for bone, c, s in parts:
        bm = _head_bm() if bone == "Head" else _part_bm(c, s, 0.035 if "Torso" not in bone else 0.025)
        bm.verts.index_update()
        off = len(verts)
        verts += [tuple(v.co) for v in bm.verts]
        for f in bm.faces:
            faces.append([v.index + off for v in f.verts])
            sharp_faces.append(f.calc_area() > (0.04 if bone != "Head" else 0.5))
        groups.append((bone, off, len(verts)))
        bm.free()
    me = bpy.data.meshes.new("SV_Mannequin_R15_Blocky")
    me.from_pydata(verts, [], faces)
    me.shade_smooth()
    # flat main faces, smooth bevels
    sharp_e = set()
    for f, flat in zip(faces, sharp_faces):
        if flat:
            for i in range(len(f)):
                sharp_e.add(tuple(sorted((f[i], f[(i + 1) % len(f)]))))
    attr = me.attributes.new("sharp_edge", 'BOOLEAN', 'EDGE')
    attr.data.foreach_set("value", [tuple(sorted(e.vertices)) in sharp_e for e in me.edges])
    me.materials.append(mat)
    ob = bpy.data.objects.new("SV_Mannequin_R15_Blocky", me)
    coll.objects.link(ob)
    for bone, a, b in groups:
        vg = ob.vertex_groups.new(name=bone)
        vg.add(list(range(a, b)), 1.0, 'REPLACE')
    return ob


# -------------------------------------------------------------- materials -------
def make_shirt_material(tex):
    mat = bpy.data.materials.new("M_ShadowVelocity_Shirt")
    _use_nodes(mat)
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
    bsdf.location, out.location = (300, 0), (600, 0)

    def img(key, noncolor, y):
        n = nt.nodes.new('ShaderNodeTexImage')
        n.name = n.label = "SV_" + key
        n.image = bpy.data.images.load(tex[key], check_existing=True)
        n.image.name = "ShadowVelocity_" + key
        if noncolor:
            n.image.colorspace_settings.name = 'Non-Color'
        n.location = (-500, y)
        return n

    c = img("BaseColor", False, 300)
    m = img("Metalness", True, 40)
    r = img("Roughness", True, -220)
    nrm = img("Normal", True, -480)
    nm = nt.nodes.new('ShaderNodeNormalMap')
    nm.space = 'TANGENT'
    nm.uv_map = "UVMap"
    nm.location = (0, -480)
    nt.links.new(c.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(m.outputs["Color"], bsdf.inputs["Metallic"])
    nt.links.new(r.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(nrm.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def swap_textures(tex):
    for key, path in tex.items():
        im = bpy.data.images.get("ShadowVelocity_" + key)
        if im:
            im.filepath = path
            im.reload()


def simple_material(name, rgb, rough):
    mat = bpy.data.materials.new(name)
    _use_nodes(mat)
    bsdf = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Roughness"].default_value = rough
    return mat


# ----------------------------------------------------------- studio ------------
def look_at(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


def add_light(coll, name, loc, target, power, size, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, 'AREA')
    ld.energy = power
    ld.size = size
    ld.color = color
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    look_at(ob, target)
    coll.objects.link(ob)
    return ob


def add_camera(coll, name, loc, target, lens):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_start = 0.1
    ob = bpy.data.objects.new(name, cd)
    ob.location = loc
    look_at(ob, target)
    coll.objects.link(ob)
    return ob


def setup_studio(light_coll, cam_coll):
    sc = bpy.context.scene
    world = bpy.data.worlds.new("SV_Studio")
    _use_nodes(world)
    bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs["Color"].default_value = (0.045, 0.047, 0.055, 1)
    bg.inputs["Strength"].default_value = 1.0
    sc.world = world
    T = (0, 0, 3.1)
    rig = bpy.data.objects.new("LGT_Rig_FollowsCamera", None)
    light_coll.objects.link(rig)
    add_light(light_coll, "LGT_Key", (-7.5, -7.0, 8.0), T, 3000, 4.0, (1.0, 0.98, 0.95))
    add_light(light_coll, "LGT_Fill", (8.0, -6.5, 3.5), T, 520, 7.0, (0.92, 0.95, 1.0))
    add_light(light_coll, "LGT_Rim_L", (-6.0, 7.5, 7.0), T, 2200, 3.0, (0.9, 0.94, 1.0))
    add_light(light_coll, "LGT_Rim_R", (6.0, 7.5, 7.0), T, 2200, 3.0, (0.9, 0.94, 1.0))
    add_light(light_coll, "LGT_Top", (0.0, 0.0, 12.0), T, 700, 6.0)
    for ob in light_coll.objects:
        if ob.type == 'LIGHT':
            ob.parent = rig
    pm = bpy.data.meshes.new("SV_ShadowCatcher")
    s = 30
    pm.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    floor = bpy.data.objects.new("SV_ShadowCatcher", pm)
    floor.is_shadow_catcher = True
    light_coll.objects.link(floor)

    cams = dict(
        CAM_Front=((0, -14, 3.9), (0, 0, 3.1), 102),
        CAM_Back=((0, 14, 3.9), (0, 0, 3.1), 102),
        CAM_Side=((9.6, -2.6, 4.2), (0.55, 0, 3.12), 95),
        CAM_Hero=((-8.6, -11.0, 6.8), (0, 0, 3.05), 105),
        CAM_Avatar_Front=((-6.8, -13.5, 4.6), (0, 0, 2.6), 72),
        CAM_Avatar_Back=((6.8, 13.5, 4.6), (0, 0, 2.6), 72),
        CAM_Detail_Emblem=((0.25, -4.3, 3.45), (0, -0.66, 3.22), 85),
        CAM_Detail_SidePanel=((2.1, -3.9, 1.95), (0.62, -0.66, 2.50), 85),
        CAM_Detail_LayeredSleeve=((4.1, -3.6, 2.45), (1.72, -0.58, 3.08), 85),
        CAM_Detail_BackYoke=((-1.6, 4.3, 6.0), (-0.45, 0.45, 3.92), 85),
    )
    for name, (loc, tgt, lens) in cams.items():
        add_camera(cam_coll, name, loc, tgt, lens)
    return floor


def render_settings(samples):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.02
    sc.cycles.use_denoising = True
    try:
        sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    sc.view_settings.view_transform = 'AgX'
    for look in ('AgX - Medium High Contrast', 'Medium High Contrast'):
        try:
            sc.view_settings.look = look
            break
        except Exception:
            continue


def render(cam_name, path, res, samples, visible):
    sc = bpy.context.scene
    render_settings(samples)
    for ob in bpy.data.objects:
        if ob.type == 'MESH':
            ob.hide_render = ob.name not in visible
    sc.camera = bpy.data.objects[cam_name]
    # rotate the light rig so the key/fill/rim layout is relative to the camera
    c = sc.camera.location
    bpy.data.objects["LGT_Rig_FollowsCamera"].rotation_euler.z = math.atan2(c.y, c.x) + math.pi / 2
    bpy.context.view_layer.update()
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


# ------------------------------------------------------------------ export -------
def export_fbx(path, shirt, rig):
    bpy.ops.object.select_all(action='DESELECT')
    shirt.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.export_scene.fbx(
        filepath=path, use_selection=True, object_types={'ARMATURE', 'MESH'},
        use_mesh_modifiers=True, mesh_smooth_type='FACE', use_tspace=True, use_triangles=True,
        add_leaf_bones=False, armature_nodetype='NULL', use_armature_deform_only=False,
        bake_anim=False, axis_forward='-Z', axis_up='Y', apply_scale_options='FBX_SCALE_ALL',
        path_mode='COPY', embed_textures=True)
