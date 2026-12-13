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
| Triangle count | ✅ **3,952 tris** (budget assumed 4,000 — **UNVERIFIED**) | `build/validation_report.json` |
| UVs inside 0–1, no overlaps on graphic regions | ✅ validated | `build/uv/` |
| PBR maps for SurfaceAppearance: Color (with baked AO), Normal (OpenGL +Y), Roughness, Metalness | ✅ 1024² per colourway (size limit **UNVERIFIED**) | `build/textures/<colourway>/roblox_1024/` |
| Ambient Occlusion | ✅ baked in Cycles, multiplied into ColorMap (SurfaceAppearance is assumed to have no AO slot, **UNVERIFIED**); a separate `ao.png` is also delivered | `build/textures/<colourway>/ao.png` |
| Armature with R15 bone names | ✅ automated, geometric skin weights, max 3 influences/vertex, 0 unweighted vertices | `SC_R15_Rig` |
| Proportions / pose | ✅ built on the joint positions and torso profile measured from Roblox's official `Combined-Template` (template space: origin at the hips, Z up, avatar faces −Y, 1 unit = 1 stud) | `TEMPLATE_BONES`, `TORSO_KEYS` in `sc_geometry.py` |
| `SC_Jacket_InnerCage` / `SC_Jacket_OuterCage` in the main build | ⚠️ **placeholders** for fitting checks in Blender: same topology as each other, **not** Roblox's template cages | `SC_Jacket_ROBLOX` collection |
| Upload FBX with the **official** cages | ⚙️ scripted: `scripts/fit_official_cages.py`, run on a machine that has the Roblox template | `build/roblox_official/` (not committed: it contains Roblox template data) |
| Scale | ⚠️ 1 Blender unit = 1 stud, FBX exported with `FBX_SCALE_NONE`; check the size the 3D Importer reports (**UNVERIFIED**) | — |

## Official cages (scripted)

Roblox expects the inner and outer cage to keep the vertex count, order and UVs
of its template cages. The template files are Roblox's, so they are **not** in
this repository. Download the layered-clothing templates from Roblox, then run:

```
blender -b -Y --factory-startup -P scripts/fit_official_cages.py -- \
    --template <path>/Combined_Templates/Combined-Template.blend \
    --jacket   build/blender/SC_Y2K_Underground_Jacket.blend \
    --out      build/roblox_official
```

The script:

1. appends `SC_Jacket` (game mesh, skin, atlas material) from the jacket .blend;
2. checks that the template armature's joints match the ones the jacket was
   built on, and binds the jacket to the template armature (same R15 names);
3. `SC_Jacket_InnerCage` = the template's `*_InnerCage`, unchanged;
4. `SC_Jacket_OuterCage` = the template's `*_OuterCage`, each vertex pushed out
   along its normal until it encloses the jacket (vertex count / order / UVs
   unchanged);
5. exports the FBX, saves a .blend, writes `fit_report.json` and preview
   renders.

Check `fit_report.json` (joint mismatch, how many outer-cage vertices moved,
any that could not clear the jacket) and the previews. Where the outer cage
folds tightly (hood pouch, armpits, cuffs) it may still need a light manual
smooth in Sculpt mode; don't let outer-cage vertices pass through the inner
cage.

## In Roblox Studio

1. Use **Avatar › Import 3D** with the FBX, check the reported size, and fix
   scale if needed.
2. Use the **Accessory Fitting Tool**: choose the *Jacket* asset type and test
   on several body types (blocky R15, slender and wide bodies). Watch for:
   * the hood pouch on the upper back vs. back accessories and long hair
   * sleeve volume near the torso sides (the underarm is flattened
     deliberately)
   * cuff and hand clipping when the arms are fully lowered
3. Add a SurfaceAppearance with the four maps from
   `textures/<colourway>/roblox_1024/` (ColorMap, NormalMap, RoughnessMap,
   MetalnessMap). Each colourway is a separate upload of the same mesh.
4. Run the validation tool before submission. Fix any cage-distance or
   bounding-box errors it reports; the bounding-box limits per asset type are
   **UNVERIFIED** here.

## Known risks to check during fitting

* The **front is open**: the avatar's own shirt / torso shows between the zip
  edges. Pair it with a T-shirt layer underneath.
* The **hood is down**, as a pouch on the upper back sewn into the neckline;
  its shape comes from `HOOD_C_KEYS` / `HOOD_R_KEYS`. On very wide bodies the
  cage deformation may stretch it.
* **Extra-wide sleeves** (radius up to ~0.5 stud) are intentional. On very
  wide avatar bodies the cage deformation may push them further out.
* The **hem drawcord clips and hood drawcords** are rigid geometry skinned to
  `UpperTorso`. They won't swing. The hood cords are draped once (a small
  chain simulation against the hood and chest) when the mesh is generated.
