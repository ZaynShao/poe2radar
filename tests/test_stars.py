from datetime import datetime, timezone

from poe2radar.stars import match_level, star_bases

# tiers 从 T1 排起(appraise.tier_index 要的格式),level 是出得了这一档要的物品等级
LIFE_TIERS = [
    {"level": 60, "min": 140, "max": 159, "tier": 1},
    {"level": 33, "min": 60, "max": 79, "tier": 5},
    {"level": 16, "min": 30, "max": 39, "tier": 7},
]
MELEE_TIERS = [
    {"level": 75, "min": 3, "max": 3, "tier": 1},
    {"level": 5, "min": 1, "max": 1, "tier": 3},
]


def life_mod(current, need_level=33):
    return {"stat": "life", "current": current, "need": "≥60", "need_level": need_level, "tiers": LIFE_TIERS}


def test_worn_low_tier_not_bumped_by_aggregate_ilvl_min():
    # 身上现在是生命 T7(level 16),目标门槛聚合写 ilvl_min 33;
    # 修好后按身上真实档位 16,不被 33 顶上去
    base = {"base": "X", "ilvl_min": 33, "mods": [life_mod(current=35.0)]}
    assert match_level(base) == 16


def test_worn_high_tier_uses_its_own_level():
    base = {"base": "X", "ilvl_min": 33, "mods": [life_mod(current=150.0)]}
    assert match_level(base) == 60


def test_unrecognized_worn_falls_back_to_need_level():
    # 身上没有这条(current=None)→ 用目标门槛等级,而不是 ilvl_min
    base = {"base": "X", "ilvl_min": 99, "mods": [life_mod(current=None, need_level=24)]}
    assert match_level(base) == 24


def test_max_across_independent_mods():
    base = {"base": "X", "ilvl_min": 1, "mods": [life_mod(current=35.0), life_mod(current=150.0)]}
    assert match_level(base) == 60


def test_no_mods_falls_back_to_base_ilvl():
    assert match_level({"base": "X", "ilvl_min": 33, "mods": []}) == 33
    assert match_level({"base": "X", "ilvl_min": 33}) == 33


def test_any_of_min_among_recognized_worn_branches():
    # 两个分支都认得出:近战等级 T1(level 75)和生命 T7(level 16)→ 取最低 16
    m = {"any_of": [
        {"stat": "melee", "current": 3.0, "need_level": 5, "tiers": MELEE_TIERS},
        life_mod(current=35.0),
    ], "need_level": 5, "tiers": []}
    assert match_level({"base": "X", "ilvl_min": 5, "mods": [m]}) == 16


def test_any_of_absent_alt_does_not_trump_known_worn():
    # 一个分支身上没有(近战等级 current=None),另一个认得出(生命 T1 level 60)
    # → 只按认得出的那条,不让缺的分支(need_level 5)压过
    m = {"any_of": [
        {"stat": "melee", "current": None, "need_level": 5, "tiers": MELEE_TIERS},
        life_mod(current=150.0),
    ], "need_level": 5, "tiers": []}
    assert match_level({"base": "X", "ilvl_min": 5, "mods": [m]}) == 60


def test_any_of_none_recognized_uses_group_need_level():
    m = {"any_of": [
        {"stat": "melee", "current": None, "need_level": 5, "tiers": MELEE_TIERS},
        life_mod(current=None),
    ], "need_level": 5, "tiers": []}
    assert match_level({"base": "X", "ilvl_min": 99, "mods": [m]}) == 5


# ---- star_bases 共享行为:快照不新不标;新时按 match_level 写 lvl ----

FETCHED = "2026-12-16T00:00:00Z"
NOW_FRESH = datetime(2026, 12, 16, 1, 0, 0, tzinfo=timezone.utc)
NOW_STALE = datetime(2026, 12, 18, 0, 0, 0, tzinfo=timezone.utc)


def gear_latest():
    return {
        "build": {"fetched_at": FETCHED},
        "targets": [{
            "priority": 4, "tag": "近战", "slot": "Amulet",
            "bases": [{"base": "Jade Amulet", "ilvl_min": 33, "drop_level": 1,
                       "mods": [life_mod(current=35.0)]}],
        }],
    }


def test_star_bases_stale_snapshot_returns_empty():
    assert star_bases(gear_latest(), now=NOW_STALE) == {}
    assert star_bases(None, now=NOW_FRESH) == {}


def test_star_bases_fresh_uses_match_level():
    out = star_bases(gear_latest(), now=NOW_FRESH)
    assert out["Jade Amulet"]["lvl"] == 16
    assert out["Jade Amulet"]["drop"] == 1
    assert out["Jade Amulet"]["tag"] == "近战"


