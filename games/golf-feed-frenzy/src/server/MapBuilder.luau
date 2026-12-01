--!strict
-- Procedurally builds the whole world at server start: tee island, fairway
-- with 5 biome zones, distance markers, training grounds, club shop.

local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Lighting = game:GetService("Lighting")

local Config = require(ReplicatedStorage:WaitForChild("Shared"):WaitForChild("Config"))

local MapBuilder = {}

local rng = Random.new(20261130)
local mapFolder: Folder

local function folder(name: string, parent: Instance): Folder
	local f = Instance.new("Folder")
	f.Name = name
	f.Parent = parent
	return f
end

local function block(parent: Instance, props: { [string]: any }): Part
	local p = Instance.new("Part")
	p.Anchored = true
	p.TopSurface = Enum.SurfaceType.Smooth
	p.BottomSurface = Enum.SurfaceType.Smooth
	for k, v in props do
		(p :: any)[k] = v
	end
	p.Parent = parent
	return p
end

local function deco(parent: Instance, props: { [string]: any }): Part
	local p = block(parent, props)
	p.CanCollide = props.CanCollide == true
	p.CastShadow = props.CastShadow ~= false
	return p
end

local function billboard(adornee: BasePart, text: string, color: Color3, size: UDim2, offset: Vector3, maxDistance: number?): BillboardGui
	local gui = Instance.new("BillboardGui")
	gui.Size = size
	gui.StudsOffset = offset
	gui.AlwaysOnTop = false
	gui.LightInfluence = 0
	gui.MaxDistance = maxDistance or 600
	gui.Adornee = adornee
	local label = Instance.new("TextLabel")
	label.Size = UDim2.fromScale(1, 1)
	label.BackgroundTransparency = 1
	label.Text = text
	label.TextScaled = true
	label.Font = Enum.Font.FredokaOne
	label.TextColor3 = color
	label.TextStrokeTransparency = 0
	label.TextStrokeColor3 = Color3.new(0, 0, 0)
	label.RichText = true
	label.Parent = gui
	gui.Parent = adornee
	return gui
end

local function surfaceSign(part: BasePart, face: Enum.NormalId, text: string, color: Color3, bg: Color3?, pixelsPerStud: number?)
	local gui = Instance.new("SurfaceGui")
	gui.Face = face
	gui.SizingMode = Enum.SurfaceGuiSizingMode.PixelsPerStud
	gui.PixelsPerStud = pixelsPerStud or 30
	gui.LightInfluence = 0
	local label = Instance.new("TextLabel")
	label.Size = UDim2.fromScale(1, 1)
	label.BackgroundTransparency = if bg then 0 else 1
	label.BackgroundColor3 = bg or Color3.new()
	label.Text = text
	label.TextScaled = true
	label.Font = Enum.Font.FredokaOne
	label.TextColor3 = color
	label.TextStrokeTransparency = 0
	label.RichText = true
	label.Parent = gui
	gui.Parent = part
end

---------------------------------------------------------------- blocky style
-- Bright toy-brick look: plastic parts with stud tops and inlet sides,
-- checkerboard floors and a deep canyon with grassy, dripping cliff tops.

local TILE = 36 -- checkerboard tile size (studs)
local WALL_THICK = 24
local PLATEAU_Y = 50 -- top of the land above the canyon

type Palette = {
	floorA: Color3,
	floorB: Color3,
	wallA: Color3,
	wallB: Color3,
	cap: Color3,
	capB: Color3,
	drip: Color3,
	dripNeon: boolean,
	trunk: Color3,
	leaves: Color3,
	leavesB: Color3,
	line: Color3,
}

