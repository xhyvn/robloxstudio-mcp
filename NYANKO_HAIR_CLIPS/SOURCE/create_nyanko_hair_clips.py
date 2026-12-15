#!/usr/bin/env python3
"""
NYANKO HAIR CLIPS - procedural Roblox UGC rigid-accessory generator (Blender Python API)
=======================================================================================

Builds an original pair of kawaii-gothic hair clips (Left / Right) as real, editable
geometry, then produces everything needed to bring them into Roblox Studio:

  BLENDER/Nyanko_Hair_Clips.blend        organised scene (collections, materials, variants)
  EXPORT/Left_Hair_Clip.fbx              single-mesh, single-material, Roblox-ready
  EXPORT/Right_Hair_Clip.fbx
  EXPORT/Nyanko_Attachment_Data.json     measured sizes + Roblox attachment offsets
  TEXTURES/BaseColor.png (+ variants)    baked texture atlas shared by both clips
  TEXTURES/Normal.png                    baked tangent-space normal map
  TEXTURES/Metalness.png, Roughness.png  optional SurfaceAppearance maps
  RENDERS/Front.png Side.png Back.png Avatar_Preview.png Color_Variants.png
  SOURCE/roblox_accessory_setup.luau     Studio helper (generated with measured offsets)
  DOCUMENTATION/Validation_Report.md     automatic checks run against the written files

Run with Blender 4.2+ (tested on 5.3):
    blender --background --python create_nyanko_hair_clips.py -- [options]
or with the `bpy` module from PyPI:
    python create_nyanko_hair_clips.py [options]

Options:
    --out DIR      output root (default: the NYANKO_HAIR_CLIPS folder containing SOURCE/)
    --preview      build the scene and write quick preview renders only (no bake/export)
    --quick        fewer render samples / smaller renders (for iteration)
    --no-renders   skip the final product renders
    --tex-size N   texture atlas resolution (default 1024)

Conventions
    * 1 Blender unit = 1 Roblox stud. Scene unit scale stays 1.0 and the FBX is written with
      Apply Scalings = "FBX Unit Scale", Forward = Z, Up = Y (Roblox's documented settings).
    * The avatar faces -Y in Blender (Front view). Avatar's LEFT is +X.
    * Design coordinates are "normalised" (bow span ~1.0) and multiplied by K at mesh build.
"""

import argparse
import json
import math
import os
import sys
import time
import warnings

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector

warnings.filterwarnings("ignore", category=DeprecationWarning)

try:                                   # Pillow is optional (stock Blender does not ship it)
    if os.environ.get("NYANKO_NO_PIL"):
        raise ImportError
    from PIL import Image as PILImage, ImageDraw as PILDraw, ImageFont as PILFont
    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False

# =============================================================================
# 0. ARGUMENTS / PATHS
# =============================================================================


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description="Generate NYANKO HAIR CLIPS")
    here = os.path.dirname(os.path.abspath(__file__))
    ap.add_argument("--out", default=os.path.dirname(here))
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--no-renders", action="store_true")
    ap.add_argument("--tex-size", type=int, default=1024)
    args, _unknown = ap.parse_known_args(argv)
    return args


ARGS = parse_args()
OUT = os.path.abspath(ARGS.out)
DIRS = {k: os.path.join(OUT, k) for k in ("BLENDER", "EXPORT", "TEXTURES", "RENDERS", "SOURCE", "DOCUMENTATION")}
TEX = int(ARGS.tex_size)
T0 = time.time()


def log(msg):
    print(f"[nyanko {time.time() - T0:7.1f}s] {msg}", flush=True)


# =============================================================================
# 1. DESIGN CONFIGURATION
# =============================================================================

K = 0.66                      # normalised design units -> studs (bow span ~0.65 studs)
TRI_BUDGET = 4000             # Roblox rigid accessory limit (per mesh)

# R15 blocky / classic head proxy (Roblox: Head ~1.2 studs, HatAttachment at (0, 0.6, 0))
HEAD_CENTER = Vector((0.0, 0.0, 4.6))
HEAD_SIZE = 1.2
HAT_ATTACHMENT = HEAD_CENTER + Vector((0.0, 0.0, 0.6))

# "Typical hair" envelope: a rounded-box (superellipsoid) shell around the head. Clips are
# placed TANGENT to this convex envelope so that no part of a clip sinks into it.
ENV_CENTER = HEAD_CENTER + Vector((0.0, 0.03, 0.05))
ENV_HALF = (0.80, 0.80, 0.78)
ENV_P = 3.0

# Placement on the envelope (degrees). azimuth: 0 = straight ahead, 90 = side of head.
PLACEMENT = {
    "LEFT": dict(azimuth=44.0, elevation=24.0, roll=-8.0),
    "RIGHT": dict(azimuth=42.0, elevation=26.0, roll=7.0),
}

# Roblox rigid-accessory size limits (studs, centred on the attachment), Classic body scale
ROBLOX_LIMITS = {
    "Hat (Classic)": dict(w=3.0, h=4.0, d=3.0),
    "Hair (Classic)": dict(w=3.0, up=2.0, down=3.0, front=1.5, back=2.0),
    "Hat (Normal/Rthro)": dict(w=1.87, h=2.5, d=1.87),
}


def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hexcol(h, alpha=1.0):
    h = h.lstrip("#")
    return tuple(srgb_to_linear(int(h[i:i + 2], 16) / 255.0) for i in (0, 2, 4)) + (alpha,)


# Ribbon colour sets: base / print (small crosses & sparkles) / satin edge stripe
VARIANTS = [
    dict(key="ClassicBlack", label="Classic Black", swatch="#16141B",
         primary=("#15131A", "#4B4159", "#3A3445"),
         secondary=("#F2EFF5", "#BDB5CB", "#D6D0E0")),
    dict(key="WhiteDream", label="White Dream", swatch="#F2F0F6",
         primary=("#F3F1F7", "#C9C4D3", "#DCD8E3"),
         secondary=("#A7A4AE", "#86828F", "#C0BDC7")),
    dict(key="PinkSugar", label="Pink Sugar", swatch="#F4A2C6",
         primary=("#F4A2C6", "#FDE3EF", "#F9C3DB"),
         secondary=("#FDE7F1", "#F2AECB", "#F8CFE1")),
    dict(key="PurpleNight", label="Purple Night", swatch="#B6A2DF",
         primary=("#B6A2DF", "#E6DCF8", "#CDBEEC"),
         secondary=("#33224A", "#6E5394", "#4A3664")),
]
DEFAULT_VARIANT = VARIANTS[0]["key"]

COL = dict(
    cat="#F7F5FA", eye="#16121C", shine="#FFFFFF", blush="#F4A3C3", inner_ear="#F6B6CF",
    mouth="#3A3240", chrome="#DADBE2", clip_base="#C9CAD2",
    skin="#E6E3EC", top="#1D1A22", hair="#141117",
)

# =============================================================================
# 2. SCENE / COLLECTION HELPERS
# =============================================================================


def ensure_addons():
    try:
        import addon_utils
        for mod in ("cycles", "io_scene_fbx"):
            try:
                addon_utils.enable(mod, default_set=True, persistent=True)
            except Exception as exc:  # pragma: no cover - depends on Blender build
                log(f"addon {mod}: {exc}")
    except ImportError:
        pass


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ensure_addons()
    sc = bpy.context.scene
    sc.name = "NYANKO_HAIR_CLIPS"
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0          # 1 BU = 1 stud with FBX Unit Scale export
    return sc


def collection(name, parent=None):
    col = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    parent = parent or bpy.context.scene.collection
    if col.name not in [c.name for c in parent.children]:
        parent.children.link(col)
    return col


