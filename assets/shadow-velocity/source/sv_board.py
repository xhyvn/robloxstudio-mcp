"""SHADOW VELOCITY - presentation board composed from the renders."""
import json
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
R = lambda *p: os.path.join(ROOT, *p)  # noqa: E731

W, H = 2560, 1600
BG = (34, 35, 39)
CARD = (44, 45, 50)
TXT = (236, 236, 238)
SUB = (160, 162, 170)


def font(name, size):
    for path in (f"/usr/share/fonts/opentype/inter/{name}.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


F_TITLE = font("InterDisplay-Bold", 66)
F_SUB = font("Inter-Regular", 24)
F_LABEL = font("Inter-SemiBold", 19)
F_H = font("Inter-SemiBold", 26)
F_B = font("Inter-Regular", 20)
F_BB = font("Inter-SemiBold", 20)


def rounded(img, radius=18):
    m = Image.new("L", img.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, img.size[0] - 1, img.size[1] - 1], radius, fill=255)
    out = Image.new("RGBA", img.size)
    out.paste(img.convert("RGBA"), (0, 0), m)
    return out


def crop_center(img, cw, ch, cy=0.5):
    w, h = img.size
    x0 = (w - cw) // 2
    y0 = int((h - ch) * cy)
    return img.crop((x0, y0, x0 + cw, y0 + ch))


