# SC — SPACE CLUB · Y2K Underground Archive
## Oversized cropped hooded track jacket: Blender pipeline for Roblox Layered Clothing

![Presentation board](build/SC_Y2K_Presentation_Board.jpg)

A garment built entirely from scripts: geometry, pattern UVs, texture atlas,
artwork, PBR maps, AO bake, R15 rig, cages, FBX and renders are all generated
by Python in Blender (`bpy`). Running it again reproduces every file below.
Each design decision is a named parameter in `scripts/sc_geometry.py`, so you
can change the silhouette and rebuild.

The branding is original: an SC monogram, a thorned-halo crest, SPACE CLUB
typography and a ringed-planet label. The reference brands guided the mood
only. None of their logos, stripes layout or signature graphics are copied.

---

## Deliverables

| | Deliverable | File(s) |
|---|---|---|
| A | Blender project | `build/blender/SC_Y2K_Underground_Jacket.blend` (textures linked by relative path) |
| B | Organized mesh components | collection `SC_Jacket_HERO`: `01_Main_Body`, `02_Left_Sleeve`, `03_Right_Sleeve`, `04_Hood_Outer`, `05_Hood_Inner`, `06_Left_Cuff`, `07_Right_Cuff`, `08_Front_Zipper`, `09_Zipper_Hardware`, `10_Chest_Patches`, `11_Sleeve_Stripes`, `12_Back_Graphic`; also exported as `build/fbx/SC_Jacket_Hero_Components.fbx` |
| C | UV layout | `build/uv/uv_layout_preview.png`, `build/uv/uv_layout.json` |
| D | Base Color | `build/textures/<colourway>/basecolor.png` (2048²) |
| E | Normal map (OpenGL) | `build/textures/<colourway>/normal.png` |
| F | Roughness | `build/textures/<colourway>/roughness.png` (+ `metalness.png`) |
| G | Ambient Occlusion | `build/textures/<colourway>/ao.png` (Cycles bake × cavity) and `build/textures/ao_baked_2048.png` (raw bake) |
| H | Front / back graphics | painted into the atlas; the back print is also a separate 4K RGBA decal: `build/textures/<colourway>/back_print_4k.png` |
| I | Roblox preparation | collection `SC_Jacket_ROBLOX`: `SC_Jacket` (3,968 tris, 1 material), `SC_R15_Rig`, `SC_Jacket_InnerCage`, `SC_Jacket_OuterCage`; Roblox maps in `build/textures/<colourway>/roblox_1024/`; see [docs/ROBLOX_LAYERED_CLOTHING.md](docs/ROBLOX_LAYERED_CLOTHING.md) |
| J | FBX | `build/fbx/SC_Jacket_Roblox_LayeredClothing.fbx` (rig + mesh + placeholder cages); the upload FBX with Roblox's official cages is made by `scripts/fit_official_cages.py` (not committed: it contains Roblox template data) |
| K | Renders | `build/renders/A_WashedBlack/` (front, back, side, ¾, hood, sleeve stripes, SC logo, chest, Roblox fitting front/back) and front/back/¾ for `B_DarkMaroon` and `C_DirtyWhite`; board: `build/SC_Y2K_Presentation_Board.jpg` |
| — | Validation | `build/validation_report.json` |

Colourways: **A Washed Black** `#171719 / #29282B / #D5D2CF`, dark silver ·
**B Dark Maroon** `#4A1726 / #29141D / #B8AEB1`, antique silver ·
**C Dirty White** `#D1CEC5 / #77736F / #252326`, dark silver. The hood is
black in all three, as the brief requires.

## Rebuild

```bash
pip install bpy pillow            # or use Blender 4.2+ and `pip install pillow` into its Python
python scripts/run_pipeline.py --out build                       # ~26 min on 4 CPU cores
python scripts/sc_board.py build                                  # presentation board
# options: --res 4096 (4K masters)  --samples 128  --render-res 2000  --skip-renders
# inside Blender:  blender -b -P scripts/run_pipeline.py -- --out build
```