local PALETTES: { [string]: Palette } = {
	Meadow = {
		floorA = Color3.fromRGB(75, 230, 60), floorB = Color3.fromRGB(45, 200, 50),
		wallA = Color3.fromRGB(140, 90, 50), wallB = Color3.fromRGB(120, 75, 40),
		cap = Color3.fromRGB(90, 235, 40), capB = Color3.fromRGB(60, 205, 35),
		drip = Color3.fromRGB(80, 225, 40), dripNeon = false,
		trunk = Color3.fromRGB(120, 75, 45), leaves = Color3.fromRGB(110, 230, 50), leavesB = Color3.fromRGB(70, 200, 45),
		line = Color3.new(1, 1, 1),
	},
	Savanna = {
		floorA = Color3.fromRGB(250, 215, 50), floorB = Color3.fromRGB(235, 185, 35),
		wallA = Color3.fromRGB(170, 85, 55), wallB = Color3.fromRGB(150, 70, 45),
		cap = Color3.fromRGB(200, 215, 40), capB = Color3.fromRGB(175, 190, 30),
		drip = Color3.fromRGB(195, 210, 40), dripNeon = false,
		trunk = Color3.fromRGB(95, 60, 40), leaves = Color3.fromRGB(120, 215, 60), leavesB = Color3.fromRGB(90, 185, 50),
		line = Color3.fromRGB(255, 250, 220),
	},
	Tundra = {
		floorA = Color3.fromRGB(235, 245, 255), floorB = Color3.fromRGB(190, 220, 250),
		wallA = Color3.fromRGB(110, 125, 150), wallB = Color3.fromRGB(95, 108, 135),
		cap = Color3.fromRGB(250, 252, 255), capB = Color3.fromRGB(220, 235, 250),
		drip = Color3.fromRGB(170, 220, 255), dripNeon = false,
		trunk = Color3.fromRGB(90, 65, 50), leaves = Color3.fromRGB(45, 130, 95), leavesB = Color3.fromRGB(240, 248, 255),
		line = Color3.fromRGB(140, 220, 255),
	},
	Volcano = {
		floorA = Color3.fromRGB(70, 45, 45), floorB = Color3.fromRGB(45, 30, 32),
		wallA = Color3.fromRGB(55, 45, 45), wallB = Color3.fromRGB(40, 32, 34),
		cap = Color3.fromRGB(255, 95, 20), capB = Color3.fromRGB(230, 60, 15),
		drip = Color3.fromRGB(255, 120, 20), dripNeon = true,
		trunk = Color3.fromRGB(30, 25, 25), leaves = Color3.fromRGB(255, 110, 30), leavesB = Color3.fromRGB(200, 50, 20),
		line = Color3.fromRGB(255, 160, 60),
	},
	Cosmos = {
		floorA = Color3.fromRGB(70, 40, 150), floorB = Color3.fromRGB(45, 25, 110),
		wallA = Color3.fromRGB(35, 25, 70), wallB = Color3.fromRGB(28, 18, 58),
		cap = Color3.fromRGB(80, 230, 255), capB = Color3.fromRGB(200, 100, 255),
		drip = Color3.fromRGB(120, 240, 255), dripNeon = true,
		trunk = Color3.fromRGB(60, 40, 110), leaves = Color3.fromRGB(255, 120, 230), leavesB = Color3.fromRGB(120, 230, 255),
		line = Color3.fromRGB(200, 160, 255),
	},
}

-- A plastic block with studs on top and inlets on the sides.
local function brick(parent: Instance, props: { [string]: any }): Part
	local p = Instance.new("Part")
	p.Anchored = true
	p.Material = Enum.Material.Plastic
	p.TopSurface = Enum.SurfaceType.Studs
	p.BottomSurface = Enum.SurfaceType.Inlet
	p.FrontSurface = Enum.SurfaceType.Inlet
	p.BackSurface = Enum.SurfaceType.Inlet
	p.LeftSurface = Enum.SurfaceType.Inlet
	p.RightSurface = Enum.SurfaceType.Inlet
	for k, v in props do
		(p :: any)[k] = v
	end
	if Config.STUD_TEXTURE ~= "" then
		local tex = Instance.new("Texture")
		tex.Texture = Config.STUD_TEXTURE
		tex.Face = Enum.NormalId.Top
		tex.StudsPerTileU = 4
		tex.StudsPerTileV = 4
		tex.Transparency = 0.4
		tex.Parent = p
	end
	p.Parent = parent
	return p
end

local function blockTree(parent: Instance, pos: Vector3, scale: number, pal: Palette)
	local h = rng:NextInteger(3, 5) * 4 * scale
	brick(parent, { Size = Vector3.new(4, h, 4) * Vector3.new(scale, 1, scale), Position = pos + Vector3.new(0, h / 2, 0), Color = pal.trunk })
	brick(parent, { Size = Vector3.new(6, 2, 6) * scale, Position = pos + Vector3.new(0, 1 * scale, 0), Color = pal.trunk })
	local w = rng:NextInteger(3, 4) * 4 * scale
	brick(parent, { Size = Vector3.new(w, 8 * scale, w), Position = pos + Vector3.new(0, h + 4 * scale, 0), Color = pal.leaves, CanCollide = false })
	brick(parent, { Size = Vector3.new(w * 0.6, 4 * scale, w * 0.6), Position = pos + Vector3.new(rng:NextInteger(-1, 1) * 2 * scale, h + 10 * scale, 0), Color = pal.leavesB, CanCollide = false })
end

