--!strict
-- Rarity VFX library. Everything is built from primitives + Roblox built-in
-- particle textures, so it works without uploading any assets.
--
--   Effects.decorateClubHead(head, rarity)   (server) trails/particles/lights on a club
--   Effects.decorateBall(ball, rarity)       (client) flight visuals for a ball
--   Effects.playSwing(position, rarity)      (client) burst at impact
--   Effects.playLanding(position, rarity)    (client) the big landing show
--   Effects.playFeed(position)               (client) hearts when an animal is fed
--   Effects.shake(strength, duration)        (client) camera shake

local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")
local Debris = game:GetService("Debris")

local Rarities = require(script.Parent.Rarities)

local TEX = {
	sparkle = "rbxasset://textures/particles/sparkles_main.dds",
	fire = "rbxasset://textures/particles/fire_main.dds",
	smoke = "rbxasset://textures/particles/smoke_main.dds",
	shock = "rbxasset://textures/particles/explosion01_shockwave_main.dds",
	core = "rbxasset://textures/particles/explosion01_core_main.dds",
	implode = "rbxasset://textures/particles/explosion01_implosion_main.dds",
}

local Effects = {}
Effects.Textures = TEX

---------------------------------------------------------------- helpers

local function effectsFolder(): Instance
	local f = workspace:FindFirstChild("Effects")
	if not f then
		f = Instance.new("Folder")
		f.Name = "Effects"
		f.Parent = workspace
	end
	return f :: Instance
end

local function part(props: { [string]: any }): Part
	local p = Instance.new("Part")
	p.Anchored = true
	p.CanCollide = false
	p.CanQuery = false
	p.CanTouch = false
	p.CastShadow = false
	p.TopSurface = Enum.SurfaceType.Smooth
	p.BottomSurface = Enum.SurfaceType.Smooth
	p.Material = Enum.Material.Neon
	for k, v in props do
		(p :: any)[k] = v
	end
	if not props.Parent then
		p.Parent = effectsFolder()
	end
	return p
end

local function tween(inst: Instance, time: number, goal: { [string]: any }, style: Enum.EasingStyle?, dir: Enum.EasingDirection?)
	local t = TweenService:Create(inst, TweenInfo.new(time, style or Enum.EasingStyle.Quad, dir or Enum.EasingDirection.Out), goal)
	t:Play()
	return t
end

local function ns(a: number, b: number?): NumberSequence
	return NumberSequence.new(a, b or a)
end

local function emitter(parent: Instance, props: { [string]: any }): ParticleEmitter
	local e = Instance.new("ParticleEmitter")
	e.LightEmission = 1
	e.LightInfluence = 0
	e.Rate = 20
	e.Lifetime = NumberRange.new(0.5, 1)
	e.Speed = NumberRange.new(2, 5)
	e.SpreadAngle = Vector2.new(180, 180)
	e.Texture = TEX.sparkle
	for k, v in props do
		(e :: any)[k] = v
	end
	e.Parent = parent
	return e
end

-- Emit a one-shot burst at a world position.
local function burst(position: Vector3, count: number, props: { [string]: any }, life: number?)
	local holder = part({ Transparency = 1, Size = Vector3.one, Position = position })
	local att = Instance.new("Attachment")
	att.Parent = holder
	local e = emitter(att, props)
	e.Rate = 0
	e:Emit(count)
	Debris:AddItem(holder, life or 4)
	return holder
end

-- Flat expanding ring (shockwave).
local function ring(position: Vector3, color: Color3, fromSize: number, toSize: number, time: number, thickness: number?)
	local r = part({
		Shape = Enum.PartType.Cylinder,
		Size = Vector3.new(thickness or 0.4, fromSize, fromSize),
		CFrame = CFrame.new(position) * CFrame.Angles(0, 0, math.rad(90)),
		Color = color,
		Transparency = 0.1,
	})
	tween(r, time, { Size = Vector3.new(thickness or 0.4, toSize, toSize), Transparency = 1 })
	Debris:AddItem(r, time + 0.1)
	return r
end

