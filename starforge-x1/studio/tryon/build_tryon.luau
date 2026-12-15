--[[
STARFORGE X1 - try-on builder for Roblox Studio (edit mode).

Builds the shoe as a MeshPart from AssetService EditableMesh + EditableImage,
so nothing is uploaded to Roblox. The part only lives while the place is open
(EditableMesh content is not saved with the place); for a permanent, publishable
shoe import STARFORGE_LEFT.fbx / STARFORGE_RIGHT.fbx (see ROBLOX_IMPORT_GUIDE.md).

Input (set by run_tryon.py, or by hand from the Command Bar):
  shared.STARFORGE_TRYON_PAYLOAD = {
      mesh = <decoded STARFORGE_LEFT_mesh.json>,
      color = <STARFORGE_LEFT_color.b64 text>, normal = ..., metal = ..., rough = ...,
  }
  shared.STARFORGE_TRYON_CONFIG = {
      rigPath = "STARFORGE_TryOn.MyAvatar",  -- under workspace
      sides = "auto",        -- "auto" skips a foot whose Transparency is 1; or "left" / "right" / "both"
      removeOldShoes = true, -- destroy the rig's LeftShoe / RightShoe accessories first
      snapToGround = false,  -- move the rig so the lowest sole touches the Baseplate
  }
]]
local AssetService = game:GetService("AssetService")

local payload = shared.STARFORGE_TRYON_PAYLOAD
assert(payload and payload.mesh, "STARFORGE: payload missing - send it first (run_tryon.py)")
local cfg = shared.STARFORGE_TRYON_CONFIG or {}

local rig = workspace
for name in string.gmatch(cfg.rigPath or "MyAvatar", "[^%.]+") do
	rig = rig:FindFirstChild(name)
	assert(rig, "STARFORGE: rig not found at workspace." .. tostring(cfg.rigPath))
end

-- base64 -> buffer -------------------------------------------------------
local ALPHA = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
local DEC = {}
for i = 1, 64 do
	DEC[string.byte(ALPHA, i)] = i - 1