def place(board, img, xy, size, label=None, radius=18, fit="cover", bg=(26, 27, 30)):
    w, h = size
    if fit == "cover":
        im = img.copy()
        s = max(w / im.width, h / im.height)
        im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
        im = crop_center(im, w, h)
    else:
        im = Image.new("RGB", size, bg)
        t = img.copy().convert("RGBA")
        t.thumbnail((w - 16, h - 16), Image.LANCZOS)
        im.paste(t, ((w - t.width) // 2, (h - t.height) // 2), t)
    board.alpha_composite(rounded(im, radius), xy)
    if label:
        d = ImageDraw.Draw(board)
        tw = d.textlength(label, font=F_LABEL)
        d.rounded_rectangle([xy[0] + 12, xy[1] + 12, xy[0] + 32 + tw, xy[1] + 46], 10, fill=(18, 18, 21, 200))
        d.text((xy[0] + 22, xy[1] + 16), label, font=F_LABEL, fill=TXT)


def main():
    stats = json.load(open(R("presentation", "stats.json")))
    board = Image.new("RGBA", (W, H), BG + (255,))
    d = ImageDraw.Draw(board)
    d.text((40, 32), "SHADOW VELOCITY", font=F_TITLE, fill=TXT)
    d.text((44, 108), "Oversized cropped athletic shirt  ·  Roblox blocky R15  ·  layered-clothing-ready mesh + classic template",
           font=F_SUB, fill=SUB)
    # emblem lock-up, top right
    em = Image.open(R("renders", "10_detail_emblem.png"))

    av = Image.open(R("renders", "05_avatar_r15_front.png"))
    place(board, crop_center(av, 1100, 1800), (40, 160), (623, 1010), "R15 AVATAR PREVIEW")
    fr = Image.open(R("renders", "01_front.png"))
    bk = Image.open(R("renders", "02_back.png"))
    place(board, crop_center(fr, 1600, 880, 0.45), (683, 160), (917, 498), "FRONT")
    place(board, crop_center(bk, 1600, 880, 0.45), (683, 672), (917, 498), "BACK")
    hero = Image.open(R("renders", "04_hero_three_quarter.png"))
    place(board, crop_center(hero, 1600, 1200, 0.45), (1620, 160), (900, 660), "3/4 VIEW")
    place(board, Image.open(R("classic", "ShadowVelocity_Classic_Shirt_585x559.png")), (1620, 836),
          (346, 334), "CLASSIC 585×559", fit="contain", bg=(88, 89, 95))
    place(board, Image.open(R("renders", "09_uv_texture_layout.png")), (1980, 836), (334, 334), "UV ATLAS")
    side = Image.open(R("renders", "03_side.png"))
    place(board, crop_center(side, 900, 1500, 0.5), (2328, 836), (192, 334), "SIDE")

    tiles = [("10_detail_emblem", "SPLIT-PRISM EMBLEM"), ("11_detail_side_panel_hem", "MESH PANEL · PIPING · HEM"),
             ("12_detail_layered_sleeve", "LAYERED SLEEVE"), ("13_detail_back_yoke_collar", "BACK YOKE · COLLAR")]
    for i, (n, lab) in enumerate(tiles):
        place(board, Image.open(R("renders", n + ".png")), (40 + i * 395, 1190), (375, 375), lab)

    # ---- spec card ---------------------------------------------------------------
    x0, y0, cw, ch = 1620, 1190, 900, 375
    d.rounded_rectangle([x0, y0, x0 + cw, y0 + ch], 18, fill=CARD + (255,))
    d.text((x0 + 26, y0 + 20), "Palette (measured surface area)", font=F_H, fill=TXT)
    pal = stats["palette"]
    sw = [("Matte black", (18, 18, 20), pal["black"]), ("Silver grey", (150, 153, 160), pal["silver"]),
          ("White", (231, 231, 228), pal["white"])]
    bx = x0 + 26
    bar_w = 400
    for name, rgb, frac in sw:
        w = int(bar_w * frac)
        d.rectangle([bx, y0 + 64, bx + w, y0 + 92], fill=rgb + (255,))
        bx += w
    yy = y0 + 104
    for name, rgb, frac in sw:
        d.rounded_rectangle([x0 + 26, yy + 3, x0 + 44, yy + 21], 4, fill=rgb + (255,), outline=(90, 90, 96))
        d.text((x0 + 54, yy), f"{name}", font=F_B, fill=TXT)
        d.text((x0 + 230, yy), f"{frac * 100:.0f} %", font=F_BB, fill=TXT)
        yy += 30
    specs = [("Triangles", f"{stats['triangles']:,} / 4k layered budget"),
             ("Textures", f"{stats['texture_game']}² PBR · {stats['texels_per_stud_game']:.0f} px/stud"),
             ("Maps", "Color · Normal(GL) · Rough · Metal"),
             ("Rig", "R15 bone names · ≤4 influences"),
             ("Mesh", "1 object · 1 material · 0.03 stud thickness")]
    yy = y0 + 210
    for k, v in specs:
        d.text((x0 + 26, yy), k, font=F_BB, fill=SUB)
        d.text((x0 + 140, yy), v, font=F_B, fill=TXT)
        yy += 30
    cx = x0 + 500
    d.text((cx, y0 + 20), "Blender project", font=F_H, fill=TXT)
    tree = ["SV_00_Garment", "SV_01_Rig_R15", "SV_02_Reference_Mannequin", "SV_03_Cages_ImportOfficial",
            "SV_04_Studio_Lighting", "SV_05_Cameras"]
    yy = y0 + 64
    for t in tree:
        d.text((cx, yy), "▸ " + t, font=F_B, fill=TXT)
        yy += 29
    d.text((cx, yy + 12), "Routes to Roblox", font=F_BB, fill=SUB)
    d.text((cx, yy + 42), "A  Classic Shirt — upload the 585×559 PNG", font=F_B, fill=TXT)
    d.text((cx, yy + 70), "B  Layered — add official cages, then AFT", font=F_B, fill=TXT)

    out = R("presentation", "ShadowVelocity_Board.png")
    board.convert("RGB").save(out, optimize=True)
    small = board.convert("RGB")
    small.thumbnail((1600, 1000), Image.LANCZOS)
    small.save(R("presentation", "ShadowVelocity_Board_preview.jpg"), quality=90)
    print("board ->", out)


if __name__ == "__main__":
    main()
