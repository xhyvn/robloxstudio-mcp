--!strict
-- Golf club catalogue. One club per rarity, each stronger than the last.
-- powerMult  : multiplies launch distance
-- feedRadius : how close (studs) the ball must land to an animal to feed it
-- coinMult   : extra coin multiplier from distance
-- loft       : visual apex height ratio of the ball flight

export type Club = {
	id: string,
	name: string,
	rarity: string,
	price: number,
	powerMult: number,
	feedRadius: number,
	coinMult: number,
	loft: number,
	description: string,
}

local LIST: { Club } = {
	{
		id = "RustyPutter",
		name = "Rusty Starter",
		rarity = "Common",
		price = 0,
		powerMult = 1,
		feedRadius = 25,
		coinMult = 1,
		loft = 0.22,
		description = "An old club found in the barn. Leaves a dust puff on landing.",
	},
	{
		id = "MeadowWood",
		name = "Meadow Wood",
		rarity = "Uncommon",
		price = 350,
		powerMult = 1.35,
		feedRadius = 32,
		coinMult = 1.15,
		loft = 0.24,
		description = "Carved from a living oak. Showers leaves wherever it lands.",
	},
	{
		id = "FrostIron",
		name = "Frost Iron",
		rarity = "Rare",
		price = 4_000,
		powerMult = 1.8,
		feedRadius = 42,
		coinMult = 1.35,
		loft = 0.26,
		description = "Forged in glacier ice. Landings erupt into ice crystals.",
	},
	{
		id = "ArcaneDriver",
		name = "Arcane Driver",
		rarity = "Epic",
		price = 45_000,
		powerMult = 2.4,
		feedRadius = 55,
		coinMult = 1.6,
		loft = 0.28,
		description = "Runes swirl around the head. Summons a magic circle on impact.",
	},
	{
		id = "Thunderstrike",
		name = "Thunderstrike",
		rarity = "Legendary",
		price = 500_000,
		powerMult = 3.2,
		feedRadius = 70,
		coinMult = 2,
		loft = 0.3,
		description = "Crackles with storm energy. Calls lightning down where the ball lands.",
	},
	{
		id = "InfernoReaper",
		name = "Inferno Reaper",
		rarity = "Mythic",
		price = 6_000_000,
		powerMult = 4.3,
		feedRadius = 90,
		coinMult = 2.6,
		loft = 0.32,
		description = "Turns every shot into a meteor. The ground melts on impact.",
	},
	{
		id = "CelestialSovereign",
		name = "Celestial Sovereign",
		rarity = "Divine",
		price = 80_000_000,
		powerMult = 6,
		feedRadius = 120,
		coinMult = 3.5,
		loft = 0.35,
		description = "A club of starlight. Heaven itself answers where the ball falls.",
	},
}

local BY_ID: { [string]: Club } = {}
for _, club in LIST do
	BY_ID[club.id] = club
end

local module = {}
module.List = LIST
module.ById = BY_ID
module.Default = "RustyPutter"

function module.get(id: string?): Club
	return (id and BY_ID[id]) or BY_ID[module.Default]
end

return module