local function sphere(position: Vector3, color: Color3, fromSize: number, toSize: number, time: number, material: Enum.Material?)
	local s = part({
		Shape = Enum.PartType.Ball,
		Size = Vector3.one * fromSize,
		Position = position,
		Color = color,
		Material = material or Enum.Material.Neon,
		Transparency = 0.15,
	})
	tween(s, time, { Size = Vector3.one * toSize, Transparency = 1 })
	Debris:AddItem(s, time + 0.1)
	return s
end

local function pillar(position: Vector3, color: Color3, height: number, width: number, time: number)
	local p = part({
		Shape = Enum.PartType.Cylinder,
		Size = Vector3.new(height, width, width),
		CFrame = CFrame.new(position + Vector3.new(0, height / 2, 0)) * CFrame.Angles(0, 0, math.rad(90)),
		Color = color,
		Transparency = 0.2,
	})
	tween(p, time, { Size = Vector3.new(height, 0.2, 0.2), Transparency = 1 }, Enum.EasingStyle.Quad, Enum.EasingDirection.In)
	Debris:AddItem(p, time + 0.1)
	return p
end

local function flashLight(position: Vector3, color: Color3, range: number, brightness: number, time: number)
	local holder = part({ Transparency = 1, Size = Vector3.one, Position = position + Vector3.new(0, 4, 0) })
	local light = Instance.new("PointLight")
	light.Color = color
	light.Range = range
	light.Brightness = brightness
	light.Shadows = false
	light.Parent = holder
	tween(light, time, { Brightness = 0 })
	Debris:AddItem(holder, time + 0.1)
end

-- Jagged lightning bolt from a to b made of neon segments.
local function lightning(a: Vector3, b: Vector3, color: Color3, width: number, time: number)
	local segments = 9
	local prev = a
	local rng = Random.new()
	for i = 1, segments do
		local alpha = i / segments
		local target = a:Lerp(b, alpha)
		if i < segments then
			local jitter = (b - a).Magnitude * 0.06
			target += Vector3.new(rng:NextNumber(-jitter, jitter), 0, rng:NextNumber(-jitter, jitter))
		end
		local len = (target - prev).Magnitude
		local seg = part({
			Size = Vector3.new(width, width, len),
			CFrame = CFrame.lookAt((prev + target) / 2, target),
			Color = color,
		})
		tween(seg, time, { Transparency = 1, Size = Vector3.new(0.05, 0.05, len) })
		Debris:AddItem(seg, time + 0.1)
		prev = target
	end
end

-- Spikes erupting from the ground in a circle.
local function spikes(position: Vector3, count: number, radius: number, height: number, color: Color3, material: Enum.Material, life: number)
	local rng = Random.new()
	for i = 1, count do
		local ang = (i / count) * math.pi * 2 + rng:NextNumber(-0.2, 0.2)
		local dist = radius * rng:NextNumber(0.3, 1)
		local h = height * rng:NextNumber(0.5, 1.2)
		local base = position + Vector3.new(math.cos(ang) * dist, 0, math.sin(ang) * dist)
		local tilt = CFrame.Angles(rng:NextNumber(-0.35, 0.35), ang, rng:NextNumber(-0.35, 0.35))
		local s = part({
			Size = Vector3.new(h * 0.25, 0.1, h * 0.25),
			CFrame = CFrame.new(base) * tilt,
			Color = color,
			Material = material,
			Transparency = 0.1,
		})
		local up = CFrame.new(base) * tilt * CFrame.new(0, h / 2, 0)
		tween(s, 0.25, { Size = Vector3.new(h * 0.25, h, h * 0.25), CFrame = up }, Enum.EasingStyle.Back)
		task.delay(life, function()
			if s.Parent then
				tween(s, 0.6, { Transparency = 1, Size = Vector3.new(0.1, h, 0.1) })
			end
		end)
		Debris:AddItem(s, life + 0.7)
	end
end