-- flat layered canopy (acacia-like)
local function flatTree(parent: Instance, pos: Vector3, scale: number, pal: Palette)
	local h = 16 * scale
	brick(parent, { Size = Vector3.new(3, h, 3) * Vector3.new(scale, 1, scale), CFrame = CFrame.new(pos + Vector3.new(0, h / 2, 0)) * CFrame.Angles(0, 0, math.rad(6)), Color = pal.trunk })
	for i = 0, 2 do
		local w = (22 - i * 6) * scale
		brick(parent, { Size = Vector3.new(w, 2 * scale, w * 0.8), Position = pos + Vector3.new(i * 1.5 * scale, h + i * 2 * scale, 0), Color = if i % 2 == 0 then pal.leaves else pal.leavesB, CanCollide = false })
	end
end

local function bush(parent: Instance, pos: Vector3, pal: Palette)
	brick(parent, { Size = Vector3.new(8, 4, 6), Position = pos + Vector3.new(0, 2, 0), Color = pal.leavesB, CanCollide = false })
	brick(parent, { Size = Vector3.new(4, 2, 4), Position = pos + Vector3.new(1, 5, 0), Color = pal.leaves, CanCollide = false })
end

local function blockRock(parent: Instance, pos: Vector3, pal: Palette)
	brick(parent, { Size = Vector3.new(8, 4, 6), Position = pos + Vector3.new(0, 2, 0), Color = pal.wallA })
	brick(parent, { Size = Vector3.new(4, 4, 4), Position = pos + Vector3.new(-1, 6, 0), Color = pal.wallB })
end

local function grassTuft(parent: Instance, pos: Vector3, pal: Palette)
	for i = -1, 1 do
		brick(parent, { Size = Vector3.new(0.6, 2 + math.abs(i), 0.6), Position = pos + Vector3.new(i * 0.8, 1, 0), Color = pal.cap:Lerp(Color3.new(1, 1, 1), 0.3), CanCollide = false })
	end
end

local function iceSpike(parent: Instance, pos: Vector3, scale: number)
	local h = rng:NextInteger(3, 6) * 4 * scale
	brick(parent, { Size = Vector3.new(4 * scale, h, 4 * scale), Position = pos + Vector3.new(0, h / 2, 0), Color = Color3.fromRGB(160, 215, 255), Material = Enum.Material.Ice, Transparency = 0.1 })
	brick(parent, { Size = Vector3.new(2 * scale, h * 0.4, 2 * scale), Position = pos + Vector3.new(0, h + h * 0.2, 0), Color = Color3.fromRGB(210, 240, 255), Material = Enum.Material.Ice, Transparency = 0.1 })
end

local function lavaTile(parent: Instance, pos: Vector3)
	local pool = brick(parent, { Size = Vector3.new(TILE / 2, 0.4, TILE / 2), Position = pos + Vector3.new(0, 0.2, 0), Color = Color3.fromRGB(255, 110, 20), Material = Enum.Material.Neon, CanCollide = false })
	local light = Instance.new("PointLight")
	light.Color = Color3.fromRGB(255, 120, 40)
	light.Range = 26
	light.Brightness = 2
	light.Parent = pool
	local att = Instance.new("Attachment")
	att.Parent = pool
	local e = Instance.new("ParticleEmitter")
	e.Texture = "rbxasset://textures/particles/fire_main.dds"
	e.Color = ColorSequence.new(Color3.fromRGB(255, 160, 40), Color3.fromRGB(255, 60, 10))
	e.Size = NumberSequence.new(2.5, 0)
	e.Rate = 5
	e.Lifetime = NumberRange.new(1, 2)
	e.Speed = NumberRange.new(3, 6)
	e.LightEmission = 1
	e.Parent = att
end

local function crystalCluster(parent: Instance, pos: Vector3, pal: Palette)
	for i = 1, 3 do
		local h = rng:NextInteger(2, 5) * 4
		local c = brick(parent, { Size = Vector3.new(3, h, 3), CFrame = CFrame.new(pos + Vector3.new((i - 2) * 3, h / 2, rng:NextNumber(-2, 2))) * CFrame.Angles(0, 0, math.rad((i - 2) * 12)), Color = if i == 2 then pal.leaves else pal.leavesB, Material = Enum.Material.Neon })
		if i == 2 then
			local light = Instance.new("PointLight")
			light.Color = pal.leaves
			light.Range = 20
			light.Parent = c
		end
	end
end

