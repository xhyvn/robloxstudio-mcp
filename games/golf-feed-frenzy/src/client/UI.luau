--!strict
-- All HUD + menus, created in code.

local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local TweenService = game:GetService("TweenService")

local Shared = ReplicatedStorage:WaitForChild("Shared")
local Config = require(Shared:WaitForChild("Config"))
local Clubs = require(Shared:WaitForChild("Clubs"))
local Rarities = require(Shared:WaitForChild("Rarities"))

local player = Players.LocalPlayer

local UI = {}

type Callbacks = {
	onBuy: (string) -> (),
	onEquip: (string) -> (),
	onRebirth: () -> (),
	onTrain: () -> (),
	onAutoTrain: (boolean) -> (),
}

local FONT = Enum.Font.FredokaOne
local DARK = Color3.fromRGB(28, 26, 40)
local PANEL = Color3.fromRGB(40, 38, 58)

local function make(className: string, props: { [string]: any }, children: { Instance }?): any
	local inst = Instance.new(className)
	for k, v in props do
		if k ~= "Parent" then
			(inst :: any)[k] = v
		end
	end
	if children then
		for _, c in children do
			c.Parent = inst
		end
	end
	if props.Parent then
		inst.Parent = props.Parent
	end
	return inst
end

local function corner(r: number?): UICorner
	return make("UICorner", { CornerRadius = UDim.new(0, r or 12) })
end

local function stroke(color: Color3?, thickness: number?): UIStroke
	return make("UIStroke", { Color = color or Color3.new(0, 0, 0), Thickness = thickness or 2.5, ApplyStrokeMode = Enum.ApplyStrokeMode.Border })
end

local function textStroke(): UIStroke
	return make("UIStroke", { Color = Color3.new(0, 0, 0), Thickness = 2 })
end

local function label(props: { [string]: any }): TextLabel
	local base = {
		BackgroundTransparency = 1,
		Font = FONT,
		TextColor3 = Color3.new(1, 1, 1),
		TextScaled = true,
		RichText = true,
	}
	for k, v in props do
		base[k] = v
	end
	return make("TextLabel", base, { textStroke() })
end

local function button(props: { [string]: any }, color: Color3): TextButton
	local base = {
		BackgroundColor3 = color,
		Font = FONT,
		TextColor3 = Color3.new(1, 1, 1),
		TextScaled = true,
		AutoButtonColor = true,
		RichText = true,
	}
	for k, v in props do
		base[k] = v
	end
	local b = make("TextButton", base, {
		corner(10),
		stroke(Color3.new(0, 0, 0), 2.5),
		textStroke(),
		make("UIGradient", { Color = ColorSequence.new(Color3.new(1, 1, 1), Color3.fromRGB(190, 190, 190)), Rotation = 90 }),
		make("UIPadding", { PaddingTop = UDim.new(0, 4), PaddingBottom = UDim.new(0, 4), PaddingLeft = UDim.new(0, 6), PaddingRight = UDim.new(0, 6) }),
	})
	b.MouseButton1Down:Connect(function()
		local s = b:FindFirstChildOfClass("UIScale") or make("UIScale", { Parent = b })
		s.Scale = 0.92
		TweenService:Create(s, TweenInfo.new(0.2, Enum.EasingStyle.Back), { Scale = 1 }):Play()
	end)
	return b
end

---------------------------------------------------------------- state
local gui: ScreenGui
local callbacks: Callbacks
local current: any = nil
local statLabels: { [string]: TextLabel } = {}
local meterFrame: Frame
local meterMarker: Frame
local hintLabel: TextLabel
local distanceLabel: TextLabel
local zoneLabel: TextLabel
local resultHolder: Frame
local notifyHolder: Frame
local trainButton: TextButton
local autoButton: TextButton
local autoOn = false
local modals: { [string]: Frame } = {}
local shopList: ScrollingFrame
local indexList: ScrollingFrame
local rebirthInfo: TextLabel

---------------------------------------------------------------- modals
local function closeAll()
	for _, m in modals do
		m.Visible = false
	end
end