-- A spinning rune circle on the ground.
local function magicCircle(position: Vector3, color: Color3, radius: number, life: number)
	local center = part({ Transparency = 1, Size = Vector3.one, CFrame = CFrame.new(position + Vector3.new(0, 0.3, 0)) })
	local pieces = {}
	local runeCount = 16
	for i = 1, runeCount do
		local ang = (i / runeCount) * math.pi * 2
		local rune = part({
			Size = Vector3.new(radius * 0.32, 0.2, 1.2),
			Color = color,
			Transparency = 0.05,
		})
		table.insert(pieces, { p = rune, ang = ang, r = radius })
		local inner = part({
			Size = Vector3.new(1.6, 0.2, 1.6),
			Color = Color3.new(1, 1, 1),
			Transparency = 0.2,
		})
		table.insert(pieces, { p = inner, ang = ang + 0.2, r = radius * 0.55 })
	end
	local start = os.clock()
	local conn: RBXScriptConnection
	conn = RunService.Heartbeat:Connect(function()
		local t = os.clock() - start
		if t > life then
			conn:Disconnect()
			for _, piece in pieces do
				tween(piece.p, 0.5, { Transparency = 1 })
				Debris:AddItem(piece.p, 0.6)
			end
			center:Destroy()
			return
		end
		local grow = math.min(t / 0.35, 1)
		for idx, piece in pieces do
			local dirSign = if idx % 2 == 0 then -1 else 1
			local a = piece.ang + t * 1.6 * dirSign
			local r = piece.r * grow
			piece.p.CFrame = CFrame.new(position + Vector3.new(math.cos(a) * r, 0.3 + math.sin(t * 4 + idx) * 0.2, math.sin(a) * r))
				* CFrame.Angles(0, -a, 0)
		end
	end)
end

---------------------------------------------------------------- camera shake (client)

local shakeStrength = 0
local shakeUntil = 0
local shakeBound = false

function Effects.shake(strength: number, duration: number?)
	if not RunService:IsClient() or strength <= 0 then
		return
	end
	shakeStrength = math.max(shakeStrength, strength)
	shakeUntil = math.max(shakeUntil, os.clock() + (duration or 0.6))
	if not shakeBound then
		shakeBound = true
		RunService:BindToRenderStep("GolfShake", Enum.RenderPriority.Camera.Value + 2, function()
			local now = os.clock()
			if now > shakeUntil then
				shakeStrength = 0
				return
			end
			local k = shakeStrength * ((shakeUntil - now) / 0.6)
			local cam = workspace.CurrentCamera
			cam.CFrame *= CFrame.Angles(
				math.rad((math.random() - 0.5) * k * 2),
				math.rad((math.random() - 0.5) * k * 2),
				0
			) + Vector3.new((math.random() - 0.5) * k, (math.random() - 0.5) * k, 0)
		end)
	end
end

---------------------------------------------------------------- club head (server)

