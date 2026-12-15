# STARFORGE X1 — QC report

Build: `scripts/build_all.py` with default parameters, Blender 5.3.1 (bpy module), on
the body preset `user_anime_est`. Every number below comes from `export/QC_DATA.json`
and `export/FIT_REPORT.json`, written by that build. Rebuilding regenerates both.

**Scope.** All checks ran offline, inside Blender, against geometric rules and simple
body proxies. The shoe has **not** been imported into Roblox Studio, run through
Avatar Setup or Roblox's upload validation, or worn by a real avatar. So this report
does **not** claim compatibility with any Roblox body, including the requester's.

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
| OrbitChain (links + pendant) | 392 |
| **Total** | **3,224** |

### Roblox export meshes

| Check | LeftShoe | RightShoe | _NoChain (L / R) | Rule |
|---|---|---|---|---|
| Triangles | 3,224 | 3,224 | 2,832 | ≤ 4,000 per layered accessory |
| Vertices / faces | 1,666 / 1,714 | same | 1,468 / 1,510 | — |
| Quads | 1,510 | 1,510 | 1,322 | quads preferred |
| N-gons (5+ sides) | 0 | 0 | 0 | none |
| Boundary / non-manifold edges | 0 / 0 | 0 / 0 | 0 / 0 | watertight |
| Zero-area faces | 0 | 0 | 0 | none |
| Loose vertices | 0 | 0 | 0 | — |
| Connected pieces | 49 | 49 | 38 | the 10-piece cap applies to bodies/heads, not accessories |
| Inside-out pieces (signed volume ≤ 0) | 0 | 0 | 0 | normals face outward |
| Self-intersecting face pairs within a piece | 0 | 0 | 0 | Roblox only compares faces of the same piece |
| Vertex colour layers | 0 | 0 | 0 | must be white/none |
| UV sets / inside 0–1 | 1 / yes | 1 / yes | 1 / yes | single set, 0–1 |
| Materials | 1 | 1 | 1 | — |
| Size W × H × L (studs) | 0.552 × 0.736 × 1.045 | same | same | — |

All pieces are closed solids. The upper and sole are a skin around the foot, and the
foot sits inside their volume. Hardware pieces overlap the upper on purpose (a buckle
sits on its strap), which Roblox's same-piece intersection rule allows.

### Symmetry and proportions

* The RIGHT shoe is an exact X-mirror of the LEFT (largest vertex deviation 0.0;
  identical UVs). Both shoes keep the STARCORE, chain and lace tail on the outer side.
* The design is deliberately asymmetric between inner and outer side: medial
  eyelets sit one step higher than lateral ones, the lace tail hangs on the
  lateral side, and the STARCORE and chain are lateral only.
* Against the (estimated) body: upper 0.96 studs long on a 0.80 foot (0.11 toe room,
  0.05 heel room); 0.48 wide on a 0.38 foot; collar top 0.66 studs high; platform
  reaches 0.033 below the foot base and about 0.175 above it.

## 2. UVs, materials, textures

* One UV map, 479 islands, all inside 0–1 (0.004–0.996). Margin 4 px at 1024.
  No zero-area UV faces. Atlas coverage is 43 %.
* Texel density is even, then weighted down for flat-coloured or hidden surfaces:
  chrome 45 %, lining 40 %, outsole 80 %, hidden caps 3 % of their area share.
* Seams follow every material and panel boundary, hard edges on the sole, straps
  and laces, and the heel centre line. See `export/STARFORGE_UV.png`.
* Baked maps, 1024 × 1024: colour (RGB) per colorway; roughness and metalness
  (8-bit grey) per colorway; one shared tangent-space normal map; AO (baked into
  colour); fitting map 512 × 512 (8-bit grey). Plus 512 px copies of every map.
* Colour maps include AO darkening and painted stitching along panel edges and strap
  tails (`materials.paint_details`).
* The four colorways were checked visually in `previews/colorways.png`.

## 3. Exports

| File | Size | Re-import check |
|---|---:|---|
| `STARFORGE_LEFT.fbx` | 1.92 MB | 1 mesh, 3,224 triangles, 1 UV set, bounds error 0.0, 4 embedded maps |
| `STARFORGE_RIGHT.fbx` | 1.92 MB | same |
| `STARFORGE_LEFT_NOCHAIN.fbx` / `RIGHT_NOCHAIN` | 1.89 MB | 2,832 triangles, otherwise same |
| `STARFORGE_X1.blend` | 3.3 MB | opens; editable source + export meshes + body proxy |

Settings follow Roblox's Blender docs: FBX Unit Scale, Forward Z / Up Y, Path Copy +
Embed Textures, no leaf bones, no animation. The re-import ran in Blender with the
same axis settings. **Studio's importer was not run.**

## 4. Fit tests (geometric proxies)

Method (`avatar_fitting.py`): build a proxy foot and lower leg from a body
profile. Then sample its surface (1,780–2,580 points) and test each point against
the closed Upper + Sole volume, with three outcomes:

* inside, with the distance to the visible outer surface ("clearance");
* in the collar opening;
* poke-through.

The test is static only: no animation, no ankle bend.

### a) The body it was built for

