"""繁中识别对照表:EE2 v0.16.5 起盾牌拆成 Targe / CrestShield 两个类别,都要映射到交易站的 armour.shield。"""
import json

from poe2radar.zhdata import build


def _item(name, ref, cat):
    return json.dumps({"name": name, "refName": ref, "namespace": "ITEM", "craftable": {"category": cat}}, ensure_ascii=False)


def test_split_shield_categories_map_to_shield():
    lines = [_item("鑲釘圓盾", "Studded Targe", "Targe"),
             _item("絲克瑪紋章盾", "Sekheman Crest Shield", "CrestShield"),
             _item("塔盾", "Tower Shield", "Shield")]
    bases = build([], lines, "x")["bases"]
    assert bases["鑲釘圓盾"] == ["Studded Targe", "armour.shield"]
    assert bases["絲克瑪紋章盾"] == ["Sekheman Crest Shield", "armour.shield"]
    assert bases["塔盾"] == ["Tower Shield", "armour.shield"]


def test_non_equipment_categories_still_skipped():
    bases = build([], [_item("崇高石", "Exalted Orb", "Currency")], "x")["bases"]
    assert bases == {}


def _stat(ref, zh, ids):
    return {"ref": ref, "matchers": [{"string": z} for z in zh], "trade": {"ids": ids}}


def test_resolve_wrapper_lines_are_flattened_and_merged_by_ref():
    """EE2 v0.16.5 起同一英文写法的多条词条包在 {"resolve":…, "stats":[…]} 里;要展开并按 ref 合并(与旧版一致)。"""
    wrapped = json.dumps({"resolve": {"strat": "select"}, "stats": [
        _stat("#% increased Attack Speed", ["增加#%攻擊速度"], {"explicit": ["explicit.stat_210067635"]}),
        _stat("#% increased Attack Speed", ["增加#%攻擊速度"], {"explicit": ["explicit.stat_681332047"]}),
        _stat("#% increased Movement Speed", ["玩家增加#%移動速度"], {"sanctum": ["sanctum.stat_1"]}),
    ]}, ensure_ascii=False)
    plain = json.dumps(_stat("#% increased Movement Speed", ["增加#%移動速度"],
                             {"explicit": ["explicit.stat_2250533757"]}), ensure_ascii=False)
    stats = build([wrapped, plain], [], "x")["stats"]
    assert stats["#% increased Attack Speed"]["ids"]["explicit"] == ["explicit.stat_210067635", "explicit.stat_681332047"]
    assert stats["#% increased Attack Speed"]["zh"] == [["增加#%攻擊速度", False]]
    assert stats["#% increased Movement Speed"]["ids"] == {"explicit": ["explicit.stat_2250533757"]}


def test_two_number_matchers_go_to_stats_multi_only():
    """“附加#至#物理傷害”这类两个数值的写法只进 stats_multi(给商店正则),查价用的 stats 不变。"""
    line = json.dumps(_stat("Adds # to # Physical Damage", ["附加#至#物理傷害"],
                            {"explicit": ["explicit.stat_1940865751"]}), ensure_ascii=False)
    doc = build([line], [], "x")
    assert "Adds # to # Physical Damage" not in doc["stats"]
    assert doc["stats_multi"]["Adds # to # Physical Damage"] == {
        "zh": [["附加#至#物理傷害", False]], "ids": {"explicit": ["explicit.stat_1940865751"]}}
