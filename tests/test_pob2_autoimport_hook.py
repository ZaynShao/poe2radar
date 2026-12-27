"""PoB2 自动导入钩子(mac/pob2/poe2radar_autoimport.lua)和重新登录命令的离线测试。

用假的 PoB2 界面跑真正的钩子代码:不联网、不碰真实的 PoB2 设置和凭据。
需要 LuaJIT(PATH 里的,或本机 pob4agents 自带的);没有就跳过跑钩子的那几条。
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

MAC = Path(__file__).resolve().parent.parent / "mac" / "pob2"
HOOK = MAC / "poe2radar_autoimport.lua"
_POB4AGENTS = Path.home() / ".local/share/pob4agents2/bin/runtime/bin/luajit"
LUAJIT = shutil.which("luajit") or (str(_POB4AGENTS) if _POB4AGENTS.exists() else None)
needs_lua = pytest.mark.skipif(LUAJIT is None, reason="没有 LuaJIT")

# 假 PoB2:登录凭据只用 old / new 两个字样代表。内存里的(main.api)和存盘的(saved)分开,和真的一样。
# 续期后 PoB2 0.25.0 / 0.26.0 只改内存、不存盘(上游 PR #2919),这里照这个行为写。
FAKE_POB2 = r'''
local hook, scenario = arg[1], arg[2]
package.preload["dkjson"] = function() return { encode = function(doc)
	local parts = {}
	for k, v in pairs(doc) do parts[#parts + 1] = string.format("%q:%s", k, type(v) == "number" and v or string.format("%q", v)) end
	return "{" .. table.concat(parts, ",") .. "}"
end } end
common = { base64 = { encode = function(s) return s end } }
Deflate = function(s) return s end

local saved, clicks, exited, pending = "old", 0, false, nil
main = { mode = "BUILD", modes = {}, buildPath = "/fake/", api = { login = "old" }, lastLogin = "old" }
function main:SaveSettings() saved = self.lastLogin or "none" end
function main:OnFrame() if pending then local p = pending; pending = nil; p() end end
Exit = function() main:SaveSettings(); exited = true end      -- 真的 PoB2 退出时也会存一次

local function newTab()
	local tab = { charImportMode = "AUTHENTICATION", charImportStatus = "Not authenticated", controls = {} }
	tab.controls.charSelect = { list = {}, selIndex = 1 }
	function tab:SaveApiSettings() main.lastLogin = main.api.login; main:SaveSettings() end
	function tab:DownloadCharacterList()
		self.charImportMode = "DOWNLOADCHARLIST"
		pending = function()
			if scenario:match("^expired") and main.api.login ~= "new" then
				main.api.login = nil; main.lastLogin = nil; main:SaveSettings()
				self.charImportMode, self.charImportStatus = "AUTHENTICATION", "Not authenticated"
				return
			end
			if scenario:match("^renewed") then main.api.login = "new" end
			if scenario == "renewed-list-error" then
				self.charImportMode, self.charImportStatus = "GETACCOUNTNAME", "Error retrieving character list"
				return
			end
			self.controls.charSelect.list = { { char = { name = "Hero", league = "L", level = 90, class = "C" } } }
			self.charImportMode = "SELECTCHAR"
		end
	end
	function tab:DownloadCharacter(cb) self.charImportMode = "IMPORTING"; pending = function() self.charImportMode = "SELECTCHAR"; cb({}) end end
	function tab:ImportPassiveTreeAndJewels() end
	function tab:ImportItemsAndSkills() end
	tab.controls.authenticateButton = { onClick = function()
		clicks = clicks + 1
		tab.charImportStatus = function() return "Logging in... (60)" end
		pending = function() pending = function()                  -- 用户过几帧才在浏览器里点完
			if scenario == "expired-no-consent" then tab.charImportStatus = "Authentication failed: Timeout reached" return end
			main.api.login = "new"; tab:SaveApiSettings(); tab:DownloadCharacterList()
		end end
	end }
	return tab
end
function main:SetMode() self.modes.BUILD = { importTab = newTab(), SaveDBFile = function() end, SaveDB = function() return "xml" end } end
main.modes.BUILD = { importTab = newTab(), dbFileName = "/fake/last.xml" }

assert(loadfile(hook))(main)
for _ = 1, 500 do if exited then break end main:OnFrame() end
print(string.format('{"exited":%s,"saved":"%s","clicks":%d}', tostring(exited), saved, clicks))
'''


def run_hook(tmp_path, scenario, login=False):
    harness = tmp_path / "fake_pob2.lua"
    harness.write_text(FAKE_POB2, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("POE2RADAR_")}
    env["POE2RADAR_OUT"] = str(tmp_path)
    if login:
        env["POE2RADAR_LOGIN"] = "1"
    r = subprocess.run([LUAJIT, str(harness), str(HOOK), scenario], capture_output=True, text=True, env=env, timeout=15)
    assert r.returncode == 0, r.stderr
    res = json.loads(r.stdout)
    assert res["exited"], "钩子没有退出 PoB2"
    res["status"] = json.loads((tmp_path / "status.json").read_text(encoding="utf-8"))
    return res


@needs_lua
def test_renewed_login_is_saved_after_import(tmp_path):
    r = run_hook(tmp_path, "renewed")
    assert r["status"]["state"] == "ok"
    assert r["saved"] == "new"


@needs_lua
def test_renewed_login_is_saved_even_when_character_list_fails(tmp_path):
    r = run_hook(tmp_path, "renewed-list-error")
    assert r["status"]["state"] != "ok"
    assert r["saved"] == "new"


@needs_lua
def test_unattended_run_never_presses_login_button(tmp_path):
    r = run_hook(tmp_path, "expired")
    assert r["clicks"] == 0
    assert r["status"]["state"] == "auth"
    assert "mac/pob2/login.sh" in r["status"]["message"]      # 失败提示要告诉人怎么重新登录


@needs_lua
def test_login_run_presses_button_once_then_imports(tmp_path):
    r = run_hook(tmp_path, "expired", login=True)
    assert r["clicks"] == 1
    assert r["status"]["state"] == "ok"
    assert r["saved"] == "new"


@needs_lua
def test_login_run_reports_when_user_does_not_consent(tmp_path):
    r = run_hook(tmp_path, "expired-no-consent", login=True)
    assert r["clicks"] == 1
    assert r["status"]["state"] == "auth"
    assert "Timeout reached" in r["status"]["message"]


@needs_lua
def test_login_run_skips_button_when_login_still_valid(tmp_path):
    r = run_hook(tmp_path, "valid", login=True)
    assert r["clicks"] == 0
    assert r["status"]["state"] == "ok"


def test_hook_never_mentions_credential_fields():
    """红线:钩子只调 PoB2 自己的函数,不读、不写、不输出任何凭据字段。"""
    code = HOOK.read_text(encoding="utf-8")
    assert not re.search(r"authToken|refreshToken|lastToken|lastRefreshToken|tokenExpiry|sessionID|Settings\.xml", code)


def _run_with_fake_app(tmp_path, script):
    """假 PoB2 程序只记下自己收到的环境变量;pgrep 换成“没有在运行”,免得受用户开着的 PoB2 影响。"""
    repo = tmp_path / "repo"
    shutil.copytree(str(MAC), str(repo / "mac" / "pob2"))
    stubs = {
        repo / ".venv/bin/python": "#!/bin/bash\nexit 0\n",
        tmp_path / "bin/pgrep": "#!/bin/bash\nexit 1\n",
        tmp_path / "PoB2.app/Contents/MacOS/PathOfBuilding-PoE2":
            '#!/bin/bash\necho "login=${POE2RADAR_LOGIN:-} char=${POE2RADAR_CHAR:-}" >"$POE2RADAR_OUT/env.txt"\n',
    }
    for path, text in stubs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith("POE2RADAR_")}
    env.update(POB2_APP=str(tmp_path / "PoB2.app"), PATH=f"{tmp_path / 'bin'}:{env['PATH']}")
    r = subprocess.run(["bash", str(repo / "mac" / "pob2" / script), "Hero"], capture_output=True, text=True, env=env, timeout=15)
    assert r.returncode == 0, r.stdout + r.stderr
    return (repo / "state" / "pob2" / "env.txt").read_text().strip()


def test_login_command_turns_on_login_mode(tmp_path):
    assert _run_with_fake_app(tmp_path, "login.sh") == "login=1 char=Hero"


def test_refresh_command_leaves_login_mode_off(tmp_path):
    assert _run_with_fake_app(tmp_path, "refresh_build.sh") == "login= char=Hero"
