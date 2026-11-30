--!strict
-- Golf Feed Frenzy - server entry point.

local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local TweenService = game:GetService("TweenService")
local HttpService = game:GetService("HttpService")

local Shared = ReplicatedStorage:WaitForChild("Shared")
local Config = require(Shared:WaitForChild("Config"))
local Clubs = require(Shared:WaitForChild("Clubs"))
local Trajectory = require(Shared:WaitForChild("Trajectory"))

local DataService = require(script.Parent:WaitForChild("DataService"))
local MapBuilder = require(script.Parent:WaitForChild("MapBuilder"))
local AnimalService = require(script.Parent:WaitForChild("AnimalService"))
local ClubFactory = require(script.Parent:WaitForChild("ClubFactory"))

local Remotes = ReplicatedStorage:WaitForChild("Remotes")
local R = {
	RequestSwing = Remotes:WaitForChild("RequestSwing") :: RemoteEvent,
	BallLaunched = Remotes:WaitForChild("BallLaunched") :: RemoteEvent,
	BallLanded = Remotes:WaitForChild("BallLanded") :: RemoteEvent,
	AnimalFed = Remotes:WaitForChild("AnimalFed") :: RemoteEvent,
	Train = Remotes:WaitForChild("Train") :: RemoteEvent,
	DataUpdate = Remotes:WaitForChild("DataUpdate") :: RemoteEvent,
	Notify = Remotes:WaitForChild("Notify") :: RemoteEvent,
	OpenShop = Remotes:WaitForChild("OpenShop") :: RemoteEvent,
	BuyClub = Remotes:WaitForChild("BuyClub") :: RemoteFunction,
	EquipClub = Remotes:WaitForChild("EquipClub") :: RemoteFunction,
	Rebirth = Remotes:WaitForChild("Rebirth") :: RemoteFunction,
	GetData = Remotes:WaitForChild("GetData") :: RemoteFunction,
}

workspace.FallenPartsDestroyHeight = -60

---------------------------------------------------------------- world
local shopPrompt = MapBuilder.build()
AnimalService.start()

shopPrompt.Triggered:Connect(function(player)
	R.OpenShop:FireClient(player)
end)

---------------------------------------------------------------- session state
type Session = {
	lastSwing: number,
	lastTrain: number,
	swinging: boolean,
}
local sessions: { [Player]: Session } = {}

local function notify(player: Player, text: string, color: Color3?)
	R.Notify:FireClient(player, text, color)
end

local function snapshot(player: Player)
	local data = DataService.get(player)
	if not data then
		return nil
	end
	return {
		coins = data.coins,
		power = data.power,
		rebirths = data.rebirths,
		best = data.best,
		clubs = data.clubs,
		equipped = data.equipped,
		fed = data.fed,
		totalFed = data.totalFed,
		swings = data.swings,
		indexBonus = DataService.indexBonus(data),
		rebirthCost = Config.rebirthCost(data.rebirths),
	}
end

local function push(player: Player)
	local data = DataService.get(player)
	if not data then
		return
	end
	R.DataUpdate:FireClient(player, snapshot(player))
	local ls = player:FindFirstChild("leaderstats")
	if ls then
		local best = ls:FindFirstChild("Best") :: IntValue
		local coins = ls:FindFirstChild("Coins") :: IntValue
		local rebirths = ls:FindFirstChild("Rebirths") :: IntValue
		best.Value = math.floor(data.best)
		coins.Value = math.floor(math.min(data.coins, 2 ^ 53))
		rebirths.Value = data.rebirths
	end
end

local function giveClub(player: Player)
	local data = DataService.get(player)
	if not data then
		return
	end
	local function strip(container: Instance?)
		if not container then
			return
		end
		for _, item in container:GetChildren() do
			if item:IsA("Tool") and item:GetAttribute("IsGolfClub") then
				item:Destroy()
			end
		end
	end
	local character = player.Character
	strip(player:FindFirstChildOfClass("Backpack"))
	strip(character)

	local tool = ClubFactory.build(data.equipped)
	local backpack = player:FindFirstChildOfClass("Backpack")
	if not backpack then
		return
	end
	tool.Parent = backpack
	local humanoid = character and character:FindFirstChildOfClass("Humanoid")
	if humanoid then
		humanoid:EquipTool(tool)
	end
end

---------------------------------------------------------------- players
local function setupLeaderstats(player: Player)
	local ls = Instance.new("Folder")
	ls.Name = "leaderstats"
	for _, name in { "Best", "Coins", "Rebirths" } do
		local v = Instance.new("IntValue")
		v.Name = name
		v.Parent = ls
	end
	ls.Parent = player
