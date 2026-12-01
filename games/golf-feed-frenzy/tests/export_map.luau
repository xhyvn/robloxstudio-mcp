-- Runs MapBuilder headless with Lune and dumps every part to JSON (for previews).
--   lune run tests/export_map.luau <out.json>
local fs = require("@lune/fs")
local luau = require("@lune/luau")
local roblox = require("@lune/roblox")
local serde = require("@lune/serde")
local process = require("@lune/process")

local game = roblox.Instance.new("DataModel")
local base = {
	Vector3 = roblox.Vector3, Vector2 = roblox.Vector2, CFrame = roblox.CFrame,
	Color3 = roblox.Color3, ColorSequence = roblox.ColorSequence,
	ColorSequenceKeypoint = roblox.ColorSequenceKeypoint, NumberSequence = roblox.NumberSequence,
	NumberSequenceKeypoint = roblox.NumberSequenceKeypoint, NumberRange = roblox.NumberRange,
	Enum = roblox.Enum, UDim2 = roblox.UDim2, UDim = roblox.UDim, Instance = roblox.Instance,
	Random = { new = function(seed)
		local s = seed or 1
		local function nxt()
			s = (s * 1103515245 + 12345) % 2147483648
			return s / 2147483648
		end
		return {
			NextNumber = function(_, a, b)
				if a == nil then return nxt() end
				return a + (b - a) * nxt()
			end,
			NextInteger = function(_, a, b) return a + math.floor(nxt() * (b - a + 1)) end,
		}
	end },
}
local function envFor(extra)
	for k, v in base do
		if extra[k] == nil then
			extra[k] = v
		end
	end
	return setmetatable(extra, { __index = _G })
end
local function load(path, env)
	return luau.load(fs.readFile(path), { debugName = path, environment = env })()
end
local Config = load("src/shared/Config.luau", envFor({}))

local shim = { WaitForChild = function(self) return self end }
local fakeGame = {
	GetService = function(_, name)
		if name == "ReplicatedStorage" then return shim end
		return game:GetService(name)
	end,
}
local MapBuilder = load("src/server/MapBuilder.luau", envFor({
	game = fakeGame,
	workspace = game:GetService("Workspace"),
	require = function() return Config end,
}))
MapBuilder.build()

local parts = {}
for _, d in game:GetService("Workspace"):GetDescendants() do
	if d:IsA("BasePart") and d.Transparency < 0.95 then
		-- Lune stores Position/Orientation separately from CFrame; merge them like Roblox does.
		local cf = d.CFrame
		local okP, pos = pcall(function()
			return d.Position
		end)
		if okP and pos ~= nil and cf.Position.Magnitude < 1e-6 then
			cf = roblox.CFrame.new(pos) * cf.Rotation
		end
		local okO, ori = pcall(function()
			return d.Orientation
		end)
		if okO and ori ~= nil and ori.Magnitude > 1e-6 then
			cf = roblox.CFrame.new(cf.Position) * roblox.CFrame.fromOrientation(math.rad(ori.X), math.rad(ori.Y), math.rad(ori.Z))
		end
		local rx, ry, rz = cf:ToEulerAnglesXYZ()
		table.insert(parts, {
			p = { cf.Position.X, cf.Position.Y, cf.Position.Z },
			r = { rx, ry, rz },
			s = { d.Size.X, d.Size.Y, d.Size.Z },
			c = { d.Color.R, d.Color.G, d.Color.B },
			shape = if d:IsA("Part") then d.Shape.Name else "Block",
			neon = d.Material == roblox.Enum.Material.Neon,
			t = d.Transparency,
		})
	end
end
fs.writeFile(process.args[1] or "map.json", serde.encode("json", parts))
print("parts:", #parts)