-- Prop on the canyon floor (sparse, small) or up on the plateau (trees).
local function floorProp(zoneId: string, parent: Instance, pos: Vector3, pal: Palette)
	local roll = rng:NextNumber()
	if zoneId == "Volcano" then
		if roll < 0.5 then
			lavaTile(parent, pos)
		else
			blockRock(parent, pos, pal)
		end
	elseif zoneId == "Tundra" then
		if roll < 0.5 then
			iceSpike(parent, pos, 0.7)
		else
			blockRock(parent, pos, pal)
		end
	elseif zoneId == "Cosmos" then
		crystalCluster(parent, pos, pal)
	elseif roll < 0.35 then
		blockTree(parent, pos, 0.8, pal)
	elseif roll < 0.6 then
		bush(parent, pos, pal)
	elseif roll < 0.8 then
		blockRock(parent, pos, pal)
	else
		grassTuft(parent, pos, pal)
	end
end

local function plateauProp(zoneId: string, parent: Instance, pos: Vector3, pal: Palette)
	if zoneId == "Savanna" then
		flatTree(parent, pos, rng:NextNumber(0.9, 1.3), pal)
	elseif zoneId == "Tundra" and rng:NextNumber() < 0.4 then
		iceSpike(parent, pos, 1.3)
	elseif zoneId == "Cosmos" then
		crystalCluster(parent, pos, pal)
	elseif zoneId == "Volcano" and rng:NextNumber() < 0.4 then
		lavaTile(parent, pos)
	else
		blockTree(parent, pos, rng:NextNumber(1, 1.5), pal)
	end
end

---------------------------------------------------------------- sections

local function buildTeeIsland()
	local tee = folder("TeeIsland", mapFolder)
	local o = Config.TEE_ORIGIN
	local pal = PALETTES.Meadow
	-- checkerboard island top (8 x 5 tiles of 30 studs)
	local T = 30
	for ix = 0, 7 do
		for iz = 0, 4 do
			brick(tee, {
				Name = "IslandTile",
				Size = Vector3.new(T, 8, T),
				Position = Vector3.new(-120 + T * (ix + 0.5), o.Y - 4, -30 + T * (iz + 0.5)),
				Color = if (ix + iz) % 2 == 0 then pal.floorA else pal.floorB,
			})
		end
	end
	-- dirt skirt under the island
	brick(tee, { Name = "Skirt", Size = Vector3.new(244, 30, 154), Position = Vector3.new(0, o.Y - 23, 45), Color = pal.wallA })
	-- fence along the back edge
	for x = -116, 116, 8 do
		brick(tee, { Size = Vector3.new(1.5, 5, 1.5), Position = Vector3.new(x, o.Y + 2.5, 118), Color = Color3.fromRGB(200, 150, 90) })
	end
	brick(tee, { Size = Vector3.new(236, 1.2, 1), Position = Vector3.new(0, o.Y + 3.8, 118), Color = Color3.fromRGB(200, 150, 90) })
	-- start line where the canyon begins
	deco(tee, { Size = Vector3.new(240, 0.3, 2), Position = Vector3.new(0, o.Y + 0.15, -29), Color = Color3.new(1, 1, 1), Material = Enum.Material.Neon, CastShadow = false })

	for i, x in Config.TEE_MATS do
		local mat = brick(tee, { Name = "TeeMat" .. i, Size = Vector3.new(12, 0.4, 12), Position = Vector3.new(x, o.Y + 0.2, 0), Color = Color3.fromRGB(255, 170, 40) })
		deco(tee, { Shape = Enum.PartType.Cylinder, Size = Vector3.new(0.6, 0.25, 0.25), CFrame = CFrame.new(x, o.Y + 0.7, -3) * CFrame.Angles(0, 0, math.rad(90)), Color = Color3.new(1, 1, 1), Material = Enum.Material.SmoothPlastic })
		billboard(mat, "TEE " .. i, Color3.new(1, 1, 1), UDim2.fromOffset(90, 30), Vector3.new(0, 5, 0), 120)
	end

	local spawn = Instance.new("SpawnLocation")
	spawn.Name = "Spawn"
	spawn.Anchored = true
	spawn.Size = Vector3.new(14, 1, 14)
	spawn.Position = Vector3.new(0, o.Y + 0.5, 50)
	spawn.Color = Color3.fromRGB(255, 220, 80)
	spawn.Material = Enum.Material.Neon
	spawn.Duration = 0
	spawn.Parent = tee

	-- a few blocky trees around the island
	for _, p in { Vector3.new(-100, o.Y, 95), Vector3.new(100, o.Y, 95), Vector3.new(-105, o.Y, 10), Vector3.new(60, o.Y, 105) } do
		blockTree(tee, p, 1, pal)
	end

	-- title sign
	for _, x in { -14, 14 } do
		brick(tee, { Size = Vector3.new(2, 18, 2), Position = Vector3.new(x, o.Y + 9, 110), Color = Color3.fromRGB(150, 100, 60) })
	end
	local board = brick(tee, { Name = "TitleBoard", Size = Vector3.new(34, 10, 1), Position = Vector3.new(0, o.Y + 15, 110), Color = Color3.fromRGB(40, 160, 70) })
	surfaceSign(board, Enum.NormalId.Front, "<b>GOLF FEED FRENZY</b>\n<font size=\"30\">Hit far. Feed animals. Get rich.</font>", Color3.fromRGB(255, 240, 120))
