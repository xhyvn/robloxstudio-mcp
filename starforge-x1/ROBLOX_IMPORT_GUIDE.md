# STARFORGE X1 — Roblox Studio import guide

These steps follow Roblox's creator documentation (layered accessories, Avatar
Setup, fitting maps; read December 2026). Studio menus change: if a button has
moved, the docs page names in brackets are the reference.

**What has run in Studio so far:** only the no-upload try-on in §0b, on the
requester's current avatar.

**Not run yet:** the FBX import, Avatar Setup and publishing steps below. Treat the
first import as the real test.

## Ringkas (Bahasa Indonesia)

**Coba dulu tanpa upload (sudah dites di Studio kamu):**

```bash
python3 studio/tryon/run_tryon.py --load-avatar USER_ID_KAMU --snap-to-ground --capture shots/
```

Script ini:
- memuat salinan avatar kamu ke place yang sedang terbuka;
- melepas sepatu lama dari salinan itu;
- memasang STARFORGE X1 di kaki.

Akun Roblox kamu tidak diubah. Sepatu ini hilang saat place ditutup, dan menempel
kaku (bukan layered).

**Untuk sepatu permanen:**

1. **Import 3D**: `STARFORGE_LEFT.fbx` dan `STARFORGE_RIGHT.fbx`.
2. Masukkan avatar kamu ke Workspace (Play, lalu copy karakter, Stop, lalu paste). Ganti namanya jadi `MyAvatar`, lalu hapus sepatu lama yang sedang dipakai (Accessory `LeftShoe`/`RightShoe`). Setelah itu jalankan `studio/place_starforge.luau` di Command Bar supaya sepatu pas di kaki.
3. Grup avatar dan kedua model sepatu jadi satu **Folder**, lalu jalankan **Avatar Setup**. Set tipe sepatu ke **Layered** dan asset type **Left Shoe** / **Right Shoe**.
4. Tekstur: pakai SurfaceAppearance (Color/Normal/Roughness/Metalness dari folder `export/textures`). `Material = Plastic`.
5. Coba pakai di avatar kamu dan di beberapa body lain. Kalau ada yang tembus atau longgar, ukur ulang kakinya dengan `run_tryon.py --measure` (lihat README), build ulang, lalu import ulang.
6. Untuk upload: beri nama aksesori `LeftShoeAccessory` / `RightShoeAccessory`, pilih keduanya, **Group as Model**, lalu **Save to Roblox**.

---

## 0. What you get

| File | Use |
|---|---|
| `export/STARFORGE_LEFT.fbx` / `STARFORGE_RIGHT.fbx` | One mesh per shoe (`LeftShoe`, `RightShoe`), 3,296 triangles each, textures embedded |
| `export/STARFORGE_*_NOCHAIN.fbx` | Same shoes without the ORBIT CHAIN (2,832 triangles) |
| `export/textures/<COLORWAY>/` + `export/textures/STARFORGE_normal.png` | SurfaceAppearance maps |
| `export/textures/STARFORGE_fittingmap.png` | Optional fitting map |
| `studio/place_starforge.luau` | Puts the imported shoes on a character's feet |
| `studio/tryon/` | No-upload try-on (§0b) and the leg measurer |

The FBX files contain **meshes only**: no armature, skin weights or cages. Avatar
Setup generates those in Studio (*Avatar Setup → Layered accessories*: "Model
containing layered accessory mesh object with no additional components" →
"Accessory … with inner and outer cage data, attachment points"). This avoids
authoring cages without Roblox's official cage templates, which were not available
when the shoe was built.

The meshes are in **shoe space**: the origin is the bottom centre of the foot the
shoe was built around, with the toe toward Roblox −Z.

## 0b. Try it on first, without uploading (tested)

What it needs:
- Studio open with a place loaded and Studio's MCP server enabled;
- `python3`.

```bash
python3 studio/tryon/run_tryon.py --load-avatar YOUR_USER_ID --snap-to-ground --capture shots/
```

