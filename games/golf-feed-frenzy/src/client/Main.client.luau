--!strict
-- Golf Feed Frenzy - client entry point: swing meter, training, menus,
-- zone atmosphere.

local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")
local Lighting = game:GetService("Lighting")

local Shared = ReplicatedStorage:WaitForChild("Shared")
local Config = require(Shared:WaitForChild("Config"))

local UI = require(script.Parent:WaitForChild("UI"))
local BallVisual = require(script.Parent:WaitForChild("BallVisual"))

local Remotes = ReplicatedStorage:WaitForChild("Remotes")
local RequestSwing = Remotes:WaitForChild("RequestSwing") :: RemoteEvent
local BallLaunched = Remotes:WaitForChild("BallLaunched") :: RemoteEvent
local BallLanded = Remotes:WaitForChild("BallLanded") :: RemoteEvent
local AnimalFed = Remotes:WaitForChild("AnimalFed") :: RemoteEvent
local Train = Remotes:WaitForChild("Train") :: RemoteEvent
local DataUpdate = Remotes:WaitForChild("DataUpdate") :: RemoteEvent
local Notify = Remotes:WaitForChild("Notify") :: RemoteEvent
local OpenShop = Remotes:WaitForChild("OpenShop") :: RemoteEvent
local BuyClub = Remotes:WaitForChild("BuyClub") :: RemoteFunction
local EquipClub = Remotes:WaitForChild("EquipClub") :: RemoteFunction
local Rebirth = Remotes:WaitForChild("Rebirth") :: RemoteFunction
local GetData = Remotes:WaitForChild("GetData") :: RemoteFunction

local player = Players.LocalPlayer

---------------------------------------------------------------- state
local autoTrain = false
local currentPad: number? = nil

local function onTee(): boolean
	local character = player.Character
	local root = character and character:FindFirstChild("HumanoidRootPart") :: BasePart?
	if not root then
		return false
	end
	local o = Config.TEE_ORIGIN
	return Vector3.new(root.Position.X - o.X, 0, root.Position.Z - o.Z).Magnitude <= Config.TEE_RADIUS
end

local function doTrain()
	if currentPad == nil then
		return
	end
	Train:FireServer()
end

---------------------------------------------------------------- UI
UI.init({
	onBuy = function(id)
		local ok, msg = BuyClub:InvokeServer(id)
		if not ok then
			UI.notify(tostring(msg), Color3.fromRGB(255, 120, 120))
		end
	end,
	onEquip = function(id)
		EquipClub:InvokeServer(id)
	end,
	onRebirth = function()
		local ok, msg = Rebirth:InvokeServer()
		if not ok then
			UI.notify(tostring(msg), Color3.fromRGB(255, 120, 120))
		end
	end,
	onTrain = doTrain,
	onAutoTrain = function(on)
		autoTrain = on
	end,
})

DataUpdate.OnClientEvent:Connect(function(data)
	local prev = UI.getData()
	if prev and data.power > prev.power and currentPad then
		UI.floatGain("+" .. Config.format(data.power - prev.power) .. " 💪")
	end
	UI.setData(data)
end)

Notify.OnClientEvent:Connect(function(text, color)
	UI.notify(text, color)
end)

OpenShop.OnClientEvent:Connect(function()
	UI.openShop()
end)

BallLaunched.OnClientEvent:Connect(BallVisual.onLaunched)
BallLanded.OnClientEvent:Connect(BallVisual.onLanded)
AnimalFed.OnClientEvent:Connect(BallVisual.onAnimalFed)

task.spawn(function()
	local data = GetData:InvokeServer()
	if data then
		UI.setData(data)
	end
end)

---------------------------------------------------------------- swing meter
local meterActive = false
local meterStart = 0
local METER_SPEED = 1.15 -- full sweeps per second

local function meterAlpha(): number
	local t = (os.clock() - meterStart) * METER_SPEED
	-- ping-pong 0..1..0 with a smooth ease so the center is a bit faster
	local x = t % 2
	local a = if x <= 1 then x else 2 - x
	return a
end

local function startMeter()
	meterActive = true
	meterStart = os.clock() + math.random() * 0.5
	UI.meterShow()
end

local function stopMeter()
	meterActive = false
	local a = meterAlpha()
	UI.meterSet(a)
	local accuracy = 1 - math.abs(a - 0.5) * 2
	task.delay(0.25, UI.meterHide)
	RequestSwing:FireServer(accuracy)
end