end

local function buildFairway()
	local fairway = folder("Fairway", mapFolder)
	local W = Config.FAIRWAY_WIDTH
	local cols = math.max(1, math.floor(W / TILE + 0.5))
	local tile = W / cols
	local floorF = folder("Floor", fairway)
	local wallF = folder("Walls", fairway)
	local propF = folder("Props", fairway)
	local START = 30 -- canyon begins just past the tee island edge

	-- checkerboard canyon floor
	local row = 0
	local d = START
	while d < Config.MAX_VISUAL_DISTANCE do
		local zone = Config.zoneAt(d + tile / 2)
		local pal = PALETTES[zone.id]
		for c = 0, cols - 1 do
			local center = Config.fairwayPoint(d + tile / 2, -W / 2 + tile * (c + 0.5))
			brick(floorF, {
				Size = Vector3.new(tile, 6, tile),
				Position = center - Vector3.new(0, 3, 0),
				Color = if (row + c) % 2 == 0 then pal.floorA else pal.floorB,
			})
		end
		d += tile
		row += 1
	end

	-- canyon walls with grassy caps and drips, one segment per tile
	d = START
	row = 0
	while d < Config.MAX_VISUAL_DISTANCE do
		local zone = Config.zoneAt(d + tile / 2)
		local pal = PALETTES[zone.id]
		for _, side in { -1, 1 } do
			local h = PLATEAU_Y + rng:NextInteger(0, 3) * 4
			local center = Config.fairwayPoint(d + tile / 2, side * (W / 2 + WALL_THICK / 2))
			brick(wallF, {
				Size = Vector3.new(WALL_THICK, h + 6, tile),
				Position = center + Vector3.new(0, (h + 6) / 2 - 6, 0),
				Color = if row % 2 == 0 then pal.wallA else pal.wallB,
			})
			-- grass cap overhanging the canyon edge
			local capColor = if (row + (if side > 0 then 1 else 0)) % 2 == 0 then pal.cap else pal.capB
			brick(wallF, {
				Size = Vector3.new(WALL_THICK + 4, 4, tile),
				Position = Config.fairwayPoint(d + tile / 2, side * (W / 2 + WALL_THICK / 2 - 2)) + Vector3.new(0, h + 2, 0),
				Color = capColor,
				Material = if pal.dripNeon then Enum.Material.Neon else Enum.Material.Plastic,
			})
			-- drips hanging down the inner wall face
			local drips = rng:NextInteger(1, 3)
			for k = 1, drips do
				local len = rng:NextInteger(1, 4) * 4
				local along = d + tile * (k / (drips + 1))
				brick(wallF, {
					Size = Vector3.new(2, len, rng:NextInteger(1, 2) * 4),
					Position = Config.fairwayPoint(along, side * (W / 2 - 1)) + Vector3.new(0, h - len / 2, 0),
					Color = pal.drip,
					Material = if pal.dripNeon then Enum.Material.Neon else Enum.Material.Plastic,
					CanCollide = false,
				})
			end
			-- occasional block step for a jagged skyline
			if rng:NextNumber() < 0.3 then
				brick(wallF, {
					Size = Vector3.new(8, 4, tile * 0.5),
					Position = Config.fairwayPoint(d + tile * 0.5, side * (W / 2 + WALL_THICK - 4)) + Vector3.new(0, h + 6, 0),
					Color = pal.cap,
				})
			end
		end
		d += tile
		row += 1
	end

	-- plateau land above the canyon + trees visible from below
	for _, zone in Config.ZONES do
		local pal = PALETTES[zone.id]
		local zStart = math.max(zone.startDist, START)
		local length = zone.endDist - zStart
		local segs = math.ceil(length / 2000)
		local segLen = length / segs
		for s = 0, segs - 1 do
			local mid = zStart + s * segLen + segLen / 2
			for _, side in { -1, 1 } do
				brick(fairway, {
					Name = "Plateau",
					Size = Vector3.new(420, 6, segLen + 0.05),
					Position = Config.fairwayPoint(mid, side * (W / 2 + WALL_THICK + 210)) + Vector3.new(0, PLATEAU_Y - 3, 0),
					Color = pal.cap,
					Material = Enum.Material.Plastic,
				})
			end
		end
		local zf = folder(zone.id, propF)
		for _ = 1, math.floor(length / 30) do
			local side = if rng:NextNumber() < 0.5 then -1 else 1
			local lateral = side * rng:NextNumber(W / 2 + WALL_THICK + 8, W / 2 + WALL_THICK + 160)
			plateauProp(zone.id, zf, Config.fairwayPoint(rng:NextNumber(zStart, zone.endDist), lateral) + Vector3.new(0, PLATEAU_Y, 0), pal)
		end
		for _ = 1, math.floor(length / 90) do
			local lateral = rng:NextNumber(-W / 2 + 10, W / 2 - 10)
			floorProp(zone.id, zf, Config.fairwayPoint(rng:NextNumber(zStart + 20, zone.endDist - 20), lateral), pal)
		end

		-- zone gateway: glowing line + banner across the canyon
		if zone.startDist > 0 then
			local gate = Config.fairwayPoint(zone.startDist, 0)
			deco(zf, { Size = Vector3.new(W, 0.3, 3), Position = gate + Vector3.new(0, 0.15, 0), Color = pal.line, Material = Enum.Material.Neon, CastShadow = false })
			local glow = deco(zf, { Size = Vector3.new(W, 0.2, 10), Position = gate + Vector3.new(0, 0.1, 0), Color = pal.line, Material = Enum.Material.Neon, Transparency = 0.7, CastShadow = false })
			local light = Instance.new("SurfaceLight")
			light.Face = Enum.NormalId.Top
			light.Color = pal.line
			light.Range = 14
			light.Brightness = 2
			light.Parent = glow
			local beam = brick(zf, { Name = "GateBeam", Size = Vector3.new(W + WALL_THICK * 2, 8, 4), Position = gate + Vector3.new(0, PLATEAU_Y + 22, 0), Color = pal.wallA, CanCollide = false })
			for _, side in { -1, 1 } do
				brick(zf, { Size = Vector3.new(6, 26, 6), Position = gate + Vector3.new(side * (W / 2 + WALL_THICK / 2), PLATEAU_Y + 13, 0), Color = pal.wallB })
			end
			surfaceSign(beam, Enum.NormalId.Back, string.format("<b>%s</b>  •  %sm", string.upper(zone.name), Config.format(zone.startDist)), Color3.new(1, 1, 1), nil, 8)
			surfaceSign(beam, Enum.NormalId.Front, string.format("<b>%s</b>", string.upper(zone.name)), Color3.new(1, 1, 1), nil, 8)
		end
	end

	-- distance markers
	local markers = folder("Markers", fairway)
	local step = 100
	d = step
	while d < Config.MAX_VISUAL_DISTANCE do
		local big = d % 500 == 0
		local zone = Config.zoneAt(d)
		if big then
			deco(markers, { Size = Vector3.new(W, 0.15, 1.5), Position = Config.fairwayPoint(d, 0) + Vector3.new(0, 0.08, 0), Color = Color3.new(1, 1, 1), Material = Enum.Material.SmoothPlastic, Transparency = 0.2, CastShadow = false })
			for _, side in { -1, 1 } do
				local sign = brick(markers, { Size = Vector3.new(2, 10, 12), Position = Config.fairwayPoint(d, side * (W / 2 - 1)) + Vector3.new(0, 18, 0), Color = PALETTES[zone.id].wallB })
				billboard(sign, Config.format(d) .. " m", Color3.new(1, 1, 1), UDim2.fromOffset(160, 50), Vector3.new(0, 9, 0), 900)
			end
		else
			deco(markers, { Size = Vector3.new(W, 0.12, 0.6), Position = Config.fairwayPoint(d, 0) + Vector3.new(0, 0.06, 0), Color = Color3.new(1, 1, 1), Material = Enum.Material.SmoothPlastic, Transparency = 0.6, CastShadow = false })
		end
		d += step
	end

	-- world's end
	local endPos = Config.fairwayPoint(Config.MAX_VISUAL_DISTANCE, 0)
	local portal = deco(fairway, { Name = "WorldsEnd", Size = Vector3.new(W + WALL_THICK * 2, 200, 4), Position = endPos + Vector3.new(0, 100, -10), Color = Color3.fromRGB(150, 80, 255), Material = Enum.Material.ForceField, Transparency = 0.2 })
	surfaceSign(portal, Enum.NormalId.Back, "<b>WORLD'S END</b>\nShots beyond this still count!", Color3.new(1, 1, 1), nil, 3)
