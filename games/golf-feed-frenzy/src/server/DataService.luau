--!strict
-- Player save data with DataStore persistence (falls back to memory-only
-- when Studio API access is disabled).

local DataStoreService = game:GetService("DataStoreService")
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Config = require(ReplicatedStorage:WaitForChild("Shared"):WaitForChild("Config"))
local Clubs = require(ReplicatedStorage.Shared:WaitForChild("Clubs"))

export type Data = {
	coins: number,
	power: number,
	rebirths: number,
	best: number,
	clubs: { [string]: boolean },
	equipped: string,
	fed: { [string]: number },
	totalFed: number,
	swings: number,
}

local STORE_NAME = "GolfFeedFrenzy_v1"
local AUTOSAVE_INTERVAL = 120

local store: DataStore? = nil
do
	local ok, result = pcall(function()
		return DataStoreService:GetDataStore(STORE_NAME)
	end)
	if ok then
		store = result
	else
		warn("[DataService] DataStore unavailable, progress will not save:", result)
	end
end

local DataService = {}
local cache: { [Player]: Data } = {}
local canSave: { [Player]: boolean } = {}

local function defaults(): Data
	return {
		coins = 0,
		power = Config.START_POWER,
		rebirths = 0,
		best = 0,
		clubs = { [Clubs.Default] = true },
		equipped = Clubs.Default,
		fed = {},
		totalFed = 0,
		swings = 0,
	}
end

local function reconcile(saved: any): Data
	local data = defaults()
	if type(saved) ~= "table" then
		return data
	end
	for k, v in saved do
		if (data :: any)[k] ~= nil and type(v) == type((data :: any)[k]) then
			(data :: any)[k] = v
		end
	end
	data.clubs[Clubs.Default] = true
	if not Clubs.ById[data.equipped] or not data.clubs[data.equipped] then
		data.equipped = Clubs.Default
	end
	return data
end

local function key(player: Player): string
	return "player_" .. player.UserId
end

function DataService.load(player: Player): Data
	local saved = nil
	local ok = false
	if store then
		for attempt = 1, 3 do
			local success, result = pcall(function()
				return (store :: DataStore):GetAsync(key(player))
			end)
			if success then
				ok = true
				saved = result
				break
			end
			warn(string.format("[DataService] load attempt %d failed for %s: %s", attempt, player.Name, tostring(result)))
			task.wait(1.5 * attempt)
		end
	end
	local data = reconcile(saved)
	cache[player] = data
	-- Only save if we loaded successfully, otherwise we could wipe real data.
	canSave[player] = ok
	return data
end

function DataService.get(player: Player): Data?
	return cache[player]
end

function DataService.save(player: Player)
	local data = cache[player]
	if not (store and data and canSave[player]) then
		return
	end
	local ok, err = pcall(function()
		(store :: DataStore):SetAsync(key(player), data)
	end)
	if not ok then
		warn("[DataService] save failed for", player.Name, err)
	end
end

function DataService.release(player: Player)
	DataService.save(player)
	cache[player] = nil
	canSave[player] = nil
end

function DataService.indexBonus(data: Data): number
	local count = 0
	for _ in data.fed do
		count += 1
	end
	return count * Config.INDEX_BONUS_PER_SPECIES
end

task.spawn(function()
	while true do
		task.wait(AUTOSAVE_INTERVAL)
		for player in cache do
			task.spawn(DataService.save, player)
		end
	end
end)

game:BindToClose(function()
	if RunService:IsStudio() and not store then
		return
	end
	local threads = 0
	for _, player in Players:GetPlayers() do
		threads += 1
		task.spawn(function()
			DataService.save(player)
			threads -= 1
		end)
	end
	local start = os.clock()
	while threads > 0 and os.clock() - start < 25 do
		task.wait(0.1)
	end
end)

return DataService
