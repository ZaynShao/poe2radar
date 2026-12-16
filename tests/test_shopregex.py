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


def _from(path):
    db = load_db(REPO / "data/ref/book")
    doc = yaml.safe_load((REPO / path).read_text(encoding="utf-8"))
    assert validate_targets(doc, db) == []
    stats = json.loads((REPO / "data/ref/stats.json").read_text(encoding="utf-8"))
    return compute(doc, db, {}, stats, None), db


def _real():
    """当前实配(strategy/gear_targets.yaml):55 级一档、匕首在 Swap 槽、无腰带/护符。"""
    return _from("strategy/gear_targets.yaml")


def _launch():
    """开服四换装点的完整门槛(第 1–4 章,含第 3 章黑曜石匕首、主副手、腰带、护符备注)。
    当前实配只保留一档;下面“整套 / 多阶段 / 第 3 章”的行为用这份历史完整版做夹具,
    避免测试被实配的阶段数绑死(Dot 删旧阶段是有意的)。"""
    return _from("tests/fixtures/gear_targets_launch.yaml")


def _terms(line):
    return re.findall(r'"([^"]*)"', line)


def _hit(line, text):
    """搜索框语义(按攻略写法推断):引号里每一段都要命中。"""
    return all(re.search(t, text, re.I) for t in _terms(line))


def _weapon(st):
    return next(g for g in st["groups"] if "Weapon 1" in g["slots"])


def _group(st, slot):
    return next(g for g in st["groups"] if slot in g["slots"])


def test_live_targets_mirror_config_with_swap_and_missing_optional_slots():
    """当前实配的不变量:换装点与槽位跟着 strategy/gear_targets.yaml 走,
    换装槽(Weapon 2 Swap)能正常进组、没配的可选槽(腰带/护符/主副手)直接缺席而不报错,
    每条正则合法且不超长、全品类合并版只有一段、匕首合并版两段。"""
    gear_out, db = _real()
    doc = yaml.safe_load((REPO / "strategy/gear_targets.yaml").read_text(encoding="utf-8"))
    b = sh.build(gear_out, db, ZH)
    prios = sorted({t["priority"] for t in gear_out["targets"]})
    assert [st["priority"] for st in b["stages"]] == prios
    assert b["missing_zh"] == []
    # 输出的槽位集合 == 实配里声明的槽位(动态对照,不写死部位清单)
    cfg_slots = {t["slot"] for t in doc["slots"]}
    out_slots = {s for st in b["stages"] for g in st["groups"] for s in g["slots"]}
    assert out_slots == cfg_slots
    assert any("Swap" in s for s in out_slots)                    # 换装槽确实被纳入
    assert "Belt" not in out_slots and "Weapon 1" not in out_slots  # 实配没配的可选槽缺席即可
    for st in b["stages"]:
        slots = {s for g in st["groups"] for s in g["slots"]}
        assert {"Weapon 2 Swap", "Gloves", "Boots", "Ring 1", "Ring 2", "Amulet",
                "Helmet", "Body Armour", "Flask 1", "Flask 2"} <= slots
        lines = [st["merged"]["zh"], st["merged"]["en"]]
        lines += [g[k] for g in st["groups"] for k in ("zh", "en")]
        for line in lines:
            assert len(line) <= sh.MAX_LEN, line
            for t in _terms(line):
                re.compile(t)
        # 全品类合并版只能是一段(段与段之间是“都要”,跨品类只能“任一”)
        assert len(_terms(st["merged"]["zh"])) == 1 and len(_terms(st["merged"]["en"])) == 1
    # 匕首跨换装点合并版:底子段 + 门槛段,两段
    for line in (b["merged"]["zh"], b["merged"]["en"]):
        assert len(line) <= sh.MAX_LEN and len(_terms(line)) == 2


def test_launch_targets_give_one_stage_per_swap_point():
    """历史完整版(四换装点全身装备)仍是每个换装点一段、全身到齐。"""
    gear_out, db = _launch()
    b = sh.build(gear_out, db, ZH)
    prios = sorted({t["priority"] for t in gear_out["targets"]})
    assert [st["priority"] for st in b["stages"]] == prios
    assert b["missing_zh"] == []
    for st in b["stages"]:
        slots = {s for g in st["groups"] for s in g["slots"]}
        # 每个换装点都有全身:双匕首、手套、鞋、两戒指、项链、腰带、头盔、胸甲、两瓶药
        assert {"Weapon 1", "Weapon 2", "Gloves", "Boots", "Ring 1", "Ring 2", "Amulet",
                "Belt", "Helmet", "Body Armour", "Flask 1", "Flask 2"} <= slots
        lines = [st["merged"]["zh"], st["merged"]["en"]]
        lines += [g[k] for g in st["groups"] for k in ("zh", "en")]
        for line in lines:
            assert len(line) <= sh.MAX_LEN, line
            for t in _terms(line):
                re.compile(t)
        # 全品类合并版只能是一段(段与段之间是“都要”,跨品类只能“任一”)
        assert len(_terms(st["merged"]["zh"])) == 1 and len(_terms(st["merged"]["en"])) == 1
    for line in (b["merged"]["zh"], b["merged"]["en"]):
        assert len(line) <= sh.MAX_LEN and len(_terms(line)) == 2