end

local function buildTraining()
	local tf = folder("TrainingGrounds", mapFolder)
	local o = Config.TRAINING_ORIGIN
	brick(tf, { Name = "Platform", Size = Vector3.new(80, 8, 220), Position = o - Vector3.new(0, 4, 0), Color = Color3.fromRGB(110, 200, 255) })
	brick(tf, { Name = "Bridge", Size = Vector3.new(36, 2, 20), Position = Vector3.new(135, o.Y - 1, 60), Color = Color3.fromRGB(200, 150, 90) })
	local sign = block(tf, { Name = "Sign", Size = Vector3.new(30, 8, 1), Position = Vector3.new(o.X + 39, o.Y + 10, o.Z), Orientation = Vector3.new(0, 90, 0), Color = Color3.fromRGB(40, 30, 60), Material = Enum.Material.SmoothPlastic })
	surfaceSign(sign, Enum.NormalId.Back, "<b>TRAINING GROUNDS</b>\nStand on a pad & train your POWER", Color3.fromRGB(255, 220, 120))

	for i, pad in Config.PADS do
		local pos = Config.padPosition(i)
		local base = block(tf, { Name = "Pad_" .. pad.id, Shape = Enum.PartType.Cylinder, Size = Vector3.new(1, Config.PAD_RADIUS * 2, Config.PAD_RADIUS * 2), CFrame = CFrame.new(pos + Vector3.new(0, 0.5, 0)) * CFrame.Angles(0, 0, math.rad(90)), Color = pad.color, Material = pad.material })
		base:SetAttribute("PadIndex", i)
		deco(tf, { Shape = Enum.PartType.Cylinder, Size = Vector3.new(1.1, Config.PAD_RADIUS * 2 + 1.5, Config.PAD_RADIUS * 2 + 1.5), CFrame = base.CFrame - Vector3.new(0, 0.05, 0), Color = pad.color:Lerp(Color3.new(1, 1, 1), 0.4), Material = Enum.Material.Neon })

		-- training dummy: a post with a big target disc to "drive" balls into
		local post = deco(tf, { Size = Vector3.new(1.2, 10, 1.2), Position = pos + Vector3.new(-Config.PAD_RADIUS + 3, 6, 0), Color = Color3.fromRGB(80, 60, 40), Material = Enum.Material.Wood, CanCollide = true })
		local target = deco(tf, { Shape = Enum.PartType.Cylinder, Size = Vector3.new(0.6, 8, 8), CFrame = CFrame.new(post.Position + Vector3.new(0.8, 3, 0)), Color = pad.color, Material = if i >= 4 then Enum.Material.Neon else pad.material })
		deco(tf, { Shape = Enum.PartType.Cylinder, Size = Vector3.new(0.7, 4, 4), CFrame = target.CFrame, Color = Color3.new(1, 1, 1), Material = Enum.Material.SmoothPlastic })
		deco(tf, { Shape = Enum.PartType.Cylinder, Size = Vector3.new(0.8, 1.5, 1.5), CFrame = target.CFrame, Color = Color3.fromRGB(230, 40, 40), Material = Enum.Material.Neon })

		if i >= 3 then
			local att = Instance.new("Attachment")
			att.Position = Vector3.new(0.5, 0, 0)
			att.Parent = base
			local e = Instance.new("ParticleEmitter")
			e.Texture = "rbxasset://textures/particles/sparkles_main.dds"
			e.Color = ColorSequence.new(pad.color)
			e.Size = NumberSequence.new(0.6, 0)
			e.Rate = 8 * i
			e.Lifetime = NumberRange.new(1, 2)
			e.Speed = NumberRange.new(2, 5)
			e.SpreadAngle = Vector2.new(40, 40)
			e.EmissionDirection = Enum.NormalId.Right
			e.LightEmission = 1
			e.Parent = att
		end

		billboard(base, string.format("<b>%s</b>\n+%s Power / click\n<font color=\"#ffd76a\">Requires %s Power</font>", pad.name, Config.format(pad.gain), Config.format(pad.requiredPower)), Color3.new(1, 1, 1), UDim2.fromOffset(220, 90), Vector3.new(0, 9, 0), 250)
	end
