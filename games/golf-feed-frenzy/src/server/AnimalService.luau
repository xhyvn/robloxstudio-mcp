--!strict
-- Spawns cute procedural animals in every zone, makes them wander, and
-- finds which animal a ball landed next to so it can be "fed".

local ReplicatedStorage = game:GetService("ReplicatedStorage")
local TweenService = game:GetService("TweenService")

local Config = require(ReplicatedStorage:WaitForChild("Shared"):WaitForChild("Config"))

export type Animal = {
	model: Model,
	root: BasePart,
	species: Config.Species,
	zone: Config.Zone,
	home: Vector3,
	radius: number,
	fullUntil: number,
	tween: Tween?,
}

local AnimalService = {}
local animals: { Animal } = {}
local rng = Random.new()

local function weld(root: BasePart, p: BasePart)
	local w = Instance.new("WeldConstraint")
	w.Part0 = root
	w.Part1 = p
	w.Parent = p
end

local function newPart(model: Model, root: BasePart?, props: { [string]: any }, cf: CFrame): Part
	local p = Instance.new("Part")
	p.TopSurface = Enum.SurfaceType.Smooth
	p.BottomSurface = Enum.SurfaceType.Smooth
	p.Material = Enum.Material.SmoothPlastic
	p.CanCollide = false
	p.CanQuery = false
	p.CanTouch = false
	for k, v in props do
		(p :: any)[k] = v
	end
	p.CFrame = cf
	if root then
		p.Anchored = false
		p.Massless = true
		weld(root, p)
	else
		p.Anchored = true
	end
	p.Parent = model
	return p
end

