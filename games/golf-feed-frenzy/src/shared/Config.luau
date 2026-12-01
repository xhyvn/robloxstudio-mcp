--!strict
-- Central game balance + world layout. Tweak numbers here.

local Config = {}

---------------------------------------------------------------- world layout
Config.TEE_ORIGIN = Vector3.new(0, 4, 0) -- top surface of the tee island
Config.FAIRWAY_DIR = Vector3.new(0, 0, -1) -- balls fly toward -Z
Config.FAIRWAY_WIDTH = 180 -- width of the canyon floor
Config.MAX_VISUAL_DISTANCE = 12_000 -- world ends here; farther shots land at the edge
Config.GROUND_Y = 0 -- top of the fairway ground
Config.TEE_RADIUS = 70 -- you must be this close to the tee to swing
-- Optional: a decal/texture asset id (e.g. "rbxassetid://123") tiled over every
-- block top for a chunkier stud look. Empty = classic Roblox stud surfaces.
Config.STUD_TEXTURE = ""

---------------------------------------------------------------- swing
Config.SWING_COOLDOWN = 2.2
Config.PERFECT_THRESHOLD = 0.93 -- accuracy above this = PERFECT
Config.PERFECT_BONUS = 1.25

-- Launch distance in studs (1 stud is shown as 1 m in the UI).
function Config.distanceFor(power: number, powerMult: number, accuracy: number): number
	local timing = 0.4 + 0.6 * accuracy
	if accuracy >= Config.PERFECT_THRESHOLD then
		timing *= Config.PERFECT_BONUS
	end
	return (20 + 4 * math.sqrt(math.max(power, 0))) * powerMult * timing
end

---------------------------------------------------------------- economy
Config.START_POWER = 10
Config.COINS_PER_STUD = 1.5

function Config.coinMultiplier(rebirths: number, clubCoinMult: number, indexBonus: number): number
	return (1 + rebirths * 0.5) * clubCoinMult * (1 + indexBonus)
end

function Config.trainMultiplier(rebirths: number): number
	return 1 + rebirths
end

function Config.rebirthCost(rebirths: number): number
	return math.floor(25_000 * (rebirths + 1) ^ 2.2)
end

-- Each animal species fed at least once grants this much permanent coin bonus.
Config.INDEX_BONUS_PER_SPECIES = 0.05

---------------------------------------------------------------- training
export type Pad = {
	id: string,
	name: string,
	gain: number,
	requiredPower: number,
	color: Color3,
	material: Enum.Material,
}

Config.TRAIN_COOLDOWN = 0.18
Config.TRAINING_ORIGIN = Vector3.new(190, 4, 100) -- center of the training grounds
Config.PAD_RADIUS = 14

local PADS: { Pad } = {
	{ id = "Wood", name = "Wooden Dummy", gain = 1, requiredPower = 0, color = Color3.fromRGB(160, 110, 60), material = Enum.Material.WoodPlanks },
	{ id = "Iron", name = "Iron Swing Rig", gain = 6, requiredPower = 600, color = Color3.fromRGB(150, 155, 165), material = Enum.Material.DiamondPlate },
	{ id = "Gold", name = "Golden Driving Net", gain = 40, requiredPower = 15_000, color = Color3.fromRGB(255, 200, 40), material = Enum.Material.Foil },
	{ id = "Crystal", name = "Crystal Power Core", gain = 260, requiredPower = 300_000, color = Color3.fromRGB(90, 200, 255), material = Enum.Material.Glass },
	{ id = "Cosmic", name = "Cosmic Gravity Well", gain = 1_800, requiredPower = 6_000_000, color = Color3.fromRGB(180, 80, 255), material = Enum.Material.Neon },
}
Config.PADS = PADS

function Config.padPosition(index: number): Vector3
	return Config.TRAINING_ORIGIN + Vector3.new(0, 0, (index - 3) * 38)
end

