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


LIFE = {"stat": "explicit.stat_3299347043", "zh": "+# 最大生命", "trade_text": "# to maximum Life", "need": "T1",
        "need_level": 80, "affix": "prefix", "current": None,
        "tiers": [{"tier": 1, "level": 80, "min": 200, "max": 214}, {"tier": 2, "level": 75, "min": 190, "max": 199},
                  {"tier": 3, "level": 60, "min": 150, "max": 189}]}
NOZH = {"stats": {}, "bases": {}}
NOW = datetime(2026, 12, 16, 2, tzinfo=timezone.utc)


def _g(mods=None, fetched_at="2026-12-16T00:00:00Z", **target):
    t = {"slot": "Body Armour", "priority": 1, "bases": [{"base": "Rusted Cuirass", "ilvl_min": 80, "mods": mods or [LIFE]}]}
    t.update(target)
    return {"build": {"fetched_at": fetched_at, "level": 54}, "targets": [t]}


def _it(value=None, ilvl=76, **over):
    mods = [] if value is None else [{"id": "explicit.stat_3299347043", "value": value, "source": "explicit"}]
    return {"base_en": "Rusted Cuirass", "ilvl": ilvl, "mods": mods, "rarity": "rare", **over}


def test_gear_notes_say_how_many_core_mods_hit():
    from poe2radar.appraise import gear_notes
    n = gear_notes(_it(195), _g(), NOZH, now=NOW)
    assert n[0] == "后续有用:Body Armour · 核心 1 条中 0 条;物品等级 76 不够(要 ≥80)"
    assert n[1].startswith("  +# 最大生命 T2(195)✗ 目标 T1")
    assert gear_notes(_it(205, ilvl=82), _g(), NOZH, now=NOW)[0] == "后续有用:Body Armour · 核心 1 条中 1 条;物品等级 82 够"
    assert gear_notes({**_it(195), "base_en": "Gold Ring"}, _g(), NOZH, now=NOW) == []
    assert gear_notes(_it(195), None, NOZH) == []


def test_gear_notes_compare_with_what_is_worn_when_snapshot_is_fresh():
    from poe2radar.appraise import gear_notes
    worn = dict(LIFE, current=160.0)                                    # 身上 T3
    assert gear_notes(_it(195), _g([worn]), NOZH, now=NOW)[1].endswith("· 身上 T3(160),这件高 1 档")
    assert gear_notes(_it(155), _g([worn]), NOZH, now=NOW)[1].endswith("· 身上 T3(160),同档")
    assert gear_notes(_it(195), _g(), NOZH, now=NOW)[1].endswith("· 身上没有这条")


def test_gear_notes_skip_comparison_when_snapshot_is_old():
    from poe2radar.appraise import gear_notes
    worn = dict(LIFE, current=160.0)
    n = gear_notes(_it(195), _g([worn], fetched_at="2026-12-13T02:00:00Z"), NOZH, now=NOW)
    assert "身上" not in n[1]
    assert n[-1] == "角色快照是 3 天前的(54 级),没和身上比"
    n = gear_notes(_it(195), _g([worn], fetched_at=None), NOZH, now=NOW)
    assert n[-1] == "没有角色快照的时间,没和身上比"


def test_gear_notes_say_whether_a_missing_mod_can_still_be_made():
    from poe2radar.appraise import gear_notes
    line = lambda item: gear_notes(item, _g(), NOZH, now=NOW)[1]
    # 高级复制(Ctrl+Alt+C)带前后缀:前缀还有空位,物品等级 76 最高出 T2
    assert "还能出:前缀有空位,物品等级 76 最高 T2,够不到目标 T1" in line(_it(affixes={"prefix": 2, "suffix": 3}))
    assert "还能出:前缀有空位,物品等级 82 最高 T1" in line(_it(ilvl=82, affixes={"prefix": 0, "suffix": 0}))
    assert "前缀已满,出不了" in line(_it(affixes={"prefix": 3, "suffix": 1}))
    assert "物品等级 50 出不了这条" in line(_it(ilvl=50, affixes={"prefix": 0, "suffix": 0}))
    assert "已污染,做不了" in line(_it(corrupted=True, affixes={"prefix": 0, "suffix": 0}))
    # 普通复制不知道前后缀
    assert "物品等级 76 最高 T2,够不到目标 T1;有没有空位用 Ctrl+Alt+C 复制再查" in line(_it())
    full = _it()
    full["mods"] = [{"id": f"explicit.stat_{i}", "value": 1, "source": "explicit"} for i in range(6)]
    assert "6 条词缀已满,出不了" in line(full)