def link_only(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def new_empty(name, col, size=0.1, kind="PLAIN_AXES"):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = kind
    e.empty_display_size = size
    col.objects.link(e)
    return e


def select_only(objs, active=None):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active or (objs[0] if objs else None)


def smoothstep(e0, e1, x):
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


# =============================================================================
# 3. GEOMETRY CONTAINER + MESH CONSTRUCTION
# =============================================================================


class Geo:
    """Light-weight polygon soup: verts, faces, per-face material index, per-corner UV sets."""

    def __init__(self, fabric=False):
        self.v, self.f, self.fm = [], [], []
        self.uv = {}            # layer -> {face_index: [(u, v), ...]}
        self.fabric = fabric

    def vert(self, p):
        self.v.append(Vector(p))
        return len(self.v) - 1

    def face(self, idx, mat=0, **uvs):
        self.f.append(tuple(idx))
        self.fm.append(mat)
        for k, val in uvs.items():
            self.uv.setdefault(k, {})[len(self.f) - 1] = val
        return len(self.f) - 1

    def merge(self, other, mat=None):
        off, base = len(self.v), len(self.f)
        self.v.extend(Vector(p) for p in other.v)
        for fc, m in zip(other.f, other.fm):
            self.f.append(tuple(a + off for a in fc))
            self.fm.append(m if mat is None else mat)
        for k, d in other.uv.items():
            dst = self.uv.setdefault(k, {})
            for fi, val in d.items():
                dst[base + fi] = val
        self.fabric = self.fabric or other.fabric
        return self

    def transform(self, mat):
        self.v = [mat @ p for p in self.v]
        return self

    def tris(self):
        return sum(len(f) - 2 for f in self.f)


def basis(origin, x, y, z):
    m = Matrix((x.normalized(), y.normalized(), z.normalized())).transposed().to_4x4()
    m.translation = origin
    return m


def frame_from_normal(origin, n, up=Vector((0, 0, 1)), roll_deg=0.0):
    """Local frame whose +Y points INTO the surface (-n), local -Y faces out, Z ~ up."""
    n = n.normalized()
    y = -n
    z = up - up.dot(n) * n
    if z.length < 1e-6:
        z = Vector((0, 1, 0)) - Vector((0, 1, 0)).dot(n) * n
    z.normalize()
    if roll_deg:
        z = Matrix.Rotation(math.radians(roll_deg), 3, n) @ z
    x = y.cross(z)
    return basis(origin, x, y, z)


UV_LAYERS = ("UVMap", "FabricUV", "FabricEdge")


def mesh_from_geo(name, geo, pivot=Vector((0, 0, 0)), sharp_deg=48.0, scale=K):
    """Create a Blender mesh from a Geo (design units) scaled by `scale`, origin at `pivot`."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    pv = Vector(pivot) * scale
    verts = [bm.verts.new(p * scale - pv) for p in geo.v]
    bm.verts.ensure_lookup_table()
    layers = {n: bm.loops.layers.uv.new(n) for n in UV_LAYERS}
    for fi, (fc, m) in enumerate(zip(geo.f, geo.fm)):
        try:
            f = bm.faces.new([verts[i] for i in fc])
        except ValueError:          # duplicate face - skip
            continue
        f.material_index = m
        for lname, layer in layers.items():
            src = geo.uv.get(lname, {}).get(fi)
            for li, loop in enumerate(f.loops):
                if src is not None:
                    u, v = src[li]
                    loop[layer].uv = (u * (scale if lname == "FabricUV" else 1.0),
                                      v * (scale if lname == "FabricUV" else 1.0))
                else:
                    loop[layer].uv = (0.0, 0.0)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ngons = [f for f in bm.faces if len(f.verts) > 4]
    if ngons:
        bmesh.ops.triangulate(bm, faces=ngons, quad_method="BEAUTY", ngon_method="BEAUTY")
    bm.normal_update()
    cos_t = math.cos(math.radians(sharp_deg))
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        lf = e.link_faces
        e.smooth = not (len(lf) != 2 or lf[0].normal.dot(lf[1].normal) < cos_t)
    bm.to_mesh(me)
    bm.free()
    me.uv_layers.active = me.uv_layers["UVMap"]
    me.uv_layers["UVMap"].active_render = True
    return me


# =============================================================================
# 4. PRIMITIVE BUILDERS (design units)
# =============================================================================


def g_ellipsoid(radii, nu=12, nv=8, pole_axis="Z"):
    g = Geo()
    top = g.vert((0, 0, 1))
    rings = []
    for i in range(1, nv):
        phi = math.pi * i / nv
        rings.append([g.vert((math.sin(phi) * math.cos(2 * math.pi * k / nu),
                              math.sin(phi) * math.sin(2 * math.pi * k / nu),
                              math.cos(phi))) for k in range(nu)])
    bot = g.vert((0, 0, -1))
    for k in range(nu):
        k2 = (k + 1) % nu
        g.face((top, rings[0][k], rings[0][k2]))
        for i in range(len(rings) - 1):
            g.face((rings[i][k], rings[i + 1][k], rings[i + 1][k2], rings[i][k2]))
        g.face((bot, rings[-1][k2], rings[-1][k]))
    rx, ry, rz = radii
    out = []
    for p in g.v:
        if pole_axis == "Y":                    # poles front/back: smooth front silhouette
            p = Vector((p.x, -p.z, p.y))
        out.append(Vector((p.x * rx, p.y * ry, p.z * rz)))
    g.v = out
    return g


def g_cone(rx, ry, h, n=6, phase=0.0):
    g = Geo()
    c = g.vert((0, 0, 0))
    apex = g.vert((0, 0, h))
    ring = [g.vert((rx * math.cos(phase + 2 * math.pi * k / n), ry * math.sin(phase + 2 * math.pi * k / n), 0))
            for k in range(n)]
    for k in range(n):
        k2 = (k + 1) % n
        g.face((c, ring[k2], ring[k]))
        g.face((ring[k], ring[k2], apex))
    return g


def g_box(sx, sy, sz):
    g = Geo()
    vs = [g.vert((x * sx / 2, y * sy / 2, z * sz / 2)) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    for q in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
        g.face([vs[i] for i in q])
    return g


def g_cylinder(r, h, n=8):
    """Closed cylinder along local Z, centred."""
    g = Geo()
    bot = [g.vert((r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n), -h / 2)) for k in range(n)]
    top = [g.vert((r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n), h / 2)) for k in range(n)]
    cb, ct = g.vert((0, 0, -h / 2)), g.vert((0, 0, h / 2))
    for k in range(n):
        k2 = (k + 1) % n
        g.face((bot[k], bot[k2], top[k2], top[k]))
        g.face((cb, bot[k2], bot[k]))
        g.face((ct, top[k], top[k2]))
    return g


def g_link(lx, ly, wire, nmaj=6, nmin=4):
    """Chain link / jump ring: elongated torus in local XY plane (long axis X)."""
    g = Geo()
    grid = []
    zax = Vector((0, 0, 1))
    for k in range(nmaj):
        a = 2 * math.pi * k / nmaj
        c = Vector((lx * math.cos(a), ly * math.sin(a), 0))
        nr = Vector((math.cos(a) / max(lx, 1e-6), math.sin(a) / max(ly, 1e-6), 0)).normalized()
        row = []
        for m in range(nmin):
            b = 2 * math.pi * m / nmin + math.pi / nmin
            row.append(g.vert(c + wire * (math.cos(b) * nr + math.sin(b) * zax)))
        grid.append(row)
    for k in range(nmaj):
        k2 = (k + 1) % nmaj
        for m in range(nmin):
            m2 = (m + 1) % nmin
            g.face((grid[k][m], grid[k2][m], grid[k2][m2], grid[k][m2]))
    return g


def star_outline(R, r, n=5, rot_deg=0.0):
    pts = []
    for i in range(2 * n):
        a = math.radians(90 + rot_deg) + math.pi * i / n
        rad = R if i % 2 == 0 else r
        pts.append(Vector((rad * math.cos(a), rad * math.sin(a))))
    return pts


def offset_polygon(pts, d):
    """Inward offset of a CCW polygon by distance d (miter join)."""
    n = len(pts)
    out = []
    for i in range(n):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]
        e1, e2 = (p1 - p0).normalized(), (p2 - p1).normalized()
        n1, n2 = Vector((-e1.y, e1.x)), Vector((-e2.y, e2.x))
        miter = (n1 + n2).normalized()
        out.append(p1 + miter * (d / max(0.2, miter.dot(n1))))
    return out


# =============================================================================
# 5. RIBBON BUILDERS (stylised fabric)
# =============================================================================


def _sheet_solid(P, N, closed_u, th, U, V, Vn, mat=0):
    """Thick fabric sheet from an outer grid P[i][j] with outward normals N[i][j].

    Writes three UV sets: UVMap (initial islands), FabricUV (arc-length print space, design
    units) and FabricEdge (x = |v| across the ribbon: 0 centre -> 1 selvedge)."""
    g = Geo(fabric=True)
    rows, cols = len(P), len(P[0])
    O = [[g.vert(P[i][j]) for j in range(cols)] for i in range(rows)]
    I = [[g.vert(P[i][j] - N[i][j] * th) for j in range(cols)] for i in range(rows)]
    nseg = rows if closed_u else rows - 1
    iv = 10.0   # UV offset separating the inner island
    for i in range(nseg):
        i2 = (i + 1) % rows
        ua, ub = U[i], U[i + 1]
        for j in range(cols - 1):
            fuv = [(ua, V[i][j]), (ub, V[i2][j]), (ub, V[i2][j + 1]), (ua, V[i][j + 1])]
            edge = [(abs(Vn[j]), 0), (abs(Vn[j]), 0), (abs(Vn[j + 1]), 0), (abs(Vn[j + 1]), 0)]
            g.face((O[i][j], O[i2][j], O[i2][j + 1], O[i][j + 1]), mat,
                   UVMap=fuv, FabricUV=fuv, FabricEdge=edge)
            iuv = [(u, v + iv) for (u, v) in fuv]
            g.face((I[i][j + 1], I[i2][j + 1], I[i2][j], I[i][j]), mat,
                   UVMap=iuv[::-1], FabricUV=fuv[::-1], FabricEdge=edge[::-1])
        # selvedge rims (UV: extension of the outer island)
        for j, sgn in ((0, -1), (cols - 1, 1)):
            r_uv = [(ua, V[i][j]), (ua, V[i][j] + sgn * th), (ub, V[i2][j] + sgn * th), (ub, V[i2][j])]
            g.face((O[i][j], I[i][j], I[i2][j], O[i2][j]), mat,
                   UVMap=r_uv, FabricUV=r_uv, FabricEdge=[(1, 0)] * 4)
    if not closed_u:
        for i, uo in ((0, 20.0), (rows - 1, 22.0)):
            for j in range(cols - 1):
                c_uv = [(uo + V[i][j], 0), (uo + V[i][j + 1], 0), (uo + V[i][j + 1], th), (uo + V[i][j], th)]
                g.face((O[i][j], O[i][j + 1], I[i][j + 1], I[i][j]), mat,
                       UVMap=c_uv, FabricUV=c_uv, FabricEdge=[(1, 0)] * 4)
    return g


def build_loop(side, center, L, H, D, pinch, tilt, cup=8.0, x0=0.03, nu=18, nv=4, th=0.012,
               puff=0.032, fold_amp=0.010, fold_n=1.5, phase=0.0, sag=0.02, tip_round=0.55):
    """One puffy bow loop: a flattened fabric tube pinched at the knot, rounded at the tip."""
    pts = []
    for i in range(nu):
        t_ = 2 * math.pi * i / nu
        s = math.sin(t_)
        pts.append(Vector((x0 + (L - x0) * (1 - math.cos(t_)) / 2, -(D / 2) * math.copysign(abs(s) ** 0.75, s))))
    cx = (x0 + L) / 2
    R = Matrix.Rotation(math.radians(-cup), 3, "Z") @ Matrix.Rotation(math.radians(-tilt), 3, "Y")
    P, N, V = [], [], []
    for i in range(nu):
        a, b = pts[i - 1], pts[(i + 1) % nu]
        tx, ty = b.x - a.x, b.y - a.y
        nrm = Vector((ty, -tx, 0)).normalized()
        if (pts[i].x - cx) * nrm.x + pts[i].y * nrm.y < 0:
            nrm = -nrm
        t = min(1.0, max(0.0, (pts[i].x - x0) / (L - x0)))
        rise = math.sin(min(t / 0.8, 1.0) * math.pi / 2) ** 1.25
        h = pinch + (H - pinch) * rise
        if t > 0.74:
            r = (t - 0.74) / 0.26
            h *= math.sqrt(max(0.0, 1 - tip_round * r * r))
        bulge = smoothstep(0.0, 0.2, t) * (0.45 + 0.55 * math.sin(math.pi * min(t, 1.0)))
        prow, nrow, vrow = [], [], []
        for j in range(nv + 1):
            v = -1 + 2 * j / nv
            off = puff * (1 - v * v) * bulge
            fold = fold_amp * math.sin(math.pi * fold_n * v + phase) * (1 - t) ** 1.2 * smoothstep(0.0, 0.12, t)
            p = Vector((pts[i].x, pts[i].y, v * h / 2)) + nrm * (off + fold)
            p.z -= sag * t * t
            p = R @ p
            n_w = R @ nrm
            if side < 0:
                p.x, n_w = -p.x, Vector((-n_w.x, n_w.y, n_w.z))
            prow.append(p + center)
            nrow.append(n_w)
            vrow.append(v * h / 2)
        P.append(prow)
        N.append(nrow)
        V.append(vrow)
    mid = nv // 2
    U = [0.0]
    for i in range(nu):
        U.append(U[-1] + (P[(i + 1) % nu][mid] - P[i][mid]).length)
    Vn = [-1 + 2 * j / nv for j in range(nv + 1)]
    return _sheet_solid(P, N, True, th, U, V, Vn)


def _bezier(p0, p1, p2, p3, s):
    u = 1 - s
    return u ** 3 * p0 + 3 * u * u * s * p1 + 3 * u * s * s * p2 + s ** 3 * p3


def _bezier_d(p0, p1, p2, p3, s):
    u = 1 - s
    return 3 * u * u * (p1 - p0) + 6 * u * s * (p2 - p1) + 3 * s * s * (p3 - p2)


def build_tail(top, c1, c2, end, width, twist=35.0, nu=9, nv=4, th=0.011, notch=0.075, taper=0.5,
               cup=0.012, flare=0.12, side=1):
    """Long ribbon tail with twist, soft cupping and a dovetail (V-cut) end."""
    p0, p1, p2, p3 = Vector(top), Vector(top) + Vector(c1), Vector(top) + Vector(c2), Vector(top) + Vector(end)
    length = (p3 - p0).length
    P, N, V = [], [], []
    for i in range(nu + 1):
        prow, nrow, vrow = [], [], []
        for j in range(nv + 1):
            v = -1 + 2 * j / nv
            s = i / nu
            if i == nu:
                s = 1 - (notch / (length * 1.15)) * (1 - abs(v))
            c = _bezier(p0, p1, p2, p3, s)
            T = _bezier_d(p0, p1, p2, p3, s).normalized()
            w0 = Vector((1, 0, 0))
            W = (w0 - w0.dot(T) * T).normalized()
            W = Matrix.Rotation(math.radians(twist * s * side), 3, T) @ W
            F = W.cross(T).normalized()           # facing normal
            if F.y > 0:
                F = -F
            w = width * (taper + (1 - taper) * smoothstep(0, 0.4, s)) * (1 + flare * s)
            p = c + W * (v * w / 2) + F * cup * (1 - v * v)
            prow.append(p)
            nrow.append(F)
            vrow.append(v * w / 2)
        P.append(prow)
        N.append(nrow)
        V.append(vrow)
    mid = nv // 2
    U = [0.0]
    for i in range(nu):
        U.append(U[-1] + (P[i + 1][mid] - P[i][mid]).length)
    Vn = [-1 + 2 * j / nv for j in range(nv + 1)]
    return _sheet_solid(P, N, False, th, U, V, Vn)


def build_knot(center, w=0.15, hy=0.078, hz=0.098, n=12):
    """Centre knot: a gathered band wrapped around the pinched loops (barrel around X)."""
    g = Geo()
    rings_x = (-1.0, -0.45, 0.45, 1.0)
    scales = (0.84, 1.0, 1.0, 0.84)
    rings = []
    for rx, sc in zip(rings_x, scales):
        ring = []
        for k in range(n):
            a = 2 * math.pi * k / n
            ca, sa = math.cos(a), math.sin(a)
            gather = 1 + (0.05 * math.sin(3 * a + 0.6) if abs(rx) < 0.9 else 0)
            y = hy * math.copysign(abs(ca) ** 0.8, ca) * sc * gather
            z = hz * math.copysign(abs(sa) ** 0.8, sa) * sc * gather
            ring.append(g.vert(center + Vector((rx * w / 2, y, z))))
        rings.append(ring)
    c0 = g.vert(center + Vector((-w / 2 * 0.97, 0, 0)))
    c1 = g.vert(center + Vector((w / 2 * 0.97, 0, 0)))
    for k in range(n):
        k2 = (k + 1) % n
        for r in range(len(rings) - 1):
            g.face((rings[r][k], rings[r + 1][k], rings[r + 1][k2], rings[r][k2]))
        g.face((c0, rings[0][k2], rings[0][k]))
        g.face((c1, rings[-1][k], rings[-1][k2]))
    return g


def build_clip_base(length=0.34, width=0.085, th=0.014, gap=0.008, n_end=7):
    """Snap-clip style base: two stadium-shaped metal blades + a hinge, behind the bow.
    The back blade's rear face lies on the local y = 0 plane (the contact plane)."""
    g = Geo()
    hw = width / 2
    cx = length / 2 - hw
    outline = []
    for k in range(n_end + 1):
        a = -math.pi / 2 + math.pi * k / n_end
        outline.append(Vector((cx + hw * math.cos(a), hw * math.sin(a))))
    for k in range(n_end + 1):
        a = math.pi / 2 + math.pi * k / n_end
        outline.append(Vector((-cx + hw * math.cos(a), hw * math.sin(a))))

    def plate(y0, y1, scale=1.0):
        pg = Geo()
        back = [pg.vert((p.x * scale, y0, p.y * scale)) for p in outline]
        front = [pg.vert((p.x * scale, y1, p.y * scale)) for p in outline]
        n = len(outline)
        for k in range(n):
            k2 = (k + 1) % n
            pg.face((back[k], back[k2], front[k2], front[k]))
        # caps as quad strips (no n-gons): pair the two semicircles
        half = n // 2
        for ring in (back, front):
            for k in range(half - 1):
                a0, a1 = ring[k], ring[k + 1]
                b0, b1 = ring[n - 1 - k], ring[n - 2 - k]
                pg.face((a0, a1, b1, b0))
        return pg

    g.merge(plate(0.0, -th))
    g.merge(plate(-(th + gap), -(2 * th + gap), scale=0.94))
    hinge = g_cylinder(0.011, width * 0.8, n=8)
    hinge.transform(Matrix.Translation((cx + hw * 0.35, -(th + gap / 2), 0)))
    g.merge(hinge)
    return g


# =============================================================================
# 6. CAT PLUSHIE (single object, multi-material)
# =============================================================================

CAT_MATS = ("Plush", "Eye", "Shine", "Blush", "InnerEar", "Mouth")


def build_cat(hc, head_r=(0.122, 0.092, 0.102), mirror=1):
    """Mini cat plushie centred on head centre `hc` (design units). Material indices follow
    CAT_MATS. Every element is a closed shell (watertight)."""
    M = {n: i for i, n in enumerate(CAT_MATS)}
    g = Geo()
    rx, ry, rz = head_r

    def surf(dx, dz, sink=0.0):
        """Point + normal on the head's front surface at offset (dx, dz) from the centre."""
        k = 1 - (dx / rx) ** 2 - (dz / rz) ** 2
        dy = -ry * math.sqrt(max(0.0, k))
        n = Vector((dx / rx ** 2, dy / ry ** 2, dz / rz ** 2)).normalized()
        return hc + Vector((dx, dy, dz)) - n * sink, n

    def put(geo, dx, dz, sink, mat, spin=0.0):
        p, n = surf(dx, dz, sink)
        m = frame_from_normal(p, n)
        if spin:
            m = m @ Matrix.Rotation(math.radians(spin), 4, "Y")
        g.merge(geo.transform(m), mat)

    # head (poles front/back -> clean round silhouette from the front)
    g.merge(g_ellipsoid(head_r, nu=14, nv=8, pole_axis="Y").transform(Matrix.Translation(hc)), M["Plush"])
    # pointed ears + pink inner ears
    for sgn in (-1, 1):
        a = math.radians(38 * sgn)
        base = hc + Vector((rx * 0.98 * math.sin(a), 0.004, rz * 0.98 * math.cos(a)))
        nrm = Vector((math.sin(a) / rx, 0, math.cos(a) / rz)).normalized()
        axis = (nrm + Vector((0.10 * sgn, 0, 0))).normalized()
        fr = frame_from_normal(Vector((0, 0, 0)), Vector((0, -1, 0)))
        z = axis
        x = Vector((0, 1, 0)).cross(z).normalized()
        y = z.cross(x)
        ear_m = basis(base - axis * 0.028, x, y, z)
        g.merge(g_cone(0.052, 0.030, 0.105, n=6, phase=math.pi / 6).transform(ear_m), M["Plush"])
        inner_m = basis(base - axis * 0.012 + Vector((0, -0.017, 0)), x, y, z)
        g.merge(g_cone(0.030, 0.012, 0.072, n=6, phase=math.pi / 6).transform(inner_m), M["InnerEar"])
        del fr
    # eyes (vertical glossy ovals) + highlights
    for sgn in (-1, 1):
        ex, ez = 0.047 * sgn, 0.006
        put(g_ellipsoid((0.0175, 0.012, 0.026), nu=8, nv=4), ex, ez, 0.004, M["Eye"])
        sx_, sz_ = ex + 0.0055 * sgn * -mirror, ez + 0.010
        p, n = surf(sx_, sz_)
        g.merge(g_ellipsoid((0.0062, 0.0062, 0.0062), nu=6, nv=3).transform(Matrix.Translation(p - n * 0.006 + n * 0.0135)),
                M["Shine"])
    # blush
    for sgn in (-1, 1):
        put(g_ellipsoid((0.024, 0.0085, 0.013), nu=8, nv=3), 0.083 * sgn, -0.030, 0.0045, M["Blush"])
    # X-shaped mouth
    for spin in (45, -45):
        put(g_box(0.034, 0.010, 0.0072), 0.0, -0.036, 0.0025, M["Mouth"], spin=spin)
    # tiny body, paws and feet
    bc = hc + Vector((0, 0.03, -0.125))
    g.merge(g_ellipsoid((0.080, 0.068, 0.078), nu=10, nv=6).transform(Matrix.Translation(bc)), M["Plush"])
    for sgn in (-1, 1):
        g.merge(g_ellipsoid((0.025, 0.026, 0.021), nu=6, nv=4).transform(
            Matrix.Translation(bc + Vector((0.038 * sgn, -0.058, -0.028)))), M["Plush"])
        g.merge(g_ellipsoid((0.029, 0.033, 0.020), nu=6, nv=4).transform(
            Matrix.Translation(bc + Vector((0.050 * sgn, -0.030, -0.068)))), M["Plush"])
    return g


# =============================================================================
# 7. METAL CHARMS + CHAINS
# =============================================================================


def _place_xz(g, center, rot_deg=0.0, tilt_deg=0.0):
    """Charms are modelled in the XZ plane (facing -Y); rotate in-plane then tilt."""
    m = Matrix.Translation(center) @ Matrix.Rotation(math.radians(tilt_deg), 4, "X") @ \
        Matrix.Rotation(math.radians(rot_deg), 4, "Y")
    return g.transform(m)


def build_star_frame(R=0.105, r=0.050, frame=0.022, depth=0.032):
    """Chunky chrome star OUTLINE with a raised ridge and an open centre."""
    outer2 = star_outline(R, r)
    inner2 = offset_polygon(outer2, frame)
    mid2 = [(a + b) / 2 for a, b in zip(outer2, inner2)]
    g = Geo()

    def ring(pts, y):
        return [g.vert((p.x, y, p.y)) for p in pts]

    ob, of = ring(outer2, depth * 0.35), ring(outer2, -depth * 0.25)
    rf = ring(mid2, -depth * 0.65)
    inf, ib = ring(inner2, -depth * 0.25), ring(inner2, depth * 0.35)
    n = len(outer2)
    for k in range(n):
        k2 = (k + 1) % n
        for a, b in ((ob, of), (of, rf), (rf, inf), (inf, ib), (ib, ob)):
            g.face((a[k], a[k2], b[k2], b[k]))
    return g


def build_star_puffy(R=0.065, r=0.030, depth=0.034, rim=0.006):
    """Faceted 'puffy' star charm (classic 3D star)."""
    pts = star_outline(R, r)
    g = Geo()
    f_ring = [g.vert((p.x, -rim, p.y)) for p in pts]
    b_ring = [g.vert((p.x, rim, p.y)) for p in pts]
    fc, bc = g.vert((0, -depth, 0)), g.vert((0, depth * 0.6, 0))
    n = len(pts)
    for k in range(n):
        k2 = (k + 1) % n
        g.face((f_ring[k], f_ring[k2], fc))
        g.face((b_ring[k2], b_ring[k], bc))
        g.face((f_ring[k], b_ring[k], b_ring[k2], f_ring[k2]))
    return g


def build_cross(height=0.16, width=0.10, bar=0.030, depth=0.024, bail=True):
    """Latin cross in the XZ plane, top (hang point) at origin, hanging down -Z.
    Built from quads only, front face slightly domed by a chamfer ring."""
    g = Geo()
    zc = -height * 0.30
    xs = (-width / 2, -bar / 2, bar / 2, width / 2)
    zs = (-height, zc - bar / 2, zc + bar / 2, -0.0)
    cells = {(1, 0), (0, 1), (1, 1), (2, 1), (1, 2)}
    ch = 0.0045  # chamfer
    yf, yb = -depth / 2, depth / 2

    def vid(layer, xi, zi):
        key = (layer, xi, zi)
        if key not in cache:
            x, z = xs[xi], zs[zi]
            if layer in ("fi", "bi"):
                # inset toward the cross interior for the chamfer
                cxs = [c for c in cells if c[0] in (xi - 1, xi) and c[1] in (zi - 1, zi)]
                mx = sum(1 if c[0] == xi else -1 for c in cxs)
                mz = sum(1 if c[1] == zi else -1 for c in cxs)
                if len(cxs) in (1, 3):
                    x += ch * (1 if mx > 0 else -1) * (1 if len(cxs) == 1 else -1)
                    z += ch * (1 if mz > 0 else -1) * (1 if len(cxs) == 1 else -1)
                elif len(cxs) == 2:
                    if all(c[0] == cxs[0][0] for c in cxs):
                        x += ch * (1 if cxs[0][0] == xi else -1)
                    else:
                        z += ch * (1 if cxs[0][1] == zi else -1)
            y = {"fo": yf * 0.55, "fi": yf, "bo": yb * 0.55, "bi": yb}[layer]
            cache[key] = g.vert((x, y, z))
        return cache[key]

    cache = {}
    for (xi, zi) in cells:
        q = [(xi, zi), (xi + 1, zi), (xi + 1, zi + 1), (xi, zi + 1)]
        g.face([vid("fi", *c) for c in q])
        g.face([vid("bi", *c) for c in q][::-1])
    # outline edges = edges used by exactly one cell
    edges = {}
    for (xi, zi) in cells:
        q = [(xi, zi), (xi + 1, zi), (xi + 1, zi + 1), (xi, zi + 1)]
        for a, b in zip(q, q[1:] + q[:1]):
            key = tuple(sorted((a, b)))
            edges[key] = edges.get(key, 0) + 1
    for (a, b), cnt in edges.items():
        if cnt != 1:
            continue
        g.face((vid("fi", *a), vid("fo", *a), vid("fo", *b), vid("fi", *b)))
        g.face((vid("fo", *a), vid("bo", *a), vid("bo", *b), vid("fo", *b)))
        g.face((vid("bo", *a), vid("bi", *a), vid("bi", *b), vid("bo", *b)))
    g.transform(Matrix.Translation((0, 0, -0.022)))
    if bail:
        ring = g_link(0.013, 0.013, 0.0042, nmaj=6, nmin=4)
        ring.transform(Matrix.Translation((0, 0, -0.008)) @ Matrix.Rotation(math.pi / 2, 4, "Y") @
                       Matrix.Rotation(math.pi / 2, 4, "X"))
        g.merge(ring)
    return g


def build_heart(width=0.13, depth=0.036, n=18, bail=True):
    """Puffy chrome heart in the XZ plane; hang point (top notch) at origin."""
    raw = []
    for k in range(n):
        t = 2 * math.pi * k / n
        raw.append(Vector((16 * math.sin(t) ** 3, 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))))
    xs = [p.x for p in raw]
    s = width / (max(xs) - min(xs))
    pts = [p * s for p in raw]
    top = max(p.y for p in pts)
    pts = [Vector((p.x, p.y - top)) for p in pts]
    ctr = Vector((0, min(p.y for p in pts) * 0.45))
    g = Geo()
    rim_f = [g.vert((p.x, -0.005, p.y)) for p in pts]
    rim_b = [g.vert((p.x, 0.005, p.y)) for p in pts]
    mid_f = [g.vert((ctr.x + (p.x - ctr.x) * 0.62, -depth * 0.72, ctr.y + (p.y - ctr.y) * 0.62)) for p in pts]
    mid_b = [g.vert((ctr.x + (p.x - ctr.x) * 0.62, depth * 0.40, ctr.y + (p.y - ctr.y) * 0.62)) for p in pts]
    cf, cb = g.vert((ctr.x, -depth, ctr.y)), g.vert((ctr.x, depth * 0.55, ctr.y))
    for k in range(n):
        k2 = (k + 1) % n
        g.face((rim_b[k], rim_f[k], rim_f[k2], rim_b[k2]))
        g.face((rim_f[k], mid_f[k], mid_f[k2], rim_f[k2]))
        g.face((mid_f[k], cf, mid_f[k2]))
        g.face((rim_b[k2], mid_b[k2], mid_b[k], rim_b[k]))
        g.face((mid_b[k2], cb, mid_b[k]))
    g.transform(Matrix.Translation((0, 0, -0.016)))
    if bail:
        ring = g_link(0.012, 0.012, 0.004, nmaj=6, nmin=4)
        ring.transform(Matrix.Translation((0, 0, -0.004)) @ Matrix.Rotation(math.pi / 2, 4, "Y") @
                       Matrix.Rotation(math.pi / 2, 4, "X"))
        g.merge(ring)
    return g