local function modal(name: string, title: string, color: Color3): Frame
	local frame = make("Frame", {
		Name = name,
		AnchorPoint = Vector2.new(0.5, 0.5),
		Position = UDim2.fromScale(0.5, 0.5),
		Size = UDim2.new(0.62, 0, 0.7, 0),
		BackgroundColor3 = PANEL,
		Visible = false,
		Parent = gui,
	}, {
		corner(18),
		stroke(Color3.new(0, 0, 0), 4),
		make("UISizeConstraint", { MaxSize = Vector2.new(820, 560), MinSize = Vector2.new(320, 300) }),
	})
	local header = make("Frame", { Size = UDim2.new(1, 0, 0, 52), BackgroundColor3 = color, Parent = frame }, { corner(18) })
	label({ Text = title, Size = UDim2.new(1, -70, 1, -10), Position = UDim2.fromOffset(16, 5), TextXAlignment = Enum.TextXAlignment.Left, Parent = header })
	local close = button({ Text = "X", Size = UDim2.fromOffset(44, 40), Position = UDim2.new(1, -50, 0, 6), Parent = header }, Color3.fromRGB(230, 60, 60))
	close.Activated:Connect(function()
		frame.Visible = false
	end)
	modals[name] = frame
	return frame
end

local function toggleModal(name: string)
	local m = modals[name]
	local open = not m.Visible
	closeAll()
	m.Visible = open
	if open then
		local s = m:FindFirstChildOfClass("UIScale") or make("UIScale", { Parent = m })
		s.Scale = 0.8
		TweenService:Create(s, TweenInfo.new(0.25, Enum.EasingStyle.Back), { Scale = 1 }):Play()
	end
end

---------------------------------------------------------------- shop
local function renderShop()
	if not current then
		return
	end
	for _, c in shopList:GetChildren() do
		if c:IsA("Frame") then
			c:Destroy()
		end
	end
	for i, club in Clubs.List do
		local r = Rarities.get(club.rarity)
		local owned = current.clubs[club.id] == true
		local equipped = current.equipped == club.id
		local card = make("Frame", {
			LayoutOrder = i,
			Size = UDim2.new(1, -12, 0, 118),
			BackgroundColor3 = DARK,
			Parent = shopList,
		}, {
			corner(14),
			stroke(r.color, 3),
		})
		local swatch = make("Frame", { Size = UDim2.new(0, 96, 1, -16), Position = UDim2.fromOffset(8, 8), BackgroundColor3 = r.color, Parent = card }, {
			corner(12),
			make("UIGradient", { Color = Rarities.sequence(club.rarity), Rotation = 45 }),
		})
		label({ Text = "⛳", Size = UDim2.fromScale(0.8, 0.8), Position = UDim2.fromScale(0.1, 0.1), Parent = swatch })
		label({
			Text = string.format("<b>%s</b>  <font color=\"#%s\">[%s]</font>", club.name, r.color:ToHex(), string.upper(club.rarity)),
			Size = UDim2.new(1, -260, 0, 30),
			Position = UDim2.fromOffset(114, 8),
			TextXAlignment = Enum.TextXAlignment.Left,
			Parent = card,
		})
		label({
			Text = string.format("💪 Power x%.2f   🍖 Feed range %d   🪙 Coins x%.2f", club.powerMult, club.feedRadius, club.coinMult),
			Size = UDim2.new(1, -260, 0, 22),
			Position = UDim2.fromOffset(114, 42),
			TextXAlignment = Enum.TextXAlignment.Left,
			TextColor3 = Color3.fromRGB(220, 220, 240),
			Parent = card,
		})
		label({
			Text = club.description,
			Size = UDim2.new(1, -260, 0, 40),
			Position = UDim2.fromOffset(114, 68),
			TextXAlignment = Enum.TextXAlignment.Left,
			TextYAlignment = Enum.TextYAlignment.Top,
			TextColor3 = Color3.fromRGB(180, 180, 200),
			TextWrapped = true,
			Parent = card,
		})
		local text, color
		if equipped then
			text, color = "EQUIPPED", Color3.fromRGB(110, 110, 130)
		elseif owned then
			text, color = "EQUIP", Color3.fromRGB(60, 150, 255)
		elseif current.coins >= club.price then
			text, color = "BUY\n🪙 " .. Config.format(club.price), Color3.fromRGB(60, 200, 90)
		else
			text, color = "🪙 " .. Config.format(club.price), Color3.fromRGB(150, 70, 70)
		end
		local b = button({ Text = text, Size = UDim2.fromOffset(128, 64), Position = UDim2.new(1, -138, 0.5, -32), Parent = card }, color)
		b.Activated:Connect(function()
			if equipped then
				return
			elseif owned then
				callbacks.onEquip(club.id)
			else
				callbacks.onBuy(club.id)
			end
		end)
	end
