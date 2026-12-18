import csv
import gzip
import json

import pytest

from poe2radar.anchor import DIV, EX
from poe2radar.labels import build_label_rows, fmt_price, item_values, write_csv

CHAOS = "Metadata/Items/Currency/CurrencyRerollRare"
OMEN = "Metadata/Items/Currency/CurrencyOmenX"
RARE_ONLY_EX = "Metadata/Items/Currency/CurrencyOnlyEx"


def market(a, b, va, vb):
    return {"market_id": f"{a}|{b}", "volume_traded": {a: va, b: vb}}


HOURS = [
    {"markets": [market(EX, DIV, 2000, 10), market(CHAOS, DIV, 100, 20), market(OMEN, DIV, 3, 15),
                 market(RARE_ONLY_EX, EX, 4, 120)]},
    {"markets": [market(EX, DIV, 2000, 10), market(CHAOS, DIV, 100, 20), market(OMEN, DIV, 2, 10)]},
]


def test_fmt_price_ladder():
    assert fmt_price(12.37, 200) == "12.3D"
    assert fmt_price(1.0, 200) == "1D"
    assert fmt_price(0.2, 200) == "40E"
    assert fmt_price(0.03, 200) == "6E"
    assert fmt_price(0.004, 200) == "<1E"


def test_item_values_from_div_and_ex_pairs():
    v = item_values(HOURS, div_ex=200, min_volume=3)
    assert v[CHAOS]["div"] == pytest.approx(40 / 200)          # 每件 0.2 D
    assert v[OMEN]["div"] == pytest.approx(25 / 5)
    assert v[RARE_ONLY_EX]["div"] == pytest.approx(120 / 4 / 200)  # 只有对 Ex 的市场,按锚折算
    assert v[DIV]["div"] == 1.0
    assert EX not in v                                         # 计价单位本身不标


GEM = "Metadata/Items/Gems/SkillGemUncut12"


def test_cheap_item_follows_bulk_market_not_divine_small_packs():
    # 12-16 实例:12 级技能宝石对 Exalted 成交 3504 件(每件 0.88 E),对 Divine 只有 98 件整包(每件 0.112 D ≈ 22 E)。
    # 旧规则只要 Divine 市场够 3 件就只看它,价签高了 22 倍。
    hours = [{"markets": [market(EX, DIV, 2000, 10), market(GEM, EX, 3504, 3084), market(GEM, DIV, 98, 11),
                          market(GEM, CHAOS, 470, 180), market(EX, CHAOS, 650, 100)]}]
    v = item_values(hours, div_ex=200, min_volume=3, ex_per_chaos=6.5)
    assert v[GEM]["div"] == pytest.approx(3084 / 3504 / 200)
    assert v[GEM]["volume"] == 3504 + 98 + 470


def test_item_only_traded_for_chaos_is_priced():
    hours = [{"markets": [market(EX, DIV, 2000, 10), market(EX, CHAOS, 650, 100), market(OMEN, CHAOS, 10, 40)]}]
    v = item_values(hours, div_ex=200, min_volume=3, ex_per_chaos=6.5)
    assert v[OMEN]["div"] == pytest.approx(4 * 6.5 / 200)       # 每件 4 C,按现在的汇率写回 Divine


def test_other_markets_are_converted_at_that_hours_rate():
    # 主力市场是 Exalted(每件 100 E)。Divine 市场那 3 件成交在 1 D = 100 E 的那个小时:折成 100 E,和主力市场一致;
    # 要是按现在的锚(200)折,会变成 200 E,把中位价拉高。
    hours = [{"markets": [market(EX, DIV, 1000, 10), market(OMEN, DIV, 3, 3), market(OMEN, EX, 1, 90)]},
             {"markets": [market(EX, DIV, 2000, 10), market(OMEN, EX, 3, 330)]}]
    v = item_values(hours, div_ex=200, min_volume=3)
    assert v[OMEN]["div"] == pytest.approx(100 / 200)


def test_price_is_the_volume_weighted_middle_not_the_mean():
    # 5 件里 4 件每件 1 E、1 件 21 E:均价 5 E,中间那件是 1 E
    hours = [{"markets": [market(EX, DIV, 2000, 10), market(OMEN, EX, 4, 4)]},
             {"markets": [market(EX, DIV, 2000, 10), market(OMEN, EX, 1, 21)]}]
    v = item_values(hours, div_ex=200, min_volume=3)
    assert v[OMEN]["div"] == pytest.approx(1 / 200)