def sample_path(points, spacing):
    """Resample a dense polyline at equal arc-length spacing -> (positions, tangents)."""
    d = [0.0]
    for a, b in zip(points, points[1:]):
        d.append(d[-1] + (b - a).length)
    total = d[-1]
    count = max(2, int(total / spacing) + 1)
    out, tang = [], []
    j = 0
    for i in range(count):
        s = min(total, i * spacing + (total - (count - 1) * spacing) / 2)
        while j < len(d) - 2 and d[j + 1] < s:
            j += 1
        f = (s - d[j]) / max(1e-9, d[j + 1] - d[j])
        out.append(points[j].lerp(points[j + 1], f))
        tang.append((points[j + 1] - points[j]).normalized())
    return out, tang


def build_chain(points, link_len=0.060, link_w=0.040, wire=0.0085, nmaj=6, nmin=4,
                view=Vector((0, -1, 0))):
    """Interlocking chain links along a polyline. Even links face the viewer, odd links are
    turned 90 degrees, like a real cable chain."""
    pitch = link_len - 2.25 * wire
    centers, tangents = sample_path(points, pitch)
    g = Geo()
    for k, (c, T) in enumerate(zip(centers, tangents)):
        n0 = (view - view.dot(T) * T).normalized()
        B = n0.cross(T).normalized() if k % 2 == 0 else n0
        Z = T.cross(B).normalized()
        link = g_link(link_len / 2 - wire, link_w / 2 - wire, wire, nmaj, nmin)
        g.merge(link.transform(basis(c, T, B, Z)))
    return g, centers


def bezier_points(p0, p1, p2, p3, n=64):
    p0, p1, p2, p3 = map(Vector, (p0, p1, p2, p3))
    return [_bezier(p0, p1, p2, p3, i / (n - 1)) for i in range(n)]


# =============================================================================
# 8. TEXTURE SOURCES + MATERIALS
# =============================================================================


def make_print_tile(path, size=256, ss=4):
    """Fabric print mask tile: small Latin cross, 4-point sparkle and dots (anti-aliased)."""
    n = size * ss
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32) / n
    m = np.zeros((n, n), np.float32)

    def rect(cx, cy, w, h):
        return (np.abs(xx - cx) < w / 2) & (np.abs(yy - cy) < h / 2)

    cross = rect(0.27, 0.30, 0.052, 0.27) | rect(0.27, 0.245, 0.17, 0.048)
    dx, dy = np.abs(xx - 0.74), np.abs(yy - 0.72)
    sparkle = (np.sqrt(dx) + np.sqrt(dy)) < np.sqrt(0.105)
    dots = (np.hypot(xx - 0.76, yy - 0.22) < 0.020) | (np.hypot(xx - 0.20, yy - 0.80) < 0.015)
    m[cross | sparkle | dots] = 1.0
    m = m.reshape(size, ss, size, ss).mean(axis=(1, 3))
    save_png(m, path, mode="L")
    return path


def _mix(nt, fac, a, b, blend="MIX"):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "RGBA"
    n.blend_type = blend
    ins = {s.identifier: s for s in n.inputs}
    for key, val in (("Factor_Float", fac), ("A_Color", a), ("B_Color", b)):
        if isinstance(val, bpy.types.NodeSocket):
            nt.links.new(val, ins[key])
        else:
            ins[key].default_value = val
    return [s for s in n.outputs if s.identifier == "Result_Color"][0]