end

---------------------------------------------------------------- index
local function renderIndex()
	if not current then
		return
	end
	for _, c in indexList:GetChildren() do
		if c:IsA("Frame") then
			c:Destroy()
		end
	end
	local order = 0
	for _, zone in Config.ZONES do
		for _, sid in zone.species do
			order += 1
			local sp = Config.SPECIES[sid]
			local count = current.fed[sid]
			local found = count ~= nil
			local card = make("Frame", { LayoutOrder = order, BackgroundColor3 = if found then sp.body:Lerp(DARK, 0.55) else DARK, Parent = indexList }, {
				corner(12),
				stroke(if found then sp.accent else Color3.fromRGB(80, 80, 90), 3),
			})
			label({ Text = if found then "🐾" else "❓", Size = UDim2.new(1, 0, 0.45, 0), Position = UDim2.fromScale(0, 0.05), Parent = card })
			label({ Text = if found then sp.name else "???", Size = UDim2.new(0.9, 0, 0.2, 0), Position = UDim2.fromScale(0.05, 0.52), Parent = card })
			label({
				Text = if found then string.format("Fed %d×", count) else zone.name,
				Size = UDim2.new(0.9, 0, 0.16, 0),
				Position = UDim2.fromScale(0.05, 0.76),
				TextColor3 = Color3.fromRGB(200, 200, 220),
				Parent = card,
			})
		end
	end
end

