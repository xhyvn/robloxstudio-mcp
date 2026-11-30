--!strict
-- Renders every player's golf ball flight, landing effects and (for your own
-- shots) the cinematic follow camera + live distance counter.

local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")

local Shared = ReplicatedStorage:WaitForChild("Shared")
local Config = require(Shared:WaitForChild("Config"))
local Trajectory = require(Shared:WaitForChild("Trajectory"))
local Effects = require(Shared:WaitForChild("Effects"))
local Rarities = require(Shared:WaitForChild("Rarities"))

local UI = require(script.Parent:WaitForChild("UI"))

local player = Players.LocalPlayer
local camera = workspace.CurrentCamera

local BallVisual = {}
local balls: { [string]: BasePart } = {}
local following = false

local function newBall(rarityId: string): Part
	local r = Rarities.get(rarityId)
	local ball = Instance.new("Part")
	ball.Name = "GolfBall"
	ball.Shape = Enum.PartType.Ball
	ball.Size = Vector3.one * (1.1 + r.order * 0.2)
	ball.Color = Color3.new(1, 1, 1)
	ball.Material = Enum.Material.SmoothPlastic
	ball.Anchored = true
	ball.CanCollide = false
	ball.CanQuery = false
	ball.CanTouch = false
	ball.CastShadow = true
	Effects.decorateBall(ball, rarityId)
	local folder = workspace:FindFirstChild("Effects")
	if not folder then
		folder = Instance.new("Folder")
		folder.Name = "Effects"
		folder.Parent = workspace
	end
	ball.Parent = folder
	return ball
end

local function followCamera(ball: BasePart, flight: Trajectory.Flight, startTime: number)
	following = true
	camera.CameraType = Enum.CameraType.Scriptable
	local back = -Config.FAIRWAY_DIR
	local camPos = camera.CFrame.Position
	local lastZone = ""
	RunService:BindToRenderStep("GolfFollow", Enum.RenderPriority.Camera.Value + 1, function(dt)
		if not ball.Parent then
			return
		end
		local t = os.clock() - startTime
		local pos = ball.Position
		local ahead = Trajectory.positionAt(flight, math.min(t + 0.25, Trajectory.totalTime(flight)))
		local vel = ahead - pos
		local speedBack = math.clamp(vel.Magnitude * 0.6, 18, 80)
		local desired = pos + back * speedBack + Vector3.new(0, 10 + speedBack * 0.25, 0) + Config.FAIRWAY_DIR:Cross(Vector3.yAxis) * 6
		camPos = camPos:Lerp(desired, math.clamp(dt * 6, 0, 1))
		camera.CFrame = CFrame.lookAt(camPos, pos)
		camera.FieldOfView = 70 + math.clamp(vel.Magnitude * 0.08, 0, 20)

		local dist = math.max(0, (pos - Config.TEE_ORIGIN):Dot(Config.FAIRWAY_DIR))
		local zone = Config.zoneAt(dist)
		UI.distanceShow(dist, zone.name, zone.fog:Lerp(Color3.new(1, 1, 1), 0.3))
		if zone.name ~= lastZone and lastZone ~= "" then
			UI.result({ { text = "ENTERED " .. string.upper(zone.name) .. "!", color = zone.fog:Lerp(Color3.new(1, 1, 1), 0.4), size = 36 } })
		end
		lastZone = zone.name
	end)
end

local function stopFollow()
	if not following then
		return
	end
	following = false
	RunService:UnbindFromRenderStep("GolfFollow")
	TweenService:Create(camera, TweenInfo.new(0.6), { FieldOfView = 70 }):Play()
	camera.CameraType = Enum.CameraType.Custom
	UI.distanceHide()
end

function BallVisual.onLaunched(payload: any)
	local isMine = payload.userId == player.UserId
	local flight = Trajectory.build(payload.start, payload.rest, payload.loft)
	local ball = newBall(payload.rarity)
	ball.Position = flight.start
	balls[payload.id] = ball

	Effects.playSwing(flight.start, payload.rarity)
	if isMine then
		if payload.perfect then
			UI.result({ { text = "⭐ PERFECT SHOT! ⭐", color = Color3.fromRGB(255, 230, 90), size = 52 } })
		elseif payload.accuracy > 0.75 then
			UI.result({ { text = "GREAT!", color = Color3.fromRGB(140, 255, 140), size = 40 } })
		end
		Effects.shake(0.25, 0.25)
	end

	local startTime = os.clock()
	local landed = false
	if isMine then
		followCamera(ball, flight, startTime)
	end
	local conn: RBXScriptConnection
	conn = RunService.Heartbeat:Connect(function()
		local t = os.clock() - startTime
		ball.Position = Trajectory.positionAt(flight, t)
		if not landed and t >= flight.flightTime then
			landed = true
			-- only play heavy effects for nearby balls or your own
			local near = (camera.CFrame.Position - flight.carry).Magnitude < 1500
			if isMine or near then
				Effects.playLanding(flight.carry, payload.rarity, isMine)
			end
		end
		if t >= Trajectory.totalTime(flight) then
			conn:Disconnect()
			ball.Position = flight.rest
		end
	end)
end

function BallVisual.onLanded(payload: any)
	local ball = balls[payload.id]
	balls[payload.id] = nil
	local isMine = payload.userId == player.UserId
	if isMine then
		local lines = {
			{ text = Config.format(payload.distance) .. " m", color = Color3.fromRGB(120, 220, 255), size = 64 },
			{ text = "+🪙 " .. Config.format(payload.distanceCoins), color = Color3.fromRGB(255, 215, 70), size = 44 },
		}
		if payload.fed then
			table.insert(lines, {
				text = string.format("🍖 FED A %s! +🪙 %s", string.upper(payload.fed.name), Config.format(payload.fed.coins)),
				color = Color3.fromRGB(255, 140, 190),
				size = 44,
			})
		end
		if payload.newBest then
			table.insert(lines, { text = "🏆 NEW BEST DISTANCE!", color = Color3.fromRGB(255, 240, 120), size = 40 })
		end
		if payload.distance > Config.MAX_VISUAL_DISTANCE then
			table.insert(lines, { text = "🌌 Beyond World's End!", color = Color3.fromRGB(200, 150, 255), size = 34 })
		end
		UI.result(lines)
		task.delay(1.8, stopFollow)
	end
	if ball then
		task.delay(if isMine then 1.8 else 1, function()
			TweenService:Create(ball, TweenInfo.new(0.5), { Transparency = 1, Size = Vector3.one * 0.1 }):Play()
			task.wait(0.55)
			ball:Destroy()
		end)
	end
end

function BallVisual.onAnimalFed(_model: Model?, position: Vector3)
	if (camera.CFrame.Position - position).Magnitude < 1500 then
		Effects.playFeed(position)
	end
end

function BallVisual.isFollowing(): boolean
	return following
end

return BallVisual
