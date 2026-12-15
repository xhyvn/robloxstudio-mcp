"""preview_renderer.py - Cycles renders of the BAKED export meshes + preview sheet.

Renders what Roblox will receive (LeftShoe / RightShoe with the baked atlas),
not the procedural source materials:
  previews/hero.png, previews/view_*.png, previews/colorways.png,
  previews/fit_authored.png (pair on the proxy of the body it was built for),
  previews/fit_lineup.png (shoe rebuilt for each comparison proxy),
and composes export/STARFORGE_PREVIEW.png.

  python preview_renderer.py [--samples 64] [--blend export/STARFORGE_X1.blend]
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sf_common as C  # noqa: E402

PREV_DIR = os.path.join(C.PROJECT_DIR, "previews")
FONT_DIR = "/usr/share/fonts/truetype/dejavu"
BG = (0.045, 0.045, 0.05)
LAST_FRAME = {}


def ortho_px(x):
    """Image column of world X in the last ortho shot (camera looking along +Y or -X rows)."""
    f = LAST_FRAME
    return f["res"][0] / 2 + (x - f["center"].x) / f["ortho_scale"] * f["res"][0]


def _arg(args, name, default=None):
    return args[args.index(name) + 1] if name in args else default


# ------------------------------------------------------------- scene setup
def studio(samples):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    w = bpy.data.worlds.get("SF_Studio") or bpy.data.worlds.new("SF_Studio")
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (*BG, 1.0)
    bg.inputs[1].default_value = 1.0
    if "SF_Ground" not in bpy.data.objects:
        me = bpy.data.meshes.new("SF_Ground")
        s = 40.0
        me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
        g = bpy.data.objects.new("SF_Ground", me)
        sc.collection.objects.link(g)
        m = bpy.data.materials.new("SF_GroundMat")
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (0.06, 0.06, 0.065, 1)
        b.inputs["Roughness"].default_value = 0.55
        me.materials.append(m)
    for name, loc, energy, size, color in (("SF_Key", (3.0, -3.5, 4.5), 260, 3.0, (1.0, 0.97, 0.94)),
                                           ("SF_Fill", (-4.0, -2.0, 2.0), 90, 4.0, (0.85, 0.9, 1.0)),
                                           ("SF_Rim", (-1.0, 4.5, 3.5), 220, 2.5, (1.0, 1.0, 1.0))):
        if name in bpy.data.objects:
            continue
        L = bpy.data.lights.new(name, "AREA")
        L.energy, L.size, L.color = energy, size, color
        o = bpy.data.objects.new(name, L)
        sc.collection.objects.link(o)
        o.location = loc
        o.rotation_euler = (Vector((0, 0, 0.3)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    if "SF_Cam" not in bpy.data.objects:
        cam = bpy.data.cameras.new("SF_Cam")
        co = bpy.data.objects.new("SF_Cam", cam)
        sc.collection.objects.link(co)
        sc.camera = co
    return sc


def show_only(objs):
    keep = set(objs) | {bpy.data.objects[n] for n in ("SF_Ground", "SF_Key", "SF_Fill", "SF_Rim", "SF_Cam")
                        if n in bpy.data.objects}
    for o in bpy.data.objects:
        o.hide_render = o not in keep


def bbox(objs):
    bpy.context.view_layer.update()  # matrix_world is stale after moving objects
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def shoot(path, objs, direction, res=(1200, 800), ortho=False, pad=1.18, lens=70, target_shift=(0, 0, 0)):
    sc = bpy.context.scene
    co = bpy.data.objects["SF_Cam"]
    cam = co.data
    lo, hi = bbox(objs)
    c = (lo + hi) * 0.5 + Vector(target_shift)
    size = (hi - lo).length
    d = Vector(direction).normalized()
    sc.render.resolution_x, sc.render.resolution_y = res
    if ortho:
        cam.type = "ORTHO"
        ext = hi - lo
        right = d.cross(Vector((0, 0, 1)))
        if right.length < 1e-6:
            right = Vector((1, 0, 0))
        right.normalize()
        up = right.cross(d).normalized()
        w = abs(ext.x * right.x) + abs(ext.y * right.y) + abs(ext.z * right.z)
        h = abs(ext.x * up.x) + abs(ext.y * up.y) + abs(ext.z * up.z)
        cam.ortho_scale = max(w, h * res[0] / res[1]) * pad
        co.location = c - d * size * 3.0
    else:
        cam.type = "PERSP"
        cam.lens = lens
        fov = 2 * math.atan(18.0 / lens)
        dist = size * 0.5 * pad / math.tan(fov * 0.5) * (res[1] / res[0] if res[0] < res[1] else 1.0)
        co.location = c - d * dist
    cam.clip_start, cam.clip_end = 0.01, 200.0
    co.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    LAST_FRAME.update({"center": c.copy(), "ortho_scale": cam.ortho_scale, "res": res})
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


def set_export_colorway(obs, cw):
    mat = bpy.data.materials[f"SF_EXPORT_{cw}"]
    for o in obs:
        o.data.materials[0] = mat


# ------------------------------------------------------------------ renders
def render_export(samples):
    sc = studio(samples)
    L, R = bpy.data.objects["LeftShoe"], bpy.data.objects["RightShoe"]
    pair = bpy.data.objects["STARFORGE_X1_PAIR"]
    spacing = 0.66
    try:
        spacing = json.loads(pair["sf_params"]).get("pair_spacing") or json.loads(pair["sf_body"])["leg_spacing"]
    except Exception:  # noqa: BLE001
        pass
    disp = max(spacing, 1.3 * (L.dimensions.x))  # spread a little for the beauty shot
    L.location, R.location = (disp / 2, 0, 0), (-disp / 2, 0, 0)
    ground = bpy.data.objects["SF_Ground"]
    ground.location.z = bbox([L])[0].z - 0.0005
    out = {}
    show_only([L, R])
    set_export_colorway([L, R], "MONOCHROME")
    out["hero"] = shoot(os.path.join(PREV_DIR, "hero.png"), [L, R], (-0.62, 0.72, -0.30), (1600, 1000), pad=1.05)
    show_only([L])
    views = {"lateral": (-1, 0, 0), "medial": (1, 0, 0), "front": (0, 1, 0), "back": (0, -1, 0),
             "top": (0, 0.0001, -1), "bottom": (0, 0.0001, 1)}
    for name, d in views.items():
        ground.hide_render = name == "bottom"
        out["view_" + name] = shoot(os.path.join(PREV_DIR, f"view_{name}.png"), [L], d, (900, 700), ortho=True)
    ground.hide_render = False
    out["detail"] = shoot(os.path.join(PREV_DIR, "detail_lateral.png"), [L], (-0.85, -0.25, -0.35),
                          (900, 900), pad=0.62, lens=90, target_shift=(0, 0.05 * L.dimensions.y, 0.12 * L.dimensions.z))
    # colorway lineup: four left shoes
    cws = C.COLORWAYS
    copies = []
    step = L.dimensions.y * 1.12
    for i, cw in enumerate(cws):  # a row of lateral profiles, toes pointing left
        o = bpy.data.objects.new("_cw_" + cw, L.data.copy())
        bpy.context.scene.collection.objects.link(o)
        o.data.materials[0] = bpy.data.materials[f"SF_EXPORT_{cw}"]
        o.location = (0, (i - 1.5) * step, 0)
        copies.append(o)
    show_only(copies)
    out["colorways"] = shoot(os.path.join(PREV_DIR, "colorways.png"), copies, (-0.96, 0.0, -0.27), (2280, 420),
                             ortho=True, pad=1.03)
    fr = LAST_FRAME  # camera right = +Y here, so a shoe's image column follows its Y
    out["colorway_fracs"] = [0.5 + ((i - 1.5) * step - fr["center"].y) / fr["ortho_scale"] for i in range(len(cws))]
    for o in copies:
        me = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.meshes.remove(me)
    # pair on the proxy of the body it was built for
    proxies = [bpy.data.objects[n] for n in ("BodyProxy_Left", "BodyProxy_Right") if n in bpy.data.objects]
    if proxies:
        L.location, R.location = proxies[0].location.copy(), proxies[1].location.copy()
        skin = bpy.data.materials.get("SF_Skin") or bpy.data.materials.new("SF_Skin")
        skin.use_nodes = True
        skin.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.82, 0.70, 0.64, 1)
        for p in proxies:
            p.display_type = "SOLID"
            p.data.materials.clear()
            p.data.materials.append(skin)
        for c in bpy.data.collections:
            if c.name == "FIT_REFERENCE_BODY":
                c.hide_render = False
        show_only([L, R] + proxies)
        out["fit_authored"] = shoot(os.path.join(PREV_DIR, "fit_authored.png"), [L, R], (-0.75, 0.62, -0.25),
                                    (1000, 1000), pad=1.55, target_shift=(0, 0, 0.12))
    return out


def render_fit_lineup(samples, P):
    """Shoe rebuilt for each comparison proxy, standing next to it (procedural materials)."""
    import generate_starforge as G
    import materials as M
    import avatar_fitting as F
    C.reset_scene()
    studio(samples)
    bodies = [("authored", C.resolve_body(P))] + [(n, C.proxy_body(n)) for n in C.PROXY_BODIES]
    skin = bpy.data.materials.new("SF_Skin")
    skin.use_nodes = True
    skin.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.82, 0.70, 0.64, 1)
    x, shown, labels = 0.0, [], []
    built = None
    for name, body in bodies:
        Pb = dict(P)
        Pb["body"] = body
        res = G.build_pair(Pb, "LINEUP_" + name)
        if built is None:
            M.build_all_colorways(res["info"]["last"]["K"])
            built = True
        width = body["leg_spacing"] + body["foot"][0] * 1.6
        x += width / 2
        res["pair"].location = (x, 0, 0)
        res["pair"]["sf_K"] = res["info"]["last"]["K"]
        col = C.ensure_collection("LINEUP_" + name)
        sp = res["info"]["last"]["pair_spacing"]
        for side, sx in (("L", 1), ("R", -1)):
            p = F.build_proxy_object(body, f"proxy_{name}_{side}", col, location=(x + sx * sp / 2, 0, 0), mirror=sx < 0)
            p.data.materials.append(skin)
            shown.append(p)
        shown += list(res["L"].values()) + list(res["R"].values())
        labels.append((name, body["label"], x))
        x += width / 2 + 0.35
    M.apply_colorway(P["colorway"])
    ground = bpy.data.objects["SF_Ground"]
    ground.location.z = bbox(shown)[0].z - 0.0005
    sun = bpy.data.lights.new("SF_Sun", "SUN")
    sun.energy, sun.angle = 2.5, math.radians(12)
    so = bpy.data.objects.new("SF_Sun", sun)
    bpy.context.scene.collection.objects.link(so)
    so.rotation_euler = (math.radians(50), 0, math.radians(-20))
    bpy.context.scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.12, 0.12, 0.13, 1)
    shown.append(so)
    show_only(shown)
    path = shoot(os.path.join(PREV_DIR, "fit_lineup.png"), shown[:-1], (0.0, 1.0, -0.12), (2000, 900),
                 ortho=True, pad=1.06)
    labels = [(n, lab, ortho_px(x)) for n, lab, x in labels]
    return path, labels


# ------------------------------------------------------------ preview sheet
def compose(paths, qc, out_path):
    from PIL import Image, ImageDraw, ImageFont

    def font(size, bold=False):
        return ImageFont.truetype(os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"), size)

    W, H = 2400, 2180
    sheet = Image.new("RGB", (W, H), (12, 12, 14))
    dr = ImageDraw.Draw(sheet)
    dr.text((70, 50), "STARFORGE X1", font=font(84, True), fill=(240, 240, 240))
    dr.text((72, 150), "NOIR LUXE  -  original high-top platform sneaker, layered shoes for Roblox", font=font(30),
            fill=(170, 170, 176))

    def paste(p, box):
        im = Image.open(p).convert("RGB")
        x0, y0, x1, y1 = box
        im.thumbnail((x1 - x0, y1 - y0), Image.LANCZOS)
        px, py = x0 + (x1 - x0 - im.width) // 2, y0 + (y1 - y0 - im.height) // 2
        sheet.paste(im, (px, py))
        return px, py, im.width, im.height

    def caption(text, x, y, size=24, color=(160, 160, 168)):
        dr.text((x, y), text, font=font(size), fill=color)

    paste(paths["hero"], (60, 220, 1500, 1120))
    paste(paths["detail"], (1530, 220, 2340, 1030))
    caption("STARCORE  /  DUAL LOCK  /  ORBIT CHAIN  /  GRAVITY SOLE", 1540, 1040, 22)
    vx = 60
    for name in ("lateral", "medial", "front", "back"):
        paste(paths["view_" + name], (vx, 1150, vx + 560, 1585))
        caption(name.upper(), vx + 10, 1560, 20)
        vx += 580
    px, py, pw, ph = paste(paths["colorways"], (60, 1610, 2340, 2030))
    for frac, cw in zip(paths["colorway_fracs"], C.COLORWAYS):
        text = cw.replace("_", " ")
        cx = px + frac * pw
        caption(text, int(cx - dr.textlength(text, font=font(22)) / 2), py + ph + 6, 22, (200, 200, 206))
    m = qc.get("export_meshes", {}).get("LeftShoe", {})
    shoe = qc.get("shoe", {})
    body = qc.get("body", {})
    spec = (f"Per shoe: {m.get('triangles', '?')} triangles (limit 4,000)  |  "
            f"{shoe.get('length', 0):.2f} x {shoe.get('width', 0):.2f} studs, collar {shoe.get('collar_height', 0):.2f}  |  "
            f"1024 px PBR atlas, 4 colorways  |  built for: {body.get('label', '?')}")
    caption(spec, 60, 2080, 22, (150, 150, 158))
    if "MEASURED" in body.get("label", ""):
        note = ("Fit: checked against the measured avatar leg and tried on that avatar in Roblox Studio "
                "(rigid, edit mode). Layered fitting (Avatar Setup) not tested yet.")
    else:
        note = "Fit verified only against geometric proxies; try it on in Roblox Studio before publishing."
    caption(note, 60, 2115, 20, (120, 120, 128))
    sheet.save(out_path)
    return out_path


def main():
    args = C.script_args()
    samples = int(_arg(args, "--samples", 64))
    blend = _arg(args, "--blend", os.path.join(C.EXPORT_DIR, "STARFORGE_X1.blend"))
    C.ensure_dir(PREV_DIR)
    bpy.ops.wm.open_mainfile(filepath=blend)
    pair = bpy.data.objects["STARFORGE_X1_PAIR"]
    P = C.load_params(overrides=json.loads(pair["sf_params"]))
    paths = render_export(samples)
    qc_path = os.path.join(C.EXPORT_DIR, "QC_DATA.json")
    qc = json.load(open(qc_path)) if os.path.exists(qc_path) else {}
    compose(paths, qc, os.path.join(C.EXPORT_DIR, "STARFORGE_PREVIEW.png"))
    if "--no-lineup" not in args:
        lineup, labels = render_fit_lineup(max(16, samples // 2), P)
        from PIL import Image, ImageDraw, ImageFont
        im = Image.open(lineup).convert("RGB")
        dr = ImageDraw.Draw(im)
        f = ImageFont.truetype(os.path.join(FONT_DIR, "DejaVuSans.ttf"), 22)
        for name, label, px in labels:  # px = projected centre of each pair
            if name == "authored":
                text = "Your avatar (measured)" if "MEASURED" in label else "Your avatar (est.)"
            else:
                text = label.split(" (")[0]
            dr.text((px - dr.textlength(text, font=f) / 2, im.height - 70), text, font=f, fill=(225, 225, 230))
        im.save(lineup)
    print("previews written to", PREV_DIR)


if __name__ == "__main__":
    main()
