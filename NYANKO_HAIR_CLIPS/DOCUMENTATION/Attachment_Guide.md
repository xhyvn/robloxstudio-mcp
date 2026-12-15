# Attachment Guide: NYANKO HAIR CLIPS in Roblox Studio

This guide covers how the clips are placed, which attachment they use, and how to import,
attach and check them in Studio. Every number here comes from
`EXPORT/Nyanko_Attachment_Data.json`, which the generator writes after measuring the
exported meshes.

> The clips were fitted and checked in Blender against an R15-style head and hair proxy.
> They have **not** been opened in Roblox Studio yet. Do the checks in section 5 before
> publishing.

---

## 1. Coordinate conventions

| | Blender (source scene) | Roblox |
|---|---|---|
| Up | +Z | +Y |
| Avatar front | −Y (Front view) | −Z (`LookVector`) |
| Avatar's **left** | +X | −X |
| Units | 1 Blender unit | 1 stud |

Conversion: Roblox (X, Y, Z) = Blender (−x, z, y).

FBX export settings (Roblox's documented Blender settings): **Apply Scalings = FBX Unit
Scale**, **Forward = Z**, **Up = Y**, scene unit scale 1.0, Path Mode = Copy with
**Embed Textures**.

---

## 2. Which attachment?

Roblox has no "side of head" attachment, so each clip uses a standard head attachment.
The sideways position is stored as an offset on the accessory's own attachment.

- **Recommended:** Accessory type **Hat** with **`HatAttachment`**, as the brief suggests.
- **Alternative:** Accessory type **Hair** with **`HairAttachment`**. On R15 heads it
  sits at the same point, (0, 0.6, 0) on top of the head, so the offsets are the same.
- Each clip is its own accessory and can be worn alone or as a pair.
- The head's attachment sits on the visible head surface (top centre), as Marketplace
  policy requires. The offset only moves the mesh.

How it works: `Humanoid:AddAccessory` lines up `Handle.HatAttachment` with
`Head.HatAttachment`. With the handle unrotated:

```
Handle.HatAttachment.Position = -(clip bounding-box centre relative to Head.HatAttachment)
```

Roblox centres a MeshPart on its bounding box, so the bounding-box centre is the Handle
position.

---

## 3. Measured placement (Roblox axes, studs)

| | Left_Hair_Clip | Right_Hair_Clip |
|---|---|---|
| Worn on | avatar's left (−X) | avatar's right (+X) |
| Mesh size X × Y × Z | 0.494 × 0.676 × 0.460 | 0.525 × 0.662 × 0.451 |
| Clip centre relative to `Head.HatAttachment` | (−0.690, −0.259, −0.661) | (0.646, −0.223, −0.688) |
| **`Handle.HatAttachment.Position`** | **(0.6902, 0.2591, 0.6611)** | **(−0.6463, 0.2233, 0.6876)** |
| Point touching the hair (relative to `HatAttachment`) | (−0.598, −0.167, −0.589) | (0.568, −0.136, −0.601) |
| Outward normal at that point | (−0.653, 0.289, −0.700) | (0.592, 0.340, −0.731) |
| Triangles | 3,536 | 3,476 |

In words: each clip sits at the upper front corner of the hair, about 0.6 studs to the
side, 0.6 studs forward and about 0.15 studs below the top of the head. The bow faces
forward, turned 40–45° outward and tilted 17–20° upward, like a clip pinned at the edge
of the bangs.

### Size limits (centred on the attachment, Roblox specification)

| Limit | Left span | Right span | Result |
|---|---|---|---|
| Hat, Classic (3 × 4 × 3) | 1.87 × 1.19 × 1.78 | 1.82 × 1.11 × 1.83 | both fit |
| Hair, Classic (3 wide, 2 up / 3 down, 1.5 front / 2 behind) | front 0.89 | front 0.91 | both fit |
| Hat, Rthro Normal (1.87 × 2.5 × 1.87) | 1.874 wide | 1.817 wide | left is 0.004 over, right fits |

The clips are modelled for the **Classic** body scale (R15 blocky). The Luau helper
tags them `AvatarPartScaleType = Classic`, as the Accessory Fitting Tool does.

---

## 4. How the fit was made (clipping avoidance)

- **Head proxy:** 1.2-stud R15 blocky head with rounded edges. `HatAttachment` is at
  (0, 0.6, 0).
- **Hair envelope:** a rounded box (superellipsoid, exponent 3) around the head, with
  half-sizes 0.80 × 0.78 × 0.80 studs (X × Y × Z, Roblox axes). It is centred 0.05 studs
  up and 0.03 studs back from the head centre. That is roughly the volume of common
  Roblox hairstyles: bob, hime cut, long straight hair and tied hair with volume on top.
- **Tangent placement:** each clip's base sits exactly on the envelope surface, and the
  clip is turned to face along the surface normal there. The envelope is convex and every
  part of the clip lies in front of the base plane, so mathematically **no part of a clip
  can enter the envelope**.
- **Verified on the exported meshes** (`Validation_Report.md`): 0 vertices inside the
  head, 0 vertices inside the hair envelope, smallest envelope value 1.025 (1.0 is the
  surface).

What this means on real hair:

| Hairstyle | Expected result | Fix if needed |
|---|---|---|
| Typical volume (most bobs, hime cuts, long hair) | Clip base rests on the hair | none |
| Very voluminous or puffy hair | Clip base sinks slightly into the hair (normal for a clip); bows stay outside | `PUSH_OUT = 0.05`–`0.1` in the Luau helper, or move it out in the AFT |
| Bald or very flat, slicked hair | About 0.15–0.2 stud gap above the bare head | `PUSH_OUT = -0.08` |

`PUSH_OUT` moves each clip along its own outward normal (table above), so the clip stays
tangent to the hair.

---

## 5. Studio workflow

### 5.1 Import

1. Open the 3D Importer (**Home > Import 3D**, or **File > Import 3D**) and select
   `EXPORT/Left_Hair_Clip.fbx`. Repeat for the right clip.
2. In the importer:
   - **File Geometry > Scale Unit:** `Stud`
   - **File Transform > World Forward:** `Front`, **World Up:** `Top`
3. Check the preview. The cat must face **forward** and the mesh should be about
   0.5 × 0.68 × 0.46 studs. If it imports about 100× too large or too small, Scale Unit
   is wrong.
4. Click **Import**. The textures are embedded, so the importer applies them as a
   `SurfaceAppearance` or a `TextureID`. If they don't load, add a `SurfaceAppearance` to
   the MeshPart and set **ColorMap** = `BaseColor.png`, **NormalMap** = `Normal.png`,
   **MetalnessMap** = `Metalness.png`, **RoughnessMap** = `Roughness.png`. For the
   simplest setup, set only `TextureID` = `BaseColor.png`; the chrome shading is baked
   into the colour map.

### 5.2a Convert with the Accessory Fitting Tool (recommended before uploading)

1. In the Avatar tab, open **Accessory** (the AFT) and pick the imported MeshPart as the
   **Part**.
2. Set **Asset Type** to **Accessory**, location **Hat** (or **Hair**), body type
   **Classic**.
3. Pick a blocky R15 mannequin, then use the numbers in section 3 as the target: clip
   centre about 0.69 studs to the side, 0.66 forward and 0.26 below the head-top
   attachment.
4. Click **Generate MeshPart Accessory**.

### 5.2b Or convert with the helper script (fast try-on)

1. Optionally add a test dummy: **Avatar > Rig Builder**, rig type R15, body type
   Block.
2. Select both imported meshes (or their Models).
3. Paste `SOURCE/roblox_accessory_setup.luau` into the **Command Bar** and press Enter.

The script creates `Nyanko_Left_Hair_Clip` and `Nyanko_Right_Hair_Clip`, each an
`Accessory` holding a `Handle` and a `HatAttachment` at the measured offset. It also:

- sets Plastic material, Transparency 0, unanchored, massless, no collisions;
- adds `AvatarPartScaleType = Classic`;
- equips copies on the first Humanoid model in the Workspace.

If the equipped copies don't snap into place in Edit mode, press **Play**, or check the
fit in the AFT.

### 5.3 Check (do this before publishing)

- [ ] The cat faces forward. The **Left** clip is on the avatar's left (screen right when
      the avatar faces you).