end

local function onPlayerAdded(player: Player)
	setupLeaderstats(player)
	sessions[player] = { lastSwing = 0, lastTrain = 0, swinging = false }
	DataService.load(player)
	if not player.Parent then
		DataService.release(player)
		return
	end
	player.CharacterAdded:Connect(function()
		task.wait(0.2)
		giveClub(player)
	end)
	if player.Character then
		giveClub(player)
	end
	push(player)
end

Players.PlayerAdded:Connect(onPlayerAdded)
for _, player in Players:GetPlayers() do
	task.spawn(onPlayerAdded, player)
end

Players.PlayerRemoving:Connect(function(player)
	sessions[player] = nil
	DataService.release(player)
end)

R.GetData.OnServerInvoke = function(player)
	local start = os.clock()
	while not DataService.get(player) and os.clock() - start < 15 do
		task.wait(0.1)
	end
	return snapshot(player)
end

---------------------------------------------------------------- swinging
local function onTee(position: Vector3): boolean
	local o = Config.TEE_ORIGIN
	local flat = Vector3.new(position.X - o.X, 0, position.Z - o.Z)
	return flat.Magnitude <= Config.TEE_RADIUS and math.abs(position.Y - o.Y) < 12
end

local function swingAnimation(tool: Tool)
	local base = CFrame.new()
	local back = TweenService:Create(tool, TweenInfo.new(0.16, Enum.EasingStyle.Quad, Enum.EasingDirection.Out), { Grip = base * CFrame.Angles(math.rad(-110), 0, math.rad(20)) })
	local through = TweenService:Create(tool, TweenInfo.new(0.12, Enum.EasingStyle.Quad, Enum.EasingDirection.In), { Grip = base * CFrame.Angles(math.rad(120), 0, math.rad(-25)) })
	local reset = TweenService:Create(tool, TweenInfo.new(0.35, Enum.EasingStyle.Back, Enum.EasingDirection.Out), { Grip = base })
	back:Play()
	back.Completed:Wait()
	through:Play()
	through.Completed:Wait()
	task.delay(0.4, function()
		if tool.Parent then
			reset:Play()
		end
	end)
end

R.RequestSwing.OnServerEvent:Connect(function(player, accuracy: any)
	if typeof(accuracy) ~= "number" or accuracy ~= accuracy then
		return
	end
	accuracy = math.clamp(accuracy, 0, 1)
	local session = sessions[player]
	local data = DataService.get(player)
	if not (session and data) or session.swinging then
		return
	end
	local now = os.clock()
	if now - session.lastSwing < Config.SWING_COOLDOWN then
		return
	end
	local character = player.Character
	local root = character and character:FindFirstChild("HumanoidRootPart") :: BasePart?
	local tool = character and character:FindFirstChildOfClass("Tool")
	if not (root and tool and tool:GetAttribute("IsGolfClub")) then
		return
	end
	if not onTee(root.Position) then
		notify(player, "Walk onto the tee island to swing!", Color3.fromRGB(255, 120, 120))
		return
	end
	session.lastSwing = now
	session.swinging = true

	local club = Clubs.get(data.equipped)
	local distance = Config.distanceFor(data.power, club.powerMult, accuracy)
	local perfect = accuracy >= Config.PERFECT_THRESHOLD
	local spread = (1 - accuracy) * math.min(distance * 0.12, 140)
	local lateral = math.clamp(root.Position.X + (math.random() * 2 - 1) * spread, -Config.FAIRWAY_WIDTH / 2 + 15, Config.FAIRWAY_WIDTH / 2 - 15)
	local visualDist = math.min(distance, Config.MAX_VISUAL_DISTANCE - 40)

	-- face down the fairway and swing
	root.CFrame = CFrame.lookAt(root.Position, root.Position + Config.FAIRWAY_DIR)
	local start = root.Position + Config.FAIRWAY_DIR * 2.5
	start = Vector3.new(start.X, Config.TEE_ORIGIN.Y + 0.6, start.Z)
	local startDist = (start - Config.TEE_ORIGIN):Dot(Config.FAIRWAY_DIR)
	local rest = Config.fairwayPoint(startDist + visualDist, lateral) + Vector3.new(0, 0.6, 0)
	local flight = Trajectory.build(start, rest, club.loft)

	swingAnimation(tool)

	local shotId = HttpService:GenerateGUID(false)
	R.BallLaunched:FireAllClients({
		id = shotId,
		userId = player.UserId,
		start = start,
		rest = rest,
		loft = club.loft,
		rarity = club.rarity,
		distance = distance,
		perfect = perfect,
		accuracy = accuracy,
	})
	session.swinging = false

	task.delay(Trajectory.totalTime(flight), function()
		local d = DataService.get(player)
		if not d then
			return
		end
		local coinMult = Config.coinMultiplier(d.rebirths, club.coinMult, DataService.indexBonus(d))
		local distanceCoins = math.floor(distance * Config.COINS_PER_STUD * coinMult)
		local fedInfo = nil
		local feedCoins = 0
		local animal = AnimalService.findNear(rest, club.feedRadius)
		if animal then
			local sp = animal.species
			feedCoins = math.floor(sp.reward * coinMult * (if perfect then 1.5 else 1))
			local firstTime = d.fed[sp.id] == nil
			d.fed[sp.id] = (d.fed[sp.id] or 0) + 1
			d.totalFed += 1
			AnimalService.feed(animal, rest)
			R.AnimalFed:FireAllClients(animal.model, animal.root.Position)
			fedInfo = { species = sp.id, name = sp.name, coins = feedCoins, firstTime = firstTime }
			if firstTime then
				notify(player, string.format("NEW ANIMAL IN INDEX: %s! (+%d%% coins forever)", sp.name, Config.INDEX_BONUS_PER_SPECIES * 100), Color3.fromRGB(255, 200, 80))
			end
		end
		local newBest = distance > d.best
		if newBest then
			d.best = distance
		end
		d.coins += distanceCoins + feedCoins
		d.swings += 1

		R.BallLanded:FireAllClients({
			id = shotId,
			userId = player.UserId,
			position = rest,
			rarity = club.rarity,
			distance = distance,
			distanceCoins = distanceCoins,
			fed = fedInfo,
			newBest = newBest,
			perfect = perfect,
		})
		push(player)
	end)
end)

