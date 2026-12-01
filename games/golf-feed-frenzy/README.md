# ⛳ Golf Feed Frenzy

Game Roblox bergaya *"throw food for animals"*, tetapi pemain **memukul bola golf**. Semakin jauh bola terbang, semakin banyak koin. Kalau bola mendarat di dekat hewan, hewan itu **diberi makan** dan kamu dapat bonus besar. Latih **Power** di Training Grounds, beli **tongkat golf** dengan rarity lebih tinggi, lalu **Rebirth** untuk multiplier permanen.

![Lineup tongkat golf](assets/previews/lineup.jpg)

## Cara membuka di Roblox Studio

**Opsi A, langsung:** buka `GolfFeedFrenzy.rbxlx` di Roblox Studio, lalu tekan **Play**. Map, hewan, dan UI dibuat otomatis lewat script saat game berjalan.

**Opsi B, pakai Rojo (untuk development):**
```bash
cd games/golf-feed-frenzy
rojo serve            # lalu Connect dari plugin Rojo di Studio
rojo build -o GolfFeedFrenzy.rbxlx   # untuk membuat ulang file place
```

Supaya progress tersimpan, aktifkan **Game Settings → Security → Enable Studio Access to API Services** (DataStore). Tanpa itu game tetap berjalan, tapi data tidak disimpan.

## Gameplay loop

1. **Tee Island:** equip tongkat (tekan `1`), lalu klik untuk memunculkan *swing meter*. Klik lagi saat penanda ada di **zona putih** supaya dapat **PERFECT** (jarak x1.25, bonus feeding x1.5).
2. **Bola terbang** dengan kamera sinematik. Penghitung jarak tampil live, dan ada notifikasi tiap masuk zona baru.
3. **Mendarat:** efek landing sesuai rarity tongkat. Koin = jarak × multiplier. Kalau ada hewan dalam *feed radius*, hewan itu makan, melompat senang, dan kamu dapat bonus koin.
4. **Training Grounds** (jembatan di kanan tee): berdiri di pad lalu klik **TRAIN** atau nyalakan **AUTO TRAIN**. Ada 5 tingkat pad: Wood, Iron, Gold, Crystal, Cosmic. Pad yang lebih tinggi butuh Power minimum.
5. **Club Shop** (booth di kiri tee, atau tombol 🛒): beli dan equip tongkat.
6. **Animal Index** (📖): setiap spesies baru yang kamu beri makan memberi **+5% koin permanen**.
7. **Rebirth** (🔁): reset Coins & Power, lalu training gain x(rebirth+1) dan koin +50% per rebirth. Tongkat dan Index tetap disimpan.

## Terrain gaya blocky

Map berupa **ngarai (canyon)** dari bata plastik ber-stud: lantai papan catur yang warnanya berganti per zona, dinding tanah bertingkat dengan rumput menjuntai di atasnya, pohon blocky di atas tebing, dan garis bercahaya di setiap batas zona.

![Preview dari tee](assets/previews/map_tee.jpg)
![Tampak atas](assets/previews/map_aerial.jpg)

Kalau mau stud yang lebih besar seperti tekstur custom, isi `Config.STUD_TEXTURE` dengan asset id tekstur Anda. Untuk preview tanpa Studio:
`lune run tests/export_map.luau map.json` lalu `python blender/preview_map.py map.json out/`.

## 5 zona sepanjang 12.000 m

| Zona | Jarak | Hewan |
|---|---|---|
| Sunny Meadow | 0–600 | Chicken, Sheep, Cow |
| Golden Savanna | 600–1.8K | Zebra, Giraffe, Elephant |
| Frozen Tundra | 1.8K–4K | Penguin, Polar Bear, Yeti |
| Molten Volcano | 4K–7.5K | Lava Lizard, Phoenix, Magma Golem |
| Cosmic Rift | 7.5K–12K | Star Whale, Void Cat, Cosmic Dragon |

Atmosfer, warna kabut, dan waktu (siang, sunset, malam berbintang) berubah mengikuti zona tempat kamera berada. Pukulan yang lebih jauh dari *World's End* tetap dihitung penuh.

## Tongkat golf & efek per rarity

Setiap rarity punya **3 lapis efek**: (1) efek di kepala tongkat saat dipegang/diayun, (2) trail dan partikel saat bola terbang, (3) efek pendaratan.