RunService.RenderStepped:Connect(function()
	if meterActive then
		UI.meterSet(meterAlpha())
	end
end)

local lastSwingClient = 0
local function onClubActivated()
	if BallVisual.isFollowing() then
		return
	end
	if meterActive then
		stopMeter()
		lastSwingClient = os.clock()
		return
	end
	if os.clock() - lastSwingClient < Config.SWING_COOLDOWN then
		return
	end
	if not onTee() then
		UI.notify("Go to the tee island to swing! ⛳", Color3.fromRGB(255, 200, 120))
		return
	end
	startMeter()
end

local function hookTool(tool: Instance)
	if tool:IsA("Tool") and tool:GetAttribute("IsGolfClub") and not tool:GetAttribute("Hooked") then
		tool:SetAttribute("Hooked", true)
		tool.Activated:Connect(onClubActivated)
		tool.Unequipped:Connect(function()
			if meterActive then
				meterActive = false
				UI.meterHide()
			end
		end)
	end
end

local function watchContainer(container: Instance)
	for _, c in container:GetChildren() do
		hookTool(c)
	end
	container.ChildAdded:Connect(hookTool)
end

player.CharacterAdded:Connect(function(character)
	watchContainer(character)
	watchContainer(player:WaitForChild("Backpack"))
end)
if player.Character then
	watchContainer(player.Character)
end
watchContainer(player:WaitForChild("Backpack"))

---------------------------------------------------------------- training pads + hints
task.spawn(function()
	local autoTimer = 0
	while true do
		local dt = task.wait(0.1)
		local character = player.Character
		local root = character and character:FindFirstChild("HumanoidRootPart") :: BasePart?
		local data = UI.getData()
		currentPad = nil
		if root and data then
			for i, pad in Config.PADS do
				local p = Config.padPosition(i)
				if Vector3.new(root.Position.X - p.X, 0, root.Position.Z - p.Z).Magnitude <= Config.PAD_RADIUS then
					currentPad = i
					local locked = data.power < pad.requiredPower
					local mult = Config.trainMultiplier(data.rebirths)
					UI.trainShow(
						if locked
							then string.format("🔒 %s\nNeed %s 💪", pad.name, Config.format(pad.requiredPower))
							else string.format("💪 TRAIN\n+%s", Config.format(pad.gain * mult)),
						locked
					)
					break
				end
			end
		end
		if currentPad == nil then
			UI.trainHide()
		end

		if autoTrain and currentPad then
			autoTimer += dt
			if autoTimer >= 0.25 then
				autoTimer = 0
				doTrain()
			end
		end

		-- contextual hint
		if BallVisual.isFollowing() then
			UI.setHint("")
		elseif meterActive then
			UI.setHint("Click again when the marker is in the WHITE zone!")
		elseif currentPad then
			UI.setHint("Click TRAIN (or turn on AUTO TRAIN) to grow your Power")
		elseif onTee() then
			local tool = character and character:FindFirstChildOfClass("Tool")
			UI.setHint(if tool then "Click to start your swing!" else "Equip your club (press 1) to swing")
		else
			UI.setHint("Tee island = swing  •  Training Grounds = more Power")
		end
	end
end)

---------------------------------------------------------------- zone atmosphere
task.spawn(function()
	local camera = workspace.CurrentCamera
	local lastZone = ""
	local clockFor: { [string]: number } = { Meadow = 14.5, Savanna = 16.5, Tundra = 12, Volcano = 18.2, Cosmos = 0 }
	while true do
		task.wait(0.4)
		local dist = math.max(0, (camera.CFrame.Position - Config.TEE_ORIGIN):Dot(Config.FAIRWAY_DIR))
		local zone = Config.zoneAt(dist)
		if zone.id ~= lastZone then
			lastZone = zone.id
			local atmosphere = Lighting:FindFirstChildOfClass("Atmosphere")
			if atmosphere then
				TweenService:Create(atmosphere, TweenInfo.new(1.5), { Color = zone.fog, Density = if zone.id == "Cosmos" then 0.12 else 0.15 }):Play()
			end
			local cc = Lighting:FindFirstChild("ZoneTint") :: ColorCorrectionEffect?
			if cc then
				TweenService:Create(cc, TweenInfo.new(1.5), { TintColor = zone.tint }):Play()
			end
			TweenService:Create(Lighting, TweenInfo.new(1.5), { ClockTime = clockFor[zone.id] or 14.5 }):Play()
		end
	end
end)