---------------------------------------------------------------- training
R.Train.OnServerEvent:Connect(function(player)
	local session = sessions[player]
	local data = DataService.get(player)
	if not (session and data) then
		return
	end
	local now = os.clock()
	if now - session.lastTrain < Config.TRAIN_COOLDOWN then
		return
	end
	local character = player.Character
	local root = character and character:FindFirstChild("HumanoidRootPart") :: BasePart?
	if not root then
		return
	end
	for i, pad in Config.PADS do
		local p = Config.padPosition(i)
		local flat = Vector3.new(root.Position.X - p.X, 0, root.Position.Z - p.Z)
		if flat.Magnitude <= Config.PAD_RADIUS + 2 and math.abs(root.Position.Y - p.Y) < 10 then
			if data.power < pad.requiredPower then
				notify(player, string.format("%s needs %s Power!", pad.name, Config.format(pad.requiredPower)), Color3.fromRGB(255, 120, 120))
				session.lastTrain = now + 1
				return
			end
			session.lastTrain = now
			data.power += pad.gain * Config.trainMultiplier(data.rebirths)
			push(player)
			return
		end
	end
end)

---------------------------------------------------------------- shop / rebirth
R.BuyClub.OnServerInvoke = function(player, clubId: any)
	local data = DataService.get(player)
	if not data or type(clubId) ~= "string" then
		return false, "Invalid"
	end
	local club = Clubs.ById[clubId]
	if not club then
		return false, "Unknown club"
	end
	if data.clubs[clubId] then
		return false, "Already owned"
	end
	if data.coins < club.price then
		return false, "Not enough coins"
	end
	data.coins -= club.price
	data.clubs[clubId] = true
	data.equipped = clubId
	giveClub(player)
	push(player)
	notify(player, string.format("You got the %s %s!", club.rarity, club.name), Color3.fromRGB(120, 255, 140))
	return true, "Purchased"
end

R.EquipClub.OnServerInvoke = function(player, clubId: any)
	local data = DataService.get(player)
	if not data or type(clubId) ~= "string" or not data.clubs[clubId] or not Clubs.ById[clubId] then
		return false
	end
	data.equipped = clubId
	giveClub(player)
	push(player)
	return true
end

R.Rebirth.OnServerInvoke = function(player)
	local data = DataService.get(player)
	if not data then
		return false, "No data"
	end
	local cost = Config.rebirthCost(data.rebirths)
	if data.coins < cost then
		return false, "Need " .. Config.format(cost) .. " coins"
	end
	data.coins = 0
	data.power = Config.START_POWER
	data.rebirths += 1
	push(player)
	notify(player, string.format("REBIRTH %d! Training is now x%d", data.rebirths, Config.trainMultiplier(data.rebirths)), Color3.fromRGB(255, 160, 255))
	return true, "Rebirthed"
end

print("[GolfFeedFrenzy] server ready")
