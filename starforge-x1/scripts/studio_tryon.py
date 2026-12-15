"""studio_tryon.py - data for trying STARFORGE X1 on in Roblox Studio without uploading.

build_all.py calls write_tryon() after the FBX export. It writes, under
studio/tryon/:

  STARFORGE_LEFT_mesh.json   positions / normals / UVs / triangles in Roblox
                             axes (studs), centred on the mesh bounding box,
                             plus where that centre sits relative to the
                             foot-bottom centre ("center_offset")
  STARFORGE_LEFT_color.b64   512x512 colour, raw RGB bytes, base64
  STARFORGE_LEFT_normal.b64  256x256 normal map, raw RGB bytes, base64
  STARFORGE_LEFT_metal.b64   256x256 metalness, raw grey bytes, base64
  STARFORGE_LEFT_rough.b64   256x256 roughness, raw grey bytes, base64

studio/tryon/build_tryon.luau turns these into a MeshPart with
AssetService EditableMesh + EditableImage (nothing is uploaded; the part
exists only while the place is open), and studio/tryon/run_tryon.py sends it
to Studio through Studio's built-in MCP server.
"""
import base64
import json
import os

from PIL import Image

import roblox_export as RE


def _b64_image(path, size, mode):
    im = Image.open(path).convert(mode)
    if im.size != (size, size):
        im = im.resize((size, size), Image.LANCZOS)
    return base64.b64encode(im.tobytes()).decode("ascii"), {"size": [size, size], "channels": len(mode)}


def mesh_payload(ob):
    me = ob.data
    me.calc_loop_triangles()
    uv = me.uv_layers.active.data
    cn = me.corner_normals
    pos = [RE.blender_to_roblox(v.co) for v in me.vertices]
    lo = [min(p[i] for p in pos) for i in range(3)]
    hi = [max(p[i] for p in pos) for i in range(3)]
    c = [(a + b) / 2 for a, b in zip(lo, hi)]
    positions = []
    for p in pos:
        positions += [round(p[0] - c[0], 5), round(p[1] - c[1], 5), round(p[2] - c[2], 5)]
    nidx, normals, uidx, uvs, faces = {}, [], {}, [], []
    for tri in me.loop_triangles:
        for li, vi in zip(tri.loops, tri.vertices):
            n = RE.blender_to_roblox(cn[li].vector)
            nk = (round(n[0], 4), round(n[1], 4), round(n[2], 4))
            if nk not in nidx:
                nidx[nk] = len(nidx)
                normals += list(nk)
            u, v = uv[li].uv
            uk = (round(u, 5), round(1.0 - v, 5))   # Roblox UV origin is the image's top-left
            if uk not in uidx:
                uidx[uk] = len(uidx)
                uvs += list(uk)
            faces += [vi, nidx[nk], uidx[uk]]
    return {
        "name": ob.name,
        "units": "studs, Roblox axes (X right, Y up, -Z = toe)",
        "center_offset": [round(x, 5) for x in c],
        "size": [round(b - a, 5) for a, b in zip(lo, hi)],
        "positions": positions,
        "normals": normals,
        "uvs": uvs,
        "faces": faces,
        "face_layout": "per corner: vertex, normal, uv (0-based); 3 corners per triangle",
        "triangles": len(me.loop_triangles),
    }


def write_tryon(ob, maps, normal_path, out_dir, stem="STARFORGE_LEFT"):
    os.makedirs(out_dir, exist_ok=True)
    mesh = mesh_payload(ob)
    images = {}
    for key, path, size, mode in (("color", maps["color"], 512, "RGB"),
                                  ("normal", normal_path, 256, "RGB"),
                                  ("metal", maps["metalness"], 256, "L"),
                                  ("rough", maps["roughness"], 256, "L")):
        data, info = _b64_image(path, size, mode)
        with open(os.path.join(out_dir, f"{stem}_{key}.b64"), "w") as fh:
            fh.write(data)
        images[key] = info
    mesh["images"] = images
    with open(os.path.join(out_dir, f"{stem}_mesh.json"), "w") as fh:
        json.dump(mesh, fh, separators=(",", ":"))
    return {"triangles": mesh["triangles"], "vertices": len(mesh["positions"]) // 3,
            "normals": len(mesh["normals"]) // 3, "uvs": len(mesh["uvs"]) // 2,
            "center_offset": mesh["center_offset"], "size": mesh["size"], "images": images}