What it does:
1. Loads a copy of the avatar that user is wearing now into
   `workspace.STARFORGE_TryOn.MyAvatar`, beside whatever is already in the place.
2. Removes the copy's `LeftShoe` / `RightShoe` accessories. Your Roblox account is
   not changed.
3. Builds the shoe from `studio/tryon/*` with `EditableMesh` + `EditableImage`
   (SurfaceAppearance with colour / normal / metal / rough maps).
4. Welds the shoe to the foot. A foot whose Transparency is 1 gets no shoe.

The part is not saved with the place and is not a layered accessory: no cages, no
deformation. This was run on the requester's avatar (QC_REPORT §5).

## 1. Import

1. **File → Import 3D** (*Studio → 3D Importer*). Select `STARFORGE_LEFT.fbx`.
2. Check the preview: one mesh, about 0.55 × 0.74 × 1.04 studs (W × H × L). If it
   is 100× too large or small, the file has been re-exported with other
   settings; the shipped files use *FBX Unit Scale*.
3. Import. You get a `Model` containing a `MeshPart` named `LeftShoe`. Depending
   on the importer, the embedded textures are applied as a `SurfaceAppearance` or
   as `TextureID` (*Layered accessories → Import*).
4. Repeat for `STARFORGE_RIGHT.fbx`.

## 2. Put the shoes on your avatar

