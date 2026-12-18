"""BM-C2/C3(12-18):热键只答“优先看有没有以下词缀”,防具按底子防御类型分开。"""
import json
from pathlib import Path

import pytest

from poe2radar import appraise as ap

REPO = Path(__file__).resolve().parents[1]
ZH = ap.prepare(json.loads((REPO / "data/ref/zh-Hant.json").read_text(encoding="utf-8")))
PHYS, FLAT, MS, EVES = ("explicit.stat_1509134228", "explicit.stat_1940865751", "explicit.stat_2250533757",
                        "explicit.stat_1999113824")
BASES = {"Assassin Garb": {"class": "Body Armour", "tags": ["dex_int_armour", "body_armour", "armour", "default"]},
         "Vile Robe": {"class": "Body Armour", "tags": ["int_armour", "body_armour", "armour", "default"]},
         "Honed Dagger": {"class": "Dagger", "tags": ["dagger", "weapon"]}}
PRIO = {"version": 1, "groups": [
    {"id": "dagger", "label": "匕首", "category": "weapon.dagger",
     "priority": [{"stat": PHYS, "min": 135}, {"stat": FLAT, "min": 14}], "evidence": "测试"},
    {"id": "chest-ev-es", "label": "衣服·闪避+能量护盾", "category": "armour.chest", "defence": "ev_es",
     "priority": [{"stat": EVES, "min": 92}], "evidence": "测试"},
]}


def _ctx(latest=None):
    return {"zh": ZH, "latest": latest, "gear": None, "priority": ap.prepare_priority(PRIO, BASES)}


def test_defence_type_comes_from_the_base_tags():
    assert ap.defence_of("Assassin Garb", BASES) == "ev_es"
    assert ap.defence_of("Vile Robe", BASES) == "es"
    assert ap.defence_of("Honed Dagger", BASES) is None
    assert ap.defence_of("Nope", BASES) is None
    assert {ap.DEFENCE[t] for t in ("str_armour", "dex_armour", "int_armour", "str_dex_armour",
                                    "str_int_armour", "dex_int_armour")} == {"ar", "ev", "es", "ar_ev", "ar_es", "ev_es"}


def test_armour_group_needs_the_same_defence_type():
    garb = "物品種類: 胸甲\n稀有度: 魔法\n刺客裝束\n--------\n物品等級: 81\n--------\n增加 99% 閃避與能量護盾\n"
    res = ap.appraise_text(garb, _ctx())
    assert res["priority"]["label"] == "衣服·闪避+能量护盾"
    robe = garb.replace("刺客裝束", "惡毒長袍")
    assert ap.appraise_text(robe, _ctx())["priority"] is None          # 纯能量护盾的衣服不套闪避+能盾那张表


def test_brief_tip_only_lists_the_priority_mods_and_marks_what_this_item_has():
    text = "物品種類: 匕首\n稀有度: 魔法\n殘忍的砥鋒匕首\n--------\n物品等級: 80\n--------\n增加 160% 物理傷害\n"
    res = ap.appraise_text(text, _ctx())
    lines = ap.format_brief(res, ZH, 400)
    tip = "\n".join(lines)
    assert "优先看有没有以下词缀(匕首):" in tip
    assert "1. 增加≥135%物理傷害 ✓(这件 160)" in tip
    assert "2. 附加#至#物理傷害(两数平均 ≥14)" in tip and "2. 附加#至#物理傷害(两数平均 ≥14) ✓" not in tip
    for gone in ("接近", "没有匹配的模板", "做装潜力", "后续有用", "依据:"):
        assert gone not in tip


def test_brief_tip_marks_a_mod_that_is_there_but_below_the_tier():
    text = "物品種類: 匕首\n稀有度: 魔法\n砥鋒匕首\n--------\n物品等級: 80\n--------\n增加 100% 物理傷害\n"
    tip = "\n".join(ap.format_brief(ap.appraise_text(text, _ctx()), ZH, 400))
    assert "1. 增加≥135%物理傷害 · 这件 100,不够" in tip


