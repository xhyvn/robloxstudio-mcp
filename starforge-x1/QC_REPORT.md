# STARFORGE X1 — QC report

Build: `scripts/build_all.py` with default parameters, Blender 5.3.1 (bpy module), on
the body preset `my_avatar_measured`: the requester's current avatar, measured in
Roblox Studio. The numbers below come from `export/QC_DATA.json`,
`export/FIT_REPORT.json` and `export/FIT_REPORT_measured.json`, all written by the
build. Rebuilding regenerates them.

**Scope.**
- **Offline (Blender):** geometry, UV, texture, export and fit checks.
- **Roblox Studio, done once:** the left shoe was tried on the requester's current
  avatar, in edit mode (section 5).
- **Not done:** Studio's 3D Importer on the FBX files, Avatar Setup (cages and
  skinning), animation, and Roblox's upload validation.

The report does not claim compatibility with any body other than the one that was
actually tried.

## 1. Geometry

### Source components (editable LEFT shoe; RIGHT is its mirror)

| Component | Triangles |
|---|---:|
| Upper (canvas, overlay panels, padded collar, lining) | 1,020 |
| Sole (GRAVITY SOLE platform with windows) | 332 |
| Tongue (+ chrome star) | 156 |
| Eyelets (8) | 288 |
| Laces (+ tail and aglet) | 336 |
| DualLock_Straps (ankle + instep straps, tails) | 300 |
| DualLock_Buckles (2) | 216 |
| Starcore | 80 |
| Emblems (heel glyph, midsole badge) | 104 |
| OrbitChain (links + pendant; the link count follows the shoe size) | 464 |
| **Total** | **3,296** |

### Roblox export meshes

| Check | LeftShoe | RightShoe | _NoChain (L / R) | Rule |
|---|---|---|---|---|
| Triangles | 3,296 | 3,296 | 2,832 | ≤ 4,000 per layered accessory |
| Vertices / faces | 1,702 / 1,750 | same | 1,468 / 1,510 | — |
| Quads | 1,546 | 1,546 | 1,322 | quads preferred |
| N-gons (5+ sides) | 0 | 0 | 0 | none |
| Boundary / non-manifold edges | 0 / 0 | 0 / 0 | 0 / 0 | watertight |
| Zero-area faces | 0 | 0 | 0 | none |
| Loose vertices | 0 | 0 | 0 | — |
| Connected pieces | 51 | 51 | 38 | the 10-piece cap applies to bodies/heads, not accessories |
| Inside-out pieces (signed volume ≤ 0) | 0 | 0 | 0 | normals face outward |
| Self-intersecting face pairs within a piece | 0 | 0 | 0 | Roblox only compares faces of the same piece |
| Vertex colour layers | 0 | 0 | 0 | must be white/none |
| UV sets / inside 0–1 | 1 / yes | 1 / yes | 1 / yes | single set, 0–1 |
| Materials | 1 | 1 | 1 | — |
| Size W × H × L (studs) | 0.967 × 0.859 × 1.353 | same | 0.925 × 0.859 × 1.353 | — |

All pieces are closed solids. The upper and sole form a skin around the foot, and the
foot sits inside their volume. Hardware pieces overlap the upper on purpose (a buckle
sits on its strap); Roblox's same-piece intersection rule allows this.

### Symmetry and proportions

* The RIGHT shoe is an exact X-mirror of the LEFT: largest vertex deviation 0.0, and
  the UVs are identical. Both shoes keep the STARCORE, chain and lace tail on the
  outer side.
* The inner and outer sides differ on purpose. The medial eyelets sit one step higher
  than the lateral ones. The lace tail hangs on the lateral side. The STARCORE and
  chain are on the lateral side only.
* Against the measured body (foot 0.68 W × 0.84 L, lower leg 0.68 W × 0.70 D):
  * The upper is 1.25 studs long, with 0.30 toe room and 0.107 heel room. The heel
    needs that room because this avatar's calf sits behind its heel.
  * The upper is 0.79 wide.
  * The collar top is 0.76 studs above the foot base.
  * The toe box follows the height of the foot's front (0.28), so the profile is a
    sneaker rather than a boot.

## 2. UVs, materials, textures

