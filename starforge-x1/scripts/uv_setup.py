"""uv_setup.py - seams, unwrapping and atlas packing for the STARFORGE export mesh.

Strategy (single UV set, 0-1 space, as Roblox requires):
  * seams on every material-part boundary, along the heel centre line, and on
    hard edges (> 60 deg) of swept/faceted parts (sole, straps, laces, tongue)
  * soft parts unwrap with angle-based LSCM; chrome hardware uses smart project
  * islands get uniform texel density, then flat-coloured chrome, lining and
    hidden caps are given less area (ISLAND_WEIGHT / CHROME_WEIGHT)
  * everything is packed into one 0-1 atlas with a 4 px margin at 1024 px
Also provides UV-space rasterising helpers used for the UV layout image, the
texture detail pass and the optional fitting map.
"""
import math
import os
import sys

import bpy
import bmesh
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sf_common as C  # noqa: E402

HARD_EDGE_PARTS = {"outsole", "gap", "midsole", "window", "strap_ankle", "strap_instep",
                   "strap_tail", "lace", "tongue"}
CHROME_PARTS = {"buckle", "eyelet", "starcore", "heel_symbol", "badge", "chain", "pendant", "tongue_star"}
PART_NAME = {v: k for k, v in C.PART.items()}


def _part_names(bm):
    lp = bm.faces.layers.int.get("sf_part")
    return {f: PART_NAME.get(f[lp], "upper") for f in bm.faces}


def mark_seams(ob):
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    pn = _part_names(bm)
    hard = math.radians(60.0)
    nseam = 0
    for e in bm.edges:
        e.seam = False
        lf = e.link_faces
        if len(lf) != 2:
            e.seam = True
            continue
        a, b = lf
        seam = pn[a] != pn[b]
        if not seam and pn[a] in HARD_EDGE_PARTS and a.normal.angle(b.normal, 0.0) > hard:
            seam = True
        if not seam and pn[a] not in CHROME_PARTS:  # heel centre cut opens closed rings
            v0, v1 = e.verts
            if abs(v0.co.x) < 1e-4 and abs(v1.co.x) < 1e-4 and v0.co.y > 0 and v1.co.y > 0:
                seam = True
        e.seam = seam
        nseam += seam
    bm.to_mesh(me)
    bm.free()
    return nseam


def _select_faces(ob, predicate):
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    pn = _part_names(bm)
    for g in (bm.verts, bm.edges, bm.faces):
        for x in g:
            x.select = False
    for f in bm.faces:
        if predicate(pn[f]):
            f.select_set(True)
    bm.select_mode = {"FACE"}
    bm.select_flush_mode()
    bm.to_mesh(me)
    bm.free()
    bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True)


