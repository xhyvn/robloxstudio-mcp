--!strict
-- Builds golf club Tools. Each rarity gets a different procedural head design
-- plus the rarity effects. If ReplicatedStorage.ClubMeshes.<clubId> exists
-- (a MeshPart imported from the Blender files in /assets), it is used as the
-- visual instead of the procedural head.

local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Shared = ReplicatedStorage:WaitForChild("Shared")
local Clubs = require(Shared:WaitForChild("Clubs"))
local Rarities = require(Shared:WaitForChild("Rarities"))
local Effects = require(Shared:WaitForChild("Effects"))

local ClubFactory = {}

-- Club is built along the Handle's -Z axis (that is "down" when held),
-- with the head pointing along the Handle's +Y (forward).
local SHAFT_LENGTH = 3.2

local function weldPart(handle: BasePart, props: { [string]: any }, cf: CFrame): Part
	local p = Instance.new("Part")
	p.CanCollide = false
	p.CanQuery = false
	p.CanTouch = false
	p.Massless = true
	p.Anchored = false
	p.CastShadow = false
	p.TopSurface = Enum.SurfaceType.Smooth
	p.BottomSurface = Enum.SurfaceType.Smooth
	for k, v in props do
		(p :: any)[k] = v
	end
	p.CFrame = handle.CFrame * cf
	local w = Instance.new("WeldConstraint")
	w.Part0 = handle
	w.Part1 = p
	w.Parent = p
	p.Parent = handle.Parent
	return p
end

local function sphereMesh(p: BasePart, scale: Vector3?)
	local m = Instance.new("SpecialMesh")
	m.MeshType = Enum.MeshType.Sphere
	if scale then
		m.Scale = scale
	end
	m.Parent = p
end

local DECOR: { [string]: (BasePart, Part, Rarities.Rarity) -> () } = {}

DECOR.Uncommon = function(handle, _head, r)
	-- leafy wrap around the head
	for i = 1, 4 do
		local ang = i * math.pi / 2
		weldPart(handle, {
			Size = Vector3.new(0.15, 0.5, 0.3),
			Color = r.color,
			Material = Enum.Material.Grass,
		}, CFrame.new(0, 0.35, -SHAFT_LENGTH - 0.2) * CFrame.Angles(0, 0, ang) * CFrame.new(0.4, 0, 0))
	end
end

DECOR.Rare = function(handle, _head, r)
	-- ice crystals sticking out of the back of the head
	for i = -1, 1 do
		weldPart(handle, {
			Size = Vector3.new(0.18, 0.18, 0.8 + math.abs(i) * -0.2),
			Color = r.secondary,
			Material = Enum.Material.Ice,
			Transparency = 0.15,
		}, CFrame.new(i * 0.25, -0.2, -SHAFT_LENGTH - 0.1) * CFrame.Angles(math.rad(-35), math.rad(i * 25), 0))
	end
end

DECOR.Epic = function(handle, _head, r)
	-- floating rune ring
	for i = 1, 6 do
		local ang = i / 6 * math.pi * 2
		weldPart(handle, {
			Size = Vector3.new(0.12, 0.25, 0.12),
			Color = r.secondary,
			Material = Enum.Material.Neon,
		}, CFrame.new(math.cos(ang) * 0.8, 0.35 + math.sin(ang) * 0.8, -SHAFT_LENGTH - 0.1))
	end
end

DECOR.Legendary = function(handle, _head, r)
	-- golden wings
	for _, side in { -1, 1 } do
		for j = 0, 2 do
			weldPart(handle, {
				Size = Vector3.new(0.08, 0.25, 0.7 - j * 0.15),
				Color = if j == 0 then r.color else r.secondary,
				Material = Enum.Material.Neon,
			}, CFrame.new(side * (0.45 + j * 0.12), 0.2 - j * 0.12, -SHAFT_LENGTH + 0.2) * CFrame.Angles(math.rad(30 + j * 15), 0, math.rad(side * 70)))
		end
	end
	-- golden collar on the shaft
	weldPart(handle, { Shape = Enum.PartType.Cylinder, Size = Vector3.new(0.15, 0.35, 0.35), Color = r.color, Material = Enum.Material.Foil }, CFrame.new(0, 0, -SHAFT_LENGTH + 0.6) * CFrame.Angles(0, math.rad(90), 0))