def _rgb(nt, col):
    n = nt.nodes.new("ShaderNodeRGB")
    n.outputs[0].default_value = col
    return n.outputs[0]


def _new_mat(name):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    return m, m.node_tree


def _finish(m, nt, bsdf, export_color, metallic, roughness, viewport):
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.name = "MAIN_OUT"
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    # bake helpers: Emission of the export colour -> secondary output (inactive)
    rr = nt.nodes.new("NodeReroute")
    rr.name = "EXPORT_COLOR"
    nt.links.new(export_color, rr.inputs[0])
    emi = nt.nodes.new("ShaderNodeEmission")
    emi.name = "BAKE_EMIT"
    emi.inputs["Strength"].default_value = 1.0
    nt.links.new(rr.outputs[0], emi.inputs["Color"])
    scalar = nt.nodes.new("ShaderNodeRGB")
    scalar.name = "BAKE_SCALAR"
    bake_out = nt.nodes.new("ShaderNodeOutputMaterial")
    bake_out.name = "BAKE_OUT"
    nt.links.new(emi.outputs[0], bake_out.inputs["Surface"])
    img = nt.nodes.new("ShaderNodeTexImage")
    img.name = "BAKE_TARGET"
    out.is_active_output = True
    m["nyk_metallic"] = float(metallic)
    m["nyk_roughness"] = float(roughness)
    m.diffuse_color = viewport
    m.metallic = metallic
    m.roughness = roughness
    for i, node in enumerate(nt.nodes):
        node.location = ((i % 6) * 220 - 600, -(i // 6) * 220)
    return m


def mat_fabric(name, cols, tile_img, tile_size=0.075):
    base, prnt, edge = (hexcol(c) for c in cols)
    m, nt = _new_mat(name)
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "FabricUV"
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / tile_size, 1 / tile_size, 1)
    nt.links.new(uv.outputs["UV"], mp.inputs["Vector"])
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = tile_img
    tex.interpolation = "Linear"
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    euv = nt.nodes.new("ShaderNodeUVMap")
    euv.uv_map = "FabricEdge"
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(euv.outputs["UV"], sep.inputs[0])
    a = nt.nodes.new("ShaderNodeMapRange")
    a.interpolation_type = "SMOOTHSTEP"
    a.inputs["From Min"].default_value, a.inputs["From Max"].default_value = 0.74, 0.79
    nt.links.new(sep.outputs["X"], a.inputs["Value"])
    b = nt.nodes.new("ShaderNodeMapRange")
    b.interpolation_type = "SMOOTHSTEP"
    b.inputs["From Min"].default_value, b.inputs["From Max"].default_value = 0.86, 0.91
    b.inputs["To Min"].default_value, b.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(sep.outputs["X"], b.inputs["Value"])
    stripe = nt.nodes.new("ShaderNodeMath")
    stripe.operation = "MULTIPLY"
    nt.links.new(a.outputs[0], stripe.inputs[0])
    nt.links.new(b.outputs[0], stripe.inputs[1])
    pf = nt.nodes.new("ShaderNodeMath")
    pf.operation = "MULTIPLY"
    pf.inputs[1].default_value = 0.9
    nt.links.new(tex.outputs["Color"], pf.inputs[0])
    col = _mix(nt, pf.outputs[0], base, prnt)
    col = _mix(nt, stripe.outputs[0], col, edge)
    # satin grain (streaks along the ribbon) + stitched edge stripe as bump
    grain_map = nt.nodes.new("ShaderNodeMapping")
    grain_map.inputs["Scale"].default_value = (30.0, 260.0, 1.0)
    nt.links.new(uv.outputs["UV"], grain_map.inputs["Vector"])
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.0
    noise.inputs["Detail"].default_value = 3.0
    nt.links.new(grain_map.outputs["Vector"], noise.inputs["Vector"])
    bump1 = nt.nodes.new("ShaderNodeBump")
    bump1.inputs["Strength"].default_value = 0.30
    bump1.inputs["Distance"].default_value = 0.0004
    nt.links.new(noise.outputs["Fac"], bump1.inputs["Height"])
    bump2 = nt.nodes.new("ShaderNodeBump")
    bump2.inputs["Strength"].default_value = 0.35
    bump2.inputs["Distance"].default_value = 0.0012
    nt.links.new(stripe.outputs[0], bump2.inputs["Height"])
    nt.links.new(bump1.outputs["Normal"], bump2.inputs["Normal"])
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.40
    bsdf.inputs["Specular IOR Level"].default_value = 0.45
    bsdf.inputs["Sheen Weight"].default_value = 0.45
    bsdf.inputs["Sheen Roughness"].default_value = 0.35
    nt.links.new(bump2.outputs["Normal"], bsdf.inputs["Normal"])
    return _finish(m, nt, bsdf, col, 0.0, 0.40, base)


def mat_plain(name, hexc, rough=0.5, metal=0.0, sheen=0.0, coat=0.0, emit=0.0, sss=0.0,
              bump_scale=0.0, bump_strength=0.0, chrome_fake=False):
    c = hexcol(hexc)
    m, nt = _new_mat(name)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = c
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Sheen Weight"].default_value = sheen
    bsdf.inputs["Coat Weight"].default_value = coat
    bsdf.inputs["Subsurface Weight"].default_value = sss
    if emit:
        bsdf.inputs["Emission Color"].default_value = c
        bsdf.inputs["Emission Strength"].default_value = emit
    if bump_strength:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = bump_scale
        noise.inputs["Detail"].default_value = 4.0
        nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_strength
        bump.inputs["Distance"].default_value = 0.0003
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    export = _rgb(nt, c)
    if chrome_fake:
        # Unlit-friendly "chrome" for the baked colour map: bright when facing up, darker below
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(geo.outputs["Normal"], sep.inputs[0])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = -1.0, 1.0
        nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        els = ramp.color_ramp.elements
        els[0].position, els[0].color = 0.0, (0.30, 0.30, 0.33, 1)
        els[1].position, els[1].color = 1.0, (1.0, 1.0, 1.0, 1)
        e = els.new(0.55)
        e.color = (0.62, 0.62, 0.66, 1)
        nt.links.new(mr.outputs[0], ramp.inputs["Fac"])
        export = _mix(nt, 1.0, ramp.outputs["Color"], c, "MULTIPLY")
    return _finish(m, nt, bsdf, export, metal, rough, c)


def build_materials(tex_dir):
    os.makedirs(os.path.join(tex_dir, "Source"), exist_ok=True)
    tile_path = make_print_tile(os.path.join(tex_dir, "Source", "Fabric_Print_Tile.png"))
    tile = bpy.data.images.load(tile_path, check_existing=True)
    tile.colorspace_settings.name = "Non-Color"
    mats = {}
    for var in VARIANTS:
        mats[("Ribbon_Primary", var["key"])] = mat_fabric(f"NYK_Ribbon_Primary_{var['key']}", var["primary"], tile)
        mats[("Ribbon_Secondary", var["key"])] = mat_fabric(f"NYK_Ribbon_Secondary_{var['key']}", var["secondary"], tile)
    mats["Plush"] = mat_plain("NYK_Cat_Plush", COL["cat"], rough=0.78, sheen=0.9, sss=0.06,
                              bump_scale=700.0, bump_strength=0.05)
    mats["Eye"] = mat_plain("NYK_Cat_Eye", COL["eye"], rough=0.08, coat=1.0)
    mats["Shine"] = mat_plain("NYK_Cat_EyeShine", COL["shine"], rough=0.2, emit=0.4)
    mats["Blush"] = mat_plain("NYK_Cat_Blush", COL["blush"], rough=0.85, sheen=0.5)
    mats["InnerEar"] = mat_plain("NYK_Cat_InnerEar", COL["inner_ear"], rough=0.8, sheen=0.5)
    mats["Mouth"] = mat_plain("NYK_Cat_Mouth", COL["mouth"], rough=0.6)
    mats["Chrome"] = mat_plain("NYK_Metal_Chrome", COL["chrome"], rough=0.13, metal=1.0, chrome_fake=True)
    mats["ClipBase"] = mat_plain("NYK_Metal_ClipBase", COL["clip_base"], rough=0.32, metal=1.0, chrome_fake=True)
    # avatar proxy materials (not exported)
    mats["Skin"] = mat_plain("NYK_Proxy_Skin", COL["skin"], rough=0.55)
    mats["Top"] = mat_plain("NYK_Proxy_Top", COL["top"], rough=0.6, sheen=0.3)
    mats["Hair"] = mat_plain("NYK_Proxy_Hair", COL["hair"], rough=0.32, sheen=0.4, coat=0.2)
    return mats


# =============================================================================
# 9. CLIP ASSEMBLY
# =============================================================================


def clip_layout(side):
    """Design-unit layout of one clip. m = +1 for the left clip, -1 for the right clip so that
    m*x > 0 is always the clip half that sits toward the back/outside of the head."""
    m = 1 if side == "LEFT" else -1
    parts = []          # (part_name, collection_key, Geo, material_keys, pivot)

    # --- clip base (contact plane y = 0) ------------------------------------------------
    parts.append(("Base_SnapClip", "Base", build_clip_base(), ["ClipBase"], Vector((0, 0, 0))))

    # --- ribbon -----------------------------------------------------------------------
    bow_c = Vector((0, -0.128, 0.0))
    big = dict(D=0.13, pinch=0.055, puff=0.030, nu=18, nv=4, th=0.012, tip_round=0.6)
    small = dict(D=0.10, pinch=0.045, puff=0.024, nu=16, nv=4, th=0.011, tip_round=0.62)
    back = Geo(fabric=True)
    if side == "LEFT":
        back_params = [(+1, dict(L=0.50, H=0.275, tilt=20, cup=9, phase=0.4, sag=0.02)),
                       (-1, dict(L=0.48, H=0.265, tilt=25, cup=12, phase=1.3, sag=0.025))]
        front_params = [(+1, dict(L=0.37, H=0.165, tilt=-40, cup=16, phase=0.9)),
                        (-1, dict(L=0.35, H=0.155, tilt=-45, cup=14, phase=2.0))]
    else:
        back_params = [(-1, dict(L=0.495, H=0.27, tilt=22, cup=10, phase=0.7, sag=0.02)),
                       (+1, dict(L=0.485, H=0.27, tilt=23, cup=11, phase=1.8, sag=0.022))]
        front_params = [(-1, dict(L=0.375, H=0.165, tilt=-42, cup=15, phase=1.4)),
                        (+1, dict(L=0.345, H=0.155, tilt=-44, cup=14, phase=0.3))]
    for sgn, prm in back_params:
        back.merge(build_loop(sgn, bow_c, **big, **prm))
    front = Geo(fabric=True)
    for sgn, prm in front_params:
        front.merge(build_loop(sgn, bow_c + Vector((0, -0.05, -0.015)), **small, **prm))
    parts.append(("Ribbon_Loops_Back", "Ribbon", back, ["Ribbon_Primary"], bow_c))
    parts.append(("Ribbon_Loops_Front", "Ribbon", front, ["Ribbon_Secondary"], bow_c))
    knot_c = Vector((0, -0.135, -0.005))
    parts.append(("Ribbon_Knot", "Ribbon", build_knot(knot_c, hy=0.092), ["Ribbon_Secondary"], knot_c))
    ta_top = Vector((0.035 * m, -0.115, -0.045))
    tail_a = build_tail(ta_top, (0.06 * m, -0.02, -0.22), (0.13 * m, -0.05, -0.45), (0.18 * m, -0.03, -0.64),
                        width=0.13, twist=38, side=m)
    tb_top = Vector((-0.035 * m, -0.13, -0.05))
    tail_b = build_tail(tb_top, (-0.04 * m, -0.03, -0.20), (-0.10 * m, -0.06, -0.38), (-0.125 * m, -0.04, -0.53),
                        width=0.115, twist=-34, side=m, notch=0.065)
    if side == "LEFT":
        parts.append(("Ribbon_Tail_A", "Ribbon", tail_a, ["Ribbon_Primary"], ta_top))
        parts.append(("Ribbon_Tail_B", "Ribbon", tail_b, ["Ribbon_Secondary"], tb_top))
    else:   # right clip swaps tail colours for coordinated asymmetry
        parts.append(("Ribbon_Tail_A", "Ribbon", tail_a, ["Ribbon_Secondary"], ta_top))
        parts.append(("Ribbon_Tail_B", "Ribbon", tail_b, ["Ribbon_Primary"], tb_top))

    # --- cat plushie --------------------------------------------------------------------
    hc = Vector((0, -0.29, 0.03))
    parts.append(("Cat_Plushie", "Cat", build_cat(hc, mirror=m), list(CAT_MATS), hc))

    # --- charms + chains -----------------------------------------------------------------
    if side == "LEFT":
        star_c = Vector((0.235 * m, -0.275, 0.125))
        parts.append(("Charm_Star", "Charms", _place_xz(build_star_frame(), star_c, rot_deg=-8 * m),
                      ["Chrome"], star_c))
        a = Vector((0.16 * m, -0.30, -0.13))
        b = Vector((-0.155 * m, -0.30, -0.145))
        pts = bezier_points(a, a + Vector((0, -0.05, -0.19)), b + Vector((0, -0.05, -0.18)), b)
        chain, centers = build_chain(pts)
        parts.append(("Chain_Swag", "Chain", chain, ["Chrome"], a))
        low = min(centers, key=lambda c: c.z)
        cross_top = low + Vector((0, -0.004, -0.030))
        parts.append(("Charm_Cross", "Charms", _place_xz(build_cross(), cross_top, rot_deg=4 * m),
                      ["Chrome"], cross_top))
    else:
        star_c = Vector((0.225 * m, -0.265, 0.14))
        parts.append(("Charm_Star_Small", "Charms", _place_xz(build_star_puffy(), star_c, rot_deg=12 * m),
                      ["Chrome"], star_c))
        a = Vector((0.10 * m, -0.29, -0.135))
        pts = bezier_points(a, a + Vector((0.01 * m, -0.01, -0.07)), a + Vector((0.025 * m, -0.015, -0.15)),
                            a + Vector((0.03 * m, -0.012, -0.20)))
        chain1, c1 = build_chain(pts)
        heart_top = c1[-1] + Vector((0, -0.003, -0.030))
        a2 = Vector((-0.105 * m, -0.285, -0.125))
        pts2 = bezier_points(a2, a2 + Vector((-0.005 * m, -0.01, -0.04)), a2 + Vector((-0.012 * m, -0.012, -0.08)),
                             a2 + Vector((-0.015 * m, -0.012, -0.11)))
        chain2, c2 = build_chain(pts2)
        cross_top = c2[-1] + Vector((0, -0.003, -0.028))
        chain1.merge(chain2)
        parts.append(("Chain_Drops", "Chain", chain1, ["Chrome"], a))
        parts.append(("Charm_Heart", "Charms", _place_xz(build_heart(), heart_top, rot_deg=-6 * m),
                      ["Chrome"], heart_top))
        parts.append(("Charm_Cross_Small", "Charms",
                      _place_xz(build_cross(height=0.12, width=0.078, bar=0.025, depth=0.02), cross_top, rot_deg=5 * m),
                      ["Chrome"], cross_top))
    return parts


def envelope_contact(az_deg, el_deg, side):
    """Point + outward normal on the hair envelope (superellipsoid) for a placement direction."""
    sx = 1.0 if side == "LEFT" else -1.0
    az, el = math.radians(az_deg), math.radians(el_deg)
    d = Vector((sx * math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    a, b, c = ENV_HALF
    p = ENV_P
    t = (abs(d.x / a) ** p + abs(d.y / b) ** p + abs(d.z / c) ** p) ** (-1 / p)
    q = d * t
    n = Vector(tuple(math.copysign(abs(q[i]) ** (p - 1) / ENV_HALF[i] ** p, q[i]) for i in range(3))).normalized()
    return ENV_CENTER + q, n


def envelope_value(pt):
    q = pt - ENV_CENTER
    return sum(abs(q[i] / ENV_HALF[i]) ** ENV_P for i in range(3))


def build_clip(side, mats, root_col):
    title = side.capitalize()                          # "Left" / "Right"
    clip_col = collection(f"{side}_CLIP", root_col)
    sub = {k: collection(f"{title}_{k}", clip_col) for k in ("Base", "Ribbon", "Cat", "Chain", "Charms")}
    root = new_empty(f"{title}_Clip_Root", clip_col, size=0.12, kind="ARROWS")
    pl = PLACEMENT[side]
    contact, normal = envelope_contact(pl["azimuth"], pl["elevation"], side)
    root.matrix_world = frame_from_normal(contact, normal, roll_deg=pl["roll"])
    root["nyk_contact_normal"] = list(normal)
    root["nyk_contact_point"] = list(contact)
    objs = []
    for pname, ckey, geo, mkeys, pivot in clip_layout(side):
        me = mesh_from_geo(f"{title}_{pname}", geo, pivot=pivot)
        for mk in mkeys:
            mat = mats[(mk, DEFAULT_VARIANT)] if mk.startswith("Ribbon") else mats[mk]
            me.materials.append(mat)
        ob = bpy.data.objects.new(f"{title}_{pname}", me)
        sub[ckey].objects.link(ob)
        ob.parent = root
        ob.matrix_parent_inverse = Matrix.Identity(4)
        ob.location = pivot * K
        ob["nyk_part"] = pname
        ob["nyk_fabric"] = bool(geo.fabric)
        objs.append(ob)
    return root, objs


def unwrap_objects(objs):
    """Per-object UVMap: fabric parts keep their arc-length islands (packed to 0-1); hard
    parts get Smart UV Project."""
    for ob in objs:
        select_only([ob])
        ob.data.uv_layers.active = ob.data.uv_layers["UVMap"]
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        if ob.get("nyk_fabric"):
            bpy.ops.uv.select_all(action="SELECT")
            bpy.ops.uv.pack_islands(rotate=True, margin=0.01)
        else:
            bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.01)
        bpy.ops.object.mode_set(mode="OBJECT")


# =============================================================================
# 10. AVATAR + HAIR PROXY (fit check and preview only)
# =============================================================================


def rounded_box(name, size, bevel, col, mat, segments=3):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segments, affect="EDGES", profile=0.5)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def superellipsoid_point(d, half, p, center):
    t = sum(abs(d[i] / half[i]) ** p for i in range(3)) ** (-1 / p)
    return center + d * t


def build_avatar(mats, col):
    head = rounded_box("Proxy_R15_Head", (HEAD_SIZE, HEAD_SIZE, HEAD_SIZE), 0.14, col, mats["Skin"])
    head.location = HEAD_CENTER
    torso = rounded_box("Proxy_R15_Torso", (2.0, 1.0, 2.0), 0.06, col, mats["Top"])
    torso.location = HEAD_CENTER + Vector((0, 0, -1.6))
    for sgn, nm in ((1, "Left"), (-1, "Right")):
        arm = rounded_box(f"Proxy_R15_{nm}Arm", (1.0, 1.0, 2.0), 0.06, col, mats["Skin"])
        arm.location = HEAD_CENTER + Vector((1.5 * sgn, 0, -1.6))
    # attachment markers (Roblox R15 Head attachments)
    for nm in ("HatAttachment", "HairAttachment"):
        e = new_empty(f"R15_Head_{nm}", col, size=0.15, kind="SPHERE" if nm == "HatAttachment" else "PLAIN_AXES")
        e.location = HAT_ATTACHMENT
    e = new_empty("R15_Head_FaceFrontAttachment", col, size=0.1)
    e.location = HEAD_CENTER + Vector((0, -0.6, 0))

    # hair cap on the same envelope the clips are fitted to (hime cut: blunt bangs + side locks).
    # Strand grooves are pushed INWARD only, so the cap never leaves the fitting envelope.
    nu, nv = 64, 32
    bm = bmesh.new()
    grid = []
    for i in range(nv + 1):
        phi = math.pi * i / nv
        row = []
        for k in range(nu):
            th = 2 * math.pi * k / nu
            d = Vector((math.sin(phi) * math.sin(th), -math.sin(phi) * math.cos(th), math.cos(phi)))
            pt = superellipsoid_point(d, ENV_HALF, ENV_P, ENV_CENTER)
            groove = 0.022 * (0.5 + 0.5 * math.sin(22 * th)) * smoothstep(0.08, 0.35, phi / math.pi)
            row.append(bm.verts.new(ENV_CENTER + (pt - ENV_CENTER) * (1 - groove)))
        grid.append(row)
    for i in range(nv):
        for k in range(nu):
            k2 = (k + 1) % nu
            quad = (grid[i][k], grid[i][k2], grid[i + 1][k2], grid[i + 1][k])
            c = sum((v.co for v in quad), Vector()) / 4 - ENV_CENTER
            face_open = c.y < -0.30 and c.z < 0.06 and abs(c.x) < 0.58
            below = c.z < -0.40 and c.y < 0.30
            if not (face_open or below):
                try:
                    bm.faces.new(quad)
                except ValueError:
                    pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    me = bpy.data.meshes.new("Proxy_Hair_Cap")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mats["Hair"])
    cap = bpy.data.objects.new("Proxy_Hair_Cap", me)
    col.objects.link(cap)
    sol = cap.modifiers.new("Thickness", "SOLIDIFY")
    sol.thickness, sol.offset = 0.05, -1.0

    # long back curtain: follows the envelope at the top, drapes onto the back below the shoulders
    bm = bmesh.new()
    rows, cols = 22, 48
    grid = []
    a0, b0, c0 = ENV_HALF
    for i in range(rows + 1):
        s_ = i / rows
        row = []
        for k in range(cols + 1):
            th = math.radians(-90 + 180 * k / cols)
            wave = 1 - 0.035 * (0.5 + 0.5 * math.sin(11 * th + 1.5 * s_)) * smoothstep(0.0, 0.3, s_)
            ct, st = math.cos(th), math.sin(th)
            d = Vector((st, ct, 0.0))
            t = (abs(d.x / a0) ** ENV_P + abs(d.y / b0) ** ENV_P) ** (-1 / ENV_P)
            x, y = d.x * t * wave * (1 + 0.10 * s_), d.y * t * wave
            back_y = max(y, 0.56 + 0.05 * s_)              # rest on the shoulders / back
            y = y + (back_y - y) * smoothstep(0.10, 0.45, s_)
            z = -0.25 - 2.05 * s_
            if i == rows:
                z -= 0.16 * (0.5 + 0.5 * math.cos(11 * th + 1.5))
            row.append(bm.verts.new(ENV_CENTER + Vector((x, y, z))))
        grid.append(row)
    for i in range(rows):
        for k in range(cols):
            bm.faces.new((grid[i][k], grid[i][k + 1], grid[i + 1][k + 1], grid[i + 1][k]))
    for f in bm.faces:
        f.smooth = True
    me = bpy.data.meshes.new("Proxy_Hair_Back")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mats["Hair"])
    back = bpy.data.objects.new("Proxy_Hair_Back", me)
    col.objects.link(back)
    sol = back.modifiers.new("Thickness", "SOLIDIFY")
    sol.thickness, sol.offset = 0.07, 0.0

    # front side locks: tapered tubes draping over the chest
    for sgn, nm in ((1, "L"), (-1, "R")):
        pts = bezier_points((0.63 * sgn, -0.40, 0.02), (0.66 * sgn, -0.58, -0.45),
                            (0.70 * sgn, -0.64, -0.95), (0.76 * sgn, -0.66, -1.55), n=16)
        bm = bmesh.new()
        rings = []
        for i, c in enumerate(pts):
            s_ = i / (len(pts) - 1)
            nxt = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]
            T = nxt.normalized()
            X = Vector((1, 0, 0))
            X = (X - X.dot(T) * T).normalized()
            Y = T.cross(X)
            rx, ry = 0.15 * (1 - 0.85 * s_ ** 1.6), 0.07 * (1 - 0.8 * s_ ** 1.6)
            ring = []
            for k in range(10):
                a = 2 * math.pi * k / 10
                wob = 1 + 0.10 * math.sin(3 * a + 4 * s_)
                ring.append(bm.verts.new(ENV_CENTER + c + X * rx * math.cos(a) * wob + Y * ry * math.sin(a)))
            rings.append(ring)
        for i in range(len(rings) - 1):
            for k in range(10):
                k2 = (k + 1) % 10
                bm.faces.new((rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]))
        bm.faces.new(rings[0][::-1])
        bm.faces.new(rings[-1])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        for f in bm.faces:
            f.smooth = True
        me = bpy.data.meshes.new(f"Proxy_Hair_SideLock_{nm}")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mats["Hair"])
        lock = bpy.data.objects.new(f"Proxy_Hair_SideLock_{nm}", me)
        col.objects.link(lock)
    return head


