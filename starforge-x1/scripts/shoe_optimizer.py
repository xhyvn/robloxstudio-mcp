"""shoe_optimizer.py - turns the editable component objects into Roblox meshes.

* joins the LEFT shoe's components into one mesh "LeftShoe" (Roblox layered
  accessories take a single mesh per accessory), keeping per-face tags
  (sf_part, sf_wall, sf_side, sf_station) and a new "sf_comp" component index
* welds coincident vertices only inside a component, dissolves degenerate
  geometry, recomputes normals, re-applies smooth-by-angle
* removes the removable ORBIT CHAIN for the "no chain" variant
* mirrors LeftShoe into RightShoe (same UVs, so one texture serves both)
* validates against the layered-accessory geometry rules that can be checked
  offline: triangle budget, closed (watertight) parts, no n-gons, no zero-area
  faces, no vertex colours, one UV set inside 0-1, no loose geometry

Run standalone on a saved source file:
  python shoe_optimizer.py export/STARFORGE_X1_source.blend
"""
import math
import os
import sys

import bpy
import bmesh
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sf_common as C  # noqa: E402
import generate_starforge as G  # noqa: E402

CHAIN_COMPONENT = "OrbitChain"


def _component_index(name):
    return G.COMPONENTS.index(name)


def role_material(role):
    """Placeholder material that only records its role (used when no colorway is bound)."""
    m = bpy.data.materials.get("SF_ROLE_" + role) or bpy.data.materials.new("SF_ROLE_" + role)
    m["sf_role"] = role
    return m


def join_components(objs, name, collection, exclude=()):
    """Join copies of the component objects (in shoe-local space) into one mesh."""
    copies = []
    for comp in G.COMPONENTS:
        src = objs.get(comp)
        if src is None or comp in exclude:
            continue
        me = src.data.copy()
        ob = bpy.data.objects.new(f"_tmp_{comp}", me)
        collection.objects.link(ob)
        attr = me.attributes.get("sf_comp") or me.attributes.new("sf_comp", "INT", "FACE")
        attr.data.foreach_set("value", [_component_index(comp)] * len(me.polygons))
        roles = src.get("sf_roles", "").split(",")
        for i, role in enumerate(roles):  # every slot must carry a role material
            if i < len(me.materials) and me.materials[i] is None:
                me.materials[i] = role_material(role)
        copies.append(ob)
    bpy.context.view_layer.update()
    with bpy.context.temp_override(active_object=copies[0], object=copies[0], selected_objects=copies,
                                   selected_editable_objects=copies):
        r = bpy.ops.object.join()
    if "FINISHED" not in r:
        raise RuntimeError("join failed: %s" % r)
    ob = copies[0]
    ob.name = name
    ob.data.name = name
    ob.matrix_world = Matrix.Identity(4)
    roles = []
    for slot in ob.material_slots:
        roles.append(slot.material.get("sf_role", "Canvas") if slot.material else "Canvas")
    ob["sf_roles"] = ",".join(roles)
    return ob


def clean_mesh(ob, weld=1e-6):
    """Weld coincident verts per component, drop degenerate faces, fix normals."""
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    lc = bm.faces.layers.int.get("sf_comp")
    by_comp = {}
    for f in bm.faces:
        by_comp.setdefault(f[lc] if lc else 0, set()).update(f.verts)
    for verts in by_comp.values():
        bmesh.ops.remove_doubles(bm, verts=list(verts), dist=weld)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-7)
    ngons = [f for f in bm.faces if len(f.verts) > 4]
    if ngons:
        bmesh.ops.triangulate(bm, faces=ngons, quad_method="BEAUTY", ngon_method="BEAUTY")
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.set_sharp_from_angle(angle=math.radians(40.0))
    for name in [a.name for a in me.color_attributes]:
        me.color_attributes.remove(me.color_attributes[name])
    me.update()
    return ob


def remove_component(ob, comp):
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    lc = bm.faces.layers.int["sf_comp"]
    idx = _component_index(comp)
    faces = [f for f in bm.faces if f[lc] == idx]
    bmesh.ops.delete(bm, geom=faces, context="FACES")
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(me)
    bm.free()
    me.update()
    return ob


def mirror_mesh(src, name, collection):
    """Mirror a LEFT export mesh into the RIGHT one (X -> -X, normals flipped)."""
    me = src.data.copy()
    me.name = name
    me.transform(Matrix.Scale(-1.0, 4, (1.0, 0.0, 0.0)))
    me.flip_normals()
    me.update()
    ob = bpy.data.objects.new(name, me)
    collection.objects.link(ob)
    for k in src.keys():
        if k.startswith("sf_"):
            ob[k] = src[k]
    ob["sf_side"] = "R"
    return ob


# ------------------------------------------------------------- validation
def _components(bm):
    seen, count = set(), 0
    for v0 in bm.verts:
        if v0 in seen:
            continue
        count += 1
        stack = [v0]
        seen.add(v0)
        while stack:
            v = stack.pop()
            for e in v.link_edges:
                w = e.other_vert(v)
                if w not in seen:
                    seen.add(w)
                    stack.append(w)
    return count


