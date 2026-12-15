# Roblox Layered Clothing — preparation status & steps

> **Verification note.** Roblox's Creator Hub documentation (create.roblox.com)
> was **not reachable** from the build environment, so no platform limit below
> was checked against the current official spec. Items marked **UNVERIFIED**
> are common working values. Treat them as assumptions and check them against
> the official *Layered clothing / Accessory specifications* pages before
> uploading.

## What the pipeline produces

| Item | Status | Where |
|---|---|---|
| Single low-poly garment mesh `SC_Jacket`, one material / one texture set | ✅ automated | `build/fbx/SC_Jacket_Roblox_LayeredClothing.fbx`, collection `SC_Jacket_ROBLOX` in the .blend |
| Garment design | hood worn **down** (lying on the upper back, sewn into the neckline), front zip worn **open** with facings, drawcords hanging from eyelets on the hood | `scripts/sc_geometry.py` |
| Triangle count | ✅ **3,968 tris** (budget assumed 4,000 — **UNVERIFIED**) | `build/validation_report.json` |
| UVs inside 0–1, no overlaps on graphic regions | ✅ validated | `build/uv/` |
| PBR maps for SurfaceAppearance: Color (with baked AO), Normal (OpenGL +Y), Roughness, Metalness | ✅ 1024² per colourway (size limit **UNVERIFIED**) | `build/textures/<colourway>/roblox_1024/` |
| Ambient Occlusion | ✅ baked in Cycles, multiplied into ColorMap (SurfaceAppearance is assumed to have no AO slot, **UNVERIFIED**); a separate `ao.png` is also delivered | `build/textures/<colourway>/ao.png` |
| Armature with R15 bone names | ✅ automated, max 3 influences/vertex, 0 unweighted vertices. Body, hood and zipper follow `UpperTorso` only (hood top blends a little into `Head`); only sleeves, cuffs and sleeve patches follow the arm bones | `SC_R15_Rig`, `sc_roblox.skin` |
| Proportions / pose | ✅ built on the joint positions and torso profile measured from Roblox's official `Combined-Template` (template space: origin at the hips, Z up, avatar faces −Y, 1 unit = 1 stud) | `TEMPLATE_BONES`, `TORSO_KEYS` in `sc_geometry.py` |
| `SC_Jacket_InnerCage` / `SC_Jacket_OuterCage` in the main build | ⚠️ **placeholders** for fitting checks in Blender: same topology as each other, **not** Roblox's template cages | `SC_Jacket_ROBLOX` collection |
| Upload FBX with the **official** cages | ⚙️ scripted: `scripts/fit_official_cages.py`, run on a machine that has the Roblox template | `build/roblox_official/` (not committed: it contains Roblox template data) |
| Scale | ✅ 1 Blender unit = 1 stud. Studio's Import 3D applies the FBX node scale, so a plain metres export came in 100× too big (297 studs). `sc_roblox.export_fbx` now exports with scene unit scale 0.01, and the jacket imports at 2.975 × 1.814 × 1.051 studs (Studio 0.750) | `sc_roblox.export_fbx` |

## Official cages (scripted)

Roblox expects the inner and outer cage to keep the vertex count, order and UVs
of its template cages. The template files are Roblox's, so they are **not** in
this repository. Download the layered-clothing templates from Roblox, then run:

```
blender -b -Y --factory-startup -P scripts/fit_official_cages.py -- \
    --template <path>/Combined_Templates/Combined-Template.blend \
    --jacket   build/blender/SC_Y2K_Underground_Jacket.blend \
    --out      build/roblox_official \
    --textures build/textures
```

With `--textures` it also writes `build/roblox_official/<colourway>/SC_Jacket_<colourway>.fbx`,
with the four Roblox maps embedded. Studio's Import 3D then uploads them and
builds the SurfaceAppearance (ColorMap, NormalMap, RoughnessMap, MetalnessMap)
itself (checked in Studio 0.750).

The script:

1. appends `SC_Jacket` (game mesh, skin, atlas material) from the jacket .blend;
2. checks that the template armature's joints match the ones the jacket was
   built on, and binds the jacket to the template armature (same R15 names);
3. `SC_Jacket_InnerCage` = the template's `*_InnerCage`, unchanged;
4. `SC_Jacket_OuterCage` = the template's `*_OuterCage`, inflated until it
   encloses the jacket by `GAP` (0.025 stud); vertex count / order / UVs
   unchanged. How:
   * every cage vertex belongs to the body part whose per-part cage
     (`std_cage_parts`) is nearest, and only moves along its radial direction,
     away from that part's bone. Leg and foot cage never moves;
   * every jacket vertex is tested with a ray from its own bone (dominant skin
     weight) through the vertex, against the cage of its own region: sleeves
     against the arm cage, body and hood against the torso / head cage. So a
     wide sleeve hanging beside the hip never drags the hip cage out.
     Dropped-shoulder vertices whose torso ray leaves the torso cage fall back
     to the body part whose cage is nearest;
   * pushes spread to neighbours as smooth bulges (`SPIKE` limit). A vertex
     may use only `BODY_ROOM` (45 %) of the free distance to another body part,
     so the armpit cage never folds through the torso;
   * two passes: jacket vertices the first pass cannot enclose are left out of
     the second, so they cannot pull the cage into spikes. They are listed in
     the report;