def test_gear_notes_use_the_latest_stage_and_cover_whole_classes():
    from poe2radar.appraise import gear_notes
    g = _g()
    g["targets"].append({"slot": "Body Armour", "priority": 3, "bases": [{"base": "Rusted Cuirass", "ilvl_min": 60,
                                                                         "mods": [dict(LIFE, need="T3", need_level=60)]}]})
    n = gear_notes(_it(195), g, NOZH, now=NOW)
    assert [x for x in n if x.startswith("后续有用")] == ["后续有用:Body Armour · 核心 1 条中 1 条;物品等级 76 够"]
    ring = {"build": {"fetched_at": "2026-12-16T00:00:00Z"}, "targets": [
        {"slot": "Ring 1", "priority": 1, "bases": [], "classes": [{"class": "Ring", "ilvl_min": 60, "mods": [dict(LIFE, need="T3", need_level=60)]}]}]}
    item = {**_it(195), "base_en": "Gold Ring", "category": "accessory.ring"}
    assert gear_notes(item, ring, NOZH, now=NOW)[0] == "后续有用:Ring 1 · 核心 1 条中 1 条;物品等级 76 够"


def test_gear_notes_any_of():
    from poe2radar.appraise import format_tip, gear_notes
    anyg = _g([{"stat": None, "need": "任一", "any_of": [
        {"stat": "explicit.stat_3372524247", "zh": "火焰抗性", "trade_text": "#% to Fire Resistance", "need": "≥10", "tiers": []},
        {"stat": "explicit.stat_3299347043", "zh": "+# 最大生命", "trade_text": "# to maximum Life", "need": "≥100", "tiers": []}]}])
    assert "  任一(火焰抗性 / +# 最大生命) 195✓" in gear_notes(_it(195), anyg, NOZH, now=NOW)
    assert "  任一(火焰抗性 / +# 最大生命)✗" in gear_notes(_it(50), anyg, NOZH, now=NOW)
    tip = format_tip({"base": "x", "ilvl": 82, "verdict": "不在查价范围", "notes": [], "flags": [],
                      "gear": ["后续有用:A"]}, NOZH)
    assert "后续有用:A" in tip


def test_advanced_copy_tells_prefixes_from_suffixes():
    text = RARE_BOOTS.replace("增加 30% 移動速度",
                              '{ 前綴詞綴 "羚羊的" (階層：3) — 速度 }\n增加 25(25-25)% 移動速度').replace(
        "+33% 冰冷抗性", '{ 後綴詞綴 "北極熊之" (階層：3) }\n+33(31-35)% 冰冷抗性').replace(
        "+34% 閃電抗性", '{ 後綴詞綴 "雷雲之" (階層：3) }\n+34(31-35)% 閃電抗性')
    assert ap.parse_text(text, ZH)["affixes"] == {"prefix": 1, "suffix": 2}
    assert ap.parse_text(RARE_BOOTS, ZH)["affixes"] is None          # 普通复制没有这个信息


@pytest.mark.parametrize("suffix", ["2E", "白82+2E", "★", "★破甲33+", "★破甲33+|白82+2E|物傷≈24E", "物傷≈1.5D"])
def test_name_patch_suffixes_are_removed_from_the_name(suffix):
    text = f"物品種類: 長矛\n稀有度: 普通\n艾古亞長矛 {suffix}\n--------\n物品等級: 82\n"
    item = ap.parse_text(text, ZH)
    assert item["base_en"] == "Akoyan Spear" and item["name"] == "艾古亞長矛"


# ---------- 没全中的组合也要说(用户 12-16:热键不要一对一命中)----------

def test_near_miss_lists_what_hit_and_what_is_missing():
    text = RARE_BOOTS.replace("+34% 閃電抗性", "+10% 閃電抗性")          # 移速 30 ✓,总抗 43 < 60 ✗
    res = ap.appraise(ap.parse_text(text, ZH), LATEST, ZH)
    assert res["verdict"] == "没有匹配的模板"
    near = res["near"][0]
    assert (near["template"], near["hit"], near["total"]) == ("boots-ms-res", 1, 2)
    tip = "\n".join(ap.format_tip(res, ZH, 400))
    assert "接近组合,没全中" in tip
    assert "接近:boots-ms-res 中 1/2 · ✓移速 ≥25 · ✗总元素抗 ≥60(现 43)" in tip