-- Builds an animal at the origin facing -Z; returns model + root.
local function buildCreature(species: Config.Species): (Model, BasePart, number)
	local model = Instance.new("Model")
	model.Name = species.id
	local s = species.scale
	local accentMat = if species.glow then Enum.Material.Neon else Enum.Material.SmoothPlastic

	local legLen = (if species.biped then 1.2 else 1.4) * s
	local bodySize = if species.biped then Vector3.new(1.8, 2.2, 1.6) * s else Vector3.new(2, 1.6, 3.2) * s
	local bodyY = legLen + bodySize.Y / 2

	local root = newPart(model, nil, { Name = "Root", Size = bodySize, Color = species.body, Material = if species.id == "Sheep" then Enum.Material.Fabric else Enum.Material.SmoothPlastic }, CFrame.new(0, bodyY, 0))
	model.PrimaryPart = root

	-- legs
	local legPos: { Vector3 }
	if species.biped then
		legPos = { Vector3.new(-0.45 * s, 0, 0), Vector3.new(0.45 * s, 0, 0) }
	else
		legPos = {
			Vector3.new(-0.65 * s, 0, -1.1 * s),
			Vector3.new(0.65 * s, 0, -1.1 * s),
			Vector3.new(-0.65 * s, 0, 1.1 * s),
			Vector3.new(0.65 * s, 0, 1.1 * s),
		}
	end
	local legColor = if species.biped then species.accent else species.body:Lerp(Color3.new(0, 0, 0), 0.25)
	for _, lp in legPos do
		newPart(model, root, { Size = Vector3.new(0.45 * s, legLen, 0.45 * s), Color = legColor }, CFrame.new(lp + Vector3.new(0, legLen / 2, 0)))
	end

	-- neck + head
	local headSize = 1.2 * s
	local neckBase = if species.biped
		then Vector3.new(0, bodyY + bodySize.Y / 2, 0)
		else Vector3.new(0, bodyY + bodySize.Y * 0.3, -bodySize.Z / 2)
	local headPos = neckBase + Vector3.new(0, headSize / 2 + species.neck * s, if species.biped then 0 else -headSize * 0.3)
	if species.neck > 0 then
		local nl = species.neck * s
		newPart(model, root, { Size = Vector3.new(0.55 * s, nl + 0.4 * s, 0.55 * s), Color = species.body }, CFrame.new(neckBase + Vector3.new(0, nl / 2, -0.1 * s)))
	end
	newPart(model, root, { Name = "Head", Size = Vector3.one * headSize, Color = species.body }, CFrame.new(headPos))

	-- eyes
	for _, x in { -0.28, 0.28 } do
		newPart(model, root, { Shape = Enum.PartType.Ball, Size = Vector3.one * 0.32 * s, Color = Color3.new(1, 1, 1) }, CFrame.new(headPos + Vector3.new(x * s, 0.15 * s, -headSize / 2)))
		newPart(model, root, { Shape = Enum.PartType.Ball, Size = Vector3.one * 0.18 * s, Color = Color3.new(0.05, 0.05, 0.05) }, CFrame.new(headPos + Vector3.new(x * s, 0.15 * s, -headSize / 2 - 0.1 * s)))
	end
	-- snout / beak
	newPart(model, root, { Size = Vector3.new(0.6, 0.4, 0.5) * s, Color = species.accent, Material = accentMat }, CFrame.new(headPos + Vector3.new(0, -0.2 * s, -headSize / 2 - 0.2 * s)))
	-- ears
	for _, x in { -0.4, 0.4 } do
		newPart(model, root, { Size = Vector3.new(0.25, 0.45, 0.15) * s, Color = species.accent, Material = accentMat }, CFrame.new(headPos + Vector3.new(x * s, headSize / 2 + 0.15 * s, 0)) * CFrame.Angles(0, 0, math.rad(x * 50)))
	end
	-- tail
	newPart(model, root, { Size = Vector3.new(0.3, 0.3, 0.9) * s, Color = species.accent, Material = accentMat }, CFrame.new(0, bodyY + bodySize.Y * 0.25, bodySize.Z / 2 + 0.3 * s) * CFrame.Angles(math.rad(-30), 0, 0))
	-- spots / stripes / wings
	if species.biped then
		for _, side in { -1, 1 } do
			newPart(model, root, { Size = Vector3.new(0.25, bodySize.Y * 0.75, bodySize.Z * 0.8), Color = species.accent, Material = accentMat }, CFrame.new(side * (bodySize.X / 2 + 0.1 * s), bodyY, 0) * CFrame.Angles(0, 0, math.rad(side * 12)))
		end
	else
		for i = 1, 3 do
			newPart(model, root, { Size = Vector3.new(bodySize.X + 0.05, bodySize.Y * 0.5, 0.35 * s), Color = species.accent, Material = accentMat }, CFrame.new(0, bodyY + 0.1 * s, (i - 2) * 0.9 * s))
		end
	end

	if species.glow then
		local light = Instance.new("PointLight")
		light.Color = species.accent
		light.Range = 10 * s
		light.Brightness = 1.5
		light.Parent = root
	end

	-- name tag
	local gui = Instance.new("BillboardGui")
	gui.Size = UDim2.fromOffset(140, 36)
	gui.StudsOffsetWorldSpace = Vector3.new(0, headPos.Y - bodyY + headSize + 2, 0)
	gui.MaxDistance = 220
	gui.LightInfluence = 0
	local label = Instance.new("TextLabel")
	label.Size = UDim2.fromScale(1, 1)
	label.BackgroundTransparency = 1
	label.TextScaled = true
	label.Font = Enum.Font.FredokaOne
	label.TextColor3 = Color3.new(1, 1, 1)
	label.TextStrokeTransparency = 0
	label.Text = string.format("%s  🪙%s", species.name, Config.format(species.reward))
	label.Parent = gui
	gui.Parent = root

	return model, root, bodyY
end

local function randomPointInZone(zone: Config.Zone): Vector3
	local margin = math.min(60, (zone.endDist - zone.startDist) * 0.1)
	local d = rng:NextNumber(zone.startDist + margin, zone.endDist - margin)
	local lateral = rng:NextNumber(-Config.FAIRWAY_WIDTH / 2 + 20, Config.FAIRWAY_WIDTH / 2 - 20)
	return Config.fairwayPoint(math.max(d, 80), lateral)
