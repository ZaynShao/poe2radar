import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from poe2radar import appraise as ap

ZH = ap.prepare(json.loads((Path(__file__).resolve().parents[1] / "data/ref/zh-Hant.json").read_text(encoding="utf-8")))

MS, RES = "pseudo.pseudo_increased_movement_speed", "pseudo.pseudo_total_elemental_resistance"


def _step(filters, qf, qp, conf="A", verdict="值得", price=None):
    return {"filters": filters, "qf_div": qf, "qp_div": qp, "confidence": conf, "ts": "2026-12-12T02:00:00Z",
            "evidence_url": "https://www.pathofexile.com/trade2/search/poe2/X/abc",
            "verdict": {"verdict": verdict, "price": price or f"{qf} Div"}}


BOOTS = {"gate": "active", "kind": "rare", "category": "armour.boots", "rarity": "rare", "exclude_corrupted": True,
         "steps": {"base": _step([{"stat": MS, "min": 25}, {"stat": RES, "min": 60}], 0.3, 0.4, "B"),
                   f"{MS}>=30": _step([{"stat": MS, "min": 30}, {"stat": RES, "min": 60}], 0.8, 1.0),
                   f"{MS}>=35": _step([{"stat": MS, "min": 35}, {"stat": RES, "min": 60}], 2.0, 2.5),
                   "pseudo.pseudo_total_life>=70": _step([{"stat": MS, "min": 25}, {"stat": RES, "min": 60},
                                                         {"stat": "pseudo.pseudo_total_life", "min": 70}], 0.5, 0.6)}}
SPEAR = {"gate": "active", "kind": "base", "base_type": "Akoyan Spear", "ilvl_min": 82, "category": "weapon",
         "rarity": "normal", "exclude_corrupted": True, "steps": {"base": _step([], 0.1, 0.12)}}
RING = {"gate": "trial", "kind": "rare", "category": "accessory.ring", "rarity": "rare", "exclude_corrupted": True,
        "steps": {"base": _step([{"stat": RES, "min": 60}], 0.2, 0.3, "C", "需人工")}}
LATEST = {"league": "Test", "div_ex": 400, "min_list_div": 0.05, "updated": "2026-12-12T02:00:00Z",
          "templates": {"boots-ms-res": BOOTS, "base-akoyan-spear": SPEAR, "ring-ele-res": RING}}

RARE_BOOTS = """物品種類: 鞋子
稀有度: 稀有
災禍 追獵
華麗脛甲
--------
護甲值: 256 (augmented)
--------
需求:
等級: 46
力量: 50
--------
物品等級: 79
--------
增加 30% 移動速度
+33% 冰冷抗性
+34% 閃電抗性
+20 點力量
每秒再生 16.1 生命
"""


def test_parse_rare_boots():
    item = ap.parse_text(RARE_BOOTS, ZH)
    assert (item["rarity"], item["base_en"], item["category"], item["ilvl"]) == ("rare", "Ornate Greaves", "armour.boots", 79)
    v = ap.stat_values(item, ZH)
    assert v[MS] == 30 and v[RES] == 67
    assert v["pseudo.pseudo_total_life"] == 40            # 2×力量
    assert v["pseudo.pseudo_count_elemental_resistances"] == 2
    assert v["explicit.stat_2250533757"] == 30


def test_appraise_takes_highest_priced_step():
    res = ap.appraise(ap.parse_text(RARE_BOOTS, ZH), LATEST, ZH)
    assert res["verdict"] == "值得卖" and res["step"] == f"{MS}>=30" and res["qf_div"] == 0.8
    assert res["evidence_url"].startswith("https://")
    tip = ap.format_tip(res, ZH, 400, now=datetime(2026, 12, 12, 5, tzinfo=timezone.utc))
    assert "建议标价 0.8 Div" in tip[1] and "可信度 A" in tip[1]
    assert "移速 ≥30" in tip[2] and "3 小时前抽样" in tip[2]


def test_two_higher_rungs_flags_manual_check():
    text = RARE_BOOTS.replace("增加 30% 移動速度", "增加 35% 移動速度").replace("+20 點力量", "+80 最大生命")
    res = ap.appraise(ap.parse_text(text, ZH), LATEST, ZH)
    assert res["qf_div"] == 2.0
    assert any("2 个以上更高档" in n for n in res["notes"])