| Script | Role |
|---|---|
| `sc_geometry.py` | Parametric garment (pure numpy): body, sleeves, cuffs, hood, zipper, hardware, patches, stripes, template mannequin, collisions, pattern UVs. Two LODs: `hero` (154k tris) and `game` (3,968 tris) |
| `sc_layout.py` | Packs the pattern pieces into one 0–1 atlas at a uniform texel density |
| `sc_graphics.py` | Original SC artwork (emblem, monogram, labels, typography) |
| `sc_textures.py` | Texture painter: washed twill, topstitching, cracked screen print, stripes, ribs, zipper teeth, labels → Base/Normal/Roughness/Metal |
| `sc_blender.py` | Meshes, modifiers (Solidify, Subsurf, Bevel, Weighted Normal), materials, studio, cameras |
| `sc_roblox.py` | Join, AO bake, R15 rig + skinning, cages, FBX export |
| `fit_official_cages.py` | Puts the jacket on Roblox's official template (bring your own copy), adopts its inner cage, fits its outer cage, exports the upload FBX |
| `studio_wear_on_avatar.luau` | Roblox Studio Command Bar: makes a Jacket accessory from the imported FBX and puts it on your own avatar |
| `run_pipeline.py` | Runs every phase in order |
| `sc_board.py` | Presentation board |

---

## Phase report

Each phase lists what was done, the problems found, how it was validated,
and the next step.

### Phase 1 · Design concept & proportions
* **Done:** Proportions built on Roblox's official layered-clothing
  mannequin (`Combined-Template`): its R15 joint positions and torso profile
  were measured and stored in `sc_geometry.py` (`TEMPLATE_BONES`,
  `TORSO_KEYS`). The garment is modelled in a design space
  (template / 0.70, lifted 1.86) and converted back to template space (studs,
  origin at the hips) on output. Cropped hem above the waist, boxy body with
  ~0.12–0.2 ease, dropped shoulder, relaxed sleeves (the first Roblox
  upload had up to 0.35 ease and read as puffed up, so it was slimmed).
* **Worn state:** hood **down** (a pouch on the upper back, sewn into the
  neckline) and front zip **open**.
* **Problem:** a first pass with 0.585-stud sleeves read as a puffer
  balloon, so it was slimmed by 14%.
* **Validated:** clay renders front, back, side and ¾ on the avatar.

### Phase 2 · Blockout
* **Done:** Every piece is a parametric surface, never a sculpt. Body:
  superellipse rings (boxy, n = 2.7) on a Catmull-Rom profile, with a hem
  folded inside as a facing. Sleeves: rings swept along a Bézier axis from
  the dropped shoulder to the wrist. Hood (worn down): rows are arcs from one
  opening edge through the centre seam to the other; the first row is the
  jacket's open neckline itself, so the hood's front ends meet the zip edges.
  From the neck it stands as a collar, folds over backwards, lies down the
  back and turns back up as the visible outer layer. Cuffs: a folded rib
  profile. Front: the body is split at centre front into two panels that
  hang apart (wider at the hem), with facings turned in behind the edges.
* **Problems:** sleeves intersected the torso sides, and the hood intersected
  the head.
* **Fix:** simple cloth-like collision passes push each sleeve outside the
  body shell and the arm capsule, and the hood outside the jacket, neck and
  head. Where the collar fold runs into the hood's opening edge the sheet
  crumpled; it is relaxed there and the lining is offset along smoothed
  normals (thinner in tight folds), with shell and lining split into
  triangles along the same diagonals.
* **Validated:** no avatar penetration in the side and ¾ clay renders.

### Phase 3 · Detailed modelling
* **Done:** Drawcord gathers at the hem. Irregular diagonal compression
  folds at the elbow and above the cuff. Heavy hood folds. 52-rib cuffs
  (geometry on the hero mesh). Zipper tape with about 230 alternating metal
  teeth, a slider and a pull. Metal grommets, a hem drawcord with stoppers
  and teardrop clips, and hood drawcords with aglets that leave metal eyelets
  on the hood's front ends and drape over the chest (a small chain
  simulation against the hood and body). Raised labels:
  chest club patch, technical label and sleeve straps. Taped stripes 0.058
  wide with 0.042 gaps, at constant physical width.
* **Modifiers:** Solidify for fabric thickness (0.6–1.4 cm scale), Subsurf on
  hardware only (selective), Bevel on labels, Weighted Normal everywhere.
* **Problem:** *Even Thickness* Solidify produced spikes at the 180° hem,
  cuff and hood rim folds. It was turned off; quality normals are kept.
* **Validated:** hero mesh is ~154k tris. Close-up renders of hood,
  zipper and sleeve.

### Phase 4 · UV unwrapping
* **Done:** UVs are computed as **flattened pattern pieces**, not
  projections: u is the arc length around a piece from its centre line, v is
  the arc length along it. That makes them near-isometric, so text and
  stripes don't distort. Seams sit where a tailor would put them: side
  seams for front and back, the underarm for sleeves, the face opening for
  the hood. Separate islands for front, back, left sleeve, right sleeve,
  hood outer, hood lining, both cuffs, zipper and three label pieces, plus
  solid swatches for metal, cord and edges. Each sleeve island is centred on
  its stripes, so the stripes are straight lines in UV.