end

local function buildShop()
	local sf = folder("ClubShop", mapFolder)
	local p = Config.SHOP_POSITION
	local counter = block(sf, { Name = "Counter", Size = Vector3.new(18, 4, 6), Position = p + Vector3.new(0, 2, 0), Color = Color3.fromRGB(140, 95, 55), Material = Enum.Material.WoodPlanks })
	for _, x in { -8, 8 } do
		block(sf, { Size = Vector3.new(1.2, 14, 1.2), Position = p + Vector3.new(x, 7, 4), Color = Color3.fromRGB(110, 75, 45), Material = Enum.Material.Wood })
		block(sf, { Size = Vector3.new(1.2, 14, 1.2), Position = p + Vector3.new(x, 7, -2), Color = Color3.fromRGB(110, 75, 45), Material = Enum.Material.Wood })
	end
	for i = 0, 5 do
		block(sf, { Size = Vector3.new(3.4, 0.6, 10), Position = p + Vector3.new(-8.5 + i * 3.4, 14.2, 1), Color = if i % 2 == 0 then Color3.fromRGB(230, 60, 60) else Color3.new(1, 1, 1), Material = Enum.Material.Fabric })
	end
	local sign = block(sf, { Name = "Sign", Size = Vector3.new(16, 4, 0.6), Position = p + Vector3.new(0, 16.8, -3.5), Color = Color3.fromRGB(30, 30, 40), Material = Enum.Material.SmoothPlastic })
	surfaceSign(sign, Enum.NormalId.Front, "<b>CLUB SHOP</b>", Color3.fromRGB(255, 215, 80))
	-- display clubs (golden rack)
	for i = 0, 6 do
		deco(sf, { Size = Vector3.new(0.25, 4, 0.25), CFrame = CFrame.new(p + Vector3.new(-6 + i * 2, 6, 3)) * CFrame.Angles(0, 0, math.rad(10)), Color = Color3.fromRGB(200, 200, 210), Material = Enum.Material.Metal })
	end

	local prompt = Instance.new("ProximityPrompt")
	prompt.Name = "ShopPrompt"
	prompt.ActionText = "Open Club Shop"
	prompt.ObjectText = "Club Shop"
	prompt.HoldDuration = 0
	prompt.MaxActivationDistance = 14
	prompt.RequiresLineOfSight = false
	prompt.Parent = counter
	return prompt