def test_corrupted_excluded():
    res = ap.appraise(ap.parse_text(RARE_BOOTS + "已汙染\n", ZH), LATEST, ZH)
    assert res["verdict"] == "没有匹配的模板"


def test_advanced_copy_ranges_and_headers():
    text = RARE_BOOTS.replace("增加 30% 移動速度",
                              '{ 前綴詞綴 "羚羊的" (階層：3) — 速度 }\n增加 25(25-25)% 移動速度').replace(
        "+33% 冰冷抗性", '{ 後綴詞綴 "北極熊之" (階層：3) }\n+33(31-35)% 冰冷抗性')
    v = ap.stat_values(ap.parse_text(text, ZH), ZH)
    assert v[MS] == 25 and v[RES] == 67


def test_implicit_counts_for_pseudo_not_explicit():
    text = """物品種類: 戒指
稀有度: 稀有
厄運 圈
紅玉戒指
--------
物品等級: 80
--------
+25% 火焰抗性 (implicit)
--------
+30% 冰冷抗性
"""
    item = ap.parse_text(text, ZH)
    v = ap.stat_values(item, ZH)
    assert v[RES] == 55 and v["implicit.stat_3372524247"] == 25
    assert "explicit.stat_3372524247" not in v
    res = ap.appraise(item, LATEST, ZH)                    # 戒指模板在试运行,不给价
    assert res["verdict"] == "没有匹配的模板"            # 总抗 55 < 60


def test_trial_template_gives_manual_with_link():
    text = """物品種類: 戒指
稀有度: 稀有
厄運 圈
藍玉戒指
--------
物品等級: 80
--------
+30% 冰冷抗性
+35% 閃電抗性
"""
    res = ap.appraise(ap.parse_text(text, ZH), LATEST, ZH)
    assert res["verdict"] == "需人工" and res["price"] is None and res["evidence_url"]
    assert any("试运行" in n for n in res["notes"])


def test_confidence_c_in_active_template_is_manual():
    latest = json.loads(json.dumps(LATEST))
    for k, s in latest["templates"]["boots-ms-res"]["steps"].items():
        s.update(confidence="C", verdict={"verdict": "需人工", "price": None})
    res = ap.appraise(ap.parse_text(RARE_BOOTS, ZH), latest, ZH)
    assert res["verdict"] == "需人工" and res["qf_div"] is None
    assert any("可信度" in n for n in res["notes"])


def test_cheap_step_is_not_worth():
    latest = json.loads(json.dumps(LATEST))
    for s in latest["templates"]["boots-ms-res"]["steps"].values():
        s["verdict"] = {"verdict": "不值得", "price": None}
    res = ap.appraise(ap.parse_text(RARE_BOOTS, ZH), latest, ZH)
    assert res["verdict"] == "不值得"


def test_normal_base_with_price_label_suffix():
    text = "物品種類: 長矛\n稀有度: 普通\n艾古亞長矛 2E\n--------\n物品等級: 82\n"
    item = ap.parse_text(text, ZH)
    assert item["base_en"] == "Akoyan Spear"
    res = ap.appraise(item, LATEST, ZH)
    assert res["verdict"] == "值得卖" and res["template"] == "base-akoyan-spear"
    low = ap.appraise(ap.parse_text(text.replace("82", "81"), ZH), LATEST, ZH)
    assert low["verdict"] == "没有匹配的模板"


def test_magic_item_base_inside_name():
    text = "物品種類: 鞋子\n稀有度: 魔法\n迅捷的華麗脛甲之北極熊\n--------\n物品等級: 70\n--------\n增加 20% 移動速度\n"
    item = ap.parse_text(text, ZH)
    assert item["base_en"] == "Ornate Greaves" and item["rarity"] == "magic"


def test_weapon_local_attack_speed_id():
    text = "物品種類: 弓\n稀有度: 稀有\n風暴 之弦\n雙子之弓\n--------\n物品等級: 81\n--------\n增加 12% 攻擊速度\n增加 150% 物理傷害\n"
    v = ap.stat_values(ap.parse_text(text, ZH), ZH)
    assert v["explicit.stat_210067635"] == 12 and v["explicit.stat_1509134228"] == 150