def test_brief_tip_keeps_the_price_when_an_active_template_is_hit():
    text = "物品種類: 匕首\n稀有度: 魔法\n殘忍的砥鋒匕首\n--------\n物品等級: 80\n--------\n增加 160% 物理傷害\n"
    step = {"filters": [{"stat": PHYS, "min": 155}], "qf_div": 5.0, "qp_div": 6.0, "confidence": "A",
            "ts": "2026-12-18T02:00:00Z", "evidence_url": "https://x", "verdict": {"verdict": "值得", "price": "5D"}}
    latest = {"templates": {"dagger-blue-phys": {"gate": "active", "kind": "rare", "category": "weapon.dagger",
                                                 "rarity": "magic", "steps": {"base": step}}}}
    tip = "\n".join(ap.format_brief(ap.appraise_text(text, _ctx(latest)), ZH, 400))
    assert tip.splitlines()[1].startswith("值得卖 · 建议标价 5D") and "优先看有没有以下词缀" in tip


def test_brief_tip_says_so_when_the_category_has_no_list_yet():
    text = "物品種類: 戒指\n稀有度: 魔法\n紅玉戒指\n--------\n物品等級: 80\n--------\n+30% 火焰抗性\n"
    tip = "\n".join(ap.format_brief(ap.appraise_text(text, _ctx()), ZH, 400))
    assert "这类装备还没整理优先词缀" in tip


def test_the_checked_in_priority_file_is_valid():
    from poe2radar.templates import load_known
    known = load_known(REPO / "data/ref")
    doc = json.loads((REPO / "strategy/mod_priority.json").read_text(encoding="utf-8"))
    assert ap.validate_priority(doc, known) == []


def test_validate_priority_catches_bad_entries():
    from poe2radar.templates import load_known
    known = load_known(REPO / "data/ref")
    bad = {"groups": [{"id": "x", "label": "x", "category": "weapon.nope", "defence": "shiny",
                       "priority": [{"stat": "explicit.stat_0", "min": "high"}]},
                      {"id": "x", "label": "", "category": "weapon.dagger", "priority": [], "evidence": ""}]}
    errs = "\n".join(ap.validate_priority(bad, known))
    for want in ("未知 category", "defence 只能是", "未知 stat", "min 必须是数字", "id 重复", "priority 至少一条",
                 "缺 label", "缺 evidence"):
        assert want in errs


def test_mods_without_a_tier_floor_are_shown_without_placeholders():
    prio = {"groups": [{"id": "ring", "label": "戒指", "category": "accessory.ring", "evidence": "测试", "priority": [
        {"stat": "explicit.stat_3032590688"}, {"stat": "explicit.stat_3299347043"},
        {"stat": "pseudo.pseudo_total_elemental_resistance"}]}]}
    ctx = {"zh": ZH, "latest": None, "gear": None, "priority": ap.prepare_priority(prio, BASES)}
    text = "物品種類: 戒指\n稀有度: 魔法\n紅玉戒指\n--------\n物品等級: 80\n--------\n+30% 火焰抗性\n"
    tip = "\n".join(ap.format_brief(ap.appraise_text(text, ctx), ZH, 400))
    assert "1. 攻擊附加物理傷害\n2. 最大生命\n3. 总元素抗 ✓(这件 30)" in tip and "#" not in tip


def test_also_counts_equivalent_stats_on_the_same_line():
    # “+X 某元素法术等级”按元素分成几个编号:同一行任一个编号够了就打 ✓(武器 agent 12-18 的 also 字段)
    COLD, FIRE = "explicit.stat_2254480358", "explicit.stat_591105508"
    prio = {"groups": [{"id": "staff", "label": "长杖", "category": "weapon.staff", "evidence": "测试",
                        "priority": [{"stat": COLD, "also": [FIRE], "min": 4}]}]}
    group = prio["groups"][0]
    item = {"category": "weapon.staff", "mods": [{"id": FIRE, "value": 4, "source": "explicit"}]}
    line = ap.priority_lines(item, group, ZH)[0]
    assert line["ok"] and line["have"] == 4
    from poe2radar.templates import load_known
    known = load_known(REPO / "data/ref")
    assert ap.validate_priority(prio, known) == []
    bad = {"groups": [dict(group, priority=[{"stat": COLD, "also": ["explicit.stat_0"]}])]}
    assert any("未知 stat" in e for e in ap.validate_priority(bad, known))