end
local function b64decode(s: string): buffer
	local n = #s
	local pad = (string.sub(s, -1) == "=" and 1 or 0) + (string.sub(s, -2, -2) == "=" and 1 or 0)
	local outLen = (n // 4) * 3 - pad
	local out = buffer.create(outLen)
	local o = 0
	for i = 1, n, 4 do
		local a, b, c, d = string.byte(s, i, i + 3)
		local x = DEC[a] * 262144 + DEC[b] * 4096 + (DEC[c] or 0) * 64 + (DEC[d] or 0)
		buffer.writeu8(out, o, x // 65536)
		if o + 1 < outLen then buffer.writeu8(out, o + 1, (x // 256) % 256) end
		if o + 2 < outLen then buffer.writeu8(out, o + 2, x % 256) end
		o += 3
	end
	return out
end

local function makeImage(b64: string, info)
	local w, h, ch = info.size[1], info.size[2], info.channels
	local raw = b64decode(b64)
	local rgba = buffer.create(w * h * 4)
	for i = 0, w * h - 1 do
		local r, g, b
		if ch == 3 then
			r, g, b = buffer.readu8(raw, i * 3), buffer.readu8(raw, i * 3 + 1), buffer.readu8(raw, i * 3 + 2)
		else
			r = buffer.readu8(raw, i)
			g, b = r, r
		end
		local o = i * 4
		buffer.writeu8(rgba, o, r)
		buffer.writeu8(rgba, o + 1, g)
		buffer.writeu8(rgba, o + 2, b)
		buffer.writeu8(rgba, o + 3, 255)
	end
	local img = AssetService:CreateEditableImage({ Size = Vector2.new(w, h) })
	img:WritePixelsBuffer(Vector2.zero, Vector2.new(w, h), rgba)
	return img
end

local function makeMesh(m, mirror: boolean)
	local em = AssetService:CreateEditableMesh()
	local P, N, U, F = m.positions, m.normals, m.uvs, m.faces
	local sx = mirror and -1 or 1
	local v, n, u = {}, {}, {}
	for i = 1, #P, 3 do
		table.insert(v, em:AddVertex(Vector3.new(sx * P[i], P[i + 1], P[i + 2])))
	end
	for i = 1, #N, 3 do
		table.insert(n, em:AddNormal(Vector3.new(sx * N[i], N[i + 1], N[i + 2])))
	end
	for i = 1, #U, 2 do
		table.insert(u, em:AddUV(Vector2.new(U[i], U[i + 1])))
	end
	for i = 1, #F, 9 do
		local a, b, c = i, i + 3, i + 6
		if mirror then
			b, c = c, b -- mirroring flips the winding
		end
		local fid = em:AddTriangle(v[F[a] + 1], v[F[b] + 1], v[F[c] + 1])
		em:SetFaceNormals(fid, { n[F[a + 1] + 1], n[F[b + 1] + 1], n[F[c + 1] + 1] })
		em:SetFaceUVs(fid, { u[F[a + 2] + 1], u[F[b + 2] + 1], u[F[c + 2] + 1] })
	end
	return em
end

-- old shoes ------------------------------------------------------------------
local log = {}
if cfg.removeOldShoes ~= false then
	for _, a in ipairs(rig:GetChildren()) do
		if a:IsA("Accessory") and (a.AccessoryType == Enum.AccessoryType.LeftShoe or a.AccessoryType == Enum.AccessoryType.RightShoe) then
			table.insert(log, "removed " .. a.Name)
			a:Destroy()
		end
	end
end
for _, old in ipairs(rig:GetChildren()) do
	if old.Name == "STARFORGE_LeftShoe" or old.Name == "STARFORGE_RightShoe" then
		old:Destroy()
	end
end

-- textures (shared by both shoes) ------------------------------------------------
local m = payload.mesh
local imgs = {
	color = makeImage(payload.color, m.images.color),
	normal = makeImage(payload.normal, m.images.normal),
	metal = makeImage(payload.metal, m.images.metal),
	rough = makeImage(payload.rough, m.images.rough),
}
task.wait()

local function wantSide(side)
	local foot = rig:FindFirstChild(side .. "Foot")
	if not foot then return false end
	local mode = cfg.sides or "auto"
	if mode == "both" then return true end
	if mode == "left" or mode == "right" then return string.lower(side) == mode end
	return foot.Transparency < 0.99
end

local parts = {}
for _, side in ipairs({ "Left", "Right" }) do
	if wantSide(side) then
		local mirror = side == "Right"
		local foot = rig[side .. "Foot"]
		local em = makeMesh(m, mirror)
		task.wait()
		local part = AssetService:CreateMeshPartAsync(Content.fromObject(em))
		part.Name = "STARFORGE_" .. side .. "Shoe"
		part.Material = Enum.Material.Plastic
		part.CanCollide, part.CanQuery, part.CanTouch, part.Massless = false, false, false, true
		local okSA, errSA = pcall(function()
			local sa = Instance.new("SurfaceAppearance")
			sa.ColorMapContent = Content.fromObject(imgs.color)
			sa.NormalMapContent = Content.fromObject(imgs.normal)
			sa.MetalnessMapContent = Content.fromObject(imgs.metal)
			sa.RoughnessMapContent = Content.fromObject(imgs.rough)
			sa.Parent = part
		end)
		if not okSA then
			part.TextureContent = Content.fromObject(imgs.color)
			table.insert(log, "SurfaceAppearance not available (" .. tostring(errSA) .. "), colour map only")
		end
		local c = m.center_offset
		local offset = Vector3.new((mirror and -1 or 1) * c[1], c[2], c[3])
		part.CFrame = foot.CFrame * CFrame.new(0, -foot.Size.Y / 2, 0) * CFrame.new(offset)
		part.Anchored = foot.Anchored
		local weld = Instance.new("WeldConstraint")
		weld.Part0, weld.Part1 = part, foot
		weld.Parent = part
		part.Parent = rig
		table.insert(parts, part)
		table.insert(log, string.format("%s: %d tris, size (%.3f, %.3f, %.3f), SurfaceAppearance=%s",
			part.Name, #m.faces // 9, part.Size.X, part.Size.Y, part.Size.Z, tostring(okSA)))
	else
		table.insert(log, side .. "Foot hidden or missing - no " .. side .. " shoe")
	end
end

if cfg.snapToGround and #parts > 0 then
	local bp = workspace:FindFirstChild("Baseplate")
	local groundY = bp and (bp.Position.Y + bp.Size.Y / 2) or 0
	local low = math.huge
	for _, p in ipairs(parts) do
		low = math.min(low, p.Position.Y - p.Size.Y / 2)
	end
	rig:PivotTo(rig:GetPivot() + Vector3.new(0, groundY - low, 0))
	table.insert(log, string.format("rig moved %.3f studs so the sole touches the ground", groundY - low))
end
return table.concat(log, "\n")