def test_near_miss_from_a_trial_template_gives_no_price():
    text = "物品種類: 戒指\n稀有度: 稀有\n災禍 之環\n藍玉戒指\n--------\n物品等級: 70\n--------\n+30% 冰冷抗性\n"
    ring = dict(RING, steps={"base": _step([{"stat": RES, "min": 60}, {"stat": "pseudo.pseudo_total_life", "min": 50}],
                                           0.2, 0.3, "C", "需人工")})
    res = ap.appraise(ap.parse_text(text, ZH), dict(LATEST, templates={"ring-ele-res": ring}), ZH)
    assert res["near"] == []                                           # 一条都没中(总抗 30 < 60)不算接近
    res = ap.appraise(ap.parse_text(text.replace("+30%", "+30% 火焰抗性\n+31%"), ZH), dict(LATEST, templates={"ring-ele-res": ring}), ZH)
    assert res["near"][0]["hit"] == 1
    assert "模板还在试运行,没有价" in "\n".join(ap.format_tip(res, ZH, 400))


def test_near_miss_uses_the_name_tag_and_covers_magic_items():
    text = "物品種類: 鞋子\n稀有度: 魔法\n迅捷的華麗脛甲之北極熊\n--------\n物品等級: 70\n--------\n增加 30% 移動速度\n"
    latest = dict(LATEST, templates={"boots-ms-res": dict(BOOTS, tag="移速抗")})
    res = ap.appraise(ap.parse_text(text, ZH), latest, ZH)
    assert res["near"][0]["hit"] == 1
    assert "接近:移速抗 中 1/2" in "\n".join(ap.format_tip(res, ZH, 400))


def test_white_base_below_the_item_level_says_what_level_is_worth_money():
    text = "物品種類: 長矛\n稀有度: 普通\n艾古亞長矛 白82+2E\n--------\n物品等級: 79\n"
    res = ap.appraise(ap.parse_text(text, ZH), LATEST, ZH)
    assert res["verdict"] == "没有匹配的模板"
    assert "这个底子的白板要物品等级 ≥82 才值 40E(这件 79)" in "\n".join(ap.format_tip(res, ZH, 400))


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
    assert notes[0] == "后续有用:Weapon 1 · 核心 1 条中 1 条;物品等级 31 够"
    assert notes[1] == "  附加#至#物理傷害 T2(9 至 15)✓ 目标 T2"


def test_near_miss_prices_the_best_rung_the_item_would_reach_once_completed():
    # 移速 30 ✓、总抗 43 ✗:补上总抗后够得到“移速 ≥30”那一档(0.8 Div),够不到“移速 ≥35”(2 Div)
    text = RARE_BOOTS.replace("+34% 閃電抗性", "+10% 閃電抗性")
    res = ap.appraise(ap.parse_text(text, ZH), LATEST, ZH)
    assert res["near"][0]["qf_div"] == 0.8
    assert "补齐后理想价 ≈320E(不是这件的实价)" in "\n".join(ap.format_tip(res, ZH, 400))


def test_near_miss_says_when_the_completed_item_is_still_cheap_or_unsure():
    text = RARE_BOOTS.replace("+34% 閃電抗性", "+10% 閃電抗性")
    f = [{"stat": MS, "min": 25}, {"stat": RES, "min": 60}]
    cheap = dict(BOOTS, steps={"base": _step(f, 0.01, 0.02, "A", "不值得")})
    res = ap.appraise(ap.parse_text(text, ZH), dict(LATEST, templates={"boots-ms-res": cheap}), ZH)
    assert "  补齐后也低于最小计价单位,不值得" in ap.format_tip(res, ZH, 400)
    unsure = dict(BOOTS, steps={"base": _step(f, 0.3, 0.4, "C", "需人工")})
    res = ap.appraise(ap.parse_text(text, ZH), dict(LATEST, templates={"boots-ms-res": unsure}), ZH)
    assert "  可信度不够,没有价" in ap.format_tip(res, ZH, 400)


def test_gear_notes_merge_slots_that_read_the_same():
    from poe2radar.appraise import gear_notes
    g = _g(fetched_at=None)
    g["targets"] = [dict(g["targets"][0], slot="Weapon 1"), dict(g["targets"][0], slot="Weapon 2")]
    n = gear_notes(_it(195), g, NOZH, now=NOW)
    assert n[0] == "后续有用:Weapon 1 / Weapon 2 · 核心 1 条中 0 条;物品等级 76 不够(要 ≥80)"
    assert len([x for x in n if x.startswith("  ")]) == 1