# ---- 武器“我的装备”高亮的门槛(用户 12-18):身上武器的 物伤% / 附加物理 两条里最差那档,同档和更高档都算 ----
_PCT = [{"tier": i, "level": lv, "min": mn, "max": mx, "name": nm} for i, lv, mn, mx, nm in
        [(1, 82, 170, 179, "Merciless"), (2, 75, 155, 169, "Tyrannical"), (3, 60, 135, 154, "Cruel"),
         (4, 46, 110, 134, "Bloodthirsty"), (5, 33, 85, 109, "Vicious"), (6, 16, 65, 84, "Wicked")]]
_FLAT = [{"tier": i, "level": lv, "min": mn, "max": mx, "name": nm} for i, lv, mn, mx, nm in
         [(1, 75, 26, 39, "Flaring"), (2, 65, 21, 31, "Tempered"), (3, 60, 16, 24, "Razor-sharp"),
          (4, 54, 13, 20, "Annealed"), (5, 46, 10, 15, "Gleaming"), (6, 33, 8, 12, "Honed")]]


def _weapons(fetched_at="2026-12-18T01:00:00Z", current=None):
    mods = [{"stat": "explicit.stat_1509134228", "tiers": _PCT}, {"stat": "explicit.stat_1940865751", "tiers": _FLAT}]
    return {"build": {"fetched_at": fetched_at},
            "targets": [{"slot": "Weapon 2 Swap", "priority": 4,
                         "bases": [{"base": b, "class": "Dagger", "mods": mods} for b in ("Phantom Kris", "Spectral Kris")]}],
            "current": current if current is not None else {
                "Weapon 1 Swap": {"base": "Cinquedea", "class": "Dagger", "rarity": "RARE",
                                  "explicits": ["107% increased Physical Damage", "{crafted}Adds 24 to 42 Physical Damage"]},
                "Weapon 2": {"base": "Glass Shank", "class": "Dagger", "rarity": "UNIQUE", "explicits": ["No Physical Damage"]},
                "Weapon 2 Swap": {"base": "Parrying Dagger", "class": "Dagger", "rarity": "RARE",
                                  "explicits": ["Adds 15 to 24 Physical Damage", "+2 to Level of all Melee Skills"]}}}


def _t(s="2026-12-18T02:00:00Z"):
    from datetime import datetime, timezone
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def test_weapon_floor_is_the_worst_tier_of_the_two_core_mods_on_worn_weapons():
    from poe2radar.stars import weapon_floor
    f = weapon_floor(_weapons(), now=_t())
    # 物伤% 107 = T5(Cinquedea);附加物理 15 至 24 = T4(Parrying);工艺台做的那条不算;两条里最差是 T5
    assert f["tier"] == 5 and f["worn"] == {"explicit.stat_1509134228": 5, "explicit.stat_1940865751": 4}
    assert f["bases"] == ["Phantom Kris", "Spectral Kris"]
    assert f["classes"] == ["Daggers"]          # 用户 12-18:不带 ★ 的匕首也一样亮,按整个武器类别
    assert f["names"] == ["Merciless", "Tyrannical", "Cruel", "Bloodthirsty", "Vicious",
                          "Flaring", "Tempered", "Razor-sharp", "Annealed", "Gleaming"]
    assert f["level"] == 33                     # T5 物伤% 物品等级 33 就能出(附加物理 T5 要 46),取低的


def test_weapon_floor_only_counts_worn_weapons_of_the_highlighted_class():
    # 12-20:副武器组换成一把魔法单手剑(物伤% 70 = T6),不该把匕首门槛拉到 T6;只算身上的匕首
    from poe2radar.stars import weapon_floor
    cur = {"Weapon 1": {"base": "Parrying Dagger", "class": "Dagger", "rarity": "RARE",
                        "explicits": ["Adds 15 to 24 Physical Damage"]},
           "Weapon 1 Swap": {"base": "Falchion", "class": "One Hand Sword", "rarity": "MAGIC",
                             "explicits": ["70% increased Physical Damage"]},
           "Weapon 2": {"base": "Glass Shank", "class": "Dagger", "rarity": "UNIQUE", "explicits": []}}
    f = weapon_floor(_weapons(current=cur), now=_t())
    assert f["worn"] == {"explicit.stat_1940865751": 4} and f["tier"] == 4
    assert f["level"] == 46                     # T4 物伤% 46 / 附加物理 54,取低的
    # 认不出类别的(旧快照没写 class)也不算
    cur["Weapon 1"].pop("class")
    assert weapon_floor(_weapons(current=cur), now=_t())["tier"] == 2


def test_weapon_floor_falls_back_to_t2_when_nothing_to_compare():
    from poe2radar.stars import weapon_floor
    stale = weapon_floor(_weapons(fetched_at="2026-12-10T00:00:00Z"), now=_t())
    assert stale["tier"] == 2 and stale["worn"] == {} and stale["level"] == 65
    assert stale["names"] == ["Merciless", "Tyrannical", "Flaring", "Tempered"]
    bare = weapon_floor(_weapons(current={}), now=_t())
    assert bare["tier"] == 2
    assert weapon_floor({"targets": [{"slot": "Helmet", "bases": [{"base": "X", "mods": []}]}]}, now=_t()) is None
