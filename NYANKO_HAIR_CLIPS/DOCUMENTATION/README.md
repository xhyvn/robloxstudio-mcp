# NYANKO HAIR CLIPS

An original pair of kawaii gothic hair clips for Roblox avatars, built as editable 3D
geometry by one Blender Python script. Each clip has an oversized double-layer bow, a
mini white cat plushie, chrome charms, hanging chains, long dovetail ribbon tails and a
snap-clip base. The two clips are coordinated but deliberately asymmetric.

![Product sheet](../RENDERS/Product_Sheet.png)

Every file in this folder comes from `SOURCE/create_nyanko_hair_clips.py`. The meshes,
textures, renders and Blender scene are real output of that script, and its last step
re-reads them to validate them (see `Validation_Report.md`).

---

## Folder contents

| Path | What it is |
|---|---|
| `BLENDER/Nyanko_Hair_Clips.blend` | Organised scene: both clips (separate objects and materials), the 4 colour variants, an R15 head/hair fitting proxy, studio lights and camera, and the export-ready meshes |
| `EXPORT/Left_Hair_Clip.fbx` | Left clip: one mesh, one material, textures embedded. Ready for the Studio 3D Importer |
| `EXPORT/Right_Hair_Clip.fbx` | Right clip, same format |
| `EXPORT/Nyanko_Attachment_Data.json` | Measured sizes, triangle counts and Roblox attachment offsets for both clips |
| `TEXTURES/BaseColor.png` | 1024×1024 colour atlas, Classic Black, shared by both clips |
| `TEXTURES/BaseColor_WhiteDream.png`, `_PinkSugar.png`, `_PurpleNight.png` | Colour atlases for the other three variants (same UV layout) |
| `TEXTURES/Normal.png` | Tangent-space normal map (satin grain and stitched edge stripe) |
| `TEXTURES/Metalness.png`, `TEXTURES/Roughness.png` | Optional SurfaceAppearance maps (chrome parts metallic) |
| `TEXTURES/Source/Fabric_Print_Tile.png` | Tileable print mask (tiny crosses, sparkles, dots) used by the ribbon materials |
| `RENDERS/Front.png`, `Side.png`, `Back.png` | Product shots of the pair (Cycles) |
| `RENDERS/Avatar_Preview.png` | Both clips worn on an R15-style blocky avatar with long hime-cut hair |
| `RENDERS/Color_Variants.png` | The four colour variants side by side |
| `RENDERS/Product_Sheet.png` | Presentation sheet composed from the renders above |
| `SOURCE/create_nyanko_hair_clips.py` | The generator (geometry, materials, UVs, bake, export, renders, validation) |
| `SOURCE/roblox_accessory_setup.luau` | Studio Command Bar helper that turns the imported meshes into Accessories (generated with the measured offsets) |
| `DOCUMENTATION/Attachment_Guide.md` | How to import, attach and verify the clips in Roblox Studio |
| `DOCUMENTATION/Validation_Report.md` | Automatic checks run against the written files |

---

## Design

| Element | Left clip | Right clip |
|---|---|---|
| Bow | Two-layer bow: large primary loops angled up, smaller contrast loops angled down | Same bow, mirrored, with slightly different loop angles and sizes |
| Cat plushie | Rounded head, pointed ears with pink insides, glossy oval eyes with highlights, X-shaped mouth, pink blush, tiny body, paws and feet | Same cat (separate object) |
| Star | Large chunky chrome star outline (open centre) on the upper loop | Small faceted puffy star on the upper loop |
| Chain | U-shaped swag chain hanging under the cat | Two vertical drop chains of different lengths |
| Pendants | Chrome Latin cross hanging from the lowest link of the swag | Puffy chrome heart and a small cross |
| Tails | Primary-colour tail + contrast tail, twisted, dovetail ends | Colours swapped (contrast tail outside) |
| Base | Snap-clip base (two blades and a hinge) behind the knot | Same |

### Colour variants

| Variant | Big loops / tail | Small loops / tail | Metal |
|---|---|---|---|
| Classic Black | black with charcoal-lilac print | white with grey print | silver chrome |
| White Dream | white with soft grey print | grey | silver chrome |
| Pink Sugar | pastel pink with pale print | blush white-pink | silver chrome |
| Purple Night | lavender | dark purple | silver chrome |

The cat stays white in every variant. The variants differ only in texture: the mesh and
UV layout are identical, so in Roblox you upload each clip's mesh once and swap only the
colour map.

### Technical summary

| | Left_Hair_Clip | Right_Hair_Clip |
|---|---|---|
| Triangles (Roblox limit 4,000) | 3,536 | 3,476 |
| Size in studs (X × Y × Z) | 0.49 × 0.68 × 0.46 | 0.52 × 0.66 × 0.45 |
| Meshes / materials | 1 / 1 | 1 / 1 |
| Watertight, no n-gons | yes | yes |
| UV | one shared, non-overlapping 1024² atlas for both clips | |
| Attachment | `HatAttachment` (or `HairAttachment`) | |