def test_gear_notes_name_a_mod_in_chinese_when_the_target_data_has_no_translation():
    from poe2radar.appraise import gear_notes
    flat = {"stat": "explicit.stat_1940865751", "zh": None, "trade_text": "Adds # to # Physical Damage", "need": "T2",
            "need_level": 16, "tiers": [{"tier": 1, "level": 30, "min": 10, "max": 14}, {"tier": 2, "level": 16, "min": 6, "max": 9}]}
    gear = {"targets": [{"slot": "Weapon 1", "priority": 1, "bases": [{"base": "Engraved Knife", "ilvl_min": 16, "mods": [flat]}]}]}
    assert gear_notes(ap.parse_text(RARE_DAGGER, ZH), gear, ZH, now=NOW)[1].startswith("  附加#至#物理傷害 T2(9 至 15)✓")


def test_tip_puts_my_build_before_the_sell_side_guess():
    text = RARE_BOOTS.replace("+34% 閃電抗性", "+10% 閃電抗性")
    res = ap.appraise(ap.parse_text(text, ZH), LATEST, ZH)
    res["gear"] = ["后续有用:Boots · 核心 1 条中 1 条;物品等级 79 够"]
    tip = ap.format_tip(res, ZH, 400)
    assert tip.index(res["gear"][0]) < next(i for i, l in enumerate(tip) if l.startswith("接近:"))


# ---------- 稀有装模板指定了底子时要核对底子(NL,design 2026-12-16 的后续项)----------
# 按某个底子抽样的 kind: rare 模板,整套命中时也只能套到那个底子上,不能套到同类别的别的底子。

# RARE_DAGGER 是“紋刻小刀”(Engraved Knife),category weapon.dagger。做一个够得上、已过市场闸的价格档。
DAGGER_BASE_TMPL = dict(DAGGER_TMPL, gate="active", base_type="Engraved Knife",
                        steps={"base": _step([{"stat": "explicit.stat_1509134228", "min": 65},
                                              {"stat": "explicit.stat_1940865751", "min": 9}], 0.5, 0.6)})


def test_rare_template_with_base_type_matches_the_exact_base():
    latest = dict(LATEST, templates={"dagger-engraved-knife-phys": DAGGER_BASE_TMPL})
    res = ap.appraise(ap.parse_text(RARE_DAGGER, ZH), latest, ZH)
    assert res["verdict"] == "值得卖" and res["template"] == "dagger-engraved-knife-phys"


def test_rare_template_with_base_type_skips_the_wrong_base_in_the_same_category():
    # 模板按另一种匕首(Stiletto)抽样;这件是 Engraved Knife,同属 weapon.dagger 但不是同一个底子。
    wrong = dict(DAGGER_BASE_TMPL, base_type="Stiletto")
    latest = dict(LATEST, templates={"dagger-stiletto-phys": wrong})
    res = ap.appraise(ap.parse_text(RARE_DAGGER, ZH), latest, ZH)
    assert res["verdict"] == "没有匹配的模板"


def test_rare_template_with_base_type_does_not_match_an_unknown_base():
    # appraise 对认不出底子的物品会提前返回,所以直接验底子判定:底子未知(None)时指定底子的模板不该命中。
    item = {"base_en": None, "category": "weapon.dagger", "rarity": "rare", "corrupted": False, "ilvl": 31}
    assert ap._template_fits(item, DAGGER_BASE_TMPL) is False


def test_category_wide_rare_template_without_base_type_still_matches_by_category():
    # 不指定底子的 kind: rare 模板仍按类别命中整类(DAGGER_TMPL 没有 base_type)。
    assert "base_type" not in DAGGER_TMPL
    res = ap.appraise(ap.parse_text(RARE_DAGGER, ZH), DAGGER_LATEST, ZH)
    assert res["verdict"] == "需人工" and res["template"] == "dagger-engraved-knife-phys"


def test_white_base_template_still_gates_on_base_and_item_level():
    # 回归:kind: base 的白底模板不受本次改动影响,仍按底子名 + 物品等级判定。
    ok = ap.appraise(ap.parse_text("物品種類: 長矛\n稀有度: 普通\n艾古亞長矛\n--------\n物品等級: 82\n", ZH), LATEST, ZH)
    assert ok["verdict"] == "值得卖" and ok["template"] == "base-akoyan-spear"
    low = ap.appraise(ap.parse_text("物品種類: 長矛\n稀有度: 普通\n艾古亞長矛\n--------\n物品等級: 81\n", ZH), LATEST, ZH)
    assert low["verdict"] == "没有匹配的模板"