---------------------------------------------------------------- build
function UI.init(cb: Callbacks)
	callbacks = cb
	gui = make("ScreenGui", { Name = "GolfHUD", ResetOnSpawn = false, ZIndexBehavior = Enum.ZIndexBehavior.Sibling, Parent = player:WaitForChild("PlayerGui") })

	-- stats panel
	local stats = make("Frame", { Position = UDim2.fromOffset(12, 60), Size = UDim2.fromOffset(230, 180), BackgroundColor3 = PANEL, BackgroundTransparency = 0.15, Parent = gui }, {
		corner(14),
		stroke(Color3.new(0, 0, 0), 3),
		make("UIListLayout", { Padding = UDim.new(0, 4), SortOrder = Enum.SortOrder.LayoutOrder }),
		make("UIPadding", { PaddingTop = UDim.new(0, 8), PaddingLeft = UDim.new(0, 10), PaddingRight = UDim.new(0, 10) }),
	})
	for i, row in { { "coins", "🪙", Color3.fromRGB(255, 215, 70) }, { "power", "💪", Color3.fromRGB(255, 120, 90) }, { "best", "📏", Color3.fromRGB(120, 220, 255) }, { "rebirths", "🔁", Color3.fromRGB(230, 140, 255) } } do
		statLabels[row[1]] = label({ LayoutOrder = i, Text = row[2] .. " 0", Size = UDim2.new(1, 0, 0, 36), TextXAlignment = Enum.TextXAlignment.Left, TextColor3 = row[3], Parent = stats })
	end

	-- menu buttons
	local menu = make("Frame", { Position = UDim2.new(0, 12, 0, 252), Size = UDim2.fromOffset(110, 260), BackgroundTransparency = 1, Parent = gui }, {
		make("UIListLayout", { Padding = UDim.new(0, 8) }),
	})
	button({ Text = "🛒 SHOP", Size = UDim2.new(1, 0, 0, 54), Parent = menu }, Color3.fromRGB(255, 170, 40)).Activated:Connect(function()
		renderShop()
		toggleModal("Shop")
	end)
	button({ Text = "📖 INDEX", Size = UDim2.new(1, 0, 0, 54), Parent = menu }, Color3.fromRGB(80, 190, 120)).Activated:Connect(function()
		renderIndex()
		toggleModal("Index")
	end)
	button({ Text = "🔁 REBIRTH", Size = UDim2.new(1, 0, 0, 54), Parent = menu }, Color3.fromRGB(200, 90, 255)).Activated:Connect(function()
		toggleModal("Rebirth")
	end)
	autoButton = button({ Text = "AUTO TRAIN\nOFF", Size = UDim2.new(1, 0, 0, 54), Parent = menu }, Color3.fromRGB(120, 120, 140))
	autoButton.Activated:Connect(function()
		autoOn = not autoOn
		autoButton.Text = if autoOn then "AUTO TRAIN\nON" else "AUTO TRAIN\nOFF"
		autoButton.BackgroundColor3 = if autoOn then Color3.fromRGB(60, 200, 90) else Color3.fromRGB(120, 120, 140)
		callbacks.onAutoTrain(autoOn)
	end)

	-- swing meter
	meterFrame = make("Frame", { AnchorPoint = Vector2.new(0.5, 1), Position = UDim2.new(0.5, 0, 1, -120), Size = UDim2.new(0.5, 0, 0, 44), BackgroundColor3 = DARK, Visible = false, Parent = gui }, {
		corner(10),
		stroke(Color3.new(1, 1, 1), 3),
		make("UISizeConstraint", { MaxSize = Vector2.new(520, 44) }),
		make("UIGradient", {
			Color = ColorSequence.new({
				ColorSequenceKeypoint.new(0, Color3.fromRGB(220, 50, 50)),
				ColorSequenceKeypoint.new(0.3, Color3.fromRGB(255, 200, 40)),
				ColorSequenceKeypoint.new(0.46, Color3.fromRGB(70, 220, 80)),
				ColorSequenceKeypoint.new(0.5, Color3.fromRGB(255, 255, 255)),
				ColorSequenceKeypoint.new(0.54, Color3.fromRGB(70, 220, 80)),
				ColorSequenceKeypoint.new(0.7, Color3.fromRGB(255, 200, 40)),
				ColorSequenceKeypoint.new(1, Color3.fromRGB(220, 50, 50)),
			}),
		}),
	})
	make("Frame", { BackgroundColor3 = Color3.new(1, 1, 1), AnchorPoint = Vector2.new(0.5, 0.5), Position = UDim2.fromScale(0.5, 0.5), Size = UDim2.new(0.07, 0, 1, 0), BackgroundTransparency = 0.5, Parent = meterFrame })
	meterMarker = make("Frame", { AnchorPoint = Vector2.new(0.5, 0.5), Position = UDim2.fromScale(0, 0.5), Size = UDim2.new(0, 8, 1.6, 0), BackgroundColor3 = Color3.fromRGB(20, 20, 20), Parent = meterFrame }, {
		corner(4),
		stroke(Color3.new(1, 1, 1), 2),
	})
	label({ Text = "CLICK TO HIT!", AnchorPoint = Vector2.new(0.5, 1), Position = UDim2.new(0.5, 0, 0, -8), Size = UDim2.new(1, 0, 0, 30), Parent = meterFrame })

	hintLabel = label({ AnchorPoint = Vector2.new(0.5, 1), Position = UDim2.new(0.5, 0, 1, -76), Size = UDim2.new(0.6, 0, 0, 28), Text = "", TextColor3 = Color3.fromRGB(255, 245, 200), Parent = gui })

	-- distance counter
	distanceLabel = label({ AnchorPoint = Vector2.new(0.5, 0), Position = UDim2.new(0.5, 0, 0, 50), Size = UDim2.new(0.5, 0, 0, 70), Text = "", Visible = false, Parent = gui })
	zoneLabel = label({ AnchorPoint = Vector2.new(0.5, 0), Position = UDim2.new(0.5, 0, 0, 120), Size = UDim2.new(0.4, 0, 0, 32), Text = "", Visible = false, Parent = gui })

	resultHolder = make("Frame", { AnchorPoint = Vector2.new(0.5, 0.5), Position = UDim2.fromScale(0.5, 0.38), Size = UDim2.new(0.6, 0, 0, 200), BackgroundTransparency = 1, Parent = gui }, {
		make("UIListLayout", { HorizontalAlignment = Enum.HorizontalAlignment.Center, Padding = UDim.new(0, 4) }),
	})
	notifyHolder = make("Frame", { AnchorPoint = Vector2.new(1, 0), Position = UDim2.new(1, -12, 0, 60), Size = UDim2.fromOffset(340, 300), BackgroundTransparency = 1, Parent = gui }, {
		make("UIListLayout", { HorizontalAlignment = Enum.HorizontalAlignment.Right, Padding = UDim.new(0, 6) }),
	})

	trainButton = button({ AnchorPoint = Vector2.new(1, 1), Position = UDim2.new(1, -20, 1, -110), Size = UDim2.fromOffset(170, 110), Text = "TRAIN", Visible = false, Parent = gui }, Color3.fromRGB(255, 110, 60))
	trainButton.Activated:Connect(function()
		callbacks.onTrain()
	end)

	-- shop
	local shop = modal("Shop", "🛒 CLUB SHOP", Color3.fromRGB(255, 170, 40))
	shopList = make("ScrollingFrame", {
		Position = UDim2.fromOffset(10, 62),
		Size = UDim2.new(1, -20, 1, -72),
		BackgroundTransparency = 1,
		ScrollBarThickness = 8,
		AutomaticCanvasSize = Enum.AutomaticSize.Y,
		CanvasSize = UDim2.new(),
		Parent = shop,
	}, {
		make("UIListLayout", { Padding = UDim.new(0, 8), SortOrder = Enum.SortOrder.LayoutOrder }),
		make("UIPadding", { PaddingTop = UDim.new(0, 4), PaddingLeft = UDim.new(0, 4) }),
	})

	-- index
	local index = modal("Index", "📖 ANIMAL INDEX  (feed each species for +5% coins)", Color3.fromRGB(80, 190, 120))
	indexList = make("ScrollingFrame", {
		Position = UDim2.fromOffset(10, 62),
		Size = UDim2.new(1, -20, 1, -72),
		BackgroundTransparency = 1,
		ScrollBarThickness = 8,
		AutomaticCanvasSize = Enum.AutomaticSize.Y,
		CanvasSize = UDim2.new(),
		Parent = index,
	}, {
		make("UIGridLayout", { CellSize = UDim2.fromOffset(140, 150), CellPadding = UDim2.fromOffset(10, 10), SortOrder = Enum.SortOrder.LayoutOrder }),
		make("UIPadding", { PaddingTop = UDim.new(0, 4), PaddingLeft = UDim.new(0, 4) }),
	})

	-- rebirth
	local rebirth = modal("Rebirth", "🔁 REBIRTH", Color3.fromRGB(200, 90, 255))
	rebirthInfo = label({ Position = UDim2.new(0.05, 0, 0, 70), Size = UDim2.new(0.9, 0, 0.55, 0), Text = "", TextWrapped = true, Parent = rebirth })
	button({ Text = "REBIRTH NOW", AnchorPoint = Vector2.new(0.5, 1), Position = UDim2.new(0.5, 0, 1, -20), Size = UDim2.fromOffset(240, 70), Parent = rebirth }, Color3.fromRGB(200, 90, 255)).Activated:Connect(function()
		callbacks.onRebirth()
	end)