def test_hour_without_a_chaos_rate_does_not_break_a_chaos_priced_item():
    # 第 2 个小时没有 Exalted↔Chaos 的成交,也没有现成的 Chaos 锚:那一小时的成交没法折成 Chaos,不参与
    hours = [{"markets": [market(EX, DIV, 2000, 10), market(EX, CHAOS, 650, 100), market(OMEN, CHAOS, 10, 40)]},
             {"markets": [market(EX, DIV, 2000, 10), market(OMEN, DIV, 1, 1)]}]
    v = item_values(hours, div_ex=200, min_volume=3)
    assert v[OMEN]["div"] == pytest.approx(4 * 6.5 / 200)
    assert v[OMEN]["volume"] == 10


def test_rows_below_one_exalted_get_no_label():
    values = {OMEN: {"div": 0.004, "volume": 50}, GEM: {"div": 0.03, "volume": 50}, DIV: {"div": 1.0, "volume": 0}}
    by = {r["metadata_path"]: r["price"] for r in build_label_rows(values, div_ex=200)}
    assert by == {GEM: "6E", DIV: "200E"}                      # 不到 1 E 的不写(用户 12-16 决定)


def test_min_volume_filters_thin_markets():
    thin = [{"markets": [market(OMEN, DIV, 1, 5)]}]
    assert OMEN not in item_values(thin, div_ex=200, min_volume=3)


def test_build_rows_and_csv(tmp_path):
    rows = build_label_rows(item_values(HOURS, div_ex=200, min_volume=3), div_ex=200)
    by = {r["metadata_path"]: r for r in rows}
    assert by[CHAOS]["price"] == "40E" and by[OMEN]["price"] == "5D" and by[DIV]["price"] == "200E"
    out = tmp_path / "names.csv"
    write_csv(rows, out)
    got = list(csv.DictReader(out.open(encoding="utf-8")))
    assert {"metadata_path", "price", "price_div", "volume"} <= set(got[0])
    assert [g["metadata_path"] for g in got] == sorted(g["metadata_path"] for g in got)


def test_base_label_rows_write_item_level_before_price():
    from poe2radar.labels import base_label_rows
    latest = {"templates": {
        "base-a": {"kind": "base", "gate": "active", "base_type": "Gold Ring", "ilvl_min": 82,
                   "steps": {"base": {"qf_div": 0.2, "n_dedup": 12}}},
        "base-b": {"kind": "base", "gate": "trial", "base_type": "Prismatic Ring", "ilvl_min": 82, "steps": {"base": {"qf_div": 3}}},
    }}
    rows = base_label_rows(latest, div_ex=200)
    assert rows == [{"metadata_path": "", "english_name": "Gold Ring", "price": "白82+40E", "price_div": "0.2", "volume": 12}]


def test_combo_label_rows_mark_the_price_as_ideal():
    from poe2radar.labels import combo_label_rows
    step = {"base": {"qf_div": 0.12, "n_dedup": 9}}
    latest = {"templates": {
        "dagger-a": {"kind": "rare", "gate": "active", "base_type": "Engraved Knife", "tag": "物傷", "steps": step},
        "dagger-trial": {"kind": "rare", "gate": "trial", "base_type": "Obsidian Dagger", "tag": "物傷", "steps": step},
        "ring-any": {"kind": "rare", "gate": "active", "base_type": None, "tag": "三抗", "steps": step},      # 没指定底子,名字放不了
        "dagger-notag": {"kind": "rare", "gate": "active", "base_type": "Skinning Knife", "steps": step},      # 没写短写法
        "dagger-cheap": {"kind": "rare", "gate": "active", "base_type": "Crone Knife", "tag": "物傷",
                         "steps": {"base": {"qf_div": 0.001}}},                                               # 不到 1 E
    }}
    assert combo_label_rows(latest, div_ex=200) == [
        {"metadata_path": "", "english_name": "Engraved Knife", "price": "物傷≈24E", "price_div": "0.12", "volume": 9}]