function Effects.decorateClubHead(head: BasePart, rarityId: string)
	local r = Rarities.get(rarityId)
	local a0 = Instance.new("Attachment")
	a0.Name = "TrailTop"
	a0.Position = Vector3.new(0, 0.35, 0)
	a0.Parent = head
	local a1 = Instance.new("Attachment")
	a1.Name = "TrailBottom"
	a1.Position = Vector3.new(0, -0.35, 0)
	a1.Parent = head

	local trail = Instance.new("Trail")
	trail.Attachment0 = a0
	trail.Attachment1 = a1
	trail.Lifetime = 0.25 + r.order * 0.05
	trail.Color = Rarities.sequence(rarityId)
	trail.Transparency = NumberSequence.new(0.2, 1)
	trail.LightEmission = if r.order >= 3 then 1 else 0
	trail.FaceCamera = true
	trail.Parent = head

	if r.glow > 0 then
		local light = Instance.new("PointLight")
		light.Color = r.color
		light.Range = 4 + r.glow * 2
		light.Brightness = 0.5 + r.glow * 0.4
		light.Parent = head
	end

	local center = Instance.new("Attachment")
	center.Name = "FX"
	center.Parent = head

	if rarityId == "Uncommon" then
		emitter(center, { Color = ColorSequence.new(r.color), Size = ns(0.15, 0), Rate = 6, Speed = NumberRange.new(0.5, 1), LightEmission = 0.3 })
	elseif rarityId == "Rare" then
		emitter(center, { Color = ColorSequence.new(r.secondary, r.color), Size = ns(0.2, 0), Rate = 12, Speed = NumberRange.new(0.3, 1), Acceleration = Vector3.new(0, -2, 0) })
	elseif rarityId == "Epic" then
		emitter(center, { Color = ColorSequence.new(r.color, r.secondary), Size = ns(0.3, 0), Rate = 18, Speed = NumberRange.new(0.5, 1.5), RotSpeed = NumberRange.new(-180, 180) })
	elseif rarityId == "Legendary" then
		emitter(center, { Color = ColorSequence.new(r.color, r.secondary), Size = ns(0.35, 0), Rate = 25, Speed = NumberRange.new(1, 3) })
		emitter(center, { Color = ColorSequence.new(Color3.new(1, 1, 0.7)), Size = ns(0.1, 0), Rate = 40, Lifetime = NumberRange.new(0.08, 0.15), Speed = NumberRange.new(6, 10) })
	elseif rarityId == "Mythic" then
		emitter(center, {
			Texture = TEX.fire,
			Color = ColorSequence.new(r.secondary, r.color),
			Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.6), NumberSequenceKeypoint.new(1, 0) }),
			Rate = 30,
			Speed = NumberRange.new(1, 2),
			Acceleration = Vector3.new(0, 4, 0),
			SpreadAngle = Vector2.new(25, 25),
		})
	elseif rarityId == "Divine" then
		emitter(center, { Color = Rarities.Rainbow, Size = ns(0.4, 0), Rate = 35, Speed = NumberRange.new(0.5, 2), RotSpeed = NumberRange.new(-90, 90) })
		emitter(center, { Texture = TEX.shock, Color = ColorSequence.new(Color3.new(1, 1, 1)), Size = NumberSequence.new(0.2, 2), Transparency = ns(0.6, 1), Rate = 3, Speed = NumberRange.new(0), Lifetime = NumberRange.new(0.6) })
	end
end

---------------------------------------------------------------- ball (client)

function Effects.decorateBall(ball: BasePart, rarityId: string)
	local r = Rarities.get(rarityId)
	if r.order >= 3 then
		ball.Material = Enum.Material.Neon
		ball.Color = r.color
	end
	local a0 = Instance.new("Attachment")
	a0.Position = Vector3.new(0, 0.5, 0)
	a0.Parent = ball
	local a1 = Instance.new("Attachment")
	a1.Position = Vector3.new(0, -0.5, 0)
	a1.Parent = ball
	local trail = Instance.new("Trail")
	trail.Attachment0 = a0
	trail.Attachment1 = a1
	trail.Lifetime = 0.4 + r.order * 0.15
	trail.WidthScale = NumberSequence.new(1 + r.order * 0.4, 0)
	trail.Color = Rarities.sequence(rarityId)
	trail.Transparency = NumberSequence.new(if r.order == 1 then 0.5 else 0.1, 1)
	trail.LightEmission = if r.order >= 2 then 1 else 0
	trail.FaceCamera = true
	trail.Parent = ball

	if r.glow > 0 then
		local light = Instance.new("PointLight")
		light.Color = r.color
		light.Range = 6 + r.glow * 3
		light.Brightness = 1 + r.glow * 0.5
		light.Parent = ball
	end

	local c = Instance.new("Attachment")
	c.Parent = ball
	if rarityId == "Uncommon" then
		emitter(c, { Color = ColorSequence.new(r.color, r.secondary), Size = ns(0.5, 0.1), Rate = 25, LightEmission = 0.2, RotSpeed = NumberRange.new(-200, 200), Acceleration = Vector3.new(0, -6, 0) })
	elseif rarityId == "Rare" then
		emitter(c, { Color = ColorSequence.new(r.secondary, r.color), Size = ns(0.6, 0), Rate = 40, Speed = NumberRange.new(1, 3) })
		emitter(c, { Texture = TEX.smoke, Color = ColorSequence.new(Color3.fromRGB(220, 240, 255)), Size = NumberSequence.new(1, 3), Transparency = ns(0.6, 1), Rate = 15, LightEmission = 0.3 })
	elseif rarityId == "Epic" then
		emitter(c, { Color = ColorSequence.new(r.color, r.secondary), Size = ns(0.8, 0), Rate = 60, Speed = NumberRange.new(2, 5), RotSpeed = NumberRange.new(-300, 300) })
	elseif rarityId == "Legendary" then
		emitter(c, { Color = ColorSequence.new(r.color, r.secondary), Size = ns(1, 0), Rate = 70, Speed = NumberRange.new(2, 6) })
		emitter(c, { Color = ColorSequence.new(Color3.new(1, 1, 0.8)), Size = ns(0.2, 0), Rate = 80, Lifetime = NumberRange.new(0.1, 0.2), Speed = NumberRange.new(15, 25) })
	elseif rarityId == "Mythic" then
		emitter(c, {
			Texture = TEX.fire,
			Color = ColorSequence.new(r.secondary, r.color),
			Size = NumberSequence.new(3, 0.5),
			Rate = 90,
			Speed = NumberRange.new(0.5, 2),
			Lifetime = NumberRange.new(0.4, 0.8),
		})
		emitter(c, { Texture = TEX.smoke, Color = ColorSequence.new(Color3.fromRGB(60, 40, 40)), Size = NumberSequence.new(2, 6), Transparency = ns(0.4, 1), Rate = 25, LightEmission = 0, Lifetime = NumberRange.new(1, 1.6) })
	elseif rarityId == "Divine" then
		emitter(c, { Color = Rarities.Rainbow, Size = ns(1.4, 0), Rate = 120, Speed = NumberRange.new(2, 8), RotSpeed = NumberRange.new(-200, 200) })
		emitter(c, { Texture = TEX.shock, Color = ColorSequence.new(Color3.new(1, 1, 1)), Size = NumberSequence.new(1, 6), Transparency = ns(0.5, 1), Rate = 10, Speed = NumberRange.new(0), Lifetime = NumberRange.new(0.5) })
	end