def test_near_miss_works_for_a_template_that_has_not_been_sampled_yet():
    # 新模板还没抽过(steps 为空),热键按 latest 里写的基础条件照样说中了几条、缺哪条,不给价
    text = "物品種類: 鞋子\n稀有度: 魔法\n迅捷的華麗脛甲之北極熊\n--------\n物品等級: 70\n--------\n增加 30% 移動速度\n"
    fresh = dict(BOOTS, gate="trial", tag="移速抗", steps={},
                 require=[{"stat": MS, "min": 25}, {"stat": RES, "min": 60}])
    res = ap.appraise(ap.parse_text(text, ZH), dict(LATEST, templates={"boots-new": fresh}), ZH)
    assert res["near"][0]["hit"] == 1 and res["near"][0]["total"] == 2
    tip = "\n".join(ap.format_tip(res, ZH, 400))
    assert "接近:移速抗 中 1/2" in tip and "模板还在试运行,没有价" in tip


def test_full_hit_on_a_template_not_sampled_yet_says_which_combo_without_a_price():
    # 新模板还没抽过:整套命中时也要说对上了哪个组合(带短写法),但不给价(12-18)
    fresh = dict(BOOTS, gate="trial", tag="移速", steps={}, require=[{"stat": MS, "min": 25}])
    res = ap.appraise(ap.parse_text(RARE_BOOTS, ZH), dict(LATEST, templates={"boots-new": fresh}), ZH)
    assert res["verdict"] == "需人工" and res["template"] == "boots-new" and res["qf_div"] is None
    tip = "\n".join(ap.format_tip(res, ZH, 400))
    assert "依据:boots-new(移速)" in tip and "还没抽过样" in tip and "点这个提示" not in tip


def test_white_base_not_sampled_yet_is_named_without_a_price():
    text = "物品種類: 腰帶\n稀有度: 普通\n重革腰帶\n--------\n物品等級: 60\n"
    chance = {"gate": "trial", "kind": "base", "base_type": "Heavy Belt", "ilvl_min": 50, "category": "accessory",
              "rarity": "normal", "exclude_corrupted": True, "require": [], "steps": {}}
    res = ap.appraise(ap.parse_text(text, ZH), dict(LATEST, templates={"base-heavy-belt": chance}), ZH)
    assert res["verdict"] == "需人工" and res["template"] == "base-heavy-belt"
    assert "去交易站搜同底子白板看看" in "\n".join(ap.format_tip(res, ZH, 400))
    low = ap.appraise(ap.parse_text(text.replace("60", "40"), ZH), dict(LATEST, templates={"base-heavy-belt": chance}), ZH)
    assert low["verdict"] == "没有匹配的模板"                           # 物品等级不够就不算


def test_magic_item_that_already_has_every_base_mod_of_a_combo_is_called_out():
    # 蓝装带齐了某个组合的全部基础词缀(如蓝法杖带高档更多法伤):以前主流程只比稀有装、“接近”又跳过全中,
    # 结果显示“没有匹配的模板”。现在要说“蓝装已带齐”,有价时给做成稀有装后的理想价(12-18)
    text = "物品種類: 鞋子\n稀有度: 魔法\n迅捷的華麗脛甲之北極熊\n--------\n物品等級: 70\n--------\n增加 30% 移動速度\n"
    one = dict(BOOTS, gate="trial", tag="移速", steps={}, require=[{"stat": MS, "min": 25}])
    res = ap.appraise(ap.parse_text(text, ZH), dict(LATEST, templates={"boots-one": one}), ZH)
    n = res["near"][0]
    assert (n["hit"], n["total"], n["miss"]) == (1, 1, [])
    tip = "\n".join(ap.format_tip(res, ZH, 400))
    assert "蓝装已带齐:移速 1/1" in tip and "模板还在试运行,没有价" in tip and "接近组合,没全中" not in tip
    priced = dict(BOOTS, tag="移速", steps={"base": _step([{"stat": MS, "min": 25}], 0.5, 0.6)})
    res = ap.appraise(ap.parse_text(text, ZH), dict(LATEST, templates={"boots-one": priced}), ZH)
    assert "做成稀有装后理想价 ≈" in "\n".join(ap.format_tip(res, ZH, 400))


@pytest.mark.parametrize("name", ["★艾古亞長矛", "★艾古亞長矛 物%≈5D", "★艾古亞長矛 白82+2E|物%≈5D"])
def test_leading_star_from_the_name_patch_is_removed(name):
    # 12-18 起 ★ 放名字最前面(用户要求),热键要照样认出底子
    item = ap.parse_text(f"物品種類: 長矛\n稀有度: 普通\n{name}\n--------\n物品等級: 82\n", ZH)
    assert item["base_en"] == "Akoyan Spear" and item["name"] == "艾古亞長矛"
