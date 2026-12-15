--[[
STARFORGE X1 - measure an avatar's LeftFoot + LeftLowerLeg in Roblox Studio (edit mode).

Returns JSON in the format of fit/measured_avatar_left_leg.json, ready for
scripts/measured_body.py. run_tryon.py --measure OUT.json runs this and saves
the result; from the Command Bar, set RIG_PATH and print the returned string.

The rig should stand upright and unrotated (facing -Z). Collision fidelity of
the two parts is switched to PreciseConvexDecomposition while measuring and
restored afterwards.
]]
local RIG_PATH = (shared.STARFORGE_TRYON_CONFIG and shared.STARFORGE_TRYON_CONFIG.rigPath) or "STARFORGE_TryOn.MyAvatar"
local rig = workspace
for name in string.gmatch(RIG_PATH, "[^%.]+") do
	rig = rig:FindFirstChild(name)
	assert(rig, "rig not found at workspace." .. RIG_PATH)
end
local foot, leg = rig:FindFirstChild("LeftFoot"), rig:FindFirstChild("LeftLowerLeg")
assert(foot and leg, "LeftFoot / LeftLowerLeg missing (R15 rig needed)")

local before = { foot.CollisionFidelity, leg.CollisionFidelity }
foot.CollisionFidelity = Enum.CollisionFidelity.PreciseConvexDecomposition
leg.CollisionFidelity = Enum.CollisionFidelity.PreciseConvexDecomposition
task.wait(3)

local rp = RaycastParams.new()
rp.FilterType = Enum.RaycastFilterType.Include
rp.FilterDescendantsInstances = { foot, leg }
local fp = foot.Position

local bottom = math.huge
for ix = -10, 10 do
	for iz = -12, 12 do
		local o = Vector3.new(fp.X + ix * 0.04 * foot.Size.X / 0.8, fp.Y - 3, fp.Z + iz * 0.04 * foot.Size.Z / 0.96)
		local r = workspace:Raycast(o, Vector3.new(0, 6, 0), rp)
		if r then bottom = math.min(bottom, r.Position.Y) end
	end
end

local N, R = 24, 2.5
local function hitDist(o, d)
	local r = workspace:Raycast(o, d, rp)
	return r and (r.Position - o).Magnitude or nil
end
local function centre(y, cx, cz)
	local xm = hitDist(Vector3.new(cx - R, y, cz), Vector3.new(2 * R, 0, 0))
	local xp = hitDist(Vector3.new(cx + R, y, cz), Vector3.new(-2 * R, 0, 0))
	local zm = hitDist(Vector3.new(cx, y, cz - R), Vector3.new(0, 0, 2 * R))
	local zp = hitDist(Vector3.new(cx, y, cz + R), Vector3.new(0, 0, -2 * R))
	if not (xm and xp and zm and zp) then return nil end
	return (cx - R + xm + cx + R - xp) / 2, (cz - R + zm + cz + R - zp) / 2
end
local function r3(x) return math.round(x * 1000) / 1000 end
local function r4(x) return math.round(x * 10000) / 10000 end

local sections = {}
local cx, cz = fp.X, fp.Z
local top = (leg.Position.Y + leg.Size.Y / 2) - bottom
local k = 0
while true do
	local h = 0.01 + k * 0.055
	if h > top + 0.05 then break end
	local y = bottom + h
	local ncx, ncz = centre(y, cx, cz)
	if ncx then
		local c2x, c2z = centre(y, ncx, ncz)
		if c2x then ncx, ncz = c2x, c2z end
		local rs, ok = {}, true
		for i = 0, N - 1 do
			local th = i * 2 * math.pi / N
			local d = Vector3.new(math.cos(th), 0, math.sin(th))
			local t = hitDist(Vector3.new(ncx, y, ncz) + d * R, -d * 2 * R)
			if not t then ok = false break end
			table.insert(rs, r3(R - t))
		end
		if ok then
			table.insert(sections, { r3(h), r4(ncx - fp.X), r4(ncz - fp.Z), rs })
		end
		cx, cz = ncx, ncz
	end
	k += 1
end
foot.CollisionFidelity = before[1]
leg.CollisionFidelity = before[2]

local rf = rig:FindFirstChild("RightFoot")
return game:GetService("HttpService"):JSONEncode({
	label = "My avatar (measured in Roblox Studio)",
	how = "Horizontal raycast sections of the R15 LeftFoot + LeftLowerLeg, CollisionFidelity PreciseConvexDecomposition, edit mode, rig unrotated. 24 rays per section aimed at the section centre; r[k] is the distance from the centre to the first hit along theta = k*15 deg, dir = (cos theta, 0, sin theta) in Roblox axes. Avatar faces -Z (toe = -Z).",
	frame = "Roblox axes, relative to the LeftFoot part centre; h = height above the lowest point of the foot",
	foot_part_size = { r4(foot.Size.X), r4(foot.Size.Y), r4(foot.Size.Z) },
	lower_leg_part_size = { r4(leg.Size.X), r4(leg.Size.Y), r4(leg.Size.Z) },
	lower_leg_centre_rel_foot = { r4(leg.Position.X - fp.X), r4(leg.Position.Y - fp.Y), r4(leg.Position.Z - fp.Z) },
	bottom_rel_foot_centre_y = r4(bottom - fp.Y),
	right_leg_note = rf and (rf.Transparency >= 0.99 and "RightFoot has Transparency 1 (one-leg body)" or "RightFoot visible") or "no RightFoot",
	sections = sections,
})