# =============================================================================
# 11. VARIANT SHOWCASE (shared mesh data, object-level material overrides)
# =============================================================================


def variant_material(mat, mats, vkey):
    for base in ("Ribbon_Primary", "Ribbon_Secondary"):
        if mat == mats[(base, DEFAULT_VARIANT)]:
            return mats[(base, vkey)]
    return mat


def build_variant_showcase(left_objs, left_root, mats, col):
    roots = []
    for i, var in enumerate(VARIANTS):
        vcol = collection(f"Variant_{var['key']}", col)
        root = new_empty(f"Variant_{var['key']}_Root", vcol, size=0.1)
        root.matrix_world = Matrix.Translation((20.0 + (i - 1.5) * 0.78, 0, 0))
        root["nyk_variant"] = var["key"]
        for ob in left_objs:
            dup = ob.copy()                       # linked duplicate: shares mesh data
            dup.name = f"V_{var['key']}_{ob['nyk_part']}"
            vcol.objects.link(dup)
            dup.parent = root
            dup.matrix_parent_inverse = Matrix.Identity(4)
            for slot in dup.material_slots:
                src = slot.material
                slot.link = "OBJECT"
                slot.material = variant_material(src, mats, var["key"])
        roots.append(root)
    return roots


# =============================================================================
# 12. RENDER STUDIO
# =============================================================================


def setup_render(sc, quick):
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.device = "CPU"
    cy.samples = 24 if quick else 160
    cy.use_adaptive_sampling = True
    cy.use_denoising = True
    try:
        cy.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    cy.max_bounces = 8
    cy.glossy_bounces = 4
    cy.transparent_max_bounces = 4
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    try:
        sc.view_settings.view_transform = "AgX"
        sc.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        sc.view_settings.view_transform = "Standard"


def setup_world(sc):
    w = bpy.data.worlds.get("NYK_Studio_World") or bpy.data.worlds.new("NYK_Studio_World")
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    # camera-visible backdrop: soft lilac gradient with vignette
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Window"], sep.inputs[0])
    vg = nt.nodes.new("ShaderNodeVectorMath")
    vg.operation = "DISTANCE"
    vg.inputs[1].default_value = (0.5, 0.58, 0.0)
    nt.links.new(tc.outputs["Window"], vg.inputs[0])
    mix_f = nt.nodes.new("ShaderNodeMath")
    mix_f.operation = "MULTIPLY_ADD"
    mix_f.inputs[1].default_value = -0.9
    mix_f.inputs[2].default_value = 1.0
    nt.links.new(vg.outputs["Value"], mix_f.inputs[0])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.25, hexcol("#A895C4")
    els[1].position, els[1].color = 1.0, hexcol("#F6F1FB")
    e = els.new(0.68)
    e.color = hexcol("#DDD2EB")
    nt.links.new(mix_f.outputs[0], ramp.inputs["Fac"])
    bg_cam = nt.nodes.new("ShaderNodeBackground")
    bg_cam.inputs["Strength"].default_value = 1.0
    nt.links.new(ramp.outputs["Color"], bg_cam.inputs["Color"])
    # lighting environment: brighter sky above, darker floor (gives chrome something to reflect)
    sep2 = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep2.inputs[0])     # world ray direction, z in [-1, 1]
    zmap = nt.nodes.new("ShaderNodeMapRange")
    zmap.inputs["From Min"].default_value, zmap.inputs["From Max"].default_value = -1.0, 1.0
    nt.links.new(sep2.outputs["Z"], zmap.inputs["Value"])
    env_ramp = nt.nodes.new("ShaderNodeValToRGB")
    els = env_ramp.color_ramp.elements
    els[0].position, els[0].color = 0.30, (0.10, 0.09, 0.12, 1)
    els[1].position, els[1].color = 0.80, (1.0, 0.98, 1.0, 1)
    for pos, c in ((0.47, (0.30, 0.28, 0.34, 1)), (0.53, (0.85, 0.82, 0.92, 1))):
        e = els.new(pos)
        e.color = c
    nt.links.new(zmap.outputs[0], env_ramp.inputs["Fac"])
    bg_env = nt.nodes.new("ShaderNodeBackground")
    bg_env.inputs["Strength"].default_value = 0.75
    nt.links.new(env_ramp.outputs["Color"], bg_env.inputs["Color"])
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(bg_env.outputs[0], mix.inputs[1])
    nt.links.new(bg_cam.outputs[0], mix.inputs[2])
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    sc.world = w
    w.light_settings.distance = 0.15          # AO distance used by the AO bake (studs)
    return w