def test_out_of_scope_and_unknown_base():
    cur = ap.appraise(ap.parse_text("物品種類: 可堆疊通貨\n稀有度: 通貨\n神聖石 200E\n--------\n堆疊數量: 1/20\n", ZH), LATEST, ZH)
    assert cur["verdict"] == "不在查价范围"
    unk = ap.appraise(ap.parse_text("物品種類: 鞋子\n稀有度: 稀有\n某某\n不存在的鞋\n--------\n物品等級: 80\n", ZH), LATEST, ZH)
    assert unk["verdict"] == "认不出底子"


def test_old_latest_without_category_never_matches_rare():
    latest = json.loads(json.dumps(LATEST))
    del latest["templates"]["boots-ms-res"]["category"]
    res = ap.appraise(ap.parse_text(RARE_BOOTS, ZH), latest, ZH)
    assert res["verdict"] == "没有匹配的模板"


def test_listing_row_uses_trade_ids():
    row = {"rarity": "Rare", "base_type": "Ornate Greaves", "ilvl": 80, "corrupted": False,
           "stats": [["explicit.stat_2250533757", 30], ["explicit.stat_4220027924", 33],
                     ["implicit.stat_3372524247", 20], ["fractured.stat_1671376347", 10]]}
    item = ap.item_from_listing(row, ZH)
    assert item["category"] == "armour.boots" and item["fractured"]
    v = ap.stat_values(item, ZH)
    assert v[RES] == 63 and v["explicit.stat_1671376347"] == 10
    assert ap.appraise(item, LATEST, ZH)["verdict"] == "值得卖"


def test_craft_flags():
    text = RARE_BOOTS.replace("物品等級: 79", "物品等級: 82")
    flags = ap.appraise(ap.parse_text(text, ZH), LATEST, ZH)["flags"]
    assert any("≥82" in f for f in flags) and any("空位" in f for f in flags)


@pytest.mark.parametrize("text,ok", [(RARE_BOOTS, True), ("随便一段话", False), ("稀有度: 稀有", False)])
def test_looks_like_item(text, ok):
    assert ap.looks_like_item(text) is ok


def test_gear_notes():
    from poe2radar.appraise import format_tip, gear_notes
    gear = {"targets": [{"slot": "Body Armour", "bases": [{"base": "Rusted Cuirass", "ilvl_min": 80, "mods": [
        {"stat": "explicit.stat_3299347043", "zh": "+# 最大生命", "trade_text": "# to maximum Life", "need": "T1",
         "need_level": 80, "tiers": [{"tier": 1, "level": 80, "min": 200, "max": 214},
                                     {"tier": 2, "level": 75, "min": 190, "max": 199}]}]}]}]}
    item = {"base_en": "Rusted Cuirass", "ilvl": 76, "mods": [{"id": "explicit.stat_3299347043", "value": 195,
                                                               "source": "explicit"}], "rarity": "rare"}
    notes = gear_notes(item, gear, {"stats": {}, "bases": {}})
    assert notes[0] == "后续有用:Body Armour · +# 最大生命 T2(195)✗,目标 T1;物品等级 76 不够(要 ≥80)"
    assert gear_notes({**item, "base_en": "Gold Ring"}, gear, {"stats": {}, "bases": {}}) == []
    assert gear_notes(item, None, {"stats": {}, "bases": {}}) == []
    item2 = {**item, "ilvl": 82, "mods": []}
    assert gear_notes(item2, gear, {"stats": {}, "bases": {}})[0].endswith("+# 最大生命 没有✗,目标 T1;物品等级 82 够")
    item3 = {**item, "mods": [{"id": "explicit.stat_3299347043", "value": 205, "source": "explicit"}]}
    assert "+# 最大生命 T1(205)✓" in gear_notes(item3, gear, {"stats": {}, "bases": {}})[0]
    anyg = {"targets": [{"slot": "Body Armour", "bases": [{"base": "Rusted Cuirass", "ilvl_min": 1, "mods": [
        {"stat": None, "need": "任一", "any_of": [
            {"stat": "explicit.stat_3372524247", "zh": "火焰抗性", "trade_text": "#% to Fire Resistance",
             "need": "≥10", "tiers": []},
            {"stat": "explicit.stat_3299347043", "zh": "+# 最大生命", "trade_text": "# to maximum Life",
             "need": "≥100", "tiers": []}]}]}]}]}
    assert "任一(火焰抗性 / +# 最大生命) 195✓" in gear_notes(item, anyg, {"stats": {}, "bases": {}})[0]
    low = {**item, "mods": [{"id": "explicit.stat_3299347043", "value": 50, "source": "explicit"}]}
    assert "任一(火焰抗性 / +# 最大生命)✗" in gear_notes(low, anyg, {"stats": {}, "bases": {}})[0]
    tip = format_tip({"base": "x", "ilvl": 82, "verdict": "不在查价范围", "notes": [], "flags": [],
                      "gear": ["后续有用:A"]}, {"stats": {}, "bases": {}})
    assert "后续有用:A" in tip


