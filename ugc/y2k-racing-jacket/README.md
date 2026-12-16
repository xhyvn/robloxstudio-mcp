# Y2K Racing Cropped Jacket — Roblox 3D Layered Clothing

A cropped motorsport track jacket in burgundy, jet black and off-white: stand
collar, full-length silver zip, balloon sleeves, ribbed cuffs with snap straps,
and embroidered racing graphics. Built entirely with the Blender Python API
(`bpy`), from parametric pattern pieces to the Roblox upload FBX.

All graphics and wording are original and fictional ("FULL THROTTLE",
"RACING DEPT.", the "02" crest). No brand logo or trademark from the
reference image or elsewhere is used.

![preview](build/Racing_Jacket_Preview.png)

## Deliverables (`build/`)

| File | What it is |
|---|---|
| `Racing_Jacket.blend` | Complete editable project: hero mesh (renders), low-poly Roblox mesh, R15 rig, placeholder cages, studio and cameras. Textures are referenced from `build/textures/` |
| `Racing_Jacket.fbx` | Low-poly Roblox mesh + R15 rig + placeholder cages, textures embedded, exported at 1 Blender unit = 1 stud for Studio |
| `Racing_Jacket_BaseColor.png` | 2048², sRGB, AO multiplied in |
| `Racing_Jacket_Normal.png` | 2048², tangent space, OpenGL (+Y) |
| `Racing_Jacket_Roughness.png` | 2048², linear |
| `Racing_Jacket_Metalness.png` | 2048², linear (extra: zip, snaps and toggles are metal) |
| `Racing_Jacket_UV.png` | UV layout over the colour map |
| `Racing_Jacket_Preview.png` | All renders on one sheet |
| `Roblox_Import_Guide.txt` | Step by step: official cages, Studio import, Accessory Fitting Tool, validation |
| `renders/Burgundy/` | Front, back, left, right, 45°, embroidery, zip and collar, sleeve, checkered patch and varsity letter close-ups, R15 avatar front and back |
| `textures/Burgundy/roblox_1024/` | The four maps at 1024² for the Studio import |
| `validation_report.json` | Triangles, weights, UV bounds, cage topology, size |

The upload FBX with Roblox's **official** cages is made locally by
`scripts/fit_official_cages.py` from Roblox's own template, so it is not
committed (it contains Roblox template data). See the import guide.

## Men's version (`build_men/`)

A regular-length cut of the same jacket: same colours, graphics and Roblox fixes.