def look_at(ob, target):
    d = (Vector(target) - ob.location)
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def setup_lights(col):
    lights = {}
    spec = {
        "Key": dict(power=60.0, size=1.6, color=(1.0, 0.97, 0.95)),
        "Fill": dict(power=22.0, size=2.2, color=(0.92, 0.9, 1.0)),
        "Rim": dict(power=55.0, size=1.2, color=(0.85, 0.8, 1.0)),
        "Top": dict(power=25.0, size=1.5, color=(1.0, 1.0, 1.0)),
    }
    for nm, s in spec.items():
        ld = bpy.data.lights.new(f"NYK_{nm}", "AREA")
        ld.energy = s["power"]
        ld.size = s["size"]
        ld.color = s["color"]
        ob = bpy.data.objects.new(f"NYK_Light_{nm}", ld)
        col.objects.link(ob)
        lights[nm] = ob
    return lights


def aim_lights(lights, target, scale, view_dir):
    view_dir = Vector(view_dir).normalized()
    right = view_dir.cross(Vector((0, 0, 1))).normalized()
    pos = {
        "Key": -view_dir * 2.2 - right * 1.6 + Vector((0, 0, 1.6)),
        "Fill": -view_dir * 2.4 + right * 2.0 + Vector((0, 0, 0.3)),
        "Rim": view_dir * 2.0 + right * 0.8 + Vector((0, 0, 1.4)),
        "Top": Vector((0, 0, 2.6)) - view_dir * 0.3,
    }
    for nm, ob in lights.items():
        ob.location = Vector(target) + pos[nm] * scale
        look_at(ob, target)
        if "base_power" not in ob.data:
            ob.data["base_power"] = ob.data.energy
            ob.data["base_size"] = ob.data.size
        # power and size scale with distance so irradiance and softness stay constant per shot
        ob.data.energy = ob.data["base_power"] * scale * scale
        ob.data.size = ob.data["base_size"] * scale


def world_bbox(objs):
    pts = []
    dg = bpy.context.evaluated_depsgraph_get()
    for ob in objs:
        if ob.type != "MESH":
            continue
        ev = ob.evaluated_get(dg)
        pts.extend(ev.matrix_world @ Vector(c) for c in ev.bound_box)
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi, pts


def frame_camera(cam, objs, view_dir, res, lens=85.0, margin=0.12, elevation=0.0, target_offset=Vector()):
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    cam.data.lens = lens
    cam.data.sensor_fit = "HORIZONTAL"
    cam.data.sensor_width = 36.0
    lo, hi, pts = world_bbox(objs)
    center = (lo + hi) / 2 + target_offset
    d = Vector(view_dir).normalized()
    if elevation:
        side = d.cross(Vector((0, 0, 1))).normalized()
        d = Matrix.Rotation(math.radians(-elevation), 3, side) @ d
    right = d.cross(Vector((0, 0, 1))).normalized()
    up = right.cross(d).normalized()
    tan_x = 18.0 / lens
    tan_y = tan_x * res[1] / res[0]
    dist = 0.1
    for p in pts:
        r = p - center
        depth_off = r.dot(d)
        dist = max(dist,
                   abs(r.dot(right)) / (tan_x * (1 - margin)) - depth_off,
                   abs(r.dot(up)) / (tan_y * (1 - margin)) - depth_off)
    cam.location = center - d * dist
    look_at(cam, center)
    cam.data.clip_start = 0.01
    cam.data.clip_end = 200
    return center, dist


def render_to(path):
    sc = bpy.context.scene
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    log(f"render -> {os.path.relpath(path, OUT)}")


# =============================================================================
# 13. BAKE + EXPORT
# =============================================================================


def make_export_object(title, objs, col):
    dups = []
    for ob in objs:
        d = ob.copy()
        d.data = ob.data.copy()
        col.objects.link(d)
        mw = ob.matrix_world.copy()
        d.parent = None
        d.matrix_world = mw
        dups.append(d)
    select_only(dups, dups[0])
    with bpy.context.temp_override(active_object=dups[0], selected_editable_objects=dups,
                                   selected_objects=dups):
        bpy.ops.object.join()
    ob = dups[0]
    ob.name = f"{title}_Hair_Clip"
    ob.data.name = f"{title}_Hair_Clip_Mesh"
    me = ob.data
    me.transform(ob.matrix_world)
    ob.matrix_world = Matrix.Identity(4)
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    center = Vector(((co.min(0) + co.max(0)) / 2).tolist())
    me.transform(Matrix.Translation(-center))
    ob.location = center
    for k in list(ob.keys()):
        del ob[k]
    return ob


def pack_shared_atlas(export_objs):
    for ob in export_objs:
        ob.data.uv_layers.active = ob.data.uv_layers["UVMap"]
    select_only(export_objs, export_objs[0])
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.uv.pack_islands(rotate=True, margin=0.0035, shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")


def set_bake_mode(mats, mode):
    for m in mats:
        nt = m.node_tree
        main, bake_out = nt.nodes["MAIN_OUT"], nt.nodes["BAKE_OUT"]
        emi, scalar, rr = nt.nodes["BAKE_EMIT"], nt.nodes["BAKE_SCALAR"], nt.nodes["EXPORT_COLOR"]
        if mode == "SHADE":
            main.is_active_output = True
            bake_out.is_active_output = False
            continue
        main.is_active_output = False
        bake_out.is_active_output = True
        for link in list(emi.inputs["Color"].links):
            nt.links.remove(link)
        if mode == "COLOR":
            nt.links.new(rr.outputs[0], emi.inputs["Color"])
        else:
            val = m["nyk_metallic"] if mode == "METAL" else m["nyk_roughness"]
            scalar.outputs[0].default_value = (val, val, val, 1.0)
            nt.links.new(scalar.outputs[0], emi.inputs["Color"])


def bake(export_objs, mats, image, bake_type, samples=4):
    sc = bpy.context.scene
    sc.cycles.samples = samples
    sc.cycles.use_denoising = False
    for m in mats:
        node = m.node_tree.nodes["BAKE_TARGET"]
        node.image = image
        m.node_tree.nodes.active = node
    select_only(export_objs, export_objs[0])
    bk = sc.render.bake
    bk.margin = 12
    bk.margin_type = "EXTEND"
    bk.use_clear = True
    bk.target = "IMAGE_TEXTURES"
    kw = dict(type=bake_type, margin=12, use_clear=True)
    if bake_type == "NORMAL":
        kw.update(normal_space="TANGENT")
    bpy.ops.object.bake(**kw)


def image_to_array(img):
    buf = np.empty(img.size[0] * img.size[1] * 4, np.float32)
    img.pixels.foreach_get(buf)
    return np.flipud(buf.reshape(img.size[1], img.size[0], 4))


def linear_to_srgb(x):
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055)


