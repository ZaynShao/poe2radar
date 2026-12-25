import json
import struct
from pathlib import Path

from poe2radar.book_build import build, over_threshold, strip_markup
from tests.book_fixtures import tiny_src


def test_strip_markup():
    assert strip_markup("augments a [ItemRarity|Rare] item") == "augments a Rare item"
    assert strip_markup("click a [Rare] item") == "click a Rare item"
    assert strip_markup(None) is None


def test_pools_and_bases():
    db = build(tiny_src())
    assert list(db["pools"]) == ["Body Armour#1"]
    p = db["pools"]["Body Armour#1"]
    assert p["bases"] == ["Rusted Cuirass"]          # unique_only 的 Hidden Vest 被排除
    assert p["prefix"] == {"IncreasedLife": ["IncreasedLife2", "IncreasedLife1"]}   # T1 在前
    assert p["suffix"] == {"FireResistance": ["FireResist1"]}
    b = db["bases"]["Rusted Cuirass"]
    assert b["zh"] == "鏽蝕胸甲" and b["pool"] == "Body Armour#1"
    assert b["props"] == {"armour": {"min": 45, "max": 45}} and b["req"] == {"level": 1, "strength": 10}


def test_mods_trade_zh_weight():
    db = build(tiny_src())
    life = db["mods"]["IncreasedLife2"]
    assert life["trade"] == ["explicit.stat_3299347043"]
    assert life["trade_text"] == "# to maximum Life"
    assert life["stats"] == [{"id": "base_maximum_life", "min": 20, "max": 29, "trade_text": "# to maximum Life"}]
    assert life["zh"] == "+# 最大生命" and life["weight"] == 1000 and life["level"] == 6
    fire = db["mods"]["FireResist1"]
    assert fire["text"] == "+(6-10)% to Fire Resistance"
    assert fire["zh"] is None and fire["weight"] is None     # CoE 权重为 1 视为占位 → 未知
    assert "UniqueX" not in db["mods"]


def test_items_uniques_gems():
    db = build(tiny_src())
    c = db["items"]["Chaos Orb"]
    assert c["zh"] == "混沌石" and c["class"] == "StackableCurrency" and c["stack"] == 20
    assert c["description"] == "Removes a random modifier and augments a Rare item"
    assert db["uniques"]["Kaom's Heart"] == {"zh": "卡蘭之心", "base": "Rusted Cuirass", "base_zh": "鏽蝕胸甲",
                                            "category": "armour"}
    assert list(db["gems"]) == ["Fireball"] and db["gems"]["Fireball"]["zh"] == "火球"


def test_coverage_and_threshold():
    db = build(tiny_src())
    cov = db["coverage"]
    assert cov["counts"]["mods"] == 3 and cov["mods_no_zh"] == round(1 / 3, 4) and cov["mods_no_trade"] == 0.0
    assert "mods_no_zh" in over_threshold(cov)


def test_deterministic():
    a = json.dumps(build(tiny_src()), ensure_ascii=False, sort_keys=True)
    b = json.dumps(build(tiny_src()), ensure_ascii=False, sort_keys=True)
    assert a == b


def test_implicit_without_text_is_skipped():
    src = tiny_src()
    src["mods"]["HiddenImp"] = {"text": None, "stats": [], "generation_type": "unique", "domain": "item"}
    src["base_items"]["B1"]["implicits"] = ["HiddenImp"]
    assert build(src)["bases"]["Rusted Cuirass"]["implicits"] == []


def test_coe_weights_ignore_placeholders():
    from poe2radar.book_build import coe_weights
    coe = {"modifiers": {"seq": [{"id_modifier": "1", "modgroups": "[\"G\"]"}, {"id_modifier": "2", "modgroups": "[\"G\"]"},
                                 {"id_modifier": "3", "modgroups": "[\"H\"]"}]},
           "tiers": {"1": {"10": [{"ilvl": "1", "weighting": "1000"}], "11": [{"ilvl": "1", "weighting": "1"}]},
                     "2": {"10": [{"ilvl": "1", "weighting": "0"}]},
                     "3": {"10": [{"ilvl": "1", "weighting": "1000"}], "11": [{"ilvl": "1", "weighting": "500"}]}}}
    w = coe_weights(coe)
    assert w["G|1"] == 1000 and w["H|1"] is None


def test_coe_weights_skip_null_modgroups():
    # CoE 1.0 数据里有词缀的 modgroups 是字符串 "null"(如 7112 Maximum Impales),不该让生成崩溃
    from poe2radar.book_build import coe_weights
    coe = {"modifiers": {"seq": [{"id_modifier": "1", "modgroups": "null"}, {"id_modifier": "2", "modgroups": "[\"G\"]"}]},
           "tiers": {"1": {"10": [{"ilvl": "1", "weighting": "1000"}]}, "2": {"10": [{"ilvl": "1", "weighting": "800"}]}}}
    assert coe_weights(coe) == {"G|1": 800}


