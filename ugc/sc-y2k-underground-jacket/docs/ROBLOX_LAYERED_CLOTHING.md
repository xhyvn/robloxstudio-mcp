# Roblox Layered Clothing — preparation status & manual steps

> **Verification note.** Roblox's Creator Hub documentation (create.roblox.com)
> was **not reachable** from the build environment (DNS blocked), so no number
> below was checked against the current official spec. Items marked
> **UNVERIFIED** are common working values. Treat them as assumptions and
> check them against the official *Layered clothing / Accessory specifications*
> pages before uploading.

## What the pipeline already produces

| Item | Status | Where |
|---|---|---|
| Single low-poly garment mesh `SC_Jacket`, one material / one texture set | ✅ automated | `build/fbx/SC_Jacket_Roblox_LayeredClothing.fbx`, collection `SC_Jacket_ROBLOX` in the .blend |
| Triangle count | ✅ **3,816 tris** (budget assumed 4,000 — **UNVERIFIED**) | `build/validation_report.json` |
| UVs inside 0–1, no overlaps on graphic regions | ✅ validated | `build/uv/` |
| PBR maps for SurfaceAppearance: Color (with baked AO), Normal (OpenGL +Y), Roughness, Metalness | ✅ 1024² per colourway (size limit **UNVERIFIED**) | `build/textures/<colourway>/roblox_1024/` |
| Ambient Occlusion | ✅ baked in Cycles, multiplied into ColorMap (SurfaceAppearance is assumed to have no AO slot, **UNVERIFIED**); a separate `ao.png` is also delivered | `build/textures/<colourway>/ao.png` |
| Armature with R15 bone names (`Root`, `HumanoidRootNode`, `LowerTorso`, `UpperTorso`, `Head`, `Left/Right Upper/Lower Arm`, `Hand`, `Upper/Lower Leg`, `Foot`) | ✅ automated, geometric skin weights, max 3 influences/vertex | `SC_R15_Rig` |
| `SC_Jacket_InnerCage` / `SC_Jacket_OuterCage` | ⚠️ **placeholders**: same topology as each other, outer pushed 0.035 studs outside the garment. They are **not** Roblox's template cages | `SC_Jacket_ROBLOX` collection |
| Mannequin pose | ⚠️ stand-in avatar in a 28° A-pose (`ARM_ANGLE` in `sc_geometry.py`). Must match the official template's pose (**UNVERIFIED**) | `Avatar_Reference` collection |
| Scale | ⚠️ 1 Blender unit = 1 stud. FBX exported with `FBX_SCALE_NONE`; check the 3D Importer's reported size (**UNVERIFIED**) | — |

## Why the cages need a manual step

Layered clothing deforms through its cages. Roblox expects the **inner cage**
and **outer cage** to keep the vertex count, order and UVs of its official
template cages. Generated cages can't match that, so they are only useful for
fitting checks inside Blender. Swap in the official cages before upload:

1. Download the official Roblox layered-clothing template / mannequin files
   (linked from the Creator Hub accessory pages) and import the FBX into
   `SC_Y2K_Underground_Jacket.blend`.
2. **Match the pose.** If the template's arms are not at 28°, set
   `ARM_ANGLE` (and `SHOULDER_JOINT`) in `scripts/sc_geometry.py` to the
   template's values and re-run `run_pipeline.py`. All garment pieces,
   collisions, weights and cages regenerate from those parameters.
3. **Inner cage:** use the template's InnerCage as it is, renamed
   `SC_Jacket_InnerCage`. Don't move, add or delete any vertices.
4. **Outer cage:** duplicate the template's OuterCage, rename it
   `SC_Jacket_OuterCage`, then run in Blender's Python console:

   ```python
   import sys; sys.path.insert(0, "<repo>/ugc/sc-y2k-underground-jacket/scripts")
   import bpy, sc_roblox as R
   R.fit_official_outer_cage(bpy.data.objects["SC_Jacket_OuterCage"],
                             bpy.data.objects["SC_Jacket"], gap=0.03)
   ```

   This pushes each outer-cage vertex outward along its normal until it is
   3/100 stud outside the jacket. Vertex count and order are unchanged. Then
   clean up by hand where the cage folds: hood crown, armpits and cuffs. Use
   Sculpt › Smooth with *Front Faces Only* off. Don't let outer-cage vertices
   pass through the inner cage.
5. **Re-skin to the template rig.** Delete `SC_R15_Rig` and parent
   `SC_Jacket` and both cages to the template armature (*With Empty Groups*),
   then use *Data Transfer › Vertex Groups* from the template body to the
   jacket. Alternatively, keep the bundled weights; the vertex-group names
   already match R15.
6. Export the template armature, `SC_Jacket`, `SC_Jacket_InnerCage` and
   `SC_Jacket_OuterCage` as FBX. Use the template's recommended export
   settings, which are **UNVERIFIED** here.

## In Roblox Studio

1. Use **Avatar › Import 3D** with the FBX, check the reported size, and fix
   scale if needed.
2. Use the **Accessory Fitting Tool**: choose the *Jacket* asset type and test
   on several body types (blocky R15, Rthro slender and wide). Watch for:
   * hood vs. hair accessories (the hood sits up behind the head)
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

* The **hood is modelled standing up behind the head**, to match the
  reference. On large heads or big hair it may clip. A flatter, "down" hood
  can be made by lowering the last rows of `HOOD_KEYS`.
* **Extra-wide sleeves** (radius up to ~0.5 stud) are intentional. On very
  wide avatar bodies the cage deformation may push them further out.
* The **hem drawcord clips and hood drawstrings** are rigid-looking geometry
  skinned to `UpperTorso`. They won't swing.
* The **front zipper** is closed. An open-front variant needs a second inner
  layer (a T-shirt) to avoid showing the avatar body.