end

DECOR.Mythic = function(handle, _head, r)
	-- demon horns
	for _, side in { -1, 1 } do
		weldPart(handle, {
			Size = Vector3.new(0.14, 0.14, 0.7),
			Color = Color3.fromRGB(30, 10, 10),
			Material = Enum.Material.Slate,
		}, CFrame.new(side * 0.35, 0.5, -SHAFT_LENGTH + 0.15) * CFrame.Angles(math.rad(-50), math.rad(side * -30), 0))
	end
	-- molten core
	local core = weldPart(handle, { Shape = Enum.PartType.Ball, Size = Vector3.one * 0.45, Color = r.secondary, Material = Enum.Material.Neon }, CFrame.new(0, 0.5, -SHAFT_LENGTH - 0.05))
	core.Name = "Core"
	-- scythe blade
	weldPart(handle, { Size = Vector3.new(0.06, 0.25, 1.1), Color = r.color, Material = Enum.Material.Neon }, CFrame.new(0, -0.35, -SHAFT_LENGTH + 0.1) * CFrame.Angles(math.rad(25), 0, 0))
end

DECOR.Divine = function(handle, _head, r)
	-- halo of light segments
	for i = 1, 12 do
		local ang = i / 12 * math.pi * 2
		weldPart(handle, {
			Size = Vector3.new(0.1, 0.1, 0.3),
			Color = Color3.fromRGB(255, 240, 180),
			Material = Enum.Material.Neon,
		}, CFrame.new(math.cos(ang) * 0.95, 0.4 + math.sin(ang) * 0.95, -SHAFT_LENGTH - 0.05) * CFrame.Angles(0, 0, ang))
	end
	-- crystal star tip
	weldPart(handle, { Size = Vector3.new(0.35, 0.35, 0.35), Color = r.secondary, Material = Enum.Material.Glass, Transparency = 0.2 }, CFrame.new(0, 0.95, -SHAFT_LENGTH - 0.05) * CFrame.Angles(math.rad(45), math.rad(45), 0))
	-- angel wings
	for _, side in { -1, 1 } do
		for j = 0, 3 do
			weldPart(handle, {
				Size = Vector3.new(0.06, 0.22, 0.9 - j * 0.15),
				Color = Color3.new(1, 1, 1),
				Material = Enum.Material.Neon,
			}, CFrame.new(side * (0.55 + j * 0.14), 0.3 - j * 0.1, -SHAFT_LENGTH + 0.35) * CFrame.Angles(math.rad(25 + j * 12), 0, math.rad(side * 65)))
		end
	end
end

local function tryMeshVisual(handle: BasePart, clubId: string): BasePart?
	local folder = ReplicatedStorage:FindFirstChild("ClubMeshes")
	local template = folder and folder:FindFirstChild(clubId)
	if template and template:IsA("Model") then
		-- Multi-part import (one MeshPart per Blender object). The model pivot
		-- is treated as the grip; set a "GripRotation" attribute (degrees) if needed.
		local model = template:Clone()
		local rot = template:GetAttribute("GripRotation")
		local rotation = if typeof(rot) == "Vector3"
			then CFrame.Angles(math.rad(rot.X), math.rad(rot.Y), math.rad(rot.Z))
			else CFrame.Angles(math.rad(90), 0, 0)
		model:PivotTo(handle.CFrame * rotation)
		local first: BasePart? = nil
		for _, d in model:GetDescendants() do
			if d:IsA("BasePart") then
				d.Anchored = false
				d.CanCollide = false
				d.Massless = true
				local w = Instance.new("WeldConstraint")
				w.Part0 = handle
				w.Part1 = d
				w.Parent = d
				first = first or d
			end
		end
		model.Parent = handle.Parent
		return first
	end
	if not (template and template:IsA("BasePart")) then
		return nil
	end
	local mesh = template:Clone()
	mesh.Anchored = false
	mesh.CanCollide = false
	mesh.Massless = true
	local rot = template:GetAttribute("GripRotation")
	local rotation = if typeof(rot) == "Vector3"
		then CFrame.Angles(math.rad(rot.X), math.rad(rot.Y), math.rad(rot.Z))
		else CFrame.Angles(math.rad(90), 0, 0)
	mesh.CFrame = handle.CFrame * CFrame.new(0, 0, -mesh.Size.Y / 2 + 0.6) * rotation
	local w = Instance.new("WeldConstraint")
	w.Part0 = handle
	w.Part1 = mesh
	w.Parent = mesh
	mesh.Parent = handle.Parent
	return mesh