* One UV map with 519 islands, all inside 0–1 (0.004–0.996). Margin is 4 px at 1024.
  There are no zero-area UV faces. Atlas coverage is 36 %.
* Texel density is even, then weighted down for flat-coloured or hidden surfaces:
  chrome 45 %, lining 40 %, outsole 80 %, hidden caps 3 % of their area share.
* Seams follow every material and panel boundary, the hard edges on the sole, straps
  and laces, and the heel centre line. See `export/STARFORGE_UV.png`.
* Baked maps at 1024 × 1024:
  * colour (RGB) per colorway;
  * roughness and metalness (8-bit grey) per colorway;
  * one shared tangent-space normal map;
  * AO, baked into the colour.
* Fitting map at 512 × 512 (8-bit grey), plus 512 px copies of every map.
* The colour maps include AO darkening and painted stitching along panel edges and
  strap tails (`materials.paint_details`).
* The four colorways were checked visually in `previews/colorways.png`.

## 3. Exports

| File | Size | Re-import check (Blender) |
|---|---:|---|
| `STARFORGE_LEFT.fbx` | 1.75 MB | 1 mesh, 3,296 triangles, 1 UV set, bounds error 0.0, 4 embedded maps |
| `STARFORGE_RIGHT.fbx` | 1.75 MB | same |
| `STARFORGE_LEFT_NOCHAIN.fbx` / `RIGHT_NOCHAIN` | 1.71 MB | 2,832 triangles, otherwise same |
| `STARFORGE_X1.blend` | 3.0 MB | opens; editable source + export meshes + body proxy |
| `studio/tryon/*` | 1.8 MB | Studio try-on payload: same mesh; colour 512, normal / metal / rough 256 |

FBX settings follow Roblox's Blender docs:
- FBX Unit Scale
- Forward Z / Up Y
- Path Copy + Embed Textures
- no leaf bones, no animation

The re-import ran in Blender with the same axis settings. **Studio's 3D Importer was
not run on the FBX files.** The Studio try-on in section 5 used the same mesh data,
sent through EditableMesh.

## 4. Fit tests (offline)

### a) The measured avatar (the body it was built for)

**Measurement.** In Roblox Studio, `fit/measured_avatar_left_leg.json` holds 25
horizontal sections × 24 raycasts of the avatar's `LeftFoot` + `LeftLowerLeg`:
- collision geometry set to `PreciseConvexDecomposition`;
- it agreed with the default collision within 0.01–0.02 studs.

**Check.** `scripts/measured_body.py` tests every measured point, plus points 60 % of
the way to each section's centre, against the closed shoe volume.

| Test | Points | Poke-through | Tight (< 0.008) | Min. clearance | 5th pct. | Collar-opening min. |
|---|---:|---:|---:|---:|---:|---:|
| Measured points | 720 | **0** | 0 | 0.019 | 0.048 | 0.020 |
| Smooth proxy of the same profile | 1,860 | **0** | 0 | 0.015 | 0.036 | 0.013 |

Collision geometry is a convex approximation of the rendered mesh, so the real skin
is at or inside these points. Section 5 is the visual check.

### b) Same design rebuilt for other bodies (what the fitting parameters can do)

| Body (all **estimated** proxies) | Shoe L × W | Triangles | Poke-through | Min. clearance | Collar-opening min. |
|---|---|---:|---:|---:|---:|
| Classic R15 (Blocky) | 1.70 × 1.18 | 3,368 | 0 | 0.002 (3 tight points) | 0.017 |
| Rthro Normal | 1.50 × 0.78 | 3,260 | 0 | 0.018 | 0.028 |
| Rthro Slender | 1.38 × 0.64 | 3,260 | 0 | 0.023 | 0.027 |
| R15 Woman | 1.62 × 0.89 | 3,296 | 0 | 0.016 | 0.015 |
| R15 Man | 1.79 × 1.14 | 3,332 | 0 | 0.016 | 0.014 |

### c) One published shoe on other bodies (rough cage-stretch estimate)

A published layered shoe reaches other bodies through Roblox's cage fitting. This
table gives the per-axis stretch from the measured avatar to each proxy:

| Body | Foot W / L / H | Ankle W / D | Unevenness (max / min) | Expectation |
|---|---|---|---:|---|
| R15 Woman | 1.06 / 1.13 / 1.07 | 1.06 / 1.04 | 1.09 | close |
| R15 Man | 1.39 / 1.25 / 1.07 | 1.39 / 1.37 | 1.12 | close |
| Classic R15 | 1.47 / 1.19 / 1.07 | 1.47 / 1.44 | 1.24 | close |
| Rthro Normal | 0.91 / 1.48 / 1.14 | 0.81 / 0.86 | 1.84 | heavy distortion likely |
| Rthro Slender | 0.73 / 1.36 / 1.00 | 0.62 / 0.66 | 2.22 | heavy distortion likely |

How to read this:
- The measured avatar has a short, round foot and a thick leg, so its proportions are
  close to the block-style bodies.
- Slim Rthro-like bodies would squeeze the shoe unevenly.
- These are estimates. Roblox's cage fitting was not run.

## 5. Tested in Roblox Studio (requester's current avatar)

**How it was done.** In Roblox Studio (edit mode), the scripts in `studio/tryon/`
drove Studio through its built-in MCP server:

1. **Avatar:** the current avatar of the Roblox account logged in to Studio, loaded
   with `Players:CreateHumanoidModelFromUserIdAsync` as a copy in the open place.
2. **Old shoe:** its only shoe, a layered `LeftShoe` accessory, was removed from the
   copy. The Roblox account itself was not changed.
3. **New shoe:** the STARFORGE LEFT shoe was built from the exported mesh with
   `EditableMesh` and a `SurfaceAppearance` made from `EditableImage` maps. Nothing
   was uploaded.
4. **Placement:** the shoe was welded to `LeftFoot` at the offset the generator
   computes.

| Check | Result |
|---|---|
| Mesh built in Studio | ✅ 3,296 triangles; part size 0.967 × 0.859 × 1.353 matches the export |
| Textures | ✅ SurfaceAppearance with colour / normal / metalness / roughness |
| Fit on the avatar (front, side, back and full-body views, static pose) | ✅ no visible poke-through; the leg enters the collar cleanly |
| Right shoe | — not placed: this is a one-leg body (`RightLowerLeg` / `RightFoot` have Transparency 1) and it only wore a LeftShoe |

**What this does not cover:**
- The shoe was attached **rigidly**, not as a layered accessory: there were no cages,
  no Avatar Setup and no deformation.
- It was not tested walking, running or in other poses.
- It was not tested on other avatars.
- Nothing was published.

### 5b. Layered setup and Marketplace validation (Studio)

The FBX files were imported with **File → Import 3D**: scale, orientation and all
four SurfaceAppearance maps arrived correct (0.967 × 0.859 × 1.353 studs).

**Attempt 1: shoe as built, mannequin scaled down.** The shoe fits the requester's
slim avatar; Roblox's default R15 body has a 1.01-stud-wide foot, wider than the
shoe. A copy of the default body was scaled to 0.56 so its foot fits (checked:
0 pokes, min clearance 0.028), then put through Auto Setup (Platform).

| Step | Result |
|---|---|
| Auto Setup, front inferred | ⚠ output turned 180°: shoes faced backwards and the left shoe sat on the right foot |
| Auto Setup, front fixed to −Z (`align_front_angle`) | ✅ left on left, right on right; WrapLayer with inner + outer cage on each shoe |
| `ValidateUGCAccessoryAsync`, LeftShoe / RightShoe | ❌ **failed** |

Validation failures (both shoes):
- 42 % / 43 % of the modified outer-cage UVs lie outside the shoe's own leg
  (limit 14 %): at 0.56 scale the two shoes overlap each other by about 0.4 studs.
- "Cage part placement violation" in the inner and outer cage (e.g. RightLowerArm
  vs RightHand): the cage of a scaled body does not match the template placement.
- `Handle.Massless` must be `false` (set by hand while wrapping; trivial).

**Attempt 2: shoe rebuilt for the standard mannequin.** `scripts/mannequin_fit.py`
fits the same design to the default R15 body measured in Studio
(`fit/mannequin_left_leg.json`) and `build_all.py` writes it to
`export/marketplace/`:

| | Value |
|---|---|
| Fit against the measured mannequin leg | ✅ 0 pokes, min clearance 0.019, opening 0.021 |
| Triangles per shoe | 3,368 (limit 4,000) |
| Mesh size | 1.354 × 1.186 × 1.861 studs |
| Medial side past the other foot (feet touch on this body) | 0.128 studs |
| Imported (File → Import 3D), Auto Setup with front fixed | ✅ left on left, right on right; inner + outer cages |
| `ValidateUGCAccessoryAsync` | ❌ **failed**: 32 % (left) / 38 % (right) of the modified outer-cage UVs are outside the shoe's own leg (limit 14 %) |

Why it still fails: the feet of the default R15 body touch, and each shoe's medial
side reaches 0.12 studs past the midline, so Auto Setup also pushes the other leg's
cage. Measured by comparing the inner and outer cages: the left shoe moved 374
cage vertices, 79 of them on the right leg and 71 at the midline. The inner-cage
placement errors and the `Massless` error from attempt 1 are gone.

Auto Setup in Platform mode **uploads** what it processes to the signed-in account
as private assets (meshes, cages, textures; a custom body too). This was confirmed
in the account inventory.

## 6. Roblox requirement checklist

| Requirement (Roblox creator docs) | Status |
|---|---|
| Layered accessory ≤ 4,000 triangles | ✅ verified offline (3,296) |
| Watertight, no n-gons, no zero-area faces, white/no vertex colours | ✅ verified offline |
| One UV set inside 0–1 | ✅ verified offline |
| Texture ≤ 1024 (general) / ≤ 2048 (Marketplace layered) | ✅ 1024 (512 copies included) |
| Separate left and right shoes, each its own accessory | ✅ separate meshes and files. Naming `LeftShoeAccessory` / `RightShoeAccessory` happens in Studio (guide §7) |
| FBX: FBX Unit Scale, Z forward / Y up, embed textures, no leaf bones | ✅ exported so, re-import checked in Blender |
| Skinned to the R15 rig, ≤ 4 influences per vertex | ⏳ generated by Avatar Setup in Studio, not verified |
| `_InnerCage` / `_OuterCage` per shoe, UVs matching the template | ⏳ generated by Avatar Setup, not verified; no hand-authored cages |
| Fits the target body | ✅ requester's avatar, static and rigid, in Studio (section 5); ⚠️ other bodies are proxies only |
| MeshPart Material = Plastic, Transparency 0 | ⏳ set in Studio (guide §4) |
| Passes Studio upload validation | ❌ not run |

## 7. Remaining limitations

1. **Which avatar?** The shoe is fitted to the avatar currently equipped on the
   Roblox account logged in to Studio: a one-leg anime body with a short, round foot.
   The screenshot sent earlier shows a different outfit: two slim legs, with sizes
   only estimated (preset `user_anime_est`, still available). To fit another avatar,
   measure it the same way (README, *Re-target to your avatar*).
2. **Collision-based measurement.** The measured points come from Roblox collision
   geometry, which can sit slightly outside the rendered skin. The shoe may be a
   little roomier than the visible leg.
3. **No cages or skinning were authored.** Avatar Setup must generate them. Its
   result, and how the shoe deforms as a layered accessory, has not been seen.
4. **Static fit only.** Walking bends the ankle. The collar and tongue may clip into
   the shin, or open a gap, mid-stride.
5. **Small details are small.** Eyelet and chain tubes are under 0.01 studs thick and
   can shimmer at a distance. The `_NOCHAIN` files are lighter.
6. **Shared normal map on a mirrored mesh.** This is correct only if Studio computes
   tangents with handedness. Check the right shoe's shading.
7. **Block bodies overlap at the centre line.** On Classic R15 the legs touch, so any
   shoe wider than the leg (rebuilt: 1.18 studs at 1.0 spacing) meets its partner.
8. **Atlas coverage 36 %.** There are many small hardware islands. Tighter packing
   would raise texel density.
9. **The try-on part is temporary.** Content built from EditableMesh is not saved
   with the place. For a permanent shoe, import the FBX (ROBLOX_IMPORT_GUIDE.md).
