"""SHADOW VELOCITY - texture baking without a renderer.

The design is analytic (sv_design). For every texel of the atlas we find the
triangle that owns it (UV-space rasterizer with a few pixels of extrapolated
padding), interpolate the design position P0 / panel coords, evaluate the
design and write BaseColor / Roughness / Metalness / Height. The tangent-space
normal map (OpenGL, +Y up - the convention Blender and Roblox use) comes from
the height gradient measured in UV space, so it follows the MikkTSpace
tangent frame for any island rotation.

Also builds the classic 585x559 Shirt template from the same functions.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import sv_design as SD
from sv_params import *


# ----------------------------------------------------------------------------
def rasterize(tri_uv, tri_attr, W, H, pad=4.0):
    K = tri_attr.shape[2]
    best = np.full((H, W), -1e9, np.float32)
    out = np.zeros((H, W, K), np.float32)
    for t in range(len(tri_uv)):
        p = tri_uv[t].astype(np.float64) * [W, H]
        p[:, 1] = H - p[:, 1]
        x0 = int(max(np.floor(p[:, 0].min() - pad), 0)); x1 = int(min(np.ceil(p[:, 0].max() + pad), W))
        y0 = int(max(np.floor(p[:, 1].min() - pad), 0)); y1 = int(min(np.ceil(p[:, 1].max() + pad), H))
        if x1 <= x0 or y1 <= y0:
            continue
        xs = np.arange(x0, x1) + 0.5
        ys = np.arange(y0, y1) + 0.5
        Xg, Yg = np.meshgrid(xs, ys)
        (ax, ay), (bx, by), (cx, cy) = p
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12:
            continue
        l0 = ((by - cy) * (Xg - cx) + (cx - bx) * (Yg - cy)) / den
        l1 = ((cy - ay) * (Xg - cx) + (ax - cx) * (Yg - cy)) / den
        l2 = 1 - l0 - l1
        a2 = abs(den)
        h0 = a2 / np.hypot(bx - cx, by - cy)
        h1 = a2 / np.hypot(cx - ax, cy - ay)
        h2 = a2 / np.hypot(ax - bx, ay - by)
        score = np.minimum(np.minimum(l0 * h0, l1 * h1), l2 * h2)
        cur = best[y0:y1, x0:x1]
        m = (score > -pad) & (score > cur)
        if not m.any():
            continue
        cur[m] = score[m]
        A = tri_attr[t]
        val = l0[..., None] * A[0] + l1[..., None] * A[1] + l2[..., None] * A[2]
        o = out[y0:y1, x0:x1]
        o[m] = val[m]
    return out, best


def dilate(img, valid, iters=24):
    img = img.copy()
    valid = valid.copy()
    for _ in range(iters):
        if valid.all():
            break
        acc = np.zeros_like(img)
        cnt = np.zeros(valid.shape, np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                sv = np.roll(np.roll(valid, dy, 0), dx, 1)
                si = np.roll(np.roll(img, dy, 0), dx, 1)
                acc += si * sv[..., None]
                cnt += sv
        new = (~valid) & (cnt > 0)
        img[new] = acc[new] / cnt[new][:, None]
        valid = valid | new
    return img


def _triangles(S):
    """Outer surface triangles with per-corner [P0(3), DUV(2), panel(1)]."""
    uvs, attrs = [], []
    for fi, f in enumerate(S.faces):
        A = np.concatenate([S.P0[list(f)], S.duv[fi], np.full((4, 1), S.panel[fi])], 1)
        for tri in ((0, 1, 2), (0, 2, 3)):
            uvs.append(S.uv[fi][list(tri)])
            attrs.append(A[list(tri)])
    return np.array(uvs), np.array(attrs)


def bake_atlas(S, res=TEX_MASTER):
    tri_uv, tri_attr = _triangles(S)
    out, best = rasterize(tri_uv, tri_attr, res, res, pad=4.0)
    valid = best > -4.0
    inside = best > -0.5
    ppu = res / S.atlas_size                      # pixels per stud
    aa = 1.0 / ppu
    idx = np.nonzero(valid)
    a = out[idx]
    panel = np.rint(a[:, 5]).astype(int)
    r = SD.evaluate(a[:, 0:3].astype(np.float64), a[:, 3:5].astype(np.float64), panel, aa)

    def put(v, k):
        img = np.zeros((res, res, k), np.float32)
        img[idx] = v.reshape(len(v), k)
        return img

    alb = put(r["albedo"], 3)
    rough = put(r["rough"], 1)
    metal = put(r["metal"], 1)
    height = put(r["height"], 1)[..., 0]

    gy, gx = np.gradient(height)                   # per pixel (rows down, cols right)
    nx = -gx * ppu
    ny = gy * ppu                                  # v axis points up
    nz = np.ones_like(nx)
    n = np.stack([nx, ny, nz], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    grad_ok = valid & np.roll(valid, 1, 0) & np.roll(valid, -1, 0) & np.roll(valid, 1, 1) & np.roll(valid, -1, 1)
    n[~grad_ok] = (0, 0, 1)

    maps = dict(albedo=dilate(alb, valid), rough=dilate(rough, valid), metal=dilate(metal, valid),
                normal=dilate(n, grad_ok), height=dilate(height[..., None], valid)[..., 0])
    flat = ~(valid | grad_ok)
    maps["normal"][flat & ~np.isfinite(maps["normal"]).all(-1)] = (0, 0, 1)
    nn = maps["normal"]
    nn /= np.maximum(np.linalg.norm(nn, axis=-1, keepdims=True), 1e-6)
    maps["inside"] = inside
    maps["ppu"] = ppu
    return maps


def to8(a):
    return (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)


def save_maps(maps, folder, res_out, suffix=""):
    out = {}
    alb = Image.fromarray(to8(maps["albedo"]), "RGB")
    nrm = Image.fromarray(to8(maps["normal"] * 0.5 + 0.5), "RGB")
    rgh = Image.fromarray(to8(maps["rough"][..., 0]), "L")
    met = Image.fromarray(to8(maps["metal"][..., 0]), "L")
    if alb.size[0] != res_out:
        alb = alb.resize((res_out, res_out), Image.LANCZOS)
        rgh = rgh.resize((res_out, res_out), Image.LANCZOS)
        met = met.resize((res_out, res_out), Image.LANCZOS)
        n = np.asarray(nrm.resize((res_out, res_out), Image.LANCZOS)).astype(np.float32) / 255 * 2 - 1
        n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-6)
        nrm = Image.fromarray(to8(n * 0.5 + 0.5), "RGB")
    for key, img in (("BaseColor", alb), ("Normal", nrm), ("Roughness", rgh), ("Metalness", met)):
        path = f"{folder}/ShadowVelocity_{key}{suffix}.png"
        img.save(path, optimize=True)
        out[key] = path
    return out


def palette_stats(maps):
    """Surface-area share of black / silver / white (uniform texel density)."""
    a = maps["albedo"][maps["inside"]]
    lum = a @ np.array([0.2126, 0.7152, 0.0722])
    black = (lum < 0.30).mean()
    white = (lum > 0.80).mean()
    silver = 1 - black - white
    return dict(black=float(black), silver=float(silver), white=float(white))


# ---------------------------------------------------------------- UV layout ---
def uv_layout_image(S, albedo_path, out_path, res=2048):
    base = Image.open(albedo_path).convert("RGB").resize((res, res), Image.LANCZOS)
    base = Image.blend(base, Image.new("RGB", base.size, (20, 20, 24)), 0.35)
    ov = Image.new("RGBA", base.size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)
    for fi, f in enumerate(S.faces):
        pts = [(u * res, (1 - v) * res) for u, v in S.uv[fi]]
        dr.polygon(pts, outline=(120, 200, 255, 170))
    img = Image.alpha_composite(base.convert("RGBA"), ov).convert("RGB")
    img.save(out_path, optimize=True)
    return out_path


# ---------------------------------------------------------------- classic -----
# Roblox classic Shirt template (585 x 559). Region origins (x, y, w, h).
CLASSIC = {
    "T_UP": (231, 8, 128, 64), "T_FRONT": (231, 74, 128, 128), "T_DOWN": (231, 204, 128, 64),
    "T_R": (165, 74, 64, 128), "T_L": (361, 74, 64, 128), "T_BACK": (427, 74, 128, 128),
    # right arm (character's right): row L B R F, U/D above/below F
    "RA_L": (19, 355, 64, 128), "RA_B": (85, 355, 64, 128), "RA_R": (151, 355, 64, 128),
    "RA_F": (217, 355, 64, 128), "RA_U": (217, 289, 64, 64), "RA_D": (217, 485, 64, 64),
    # left arm: row F L B R, U/D above/below F
    "LA_F": (308, 355, 64, 128), "LA_L": (374, 355, 64, 128), "LA_B": (440, 355, 64, 128),
    "LA_R": (506, 355, 64, 128), "LA_U": (308, 289, 64, 64), "LA_D": (308, 485, 64, 64),
}


def _classic_points(name, s, t):
    """s,t in [0,1] (image right, image down) -> avatar box point + face info."""
    zero = np.zeros_like(s)
    if name.startswith("T_"):
        face = name[2:]
        if face == "FRONT":
            x, y, z = -1 + 2 * s, zero - 0.5, 4 - 2 * t
        elif face == "BACK":
            x, y, z = 1 - 2 * s, zero + 0.5, 4 - 2 * t
        elif face == "R":
            x, y, z = zero - 1, 0.5 - s, 4 - 2 * t
        elif face == "L":
            x, y, z = zero + 1, -0.5 + s, 4 - 2 * t
        elif face == "UP":
            x, y, z = -1 + 2 * s, 0.5 - t, zero + 4
        else:
            x, y, z = -1 + 2 * s, -0.5 + t, zero + 2
        return "torso", face, x, y, z
    arm, face = name.split("_")
    sgn = 1 if arm == "LA" else -1
    xin, xout = sgn * 1.0, sgn * 2.0
    if face == "F":
        x = (1 + s) if sgn > 0 else (-2 + s); y = zero - 0.5; z = 4 - 2 * t
    elif face == "B":
        x = (2 - s) if sgn > 0 else (-1 - s); y = zero + 0.5; z = 4 - 2 * t
    elif face == "L":       # +X facing side
        x = zero + (xout if sgn > 0 else xin); y = -0.5 + s; z = 4 - 2 * t
    elif face == "R":       # -X facing side
        x = zero + (xin if sgn > 0 else xout); y = 0.5 - s; z = 4 - 2 * t
    elif face == "U":
        x = (1 + s) if sgn > 0 else (-2 + s); y = 0.5 - t; z = zero + 4
    else:
        x = (1 + s) if sgn > 0 else (-2 + s); y = -0.5 + t; z = zero + 2
    return "arm", face, x, y, z


def _to_design(region, face, x, y, z, name):
    """Avatar surface point -> garment design position, panel coords, panel."""
    n = len(x)
    if region == "torso":
        X, Y, Z = 1.04 * x, 1.28 * y, Z_HEM + (z - 2) * (Z_TOP - Z_HEM) / 2
        if face == "FRONT":
            pan, U, V = F_["FRONT"], X, Z
        elif face == "BACK":
            pan, U, V = F_["BACK"], -X, Z
        elif face == "UP":
            pan, U, V = F_["TOP"], X, Y
        elif face == "L":
            pan, U, V = F_["SIDE_L"], Y, Z
        elif face == "R":
            pan, U, V = F_["SIDE_R"], -Y, Z
        else:
            pan, U, V = -1, X, Y
    else:
        sgn = np.sign(x[0]) if np.ndim(x) else 1
        X = np.sign(x) * (W_B + (np.abs(x) - 1) * (W_S - W_B))
        Y = 1.28 * y
        Z = Z_TOP - (4 - z)
        endp = F_["END_L"] if name.startswith("LA") else F_["END_R"]
        if face == "F":
            pan, U, V = F_["FRONT"], X, Z
        elif face == "B":
            pan, U, V = F_["BACK"], -X, Z
        elif face == "U":
            pan, U, V = F_["TOP"], X, Y
        elif face == "L":
            pan, U, V = endp, Y, Z
        elif face == "R":
            pan, U, V = endp, -Y, Z
        else:
            pan, U, V = -1, X, Y
    P0 = np.stack([X, Y, Z], 1)
    return P0, np.stack([U, V], 1), np.full(n, pan)


F_ = PANEL


def classic_template(out_path, guide_path, ss=4):
    Wt, Ht = 585, 559
    big = np.zeros((Ht * ss, Wt * ss, 4), np.float32)
    ppu_c = 64 * ss                # template px per avatar stud
    aa = 1.0 / ppu_c * 1.2
    light = np.array([-0.35, 0.55, 0.76]); light /= np.linalg.norm(light)
    face_shade = dict(FRONT=1.0, BACK=0.93, L=0.86, R=0.86, UP=1.06, DOWN=0.7, F=1.0, B=0.93, U=1.06, D=0.7)
    for name, (x0, y0, w, h) in CLASSIC.items():
        W, Hh = w * ss, h * ss
        s = (np.arange(W) + 0.5) / W
        t = (np.arange(Hh) + 0.5) / Hh
        Sg, Tg = np.meshgrid(s, t)
        region, face, x, y, z = _classic_points(name, Sg.ravel(), Tg.ravel())
        x, y, z = [np.broadcast_to(np.asarray(v, float), Sg.ravel().shape).copy() for v in (x, y, z)]
        P0, DUV, pan = _to_design(region, face, x, y, z, name)
        rgba = np.zeros((len(x), 4), np.float32)
        if pan[0] < 0:   # torso bottom / hand ends
            rgba[:, :3] = BLACK
            rgba[:, 3] = 1.0 if region == "torso" else 0.0
        else:
            r = SD.evaluate(P0, DUV, pan, aa)
            col = r["albedo"]
            hgt = r["height"].reshape(Hh, W)
            gy, gx = np.gradient(hgt)
            nrm = np.stack([-gx * ppu_c, gy * ppu_c, np.ones_like(gx)], -1)
            nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
            shade = (nrm @ light) / light[2]
            shade = (0.55 + 0.45 * shade).reshape(-1)
            metal = r["metal"]
            sheen = 1 + metal * 0.35 * (0.5 - t[np.newaxis].T.repeat(W, 1).reshape(-1))
            # soft ambient occlusion toward panel edges and the sleeve opening
            ao = 1 - 0.10 * (1 - sstep_(0.0, 0.12, np.minimum(Sg, 1 - Sg).ravel() * (w / 64)))
            col = col * (shade * face_shade[face] * sheen * ao)[:, None]
            rgba[:, :3] = np.clip(col, 0, 1)
            rgba[:, 3] = 1.0
            if region == "arm" and face in ("F", "B", "L", "R"):
                Z = P0[:, 2]
                under = (Z < Z_SLV) & (Z >= INNER_Z[0])
                rgba[under, :3] = np.array(WHITE) * 0.92 * (0.9 + 0.1 * np.sin(2 * np.pi * DUV[under, 0] / 0.028))[:, None]
                rgba[(Z < INNER_Z[0]), 3] = 0.0
                rgba[(Z < INNER_Z[0]), :3] = 0.0
        big[y0 * ss:(y0 + h) * ss, x0 * ss:(x0 + w) * ss] = rgba.reshape(Hh, W, 4)
    # premultiplied downsample
    pm = big.copy()
    pm[..., :3] *= pm[..., 3:4]
    small = pm.reshape(Ht, ss, Wt, ss, 4).mean((1, 3))
    a = small[..., 3:4]
    small[..., :3] = np.where(a > 1e-4, small[..., :3] / np.maximum(a, 1e-4), 0)
    img = Image.fromarray(to8(small), "RGBA")
    img.save(out_path, optimize=True)

    # guide overlay for checking against the official template
    g = img.copy().convert("RGBA")
    bg = Image.new("RGBA", g.size, (90, 90, 96, 255))
    g = Image.alpha_composite(bg, g)
    dr = ImageDraw.Draw(g)
    for name, (x0, y0, w, h) in CLASSIC.items():
        dr.rectangle([x0, y0, x0 + w - 1, y0 + h - 1], outline=(255, 70, 70, 255))
        dr.text((x0 + 3, y0 + 2), name, fill=(255, 230, 80, 255))
    g.convert("RGB").save(guide_path, optimize=True)
    return out_path


def sstep_(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)