end

function ClubFactory.build(clubId: string): Tool
	local club = Clubs.get(clubId)
	local r = Rarities.get(club.rarity)

	local tool = Instance.new("Tool")
	tool.Name = club.name
	tool.ToolTip = club.rarity .. " club - click to swing"
	tool.CanBeDropped = false
	tool.RequiresHandle = true
	tool:SetAttribute("ClubId", club.id)
	tool:SetAttribute("Rarity", club.rarity)
	tool:SetAttribute("IsGolfClub", true)

	local handle = Instance.new("Part")
	handle.Name = "Handle"
	handle.Size = Vector3.new(0.3, 0.3, 1)
	handle.Color = Color3.fromRGB(25, 25, 25)
	handle.Material = Enum.Material.Fabric
	handle.CanCollide = false
	handle.Massless = true
	handle.CFrame = CFrame.new()
	handle.Parent = tool

	local meshVisual = tryMeshVisual(handle, club.id)

	local shaftColor = if r.order >= 5 then r.color elseif r.order >= 3 then Color3.fromRGB(220, 225, 235) else Color3.fromRGB(170, 170, 175)
	local shaft = weldPart(handle, {
		Shape = Enum.PartType.Cylinder,
		Size = Vector3.new(SHAFT_LENGTH, 0.12, 0.12),
		Color = shaftColor,
		Material = if r.order >= 5 then Enum.Material.Neon else Enum.Material.Metal,
		Name = "Shaft",
	}, CFrame.new(0, 0, -SHAFT_LENGTH / 2) * CFrame.Angles(0, math.rad(90), 0))

	local headMaterial = ({
		Common = Enum.Material.Metal,
		Uncommon = Enum.Material.Wood,
		Rare = Enum.Material.Ice,
		Epic = Enum.Material.Glass,
		Legendary = Enum.Material.Foil,
		Mythic = Enum.Material.Basalt,
		Divine = Enum.Material.Glass,
	} :: { [string]: Enum.Material })[club.rarity] or Enum.Material.Metal

	local head = weldPart(handle, {
		Name = "Head",
		Size = Vector3.new(0.55, 1.1 + r.order * 0.05, 0.6),
		Color = if club.rarity == "Mythic" then Color3.fromRGB(40, 15, 15) else r.color,
		Material = headMaterial,
		Reflectance = if club.rarity == "Legendary" or club.rarity == "Divine" then 0.3 else 0,
	}, CFrame.new(0, 0.35, -SHAFT_LENGTH - 0.05))
	sphereMesh(head, Vector3.new(1, 1, 1))

	local decorate = DECOR[club.rarity]
	if decorate then
		decorate(handle, head, r)
	end

	if meshVisual then
		-- keep the procedural head only as an effect anchor
		head.Transparency = 1
		shaft.Transparency = 1
		for _, child in tool:GetChildren() do
			if child:IsA("BasePart") and child ~= handle and child ~= head and child ~= meshVisual then
				child.Transparency = 1
			end
		end
	end

	Effects.decorateClubHead(head, club.rarity)
	return tool
end

return ClubFactory