def save_png(arr01, path, mode="RGB"):
    """Write an 8-bit PNG from a top-down float array (Pillow if present, else Blender)."""
    a = (np.clip(arr01, 0, 1) * 255 + 0.5).astype(np.uint8)
    if HAVE_PIL:
        PILImage.fromarray(a, "L" if mode == "L" else "RGB").save(path, optimize=True)
        return
    h, w = a.shape[:2]
    rgba = np.ones((h, w, 4), np.float32)
    rgba[..., :3] = (a[..., None] if a.ndim == 2 else a) / 255.0
    img = bpy.data.images.new("_nyk_png_writer", w, h, alpha=False)
    img.colorspace_settings.name = "Non-Color"           # write values untouched
    img.pixels.foreach_set(np.flipud(rgba).ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def read_png(path):
    """Read a PNG as a top-down float RGB array in [0, 1] plus its (w, h) size."""
    if HAVE_PIL:
        im = PILImage.open(path)
        return np.asarray(im.convert("RGB"), np.float32) / 255.0, im.size
    img = bpy.data.images.load(path, check_existing=False)
    img.colorspace_settings.name = "Non-Color"
    w, h = img.size
    buf = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(buf)
    bpy.data.images.remove(img)
    return np.flipud(buf.reshape(h, w, 4))[..., :3], (w, h)


def bake_textures(export_objs, mats_all, tex_dir):
    """Bake the shared atlas: per-variant BaseColor (with soft AO), Normal, Metalness, Roughness."""
    sc = bpy.context.scene
    hidden = []
    for ob in sc.objects:
        if ob not in export_objs and not ob.hide_render:
            ob.hide_render = True
            hidden.append(ob)
    used = set()
    for ob in export_objs:
        used.update(s.material for s in ob.material_slots if s.material)
    img = bpy.data.images.new("NYK_BakeBuffer", TEX, TEX, alpha=True, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    results = {}

    set_bake_mode(used, "SHADE")
    bake(export_objs, used, img, "AO", samples=48 if not ARGS.quick else 16)
    ao = image_to_array(img)[..., 0].copy()
    results["ao"] = ao
    bake(export_objs, used, img, "NORMAL", samples=4)
    save_png(image_to_array(img)[..., :3], os.path.join(tex_dir, "Normal.png"))
    for mode, fname in (("METAL", "Metalness.png"), ("ROUGH", "Roughness.png")):
        set_bake_mode(used, mode)
        bake(export_objs, used, img, "EMIT", samples=1)
        save_png(image_to_array(img)[..., 0], os.path.join(tex_dir, fname), mode="L")

    ao_term = 1.0 - 0.55 * (1.0 - np.clip(ao, 0, 1))
    color_files = {}
    for var in VARIANTS:
        swaps = []
        for ob in export_objs:
            for slot in ob.material_slots:
                new = variant_material(slot.material, mats_all, var["key"])
                if new != slot.material:
                    swaps.append((slot, slot.material))
                    slot.material = new
        vmats = set()
        for ob in export_objs:
            vmats.update(s.material for s in ob.material_slots if s.material)
        set_bake_mode(vmats, "COLOR")
        bake(export_objs, vmats, img, "EMIT", samples=4)
        lin = image_to_array(img)[..., :3] * ao_term[..., None]
        fname = "BaseColor.png" if var["key"] == DEFAULT_VARIANT else f"BaseColor_{var['key']}.png"
        save_png(linear_to_srgb(lin), os.path.join(tex_dir, fname))
        color_files[var["key"]] = fname
        set_bake_mode(vmats, "SHADE")
        for slot, old in swaps:
            slot.material = old
    set_bake_mode(used, "SHADE")
    for ob in hidden:
        ob.hide_render = False
    bpy.data.images.remove(img)
    return color_files


def export_material(name, tex_dir, color_file):
    m, nt = _new_mat(name)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])

    def tex(fname, data):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(os.path.join(tex_dir, fname), check_existing=True)
        n.image.colorspace_settings.name = "Non-Color" if data else "sRGB"
        return n

    nt.links.new(tex(color_file, False).outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex("Metalness.png", True).outputs["Color"], bsdf.inputs["Metallic"])
    nt.links.new(tex("Roughness.png", True).outputs["Color"], bsdf.inputs["Roughness"])
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.uv_map = "UVMap"
    nt.links.new(tex("Normal.png", True).outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    for i, node in enumerate(nt.nodes):
        node.location = ((i % 4) * 300 - 600, -(i // 4) * 300)
    return m


def finalize_export_mesh(ob, mat):
    me = ob.data
    for nm in ("FabricUV", "FabricEdge"):
        if nm in me.uv_layers:
            me.uv_layers.remove(me.uv_layers[nm])
    me.materials.clear()
    me.materials.append(mat)
    mi = np.zeros(len(me.polygons), np.int32)
    me.polygons.foreach_set("material_index", mi)
    me.update()


def export_fbx(ob, path):
    select_only([ob], ob)
    bpy.ops.export_scene.fbx(
        filepath=path, use_selection=True, object_types={"MESH"},
        apply_unit_scale=True, apply_scale_options="FBX_SCALE_UNITS", global_scale=1.0,
        axis_forward="Z", axis_up="Y", use_space_transform=True, bake_space_transform=False,
        use_mesh_modifiers=True, mesh_smooth_type="FACE", use_tspace=True, use_triangles=False,
        add_leaf_bones=False, bake_anim=False, path_mode="COPY", embed_textures=True,
        use_custom_props=False)
    log(f"fbx -> {os.path.relpath(path, OUT)}")


# =============================================================================
# 14. MEASUREMENT + VALIDATION
# =============================================================================


def to_roblox(v):
    """Blender (x, y, z) [front -Y, up Z] -> Roblox (X, Y, Z) [front -Z, up Y]."""
    return Vector((-v.x, v.z, v.y))


def mesh_stats(ob):
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    tris = sum(len(f.verts) - 2 for f in bm.faces)
    ngons = sum(1 for f in bm.faces if len(f.verts) > 4)
    nonman = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) + np.array(ob.location)
    return dict(triangles=tris, ngons=ngons, non_manifold_edges=nonman, vertices=len(me.vertices),
                faces=len(me.polygons), world_points=co)


def fit_report(ob, stats, contact=None, normal=None):
    co = stats["world_points"]
    lo, hi = Vector(co.min(0).tolist()), Vector(co.max(0).tolist())
    center = (lo + hi) / 2
    # head + hair clearance
    rel = co - np.array(HEAD_CENTER)
    in_head = int(np.sum(np.all(np.abs(rel) < HEAD_SIZE / 2, axis=1)))
    q = co - np.array(ENV_CENTER)
    env = np.sum(np.abs(q / np.array(ENV_HALF)) ** ENV_P, axis=1)
    in_env = int(np.sum(env < 0.995))
    # Roblox-space extents around the HatAttachment
    r_lo = to_roblox(lo - HAT_ATTACHMENT)
    r_hi = to_roblox(hi - HAT_ATTACHMENT)
    r_min = Vector((min(r_lo.x, r_hi.x), min(r_lo.y, r_hi.y), min(r_lo.z, r_hi.z)))
    r_max = Vector((max(r_lo.x, r_hi.x), max(r_lo.y, r_hi.y), max(r_lo.z, r_hi.z)))
    span = Vector(tuple(2 * max(abs(r_min[i]), abs(r_max[i])) for i in range(3)))
    size_rb = to_roblox(hi - lo)
    size_rb = Vector((abs(size_rb.x), abs(size_rb.y), abs(size_rb.z)))
    center_rb = to_roblox(center - HAT_ATTACHMENT)
    limits = {}
    for nm, lim in ROBLOX_LIMITS.items():
        if "h" in lim:
            ok = span.x <= lim["w"] and span.y <= lim["h"] and span.z <= lim["d"]
        else:
            ok = (span.x <= lim["w"] and r_max.y <= lim["up"] and -r_min.y <= lim["down"]
                  and -r_min.z <= lim["front"] and r_max.z <= lim["back"])
        limits[nm] = ok
    extra = {}
    if normal is not None:
        extra["outward_normal_roblox"] = [round(v, 4) for v in to_roblox(Vector(normal))]
        extra["contact_point_rel_hat_attachment_roblox"] = [round(v, 4) for v in to_roblox(Vector(contact) - HAT_ATTACHMENT)]
    return dict(
        **extra,
        size_studs_roblox=[round(v, 4) for v in size_rb],
        bbox_center_rel_hat_attachment_roblox=[round(v, 4) for v in center_rb],
        handle_attachment_position=[round(-v, 4) for v in center_rb],
        extent_from_attachment_min=[round(v, 4) for v in r_min],
        extent_from_attachment_max=[round(v, 4) for v in r_max],
        centred_span_studs=[round(v, 4) for v in span],
        vertices_inside_head=in_head,
        vertices_inside_hair_envelope=in_env,
        min_envelope_value=round(float(env.min()), 4),
        fits=limits,
    )


# =============================================================================
# 15. PRESENTATION SHEET (Pillow)
# =============================================================================


def _font(size, bold=False):
    ImageFont = PILFont
    cands = (["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]
             if bold else
             ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"])
    for c in cands:
        if os.path.exists(c):
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def label_variants(path):
    """Add colour-dot labels under the four variant bows."""
    if not HAVE_PIL:
        log("Pillow not installed: variant labels skipped")
        return
    im = PILImage.open(path).convert("RGB")
    d = PILDraw.Draw(im)
    w, h = im.size
    f = _font(int(h * 0.040))
    for i, var in enumerate(VARIANTS):
        cx = int(w * (i + 0.5) / len(VARIANTS))
        y = int(h * 0.915)
        tw = d.textlength(var["label"], font=f)
        r = int(h * 0.016)
        x0 = int(cx - (tw + 3 * r) / 2)
        d.ellipse((x0, y - r, x0 + 2 * r, y + r), fill=var["swatch"], outline="#FFFFFF", width=max(2, r // 4))
        d.text((x0 + 3 * r, y), var["label"], font=f, fill="#3B2F4D", anchor="lm")
    im.save(path, optimize=True)


def build_sheet(render_dir, data=None):
    """Product presentation sheet composed from the real renders (no painted-over geometry)."""
    if not HAVE_PIL:
        log("Pillow not installed: Product_Sheet.png skipped")
        return
    Image, ImageDraw = PILImage, PILDraw
    W, H = 2400, 1800
    sheet = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(sheet)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip((244, 239, 250), (214, 202, 232))))

    def card(name, box, radius=36):
        p = os.path.join(render_dir, name)
        if not os.path.exists(p):
            return
        x, y, w, h = box
        im = Image.open(p).convert("RGB")
        scale = max(w / im.size[0], h / im.size[1])
        im = im.resize((int(im.size[0] * scale + 0.5), int(im.size[1] * scale + 0.5)), Image.LANCZOS)
        ox, oy = (im.size[0] - w) // 2, (im.size[1] - h) // 2
        im = im.crop((ox, oy, ox + w, oy + h))
        shadow = Image.new("L", (w, h), 0)
        ImageDraw.Draw(shadow).rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=60)
        sheet.paste((150, 130, 180), (x + 8, y + 12), shadow)
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=255)
        sheet.paste(im, (x, y), mask)
        d.rounded_rectangle((x, y, x + w - 1, y + h - 1), radius, outline=(255, 255, 255), width=4)

    card("Front.png", (60, 250, 1420, 950))
    card("Avatar_Preview.png", (1520, 70, 820, 1130))
    card("Color_Variants.png", (60, 1240, 1440, 540))          # same 8:3 aspect as the render
    d.text((70, 52), "NYANKO", font=_font(118, True), fill="#3B2F4D")
    d.text((78, 180), "HAIR CLIPS   \u2022   kawaii gothic accessory pair", font=_font(38), fill="#5B4C72")
    specs = ["Left + Right: one mesh each", "Cat plush, star, heart, cross",
             "HatAttachment ready (R15)", "Tangent fit over the hair", "4 variants, 1 shared atlas"]
    if data:
        tri = [c["mesh"]["triangles"] for c in data["clips"].values()]
        specs[0] = f"Tris: {tri[0]:,} L / {tri[1]:,} R (max 4k)"
    f = _font(32)
    y0 = 1300
    for i, line in enumerate(specs):
        y = y0 + i * 90
        d.ellipse((1570, y - 4, 1610, y + 36), fill="#3B2F4D")
        d.text((1590, y + 16), "\u2713", font=_font(28, True), fill="#FFFFFF", anchor="mm")
        d.text((1632, y + 16), line, font=f, fill="#3B2F4D", anchor="lm")
    sheet.save(os.path.join(render_dir, "Product_Sheet.png"), optimize=True)


# =============================================================================
# 16. MAIN
# =============================================================================


def main():
    for p in DIRS.values():
        os.makedirs(p, exist_ok=True)
    me_path = os.path.abspath(__file__)
    dst = os.path.join(DIRS["SOURCE"], os.path.basename(me_path))
    if os.path.abspath(dst) != me_path:
        import shutil
        shutil.copy2(me_path, dst)
    sc = reset_scene()
    log(f"Blender {bpy.app.version_string} | output: {OUT}")

    root_col = collection("NYANKO_HAIR_CLIPS")
    avatar_col = collection("NYANKO_AVATAR_PROXY")
    show_col = collection("NYANKO_VARIANT_SHOWCASE")
    studio_col = collection("NYANKO_STUDIO")

    mats = build_materials(DIRS["TEXTURES"])
    log("materials built")

    roots, clip_objs = {}, {}
    for side in ("LEFT", "RIGHT"):
        roots[side], clip_objs[side] = build_clip(side, mats, root_col)
        tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in clip_objs[side])
        log(f"{side} clip built: {len(clip_objs[side])} objects, {tris} triangles")
    unwrap_objects(clip_objs["LEFT"] + clip_objs["RIGHT"])
    log("UVs generated")
    build_avatar(mats, avatar_col)
    showcase_roots = build_variant_showcase(clip_objs["LEFT"], roots["LEFT"], mats, show_col)
    log("avatar proxy + variant showcase built")

    setup_render(sc, ARGS.quick or ARGS.preview)
    setup_world(sc)
    lights = setup_lights(studio_col)
    cam = bpy.data.objects.new("NYK_Camera", bpy.data.cameras.new("NYK_Camera"))
    studio_col.objects.link(cam)
    sc.camera = cam

    on_head = {s: roots[s].matrix_world.copy() for s in roots}

    def display(rot_deg):
        for s, x in (("LEFT", -0.36), ("RIGHT", 0.36)):
            roots[s].matrix_world = Matrix.Translation((10.0 + x, 0, 0)) @ Matrix.Rotation(math.radians(rot_deg), 4, "Z")
        bpy.context.view_layer.update()

    def restore():
        for s in roots:
            roots[s].matrix_world = on_head[s]
        bpy.context.view_layer.update()

    def show(clips=True, avatar=False, showcase=False):
        root_col.hide_render = not clips
        avatar_col.hide_render = not avatar
        show_col.hide_render = not showcase

    all_clip_objs = clip_objs["LEFT"] + clip_objs["RIGHT"]
    quick = ARGS.quick or ARGS.preview
    sz = (lambda w, h: (int(w * 0.55), int(h * 0.55))) if quick else (lambda w, h: (w, h))

    def shot(name, view, objs, res, lens, elevation=0.0, offset=Vector()):
        center, dist = frame_camera(cam, objs, view, res, lens=lens, elevation=elevation, target_offset=offset)
        aim_lights(lights, center, max(0.35, dist / 3.2), center - cam.location)
        render_to(os.path.join(DIRS["RENDERS"], name))

    def product_renders(prefix=""):
        show(clips=True)
        display(0)
        shot(prefix + "Front.png", (0, 1, 0), all_clip_objs, sz(1600, 1200), 90, elevation=6)
        display(-90)
        shot(prefix + "Side.png", (0, 1, 0), all_clip_objs, sz(1600, 1200), 90, elevation=6)
        display(180)
        shot(prefix + "Back.png", (0, 1, 0), all_clip_objs, sz(1600, 1200), 90, elevation=6)
        restore()
        show(clips=True, avatar=True)
        head_objs = [o for o in avatar_col.objects if o.name in ("Proxy_R15_Head", "Proxy_Hair_Cap")]
        shot(prefix + "Avatar_Preview.png", Matrix.Rotation(math.radians(-7), 3, "Z") @ Vector((0, 1, 0)),
             head_objs + all_clip_objs, sz(1200, 1500), 70, elevation=7, offset=Vector((0, 0, -0.38)))
        show(clips=False, showcase=True)
        showcase_objs = [o for o in show_col.all_objects if o.type == "MESH"]
        shot(prefix + "Color_Variants.png", (0, 1, 0), showcase_objs, sz(2400, 900), 90, elevation=5,
             offset=Vector((0, 0, -0.03)))
        label_variants(os.path.join(DIRS["RENDERS"], prefix + "Color_Variants.png"))
        show(clips=True)

    if ARGS.preview:
        product_renders(prefix="preview_")
        log("preview done")
        return

    # ---------------------------------------------------------------- bake + export
    export_col = collection("NYANKO_EXPORT")
    restore()
    show(clips=True)
    exp = {side: make_export_object(side.capitalize(), clip_objs[side], export_col) for side in roots}
    export_objs = [exp["LEFT"], exp["RIGHT"]]
    pack_shared_atlas(export_objs)
    log("shared atlas packed")
    color_files = bake_textures(export_objs, mats, DIRS["TEXTURES"])
    log(f"textures baked: {sorted(color_files.values())} + Normal/Metalness/Roughness")
    exp_mats = {v["key"]: export_material(f"NYK_Export_{v['key']}", DIRS["TEXTURES"], color_files[v["key"]])
                for v in VARIANTS}
    stats = {}
    for side, ob in exp.items():
        finalize_export_mesh(ob, exp_mats[DEFAULT_VARIANT])
        st = mesh_stats(ob)
        rep = fit_report(ob, st, roots[side]["nyk_contact_point"], roots[side]["nyk_contact_normal"])
        st.pop("world_points")
        stats[side] = dict(mesh=st, fit=rep)
        export_fbx(ob, os.path.join(DIRS["EXPORT"], f"{side.capitalize()}_Hair_Clip.fbx"))
    export_col.hide_render = True
    export_col.hide_viewport = True

    data = dict(
        generator="create_nyanko_hair_clips.py",
        blender=bpy.app.version_string,
        units="1 Blender unit = 1 stud; FBX: Apply Scalings=FBX Unit Scale, Forward=Z, Up=Y",
        attachment="HatAttachment (R15 Head, (0, 0.6, 0)); HairAttachment shares the same point",
        roblox_axes="X = avatar right, Y = up, -Z = avatar front",
        head_center_blender=list(HEAD_CENTER),
        hat_attachment_blender=list(HAT_ATTACHMENT),
        placement=PLACEMENT,
        textures=dict(base_color=color_files, normal="Normal.png", metalness="Metalness.png",
                      roughness="Roughness.png", size=TEX),
        clips={("Left_Hair_Clip" if s == "LEFT" else "Right_Hair_Clip"): v for s, v in stats.items()},
    )
    with open(os.path.join(DIRS["EXPORT"], "Nyanko_Attachment_Data.json"), "w") as fh:
        json.dump(data, fh, indent=2)
    write_luau(data)

    # ---------------------------------------------------------------- renders
    setup_render(sc, ARGS.quick)            # baking lowered samples / disabled denoising
    if not ARGS.no_renders:
        product_renders()
        build_sheet(DIRS["RENDERS"], data)
    restore()

    # ---------------------------------------------------------------- save .blend
    show(clips=True, avatar=True, showcase=False)
    head_objs = [o for o in avatar_col.objects if o.name in ("Proxy_R15_Head", "Proxy_Hair_Cap")]
    frame_camera(cam, head_objs + all_clip_objs, Matrix.Rotation(math.radians(-7), 3, "Z") @ Vector((0, 1, 0)),
                 (1200, 1500), lens=70, elevation=7, target_offset=Vector((0, 0, -0.38)))
    setup_render(sc, quick=False)
    blend_path = os.path.join(DIRS["BLENDER"], "Nyanko_Hair_Clips.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path, compress=True, relative_remap=True)
    log(f"blend -> {os.path.relpath(blend_path, OUT)}")

    validate(data)
    log("done")


def write_luau(data):
    def v3(v):
        return f"Vector3.new({v[0]:.4f}, {v[1]:.4f}, {v[2]:.4f})"

    lines = [
        "--[[ NYANKO HAIR CLIPS - Roblox Studio accessory setup helper (generated)",
        "     Run in the Studio Command Bar AFTER importing Left_Hair_Clip.fbx and Right_Hair_Clip.fbx",
        "     with the 3D Importer (each import gives a Model containing one MeshPart).",
        "     Select the two imported MeshParts (or their Models) and run this script: it wraps each in an",
        "     Accessory with a Handle + HatAttachment at the offsets measured by the Blender generator,",
        "     then (optionally) puts both on a dummy so you can check placement.",
        "     Values: Handle.HatAttachment.Position = -(clip bbox centre relative to Head.HatAttachment). ]]",
        "",
        "local OFFSETS = {",
    ]
    for name, clip in data["clips"].items():
        lines.append(f"\t[\"{name}\"] = {v3(clip['fit']['handle_attachment_position'])},")
    lines += ["}", "-- outward direction of the hair surface under each clip (Roblox axes)", "local NORMALS = {"]
    for name, clip in data["clips"].items():
        lines.append(f"\t[\"{name}\"] = {v3(clip['fit']['outward_normal_roblox'])},")
    lines += [
        "}",
        "local PUSH_OUT = 0 -- studs: > 0 lifts both clips away from the head (very voluminous hair), < 0 sinks them in",
        "local ATTACHMENT_NAME = \"HatAttachment\" -- use \"HairAttachment\" for the Hair asset type (same point on R15 heads)",
        "local ACCESSORY_TYPE = Enum.AccessoryType.Hat",
        "local TRY_ON = true -- equip both on the first Humanoid model found in Workspace",
        "",
        "local Selection = game:GetService(\"Selection\")",
        "local made = {}",
        "for _, item in ipairs(Selection:Get()) do",
        "\tlocal part = item:IsA(\"MeshPart\") and item or item:FindFirstChildWhichIsA(\"MeshPart\", true)",
        "\tif part then",
        "\t\tlocal key = OFFSETS[part.Name] and part.Name or (OFFSETS[item.Name] and item.Name)",
        "\t\tif not key then",
        "\t\t\tkey = string.find(string.lower(part.Name .. item.Name), \"right\") and \"Right_Hair_Clip\" or \"Left_Hair_Clip\"",
        "\t\tend",
        "\t\tlocal acc = Instance.new(\"Accessory\")",
        "\t\tacc.Name = \"Nyanko_\" .. key",
        "\t\tacc.AccessoryType = ACCESSORY_TYPE",
        "\t\tpart.Name = \"Handle\"",
        "\t\tpart.Material = Enum.Material.Plastic",
        "\t\tpart.Transparency = 0",
        "\t\tpart.Anchored = false",
        "\t\tpart.CanCollide = false",
        "\t\tpart.CanQuery = false",
        "\t\tpart.CanTouch = false",
        "\t\tpart.Massless = true",
        "\t\tlocal scaleType = Instance.new(\"StringValue\")",
        "\t\tscaleType.Name = \"AvatarPartScaleType\"",
        "\t\tscaleType.Value = \"Classic\" -- modelled for the Classic (R15 blocky) body scale",
        "\t\tscaleType.Parent = part",
        "\t\tlocal att = Instance.new(\"Attachment\")",
        "\t\tatt.Name = ATTACHMENT_NAME",
        "\t\tatt.Position = OFFSETS[key] - NORMALS[key] * PUSH_OUT",
        "\t\tatt.Parent = part",
        "\t\tpart.Parent = acc",
        "\t\tacc.Parent = workspace",
        "\t\tif item ~= part and item:IsA(\"Model\") and #item:GetChildren() == 0 then item:Destroy() end",
        "\t\ttable.insert(made, acc)",
        "\t\tprint(\"[Nyanko] created\", acc.Name, \"attachment\", att.Position)",
        "\tend",
        "end",
        "if TRY_ON then",
        "\tfor _, m in ipairs(workspace:GetChildren()) do",
        "\t\tlocal hum = m:IsA(\"Model\") and m:FindFirstChildOfClass(\"Humanoid\")",
        "\t\tif hum then",
        "\t\t\tfor _, acc in ipairs(made) do hum:AddAccessory(acc:Clone()) end",
        "\t\t\tprint(\"[Nyanko] equipped on\", m.Name)",
        "\t\t\tbreak",
        "\t\tend",
        "\tend",
        "end",
        "Selection:Set(made)",
        "",
    ]
    with open(os.path.join(DIRS["SOURCE"], "roblox_accessory_setup.luau"), "w") as fh:
        fh.write("\n".join(lines))


def validate(data):
    """Re-open everything that was written and check it, without trusting in-memory state."""
    checks = []

    def check(name, ok, detail=""):
        checks.append(dict(check=name, ok=bool(ok), detail=str(detail)))
        log(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")

    expected = [
        "BLENDER/Nyanko_Hair_Clips.blend", "EXPORT/Left_Hair_Clip.fbx", "EXPORT/Right_Hair_Clip.fbx",
        "EXPORT/Nyanko_Attachment_Data.json", "TEXTURES/BaseColor.png", "TEXTURES/Normal.png",
        "TEXTURES/Metalness.png", "TEXTURES/Roughness.png", "SOURCE/create_nyanko_hair_clips.py",
        "SOURCE/roblox_accessory_setup.luau",
    ] + [f"TEXTURES/BaseColor_{v['key']}.png" for v in VARIANTS[1:]]
    if not ARGS.no_renders:
        expected += [f"RENDERS/{n}" for n in ("Front.png", "Side.png", "Back.png", "Avatar_Preview.png",
                                               "Color_Variants.png") + (("Product_Sheet.png",) if HAVE_PIL else ())]
    for rel in expected:
        p = os.path.join(OUT, rel)
        ok = os.path.isfile(p) and os.path.getsize(p) > 0
        check(f"file exists: {rel}", ok, f"{os.path.getsize(p):,} bytes" if ok else "missing")

    # textures
    arrays = {}
    for rel in ["TEXTURES/BaseColor.png", "TEXTURES/Normal.png"] + [f"TEXTURES/BaseColor_{v['key']}.png" for v in VARIANTS[1:]]:
        p = os.path.join(OUT, rel)
        if os.path.exists(p):
            a, size = read_png(p)
            arrays[rel] = a
            check(f"texture {rel} is {TEX}x{TEX} and not blank", tuple(size) == (TEX, TEX) and a.std() > 0.02,
                  f"size={tuple(size)} std={a.std():.3f}")
    if "TEXTURES/Normal.png" in arrays:
        n = arrays["TEXTURES/Normal.png"]
        check("normal map is tangent-space (mean blue > 0.85)", n[..., 2].mean() > 0.85, f"mean={n.mean(axis=(0, 1)).round(3)}")
    base = arrays.get("TEXTURES/BaseColor.png")
    for v in VARIANTS[1:]:
        a = arrays.get(f"TEXTURES/BaseColor_{v['key']}.png")
        if base is not None and a is not None:
            diff = float(np.abs(a - base).mean())
            check(f"variant {v['key']} differs from Classic Black", diff > 0.02, f"mean abs diff={diff:.3f}")

    # renders
    if not ARGS.no_renders:
        for nm in ("Front.png", "Side.png", "Back.png", "Avatar_Preview.png", "Color_Variants.png"):
            p = os.path.join(DIRS["RENDERS"], nm)
            if os.path.exists(p):
                a, size = read_png(p)
                check(f"render {nm} has content", a.std() > 0.04, f"size={tuple(size)} std={a.std():.3f}")

    # FBX re-import in a clean scene
    fbx_results = {}
    for nm in ("Left_Hair_Clip", "Right_Hair_Clip"):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        ensure_addons()
        p = os.path.join(DIRS["EXPORT"], nm + ".fbx")
        bpy.ops.import_scene.fbx(filepath=p)
        meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
        check(f"{nm}.fbx re-imports as exactly one mesh", len(meshes) == 1, f"{len(meshes)} mesh objects")
        if not meshes:
            continue
        ob = meshes[0]
        me = ob.data
        tris = sum(len(p_.vertices) - 2 for p_ in me.polygons)
        ngons = sum(1 for p_ in me.polygons if len(p_.vertices) > 4)
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        nonman = sum(1 for e in bm.edges if not e.is_manifold)
        bm.free()
        dims = [round(x, 3) for x in ob.dimensions]
        exp_size = data["clips"][nm]["fit"]["size_studs_roblox"]
        exp_dims = sorted(exp_size)
        got_dims = sorted(dims)
        uv = np.empty(len(me.loops) * 2, np.float32)
        me.uv_layers[0].data.foreach_get("uv", uv) if me.uv_layers else None
        check(f"{nm}: triangles <= {TRI_BUDGET}", tris <= TRI_BUDGET, f"{tris} triangles")
        check(f"{nm}: no n-gons (Roblox: avoid 5+ sided faces)", ngons == 0, f"{ngons} n-gons")
        check(f"{nm}: watertight (no non-manifold edges)", nonman == 0, f"{nonman} non-manifold edges")
        check(f"{nm}: single UV map within 0-1", len(me.uv_layers) == 1 and uv.min() >= -1e-4 and uv.max() <= 1 + 1e-4,
              f"layers={len(me.uv_layers)} range=({uv.min():.3f}, {uv.max():.3f})")
        check(f"{nm}: single material with embedded colour texture",
              len(me.materials) == 1 and any(i.size[0] > 0 for i in bpy.data.images),
              f"materials={len(me.materials)} images={[i.name for i in bpy.data.images]}")
        check(f"{nm}: re-imported size matches export (studs)",
              all(abs(a - b) < 0.01 for a, b in zip(exp_dims, got_dims)), f"fbx dims={dims} expected={exp_size}")
        fit = data["clips"][nm]["fit"]
        check(f"{nm}: no vertices inside the R15 head proxy", fit["vertices_inside_head"] == 0, fit["vertices_inside_head"])
        check(f"{nm}: no vertices inside the hair envelope (tangent placement)",
              fit["vertices_inside_hair_envelope"] == 0, f"min envelope value={fit['min_envelope_value']}")
        for lim, ok in fit["fits"].items():
            if "Classic" in lim:
                check(f"{nm}: fits Roblox {lim} size limit around the attachment", ok, f"span={fit['centred_span_studs']}")
        fbx_results[nm] = dict(triangles=tris, dims=dims)

    # .blend re-open
    bpy.ops.wm.open_mainfile(filepath=os.path.join(DIRS["BLENDER"], "Nyanko_Hair_Clips.blend"))
    needed = ["NYANKO_HAIR_CLIPS", "LEFT_CLIP", "Left_Base", "Left_Ribbon", "Left_Cat", "Left_Chain", "Left_Charms",
              "RIGHT_CLIP", "Right_Base", "Right_Ribbon", "Right_Cat", "Right_Chain", "Right_Charms"]
    missing = [c for c in needed if c not in bpy.data.collections]
    check(".blend re-opens with the required collection tree", not missing, f"missing={missing}")
    cats = [o for o in bpy.data.objects if o.name in ("Left_Cat_Plushie", "Right_Cat_Plushie")]
    check(".blend: each clip has a separate cat plushie mesh object", len(cats) == 2, [o.name for o in cats])
    nv = len([m for m in bpy.data.materials if m.name.startswith("NYK_Ribbon_Primary_")])
    check(".blend: four colour variants present", nv == len(VARIANTS), f"{nv} ribbon variant sets")
    bad_uv = [o.name for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(("Left_", "Right_"))
              and "UVMap" not in o.data.uv_layers]
    check(".blend: every clip part has a UV map", not bad_uv, bad_uv)
    broken = [i.name for i in bpy.data.images if i.source == "FILE" and not os.path.exists(bpy.path.abspath(i.filepath))]
    check(".blend: all image paths resolve", not broken, broken)

    passed = sum(c["ok"] for c in checks)
    lines = ["# NYANKO HAIR CLIPS - Validation Report", "",
             f"Generated by `SOURCE/create_nyanko_hair_clips.py` with Blender {bpy.app.version_string} on "
             f"{time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}.", "",
             f"**{passed} / {len(checks)} checks passed.** Every check re-reads the written files "
             "(FBX re-imported into an empty scene, PNGs decoded, .blend re-opened).", "",
             "| | Check | Detail |", "|---|---|---|"]
    for c in checks:
        lines.append(f"| {'PASS' if c['ok'] else '**FAIL**'} | {c['check']} | {c['detail'].replace('|', '/')} |")
    lines += ["", "## Measured clip data", ""]
    for nm, clip in data["clips"].items():
        f = clip["fit"]
        lines += [f"### {nm}", "",
                  f"- Triangles: {clip['mesh']['triangles']} (budget {TRI_BUDGET}), vertices: {clip['mesh']['vertices']}",
                  f"- Size (Roblox X, Y, Z studs): {f['size_studs_roblox']}",
                  f"- Bounding-box centre relative to Head.HatAttachment (Roblox axes): {f['bbox_center_rel_hat_attachment_roblox']}",
                  f"- Handle `HatAttachment.Position`: {f['handle_attachment_position']}",
                  f"- Span centred on the attachment: {f['centred_span_studs']}",
                  f"- Size-limit fit: " + ", ".join(f"{k}: {'yes' if v else 'no'}" for k, v in f["fits"].items()),
                  ""]
    with open(os.path.join(DIRS["DOCUMENTATION"], "Validation_Report.md"), "w") as fh:
        fh.write("\n".join(lines))
    log(f"validation: {passed}/{len(checks)} passed")
    if passed != len(checks):
        sys.exit(1)


if __name__ == "__main__":
    main()
