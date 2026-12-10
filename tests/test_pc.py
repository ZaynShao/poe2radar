"""PC 端文件的守门测试:PowerShell 脚本必须 UTF-8 带 BOM;热键工具在非 Windows 上能导入并离线自测。"""
import importlib.machinery
import importlib.util
from pathlib import Path

import pytest

PC = Path(__file__).resolve().parents[1] / "pc"


def _load_tool():
    loader = importlib.machinery.SourceFileLoader("price_check", str(PC / "price_check.pyw"))
    spec = importlib.util.spec_from_loader("price_check", loader)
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