-- Tee mats are spread along X on the tee island.
Config.TEE_MATS = { -48, -24, 0, 24, 48 }
Config.SHOP_POSITION = Vector3.new(-88, 4, 34)

---------------------------------------------------------------- zones & animals
export type Species = {
	id: string,
	name: string,
	reward: number, -- base coins for feeding
	body: Color3,
	accent: Color3,
	scale: number,
	neck: number, -- extra neck length (giraffe!)
	biped: boolean,
	glow: boolean,
}

export type Zone = {
	id: string,
	name: string,
	startDist: number,
	endDist: number,
	ground: Color3,
	material: Enum.Material,
	fog: Color3,
	tint: Color3,
	species: { string },
	animalCount: number,
}

local SPECIES: { [string]: Species } = {
	Chicken = { id = "Chicken", name = "Chicken", reward = 15, body = Color3.fromRGB(250, 250, 245), accent = Color3.fromRGB(230, 60, 40), scale = 0.6, neck = 0, biped = true, glow = false },
	Sheep = { id = "Sheep", name = "Sheep", reward = 30, body = Color3.fromRGB(245, 245, 240), accent = Color3.fromRGB(50, 45, 45), scale = 1, neck = 0, biped = false, glow = false },
	Cow = { id = "Cow", name = "Cow", reward = 60, body = Color3.fromRGB(250, 250, 250), accent = Color3.fromRGB(30, 30, 30), scale = 1.4, neck = 0, biped = false, glow = false },
	Zebra = { id = "Zebra", name = "Zebra", reward = 180, body = Color3.fromRGB(240, 240, 240), accent = Color3.fromRGB(20, 20, 20), scale = 1.4, neck = 0.5, biped = false, glow = false },
	Giraffe = { id = "Giraffe", name = "Giraffe", reward = 320, body = Color3.fromRGB(240, 180, 70), accent = Color3.fromRGB(130, 75, 30), scale = 1.6, neck = 4, biped = false, glow = false },
	Elephant = { id = "Elephant", name = "Elephant", reward = 500, body = Color3.fromRGB(150, 150, 160), accent = Color3.fromRGB(230, 225, 210), scale = 2.4, neck = 0, biped = false, glow = false },
	Penguin = { id = "Penguin", name = "Penguin", reward = 1_200, body = Color3.fromRGB(30, 30, 40), accent = Color3.fromRGB(255, 170, 30), scale = 0.9, neck = 0, biped = true, glow = false },
	PolarBear = { id = "PolarBear", name = "Polar Bear", reward = 2_500, body = Color3.fromRGB(245, 248, 255), accent = Color3.fromRGB(40, 40, 50), scale = 2, neck = 0, biped = false, glow = false },
	Yeti = { id = "Yeti", name = "Yeti", reward = 5_000, body = Color3.fromRGB(210, 235, 255), accent = Color3.fromRGB(90, 160, 255), scale = 2.6, neck = 0, biped = true, glow = false },
	LavaLizard = { id = "LavaLizard", name = "Lava Lizard", reward = 14_000, body = Color3.fromRGB(60, 30, 25), accent = Color3.fromRGB(255, 110, 20), scale = 1.6, neck = 0.6, biped = false, glow = true },
	Phoenix = { id = "Phoenix", name = "Phoenix", reward = 30_000, body = Color3.fromRGB(255, 90, 20), accent = Color3.fromRGB(255, 220, 60), scale = 1.4, neck = 1, biped = true, glow = true },
	MagmaGolem = { id = "MagmaGolem", name = "Magma Golem", reward = 60_000, body = Color3.fromRGB(45, 40, 40), accent = Color3.fromRGB(255, 70, 0), scale = 3, neck = 0, biped = true, glow = true },
	StarWhale = { id = "StarWhale", name = "Star Whale", reward = 200_000, body = Color3.fromRGB(40, 40, 120), accent = Color3.fromRGB(140, 220, 255), scale = 3.2, neck = 0, biped = false, glow = true },
	VoidCat = { id = "VoidCat", name = "Void Cat", reward = 450_000, body = Color3.fromRGB(25, 10, 45), accent = Color3.fromRGB(200, 90, 255), scale = 1.2, neck = 0, biped = false, glow = true },
	CosmicDragon = { id = "CosmicDragon", name = "Cosmic Dragon", reward = 1_200_000, body = Color3.fromRGB(80, 30, 160), accent = Color3.fromRGB(255, 255, 255), scale = 3.6, neck = 2.5, biped = false, glow = true },
}
Config.SPECIES = SPECIES