def unwrap(ob, margin_px=4, size=1024):
    """Full unwrap + pack. Leaves `ob` in object mode with UVMap active."""
    me = ob.data
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    me.uv_layers.new(name="UVMap")
    mark_seams(ob)
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.view_layer.objects:
        o.select_set(o == ob)

    _select_faces(ob, lambda p: p not in CHROME_PARTS)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.uv.unwrap(method="ANGLE_BASED", fill_holes=True, margin=0.001)
    bpy.ops.object.mode_set(mode="OBJECT")

    _select_faces(ob, lambda p: p in CHROME_PARTS)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(50.0), island_margin=0.002, area_weight=0.0)
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")

    weight_islands(ob)

    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(margin=margin_px / size, rotate=True, shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")
    return uv_stats(ob)


def uv_islands(bm, uvl):
    """Faces grouped by UV connectivity (shared UV coordinates on shared verts)."""
    seen, islands = set(), []
    for f0 in bm.faces:
        if f0 in seen:
            continue
        stack, isl = [f0], []
        seen.add(f0)
        while stack:
            f = stack.pop()
            isl.append(f)
            for lo in f.loops:
                e = lo.edge
                for g in e.link_faces:
                    if g in seen or g is f:
                        continue
                    # connected in UV if both edge verts share UVs between f and g
                    ok = True
                    for v in e.verts:
                        uf = next(l[uvl].uv for l in f.loops if l.vert == v)
                        ug = next(l[uvl].uv for l in g.loops if l.vert == v)
                        if (uf - ug).length > 1e-6:
                            ok = False
                    if ok:
                        seen.add(g)
                        stack.append(g)
        islands.append(isl)
    return islands


# texel-density weights applied after averaging: flat-coloured or barely visible
# surfaces get less of the atlas, so the visible panels get more
ISLAND_WEIGHT = {"hidden": 0.03, "lining": 0.4, "outsole": 0.8}
CHROME_WEIGHT = 0.45


def weight_islands(ob):
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    uvl = bm.loops.layers.uv.active
    lp = bm.faces.layers.int.get("sf_part")
    for isl in uv_islands(bm, uvl):
        parts = {PART_NAME.get(f[lp], "upper") for f in isl}
        if parts <= CHROME_PARTS:
            factor = CHROME_WEIGHT
        elif len(parts) == 1 and next(iter(parts)) in ISLAND_WEIGHT:
            factor = ISLAND_WEIGHT[next(iter(parts))]
        else:
            continue
        loops = [l for f in isl for l in f.loops]
        c = sum((l[uvl].uv for l in loops), Vector((0, 0))) / len(loops)
        for l in loops:
            l[uvl].uv = c + (l[uvl].uv - c) * math.sqrt(factor)  # factor is an area ratio
    bm.to_mesh(me)
    bm.free()


def uv_stats(ob):
    me = ob.data
    uv = me.uv_layers.active.data
    xs = [d.uv.x for d in uv]
    ys = [d.uv.y for d in uv]
    bm = bmesh.new()
    bm.from_mesh(me)
    uvl = bm.loops.layers.uv.active
    n_isl = len(uv_islands(bm, uvl))
    covered = 0.0
    zero_area = 0
    for f in bm.faces:
        pts = [l[uvl].uv for l in f.loops]
        a = 0.0
        for k in range(1, len(pts) - 1):
            a += abs((pts[k] - pts[0]).cross(pts[k + 1] - pts[0])) * 0.5
        covered += a
        zero_area += a < 1e-9
    bm.free()
    return {
        "uv_layers": len(me.uv_layers),
        "islands": n_isl,
        "min": [round(min(xs), 4), round(min(ys), 4)],
        "max": [round(max(xs), 4), round(max(ys), 4)],
        "inside_0_1": min(xs) >= 0 and min(ys) >= 0 and max(xs) <= 1 and max(ys) <= 1,
        "coverage": round(covered, 3),
        "zero_area_uv_faces": zero_area,
    }


# ------------------------------------------------------------ UV rasterising
def uv_faces(ob):
    """[(part_name, wall, side, station, [uv...], face_index)] for every face."""
    me = ob.data
    uv = me.uv_layers.active.data
    attrs = {n: me.attributes[n].data for n in ("sf_part", "sf_wall", "sf_side", "sf_station") if n in me.attributes}
    out = []
    for p in me.polygons:
        pts = [tuple(uv[li].uv) for li in p.loop_indices]
        out.append((PART_NAME.get(attrs["sf_part"][p.index].value, "upper"),
                    attrs["sf_wall"][p.index].value, attrs["sf_side"][p.index].value,
                    attrs["sf_station"][p.index].value, pts, p.index))
    return out


def draw_uv_layout(ob, path, size=1024, background=None):
    """UV wireframe (optionally over a texture) - STARFORGE_UV.png."""
    from PIL import Image, ImageDraw
    if background and os.path.exists(background):
        bg = Image.open(background).convert("RGB").resize((size, size))
        img = Image.blend(bg, Image.new("RGB", (size, size), (12, 12, 14)), 0.55)
    else:
        img = Image.new("RGB", (size, size), (14, 14, 16))
    dr = ImageDraw.Draw(img, "RGBA")
    pal = {}
    for i, name in enumerate(sorted(C.PART)):
        h = (i * 0.618034) % 1.0
        import colorsys
        r, g, b = colorsys.hsv_to_rgb(h, 0.55, 1.0)
        pal[name] = (int(r * 255), int(g * 255), int(b * 255))
    for part, wall, side, st, pts, _ in uv_faces(ob):
        poly = [(u * (size - 1), (1.0 - v) * (size - 1)) for u, v in pts]
        col = pal.get(part, (255, 255, 255))
        dr.polygon(poly, fill=col + (38,), outline=col + (230,))
    img.save(path)
    return path


def rasterize_mask(ob, size, value_fn):
    """Paint each face into a single-channel image with value_fn(part, wall)->0..255."""
    from PIL import Image, ImageDraw
    img = Image.new("L", (size, size), 0)
    dr = ImageDraw.Draw(img)
    for part, wall, side, st, pts, _ in uv_faces(ob):
        val = value_fn(part, wall)
        poly = [(u * (size - 1), (1.0 - v) * (size - 1)) for u, v in pts]
        dr.polygon(poly, fill=int(val), outline=int(val))
    return img


def main():
    """Unwrap the active (or named) export mesh in an open .blend and write the layout."""
    args = C.script_args()
    name = args[0] if args else "LeftShoe"
    ob = bpy.data.objects[name]
    print(unwrap(ob))
    draw_uv_layout(ob, os.path.join(C.EXPORT_DIR, "STARFORGE_UV.png"))


if __name__ == "__main__":
    main()