* **Problem:** the first pack overflowed u > 1, fixed in the shelf packer.
* **Validated:** all UVs within 0–1 (`validation_report.json`), and mirrored
  islands are detected and flipped so prints never read backwards.

### Phase 5 · Materials & textures
* **Done:** Procedural washed twill weave, low-frequency wash blotches, sun
  fade, dirt, edge abrasion along every piece, scratches, dashed
  topstitching, a twin-needle hem channel, 1×1 rib, a jersey lining, and
  metal teeth. Output maps: Base Color, Normal (from a height field,
  OpenGL), Roughness (fabric 0.84 ± 0.08, prints 0.6, metal 0.3) and
  Metalness. AO is baked in Cycles (96 samples) and multiplied by cavity.
  Material: Principled with low sheen and reduced specular, so the fabric
  stays matte rather than plastic.
* **Problem:** the first renders looked mid-gray and the maroon looked pink.
  Lighting and sheen were too strong; both were retuned.
* **Validated:** the colourway renders match the brief's hex values.

### Phase 6 · Graphic placement
* **Front:** printed SC monogram plus "SPACE CLUB" on the wearer's left
  chest, with the raised SPACE CLUB woven label below. A technical label on
  the right chest (SC — SPACE CLUB / Y2K UNDERGROUND ARCHIVE / UGD-026 /
  barcode / planet). Four-point stars and small archive serials at the hem.
* **Back:** "SC — SPACE CLUB" header, then the oversized thorned-halo SC
  emblem, then SPACE CLUB / UNDERGROUND DIVISION / EST. 2026. Vertical
  serials up the sides and scattered stars. A cracked screen-print finish
  (hard on the emblem, softer on small type so it stays legible).
* **Sleeves:** three stripes from shoulder seam to cuff, an SC strap patch
  over the stripes, and printed serials "SC/UGD-026 N°0001 — SPACE CLUB" on
  the front of the forearm.
* **Validated:** close-up renders of the logo and chest, and all text
  spelling checked in the renders.

### Phase 7 · Roblox cage preparation
* **Done:** Low-poly `SC_Jacket` (one mesh, one material, 3,968 tris). An
  R15-named rig. Skinning is per part: body, hood and zipper follow
  UpperTorso only; sleeves and cuffs blend shoulder→elbow→wrist.
  Giving the body's side panels arm weights made the jacket tear open in
  emotes, and the cut-out armhole showed the avatar, so the body wall is now
  closed under the sleeve. Max 3
  influences per vertex and 0 unweighted vertices. Placeholder inner and
  outer cages with identical topology, for fitting checks in Blender.
  `scripts/fit_official_cages.py` replaces them with Roblox's official
  template cages (inner unchanged, outer inflated region by region away from
  the bones to enclose the jacket).
* **Problem:** Roblox docs couldn't be reached from the build machine, so the
  platform limits stay **UNVERIFIED**. The template is Roblox's file and is
  not committed here.
* **Official template run (Blender 5.1, `Combined-Template.blend`):** inner
  cage identical to the template. The outer cage encloses 2,174 of 2,201
  jacket vertices; the 27 left are in the armpit crease, at most 0.16 stud
  out. Largest push 0.48 stud (arms 0.30, after the slimmer fit); legs
  untouched. Details:
  [docs/ROBLOX_LAYERED_CLOTHING.md](docs/ROBLOX_LAYERED_CLOTHING.md).

### Phase 8 · Export & validation
* FBX re-imported in a clean Blender session: armature, mesh (3,968 tris,
  1 material, UVs, vertex groups), and both cages present and parented to
  the rig. Roblox maps exported at 1024². Report:
  `build/validation_report.json`.

### Phase 9 · Final presentation
* Cycles renders on a dark studio cyclorama (key, fill, two rims, top), AgX
  view transform, ghost-mannequin product shots, plus a fitting preview of
  the **low-poly Roblox mesh** on the template-proportion mannequin. The board follows the
  tech-pack layout of the reference sheet.

## Still open

1. Import the official-cage FBX (`build/roblox_official*/`, made locally by
   `scripts/fit_official_cages.py`) into Studio. If validation flags the armpit
   crease, smooth that area of the outer cage by hand.
2. Confirm the **UNVERIFIED** platform limits (tris, texture size, bounding
   box) against the Creator Hub. FBX scale is checked: it imports 1:1 in studs.
3. Test in the Studio **Accessory Fitting Tool** on several bodies (the open
   front needs a shirt layer underneath).