end

---------------------------------------------------------------- swing (client)

function Effects.playSwing(position: Vector3, rarityId: string)
	local r = Rarities.get(rarityId)
	burst(position, 10 + r.order * 8, {
		Color = Rarities.sequence(rarityId),
		Size = ns(0.3 + r.order * 0.1, 0),
		Speed = NumberRange.new(8, 14 + r.order * 3),
		Lifetime = NumberRange.new(0.3, 0.6),
		Drag = 4,
	}, 2)
	ring(position, r.color, 1, 8 + r.order * 3, 0.35, 0.2)
	if r.order >= 5 then
		flashLight(position, r.color, 20, 4, 0.3)
	end
end

---------------------------------------------------------------- feeding (client)

function Effects.playFeed(position: Vector3)
	burst(position + Vector3.new(0, 4, 0), 14, {
		Color = ColorSequence.new(Color3.fromRGB(255, 90, 140), Color3.fromRGB(255, 180, 200)),
		Size = ns(1.1, 0),
		Speed = NumberRange.new(4, 8),
		Acceleration = Vector3.new(0, 5, 0),
		Lifetime = NumberRange.new(0.8, 1.4),
		SpreadAngle = Vector2.new(60, 60),
	}, 3)
	ring(position + Vector3.new(0, 0.3, 0), Color3.fromRGB(255, 120, 170), 2, 18, 0.5, 0.25)
end

---------------------------------------------------------------- landings (client)

local LANDINGS: { [string]: (Vector3, Rarities.Rarity) -> () } = {}

LANDINGS.Common = function(p, r)
	burst(p, 14, { Texture = TEX.smoke, Color = ColorSequence.new(r.secondary), Size = NumberSequence.new(2, 5), Transparency = ns(0.3, 1), LightEmission = 0, Speed = NumberRange.new(4, 8), SpreadAngle = Vector2.new(80, 80), Drag = 3 })
	ring(p + Vector3.new(0, 0.2, 0), Color3.fromRGB(230, 220, 200), 2, 14, 0.5)
end

