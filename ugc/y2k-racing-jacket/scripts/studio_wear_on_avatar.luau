--[[
Roblox Studio (Edit mode, Command Bar or a plugin): put the imported racing jacket
on your own avatar for a fitting check.

1. Avatar > Import 3D the colourway FBX made by fit_official_cages.py --textures
   (e.g. build/roblox_official/Burgundy/Racing_Jacket_Burgundy.fbx). The
   importer brings the mesh, both cages (WrapLayer) and the SurfaceAppearance.
2. Set MODEL_NAME to the imported model's name in Workspace and run this.

It builds an Accessory (AccessoryType Jacket) from the imported MeshPart, keeps a
copy in ServerStorage, loads the Studio user's avatar into Workspace as
"Avatar_Racing_Jacket", removes that copy's own Jacket / Sweater layers and wears the
jacket on it. Nothing on the Roblox account changes.

This accessory is for a quick look only. For the upload, generate the accessory with
the Accessory Fitting Tool from a fresh import (see docs/Roblox_Import_Guide.txt):
Roblox checks that its hidden-surface-removal (HSR) data matches the mesh and cages.
]]
local MODEL_NAME = "Racing_Jacket_Burgundy"
local ACCESSORY_NAME = "Y2K_Racing_Jacket"
-- waist joint (template UpperTorso bone head) relative to the jacket mesh centre,
-- in studs; Blender (x, y, z) -> Roblox (-x, z, y). Racing jacket game mesh:
-- bbox centre (0, -0.0755, 0.9398), bone head (0, -0.0561, 0.3051)
local WAIST_OFFSET = Vector3.new(0, -0.6347, 0.0194)
-- men's variant (--variant men): bbox centre (0, -0.0744, 0.9187)
-- local WAIST_OFFSET = Vector3.new(0, -0.6136, 0.0183)

local Players = game:GetService("Players")
local m = workspace:FindFirstChild(MODEL_NAME)
assert(m, "no imported model named " .. MODEL_NAME .. " in Workspace")
local src = m:FindFirstChild("Racing_Jacket", true)
assert(src.Size.X < 10, "the import is " .. tostring(src.Size) .. " studs: re-export with rj_roblox.export_fbx (Studio scale)")

local h = src:Clone()
for _, c in ipairs(h:GetChildren()) do
	if c:IsA("Motor6D") or c:IsA("Weld") or c:IsA("WeldConstraint") then c:Destroy() end
end
h.Name = "Handle"
h.Anchored = false
h.CanCollide = false
h.Massless = true
h:FindFirstChildOfClass("WrapLayer").Order = 7
local att = Instance.new("Attachment")
att.Name = "WaistRigAttachment"
att.Position = WAIST_OFFSET
att.Parent = h
local acc = Instance.new("Accessory")
acc.Name = ACCESSORY_NAME
acc.AccessoryType = Enum.AccessoryType.Jacket
h.Parent = acc

local store = game:GetService("ServerStorage")
local old = store:FindFirstChild(ACCESSORY_NAME)
if old then old:Destroy() end
acc:Clone().Parent = store

local char = workspace:FindFirstChild("Avatar_Racing_Jacket")
if not char then
	local uid = game:GetService("StudioService"):GetUserId()
	char = Players:CreateHumanoidModelFromDescription(Players:GetHumanoidDescriptionFromUserId(uid), Enum.HumanoidRigType.R15)
	char.Name = "Avatar_Racing_Jacket"
	char.Parent = workspace
	char:PivotTo(CFrame.new(0, 6, -12) * CFrame.Angles(0, math.pi, 0))
	char.HumanoidRootPart.Anchored = true
end
for _, a in ipairs(char:GetChildren()) do
	if a:IsA("Accessory") and (a.Name == ACCESSORY_NAME or a.AccessoryType == Enum.AccessoryType.Jacket
		or a.AccessoryType == Enum.AccessoryType.Sweater) then
		a:Destroy()
	end
end
-- Edit mode runs no physics: put the handle on the waist joint by hand
local waist = char.UpperTorso.WaistRigAttachment
h.CFrame = waist.WorldCFrame * att.CFrame:Inverse()
char:FindFirstChildOfClass("Humanoid"):AddAccessory(acc)
h.CFrame = waist.WorldCFrame * att.CFrame:Inverse()
print("worn:", acc:GetFullName(), "size", h.Size)