Avatar Setup fits accessories best when they are bundled with a body and already
sit in place (*Avatar Setup requirements → Layered accessories*: "Fit the model
onto a base character body").

1. Get your avatar into the place. Either:
   - press **Play**, select your character in Workspace, **Copy**, **Stop**, then
     **Paste**; or
   - load it with `run_tryon.py --load-avatar` (§0b).

   Rename the model `MyAvatar`. Delete the shoes it is wearing now: they are
   `Accessory` objects whose AccessoryType is `LeftShoe` / `RightShoe`. The measured
   avatar wears a single `LeftShoe`.
2. Open **View → Command Bar**, paste the contents of `studio/place_starforge.luau`,
   and press Enter. Each shoe is centred on `LeftFoot` / `RightFoot`, sitting on
   the bottom of the foot.
3. Look from every side. The shoe was built from a measurement of this avatar
   (collision geometry), so it should sit cleanly. For another avatar, measure it
   and rebuild (README, *Re-target to your avatar*). Small fixes: move or uniformly
   scale the MeshPart.
4. One-leg bodies (`RightLowerLeg` / `RightFoot` transparent) need only the LEFT
   shoe.

## 3. Avatar Setup → layered accessories

1. Select `MyAvatar` and both shoe Models → right-click → **Group as Folder**.
2. **Avatar tab → Avatar Setup** with the folder selected.
3. Set **Type**: `MyAvatar` = **Body**, each shoe = **Layered**.
4. When prompted for the **Asset Type**, choose **Left Shoe** for `LeftShoe` and
   **Right Shoe** for `RightShoe`. Shoes are separate layered accessories
   (*Layered accessories → Import*: "convert the left shoe and the right shoe as
   separate layered accessories").
5. In **Check Body → Clothing**, play the walk and run animations. Watch the
   collar at the ankle and the sole at the toe: the shoe was checked only in a
   static pose.

Fallback without a body: Avatar Setup can also process a shoe Model on its own,
but its docs warn that it then "makes a best effort for generating cage data".

### 3b. For the Marketplace: use `export/marketplace/` (tested in part, see QC §5b)

- **Body:** set up the shoes on Roblox's standard R15 mannequin, unscaled. Use the
  FBX files in `export/marketplace/`, which are built around that body. A scaled-down
  body made Marketplace validation fail: its cages do not match the template
  placement.
- **Placement:** put each shoe on the mannequin with `studio/place_starforge.luau`,
  using the offsets in `export/marketplace/studio/place_starforge.luau`. Then name the
  shoe Models `LeftShoeAccessory` / `RightShoeAccessory` and put them in one Model or
  Folder with the mannequin.
- **Front:** Auto Setup once guessed the front wrong and turned the shoes 180°. Check
  that the left shoe ends up on the left foot, with the toe at −Z. If it doesn't, run
  it again with the front fixed (`align_front_angle: true` in the MCP tool).
- **Uploads:** Auto Setup in Platform mode uploads the meshes, cages and textures it
  makes to your account as private assets. A custom body counts too.
- **Before Save to Roblox:** wrap each shoe in an `Accessory` (`Handle` MeshPart with
  the WrapLayer, `Massless = false`, unanchored). Validate each shoe on its own with
  `AvatarCreationService:ValidateUGCAccessoryAsync(nil, accessory, Enum.AccessoryType.LeftShoe)`
  (or `RightShoe`).

## 4. Textures (SurfaceAppearance)

If the importer did not already create one, add a `SurfaceAppearance` under each
`MeshPart` and assign the maps (*Layered accessories → Import*, *Surface appearance*):

| Property | File (pick a colorway folder) |
|---|---|
| ColorMap | `textures/MONOCHROME/STARFORGE_MONOCHROME_color.png` |
| NormalMap | `textures/STARFORGE_normal.png` (same for every colorway) |
| RoughnessMap | `textures/MONOCHROME/STARFORGE_MONOCHROME_roughness.png` |
| MetalnessMap | `textures/MONOCHROME/STARFORGE_MONOCHROME_metalness.png` |

Both shoes use the same files: the right mesh is an exact mirror of the left, with
identical UVs. The 512 px copies in `textures/512/` are for a lighter build. Roblox
downsamples large textures automatically.

Set **MeshPart.Material = Plastic**, **Transparency = 0** and **VertexColor = 1,1,1**
(*Layered accessories → Marketplace requirements*).

## 5. Optional: fitting map (keeps the sole and hardware rigid)

Without a fitting map, the shoe stretches like a rubber shell to each body.
`STARFORGE_fittingmap.png` is white (255) on the platform sole, buckles, eyelets,
star emblems and chain, and black (0) elsewhere. Upload it and assign it to the
shoe's `WrapLayer.UniformScaleContent`, which Roblox lists for shoes so that "a
shoe sole stays aligned to the ground" (*Layered accessories → Fitting maps*). This
uses ShapeFit, a newer fitting method; check that your Studio version offers the
property.

## 6. Test on other bodies

Use the **Accessory Fitting Tool** preview or Avatar Setup's Clothing tab to try
Classic/Blocky, Rthro Normal, Rthro Slender, Woman and Man bodies.

Expectations from the offline estimate (QC_REPORT.md §4c):
- **Block-style bodies:** stretches of 1.09–1.24×. The measured avatar has a short,
  round foot and a thick leg, so these should be close.
- **Slim Rthro bodies:** stretches of 1.8–2.2×, so heavy distortion is likely there.
- **Better route for slim bodies:** rebuild with `"body": "user_anime_est"` or a
  measured slim body, and publish a separate version.

## 7. Publish

1. After Avatar Setup, rename the accessories **`LeftShoeAccessory`** and
   **`RightShoeAccessory`**.
2. Select both → **Group as Model** → **Save to Roblox**. Shoes are published as a
   Shoes bundle.
3. Run the validation that Studio shows when you upload, and fix anything it
   reports before you pay the upload fee.

## Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| Shoe is far from the foot | The importer kept another pivot: run `place_starforge.luau` again, or align by hand |
| Leg pokes through the collar | A different (thicker) avatar: measure it (`run_tryon.py --measure`) and rebuild, or set `ankle_opening` to 1.1–1.2 |
| Toe pokes out | A longer foot: measure and rebuild, or `shoe_length` +0.05 |
| Try-on shows no shoe | The foot is transparent (one-leg body) or the rig path is wrong: pass `--rig` / `--sides left` |
| Right-shoe shading looks inverted | Mirrored mesh with a shared normal map. Studio should handle the mirrored tangents; if not, leave the NormalMap empty on the right shoe and report it |
| Chain looks noisy at a distance | Use the `_NOCHAIN` files |