def test_zh_falls_back_to_trade_id_for_local_text():
    src = tiny_src()
    src["zh_stats"] = {"# to maximum Life": {"ids": {"explicit": ["explicit.stat_3299347043"]}, "zh": [["+# 最大生命", False]]}}
    for e in src["stat_desc"]:
        for t in e.get("trade_stats") or []:
            t["text"] = t["text"] + " (Local)"
    db = build(src)
    assert any(m["zh"] == "+# 最大生命" for m in db["mods"].values())


def _src_with_stat_desc(entries):
    src = tiny_src()
    src["stat_desc"] = [{"ids": [sid], "trade_stats": [{"id": t, "text": text, "type": "explicit"} for t in tids]}
                        for sid, tids, text in entries]
    for i, (sid, _, _) in enumerate(entries):
        src["mods"][["IncreasedLife1", "FireResist1"][i]]["stats"] = [{"id": sid, "min": 5, "max": 9}]
    return src


def test_local_crit_chance_gets_weapon_trade_id():
    # 数据源把武器的本地暴击率也指到全局编号,按它搜匕首是 0 把(2026-12-25);武器挂单实际是 2375316951
    text = "#% increased Critical Hit Chance"
    db = build(_src_with_stat_desc([("local_critical_strike_chance_+%", ["explicit.stat_587431675"], text),
                                    ("critical_strike_chance_+%", ["explicit.stat_587431675"], text)]))
    local, glob = db["mods"]["IncreasedLife1"], db["mods"]["FireResist1"]
    assert local["trade"] == ["explicit.stat_2375316951"] and local["trade_text"] == text
    assert glob["trade"] == ["explicit.stat_587431675"] and glob["trade_text"] == text


def test_spirit_percent_keeps_only_own_trade_id():
    # 数据源给权杖的本地精魂和全局精魂都挂了两个编号,会被当成混合词缀;各留自己的那个
    both, text = ["explicit.stat_1416406066", "explicit.stat_3984865854"], "#% increased Spirit"
    db = build(_src_with_stat_desc([("local_spirit_+%", both, text), ("spirit_+%", both, text)]))
    assert db["mods"]["IncreasedLife1"]["trade"] == ["explicit.stat_3984865854"]
    assert db["mods"]["FireResist1"]["trade"] == ["explicit.stat_1416406066"]


def test_missing_trade_id_is_filled():
    # “#% more Spell Damage”在交易网站有 3 个同文字编号(法器、法杖、长杖各一个),数据源对不上就没给
    src = _src_with_stat_desc([("wand_mod_all_spell_damage_+%_final", [], ""), ("foci_mod_all_spell_damage_+%_final", [], "")])
    mods = build(src)["mods"]
    assert mods["IncreasedLife1"]["trade"] == ["explicit.stat_586295982"]
    assert mods["FireResist1"]["trade"] == ["explicit.stat_3217704906"]
    assert mods["FireResist1"]["trade_text"] == "#% more Spell Damage"


def test_wrong_trade_id_is_replaced_with_its_own_text():
    db = build(_src_with_stat_desc([
        ("num_charm_slots", ["explicit.stat_2582079000"], "Has # Charm Slot"),
        ("maximum_mana_%_gained_on_kill", ["explicit.stat_1030153674"], "Recover #% of maximum Mana on Kill")]))
    slot, mana = db["mods"]["IncreasedLife1"], db["mods"]["FireResist1"]
    assert (slot["trade"], slot["trade_text"]) == (["explicit.stat_554899692"], "# Charm Slot (Global)")
    assert (mana["trade"], mana["trade_text"]) == (["explicit.stat_1604736568"], "Recover #% of maximum Mana on Kill (Jewel)")


def _murmur2(b, seed):
    m, u = 0x5bd1e995, 0xffffffff
    h, n = seed ^ len(b), len(b) // 4 * 4
    for (k,) in struct.iter_unpack("<I", b[:n]):
        k = k * m & u
        h = h * m & u ^ (k ^ k >> 24) * m & u
    if b[n:]:
        h = (h ^ int.from_bytes(b[n:], "little")) * m & u
    h = (h ^ h >> 13) * m & u
    return h ^ h >> 15


def test_trade_overrides_are_computed_and_exist_on_trade_site():
    # 交易编号 = 词条内部名的哈希:先单独哈希内部名,再对结果(小端 4 字节)哈希一次
    from poe2radar.book_build import TRADE_OVERRIDES
    stats = json.loads((Path(__file__).resolve().parents[1] / "data/ref/stats.json").read_text(encoding="utf-8"))
    site = {e["id"]: e["text"] for g in stats["result"] for e in g["entries"]}
    for sid, (tid, text) in {"base_maximum_life": ("explicit.stat_3299347043", "# to maximum Life"), **TRADE_OVERRIDES}.items():
        assert tid == f"explicit.stat_{_murmur2(struct.pack('<I', _murmur2(sid.encode(), 0xC58F1A7B)), 0x02312233)}", sid
        assert site.get(tid) == text, sid