end

---------------------------------------------------------------- updates
function UI.setData(data: any)
	current = data
	statLabels.coins.Text = "🪙 " .. Config.format(data.coins)
	statLabels.power.Text = "💪 " .. Config.format(data.power)
	statLabels.best.Text = "📏 " .. Config.format(data.best) .. " m"
	statLabels.rebirths.Text = "🔁 " .. data.rebirths
	rebirthInfo.Text = string.format(
		"Rebirths: <b>%d</b>\n\nCost: <font color=\"#ffd84a\">🪙 %s</font>\n\nAfter rebirth:\n💪 Training gain <b>x%d</b>\n🪙 Coins <b>+%d%%</b>\n\n<font color=\"#ff8080\">Resets Coins and Power. Clubs & Index are kept.</font>",
		data.rebirths,
		Config.format(data.rebirthCost),
		Config.trainMultiplier(data.rebirths + 1),
		(data.rebirths + 1) * 50
	)
	if modals.Shop and modals.Shop.Visible then
		renderShop()
	end
	if modals.Index and modals.Index.Visible then
		renderIndex()
	end
end

function UI.getData(): any
	return current
end

function UI.openShop()
	renderShop()
	closeAll()
	toggleModal("Shop")
end

function UI.meterShow()
	meterFrame.Visible = true