LANDINGS.Uncommon = function(p, r)
	LANDINGS.Common(p, r)
	burst(p, 40, { Color = ColorSequence.new(r.color, r.secondary), Size = ns(0.9, 0.2), LightEmission = 0.2, Speed = NumberRange.new(10, 22), Acceleration = Vector3.new(0, -15, 0), RotSpeed = NumberRange.new(-300, 300), SpreadAngle = Vector2.new(50, 50), Lifetime = NumberRange.new(1, 2) })
	ring(p + Vector3.new(0, 0.3, 0), r.color, 2, 30, 0.6)
end

LANDINGS.Rare = function(p, r)
	spikes(p, 12, 14, 14, Color3.fromRGB(170, 220, 255), Enum.Material.Ice, 2.5)
	ring(p + Vector3.new(0, 0.3, 0), r.color, 4, 50, 0.7)
	ring(p + Vector3.new(0, 0.5, 0), r.secondary, 2, 30, 0.9)
	burst(p, 60, { Color = ColorSequence.new(r.secondary, r.color), Size = ns(1, 0), Speed = NumberRange.new(10, 30), Acceleration = Vector3.new(0, -10, 0), Lifetime = NumberRange.new(1, 2), SpreadAngle = Vector2.new(70, 70) })
	burst(p, 20, { Texture = TEX.smoke, Color = ColorSequence.new(Color3.fromRGB(230, 245, 255)), Size = NumberSequence.new(4, 10), Transparency = ns(0.4, 1), LightEmission = 0.3, Speed = NumberRange.new(6, 12) })
	flashLight(p, r.color, 40, 3, 1)
end

LANDINGS.Epic = function(p, r)
	magicCircle(p, r.color, 22, 2.6)
	pillar(p, r.secondary, 140, 12, 1.4)
	sphere(p, r.color, 4, 40, 0.6)
	ring(p + Vector3.new(0, 0.3, 0), r.secondary, 4, 80, 0.9)
	burst(p, 90, { Color = ColorSequence.new(r.color, r.secondary), Size = ns(1.4, 0), Speed = NumberRange.new(15, 40), Lifetime = NumberRange.new(1, 2), RotSpeed = NumberRange.new(-300, 300), Drag = 2 })
	flashLight(p, r.color, 60, 5, 1.4)
end

LANDINGS.Legendary = function(p, r)
	local rng = Random.new()
	for i = 1, 6 do
		task.delay((i - 1) * 0.12, function()
			local off = Vector3.new(rng:NextNumber(-18, 18), 0, rng:NextNumber(-18, 18))
			local target = p + (if i == 1 then Vector3.zero else off)
			lightning(target + Vector3.new(rng:NextNumber(-20, 20), 220, rng:NextNumber(-20, 20)), target, Color3.fromRGB(255, 250, 200), if i == 1 then 2.4 else 1.2, 0.45)
			sphere(target, r.color, 2, 18, 0.4)
			flashLight(target, Color3.fromRGB(255, 240, 160), 70, 8, 0.4)
		end)
	end
	ring(p + Vector3.new(0, 0.3, 0), r.color, 4, 110, 1)
	ring(p + Vector3.new(0, 0.6, 0), r.secondary, 2, 70, 0.7, 0.8)
	burst(p, 120, { Color = ColorSequence.new(r.color, r.secondary), Size = ns(1.6, 0), Speed = NumberRange.new(20, 50), Lifetime = NumberRange.new(1, 2.2), Drag = 2 })
	spikes(p, 10, 18, 10, r.color, Enum.Material.Neon, 1.6)
end