def test_stage_lines_match_like_items_in_shop():
    gear_out, db = _launch()
    b = sh.build(gear_out, db, ZH)
    act3 = next(st for st in b["stages"]
                if any(x["en"] == "Obsidian Dagger" for x in _weapon(st)["bases"]))
    w = _weapon(act3)
    good_zh = "黑曜石匕首\n增加 60% 物理傷害\n附加 7 至 12 物理傷害"
    assert _hit(w["zh"], good_zh)
    assert not _hit(w["zh"], "黑曜石匕首\n增加 40% 物理傷害\n附加 7 至 12 物理傷害")
    assert not _hit(w["zh"], "長柄刀\n增加 60% 物理傷害\n附加 7 至 12 物理傷害")
    assert _hit(w["en"], "Obsidian Dagger\n60% increased Physical Damage\nAdds 7 to 12 Physical Damage")
    assert not _hit(w["en"], "Obsidian Dagger\n60% increased Physical Damage\nAdds 4 to 6 Physical Damage")
    # 匕首跨换装点合并版:任一换装点的底子 + 任一门槛词条(附加物理取最低门槛 = 有就行)
    assert _hit(b["merged"]["zh"], "巫婆小刀\n附加 1 至 3 物理傷害")
    assert not _hit(b["merged"]["zh"], "巫婆小刀\n增加 10% 攻擊速度")
    # 全品类合并版:任一部位的核心词条或药剂底子就亮
    m = act3["merged"]
    for zh, en in [("皮靴\n增加 15% 移動速度", "Leather Boots\n15% increased Movement Speed"),
                   ("鐵戒指\n攻擊附加 3 至 5 物理傷害", "Iron Ring\nAdds 3 to 5 Physical Damage to Attacks"),
                   ("+45 最大生命", "+45 to maximum Life"),
                   ("高階生命藥劑", "Colossal Life Flask"),
                   ("巨大魔力藥劑", "Gargantuan Mana Flask")]:
        assert _hit(m["zh"], zh), zh
        assert _hit(m["en"], en), en
    for zh, en in [("皮靴\n增加 5% 移動速度", "Leather Boots\n5% increased Movement Speed"),
                   ("+20 最大生命", "+20 to maximum Life"),
                   ("+45 最大魔力", "+45 to maximum Mana"),
                   ("中型生命藥劑", "Medium Life Flask")]:
        assert not _hit(m["zh"], zh), zh
        assert not _hit(m["en"], en), en


def test_resist_any_of_is_one_segment_of_alternatives():
    gear_out, db = _launch()
    b = sh.build(gear_out, db, ZH)
    act3 = next(st for st in b["stages"]
                if any(x["en"] == "Obsidian Dagger" for x in _weapon(st)["bases"]))
    helm = _group(act3, "Helmet")
    assert _hit(helm["en"], "+45 to maximum Life\n+17% to Cold Resistance")
    assert not _hit(helm["en"], "+45 to maximum Life\n+12% to Cold Resistance")
    assert not _hit(helm["en"], "+30 to maximum Life\n+30% to Fire Resistance")
    assert _hit(helm["zh"], "+45 最大生命\n+17% 閃電抗性")


def test_threshold_follows_targets_table():
    gear_out, db = _launch()
    for t in gear_out["targets"]:
        for base in t["bases"]:
            for m in base["mods"]:
                if m["stat"] == INC and m["need"] == "≥50":
                    m["need"] = "≥90"
    b = sh.build(gear_out, db, ZH)
    act3 = next(st for st in b["stages"]
                if any(x["en"] == "Obsidian Dagger" for x in _weapon(st)["bases"]))
    w = _weapon(act3)
    assert not _hit(w["zh"], "黑曜石匕首\n增加 60% 物理傷害\n附加 7 至 12 物理傷害")
    assert _hit(w["zh"], "黑曜石匕首\n增加 95% 物理傷害\n附加 7 至 12 物理傷害")


def test_render_lists_checklist_and_unverified_note():
    gear_out, db = _launch()
    md = sh.render(gear_out, db, ZH)
    assert "未经游戏核对" in md and "在游戏里核对" in md and "全品类合并版" in md
    assert "门槛表没写的" in md and "护符" in md
