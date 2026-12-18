"""PC 端文件的守门测试:PowerShell 脚本必须 UTF-8 带 BOM;热键工具在非 Windows 上能导入并离线自测。"""
import importlib.machinery
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PC = Path(__file__).resolve().parents[1] / "pc"


def _load_tool(name="price_check"):
    loader = importlib.machinery.SourceFileLoader(name, str(PC / f"{name}.pyw"))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("ps1", sorted(p.name for p in PC.glob("*.ps1")))
def test_powershell_scripts_have_bom(ps1):
    assert (PC / ps1).read_bytes().startswith(b"\xef\xbb\xbf"), f"{ps1} 要存成 UTF-8 带 BOM"


def test_parse_hotkey():
    tool = _load_tool()
    assert tool.parse_hotkey("F2") == (0, 0x71)
    assert tool.parse_hotkey("ctrl+shift+d") == (0x2 | 0x4, ord("D"))
    with pytest.raises(ValueError):
        tool.parse_hotkey("Ctrl")
    with pytest.raises(ValueError):
        tool.parse_hotkey("F99")


def test_offline_self_test(capsys):
    tool = _load_tool()
    assert tool.main(["--text-file", str(PC / "samples" / "rare_boots.txt")]) == 0
    out = capsys.readouterr().out
    assert "華麗脛甲" in out and "物品等级 79" in out


def test_non_item_clipboard_hint(tmp_path):
    tool = _load_tool()
    lines, url, _ = tool.appraise_lines("hello", tool.Data(tool.REPO), "F2")
    assert "不是物品文字" in lines[0] and url is None


def test_tool_picks_up_new_code_and_gear_without_restart(tmp_path):
    """热键工具常驻几天不重启:git pull 带来新的查价代码或装备门槛后,下一次查价就要用上;新代码载入失败时继续用旧的。"""
    root = PC.parent
    for f in [*(root / "poe2radar").glob("*.py"), PC / "price_check.pyw", root / "data/ref/zh-Hant.json", root / "data/gear/latest.json"]:
        dst = tmp_path / f.relative_to(root)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(f, dst)
    script = tmp_path / "check.py"
    script.write_text(r"""
import importlib.machinery, importlib.util, json, pathlib
repo = pathlib.Path(__file__).parent
loader = importlib.machinery.SourceFileLoader("price_check", str(repo / "pc/price_check.pyw"))
tool = importlib.util.module_from_spec(importlib.util.spec_from_loader("price_check", loader))
loader.exec_module(tool)
code, gear = repo / "poe2radar/appraise.py", repo / "data/gear/latest.json"
old = code.read_text(encoding="utf-8")
data = tool.Data(repo)
ctx = data.get()
assert data.get() is ctx and not hasattr(tool.ap, "MARK")          # 没变化就不重读
code.write_text(old + "\nMARK = 1\n", encoding="utf-8")
assert data.get() is not ctx and tool.ap.MARK == 1                 # 新代码
code.write_text("raise RuntimeError('broken')\n", encoding="utf-8")
assert data.get() and tool.ap.MARK == 1                            # 坏代码:留用旧的
code.write_text(old + "\nMARK = 22\n", encoding="utf-8")
assert data.get() and tool.ap.MARK == 22                           # 修好后自动恢复
gear.write_text(json.dumps({"targets": [], "mark": 1}), encoding="utf-8")
assert data.get()["gear"]["mark"] == 1                             # 只有装备门槛变了
print("ok")
""", encoding="utf-8")
    r = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr


def test_update_script_recognises_every_kind_of_name_suffix():
    """删过 pc\\work 之后,脚本靠名字后缀认出“游戏里是打过补丁的表”,不能把它当官方原表再叠一层。"""
    import re
    text = (PC / "update_price_labels.ps1").read_text(encoding="utf-8-sig")
    pattern = re.search(r"\$patched = .*-match '([^']+)'", text).group(1)
    for name in ("雕紋小刀 ★", "格擋匕首 ★破甲54+", "格擋匕首 ★破甲54+|白82+13C", "祭儀頭冠 白82+13C", "雕紋小刀 物傷≈23E",
                 "★幻影曲刃", "★幻影曲刃 物%≈5D"):                      # 12-18 起 ★ 放最前面
        assert re.search(pattern, name), name
    for name in ("雕紋小刀", "白色 長袍", "紋刻 小刀"):
        assert not re.search(pattern, name), name