end

function UI.meterSet(alpha: number)
	meterMarker.Position = UDim2.fromScale(alpha, 0.5)
end

function UI.meterHide()
	meterFrame.Visible = false
end

function UI.setHint(text: string)
	hintLabel.Text = text
end

function UI.distanceShow(meters: number, zoneName: string, color: Color3)
	distanceLabel.Visible = true
	zoneLabel.Visible = true
	distanceLabel.Text = Config.format(meters) .. " m"
	zoneLabel.Text = zoneName
	zoneLabel.TextColor3 = color
end

function UI.distanceHide()
	distanceLabel.Visible = false
	zoneLabel.Visible = false
end

function UI.popText(parent: Instance, text: string, color: Color3, height: number, life: number)
	local l = label({ Text = text, TextColor3 = color, Size = UDim2.new(1, 0, 0, height), Parent = parent })
	local s = make("UIScale", { Scale = 0.3, Parent = l })
	TweenService:Create(s, TweenInfo.new(0.35, Enum.EasingStyle.Back), { Scale = 1 }):Play()
	task.delay(life, function()
		TweenService:Create(l, TweenInfo.new(0.4), { TextTransparency = 1 }):Play()
		local st = l:FindFirstChildOfClass("UIStroke")
		if st then
			TweenService:Create(st, TweenInfo.new(0.4), { Transparency = 1 }):Play()
		end
		task.wait(0.45)
		l:Destroy()
	end)
end

function UI.result(lines: { { text: string, color: Color3, size: number? } })
	for i, line in lines do
		task.delay((i - 1) * 0.25, function()
			UI.popText(resultHolder, line.text, line.color, line.size or 42, 3)
		end)
	end
end

function UI.notify(text: string, color: Color3?)
	local frame = make("Frame", { Size = UDim2.new(1, 0, 0, 44), BackgroundColor3 = DARK, BackgroundTransparency = 0.1, Parent = notifyHolder }, {
		corner(10),
		stroke(color or Color3.new(1, 1, 1), 2),
	})
	label({ Text = text, TextColor3 = color or Color3.new(1, 1, 1), Size = UDim2.new(1, -16, 1, -10), Position = UDim2.fromOffset(8, 5), Parent = frame })
	task.delay(3.5, function()
		frame:Destroy()
	end)
end

function UI.trainShow(text: string, locked: boolean)
	trainButton.Visible = true
	trainButton.Text = text
	trainButton.BackgroundColor3 = if locked then Color3.fromRGB(110, 110, 120) else Color3.fromRGB(255, 110, 60)
end

function UI.trainHide()
	trainButton.Visible = false
end

function UI.floatGain(text: string)
	local l = label({ Text = text, TextColor3 = Color3.fromRGB(255, 220, 90), AnchorPoint = Vector2.new(0.5, 0.5), Size = UDim2.fromOffset(160, 40), Position = UDim2.new(1, -105 + math.random(-40, 40), 1, -190), Parent = gui })
	TweenService:Create(l, TweenInfo.new(0.8, Enum.EasingStyle.Quad), { Position = l.Position - UDim2.fromOffset(0, 90), TextTransparency = 1 }):Play()
	task.delay(0.85, function()
		l:Destroy()
	end)
end

return UI