end

local function wander(animal: Animal)
	if not animal.model.Parent then
		return
	end
	local current = animal.root.Position
	local ground = Vector3.new(current.X, 0, current.Z)
	local target = animal.home + Vector3.new(rng:NextNumber(-1, 1), 0, rng:NextNumber(-1, 1)) * animal.radius
	local flatTarget = Vector3.new(target.X, 0, target.Z)
	local dist = (flatTarget - ground).Magnitude
	if dist < 2 then
		return
	end
	local speed = 5 + animal.species.scale * 1.5
	local height = current.Y
	local goal = CFrame.lookAt(Vector3.new(target.X, height, target.Z), Vector3.new(target.X, height, target.Z) + (flatTarget - ground).Unit)
	-- turn first, then walk
	animal.root.CFrame = CFrame.lookAt(current, current + (flatTarget - ground).Unit)
	local t = TweenService:Create(animal.root, TweenInfo.new(dist / speed, Enum.EasingStyle.Linear), { CFrame = goal })
	animal.tween = t
	t:Play()
end

function AnimalService.start()
	local folder = Instance.new("Folder")
	folder.Name = "Animals"
	folder.Parent = workspace

	for _, zone in Config.ZONES do
		for i = 1, zone.animalCount do
			local speciesId = zone.species[((i - 1) % #zone.species) + 1]
			local species = Config.SPECIES[speciesId]
			local model, root, bodyY = buildCreature(species)
			local home = randomPointInZone(zone)
			model:PivotTo(CFrame.new(home) * CFrame.Angles(0, rng:NextNumber(0, math.pi * 2), 0))
			root.CFrame = CFrame.new(home + Vector3.new(0, bodyY, 0)) * root.CFrame.Rotation
			model.Parent = folder
			local animal: Animal = {
				model = model,
				root = root,
				species = species,
				zone = zone,
				home = home,
				radius = 35,
				fullUntil = 0,
				tween = nil,
			}
			table.insert(animals, animal)
		end
	end

	task.spawn(function()
		while true do
			for _, animal in animals do
				if rng:NextNumber() < 0.35 and os.clock() > animal.fullUntil then
					local t = animal.tween
					if not t or t.PlaybackState ~= Enum.PlaybackState.Playing then
						wander(animal)
					end
				end
			end
			task.wait(2)
		end
	end)
end

-- Nearest hungry animal within radius of a landing position.
function AnimalService.findNear(position: Vector3, radius: number): Animal?
	local best: Animal? = nil
	local bestDist = math.huge
	local now = os.clock()
	for _, animal in animals do
		if now >= animal.fullUntil then
			local p = animal.root.Position
			local d = (Vector3.new(p.X, 0, p.Z) - Vector3.new(position.X, 0, position.Z)).Magnitude - animal.species.scale * 1.5
			if d <= radius and d < bestDist then
				best = animal
				bestDist = d
			end
		end
	end
	return best
end

-- Animal hops happily and is "full" for a while.
function AnimalService.feed(animal: Animal, target: Vector3)
	animal.fullUntil = os.clock() + 6
	if animal.tween then
		animal.tween:Cancel()
	end
	local start = animal.root.CFrame
	local p = start.Position
	local face = Vector3.new(target.X - p.X, 0, target.Z - p.Z)
	local facing = if face.Magnitude > 0.1 then CFrame.lookAt(p, p + face.Unit) else start
	animal.root.CFrame = facing
	local hop = TweenService:Create(animal.root, TweenInfo.new(0.22, Enum.EasingStyle.Quad, Enum.EasingDirection.Out, 3, true), { CFrame = facing + Vector3.new(0, 3 * animal.species.scale, 0) })
	animal.tween = hop
	hop:Play()
end

return AnimalService