def test_exit_prompt_tells_what_really_happened(tmp_path):
    """退出游戏后的提示照 last-run.json 说话:没写成绝不能显示成“已更新”。"""
    tool = _load_tool("label_prompt")
    title, lines, color = tool.describe({"status": "完成", "patched_names": 642, "unchanged": False}, 0)
    assert title == "价签已更新" and "642" in lines[0] and color == tool.OK
    assert tool.describe({"status": "完成", "patched_names": 642, "unchanged": True}, 0)[0] == "价签已是最新"
    title, lines, color = tool.describe({"status": "跳过", "detail": "游戏正在运行"}, 2)
    assert title == "这次没写" and "游戏正在运行" in lines and color == tool.NEUTRAL
    title, lines, color = tool.describe({"status": "失败", "detail": "提取名字表失败"}, 1)
    assert title == "价签没写成" and "提取名字表失败" in lines and color == tool.BAD
    assert tool.describe(None, 2)[0] == "这次没写"                    # 被另一次运行的锁挡下,不会写结果文件
    assert tool.describe(None, 1)[2] == tool.BAD
    broken = tmp_path / "last-run.json"
    broken.write_text('{"status": "完', encoding="utf-8")           # 正好写到一半
    assert tool.read_last_run(broken) is None and tool.read_last_run(tmp_path / "missing.json") is None


def test_exit_task_asks_before_writing():
    """用户 2026-12-17 要求:退出游戏后先弹窗确认,点了才写。"""
    assert '-FromGit -Apply -Ask"' in (PC / "install_task.ps1").read_text(encoding="utf-8-sig")


def test_game_hook_only_fires_for_the_exact_key_in_the_game():
    """游戏 1.0.0.5 起在前台时收不到系统热键,改由键盘钩子收;钩子只认查价键本身、修饰键要一模一样、只在游戏在前台时。"""
    tool = _load_tool()
    assert tool.held_mods(lambda vk: False) == 0
    assert tool.held_mods(lambda vk: vk == 0x10) == 0x4                       # 按着 Shift:F2 不算
    assert tool.held_mods(lambda vk: vk in (0x11, 0x10)) == 0x2 | 0x4
    assert tool.held_mods(lambda vk: vk == 0x5C) == 0x8                       # 右 Win 也算 Win
    assert tool.is_game(r"D:\Grinding Gear Games\Path of Exile 2 - poe2_production\PathOfExile.exe")
    assert tool.is_game("C:/x/PathOfExile_x64.exe")
    assert not tool.is_game(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    assert not tool.is_game(r"D:\Path of Exile 2\notes.exe")                # 只看程序名,不看目录


def test_copy_in_game_is_the_lookup_key():
    """用户 2026-12-18:游戏里按 Ctrl+C 直接出价(工具不替用户按键,只是看到用户自己按了)。"""
    tool = _load_tool()
    f2 = 0x71
    assert tool.which_key(f2, 0, 0, f2) == "hotkey"
    assert tool.which_key(0x43, 0x2, 0, f2) == "copy"                         # Ctrl+C
    assert tool.which_key(0x43, 0x2 | 0x1, 0, f2) == "copy"                   # Ctrl+Alt+C 高级复制
    assert tool.which_key(0x43, 0, 0, f2) is None                             # 只按 C(打字)
    assert tool.which_key(0x43, 0x2 | 0x4, 0, f2) is None                     # Ctrl+Shift+C
    assert tool.which_key(f2, 0x4, 0, f2) is None                             # Shift+F2