local ZONES: { Zone } = {
	{
		id = "Meadow", name = "Sunny Meadow", startDist = 0, endDist = 600,
		ground = Color3.fromRGB(95, 190, 75), material = Enum.Material.Grass,
		fog = Color3.fromRGB(200, 230, 255), tint = Color3.fromRGB(255, 255, 255),
		species = { "Chicken", "Sheep", "Cow" }, animalCount = 14,
	},
	{
		id = "Savanna", name = "Golden Savanna", startDist = 600, endDist = 1_800,
		ground = Color3.fromRGB(215, 180, 90), material = Enum.Material.Sand,
		fog = Color3.fromRGB(255, 220, 160), tint = Color3.fromRGB(255, 240, 215),
		species = { "Zebra", "Giraffe", "Elephant" }, animalCount = 16,
	},
	{
		id = "Tundra", name = "Frozen Tundra", startDist = 1_800, endDist = 4_000,
		ground = Color3.fromRGB(230, 240, 250), material = Enum.Material.Snow,
		fog = Color3.fromRGB(210, 230, 255), tint = Color3.fromRGB(220, 235, 255),
		species = { "Penguin", "PolarBear", "Yeti" }, animalCount = 18,
	},
	{
		id = "Volcano", name = "Molten Volcano", startDist = 4_000, endDist = 7_500,
		ground = Color3.fromRGB(55, 45, 45), material = Enum.Material.Basalt,
		fog = Color3.fromRGB(255, 110, 60), tint = Color3.fromRGB(255, 210, 190),
		species = { "LavaLizard", "Phoenix", "MagmaGolem" }, animalCount = 18,
	},
	{
		id = "Cosmos", name = "Cosmic Rift", startDist = 7_500, endDist = 12_000,
		ground = Color3.fromRGB(30, 20, 60), material = Enum.Material.Glass,
		fog = Color3.fromRGB(90, 50, 180), tint = Color3.fromRGB(215, 200, 255),
		species = { "StarWhale", "VoidCat", "CosmicDragon" }, animalCount = 18,
	},
}
Config.ZONES = ZONES

function Config.zoneAt(distance: number): Zone
	for _, zone in Config.ZONES do
		if distance < zone.endDist then
			return zone
		end
	end
	return Config.ZONES[#Config.ZONES]
end

-- World position at a given distance down the fairway with a lateral offset.
function Config.fairwayPoint(distance: number, lateral: number): Vector3
	local right = Config.FAIRWAY_DIR:Cross(Vector3.yAxis)
	return Vector3.new(Config.TEE_ORIGIN.X, Config.GROUND_Y, Config.TEE_ORIGIN.Z)
		+ Config.FAIRWAY_DIR * distance
		+ right * lateral
end

---------------------------------------------------------------- formatting
local SUFFIXES = { "", "K", "M", "B", "T", "Qa", "Qi" }
function Config.format(n: number): string
	if n < 1000 then
		return tostring(math.floor(n))
	end
	local i = 1
	while n >= 1000 and i < #SUFFIXES do
		n /= 1000
		i += 1
	end
	return string.format(if n >= 100 then "%.0f%s" elseif n >= 10 then "%.1f%s" else "%.2f%s", n, SUFFIXES[i])
end

return Config