---

## How the generator works

The script never imports a ready-made model. All geometry comes from bmesh code:

1. **Ribbon loops.** Each loop is a flattened fabric tube pinched at the knot, with a
   teardrop silhouette and rounded tip. It is puffed outward and carries gathered folds
   that fade from the pinch to the tip. It has real thickness (outer surface, inner
   surface and selvedge rims), so it is watertight.
2. **Tails** are Bezier-swept ribbon strips with twist, cupping, a widening taper and a
   V-cut (dovetail) end.
3. **Knot, base, cat, charms and chains** are built from low-poly closed shells:
   ellipsoids, cones, a star outline with a raised ridge, a domed heart, a quads-only
   chamfered cross, and interlocking chain links laid along curves and alternated 90°.
4. **Materials.** Each part has its own material. Fabric uses arc-length UVs, so the
   cross/sparkle print and the satin edge stripe follow the ribbon without stretching.
   The cat is a plush sheen material, and the metal is chrome. Each variant has its own
   ribbon materials.
5. **Placement.** The clips are fitted tangent to a convex "typical hair" envelope (a
   rounded box around the R15 head; see the Attachment Guide). Every part lies in front
   of the tangent plane, so no part sinks into the hair.
6. **Export.** Each clip is duplicated, joined into one mesh and packed into a shared UV
   atlas. The script bakes it in Cycles to BaseColor (with soft ambient occlusion),
   Normal, Metalness and Roughness, assigns one material, and exports FBX with Roblox's
   documented Blender settings: *Apply Scalings = FBX Unit Scale, Forward = Z, Up = Y*,
   textures embedded.
7. **Renders.** Cycles product shots and an avatar preview, plus a presentation sheet.
8. **Validation.** The script re-imports each FBX into an empty scene, decodes every PNG
   and re-opens the .blend, then writes the results to `Validation_Report.md`.

### Run it yourself

With Blender (4.2 or newer; tested with 5.3.1):

```bash
blender --background --python NYANKO_HAIR_CLIPS/SOURCE/create_nyanko_hair_clips.py
```

Or with the `bpy` module from PyPI, with no Blender install:

```bash
python -m venv venv && . venv/bin/activate
pip install bpy==5.3.1 pillow
python NYANKO_HAIR_CLIPS/SOURCE/create_nyanko_hair_clips.py
```

Options (add them after `--` when running through `blender`):

| Option | Effect |
|---|---|
| `--out DIR` | Write everything to another folder (the script copies itself into `DIR/SOURCE`) |
| `--preview` | Build the scene and write quick `preview_*.png` renders only (no bake or export) |
| `--quick` | Low render samples and smaller renders, for iteration |
| `--no-renders` | Skip the product renders |
| `--tex-size N` | Atlas resolution (default 1024; Marketplace allows up to 2048) |

A full run takes about 10 to 15 minutes on 4 CPU cores, almost all of it rendering.
Pillow is optional. Without it, PNGs are written through Blender's image API, and only
the variant labels and the product sheet are skipped.

### Editing the design

The design constants are at the top of the script: `K` (overall scale), `PLACEMENT`
(where each clip sits on the head), `VARIANTS` (colour sets) and the hair envelope. The
per-clip layout is in `clip_layout()`. In the .blend:

- `NYANKO_HAIR_CLIPS > LEFT_CLIP / RIGHT_CLIP > {Left,Right}_{Base,Ribbon,Cat,Chain,Charms}`
  hold the editable parts. Every part is parented to `Left_Clip_Root` / `Right_Clip_Root`,
  an empty at the point where the clip touches the hair. Move or rotate the root to
  reposition a whole clip.
- `NYANKO_VARIANT_SHOWCASE` holds the four variants as linked duplicates. They share mesh
  data and override materials at object level, so a mesh edit updates every variant.
- `NYANKO_EXPORT` (hidden) holds the joined, baked, single-material meshes that were
  exported to FBX.
- `NYANKO_AVATAR_PROXY` holds the R15 head and body, the hair proxy and the
  `HatAttachment`, `HairAttachment` and `FaceFrontAttachment` markers.

---

## Notes and limits

- **Not tested in Roblox Studio.** Placement was checked in Blender against an R15-style
  head (1.2 studs, `HatAttachment` at (0, 0.6, 0)) and a hair envelope. Studio was not
  available in the build environment, so do the Studio check in
  `Attachment_Guide.md` before publishing.
- **Body scale.** The clips are sized for the Classic (R15 blocky) body scale and fit
  its Hat and Hair size limits. The left clip's span around the attachment is 1.874
  studs wide, 0.004 over the Rthro Normal Hat limit of 1.87. If you publish for Normal
  scale, let the Accessory Fitting Tool rescale it or move it in slightly.
- **Marketplace.** Rules change, so run Studio's UGC validation when you upload: Plastic
  material, Transparency 0 and no extra objects inside the Accessory.
