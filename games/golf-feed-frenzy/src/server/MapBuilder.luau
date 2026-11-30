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

---------------------------------------------------------------- props per biome

local function tree(parent: Instance, pos: Vector3, scale: number)
	deco(parent, { Shape = Enum.PartType.Cylinder, Size = Vector3.new(10 * scale, 2 * scale, 2 * scale), CFrame = CFrame.new(pos + Vector3.new(0, 5 * scale, 0)) * CFrame.Angles(0, 0, math.rad(90)), Color = Color3.fromRGB(110, 75, 45), Material = Enum.Material.Wood, CanCollide = true })
	for i = 1, 3 do
		deco(parent, { Shape = Enum.PartType.Ball, Size = Vector3.one * (9 - i) * scale, Position = pos + Vector3.new(rng:NextNumber(-2, 2) * scale, (9 + i * 2) * scale, rng:NextNumber(-2, 2) * scale), Color = Color3.fromRGB(60 + i * 15, 160 + i * 10, 60), Material = Enum.Material.Grass })
	end
end

local function flowers(parent: Instance, pos: Vector3)
	local colors = { Color3.fromRGB(255, 90, 120), Color3.fromRGB(255, 230, 80), Color3.fromRGB(200, 120, 255), Color3.fromRGB(255, 255, 255) }
	for _ = 1, 6 do
		deco(parent, { Shape = Enum.PartType.Ball, Size = Vector3.one * 1.2, Position = pos + Vector3.new(rng:NextNumber(-6, 6), 0.6, rng:NextNumber(-6, 6)), Color = colors[rng:NextInteger(1, #colors)], Material = Enum.Material.SmoothPlastic, CastShadow = false })
	end
end

local function acacia(parent: Instance, pos: Vector3, scale: number)
	deco(parent, { Size = Vector3.new(1.6, 14, 1.6) * scale, CFrame = CFrame.new(pos + Vector3.new(0, 7 * scale, 0)) * CFrame.Angles(0, 0, math.rad(8)), Color = Color3.fromRGB(120, 85, 50), Material = Enum.Material.Wood, CanCollide = true })
	deco(parent, { Shape = Enum.PartType.Cylinder, Size = Vector3.new(2.5, 22, 22) * scale, CFrame = CFrame.new(pos + Vector3.new(1, 15 * scale, 0)) * CFrame.Angles(0, 0, math.rad(90)), Color = Color3.fromRGB(110, 150, 60), Material = Enum.Material.Grass })
end

local function rock(parent: Instance, pos: Vector3, scale: number, color: Color3, material: Enum.Material)
	deco(parent, { Size = Vector3.new(rng:NextNumber(4, 9), rng:NextNumber(3, 7), rng:NextNumber(4, 9)) * scale, CFrame = CFrame.new(pos) * CFrame.Angles(rng:NextNumber(0, 0.5), rng:NextNumber(0, 6), rng:NextNumber(0, 0.5)), Color = color, Material = material, CanCollide = true })
end

local function pine(parent: Instance, pos: Vector3, scale: number)
	deco(parent, { Size = Vector3.new(1.5, 6, 1.5) * scale, Position = pos + Vector3.new(0, 3 * scale, 0), Color = Color3.fromRGB(90, 60, 40), Material = Enum.Material.Wood, CanCollide = true })
	for i = 0, 3 do
		local w = (10 - i * 2.2) * scale
		deco(parent, { Size = Vector3.new(w, 3 * scale, w), CFrame = CFrame.new(pos + Vector3.new(0, (6 + i * 3) * scale, 0)) * CFrame.Angles(0, math.rad(i * 20), 0), Color = Color3.fromRGB(40, 90, 70), Material = Enum.Material.Grass })
		deco(parent, { Size = Vector3.new(w * 0.9, 0.6 * scale, w * 0.9), CFrame = CFrame.new(pos + Vector3.new(0, (7.6 + i * 3) * scale, 0)) * CFrame.Angles(0, math.rad(i * 20), 0), Color = Color3.fromRGB(245, 250, 255), Material = Enum.Material.Snow })
	end
end

local function iceSpike(parent: Instance, pos: Vector3, scale: number)
	local h = rng:NextNumber(10, 25) * scale
	deco(parent, { Size = Vector3.new(3 * scale, h, 3 * scale), CFrame = CFrame.new(pos + Vector3.new(0, h / 2 - 1, 0)) * CFrame.Angles(rng:NextNumber(-0.25, 0.25), rng:NextNumber(0, 6), rng:NextNumber(-0.25, 0.25)), Color = Color3.fromRGB(160, 215, 255), Material = Enum.Material.Ice, Transparency = 0.15, CanCollide = true })
end

local function lavaPool(parent: Instance, pos: Vector3, scale: number)
	local size = rng:NextNumber(14, 30) * scale
	local pool = deco(parent, { Shape = Enum.PartType.Cylinder, Size = Vector3.new(0.4, size, size), CFrame = CFrame.new(pos + Vector3.new(0, 0.1, 0)) * CFrame.Angles(0, 0, math.rad(90)), Color = Color3.fromRGB(255, 100, 20), Material = Enum.Material.Neon, CastShadow = false })
	local light = Instance.new("PointLight")
	light.Color = Color3.fromRGB(255, 120, 40)
	light.Range = 30
	light.Brightness = 2
	light.Parent = pool
	local att = Instance.new("Attachment")
	att.Parent = pool
	local smoke = Instance.new("ParticleEmitter")
	smoke.Texture = "rbxasset://textures/particles/fire_main.dds"
	smoke.Color = ColorSequence.new(Color3.fromRGB(255, 160, 40), Color3.fromRGB(255, 60, 10))
	smoke.Size = NumberSequence.new(3, 0)
	smoke.Rate = 6
	smoke.Lifetime = NumberRange.new(1, 2)
	smoke.Speed = NumberRange.new(3, 6)
	smoke.LightEmission = 1
	smoke.Parent = att
end

local function crystal(parent: Instance, pos: Vector3, scale: number)
	local colors = { Color3.fromRGB(170, 90, 255), Color3.fromRGB(90, 220, 255), Color3.fromRGB(255, 120, 220) }
	local color = colors[rng:NextInteger(1, #colors)]
	for _ = 1, 3 do
		local h = rng:NextNumber(8, 20) * scale
		local c = deco(parent, { Size = Vector3.new(2.5 * scale, h, 2.5 * scale), CFrame = CFrame.new(pos + Vector3.new(rng:NextNumber(-3, 3), h / 2 - 1, rng:NextNumber(-3, 3))) * CFrame.Angles(rng:NextNumber(-0.4, 0.4), rng:NextNumber(0, 6), rng:NextNumber(-0.4, 0.4)), Color = color, Material = Enum.Material.Neon, CanCollide = true })
		if rng:NextNumber() < 0.3 then
			local light = Instance.new("PointLight")
			light.Color = color
			light.Range = 24
			light.Parent = c
		end
	end
end

local function floatingRock(parent: Instance, pos: Vector3, scale: number)
	local y = rng:NextNumber(40, 140)
	deco(parent, { Size = Vector3.new(rng:NextNumber(10, 24), rng:NextNumber(5, 10), rng:NextNumber(10, 24)) * scale, CFrame = CFrame.new(pos + Vector3.new(0, y, 0)) * CFrame.Angles(rng:NextNumber(-0.3, 0.3), rng:NextNumber(0, 6), 0), Color = Color3.fromRGB(60, 50, 90), Material = Enum.Material.Slate })
	deco(parent, { Shape = Enum.PartType.Ball, Size = Vector3.one * 2, Position = pos + Vector3.new(0, y + 6, 0), Color = Color3.fromRGB(255, 255, 200), Material = Enum.Material.Neon, CastShadow = false })
end

local PROPS: { [string]: (Instance, Vector3, boolean) -> () } = {
	Meadow = function(parent, pos, side)
		if side and rng:NextNumber() < 0.6 then
			tree(parent, pos, rng:NextNumber(0.9, 1.5))
		else
			flowers(parent, pos)
		end
	end,
	Savanna = function(parent, pos, side)
		if side and rng:NextNumber() < 0.5 then
			acacia(parent, pos, rng:NextNumber(0.9, 1.4))
		else
			rock(parent, pos, 1, Color3.fromRGB(180, 140, 90), Enum.Material.Sandstone)
		end
	end,
	Tundra = function(parent, pos, side)
		if side and rng:NextNumber() < 0.6 then
			pine(parent, pos, rng:NextNumber(1, 1.8))
		else
			iceSpike(parent, pos, rng:NextNumber(0.7, 1.3))
		end
	end,
	Volcano = function(parent, pos, side)
		if rng:NextNumber() < 0.5 then
			lavaPool(parent, pos, rng:NextNumber(0.8, 1.4))
		else
			rock(parent, pos, if side then 2.5 else 1.4, Color3.fromRGB(40, 35, 35), Enum.Material.Basalt)
		end
	end,
	Cosmos = function(parent, pos, side)
		if side or rng:NextNumber() < 0.5 then
			crystal(parent, pos, rng:NextNumber(1, 2))
		else
			floatingRock(parent, pos, rng:NextNumber(0.8, 1.6))
		end
	end,
}

---------------------------------------------------------------- sections

local function buildTeeIsland()
	local tee = folder("TeeIsland", mapFolder)
	local o = Config.TEE_ORIGIN
	block(tee, { Name = "Island", Size = Vector3.new(240, 8, 150), Position = Vector3.new(0, o.Y - 4, 45), Color = Color3.fromRGB(80, 175, 70), Material = Enum.Material.Grass })
	-- cliff trim
	block(tee, { Name = "Trim", Size = Vector3.new(244, 3, 154), Position = Vector3.new(0, o.Y - 9, 45), Color = Color3.fromRGB(120, 95, 70), Material = Enum.Material.Ground })

	for i, x in Config.TEE_MATS do
		local mat = block(tee, { Name = "TeeMat" .. i, Size = Vector3.new(12, 0.4, 12), Position = Vector3.new(x, o.Y + 0.2, 0), Color = Color3.fromRGB(45, 130, 55), Material = Enum.Material.Fabric })
		deco(tee, { Shape = Enum.PartType.Cylinder, Size = Vector3.new(0.6, 0.25, 0.25), CFrame = CFrame.new(x, o.Y + 0.7, -3) * CFrame.Angles(0, 0, math.rad(90)), Color = Color3.new(1, 1, 1), Material = Enum.Material.SmoothPlastic })
		deco(tee, { Size = Vector3.new(12.4, 0.42, 0.4), Position = Vector3.new(x, o.Y + 0.21, -6), Color = Color3.new(1, 1, 1), Material = Enum.Material.SmoothPlastic })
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

	-- title sign
	for _, x in { -14, 14 } do
		block(tee, { Size = Vector3.new(1.5, 18, 1.5), Position = Vector3.new(x, o.Y + 9, 110), Color = Color3.fromRGB(120, 85, 55), Material = Enum.Material.Wood })
	end
	local board = block(tee, { Name = "TitleBoard", Size = Vector3.new(34, 10, 1), Position = Vector3.new(0, o.Y + 15, 110), Color = Color3.fromRGB(40, 120, 60), Material = Enum.Material.SmoothPlastic })
	surfaceSign(board, Enum.NormalId.Front, "<b>GOLF FEED FRENZY</b>\n<font size=\"30\">Hit far. Feed animals. Get rich.</font>", Color3.fromRGB(255, 240, 120))
end

local function buildFairway()
	local fairway = folder("Fairway", mapFolder)
	local W = Config.FAIRWAY_WIDTH
	local SIDE = 500
	local maxSeg = 2000

	for zi, zone in Config.ZONES do
		local zf = folder(zone.id, fairway)
		local length = zone.endDist - zone.startDist
		local segs = math.ceil(length / maxSeg)
		local segLen = length / segs
		for s = 0, segs - 1 do
			local zStart = zone.startDist + s * segLen
			local center = Config.fairwayPoint(zStart + segLen / 2, 0)
			block(zf, { Name = "Ground", Size = Vector3.new(W, 6, segLen + 0.05), Position = center - Vector3.new(0, 3, 0), Color = zone.ground, Material = zone.material })
			for _, side in { -1, 1 } do
				block(zf, {
					Name = "Rough",
					Size = Vector3.new(SIDE, 6, segLen + 0.05),
					Position = center + Vector3.new(side * (W / 2 + SIDE / 2), -2.6, 0),
					Color = zone.ground:Lerp(Color3.new(0, 0, 0), 0.25),
					Material = zone.material,
				})
			end
		end
		-- zone gateway
		if zi > 1 then
			local gate = Config.fairwayPoint(zone.startDist, 0)
			for _, side in { -1, 1 } do
				block(zf, { Name = "GatePillar", Size = Vector3.new(8, 60, 8), Position = gate + Vector3.new(side * (W / 2 + 4), 30, 0), Color = zone.ground:Lerp(Color3.new(1, 1, 1), 0.3), Material = Enum.Material.Marble })
			end
			local beam = block(zf, { Name = "GateBeam", Size = Vector3.new(W + 16, 10, 6), Position = gate + Vector3.new(0, 64, 0), Color = zone.ground:Lerp(Color3.new(1, 1, 1), 0.3), Material = Enum.Material.Marble, CanCollide = false })
			surfaceSign(beam, Enum.NormalId.Back, string.format("<b>%s</b>  •  %sm", string.upper(zone.name), Config.format(zone.startDist)), Color3.new(1, 1, 1), nil, 8)
			surfaceSign(beam, Enum.NormalId.Front, string.format("<b>%s</b>", string.upper(zone.name)), Color3.new(1, 1, 1), nil, 8)
			-- glowing line on the ground
			deco(zf, { Size = Vector3.new(W, 0.2, 3), Position = gate + Vector3.new(0, 0.1, 0), Color = zone.fog, Material = Enum.Material.Neon, CastShadow = false })
		end

		-- props on the sides (dense) and a few in the fairway (sparse)
		local propFn = PROPS[zone.id]
		local sideCount = math.floor(length / 45)
		for _ = 1, sideCount do
			local d = rng:NextNumber(zone.startDist + 10, zone.endDist - 10)
			local sideSign = if rng:NextNumber() < 0.5 then -1 else 1
			local lateral = sideSign * rng:NextNumber(W / 2 + 10, W / 2 + SIDE - 40)
			propFn(zf, Config.fairwayPoint(d, lateral), true)
		end
		local inCount = math.floor(length / 120)
		for _ = 1, inCount do
			local d = rng:NextNumber(zone.startDist + 30, zone.endDist - 30)
			local lateral = rng:NextNumber(-W / 2 + 25, W / 2 - 25)
			propFn(zf, Config.fairwayPoint(d, lateral), false)
		end
	end

	-- distance markers
	local markers = folder("Markers", fairway)
	local step = 100
	local d = step
	while d < Config.MAX_VISUAL_DISTANCE do
		local big = d % 500 == 0
		local zone = Config.zoneAt(d)
		deco(markers, { Size = Vector3.new(W, 0.15, if big then 2 else 0.8), Position = Config.fairwayPoint(d, 0) + Vector3.new(0, 0.08, 0), Color = Color3.new(1, 1, 1), Material = Enum.Material.SmoothPlastic, Transparency = if big then 0.1 else 0.5, CastShadow = false })
		if big then
			for _, side in { -1, 1 } do
				local pole = deco(markers, { Size = Vector3.new(0.8, 22, 0.8), Position = Config.fairwayPoint(d, side * (W / 2 - 4)) + Vector3.new(0, 11, 0), Color = Color3.new(1, 1, 1), Material = Enum.Material.SmoothPlastic, CanCollide = true })
				deco(markers, { Size = Vector3.new(6, 4, 0.3), Position = pole.Position + Vector3.new(-side * 3.4, 9, 0), Color = zone.fog, Material = Enum.Material.Neon, CastShadow = false })
				billboard(pole, Config.format(d) .. " m", Color3.new(1, 1, 1), UDim2.fromOffset(160, 50), Vector3.new(0, 15, 0), 900)
			end
		end
		d += step
	end

	-- world's end
	local endPos = Config.fairwayPoint(Config.MAX_VISUAL_DISTANCE, 0)
	local portal = deco(fairway, { Name = "WorldsEnd", Size = Vector3.new(W + 200, 400, 4), Position = endPos + Vector3.new(0, 200, -10), Color = Color3.fromRGB(150, 80, 255), Material = Enum.Material.ForceField, Transparency = 0.2 })
	surfaceSign(portal, Enum.NormalId.Back, "<b>WORLD'S END</b>\nShots beyond this still count!", Color3.new(1, 1, 1), nil, 1.5)
end

local function buildTraining()
	local tf = folder("TrainingGrounds", mapFolder)
	local o = Config.TRAINING_ORIGIN
	block(tf, { Name = "Platform", Size = Vector3.new(80, 8, 220), Position = o - Vector3.new(0, 4, 0), Color = Color3.fromRGB(95, 85, 120), Material = Enum.Material.Slate })
	block(tf, { Name = "Bridge", Size = Vector3.new(36, 2, 20), Position = Vector3.new(135, o.Y - 1, 40), Color = Color3.fromRGB(150, 110, 70), Material = Enum.Material.WoodPlanks })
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
	atmosphere.Density = 0.28
	atmosphere.Offset = 0.1
	atmosphere.Color = Config.ZONES[1].fog
	atmosphere.Decay = Color3.fromRGB(110, 140, 180)
	atmosphere.Glare = 0.3
	atmosphere.Haze = 1.2
	atmosphere.Parent = Lighting

	local bloom = Instance.new("BloomEffect")
	bloom.Intensity = 0.8
	bloom.Size = 30
	bloom.Threshold = 1.6
	bloom.Parent = Lighting

	local cc = Instance.new("ColorCorrectionEffect")
	cc.Name = "ZoneTint"
	cc.Saturation = 0.15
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
