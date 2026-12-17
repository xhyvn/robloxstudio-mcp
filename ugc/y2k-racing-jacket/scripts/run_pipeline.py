"""
Y2K Racing Cropped Jacket (burgundy / black / off-white) for Roblox Layered Clothing.
End-to-end build: geometry -> UV atlas -> textures -> Blender scene -> AO bake ->
Roblox textures -> R15 rig/skin -> cages -> FBX -> renders -> .blend -> deliverables

Usage (either works):
    blender -b -P scripts/run_pipeline.py -- --out build
    python  scripts/run_pipeline.py --out build          # with `pip install bpy pillow`

Deliverables written to --out:
    Racing_Jacket.blend, Racing_Jacket.fbx, Racing_Jacket_BaseColor.png,
    Racing_Jacket_Normal.png, Racing_Jacket_Roughness.png (+ _Metalness.png),
    Racing_Jacket_UV.png, Racing_Jacket_Preview.png, Roblox_Import_Guide.txt

Options:
    --res 2048|4096       master texture resolution (default 2048)
    --samples N           Cycles samples for renders (default 64)
    --render-res N        render size in px (default 1400)
    --skip-renders        build everything except the beauty renders
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# --variant men|women must be known before rj_geometry loads (module constants)
if "--variant" in sys.argv:
    os.environ["RJ_VARIANT"] = sys.argv[sys.argv.index("--variant") + 1]

import bpy  # noqa: E402,F401
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

import rj_blender as B  # noqa: E402
import rj_geometry as G  # noqa: E402
import rj_layout as LY  # noqa: E402
import rj_roblox as R  # noqa: E402
import rj_textures as T  # noqa: E402
if G.TEE:  # layered tee: own painter and colourway, same pipeline
    import rj_tee_textures as T  # noqa: E402,F811

NAME = {"women": "Racing_Jacket", "men": "Racing_Jacket_Men",
        "men_open": "Racing_Jacket_Men_Open", "men_tee": "Layered_Tee_Men"}[G.VARIANT]  # deliverable file names
ROBLOX_TEX = 1024  # see docs: upload size used for the Roblox SurfaceAppearance maps


def log(*a):
    print("[RJ]", *a, flush=True)


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--out", default=os.path.join(HERE, "..", "build"))
    p.add_argument("--res", type=int, default=2048)
    p.add_argument("--samples", type=int, default=64)
    p.add_argument("--render-res", type=int, default=1400)
    p.add_argument("--skip-renders", action="store_true")
    p.add_argument("--colorways", default=",".join(T.COLORWAYS))
    p.add_argument("--variant", default="women", choices=("women", "men", "men_open", "men_tee"),
                   help="women: cropped (default); men: hip-length, straight sleeves; "
                        "men_open: the men's cut worn unzipped; "
                        "men_tee: layered black tee over a white long sleeve")
    return p.parse_args(argv)


def tex_paths(d):
    return {k: os.path.join(d, k + ".png") for k in ("basecolor", "roughness", "metalness", "normal")}


def make_roblox_textures(src_dir, ao_path, dst_dir, size=ROBLOX_TEX, swatches=None, res=2048, master_dir=None):
    os.makedirs(dst_dir, exist_ok=True)
    ao = np.asarray(Image.open(ao_path).convert("L").resize((res, res), Image.LANCZOS), np.float32) / 255.0
    if swatches:  # solid swatch cells share UV space -> no AO there
        for x0, y0, x1, y1 in swatches.values():
            ao[int((1 - y1) * res):int((1 - y0) * res), int(x0 * res):int(x1 * res)] = 1.0
    h = np.asarray(Image.open(os.path.join(src_dir, "height.png")).convert("L"), np.float32) / 255.0
    cav = np.clip(1.0 - 0.6 * np.clip(0.5 - h, 0, 1), 0.6, 1.0)
    ao_final = np.clip(ao, 0, 1) * cav
    Image.fromarray((ao_final * 255).astype(np.uint8)).save(os.path.join(src_dir, "ao.png"))
    col = np.asarray(Image.open(os.path.join(src_dir, "basecolor.png")).convert("RGB"), np.float32) / 255.0
    # Roblox has no AO slot: multiply a softened AO into the colour map
    col = col * (0.25 + 0.75 * ao_final)[..., None]
    out = {
        "Racing_Jacket_ColorMap.png": Image.fromarray((np.clip(col, 0, 1) * 255).astype(np.uint8)),
        "Racing_Jacket_NormalMap.png": Image.open(os.path.join(src_dir, "normal.png")),
        "Racing_Jacket_RoughnessMap.png": Image.open(os.path.join(src_dir, "roughness.png")),
        "Racing_Jacket_MetalnessMap.png": Image.open(os.path.join(src_dir, "metalness.png")),
    }
    paths = {}
    for name, im in out.items():
        p = os.path.join(dst_dir, name)
        im.resize((size, size), Image.LANCZOS).save(p, optimize=True)
        paths[name] = p
    if master_dir:  # full-resolution deliverables (same maps, AO in the colour map)
        for name, dname in (("Racing_Jacket_ColorMap.png", NAME + "_BaseColor.png"),
                            ("Racing_Jacket_NormalMap.png", NAME + "_Normal.png"),
                            ("Racing_Jacket_RoughnessMap.png", NAME + "_Roughness.png"),
                            ("Racing_Jacket_MetalnessMap.png", NAME + "_Metalness.png")):
            out[name].save(os.path.join(master_dir, dname), optimize=True)
    return {"basecolor": paths["Racing_Jacket_ColorMap.png"], "normal": paths["Racing_Jacket_NormalMap.png"],
            "roughness": paths["Racing_Jacket_RoughnessMap.png"], "metalness": paths["Racing_Jacket_MetalnessMap.png"]}


def uv_preview(parts_game, layout, basecolor, path, res=2048):
    base = Image.open(basecolor).convert("RGB").resize((res, res))
    base = Image.blend(base, Image.new("RGB", (res, res), (40, 40, 44)), 0.15)
    d = ImageDraw.Draw(base)
    colors = {"front": (255, 120, 120), "back": (255, 190, 90), "sleeve_L": (120, 220, 255),
              "sleeve_R": (120, 255, 190), "patch_check": (220, 140, 255), "strap_L": (170, 120, 230),
              "strap_R": (170, 120, 230), "cuff_L": (255, 255, 140), "cuff_R": (255, 255, 140),
              "zipper": (200, 200, 200), "facing_L": (255, 160, 200), "facing_R": (255, 160, 200)}
    for p in parts_game.values():
        for isl, uvs in zip(p.islands, p.uvs):
            pts = [LY.phys_to_uv(layout, isl, u, v) for u, v in uvs]
            pts = [(u * res, (1 - v) * res) for u, v in pts]
            d.line(pts + [pts[0]], fill=colors.get(isl, (235, 235, 235)), width=1)
    for name, I in layout["islands"].items():
        x0, y0, x1, y1 = I["rect"]
        d.text((x0 * res + 6, (1 - y1) * res + 4), name, fill=(255, 255, 255))
    base.save(path)


SHOTS = [  # name, turntable deg, cam loc, target, lens  (positions in design units)
    ("01_front", 0, (0, -13.5, 3.6), (0, 0, 3.45), 98),
    ("02_back", 180, (0, -13.5, 3.6), (0, 0, 3.45), 98),
    ("03_left_side", -90, (0, -13.5, 3.6), (0, 0, 3.45), 98),
    ("04_right_side", 90, (0, -13.5, 3.6), (0, 0, 3.45), 98),
    ("05_45_front", -45, (0, -13.5, 4.3), (0, 0, 3.4), 96),
    ("06_closeup_embroidery", 0, (-0.1, -5.4, 3.9), (0.0, -0.6, 3.6), 100),
    ("07_closeup_zipper_collar", -22, (0.3, -4.4, 4.5), (0.0, -0.45, 4.0), 115),
    ("08_closeup_sleeve", -78, (1.0, -6.0, 3.75), (0.05, -1.15, 3.2), 105),
    ("08b_closeup_checker_varsity", 0, (0, -5.2, 3.15), (0, -0.62, 2.95), 100),
]
if G.MEN:  # longer body: frame the full views lower and a little wider
    _full = {"01_front", "02_back", "03_left_side", "04_right_side"}
    SHOTS = [(n, r, (0, -13.5, 3.35), (0, 0, 3.2), 80) if n in _full else
             (n, r, (0, -13.5, 4.1), (0, 0, 3.15), 80) if n == "05_45_front" else
             (n, r, c, t, l) for n, r, c, t, l in SHOTS]
    SHOTS.append(("08c_closeup_hem_waistband", -20, (0.4, -5.6, 2.55), (0.1, -0.6, 2.25), 100))
if G.TEE:
    SHOTS = [s for s in SHOTS if s[0] in ("01_front", "02_back", "03_left_side", "04_right_side", "05_45_front")]
    SHOTS += [
        ("06_closeup_chest_print", 0, (0.0, -6.2, 3.55), (0.0, -0.6, 3.40), 100),
        ("06b_closeup_back_print", 180, (0.0, -6.4, 3.45), (0.0, -0.6, 3.30), 100),
        ("07_closeup_neckline", -22, (0.3, -4.4, 4.45), (0.0, -0.45, 4.05), 115),
        ("08_closeup_sleeve_layers", -78, (1.0, -6.0, 3.15), (0.05, -1.15, 2.85), 100),
        ("08c_closeup_hem_layers", -20, (0.4, -5.6, 2.40), (0.1, -0.6, 2.10), 100),
    ]


def main():
    a = args()
    out = os.path.abspath(a.out)
    t0 = time.time()
    dirs = {k: os.path.join(out, k) for k in ("fbx", "textures", "renders", "uv")}
    for d in dirs.values():
        os.makedirs(d, exist_ok=True)
    cws = a.colorways.split(",")

    # PHASE 2-4: geometry + UV atlas ------------------------------------------------
    log("building geometry")
    parts = {lod: G.build_all(lod) for lod in ("hero", "game")}
    layout = LY.make_layout([parts["hero"], parts["game"]])
    stats = {lod: {k: p.tris() for k, p in ps.items()} for lod, ps in parts.items()}
    log("game tris", sum(stats["game"].values()), "hero tris", sum(stats["hero"].values()))

    # PHASE 5-6: textures -------------------------------------------------------------
    for cw in cws:
        log("painting", cw)
        layout = T.paint(cw, layout, parts["hero"], parts["game"], a.res, os.path.join(dirs["textures"], cw))
    LY.save(layout, os.path.join(dirs["uv"], "uv_layout.json"))
    uv_preview(parts["game"], layout, os.path.join(dirs["textures"], cws[0], "basecolor.png"),
               os.path.join(out, NAME + "_UV.png"))

    # Blender scene ----------------------------------------------------------------------
    log("building Blender scene")
    B.reset_scene()
    objs = B.build_garment(layout, parts)
    mats = sorted({m for p in parts["hero"].values() for m in p.mats}) + ["inside"]
    B.setup_texture_material(mats, tex_paths(os.path.join(dirs["textures"], cws[0])), layout=layout)
    ref = B.collection(B.REF_COLL)
    man = B.part_to_object(G.build_mannequin(), layout, ref, merge=False)
    man.data.materials.clear()
    man.data.materials.append(B.setup_flat_material("avatar_stand_in", (0.16, 0.165, 0.18), 0.6))

    # PHASE 7: Roblox mesh, AO, rig, cages -------------------------------------------------
    log("joining game mesh + baking AO")
    game_coll = bpy.data.collections[B.GAME_COLL]
    rb_mat = R.atlas_material("RJ_Roblox_Atlas", tex_paths(os.path.join(dirs["textures"], cws[0])))
    jacket = R.join_game_mesh(list(objs["game"].values()), game_coll, rb_mat)
    game_tris = len(jacket.data.polygons)
    ao_path = os.path.join(dirs["textures"], "ao_baked_2048.png")
    B.studio()  # world for AO
    bpy.context.scene.world.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
    hide = [bpy.data.collections[B.HERO_COLL], ref, bpy.data.collections[B.STUDIO_COLL]]
    for c in hide:
        c.hide_render = True
    R.bake_ao(jacket, ao_path, res=a.res, samples=96 if a.res <= 2048 else 64)
    for c in hide:
        c.hide_render = False
    bpy.context.scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.012, 0.012, 0.014, 1)

    roblox_tex = {}
    for cw in cws:
        roblox_tex[cw] = make_roblox_textures(os.path.join(dirs["textures"], cw), ao_path,
                                              os.path.join(dirs["textures"], cw, "roblox_%d" % ROBLOX_TEX),
                                              swatches=layout["swatches"], res=a.res,
                                              master_dir=out if cw == cws[0] else None)
    for n in ("basecolor", "roughness", "metalness", "normal"):
        img = rb_mat.node_tree.nodes[n].image
        img.filepath = roblox_tex[cws[0]][n]
        img.reload()

    log("rig + cages")
    rig = R.build_armature(game_coll)
    R.skin(jacket, rig)
    cage_part = R.build_inner_cage()
    inner = B.part_to_object(cage_part, layout, game_coll, merge=True, smooth=False)
    inner.data.materials.clear()
    outer, moved = R.outer_from_inner(inner, jacket)
    for cage in (inner, outer):
        for name in ["Root", "HumanoidRootNode"] + R.R15:
            cage.vertex_groups.new(name=name)
        for v in cage.data.vertices:
            for bone, wt in R.cage_weights_body(v.co).items():
                cage.vertex_groups[bone].add([v.index], wt, "REPLACE")
        cage.parent = rig
        m = cage.modifiers.new("R15", "ARMATURE")
        m.object = rig
        cage.display_type = "WIRE"
        cage.hide_render = True
    log("outer cage verts moved:", moved, "/", len(outer.data.vertices))
    fbx = os.path.join(out, NAME + ".fbx")
    R.export_fbx(fbx, [rig, jacket, inner, outer], embed_textures=True)
    hero_fbx = os.path.join(dirs["fbx"], NAME + "_Hero_Components.fbx")
    hero_objs = list(bpy.data.collections[B.HERO_COLL].objects)
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in hero_objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = hero_objs[0]
    bpy.ops.export_scene.fbx(filepath=hero_fbx, use_selection=True, object_types={"MESH"},
                             use_mesh_modifiers=True, path_mode="STRIP", axis_forward="-Z", axis_up="Y")

    # validation report -------------------------------------------------------------------
    report = validate(jacket, inner, outer, rig, stats, layout, game_tris)
    with open(os.path.join(out, "validation_report.json"), "w") as f:
        json.dump(report, f, indent=2)
    log("validation", json.dumps(report["summary"]))

    # PHASE 9: renders -------------------------------------------------------------------
    pivot = bpy.data.objects.new("RJ_Turntable", None)
    shot_files = []
    bpy.context.scene.collection.objects.link(pivot)
    for o in list(bpy.data.collections[B.HERO_COLL].objects) + list(ref.objects):
        o.parent = pivot
    for o in (jacket, inner, outer):
        pass
    rig.parent = pivot
    cam = B.camera("RJ_Camera", tuple(G.to_template((0, -13.5, 3.6))), tuple(G.to_template((0, 0, 3.5))), 80)
    B.render_settings(a.render_res, a.samples)
    bpy.context.scene.render.image_settings.file_format = "JPEG"
    bpy.context.scene.render.image_settings.quality = 93

    def shoot(name, rot, loc, tgt, lens, folder):
        loc, tgt = tuple(G.to_template(loc)), tuple(G.to_template(tgt))
        pivot.rotation_euler[2] = math.radians(rot)
        cam.location = loc
        cam.data.lens = lens
        cam.rotation_euler = (B.Vector(tgt) - B.Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        B.render(cam, os.path.join(folder, name + ".jpg"))
        shot_files.append(os.path.join(folder, name + ".jpg"))

    blend_path = os.path.join(out, NAME + ".blend")
    if not a.skip_renders:
        ref.hide_render = True
        game_coll.hide_render = True
        for i, cw in enumerate(cws):
            folder = os.path.join(dirs["renders"], cw)
            os.makedirs(folder, exist_ok=True)
            if i > 0:
                swap_colorway(os.path.join(dirs["textures"], cw))
            shots = SHOTS if i == 0 else [s for s in SHOTS if s[0] in ("01_front", "02_back", "05_45_front")]
            for s in shots:
                log("render", cw, s[0], "%.0fs" % (time.time() - t0))
                shoot(*s, folder)
        swap_colorway(os.path.join(dirs["textures"], cws[0]))
        # Roblox fitting preview: low-poly game mesh (Roblox textures) on the stand-in avatar
        folder = os.path.join(dirs["renders"], cws[0])
        bpy.data.collections[B.HERO_COLL].hide_render = True
        ref.hide_render = False
        game_coll.hide_render = False
        jacket.parent = pivot
        log("render fitting previews")
        cyc = bpy.data.objects["Cyclorama"]
        floor_z = cyc.location.z
        cyc.location.z = G.TEMPLATE_BONES["LeftFoot"][0][2] - 0.053  # floor under the template feet
        shoot("09_r15_avatar_wearing_front", -28, (0, -19.5, 2.3), (0, 0, 1.53), 72, folder)
        shoot("09b_r15_avatar_wearing_back", 152, (0, -19.5, 2.3), (0, 0, 1.53), 72, folder)
        cyc.location.z = floor_z
        bpy.data.collections[B.HERO_COLL].hide_render = False
        game_coll.hide_render = True
    # leave the file in a friendly state
    pivot.rotation_euler[2] = 0
    bpy.context.scene.camera = cam
    bpy.context.scene.render.image_settings.file_format = "PNG"
    for img in bpy.data.images:
        if img.filepath:
            try:
                img.filepath = bpy.path.relpath(img.filepath, start=out)
            except ValueError:
                pass
    bpy.ops.wm.save_as_mainfile(filepath=blend_path, relative_remap=True, compress=True)
    log("saved", blend_path)
    if shot_files:
        preview_sheet(shot_files, os.path.join(out, NAME + "_Preview.png"))
    guide = os.path.join(HERE, "..", "docs", "Roblox_Import_Guide.txt")
    if os.path.isfile(guide):
        shutil.copy(guide, os.path.join(out, "Roblox_Import_Guide.txt"))
    log("done, total %.0fs" % (time.time() - t0))


def preview_sheet(files, path, cell=720):
    """Racing_Jacket_Preview.png: every render on one neutral sheet."""
    ims = [Image.open(f).convert("RGB") for f in files]
    cols = 4
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell, rows * cell), (22, 22, 24))
    for i, im in enumerate(ims):
        sheet.paste(im.resize((cell, cell), Image.LANCZOS), ((i % cols) * cell, (i // cols) * cell))
    sheet.save(path, optimize=True)


def swap_colorway(tex_dir):
    p = tex_paths(tex_dir)
    for m in bpy.data.materials:
        if not m.name.startswith("RJ_") or not m.use_nodes:
            continue
        nodes = m.node_tree.nodes
        for node_name, key in (("BaseColor", "basecolor"), ("Roughness", "roughness"),
                               ("Metalness", "metalness"), ("Normal", "normal")):
            n = nodes.get(node_name)
            if n is not None and n.image is not None:
                n.image = bpy.data.images.load(p[key], check_existing=True)
                if key != "basecolor":
                    n.image.colorspace_settings.name = "Non-Color"


def validate(jacket, inner, outer, rig, stats, layout, game_tris):
    me = jacket.data
    # influences per vertex
    max_inf = max((sum(1 for g in v.groups if g.weight > 1e-4) for v in me.vertices), default=0)
    unweighted = sum(1 for v in me.vertices if not any(g.weight > 1e-4 for g in v.groups))
    # UV bounds
    uvs = np.zeros(len(me.loops) * 2)
    me.uv_layers.active.data.foreach_get("uv", uvs)
    uvs = uvs.reshape(-1, 2)
    # cage topology match
    topo = len(inner.data.vertices) == len(outer.data.vertices) and len(inner.data.polygons) == len(outer.data.polygons)
    # garment inside outer cage? sample: fraction of jacket verts with a cage face outside them
    import mathutils
    bvh = mathutils.bvhtree.BVHTree.FromObject(outer, bpy.context.evaluated_depsgraph_get())
    bones = [b.name for b in rig.data.bones]
    dims = jacket.dimensions
    return {
        "summary": {
            "game_mesh_triangles": game_tris,
            "game_mesh_vertices": len(me.vertices),
            "max_bone_influences_per_vertex": max_inf,
            "unweighted_vertices": unweighted,
            "uv_in_0_1": bool(uvs.min() >= 0 and uvs.max() <= 1),
            "cage_topology_match": topo,
            "bounding_box_studs": [round(dims.x, 3), round(dims.y, 3), round(dims.z, 3)],
            "texture_atlas_texel_scale_uv_per_stud": round(layout["texel_scale"] / G.KS, 4),
        },
        "bones": bones,
        "triangles_by_piece_game": stats["game"],
        "triangles_by_piece_hero": stats["hero"],
        "fit": {
            "avatar": "Roblox official layered-clothing template (Combined-Template / Clothing_Cage_Template) joint positions and body proportions",
            "design_to_template_scale": G.KS,
            "rig_bones_at_template_joints": True,
        },
        "unverified_against_official_roblox_docs": [
            "triangle budget for layered clothing",
            "texture size limit",
            "cages in this FBX are placeholders; the official cages are fitted by scripts/fit_official_cages.py",
        ],
    }


if __name__ == "__main__":
    main()
