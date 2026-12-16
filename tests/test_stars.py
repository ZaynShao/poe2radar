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
