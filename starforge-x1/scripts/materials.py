"""materials.py - procedural PBR materials, the four colorways, and texture baking.

Source objects use role-named slots (see sf_common.ROLES). Each colorway owns
one independent material per role ("SF_<COLORWAY>_<Role>"); apply_colorway()
rebinds every source object. For Roblox, the multi-material shoe is baked into
one 0-1 atlas: albedo, roughness, metalness (routed through emission so metals
keep their colour), a tangent-space normal map from the procedural bump, and
ambient occlusion, followed by a UV-space detail pass (stitching, strap holes).
"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sf_common as C  # noqa: E402

# role -> (rgb, roughness, metalness, kind)
_MONO = {
    "Canvas": ((0.018, 0.018, 0.020), 0.78, 0.0, "canvas"),
    "LeatherPrimary": ((0.86, 0.86, 0.84), 0.40, 0.0, "leather"),
    "LeatherAccent": ((0.012, 0.012, 0.013), 0.28, 0.0, "leather"),
    "Collar": ((0.86, 0.86, 0.84), 0.48, 0.0, "padded"),
    "Lining": ((0.03, 0.03, 0.032), 0.90, 0.0, "fabric"),
    "Midsole": ((0.88, 0.88, 0.86), 0.55, 0.0, "foam"),
    "Outsole": ((0.02, 0.02, 0.02), 0.78, 0.0, "rubber"),
    "Gap": ((0.010, 0.010, 0.012), 0.60, 0.0, "foam"),
    "Chrome": ((0.92, 0.92, 0.94), 0.12, 1.0, "metal"),
    "Lace": ((0.90, 0.90, 0.88), 0.82, 0.0, "lace"),
    "Tongue": ((0.015, 0.015, 0.017), 0.55, 0.0, "padded"),
    "Strap": ((0.012, 0.012, 0.013), 0.30, 0.0, "leather"),
}


def _cw(base, **changes):
    d = dict(base)
    d.update(changes)
    return d


PALETTES = {
    "MONOCHROME": _MONO,
    "DARK_CHROME": _cw(
        _MONO,
        LeatherPrimary=((0.50, 0.51, 0.53), 0.30, 0.75, "leather"),
        Collar=((0.45, 0.46, 0.48), 0.34, 0.7, "padded"),
        Midsole=((0.035, 0.035, 0.038), 0.50, 0.0, "foam"),
        Gap=((0.55, 0.56, 0.58), 0.25, 0.9, "foam"),
        Chrome=((0.80, 0.81, 0.84), 0.10, 1.0, "metal"),
        Lace=((0.42, 0.43, 0.45), 0.60, 0.3, "lace"),
    ),
    "BLOOD_MOON": _cw(
        _MONO,
        LeatherPrimary=((0.20, 0.010, 0.028), 0.36, 0.0, "leather"),
        Collar=((0.20, 0.010, 0.028), 0.44, 0.0, "padded"),
        Midsole=((0.022, 0.016, 0.018), 0.52, 0.0, "foam"),
        Gap=((0.16, 0.008, 0.022), 0.40, 0.0, "foam"),
        Chrome=((0.62, 0.60, 0.61), 0.16, 1.0, "metal"),
        Lace=((0.22, 0.012, 0.03), 0.75, 0.0, "lace"),
        Lining=((0.08, 0.005, 0.012), 0.9, 0.0, "fabric"),
    ),
    "GHOST_WHITE": _cw(
        _MONO,
        Canvas=((0.70, 0.70, 0.70), 0.80, 0.0, "canvas"),
        LeatherPrimary=((0.92, 0.92, 0.91), 0.38, 0.0, "leather"),
        LeatherAccent=((0.58, 0.59, 0.61), 0.32, 0.0, "leather"),
        Collar=((0.92, 0.92, 0.91), 0.46, 0.0, "padded"),
        Lining=((0.50, 0.50, 0.52), 0.90, 0.0, "fabric"),
        Midsole=((0.90, 0.90, 0.89), 0.55, 0.0, "foam"),
        Outsole=((0.46, 0.47, 0.48), 0.75, 0.0, "rubber"),
        Gap=((0.36, 0.37, 0.38), 0.60, 0.0, "foam"),
        Tongue=((0.74, 0.74, 0.75), 0.55, 0.0, "padded"),
        Strap=((0.66, 0.67, 0.69), 0.32, 0.0, "leather"),
    ),
}
# stitch colours (on light panels / on dark panels) and strap-hole colour
DETAIL = {
    "MONOCHROME": {"stitch_on_light": (40, 40, 42), "stitch_on_dark": (205, 205, 200), "hole": (6, 6, 7)},
    "DARK_CHROME": {"stitch_on_light": (25, 25, 28), "stitch_on_dark": (150, 152, 158), "hole": (4, 4, 5)},
    "BLOOD_MOON": {"stitch_on_light": (25, 8, 10), "stitch_on_dark": (120, 14, 26), "hole": (6, 2, 3)},
    "GHOST_WHITE": {"stitch_on_light": (150, 150, 154), "stitch_on_dark": (236, 236, 236), "hole": (90, 90, 94)},
}


# ------------------------------------------------------------ node builders
def _n(nt, kind, x, y, name=None, **props):
    node = nt.nodes.new(kind)
    node.location = (x, y)
    if name:
        node.name = node.label = name
    for k, v in props.items():
        setattr(node, k, v)
    return node


def _pattern(nt, kind, coord):
    """Return (float socket in ~0..1, colour variation, bump strength, bump distance)."""
    L = nt.links.new
    if kind == "canvas":
        w1 = _n(nt, "ShaderNodeTexWave", -700, 200, wave_type="BANDS", bands_direction="X")
        w2 = _n(nt, "ShaderNodeTexWave", -700, 0, wave_type="BANDS", bands_direction="Z")
        for w in (w1, w2):
            w.inputs["Scale"].default_value = 9.0
            w.inputs["Distortion"].default_value = 0.0
            L(coord, w.inputs["Vector"])
        m = _n(nt, "ShaderNodeMath", -500, 100, operation="MULTIPLY")
        L(w1.outputs["Fac"], m.inputs[0])
        L(w2.outputs["Fac"], m.inputs[1])
        return m.outputs[0], 0.35, 0.35, 0.004
    if kind == "rubber":  # custom tread: polygonal lugs on downward faces only
        vor = _n(nt, "ShaderNodeTexVoronoi", -900, 100, feature="DISTANCE_TO_EDGE")
        vor.inputs["Scale"].default_value = 11.0
        L(coord, vor.inputs["Vector"])
        mr = _n(nt, "ShaderNodeMapRange", -700, 100)
        mr.inputs["From Min"].default_value = 0.025
        mr.inputs["From Max"].default_value = 0.07
        L(vor.outputs["Distance"], mr.inputs["Value"])
        geo = _n(nt, "ShaderNodeNewGeometry", -900, -150)
        sep = _n(nt, "ShaderNodeSeparateXYZ", -700, -150)
        L(geo.outputs["Normal"], sep.inputs[0])
        down = _n(nt, "ShaderNodeMath", -550, -150, operation="LESS_THAN")
        L(sep.outputs["Z"], down.inputs[0])
        down.inputs[1].default_value = -0.6
        inv = _n(nt, "ShaderNodeMath", -550, 50, operation="SUBTRACT")
        inv.inputs[0].default_value = 1.0
        L(mr.outputs["Result"], inv.inputs[1])            # 1 in grooves
        g = _n(nt, "ShaderNodeMath", -400, 0, operation="MULTIPLY")
        L(inv.outputs[0], g.inputs[0])
        L(down.outputs[0], g.inputs[1])
        out = _n(nt, "ShaderNodeMath", -250, 0, operation="SUBTRACT")
        out.inputs[0].default_value = 1.0
        L(g.outputs[0], out.inputs[1])                    # 0 in grooves, 1 on lugs
        return out.outputs[0], 0.9, 0.6, 0.012
    scale, detail, var, bump, dist = {
        "leather": (90.0, 6.0, 0.06, 0.12, 0.002),
        "padded": (28.0, 3.0, 0.05, 0.22, 0.004),
        "fabric": (160.0, 4.0, 0.08, 0.2, 0.002),
        "foam": (60.0, 3.0, 0.03, 0.06, 0.002),
        "lace": (140.0, 4.0, 0.08, 0.25, 0.002),
        "metal": (40.0, 2.0, 0.0, 0.0, 0.001),
    }[kind]
    nz = _n(nt, "ShaderNodeTexNoise", -700, 100)
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = detail
    L(coord, nz.inputs["Vector"])
    if kind == "lace":
        w = _n(nt, "ShaderNodeTexWave", -700, -100, wave_type="BANDS", bands_direction="Y")
        w.inputs["Scale"].default_value = 16.0
        L(coord, w.inputs["Vector"])
        m = _n(nt, "ShaderNodeMath", -500, 0, operation="MULTIPLY")
        L(nz.outputs["Fac"], m.inputs[0])
        L(w.outputs["Fac"], m.inputs[1])
        return m.outputs[0], var, bump, dist
    return nz.outputs["Fac"], var, bump, dist


# Procedural patterns are authored for a 1.745-stud shoe; DETAIL_K (= real shoe
# length / 1.745, set by build_all_colorways) keeps their size relative to the shoe.
DETAIL_K = 1.0


def make_material(name, role, rgb, rough, metal, kind):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_fake_user = True
    mat["sf_role"] = role
    nt = mat.node_tree
    nt.nodes.clear()
    L = nt.links.new
    out = _n(nt, "ShaderNodeOutputMaterial", 700, 0, name="SF_Output")
    bsdf = _n(nt, "ShaderNodeBsdfPrincipled", 350, 0, name="SF_BSDF")
    L(bsdf.outputs[0], out.inputs["Surface"])
    tc = _n(nt, "ShaderNodeTexCoord", -1300, 0)
    sc = _n(nt, "ShaderNodeVectorMath", -1100, 0, name="SF_PatternScale", operation="SCALE")
    sc.inputs["Scale"].default_value = 1.0 / DETAIL_K
    L(tc.outputs["Object"], sc.inputs[0])
    pat, var, bump_s, bump_d = _pattern(nt, kind, sc.outputs[0])
    bump_d *= DETAIL_K

    base = _n(nt, "ShaderNodeRGB", -300, 300, name="SF_Base")
    base.outputs[0].default_value = (*rgb, 1.0)
    f = _n(nt, "ShaderNodeMapRange", -300, 150)       # brightness factor 1 +- var
    f.inputs["To Min"].default_value = 1.0 - var
    f.inputs["To Max"].default_value = 1.0 + var * 0.5
    L(pat, f.inputs["Value"])
    col = _n(nt, "ShaderNodeVectorMath", -100, 250, name="SF_ColorOut", operation="SCALE")
    L(base.outputs[0], col.inputs[0])
    L(f.outputs["Result"], col.inputs["Scale"])
    L(col.outputs[0], bsdf.inputs["Base Color"])

    r = _n(nt, "ShaderNodeMapRange", -100, 50, name="SF_RoughOut")
    r.inputs["To Min"].default_value = max(rough - 0.06, 0.02)
    r.inputs["To Max"].default_value = min(rough + 0.06, 1.0)
    L(pat, r.inputs["Value"])
    L(r.outputs["Result"], bsdf.inputs["Roughness"])

    m = _n(nt, "ShaderNodeValue", -100, -100, name="SF_MetalOut")
    m.outputs[0].default_value = metal
    L(m.outputs[0], bsdf.inputs["Metallic"])

    if bump_s > 0:
        b = _n(nt, "ShaderNodeBump", 100, -250, name="SF_Bump")
        b.inputs["Strength"].default_value = bump_s
        b.inputs["Distance"].default_value = bump_d
        L(pat, b.inputs["Height"])
        L(b.outputs["Normal"], bsdf.inputs["Normal"])
    if kind == "leather" or kind == "padded":
        bsdf.inputs["Coat Weight"].default_value = 0.15 if rough < 0.35 else 0.05
        bsdf.inputs["Coat Roughness"].default_value = 0.25
    return mat


def build_all_colorways(detail_k=None):
    global DETAIL_K
    if detail_k:
        DETAIL_K = float(detail_k)
    mats = {}
    for cw, pal in PALETTES.items():
        for role in C.ROLES:
            rgb, rough, metal, kind = pal[role]
            mats[(cw, role)] = make_material(f"SF_{cw}_{role}", role, rgb, rough, metal, kind)
    return mats


def colorway_material(cw, role):
    return bpy.data.materials[f"SF_{cw}_{role}"]


def bind_colorway(ob, cw):
    roles = ob.get("sf_roles")
    if not roles:
        return
    for i, role in enumerate(roles.split(",")):
        ob.material_slots[i].link = "DATA"
        ob.material_slots[i].material = colorway_material(cw, role)


def apply_colorway(cw, objects=None):
    for ob in objects or bpy.data.objects:
        if ob.type == "MESH" and "sf_roles" in ob and not ob.get("sf_baked"):
            bind_colorway(ob, cw)


# ------------------------------------------------------------------ baking
def _route(mat, socket_node_name, strength=1.0):
    nt = mat.node_tree
    em = nt.nodes.get("SF_BakeEmit") or _n(nt, "ShaderNodeEmission", 500, 300, name="SF_BakeEmit")
    em.inputs["Strength"].default_value = strength
    for l in list(em.inputs["Color"].links):
        nt.links.remove(l)
    src = nt.nodes[socket_node_name]
    out_sock = src.outputs["Result"] if "Result" in src.outputs else src.outputs[0]
    nt.links.new(out_sock, em.inputs["Color"])
    nt.links.new(em.outputs[0], nt.nodes["SF_Output"].inputs["Surface"])


def _restore(mat):
    nt = mat.node_tree
    nt.links.new(nt.nodes["SF_BSDF"].outputs[0], nt.nodes["SF_Output"].inputs["Surface"])
    em = nt.nodes.get("SF_BakeEmit")
    if em:
        nt.nodes.remove(em)


def _targets(ob, img):
    for slot in ob.material_slots:
        nt = slot.material.node_tree
        node = nt.nodes.get("SF_BakeTarget") or _n(nt, "ShaderNodeTexImage", 500, -300, name="SF_BakeTarget")
        node.image = img
        for n in nt.nodes:
            n.select = False
        node.select = True
        nt.nodes.active = node


def _clear_targets(ob):
    for slot in ob.material_slots:
        nt = slot.material.node_tree
        node = nt.nodes.get("SF_BakeTarget")
        if node:
            nt.nodes.remove(node)


def _new_image(name, size, non_color):
    img = bpy.data.images.get(name)
    if img:
        bpy.data.images.remove(img)
    img = bpy.data.images.new(name, size, size, alpha=False)
    img.colorspace_settings.name = "Non-Color" if non_color else "sRGB"
    return img


def _bake_one(ob, img, btype, samples, margin):
    sc = bpy.context.scene
    sc.cycles.samples = samples
    _targets(ob, img)
    kw = {"type": btype, "margin": margin, "use_clear": True, "target": "IMAGE_TEXTURES"}
    if btype == "NORMAL":
        kw["normal_space"] = "TANGENT"
    bpy.ops.object.bake(**kw)


def _save(img, path):
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    return path


def bake_maps(ob, cw, out_dir, size=1024, margin=8, shared=None, ao_samples=64):
    """Bake one colorway onto `ob` (multi-material, atlas-unwrapped)."""
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.render.bake.margin_type = "EXTEND"
    if sc.world is None:
        sc.world = bpy.data.worlds.new("SF_BakeWorld")
    sc.world.light_settings.distance = 0.3 * DETAIL_K
    hidden = {}
    for o in bpy.context.view_layer.objects:  # nothing else may shade or occlude the bake
        o.select_set(o == ob)
        hidden[o.name] = o.hide_render
        o.hide_render = o != ob
    bpy.context.view_layer.objects.active = ob
    bind_colorway(ob, cw)
    mats = [s.material for s in ob.material_slots]
    paths = {}
    for key, node, non_color in (("color", "SF_ColorOut", False), ("roughness", "SF_RoughOut", True),
                                 ("metalness", "SF_MetalOut", True)):
        img = _new_image(f"SF_{cw}_{key}", size, non_color)
        for m in mats:
            _route(m, node)
        _bake_one(ob, img, "EMIT", 1, margin)
        paths[key] = _save(img, os.path.join(out_dir, f"_raw_{cw}_{key}.png"))
    for m in mats:
        _restore(m)
    if shared is None:
        shared = {}
        img = _new_image("SF_normal", size, True)
        _bake_one(ob, img, "NORMAL", 4, margin)
        shared["normal"] = _save(img, os.path.join(out_dir, "_raw_normal.png"))
        img = _new_image("SF_ao", size, True)
        _bake_one(ob, img, "AO", ao_samples, margin)
        shared["ao"] = _save(img, os.path.join(out_dir, "_raw_ao.png"))
    _clear_targets(ob)
    for name, h in hidden.items():
        bpy.data.objects[name].hide_render = h
    paths.update(shared)
    return paths, shared


# -------------------------------------------------------------- detail pass
STITCH_PARTS = {"toecap", "split", "eyestay", "sidepanel", "heelcounter", "heel2",
                "heelspine", "mudguard", "collar", "strap_ankle", "strap_instep", "strap_tail"}


def _dashes(dr, a, b, inward, color, px_off, dash=5, gap=4, width=2):
    a = (a[0] + inward[0] * px_off, a[1] + inward[1] * px_off)
    b = (b[0] + inward[0] * px_off, b[1] + inward[1] * px_off)
    L = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
    if L < 4:
        return
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    s = gap * 0.5
    while s < L - 1:
        e = min(s + dash, L)
        dr.line([(a[0] + ux * s, a[1] + uy * s), (a[0] + ux * e, a[1] + uy * e)], fill=color, width=width)
        s = e + gap


def paint_details(ob, cw, base_png, ao_png, out_png, ao_strength=0.55):
    """AO multiply + stitching along panel borders + punched strap holes."""
    from PIL import Image, ImageChops, ImageDraw
    import bmesh
    size = Image.open(base_png).size[0]
    img = Image.open(base_png).convert("RGB")
    ao = Image.open(ao_png).convert("L")
    ao = ao.point(lambda v: int(255 - (255 - v) * ao_strength))
    img = ImageChops.multiply(img, Image.merge("RGB", (ao, ao, ao)))
    dr = ImageDraw.Draw(img)
    det = DETAIL[cw]
    pal = PALETTES[cw]

    bm = bmesh.new()
    bm.from_mesh(ob.data)
    uvl = bm.loops.layers.uv.active
    lp = bm.faces.layers.int["sf_part"]
    lw = bm.faces.layers.int["sf_wall"]
    ls = bm.faces.layers.int["sf_side"]
    import uv_setup
    pn = uv_setup.PART_NAME

    def px(uv):
        return (uv.x * (size - 1), (1.0 - uv.y) * (size - 1))

    roles = ob["sf_roles"].split(",") if "sf_roles" in ob else C.ROLES

    def role_light(f):
        rgb = pal[roles[f.material_index]][0] if f.material_index < len(roles) else (0, 0, 0)
        return sum(rgb) / 3.0 > 0.25

    for f in bm.faces:
        part = pn.get(f[lp], "upper")
        if part not in STITCH_PARTS or f[lw]:
            continue
        cen = sum((px(l[uvl].uv)[0] for l in f.loops)) / len(f.loops), sum((px(l[uvl].uv)[1] for l in f.loops)) / len(f.loops)
        color = det["stitch_on_light"] if role_light(f) else det["stitch_on_dark"]
        for lo in f.loops:
            e = lo.edge
            other = [g for g in e.link_faces if g is not f]
            if not other:
                continue
            g = other[0]
            border = g[lw] == 1 or pn.get(g[lp]) != part
            if part.startswith("strap"):
                border = g[ls] != f[ls]  # strap: stitch along the long edges of the top
            if not border or (part.startswith("strap") and not f[ls]):
                continue
            a, b = px(lo[uvl].uv), px(lo.link_loop_next[uvl].uv)
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            ix, iy = cen[0] - mx, cen[1] - my
            il = max((ix * ix + iy * iy) ** 0.5, 1e-6)
            dist = min(4.0, il * 0.45)
            _dashes(dr, a, b, (ix / il, iy / il), color, dist, width=1 if size <= 512 else 2)
        if part == "strap_tail" and f[ls]:
            r = max(2, size // 300)
            dr.ellipse([cen[0] - r, cen[1] - r, cen[0] + r, cen[1] + r], fill=det["hole"])
    bm.free()
    img.save(out_png)
    return out_png


def make_export_material(name, color, normal, roughness, metalness):
    """Single baked material used by the Roblox export meshes."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    L = nt.links.new
    out = _n(nt, "ShaderNodeOutputMaterial", 600, 0)
    bsdf = _n(nt, "ShaderNodeBsdfPrincipled", 300, 0)
    L(bsdf.outputs[0], out.inputs["Surface"])

    def tex(path, y, non_color):
        img = bpy.data.images.load(path, check_existing=True)
        img.colorspace_settings.name = "Non-Color" if non_color else "sRGB"
        node = _n(nt, "ShaderNodeTexImage", -300, y)
        node.image = img
        return node

    L(tex(color, 300, False).outputs["Color"], bsdf.inputs["Base Color"])
    L(tex(roughness, 0, True).outputs["Color"], bsdf.inputs["Roughness"])
    L(tex(metalness, -250, True).outputs["Color"], bsdf.inputs["Metallic"])
    nm = _n(nt, "ShaderNodeNormalMap", 50, -500)
    L(tex(normal, -500, True).outputs["Color"], nm.inputs["Color"])
    L(nm.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def main():
    """Standalone: (re)build the colorway material library in the open file."""
    args = C.script_args()
    build_all_colorways()
    apply_colorway(args[0] if args else "MONOCHROME")


if __name__ == "__main__":
    main()