# 物理伤害%:T1 170–179(物品等级 82)、T5 85–109(33)、T6 65–84(16)、T7 50–64(8)
PHYS = {"stat": "explicit.stat_1509134228", "current": 172.0, "need": "≥75", "need_level": 16,
        "tiers": [{"tier": 1, "level": 82, "min": 170, "max": 179}, {"tier": 5, "level": 33, "min": 85, "max": 109},
                  {"tier": 6, "level": 16, "min": 65, "max": 84}, {"tier": 7, "level": 8, "min": 50, "max": 64}]}


def _gear(fetched_at="2026-12-16T00:00:00Z", mods=None, drop_level=54, **target):
    t = {"slot": "Weapon 2", "priority": 4, "tag": "破甲",
         "bases": [{"base": "Parrying Dagger", "ilvl_min": 16, "drop_level": drop_level, "mods": mods or [PHYS]}]}
    t.update(target)
    return {"build": {"fetched_at": fetched_at}, "targets": [t]}


def _star(latest, rows=(), now="2026-12-16T02:00:00Z"):
    from datetime import datetime, timezone
    from poe2radar.labels import star_gear_rows
    t = datetime.strptime(now, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return {r.get("english_name") or r["metadata_path"]: r["price"] for r in star_gear_rows(list(rows), latest, now=t)}


def test_star_is_just_a_star():
    # 用户 12-18:有 ★ 就够了,不再写选它的原因(tag)和物品等级;单件够不够由过滤器按词缀档位判断
    assert _star(_gear()) == {"Parrying Dagger": "★"}


def test_star_takes_the_most_demanding_core_mod():
    flat = {"stat": "explicit.stat_1940865751", "current": 14.0, "need": "T7", "need_level": 16,
            "tiers": [{"tier": 4, "level": 54, "min": 13, "max": 20}, {"tier": 7, "level": 16, "min": 6, "max": 9}]}
    worn_low = dict(PHYS, current=72.0)                                 # T6,物品等级 16
    assert _star(_gear(mods=[worn_low, flat], drop_level=20)) == {"Parrying Dagger": "★"}
    missing = dict(flat, current=None)                                  # 身上没有这条:按门槛要求的(16),不高于掉落等级
    assert _star(_gear(mods=[worn_low, missing], drop_level=20)) == {"Parrying Dagger": "★"}


def test_star_drops_the_level_when_every_drop_of_the_base_reaches_it():
    worn_low = dict(PHYS, current=72.0)                                 # T6 只要物品等级 16,这个底子 54 级才掉
    assert _star(_gear(mods=[worn_low])) == {"Parrying Dagger": "★"}


def test_no_star_without_a_fresh_character_snapshot():
    """用户 12-16:要和身上现在的词缀档位比;比不了就不标,不退回去用门槛表里的数。"""
    white = [{"metadata_path": "", "english_name": "Parrying Dagger", "price": "白82+13C", "price_div": "0.4", "volume": 19}]
    assert _star(_gear(), now="2026-12-18T02:00:00Z") == {}
    assert _star(_gear(fetched_at=None)) == {}
    assert _star(_gear(fetched_at=None), white) == {"Parrying Dagger": "白82+13C"}


def test_star_without_tag_or_level():
    assert _star(_gear(tag=None)) == {"Parrying Dagger": "★"}
    flask = {"build": {"fetched_at": "2026-12-16T00:00:00Z"},
             "targets": [{"priority": 1, "bases": [{"base": "Giant Life Flask", "ilvl_min": 1, "mods": []}]}]}
    assert _star(flask) == {"Giant Life Flask": "★"}


def test_star_uses_the_latest_stage_and_the_weaker_hand():
    worse = dict(PHYS, current=90.0)                                    # 另一只手是 T5:物品等级 33 就够得上
    g = _gear(drop_level=20)
    b = lambda mods, lvl: [{"base": "Parrying Dagger", "ilvl_min": lvl, "drop_level": 20, "mods": mods}]
    g["targets"] += [{"slot": "Weapon 1", "priority": 4, "tag": "破甲", "bases": b([worse], 16)},
                     {"slot": "Weapon 1", "priority": 2, "tag": "旧", "bases": b([PHYS], 8)}]
    assert _star(g) == {"Parrying Dagger": "★"}


def test_one_base_gets_one_row_with_star_first():
    rows = [{"metadata_path": "", "english_name": "Parrying Dagger", "price": "白82+13C", "price_div": "0.4", "volume": 19},
            {"metadata_path": "", "english_name": "Parrying Dagger", "price": "物傷≈24E", "price_div": "0.12", "volume": 9},
            {"metadata_path": "Metadata/X", "price": "170E", "price_div": "1", "volume": 9}]
    assert _star(_gear(), rows) == {"Parrying Dagger": "★白82+13C|物傷≈24E", "Metadata/X": "170E"}   # 用户 12-18:★ 紧贴后面的价
    from poe2radar.labels import star_gear_rows
    assert star_gear_rows(rows[2:], None) == rows[2:]


def test_fmt_price_uses_chaos_when_rate_known():
    assert fmt_price(0.2, 200, ex_per_chaos=10) == "4C"      # C = 0.05 D,比 E 值钱
    assert fmt_price(0.2, 200) == "40E"                       # 没有 C 汇率照旧


def test_chaos_orb_own_label_stays_in_exalted():
    from poe2radar.anchor import CH
    assert CH == CHAOS
    unit_div = {"divine": 1.0, "exalted": 1 / 200, "chaos": 1 / 20}
    rows = build_label_rows(item_values(HOURS, div_ex=200, min_volume=3), 200, unit_div)
    by = {r["metadata_path"]: r for r in rows}
    assert by[CHAOS]["price"].endswith("E")


def test_main_auto_league_uses_leagues_json_not_mtime(tmp_path, monkeypatch):
    import os
    from poe2radar import labels
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data/ref").mkdir(parents=True)
    (tmp_path / "data/ref/leagues.json").write_text(
        json.dumps({"result": [{"id": "Conquerors of Wraeclast", "realm": "poe2"}]}), encoding="utf-8")
    (tmp_path / "data/prices/conquerorsofwraeclast").mkdir(parents=True)
    (tmp_path / "data/prices/conquerorsofwraeclast/latest.json").write_text(json.dumps({"rates": {"exalted": 30}}))
    for lg, t in (("conquerorsofwraeclast", 1000), ("earlyaccess", 2000)):
        p = tmp_path / "data/cx" / lg / "2026-12-12" / "01.json.gz"
        p.parent.mkdir(parents=True)
        doc = {"league": lg, "markets": [market(EX, DIV, 3000, 100), market(OMEN, DIV, 5, 10)]}
        p.write_bytes(gzip.compress(json.dumps(doc).encode(), mtime=0))
        os.utime(p, (t, t))
    assert labels.main(["--out", "out"]) == 0
    assert (tmp_path / "out/conquerorsofwraeclast/names.csv").exists()
    assert not (tmp_path / "out/earlyaccess").exists()


def test_blue_single_mod_templates_go_onto_every_base_of_the_category():
    # BM-C1(12-18):蓝装单条高档词缀的价不随底子变,名字写到这个品类的每个底子上;稀有装整类组合仍不进名字
    from poe2radar.labels import category_bases, combo_label_rows
    step = {"base": {"qf_div": 5.0, "n_dedup": 40}}
    latest = {"templates": {
        "dagger-blue-phys": {"kind": "rare", "gate": "active", "rarity": "magic", "category": "weapon.dagger",
                             "base_type": None, "tag": "物%", "steps": step},
        "ring-any": {"kind": "rare", "gate": "active", "rarity": "rare", "category": "accessory.ring",
                     "base_type": None, "tag": "三抗", "steps": step},
        "amulet-blue-trial": {"kind": "rare", "gate": "trial", "rarity": "magic", "category": "accessory.amulet",
                              "base_type": None, "tag": "近戰+3", "steps": step},
    }}
    cats = category_bases({"bases": {"砥鋒匕首": ["Honed Dagger", "weapon.dagger"], "新月匕首": ["Crescent Dagger", "weapon.dagger"],
                                      "紅玉戒指": ["Ruby Ring", "accessory.ring"], "琥珀護身符": ["Amber Amulet", "accessory.amulet"]}})
    rows = combo_label_rows(latest, div_ex=200, category_bases=cats)
    assert sorted((r["english_name"], r["price"]) for r in rows) == [("Crescent Dagger", "物%≈5D"), ("Honed Dagger", "物%≈5D")]
    assert combo_label_rows(latest, div_ex=200) == []                    # 没给品类→底子表就不展开
