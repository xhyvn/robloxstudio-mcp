--[[ NYANKO HAIR CLIPS - Roblox Studio accessory setup helper (generated)
     Run in the Studio Command Bar AFTER importing Left_Hair_Clip.fbx and Right_Hair_Clip.fbx
     with the 3D Importer (each import gives a Model containing one MeshPart).
     Select the two imported MeshParts (or their Models) and run this script: it wraps each in an
     Accessory with a Handle + HatAttachment at the offsets measured by the Blender generator,
     then (optionally) puts both on a dummy so you can check placement.
     Values: Handle.HatAttachment.Position = -(clip bbox centre relative to Head.HatAttachment). ]]

local OFFSETS = {
	["Left_Hair_Clip"] = Vector3.new(0.6902, 0.2591, 0.6611),
	["Right_Hair_Clip"] = Vector3.new(-0.6463, 0.2233, 0.6876),
}
-- outward direction of the hair surface under each clip (Roblox axes)
local NORMALS = {
	["Left_Hair_Clip"] = Vector3.new(-0.6528, 0.2893, -0.7001),
	["Right_Hair_Clip"] = Vector3.new(0.5923, 0.3396, -0.7306),
}
local PUSH_OUT = 0 -- studs: > 0 lifts both clips away from the head (very voluminous hair), < 0 sinks them in
local ATTACHMENT_NAME = "HatAttachment" -- use "HairAttachment" for the Hair asset type (same point on R15 heads)
local ACCESSORY_TYPE = Enum.AccessoryType.Hat
local TRY_ON = true -- equip both on the first Humanoid model found in Workspace

local Selection = game:GetService("Selection")
local made = {}
for _, item in ipairs(Selection:Get()) do
	local part = item:IsA("MeshPart") and item or item:FindFirstChildWhichIsA("MeshPart", true)
	if part then
		local key = OFFSETS[part.Name] and part.Name or (OFFSETS[item.Name] and item.Name)
		if not key then
			key = string.find(string.lower(part.Name .. item.Name), "right") and "Right_Hair_Clip" or "Left_Hair_Clip"
		end
		local acc = Instance.new("Accessory")
		acc.Name = "Nyanko_" .. key
		acc.AccessoryType = ACCESSORY_TYPE
		part.Name = "Handle"
		part.Material = Enum.Material.Plastic
		part.Transparency = 0
		part.Anchored = false
		part.CanCollide = false
		part.CanQuery = false
		part.CanTouch = false
		part.Massless = true
		local scaleType = Instance.new("StringValue")
		scaleType.Name = "AvatarPartScaleType"
		scaleType.Value = "Classic" -- modelled for the Classic (R15 blocky) body scale
		scaleType.Parent = part
		local att = Instance.new("Attachment")
		att.Name = ATTACHMENT_NAME
		att.Position = OFFSETS[key] - NORMALS[key] * PUSH_OUT
		att.Parent = part
		part.Parent = acc
		acc.Parent = workspace
		if item ~= part and item:IsA("Model") and #item:GetChildren() == 0 then item:Destroy() end
		table.insert(made, acc)
		print("[Nyanko] created", acc.Name, "attachment", att.Position)
	end
end
if TRY_ON then
	for _, m in ipairs(workspace:GetChildren()) do
		local hum = m:IsA("Model") and m:FindFirstChildOfClass("Humanoid")
		if hum then
			for _, acc in ipairs(made) do hum:AddAccessory(acc:Clone()) end
			print("[Nyanko] equipped on", m.Name)
			break
		end
	end
end
Selection:Set(made)