end

local function buildLighting()
	for _, child in Lighting:GetChildren() do
		if child:IsA("PostEffect") or child:IsA("Atmosphere") or child:IsA("Sky") then
			child:Destroy()
		end
	end
	Lighting.Ambient = Color3.fromRGB(70, 70, 80)
	Lighting.OutdoorAmbient = Color3.fromRGB(140, 140, 150)
	Lighting.EnvironmentDiffuseScale = 0.6
	Lighting.EnvironmentSpecularScale = 0.6

	local sky = Instance.new("Sky")
	sky.StarCount = 6000
	sky.Parent = Lighting

	local atmosphere = Instance.new("Atmosphere")
	atmosphere.Density = 0.15
	atmosphere.Offset = 0.1
	atmosphere.Color = Config.ZONES[1].fog
	atmosphere.Decay = Color3.fromRGB(110, 140, 180)
	atmosphere.Glare = 0.3
	atmosphere.Haze = 0.6
	atmosphere.Parent = Lighting

	local bloom = Instance.new("BloomEffect")
	bloom.Intensity = 0.8
	bloom.Size = 30
	bloom.Threshold = 1.6
	bloom.Parent = Lighting

	local cc = Instance.new("ColorCorrectionEffect")
	cc.Name = "ZoneTint"
	cc.Saturation = 0.3
	cc.Contrast = 0.05
	cc.Parent = Lighting

	local rays = Instance.new("SunRaysEffect")
	rays.Intensity = 0.06
	rays.Spread = 0.6
	rays.Parent = Lighting
end

-- Returns the shop ProximityPrompt.
function MapBuilder.build(): ProximityPrompt
	local old = workspace:FindFirstChild("Map")
	if old then
		old:Destroy()
	end
	mapFolder = Instance.new("Folder")
	mapFolder.Name = "Map"
	mapFolder.Parent = workspace

	buildLighting()
	buildTeeIsland()
	buildFairway()
	buildTraining()
	local prompt = buildShop()

	-- a safety floor far below in case someone falls off
	local kill = Instance.new("Part")
	kill.Name = "Void"
	kill.Anchored = true
	kill.CanCollide = false
	kill.Transparency = 1
	kill.Size = Vector3.new(2048, 2, 2048)
	kill.Position = Vector3.new(0, -80, 0)
	kill.Parent = mapFolder

	return prompt
end

return MapBuilder