def component_checks(bm):
    """Per connected piece: signed volume (< 0 = inside-out) and self-intersections.

    Roblox's self-intersection check only compares faces of the same connected
    component, so pieces that overlap each other (a buckle on a strap) are fine.
    """
    from mathutils.bvhtree import BVHTree
    bm.faces.ensure_lookup_table()
    comp, n = {}, 0
    for f0 in bm.faces:
        if f0.index in comp:
            continue
        stack = [f0]
        comp[f0.index] = n
        while stack:
            f = stack.pop()
            for e in f.edges:
                for g in e.link_faces:
                    if g.index not in comp:
                        comp[g.index] = n
                        stack.append(g)
        n += 1
    vol = [0.0] * n
    for f in bm.faces:
        vs = [v.co for v in f.verts]
        for k in range(1, len(vs) - 1):
            vol[comp[f.index]] += vs[0].dot(vs[k].cross(vs[k + 1])) / 6.0
    tree = BVHTree.FromBMesh(bm)
    hits = 0
    for a, b in tree.overlap(tree):
        if a < b and comp[a] == comp[b] and not (set(bm.faces[a].verts) & set(bm.faces[b].verts)):
            hits += 1
    return {"inside_out_components": sum(1 for v in vol if v <= 0), "self_intersecting_face_pairs": hits}


def validate(ob, budget=C.TRI_BUDGET):
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.normal_update()
    tris = sum(len(f.verts) - 2 for f in bm.faces)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    nonmanifold = sum(1 for e in bm.edges if not e.is_manifold)
    zero_area = sum(1 for f in bm.faces if f.calc_area() < 1e-9)
    ngons = sum(1 for f in bm.faces if len(f.verts) > 4)
    quads = sum(1 for f in bm.faces if len(f.verts) == 4)
    loose = sum(1 for v in bm.verts if not v.link_faces)
    comps = _components(bm)
    cchk = component_checks(bm)
    lo = Vector((min(v.co.x for v in bm.verts), min(v.co.y for v in bm.verts), min(v.co.z for v in bm.verts)))
    hi = Vector((max(v.co.x for v in bm.verts), max(v.co.y for v in bm.verts), max(v.co.z for v in bm.verts)))
    bm.free()
    uv_ok, uv_layers = None, len(me.uv_layers)
    if uv_layers:
        xs = [d.uv.x for d in me.uv_layers.active.data]
        ys = [d.uv.y for d in me.uv_layers.active.data]
        uv_ok = min(xs) >= 0 and min(ys) >= 0 and max(xs) <= 1 and max(ys) <= 1
    res = {
        "object": ob.name,
        "triangles": tris, "budget": budget, "within_budget": tris <= budget,
        "vertices": len(me.vertices), "faces": len(me.polygons), "quads": quads,
        "ngons": ngons, "boundary_edges": boundary, "non_manifold_edges": nonmanifold,
        "watertight": boundary == 0 and nonmanifold == 0,
        "zero_area_faces": zero_area, "loose_vertices": loose,
        "connected_components": comps, **cchk,
        "vertex_color_layers": len(me.color_attributes),
        "uv_layers": uv_layers, "uv_inside_0_1": uv_ok,
        "materials": len(me.materials),
        "bbox_min": [round(c, 4) for c in lo], "bbox_max": [round(c, 4) for c in hi],
        "size_studs": [round(c, 4) for c in (hi - lo)],
    }
    res["pass"] = (res["within_budget"] and res["watertight"] and ngons == 0 and zero_area == 0
                   and cchk["inside_out_components"] == 0 and cchk["self_intersecting_face_pairs"] == 0
                   and loose == 0 and res["vertex_color_layers"] == 0 and uv_layers <= 1
                   and (uv_ok is None or uv_ok))
    return res


def symmetry_check(left, right, tol=1e-5):
    """Right must be the exact X-mirror of left (vertex for vertex)."""
    a = left.data.vertices
    b = right.data.vertices
    if len(a) != len(b):
        return {"mirror_exact": False, "reason": "vertex count differs"}
    worst = 0.0
    for va, vb in zip(a, b):
        d = (Vector((-va.co.x, va.co.y, va.co.z)) - vb.co).length
        worst = max(worst, d)
    return {"mirror_exact": worst <= tol, "max_deviation": worst}


def build_export_meshes(objs_left, collection, with_chain=True):
    exclude = () if with_chain else (CHAIN_COMPONENT,)
    left = join_components(objs_left, "LeftShoe", collection, exclude)
    clean_mesh(left)
    return left


def main():
    args = C.script_args()
    path = args[0] if args else os.path.join(C.EXPORT_DIR, "STARFORGE_X1_source.blend")
    bpy.ops.wm.open_mainfile(filepath=path)
    objs = {o["sf_component"]: o for o in bpy.data.objects if o.get("sf_side") == "L" and "sf_component" in o}
    col = C.ensure_collection("STARFORGE_X1_EXPORT")
    left = build_export_meshes(objs, col)
    right = mirror_mesh(left, "RightShoe", col)
    for ob in (left, right):
        print(validate(ob))
    print(symmetry_check(left, right))


if __name__ == "__main__":
    main()
