-- poe2radar 自动导入钩子(装进 PoB2 Mac 版的 src/,由 Main.lua 末尾的补丁在环境变量 POE2RADAR_AUTOIMPORT=1 时加载)。
-- 作用:新建一个 build → 用 PoB2 自己的官方授权拉角色列表 → 选角色 → 导入天赋/装备/技能 →
--       保存到 Builds/poe2radar-auto.xml,并把 build code 与状态写到 POE2RADAR_OUT 目录 → 退出。
-- 红线:授权与下载全程走 PoB2 自己的代码;本钩子不读取、不保存、不输出任何 token 或账号凭据。
-- 环境变量:POE2RADAR_OUT(必填,结果目录)、POE2RADAR_CHAR(角色名,缺省取上次导入的角色)、
--           POE2RADAR_LEAGUE(联赛,缺省不过滤)、POE2RADAR_TIMEOUT(秒,默认 150)、
--           POE2RADAR_LOGIN(=1 时,授权失效就替用户按下 PoB2 的授权按钮,由用户本人在浏览器里点同意;缺省不按)。
local main = ...
local dkjson = require "dkjson"

local outDir = os.getenv("POE2RADAR_OUT")
local wantChar = os.getenv("POE2RADAR_CHAR")
local wantLeague = os.getenv("POE2RADAR_LEAGUE")
local timeout = tonumber(os.getenv("POE2RADAR_TIMEOUT") or "150")
local mayLogin = os.getenv("POE2RADAR_LOGIN") == "1"
local started = os.time()
local stage = "start"
local waitFrames = 0

local function writeFile(name, text)
	if not outDir then return end
	local f = io.open(outDir .. "/" .. name, "w")
	if f then f:write(text) f:close() end
end

local function importTab()
	local build = main.modes and main.modes["BUILD"]
	return build and build.importTab
end

local function finish(state, message, extra)
	-- PoB2 0.25.0 / 0.26.0 导入途中续期后不存盘(上游 PR #2919,0.27.0 才修),退出时会把已作废的旧授权写回去,
	-- 下一次就得重新登录;所以不管成败,退出前都让 PoB2 用自己的函数存一次。
	pcall(function() importTab():SaveApiSettings() end)
	local doc = { state = state, stage = stage, message = message or "", time = os.time() }
	for k, v in pairs(extra or {}) do doc[k] = v end
	stage = "done"
	writeFile("status.json", dkjson.encode(doc))
	Exit()
end

local function statusText(tab)
	local s = tab.charImportStatus
	if type(s) == "function" then s = s() end
	return tostring(s or ""):gsub("%^x%x%x%x%x%x%x", ""):gsub("%^%d", "")
end

local function step()
	if stage == "done" then return end
	if not outDir then return finish("error", "缺少 POE2RADAR_OUT") end
	if os.time() - started > timeout then return finish("timeout", "超时,停在 " .. stage) end
	local build = main.modes and main.modes["BUILD"]
	local tab = importTab()
	if stage == "start" then
		if main.mode ~= "BUILD" then return end
		main:SetMode("BUILD", false, "poe2radar-auto")   -- 新建空 build,不动用户上次打开的 build
		stage = "newbuild"
	elseif stage == "newbuild" then
		-- 新建的 build 还没有文件名(dbFileName 为 false);上次打开的 build 有文件名,借此确认已切到新 build
		if main.mode ~= "BUILD" or not build or build.dbFileName or not tab then return end
		tab:DownloadCharacterList()
		stage = "list"
	elseif stage == "login" then
		if tab.charImportMode ~= "AUTHENTICATION" then
			stage = "list"                                      -- 登录成功,PoB2 自己接着拉角色列表
		elseif type(tab.charImportStatus) ~= "function" then     -- 等待时是倒计时函数,变回文字就是没登录成
			return finish("auth", "登录没有完成:" .. statusText(tab))
		end
	elseif stage == "list" then
		local mode = tab.charImportMode
		if mode == "AUTHENTICATION" and mayLogin then
			mayLogin = false
			tab.controls.authenticateButton.onClick()
			stage = "login"
			return
		end
		if mode == "AUTHENTICATION" or mode == "GETSESSIONID" or mode == "GETACCOUNTNAME" then
			return finish("auth", "需要在 PoB2 里重新登录授权(请用户运行 bash mac/pob2/login.sh):" .. statusText(tab))
		end
		if mode ~= "SELECTCHAR" or #tab.controls.charSelect.list == 0 then return end
		if wantLeague then
			tab.controls.charSelectLeague:SelByValue(wantLeague, "league")
			tab:BuildCharacterList(wantLeague)
		end
		local list = tab.controls.charSelect.list
		if wantChar then
			local found
			for i, entry in ipairs(list) do
				if entry.char.name == wantChar then found = i end
			end
			if not found then return finish("error", "角色列表里没有 " .. wantChar) end
			tab.controls.charSelect.selIndex = found
		end
		if not list[tab.controls.charSelect.selIndex] then return finish("error", "没有可导入的角色") end
		tab:DownloadCharacter(function(charData)
			tab:ImportPassiveTreeAndJewels(charData)
			tab:ImportItemsAndSkills(charData)
			stage = "imported"
		end)
		stage = "downloading"
	elseif stage == "downloading" then
		local mode = tab.charImportMode
		if mode == "AUTHENTICATION" or mode == "GETACCOUNTNAME" then
			return finish("auth", "需要在 PoB2 里重新登录授权(请用户运行 bash mac/pob2/login.sh):" .. statusText(tab))
		end
	elseif stage == "imported" then
		waitFrames = waitFrames + 1          -- 等几帧,让 PoB2 完成重算
		if waitFrames < 30 then return end
		local entry = tab.controls.charSelect.list[tab.controls.charSelect.selIndex]
		local char = entry and entry.char or {}
		build.dbFileName = main.buildPath .. "poe2radar-auto.xml"
		build.buildName = "poe2radar-auto"
		build.dbFileSubPath = ""
		build:SaveDBFile()
		local code = common.base64.encode(Deflate(build:SaveDB("code"))):gsub("+", "-"):gsub("/", "_")
		writeFile("code.txt", code)
		return finish("ok", "已导入并保存", {
			character = char.name, league = char.league, level = char.level, class = char.class,
			build_file = build.dbFileName,
		})
	end
end

local origOnFrame = main.OnFrame
main.OnFrame = function(self, ...)
	origOnFrame(self, ...)
	local ok, err = pcall(step)
	if not ok and stage ~= "done" then finish("error", tostring(err)) end
end
