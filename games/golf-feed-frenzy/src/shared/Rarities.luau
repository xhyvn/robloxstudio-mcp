--!strict
-- Rarity definitions. Every club belongs to a rarity, and the rarity decides
-- which swing / ball-flight / landing effect set is used.

export type Rarity = {
	id: string,
	name: string,
	order: number,
	color: Color3,
	secondary: Color3,
	glow: number, -- light brightness used on club head and ball
	shake: number, -- camera shake strength on landing
}

local Rarities: { [string]: Rarity } = {
	Common = {
		id = "Common",
		name = "Common",
		order = 1,
		color = Color3.fromRGB(200, 200, 200),
		secondary = Color3.fromRGB(140, 120, 100),
		glow = 0,
		shake = 0,
	},
	Uncommon = {
		id = "Uncommon",
		name = "Uncommon",
		order = 2,
		color = Color3.fromRGB(85, 220, 90),
		secondary = Color3.fromRGB(30, 140, 40),
		glow = 1,
		shake = 0.15,
	},
	Rare = {
		id = "Rare",
		name = "Rare",
		order = 3,
		color = Color3.fromRGB(70, 170, 255),
		secondary = Color3.fromRGB(200, 240, 255),
		glow = 2,
		shake = 0.3,
	},
	Epic = {
		id = "Epic",
		name = "Epic",
		order = 4,
		color = Color3.fromRGB(170, 80, 255),
		secondary = Color3.fromRGB(255, 120, 255),
		glow = 3,
		shake = 0.5,
	},
	Legendary = {
		id = "Legendary",
		name = "Legendary",
		order = 5,
		color = Color3.fromRGB(255, 200, 40),
		secondary = Color3.fromRGB(255, 255, 180),
		glow = 4,
		shake = 0.8,
	},
	Mythic = {
		id = "Mythic",
		name = "Mythic",
		order = 6,
		color = Color3.fromRGB(255, 50, 40),
		secondary = Color3.fromRGB(255, 150, 30),
		glow = 5,
		shake = 1.2,
	},
	Divine = {
		id = "Divine",
		name = "Divine",
		order = 7,
		color = Color3.fromRGB(255, 255, 255),
		secondary = Color3.fromRGB(120, 255, 255),
		glow = 6,
		shake = 1.6,
	},
}

-- Rainbow sequence used by the Divine rarity.
local RAINBOW = ColorSequence.new({
	ColorSequenceKeypoint.new(0, Color3.fromRGB(255, 80, 80)),
	ColorSequenceKeypoint.new(0.2, Color3.fromRGB(255, 200, 60)),
	ColorSequenceKeypoint.new(0.4, Color3.fromRGB(90, 255, 110)),
	ColorSequenceKeypoint.new(0.6, Color3.fromRGB(70, 200, 255)),
	ColorSequenceKeypoint.new(0.8, Color3.fromRGB(170, 90, 255)),
	ColorSequenceKeypoint.new(1, Color3.fromRGB(255, 120, 220)),
})

local module = {}
module.List = Rarities
module.Rainbow = RAINBOW

function module.get(id: string): Rarity
	return Rarities[id] or Rarities.Common
end

function module.sequence(id: string): ColorSequence
	if id == "Divine" then
		return RAINBOW
	end
	local r = module.get(id)
	return ColorSequence.new(r.color, r.secondary)
end

return module
