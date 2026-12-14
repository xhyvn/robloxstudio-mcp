"""SHADOW VELOCITY - full build.

Run with Blender's Python (either is fine):
    blender -b -P build_shadow_velocity.py -- [--quick] [--no-render]
    python build_shadow_velocity.py [--quick] [--no-render]      # with `pip install bpy`

Outputs (relative to assets/shadow-velocity/):
    blender/ShadowVelocity.blend           source project
    export/ShadowVelocityShirt.fbx         mesh + R15 armature, 1024 maps embedded
    textures/*.png                         1024 PBR maps (Roblox upload size)
    textures/source_2048/*.png             2048 masters + 16-bit height
    classic/*.png                          585x559 classic Shirt template (+ guide)
    renders/*.png                          product, avatar, UV and detail renders
    presentation/stats.json                tri counts, palette coverage, texel density
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(HERE)

import numpy as np                      # noqa: E402
from PIL import Image                   # noqa: E402
import bpy                              # noqa: E402
import sv_geometry as G                 # noqa: E402
import sv_bake as B                     # noqa: E402
import sv_scene as SC                   # noqa: E402
from sv_params import *                 # noqa: E402,F401

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
QUICK = "--quick" in argv
NO_RENDER = "--no-render" in argv
ONLY = [a.split("=", 1)[1] for a in argv if a.startswith("--only=")]


def p(*parts):
    return os.path.join(ROOT, *parts)


def log(msg):
    print(f"[SV] {msg}", flush=True)


# ------------------------------------------------------------------ backdrop ---
def composite(raw, out, vignette=True):
    fg = Image.open(raw).convert("RGBA")
    w, h = fg.size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.sqrt(((xx - w * 0.5) / (0.75 * w)) ** 2 + ((yy - h * 0.42) / (0.75 * h)) ** 2)
    t = np.clip(r, 0, 1) ** 1.4 if vignette else np.zeros_like(r)
    c0, c1 = np.array([70, 71, 77], np.float32), np.array([30, 31, 35], np.float32)
    bg = c0 * (1 - t[..., None]) + c1 * t[..., None]
    bg_img = Image.fromarray(bg.astype(np.uint8), "RGB").convert("RGBA")
    Image.alpha_composite(bg_img, fg).convert("RGB").save(out, optimize=True)
    return out


def main():
    # ---------------------------------------------------------- geometry ----
    S = G.build_all()
    sol = G.solidify(S)
    tris = 2 * len(sol["faces"])
    log(f"garment: {len(sol['verts'])} verts, {len(sol['faces'])} quads, {tris} triangles")

    # ---------------------------------------------------------- textures ----
    res = 1024 if QUICK else TEX_MASTER
    maps = B.bake_atlas(S, res)
    src = B.save_maps(maps, p("textures", "source_2048"), res, "_2048")
    h = maps["height"]
    h16 = np.clip((h - h.min()) / max(h.max() - h.min(), 1e-9), 0, 1)
    Image.fromarray((h16 * 65535).astype(np.uint16)).save(p("textures", "source_2048", "ShadowVelocity_Height_2048.png"))
    game = B.save_maps(maps, p("textures"), TEX_GAME)
    stats = dict(triangles=tris, vertices=int(len(sol["verts"])), outer_quads=len(S.faces),
                 texture_game=TEX_GAME, texture_master=res,
                 texels_per_stud_game=round(TEX_GAME / S.atlas_size, 1),
                 palette=B.palette_stats(maps))
    log(f"palette {stats['palette']}")
    B.uv_layout_image(S, game["BaseColor"], p("renders", "09_uv_texture_layout.png"), 2048)
    B.classic_template(p("classic", "ShadowVelocity_Classic_Shirt_585x559.png"),
                       p("classic", "ShadowVelocity_Classic_Shirt_GUIDE.png"))

    # ---------------------------------------------------------- scene -------
    SC.reset()
    c_gar = SC.new_collection("SV_00_Garment")
    c_rig = SC.new_collection("SV_01_Rig_R15")
    c_ref = SC.new_collection("SV_02_Reference_Mannequin")
    c_cag = SC.new_collection("SV_03_Cages_ImportOfficial")
    c_lgt = SC.new_collection("SV_04_Studio_Lighting")
    c_cam = SC.new_collection("SV_05_Cameras")

    mat = SC.make_shirt_material(src)
    shirt = SC.make_shirt(sol, c_gar, S.panel)
    shirt.data.materials.append(mat)
    SC.assign_weights(shirt, sol["P0"])
    rig = SC.make_rig(c_rig)
    SC.bind(shirt, rig)
    man = SC.make_mannequin(c_ref, SC.simple_material("M_Mannequin", (0.40, 0.405, 0.42), 0.45))
    SC.bind(man, rig)
    man.hide_select = True
    e = bpy.data.objects.new("README_import_official_Roblox_cages_here", None)
    e.empty_display_type = 'PLAIN_AXES'
    c_cag.objects.link(e)
    floor = SC.setup_studio(c_lgt, c_cam)
    notes = bpy.data.texts.new("SV_README")
    notes.write(open(os.path.join(ROOT, "README.md")).read() if os.path.exists(os.path.join(ROOT, "README.md")) else "")
    bpy.context.scene.frame_set(1)

    # verify triangle count on the real mesh
    me = shirt.data
    tri_real = sum(len(pg.vertices) - 2 for pg in me.polygons)
    stats["triangles_blender"] = tri_real
    log(f"blender mesh triangles: {tri_real}")

    blend_path = p("blender", "ShadowVelocity.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path, compress=True, relative_remap=True)
    log(f"saved {blend_path}")

    # ---------------------------------------------------------- export ------
    SC.swap_textures(game)
    SC.export_fbx(p("export", f"{NAME}.fbx"), shirt, rig)
    SC.swap_textures(src)
    log("exported FBX")

    with open(p("presentation", "stats.json"), "w") as f:
        json.dump(stats, f, indent=2)

    if NO_RENDER:
        return
    # ---------------------------------------------------------- renders -----
    raw = os.path.join(ROOT, "renders", "_raw")
    os.makedirs(raw, exist_ok=True)
    q = 0.5 if QUICK else 1.0
    spp = 24 if QUICK else None
    shirt_only = {NAME}
    on_body = {NAME, "SV_Mannequin_R15_Blocky", "SV_ShadowCatcher"}
    on_body_noshadow = {NAME, "SV_Mannequin_R15_Blocky"}
    pose = dict(LeftUpperArm=(-9, 0, 4), RightUpperArm=(8, 0, -4), LeftLowerArm=(-6, 0, 0),
                RightLowerArm=(-10, 0, 0), Head=(0, 0, -6), LeftUpperLeg=(5, 0, 0), RightUpperLeg=(-4, 0, 0),
                LeftLowerLeg=(-3, 0, 0))
    shots = [
        ("01_front", "CAM_Front", (1600, 1600), 128, shirt_only, None),
        ("02_back", "CAM_Back", (1600, 1600), 128, shirt_only, None),
        ("03_side", "CAM_Side", (1600, 1600), 128, shirt_only, None),
        ("04_hero_three_quarter", "CAM_Hero", (1600, 1600), 128, shirt_only, None),
        ("05_avatar_r15_front", "CAM_Avatar_Front", (1400, 1800), 128, on_body, pose),
        ("06_avatar_r15_back", "CAM_Avatar_Back", (1400, 1800), 128, on_body, pose),
        ("10_detail_emblem", "CAM_Detail_Emblem", (1200, 1200), 96, on_body_noshadow, None),
        ("11_detail_side_panel_hem", "CAM_Detail_SidePanel", (1200, 1200), 96, on_body_noshadow, None),
        ("12_detail_layered_sleeve", "CAM_Detail_LayeredSleeve", (1200, 1200), 96, on_body_noshadow, None),
        ("13_detail_back_yoke_collar", "CAM_Detail_BackYoke", (1200, 1200), 96, on_body_noshadow, None),
    ]
    for name, cam, resxy, samples, vis, ps in shots:
        if ONLY and not any(o in name for o in ONLY):
            continue
        SC.set_pose(rig, ps or {})
        rx, ry = int(resxy[0] * q), int(resxy[1] * q)
        out_raw = os.path.join(raw, name + ".png")
        SC.render(cam, out_raw, (rx, ry), spp or samples, vis)
        composite(out_raw, p("renders", name + ".png"))
        log(f"rendered {name}")
    SC.set_pose(rig, {})


if __name__ == "__main__":
    main()
