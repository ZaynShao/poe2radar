"""开荒商店正则:片段按门槛匹配、按门槛表生成每个换装点。"""
import json
import re
from pathlib import Path

import pytest
import yaml

from poe2radar import shopregex as sh
from poe2radar.book_db import load_db
from poe2radar.gear import compute, validate_targets

REPO = Path(__file__).resolve().parents[1]
ZH = json.loads((REPO / "data/ref/zh-Hant.json").read_text(encoding="utf-8"))
FLAT, INC = "explicit.stat_1940865751", "explicit.stat_1509134228"


def test_zh_flat_phys_template_comes_from_ee2_multi_section():
    assert sh.zh_template(FLAT, ZH) == "附加#至#物理傷害"
    assert sh.zh_template(INC, ZH) == "增加#%物理傷害"


@pytest.mark.parametrize("n", [1, 6, 10, 13])
def test_zh_flat_phys_threshold(n):
    rx = re.compile(sh.zh_fragment("附加#至#物理傷害", n))
    for x in range(1, 60):          # 游戏里附加伤害的第一个数至少是 1
        for text in (f"附加 {x} 至 {x + 5} 物理傷害", f"附加{x}至{x + 5}物理傷害"):
            assert bool(rx.search(text)) is (x >= n), (n, text)
    assert not rx.search("附加 20 至 30 火焰傷害")


@pytest.mark.parametrize("n", [1, 6, 10, 13])
def test_en_flat_phys_threshold(n):
    rx = re.compile(sh.en_fragment("Adds # to # Physical Damage", n))
    for x in range(1, 60):          # 游戏里附加伤害的第一个数至少是 1
        assert bool(rx.search(f"Adds {x} to {x + 5} Physical Damage")) is (x >= n), (n, x)
    assert not rx.search("Adds 20 to 30 Fire Damage")


@pytest.mark.parametrize("n", [50, 75])
def test_inc_phys_threshold_both_clients(n):
    zh = re.compile(sh.zh_fragment("增加#%物理傷害", n))
    en = re.compile(sh.en_fragment("#% increased Physical Damage", n))
    for v in range(0, 200):
        assert bool(zh.search(f"增加 {v}% 物理傷害")) is (v >= n)
        assert bool(en.search(f"{v}% increased Physical Damage")) is (v >= n)
    assert not zh.search("增加 90% 移動速度")


def test_escape_keeps_spaces_and_cjk():
    assert sh.esc("Crone Knife") == "Crone Knife"
    assert sh.esc("a.b|c") == r"a\.b\|c"


def _real():
    db = load_db(REPO / "data/ref/book")
    doc = yaml.safe_load((REPO / "strategy/gear_targets.yaml").read_text(encoding="utf-8"))
    assert validate_targets(doc, db) == []
    stats = json.loads((REPO / "data/ref/stats.json").read_text(encoding="utf-8"))
    return compute(doc, db, {}, stats, None), db


def _terms(line):
    return re.findall(r'"([^"]*)"', line)


def _hit(line, text):
    """搜索框语义(按攻略写法推断):引号里每一段都要命中。"""
    return all(re.search(t, text, re.I) for t in _terms(line))


def test_real_targets_give_one_stage_per_swap_point():
    gear_out, db = _real()
    b = sh.build(gear_out, db, ZH)
    prios = sorted({t["priority"] for t in gear_out["targets"]})
    assert [st["priority"] for st in b["stages"]] == prios
    assert b["missing_zh"] == []
    for st in b["stages"]:
        for line in (st["zh"], st["en"]):
            assert len(line) <= sh.MAX_LEN
            assert len(_terms(line)) == 1 + len(st["mods"])
            for t in _terms(line):
                re.compile(t)
    for line in (b["merged"]["zh"], b["merged"]["en"]):
        assert len(line) <= sh.MAX_LEN and len(_terms(line)) == 2


def test_stage_lines_match_like_items_in_shop():
    gear_out, db = _real()
    b = sh.build(gear_out, db, ZH)
    act3 = next(st for st in b["stages"] if any(x["en"] == "Obsidian Dagger" for x in st["bases"]))
    good_zh = "黑曜石匕首\n增加 60% 物理傷害\n附加 7 至 12 物理傷害"
    assert _hit(act3["zh"], good_zh)
    assert not _hit(act3["zh"], "黑曜石匕首\n增加 40% 物理傷害\n附加 7 至 12 物理傷害")
    assert not _hit(act3["zh"], "長柄刀\n增加 60% 物理傷害\n附加 7 至 12 物理傷害")
    assert _hit(act3["en"], "Obsidian Dagger\n60% increased Physical Damage\nAdds 7 to 12 Physical Damage")
    assert not _hit(act3["en"], "Obsidian Dagger\n60% increased Physical Damage\nAdds 4 to 6 Physical Damage")
    # 合并版:任一换装点的底子 + 任一门槛词条(附加物理取最低门槛 = 有就行)
    assert _hit(b["merged"]["zh"], "巫婆小刀\n附加 1 至 3 物理傷害")
    assert not _hit(b["merged"]["zh"], "巫婆小刀\n增加 10% 攻擊速度")


def test_threshold_follows_targets_table():
    gear_out, db = _real()
    for t in gear_out["targets"]:
        for base in t["bases"]:
            for m in base["mods"]:
                if m["stat"] == INC and m["need"] == "≥50":
                    m["need"] = "≥90"
    b = sh.build(gear_out, db, ZH)
    act3 = next(st for st in b["stages"] if any(x["en"] == "Obsidian Dagger" for x in st["bases"]))
    assert not _hit(act3["zh"], "黑曜石匕首\n增加 60% 物理傷害\n附加 7 至 12 物理傷害")
    assert _hit(act3["zh"], "黑曜石匕首\n增加 95% 物理傷害\n附加 7 至 12 物理傷害")


def test_render_lists_checklist_and_unverified_note():
    gear_out, db = _real()
    md = sh.render(gear_out, db, ZH)
    assert "未经游戏核对" in md and "在游戏里核对" in md and "合并版" in md