- [ ] Check from the front, 45°, the side, above and behind. The base should touch the
      hair and no ribbon should cut through the face or hair.
- [ ] Try at least 3 hairstyles (long straight, bob, twin tails or bun) and the default
      R15 head as well as the blocky one. Adjust `PUSH_OUT` or the AFT position if needed.
- [ ] Play-test idle, walk and jump animations. The tails hang free of the face.
- [ ] Studio's UGC validation passes: one mesh, at most 4k triangles, size within limits,
      Plastic material, Transparency 0, no extra objects in the Accessory.

---

## 6. Making the colour variants in Roblox

The four variants share one mesh and one UV layout. For each variant, duplicate the
accessory and change only the colour map:

| Variant | ColorMap / TextureID |
|---|---|
| Classic Black | `TEXTURES/BaseColor.png` |
| White Dream | `TEXTURES/BaseColor_WhiteDream.png` |
| Pink Sugar | `TEXTURES/BaseColor_PinkSugar.png` |
| Purple Night | `TEXTURES/BaseColor_PurpleNight.png` |

`Normal.png`, `Metalness.png` and `Roughness.png` are shared by every variant.

---

## 7. Changing the placement

Edit `PLACEMENT` at the top of `SOURCE/create_nyanko_hair_clips.py`:

- `azimuth`: 0 = straight ahead, 90 = side of the head
- `elevation`: height on the head
- `roll`: tilt of the bow

To fit a different hair volume, edit `ENV_HALF`. Re-run the script: it refits both clips
tangent to the envelope, re-exports, re-measures, and regenerates the JSON and the Luau
helper with the new offsets.