5. exports the FBX, saves a .blend, writes `fit_report.json` and preview
   renders.

Face winding and nearest-face distances are deliberately not used: on the
concave full-body cage they made earlier versions balloon (head and hips
pushed out by over 2 studs).

Result on the official `Combined-Template.blend` (Blender 5.1):

| | |
|---|---|
| jacket vertices outside the outer cage before → after | 2,183 → 27 (of 2,201) |
| where the 27 are | armpit crease (now the closed body wall under the sleeve), z 0.86–1.13, worst 0.16 stud outside |
| largest push | 0.45 stud (UpperTorso), arms ≤ 0.30, head 0.48 (hood), legs 0 |
| inner cage | identical to the template |
| FBX reimport | 17 bones, jacket 2,201 verts / 3,968 tris / 7 groups, both cages 1,358 verts |

Check `fit_report.json` (joint mismatch, pushes per body part, the jacket
vertices it could not enclose) and the previews. The armpit crease is where
the torso and arm cage face each other: if Studio's validation complains
there, smooth that area by hand in Sculpt mode, and don't let outer-cage
vertices pass through the inner cage. How Roblox treats those few vertices
outside the cage is **UNVERIFIED**.

## In Roblox Studio

1. Use **Avatar › Import 3D** with a colourway FBX. The jacket should come in
   about 2.98 studs wide; at about 297 it was exported without the Studio scale.
2. Quick check on your own avatar: run `scripts/studio_wear_on_avatar.luau` in
   the Command Bar. It makes a *Jacket* Accessory from the import, loads your
   avatar into Workspace and puts the jacket on it. On a slim R15 avatar the
   jacket wraps the body and sleeves; the open front shows the shirt beneath.
3. Use the **Accessory Fitting Tool**: choose the *Jacket* asset type and test
   on several body types (blocky R15, slender and wide bodies). Watch for:
   * the hood pouch on the upper back vs. back accessories and long hair
   * sleeve volume near the torso sides (the underarm is flattened
     deliberately)
   * cuff and hand clipping when the arms are fully lowered
4. Without `--textures`, add a SurfaceAppearance by hand with the four maps
   from `textures/<colourway>/roblox_1024/`. Each colourway is a separate
   upload of the same mesh.
5. Run the validation tool before submission. Fix any cage-distance or
   bounding-box errors it reports; the bounding-box limits per asset type are
   **UNVERIFIED** here.

## Known risks to check during fitting

* The **front is open**: the avatar's own shirt / torso shows between the zip
  edges. Pair it with a T-shirt layer underneath.
* The **hood is down**, as a pouch on the upper back sewn into the neckline;
  its shape comes from `HOOD_C_KEYS` / `HOOD_R_KEYS`. On very wide bodies the
  cage deformation may stretch it.
* **Relaxed sleeves** (radius up to ~0.33 stud, cuff ~0.2). The first upload
  had up to 0.405 stud sleeves and ~0.35 stud side ease and looked puffed up
  on avatars; it was slimmed down. On very wide avatar bodies the cage
  deformation still pushes the jacket further out.

## Emotes: torn sides and visible body (fixed)

The first upload looked torn during emotes, with the avatar's body showing.
Two causes, both fixed in the generator:

1. The side panels of the body (|x| > 0.8 in design space) were weighted to
   the upper-arm bones, so raising an arm stretched them away from the rest of
   the body. Now every vertex of `01_Main_Body`, the hood, the zipper and its
   hardware is skinned to `UpperTorso` only (`sc_roblox.TORSO_ONLY_PARTS`); the
   arm bones drive only the sleeves, cuffs and the patches on them.
2. The body wall was cut open under the sleeve (armhole). With the arm down
   the sleeve covered the hole; with the arm up it opened onto the avatar. The
   wall is now closed (`sc_geometry.ARMHOLE_CUT = False`, +16 tris), so a lifted
   sleeve shows jacket fabric.

Checked in Blender with both upper arms rotated 100°: the body stays closed
and no avatar surface shows through. How it looks in Roblox emotes, where the
outer cage also deforms the jacket, still needs a Studio check.
* The **hem drawcord clips and hood drawcords** are rigid geometry skinned to
  `UpperTorso`. They won't swing. The hood cords are draped once (a small
  chain simulation against the hood and chest) when the mesh is generated.