![men's preview](build_men/Racing_Jacket_Men_Preview.png)

* **Body:**
  * hip-length hem (on the hips, above the leg joints), not cropped
  * straight, slightly boxy body: about 0.2 ease at the sides, about 0.1 front and back at the hem
* **Sleeves:** straight with a gentle taper to the cuff, not balloon.
* **Prints:** chest prints keep their heights; the extra length is plain burgundy above the waistband.
* **Hip skinning:** below the waist joint, the body follows the hips (`LowerTorso`) up to 60 %, so the hem moves with them in dances.
* **Size:** 3,324 triangles (Roblox limit 4,000); 2.91 × 1.84 × 0.86 studs.
* **Emote-pose QC:** 0–0.8 % of the upper arm shows in the 8 poses; no torso shows.
* **Checked in Roblox Studio:**
  * tested on an R15 male avatar (HeightScale 1.05) over a long oversized layered T-shirt and shorts
  * worn as a layered accessory (WrapLayer Order 7, waist offset (0, −0.6136, 0.0183))
  * idle front and back, plus cheer, point, dance and wave emotes
  * the jacket covers the T-shirt
  * no body shows at the shoulders or upper arms
  * the hem follows the hips in the dance
  * at rest the hem flares slightly over the T-shirt

Files are named `Racing_Jacket_Men*` (`.blend`, `.fbx`, `_BaseColor`, `_Normal`, `_Roughness`, `_Metalness`, `_UV`, `_Preview`). The renders add a hem / waistband close-up. Build it with:

```
python scripts/run_pipeline.py --variant men --out build_men
```

The import, cage fit and Accessory Fitting Tool steps are the same as in the guide (`fit_official_cages.py --jacket build_men/Racing_Jacket_Men.blend --out build_men/roblox_official --textures build_men/textures`). For `studio_wear_on_avatar.luau`, use the men's `WAIST_OFFSET` written there.

## Men's open-zip version (`build_men_open/`)

The men's jacket worn unzipped, the fronts hanging open over the T-shirt or hoodie worn underneath.

![men's open preview](build_men_open/Racing_Jacket_Men_Open_Preview.png)

* **Front opening:** the fronts sit 0.30 apart at the hem, widening to 0.36 at the chest. The unzipped stand collar splays to 0.56 at the top (design units).
* **Inside:** the inside now shows, so the front-edge facings are black, continuing the collar and yoke. The stand collar gets a black inner wall and a top rim.
* **Zip:** the separating zip is open. A tape with teeth runs along each edge; the slider waits at the bottom of the right tape, its pull hanging past the hem.
* **Prints:** the chest script line moves 0.06 further from the edge. All other graphics keep their places.
* **Size:** 3,540 triangles (limit 4,000); 2.91 × 1.84 × 0.88 studs. Max 2 bone influences; UV 0–1.
* **Official-cage fit:** cage topology matches the template; 28 vertices remain outside the cage, worst 0.19.
* **Emote-pose QC:** 0–0.8 % of the upper arm shows in the 8 poses. The torso shows only through the front opening, by design. Whatever the avatar wears underneath fills it.
* **Checked in Roblox Studio:**
  * avatar and accessory setup as for the men's version
  * the black oversized T-shirt shows through the opening
  * idle front and back, plus cheer, point, dance and wave: no body shows at the shoulders or upper arms
  * the first frame right after equipping can show the T-shirt over the jacket until Studio recomputes the layering; it settles at once

Files are named `Racing_Jacket_Men_Open*`. Build it with `python scripts/run_pipeline.py --variant men_open --out build_men_open`. The cage fit and AFT steps match the men's version; the waist offset is the same.

## Build

```
pip install bpy pillow numpy        # or run inside Blender 4.2+ / 5.x
python scripts/run_pipeline.py --out build
# Blender: blender -b -P scripts/run_pipeline.py -- --out build
```

About 16 minutes on 4 CPU cores (most of it Cycles renders). `--skip-renders`
builds everything else in about 2 minutes.

| Script | Role |
|---|---|
| `rj_geometry.py` | Parametric garment (numpy only): body with stand collar, sleeves, cuffs with straps, zip, hardware, checkered patch, pattern UVs; `hero` and `game` LODs |
| `rj_layout.py` | UV atlas: uniform texel density, no overlapping islands |
| `rj_graphics.py` | Original artwork: star, crest, checkered flag, varsity letter, chevrons, typography |
| `rj_textures.py` | Texture painter: colour blocking, twill / nylon / rib, topstitching, embroidery height, zip teeth |
| `rj_blender.py` | Meshes, modifiers (Solidify, Bevel, Subsurf, Weighted Normal), materials, studio |
| `rj_roblox.py` | Join, AO bake, R15 rig and skinning, placeholder cages, Studio-scale FBX export |
| `run_pipeline.py` | Runs everything and writes the deliverables |
| `fit_official_cages.py` | Puts the jacket on Roblox's official template and fits its outer cage |
| `studio_wear_on_avatar.luau` | Studio Command Bar: wears the imported jacket on your own avatar |
| `qc_pose_coverage.py` | Emote-pose QC: poses the arms and measures how much of the avatar shows through the jacket |

## Design

* **Colour placement:**
  * collar, raglan shoulder yoke and the outer sleeve panels: jet black #151519
  * upper chest: off-white #E9E7E2
  * lower chest, waistband and sleeve undersides: burgundy #791F32
  * star and crest: racing red #B9283D
  * zip and snaps: silver #B7B7B7
  * the cuffs are black rib with a burgundy band
  * a black piping separates the off-white and burgundy; a black line tops the waistband
* **Graphics follow the reference image's layout:**
  * star across the colour line on the wearer's right chest (on the image's left), crest on the wearer's left chest
  * script line "built for the fast lane"
  * off-white racing stripe across the body
  * checkered patch (raised geometry) and varsity "A" on the lower front
  * sleeves: "★ FULL THROTTLE ★ RACING DEPT. ★" with chevron arrows and piping
  * back: star, "FULL THROTTLE" and "RACING DEPT. — EST. 2002 — No. 02"

  The brief says "left chest: star". The reference image puts it on the wearer's right, and the image was followed.
* **Fit:**
  * slightly oversized cropped body, ending above the waist
  * balloon sleeves: radius peaks at 0.345 design units (about 0.24 stud) on the forearm, gathered into the cuff
  * these are moderate on purpose: the previous jacket read as puffed up on Roblox avatars

## Roblox fixes carried over from the previous jacket (tested in Studio)

* **Per-part skinning:** body, collar, zip and chest patch follow `UpperTorso` only; sleeves and cuffs follow the arm bones over their whole length. The previous jacket's side panels had arm weights and tore open in emotes.
* **Sleeves set on the shoulder joint:** each sleeve starts 0.12 behind the avatar's shoulder joint, follows the upper arm, and turns with the arm about the same pivot. Its root stays inside the jacket body in every pose, and the arm stays inside the sleeve.
  * Found in Studio on the first version: the sleeve was set about 0.4 below the joint, and in emotes its root swung out of the body.
  * That left a visible break at the shoulder and showed the back of the upper arm.
  * The black shoulder yoke now runs into an all-black sleeve cap, so the shoulder seam reads as one black panel, as in the reference.
* **Closed body wall under the sleeves:** a raised arm shows jacket fabric, not the avatar.
* **FBX scale:** exported with scene unit scale 0.01, so the jacket imports at its real size in studs. Without it, it came in 100× too big.
* **Embedded textures:** Studio builds the SurfaceAppearance itself. Without them the import came in white.
* **HSR data:** generate the upload accessory with the Accessory Fitting Tool from a fresh import. An old accessory given a new mesh fails the HSR check.

## Quality control

Checked on the committed build (`build/validation_report.json`, renders):

| Check | Result |
|---|---|
| Game mesh | 3,240 triangles, 1,816 vertices (body 1,284, sleeves 640 each, cuffs 192 each, zip 120, hardware 156, patch 16) |
| Hero mesh (renders only) | 114,588 triangles |
| Skinning | max 2 bone influences, 0 unweighted vertices |
| UVs | all inside 0–1; the bounding rectangles of the 15 islands and swatches do not overlap; uniform texel density (see `Racing_Jacket_UV.png`) |
| Symmetry | game mesh mirrored left/right: mean deviation 0.0007 stud; the only vertices off by more than 0.01 stud are the 18 of the checkered patch, which is on one side by design |
| Cages | placeholder inner/outer cages share the jacket rig; official cages: see the guide |
| Size | 2.91 × 1.80 × 0.85 studs (W × H × D) on the R15 template |
| Textures | 2048² masters; 1024² Roblox set |
| Emote poses (`scripts/qc_pose_coverage.py`, `build/qc_pose_coverage.json`, `renders/Burgundy/10_qc_emote_poses.jpg`) | template mannequin posed per rigid R15 part in 8 arm poses (up, forward, forward-up, back, T, down, across the chest, 45° up) <br> share of the upper arm, covered at rest, that shows: 0–0.8 % (first version: 1.4–15 %) <br> shoulder gap at rest: none (first version: avatar shoulder visible between body and sleeve) <br> only the waist below the cropped hem shows when the arms rise |
| Waist attachment | `studio_wear_on_avatar.luau` offset (0, −0.6347, 0.0194) from the bone head and mesh centre |

**Checked in Roblox Studio (0.750):**
* Upload limits, from `AvatarCreationService:GetValidationRules()`:
  * 4,000 accessory triangles (this mesh: 3,240)
  * 1024 textures (the upload FBX embeds the 1024 set)
  * 1 stud cage distance (largest push: 0.43)
  * mesh size 0.05–4 studs
* Version 2 worn on a layered-clothing avatar in the cheer, point, dance and wave emotes: sleeves stay on the shoulders, and no arm or back shows.

**UNVERIFIED:**
* The Accessory Fitting Tool result on other body types.
* The final upload validation and emotes on the published item.

## Limitations

* **Placeholder cages:** the cages in `Racing_Jacket.fbx` are generated placeholders. The upload needs Roblox's official cages: run `fit_official_cages.py` on your machine with Roblox's template (steps in the guide).
* **Embroidery and rib are texture detail:** in the game mesh they come from the normal map; only the checkered patch is raised geometry. The hero mesh has real thickness and bevels for renders.
* **Close-up renders use the hero mesh:** the game mesh is lower poly, and its silhouette is slightly faceted up close.
* **Burgundy reads lighter in the studio renders** than #791F32 on screen, because of the light. The texture uses the exact hex values.
