-- Unit tests for the pure shared modules. Run with:  lune run tests/run.luau
local fs = require("@lune/fs")
local luau = require("@lune/luau")
local roblox = require("@lune/roblox")

local SHARED = "src/shared/"
local loaded = {}

local function load(name: string)
	if loaded[name] then
		return loaded[name]
	end
	local env = setmetatable({
		Vector3 = roblox.Vector3, Vector2 = roblox.Vector2, CFrame = roblox.CFrame,
		Color3 = roblox.Color3, ColorSequence = roblox.ColorSequence,
		ColorSequenceKeypoint = roblox.ColorSequenceKeypoint, NumberSequence = roblox.NumberSequence,
		NumberSequenceKeypoint = roblox.NumberSequenceKeypoint, NumberRange = roblox.NumberRange,
		Enum = roblox.Enum, UDim2 = roblox.UDim2,
	}, { __index = _G })
	local source = fs.readFile(SHARED .. name .. ".luau")
	local fn = luau.load(source, { debugName = name, environment = env })
	loaded[name] = fn()
	return loaded[name]
end

local passed, failed = 0, 0
local function check(label: string, cond: boolean, detail: any?)
	if cond then
		passed += 1
	else
		failed += 1
		print("FAIL: " .. label, detail or "")
	end
end
local function near(a: number, b: number, eps: number?): boolean
	return math.abs(a - b) <= (eps or 1e-4)
end

local Config = load("Config")
local Clubs = load("Clubs")
local Rarities = load("Rarities")
local Trajectory = load("Trajectory")

-- format
check("format 999", Config.format(999) == "999", Config.format(999))
check("format 1500", Config.format(1500) == "1.50K", Config.format(1500))
check("format 25000", Config.format(25000) == "25.0K", Config.format(25000))
check("format 3.2M", Config.format(3_200_000) == "3.20M", Config.format(3_200_000))
check("format 80M", Config.format(80_000_000) == "80.0M", Config.format(80_000_000))

-- distance formula is monotonic in power, club and accuracy
check("distance grows with power", Config.distanceFor(1000, 1, 1) > Config.distanceFor(10, 1, 1))
check("distance grows with club", Config.distanceFor(100, 2, 0.5) > Config.distanceFor(100, 1, 0.5))
check("perfect beats good", Config.distanceFor(100, 1, 0.95) > Config.distanceFor(100, 1, 0.9))
check("negative power safe", Config.distanceFor(-5, 1, 1) > 0)

-- zones are contiguous and ordered
local prevEnd = 0
for _, z in Config.ZONES do
	check("zone contiguous " .. z.id, z.startDist == prevEnd, z.startDist)
	check("zone species exist " .. z.id, #z.species > 0)
	for _, sid in z.species do
		check("species defined " .. sid, Config.SPECIES[sid] ~= nil)
	end
	prevEnd = z.endDist
end
check("last zone ends at world end", prevEnd == Config.MAX_VISUAL_DISTANCE)
check("zoneAt 0", Config.zoneAt(0).id == "Meadow")
check("zoneAt 700", Config.zoneAt(700).id == "Savanna")
check("zoneAt beyond", Config.zoneAt(1e9).id == "Cosmos")

-- fairway runs along -Z, lateral along +X
local p = Config.fairwayPoint(100, 10)
check("fairway forward is -Z", near(p.Z, Config.TEE_ORIGIN.Z - 100), p)
check("fairway lateral is +X", near(p.X, Config.TEE_ORIGIN.X + 10), p)

-- clubs: one per rarity, strictly increasing
local prev = nil
for _, c in Clubs.List do
	check("rarity exists " .. c.id, Rarities.List[c.rarity] ~= nil)
	if prev then
		check("price increases " .. c.id, c.price > prev.price)
		check("power increases " .. c.id, c.powerMult > prev.powerMult)
		check("rarity order increases " .. c.id, Rarities.get(c.rarity).order > Rarities.get(prev.rarity).order)
	end
	prev = c
end
check("default club free", Clubs.get(nil).price == 0)
check("unknown club -> default", Clubs.get("nope").id == Clubs.Default)

-- pads increasing
for i = 2, #Config.PADS do
	check("pad gain increases " .. i, Config.PADS[i].gain > Config.PADS[i - 1].gain)
	check("pad req increases " .. i, Config.PADS[i].requiredPower > Config.PADS[i - 1].requiredPower)
end

-- trajectory endpoints + continuity
local start = roblox.Vector3.new(0, 4.6, -2.5)
local rest = Config.fairwayPoint(800, 30) + roblox.Vector3.new(0, 0.6, 0)
local f = Trajectory.build(start, rest, 0.3)
check("traj t=0 is start", (Trajectory.positionAt(f, 0) - start).Magnitude < 1e-3)
check("traj carry at flightTime", (Trajectory.positionAt(f, f.flightTime) - f.carry).Magnitude < 1e-3)
check("traj rest at end", (Trajectory.positionAt(f, Trajectory.totalTime(f)) - rest).Magnitude < 1e-3)
local maxY, prevPos, maxJump = -math.huge, Trajectory.positionAt(f, 0), 0
for i = 1, 600 do
	local pos = Trajectory.positionAt(f, Trajectory.totalTime(f) * i / 600)
	maxY = math.max(maxY, pos.Y)
	maxJump = math.max(maxJump, (pos - prevPos).Magnitude)
	prevPos = pos
end
check("traj apex reached", near(maxY, (start.Y + f.carry.Y) / 2 + f.apex, f.apex * 0.02), { maxY, f.apex })
check("traj no teleport", maxJump < 20, maxJump)

-- economy progression print-out (sanity, not asserted)
print("\npower   club            acc   dist(m)   coins/shot")
for _, power in { 10, 300, 5_000, 100_000, 1_000_000, 20_000_000 } do
	for _, cid in { "RustyPutter", "FrostIron", "Thunderstrike", "CelestialSovereign" } do
		local c = Clubs.get(cid)
		local d = Config.distanceFor(power, c.powerMult, 0.95)
		local coins = d * Config.COINS_PER_STUD * Config.coinMultiplier(0, c.coinMult, 0)
		print(string.format("%-7s %-15s %.2f  %-9s %s", Config.format(power), cid, 0.95, Config.format(d), Config.format(coins)))
	end
end

print(string.format("\n%d passed, %d failed", passed, failed))
if failed > 0 then
	error("tests failed")
end