| Body | Poke-through | Tight (< 0.008) | Min. clearance | 5th pct. | Collar-opening min. |
|---|---:|---:|---:|---:|---:|
| Requester's avatar (estimated from a screenshot) | **0** | 0 | 0.016 | 0.031 | 0.019 |

### b) Same design rebuilt for other bodies (what the fitting parameters can do)

| Body (all **estimated** proxies) | Shoe L × W | Triangles | Poke-through | Min. clearance | Collar-opening min. |
|---|---|---:|---:|---:|---:|
| Classic R15 (Blocky) | 1.70 × 1.18 | 3,368 | 0 | 0.002 (3 tight points) | 0.017 |
| Rthro Normal | 1.50 × 0.78 | 3,260 | 0 | 0.018 | 0.028 |
| Rthro Slender | 1.38 × 0.64 | 3,260 | 0 | 0.023 | 0.027 |
| R15 Woman | 1.62 × 0.89 | 3,296 | 0 | 0.016 | 0.015 |
| R15 Man | 1.79 × 1.14 | 3,332 | 0 | 0.016 | 0.014 |

### c) One published shoe on other bodies (rough cage-stretch estimate)

A published layered shoe reaches other bodies through Roblox's cage fitting. These
are the per-axis stretches from the requester's (estimated) body to each proxy:

| Body | Foot W / L / H | Ankle W / D | Unevenness (max / min) | Expectation |
|---|---|---|---:|---|
| Rthro Slender | 1.32 / 1.44 / 1.65 | 1.62 / 1.64 | 1.25 | close |
| Rthro Normal | 1.63 / 1.56 / 1.88 | 2.12 / 2.14 | 1.37 | noticeable stretch |
| R15 Woman | 1.89 / 1.19 / 1.77 | 2.77 / 2.57 | 2.33 | heavy distortion likely |
| R15 Man | 2.50 / 1.31 / 1.77 | 3.65 / 3.39 | 2.78 | heavy distortion likely |
| Classic R15 | 2.63 / 1.25 / 1.77 | 3.85 / 3.57 | 3.08 | heavy distortion likely |

Reading: the shoe fits a slim human-shaped body and should hold its shape on
slender Rthro-like bodies. On block bodies it would be stretched unevenly. The
fitting map (rigid sole and hardware) may limit this, but that is untested.

Previews: `previews/fit_authored.png` (the pair on the requester's proxy) and
`previews/fit_lineup.png` (rebuilt shoes on every proxy).

## 5. Roblox requirement checklist

| Requirement (Roblox creator docs) | Status |
|---|---|
| Layered accessory ≤ 4,000 triangles | ✅ verified offline (3,224) |
| Watertight, no n-gons, no zero-area faces, white/no vertex colours | ✅ verified offline |
| One UV set inside 0–1 | ✅ verified offline |
| Texture ≤ 1024 (general) / ≤ 2048 (Marketplace layered) | ✅ 1024 (512 copies included) |
| Separate left and right shoes, each its own accessory | ✅ separate meshes and files. Naming `LeftShoeAccessory` / `RightShoeAccessory` happens in Studio (guide §7) |
| FBX: FBX Unit Scale, Z forward / Y up, embed textures, no leaf bones | ✅ exported so, re-import checked in Blender |
| Skinned to the R15 rig, ≤ 4 influences per vertex | ⏳ generated by Avatar Setup in Studio, not verified |
| `_InnerCage` / `_OuterCage` per shoe, UVs matching the template | ⏳ generated by Avatar Setup, not verified; no hand-authored cages |
| Fits the target bodies | ⚠️ proxies only (section 4); not tested on real avatars |
| MeshPart Material = Plastic, Transparency 0 | ⏳ set in Studio (guide §4) |
| Passes Studio upload validation | ❌ not run |

## 6. Remaining limitations

1. **The avatar's size is an estimate.** Foot 0.38 × 0.17 × 0.80, lower leg
   0.26 × 0.28 (× 1.0 tall) and leg spacing 0.66 studs come from pixel ratios in the
   requester's screenshot. Real `LeftFoot` / `LeftLowerLeg` sizes may differ. Measure
   them and rebuild (README, *Re-target to your avatar*).
2. **Proxies are simple shapes.** A rounded foot and an elliptic ankle (boxes for
   block bodies). Real meshes have toes, heels and ankle bones the proxies lack.
   Comparison-body sizes are estimates, not measurements of Roblox's mannequins.
3. **No cages or skinning were authored.** Avatar Setup must generate them. Its
   result, and how the shoe deforms on other bodies, has not been seen.
4. **Static fit only.** Walking bends the ankle; the collar and tongue may clip into
   the shin, or open a gap, mid-stride.
5. **Small details are small.** At this shoe size, eyelet and chain tubes are about
   0.006 studs thick. They can shimmer at a distance. The `_NOCHAIN` files are lighter.
6. **Shared normal map on a mirrored mesh.** Correct only if Studio computes tangents
   with handedness. Check the right shoe's shading.
7. **Block bodies overlap at the centre line.** On Classic R15 the legs touch, so
   any shoe wider than the leg (rebuilt: 1.18 studs at 1.0 spacing) meets its partner.
8. **Atlas coverage 43 %.** Many small hardware islands. Tighter packing would raise
   texel density further.