| Tongkat | Rarity | Tongkat (dipegang) | Bola terbang | Saat mendarat |
|---|---|---|---|---|
| Rusty Starter | Common | trail abu-abu | trail putih tipis | kepulan debu + ring |
| Meadow Wood | Uncommon | daun berputar | daun berjatuhan | ledakan daun + shockwave hijau |
| Frost Iron | Rare | kristal es, salju | partikel es + kabut beku | **duri es muncul dari tanah**, ring biru, kabut salju |
| Arcane Driver | Epic | cincin rune, sparkle ungu | sparkle arcane berputar | **lingkaran sihir berputar**, pilar cahaya, bola energi |
| Thunderstrike | Legendary | sayap emas, percikan listrik | percikan petir | **6 sambaran petir** dari langit, shockwave emas |
| Inferno Reaper | Mythic | tanduk iblis, api | bola api + asap (meteor) | **ledakan meteor**, pilar api, kawah lava yang mendingin |
| Celestial Sovereign | Divine | halo, sayap malaikat, pelangi | trail pelangi + gelombang cahaya | **implosion lalu pilar cahaya surgawi**, 5 ring pelangi, hujan bintang, layar flash |

Shake kamera juga makin kuat seiring rarity. Semua efek dibuat dari primitive dan tekstur partikel bawaan Roblox (`rbxasset://`), jadi **tidak perlu upload asset apa pun**.

## Model Blender (opsional, upgrade visual)

`blender/generate_clubs.py` memodelkan ketujuh tongkat secara prosedural di Blender: grip, shaft, dan kepala unik per rarity (sayap, tanduk, halo, kristal, cincin rune), lalu mengekspor ke `assets/clubs/*.fbx` dan me-render preview ke `assets/previews/`.

```bash
blender -b -P blender/generate_clubs.py -- --out assets            # FBX + render
blender -b -P blender/generate_clubs.py -- --out assets --no-render # FBX saja
```

Untuk memakainya di game:
1. Studio → **Avatar → Import 3D** dengan file `assets/clubs/<ClubId>.fbx`.
2. Buat folder `ReplicatedStorage/ClubMeshes`, lalu taruh hasil import di situ dengan nama **persis sama dengan id tongkat** (`RustyPutter`, `MeadowWood`, `FrostIron`, `ArcaneDriver`, `Thunderstrike`, `InfernoReaper`, `CelestialSovereign`).
3. Kalau orientasinya miring, tambahkan attribute `GripRotation` (Vector3, derajat) pada model tersebut.

`ClubFactory` otomatis memakai mesh itu dan tetap memasang efek rarity. Kalau mesh tidak ada, game memakai tongkat prosedural.

## Struktur kode

```
src/
  shared/            (ReplicatedStorage.Shared)
    Config.luau      balance: rumus jarak, ekonomi, pad, zona, hewan
    Clubs.luau       katalog tongkat
    Rarities.luau    warna & data rarity
    Effects.luau     semua VFX (tongkat, bola, landing, feeding, camera shake)
    Trajectory.luau  matematika lintasan bola (dipakai server & client)
  server/            (ServerScriptService.Server)
    Main.server.luau remotes: swing, train, shop, rebirth, reward
    DataService.luau DataStore + autosave
    MapBuilder.luau  membangun seluruh map secara prosedural
    AnimalService.luau  spawn, wander, deteksi feeding hewan
    ClubFactory.luau membuat Tool tongkat + dekorasi rarity
  client/            (StarterPlayerScripts.Client)
    Main.client.luau swing meter, training, atmosfer zona
    UI.luau          HUD, Shop, Index, Rebirth, notifikasi
    BallVisual.luau  animasi bola, kamera follow, efek landing
tests/run.luau       unit test (lune run tests/run.luau)
```

Server bersifat otoritatif: jarak, koin, dan feeding dihitung di server (dengan cooldown dan cek posisi tee/pad). Client hanya mengirim akurasi swing (0–1).

## Mengubah balance

Semua angka ada di `src/shared/Config.luau` dan `src/shared/Clubs.luau`:
- `Config.distanceFor`: rumus jarak `(20 + 4·√Power) × clubMult × timing`
- `COINS_PER_STUD`, `coinMultiplier`, `rebirthCost`, `trainMultiplier`
- `PADS` (gain & syarat Power), `ZONES`, `SPECIES` (reward feeding)

Setelah mengubah, jalankan `lune run tests/run.luau`. Test ini memeriksa konsistensi data dan menampilkan tabel progresi ekonomi.