# ---------- 两个数值的词条(附加 X 至 Y 伤害)----------

DAGGER_TMPL = {"gate": "trial", "kind": "rare", "category": "weapon.dagger", "rarity": "rare",
               "exclude_corrupted": True,
               "steps": {"base": _step([{"stat": "explicit.stat_1509134228", "min": 65},
                                        {"stat": "explicit.stat_1940865751", "min": 9}], 0.1, 0.15, "B", "需人工")}}
DAGGER_LATEST = dict(LATEST, templates={"dagger-engraved-knife-phys": DAGGER_TMPL})

RARE_DAGGER = """物品種類: 匕首
稀有度: 稀有
痛苦 毒刺
紋刻小刀
--------
物理傷害: 34-57 (augmented)
--------
需求:
等級: 27
--------
物品等級: 31
--------
附加 9 至 15 物理傷害 (fractured)
增加 72% 物理傷害
+10 智慧
增加 30% 暴擊率
"""


def test_two_number_mod_takes_average():
    """交易站对“附加 # 至 # 伤害”按两个数的平均值筛;查价取值要一致。"""
    item = ap.parse_text(RARE_DAGGER, ZH)
    flat = [m for m in item["mods"] if m["ref"] == "Adds # to # Physical Damage"]
    assert len(flat) == 1 and flat[0]["value"] == 12.0 and flat[0]["source"] == "fractured"
    vals = ap.stat_values(item, ZH)
    assert vals["explicit.stat_1940865751"] == 12.0          # 破裂词缀也算 explicit 条件
    assert vals["fractured.stat_1940865751"] == 12.0


def test_dagger_with_added_phys_reaches_its_template():
    """回归:2026-12-14 Dot 建议买的 3C 匕首,热键曾回“没有匹配的模板”。"""
    res = ap.appraise(ap.parse_text(RARE_DAGGER, ZH), DAGGER_LATEST, ZH)
    assert res["verdict"] == "需人工" and res["template"] == "dagger-engraved-knife-phys"


def test_advanced_copy_two_number_mod():
    text = RARE_DAGGER.replace("附加 9 至 15 物理傷害 (fractured)", "附加 9(6-10) 至 15(11-17) 物理傷害")
    item = ap.parse_text(text, ZH)
    assert ap.stat_values(item, ZH)["explicit.stat_1940865751"] == 12.0


def test_step_label_for_two_number_stat():
    assert ap.step_label("explicit.stat_1940865751>=9", ZH) == "附加#至#物理傷害(两数平均 ≥9)"


def test_no_template_does_not_claim_worthless():
    """模板只覆盖少数品类;没对上不能说成不值钱(G4:低置信度不能劝人丢)。"""
    res = ap.appraise(ap.parse_text(RARE_DAGGER, ZH), LATEST, ZH)
    assert res["verdict"] == "没有匹配的模板"
    assert not any("大概率不值钱" in n for n in res["notes"])
    assert any("不代表不值钱" in n for n in res["notes"])


def test_gear_notes_tiers_two_number_mod_by_first_number():
    """说明书对“附加 # 至 # 伤害”的分档按第一个数(下限)的范围;提示要用第一个数分档,不能拿平均值去套。"""
    from poe2radar.appraise import gear_notes
    gear = {"targets": [{"slot": "Weapon 1", "bases": [{"base": "Engraved Knife", "ilvl_min": 16, "mods": [
        {"stat": "explicit.stat_1940865751", "zh": "附加#至#物理傷害", "trade_text": "Adds # to # Physical Damage",
         "need": "T2", "need_level": 16, "tiers": [{"tier": 1, "level": 30, "min": 10, "max": 14},
                                                   {"tier": 2, "level": 16, "min": 6, "max": 9}]}]}]}]}
    notes = gear_notes(ap.parse_text(RARE_DAGGER, ZH), gear, ZH)
    assert notes[0] == "后续有用:Weapon 1 · 附加#至#物理傷害 T2(9 至 15)✓,目标 T2;物品等级 31 够"