LANDINGS.Mythic = function(p, r)
	sphere(p, Color3.fromRGB(255, 240, 200), 6, 70, 0.5)
	sphere(p, r.color, 4, 55, 0.9)
	burst(p, 60, { Texture = TEX.fire, Color = ColorSequence.new(r.secondary, r.color), Size = NumberSequence.new(10, 2), Speed = NumberRange.new(20, 45), Lifetime = NumberRange.new(0.8, 1.6), Drag = 2, SpreadAngle = Vector2.new(70, 70) })
	burst(p, 30, { Texture = TEX.smoke, Color = ColorSequence.new(Color3.fromRGB(50, 30, 30)), Size = NumberSequence.new(10, 30), Transparency = ns(0.3, 1), LightEmission = 0, Speed = NumberRange.new(10, 25), Lifetime = NumberRange.new(2, 3.5), Acceleration = Vector3.new(0, 6, 0) }, 6)
	pillar(p, r.secondary, 200, 22, 1.2)
	ring(p + Vector3.new(0, 0.3, 0), r.color, 6, 160, 1.2, 1)
	-- molten crater that cools down
	local crater = part({
		Shape = Enum.PartType.Cylinder,
		Size = Vector3.new(0.6, 40, 40),
		CFrame = CFrame.new(p + Vector3.new(0, 0.15, 0)) * CFrame.Angles(0, 0, math.rad(90)),
		Color = Color3.fromRGB(255, 90, 10),
	})
	task.delay(1, function()
		tween(crater, 3, { Color = Color3.fromRGB(40, 25, 20), Transparency = 1 })
	end)
	Debris:AddItem(crater, 4.2)
	spikes(p, 14, 24, 16, Color3.fromRGB(60, 30, 20), Enum.Material.Basalt, 3)
	flashLight(p, r.secondary, 90, 10, 2)
end

LANDINGS.Divine = function(p, r)
	-- 1) implosion: everything gets sucked in
	burst(p + Vector3.new(0, 6, 0), 3, { Texture = TEX.implode, Color = ColorSequence.new(Color3.new(1, 1, 1)), Size = NumberSequence.new(60, 2), Speed = NumberRange.new(0), Lifetime = NumberRange.new(0.5) })
	sphere(p, Color3.fromRGB(20, 0, 40), 30, 2, 0.45, Enum.Material.Glass)
	-- 2) heavenly beam + rainbow explosion
	task.delay(0.45, function()
		pillar(p, Color3.new(1, 1, 1), 600, 30, 1.8)
		pillar(p, r.secondary, 600, 50, 1.2)
		sphere(p, Color3.new(1, 1, 1), 8, 120, 0.8)
		local colors = { Color3.fromRGB(255, 80, 80), Color3.fromRGB(255, 200, 60), Color3.fromRGB(90, 255, 110), Color3.fromRGB(70, 200, 255), Color3.fromRGB(170, 90, 255) }
		for i, col in colors do
			task.delay(i * 0.08, function()
				ring(p + Vector3.new(0, 0.3 + i * 0.2, 0), col, 6, 220 - i * 20, 1.3, 1)
			end)
		end
		burst(p, 200, { Color = Rarities.Rainbow, Size = ns(2.4, 0), Speed = NumberRange.new(30, 80), Lifetime = NumberRange.new(1.5, 3), Drag = 2, RotSpeed = NumberRange.new(-300, 300) }, 5)
		burst(p + Vector3.new(0, 30, 0), 80, { Color = ColorSequence.new(Color3.new(1, 1, 1), Color3.fromRGB(255, 240, 180)), Size = ns(1.5, 0), Speed = NumberRange.new(2, 6), Acceleration = Vector3.new(0, -3, 0), Lifetime = NumberRange.new(3, 5), SpreadAngle = Vector2.new(180, 180) }, 6)
		magicCircle(p, Color3.fromRGB(255, 240, 180), 40, 3.5)
		spikes(p, 16, 30, 26, Color3.fromRGB(200, 255, 255), Enum.Material.Glass, 3.5)
		flashLight(p, Color3.new(1, 1, 1), 120, 15, 2.5)
		Effects.shake(r.shake, 1)
		-- brief screen flash for the local player
		if RunService:IsClient() then
			local Lighting = game:GetService("Lighting")
			local cc = Instance.new("ColorCorrectionEffect")
			cc.Brightness = 0.6
			cc.TintColor = Color3.fromRGB(255, 250, 230)
			cc.Parent = Lighting
			tween(cc, 0.9, { Brightness = 0 })
			Debris:AddItem(cc, 1)
		end
	end)
end

function Effects.playLanding(position: Vector3, rarityId: string, isLocal: boolean?)
	local r = Rarities.get(rarityId)
	local fn = LANDINGS[r.id] or LANDINGS.Common
	fn(position, r)
	if isLocal ~= false and r.id ~= "Divine" then
		Effects.shake(r.shake, 0.6)
	end
end

return Effects
