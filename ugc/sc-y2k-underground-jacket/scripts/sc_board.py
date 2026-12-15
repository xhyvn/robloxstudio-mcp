"""Presentation board (fashion tech-pack style) composed from the renders."""
from __future__ import annotations

import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sc_graphics as GX  # noqa: E402
import sc_textures as T  # noqa: E402

BG = (12, 12, 14)
LINE = (58, 58, 62)
INK = (214, 211, 207)
DIM = (140, 138, 136)


def tile(path, w, h):
    im = Image.open(path).convert("RGB")
    im = ImageOps.fit(im, (w, h), Image.LANCZOS, centering=(0.5, 0.5))
    return im


def framed(board, im, x, y):
    board.paste(im, (x, y))
    ImageDraw.Draw(board).rectangle((x - 1, y - 1, x + im.width, y + im.height), outline=LINE, width=2)


def txt(d, xy, s, key, size, fill=INK, tracking=0.12, anchor="la"):
    m = GX.text_mask(s, key, size, tracking)
    return m


def put_text(board, s, key, size, x, y, fill=INK, tracking=0.12, center_w=None):
    m = GX.text_mask(s, key, size, tracking)
    if center_w:
        x = int(x + (center_w - m.width) / 2)
    board.paste(Image.new("RGB", m.size, fill), (int(x), int(y)), m)
    return m.height


def build(build_dir, out_path):
    r = os.path.join(build_dir, "renders")
    A = os.path.join(r, "A_WashedBlack")
    W, H = 3000, 2700
    board = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(board)
    M = 60
    side_w = 620
    main_w = W - side_w - 3 * M
    big = (main_w - M) // 2
    framed(board, tile(os.path.join(A, "01_front.jpg"), big, 1250), M, M)
    framed(board, tile(os.path.join(A, "02_back.jpg"), big, 1250), M * 2 + big, M)
    small = (main_w - 3 * M) // 4
    y2 = M * 2 + 1250
    for i, name in enumerate(("03_side.jpg", "05_hood_closeup.jpg", "07b_chest_closeup.jpg", "06_sleeve_stripe_closeup.jpg")):
        framed(board, tile(os.path.join(A, name), small, 640), M + i * (small + M), y2)
    y3 = y2 + 640 + M
    cw_w = (main_w - 3 * M) // 4
    items = [(os.path.join(A, "04_three_quarter.jpg"), "WASHED BLACK"),
             (os.path.join(r, "B_DarkMaroon", "04_three_quarter.jpg"), "DARK MAROON"),
             (os.path.join(r, "C_DirtyWhite", "04_three_quarter.jpg"), "DIRTY WHITE"),
             (os.path.join(A, "09_roblox_fitting_preview_front.jpg"), "ROBLOX FIT PREVIEW")]
    ch = H - y3 - M - 60
    for i, (p, label) in enumerate(items):
        x = M + i * (cw_w + M)
        framed(board, tile(p, cw_w, ch), x, y3)
        put_text(board, label, "display_xb", 26, x, y3 + ch + 18, DIM, 0.3, center_w=cw_w)

    # side panel
    sx = W - side_w - M
    d.rectangle((sx, M, sx + side_w, H - M), outline=LINE, width=2)
    y = M + 50
    y += put_text(board, "SC — SPACE CLUB", "display", 44, sx, y, INK, 0.2, center_w=side_w) + 30
    em = GX.emblem(900).resize((380, 380), Image.LANCZOS)
    board.paste(Image.new("RGB", em.size, INK), (sx + (side_w - 380) // 2, y), em)
    y += 380 + 30
    y += put_text(board, "Y2K UNDERGROUND ARCHIVE", "display_xb", 30, sx, y, INK, 0.25, center_w=side_w) + 14
    y += put_text(board, "OVERSIZED CROPPED HOODED TRACK JACKET", "sans_med", 21, sx, y, DIM, 0.12, center_w=side_w) + 40
    d.line((sx + 60, y, sx + side_w - 60, y), fill=LINE, width=2)
    y += 40
    sw = 150
    gap = (side_w - 3 * sw) // 4
    for i, (name, cw) in enumerate(T.COLORWAYS.items()):
        x = sx + gap + i * (sw + gap)
        main = cw["main"]
        board.paste(Image.new("RGB", (sw, 120), main), (x, y))
        board.paste(Image.new("RGB", (sw, 28), cw["sec"]), (x, y + 120))
        board.paste(Image.new("RGB", (sw, 18), cw["stripe"]), (x, y + 148))
        d.rectangle((x - 1, y - 1, x + sw, y + 166), outline=LINE, width=2)
        put_text(board, name.split("_", 1)[1].replace("Washed", "WASHED ").replace("Dark", "DARK ").replace("Dirty", "DIRTY ").upper(), "sans", 17, x, y + 182, INK, 0.08, center_w=sw)
        put_text(board, main.upper(), "mono_med", 16, x, y + 212, DIM, 0.05, center_w=sw)
    y += 270
    d.line((sx + 60, y, sx + side_w - 60, y), fill=LINE, width=2)
    y += 40
    y += put_text(board, "DESIGN FEATURES", "display_xb", 26, sx + 60, y, INK, 0.25) + 22
    for f in ("Cropped boxy silhouette", "Dropped shoulders, extra-wide sleeves",
              "Lined black hood, worn down", "3-stripe taped sleeves",
              "Original SC gothic emblem", "Washed vintage texture + cracked print",
              "Ribbed cuffs, drawcord hem + clips", "Metal zip worn open + facings"):
        y += put_text(board, "–  " + f, "sans_med", 22, sx + 60, y, DIM, 0.04) + 16
    y += 24
    d.line((sx + 60, y, sx + side_w - 60, y), fill=LINE, width=2)
    y += 40
    y += put_text(board, "ROBLOX LAYERED CLOTHING", "display_xb", 26, sx + 60, y, INK, 0.25) + 22
    for f in ("Single mesh, 3,952 tris, 1 PBR set", "R15-named rig, <= 4 influences",
              "Official cages via fit script", "Colour / Normal / Roughness / Metal"):
        y += put_text(board, "–  " + f, "sans_med", 22, sx + 60, y, DIM, 0.04) + 16
    uvp = os.path.join(build_dir, "uv", "uv_layout_preview.png")
    if os.path.exists(uvp):
        y += 30
        size = min(side_w - 120, H - M - 110 - y - 40)
        if size > 200:
            put_text(board, "UV ATLAS", "display_xb", 22, sx + 60, y, DIM, 0.3)
            uv = Image.open(uvp).convert("RGB").resize((size, size), Image.LANCZOS)
            framed(board, uv, sx + (side_w - size) // 2, y + 36)
    put_text(board, "SC/UGD-026 · EST. 2026", "mono", 20, sx, H - M - 60, DIM, 0.2, center_w=side_w)
    board.save(out_path, quality=92)
    return out_path


if __name__ == "__main__":
    b = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "build")
    print(build(b, os.path.join(b, "SC_Y2K_Presentation_Board.jpg")))
