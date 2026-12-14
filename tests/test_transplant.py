import pytest

from poe2radar import transplant as tp

HITS = ("PhysicalMaximumHitTaken", "FireMaximumHitTaken", "ColdMaximumHitTaken", "LightningMaximumHitTaken",
        "ChaosMaximumHitTaken")
BASE = dict({k: 2000.0 for k in HITS}, PhysicalMaximumHitTaken=1000.0, CombinedDPS=100.0, TotalEHP=5000.0,
            FireResist=75, ColdResist=73, LightningResist=75, ChaosResist=10)


def M(**after):
    """以 BASE 为换前,after 覆盖换后,返回完整指标。"""
    m = {}
    for k, b in BASE.items():
        a = after.get(k, b)
        m[k] = {"before": b, "after": a, "delta": a - b, "deltaPct": round((a - b) / b * 100, 2) if b else 0.0}
    return m


def test_precheck():
    tp.precheck_league("Conquerors of Wraeclast", "Conquerors of Wraeclast")
    with pytest.raises(tp.PrecheckError, match="刷新 build"):
        tp.precheck_league("Standard", "Conquerors of Wraeclast")
    tp.precheck_engine("1.0.0", "1.0.0")
    tp.precheck_engine("1.0.0.3", "1.0.0")
    with pytest.raises(tp.PrecheckError, match="0.5.5"):
        tp.precheck_engine("0.5.5", "1.0.0")
    with pytest.raises(tp.PrecheckError, match="没有报告游戏版本"):
        tp.precheck_engine(None, "1.0.0")
    for cur in ("Standard", "", None):
        with pytest.raises(tp.PrecheckError, match="找不到当前赛季联赛"):
            tp.precheck_league("Standard", cur)
    assert tp.engine_patch({"versionStamp": {"gamePatch": "1.0.0"}, "gamePatch": "x"}) == "1.0.0"
    assert tp.engine_patch({"gamePatch": "0.5.5"}) == "0.5.5"


def test_full_metrics_fills_unchanged_from_baseline():
    m = tp.full_metrics({"CombinedDPS": {"before": 100.0, "after": 120.0, "delta": 20.0, "deltaPct": 20.0}},
                        {"CombinedDPS": 100.0, "TotalEHP": 5000.0})
    assert m["TotalEHP"] == {"before": 5000.0, "after": 5000.0, "delta": 0, "deltaPct": 0.0}
    assert m["CombinedDPS"]["after"] == 120.0


def test_cost_flags_boundaries():
    assert tp.cost_flags(M()) == []
    assert tp.cost_flags(M(PhysicalMaximumHitTaken=950.0)) == []                 # 恰好 5% 不算
    assert any("最弱一击" in f for f in tp.cost_flags(M(PhysicalMaximumHitTaken=949.0)))
    assert tp.cost_flags(M(FireMaximumHitTaken=1800.0)) == []                    # 恰好 10% 不算(且不是最弱)
    assert any("火最大一击" in f for f in tp.cost_flags(M(FireMaximumHitTaken=1799.0)))
    assert tp.cost_flags(M(TotalEHP=4750.0)) == []
    assert any("有效血量" in f for f in tp.cost_flags(M(TotalEHP=4749.0)))
    assert any("火抗掉出上限" in f for f in tp.cost_flags(M(FireResist=74)))
    assert tp.cost_flags(M(ColdResist=70)) == []                                 # 本来没满,不算掉出上限
    assert any("混沌抗变负" in f for f in tp.cost_flags(M(ChaosResist=-5)))


def test_classify_and_rank():
    up = {"metrics": M(CombinedDPS=130.0), "flags": []}
    up_cost = {"metrics": M(CombinedDPS=150.0, TotalEHP=4000.0), "flags": ["有效血量"]}
    up_small = {"metrics": M(CombinedDPS=105.0), "flags": []}
    shore = {"metrics": M(PhysicalMaximumHitTaken=1300.0), "flags": []}
    fill = {"metrics": M(ColdResist=75), "flags": []}
    none = {"metrics": M(CombinedDPS=90.0), "flags": []}
    assert tp.classify(fill["metrics"]) == "补短板" and tp.classify(none["metrics"]) == "无提升"
    r = tp.rank([up_small, up_cost, none, fill, up, shore])
    assert r["提升输出"] == [up, up_small, up_cost]                              # 没代价在前,段内按 DPS 提升
    assert r["补短板"] == [shore, fill]                                          # 按最弱一击提升
    assert r["无提升"] == [none]


def test_requirement_gap():
    bases = {"Wyrmscale Coat": {"req": {"level": 60, "strength": 100, "dexterity": 50, "intelligence": 0}}}
    text = "Rarity: RARE\nX\nWyrmscale Coat\nLevelReq: 65\nImplicits: 0\n+1 to Strength"
    assert tp.requirement_gap(text, bases, 90, {"Str": 120, "Dex": 60, "Int": 10}) is None
    gap = tp.requirement_gap(text, bases, 64, {"Str": 30, "Dex": 60, "Int": 10})
    assert "等级需 65(你 64)" in gap and "力量需 100(你现在 30)" in gap and "敏捷" not in gap
    assert tp.requirement_gap("Rarity: RARE\nX\nUnknown Base", bases, 90, {}) is None


def test_outdated():
    assert tp.outdated("0.5.5", "1.0.0") and not tp.outdated("1.0.0", "1.0.0") and not tp.outdated("1.0.0.2", "1.0.0")


def test_render_md_sections():
    e = {"label": "装备 Helmet", "kind": "equip", "sim_id": "2026-12-14-002", "metrics": M(CombinedDPS=130.0),
         "flags": [], "requirements": "等级需 70(你 65)", "warnings": ["[RED-TEXT-GATE] 1 line"]}
    rep = {"ref": "2026-12-14-001", "date": "2026-12-14", "ref_title": "T", "ref_author": "A", "ref_game_version": "0.5.5",
           "game_version": "1.0.0", "guide_outdated": True, "compare_sim": "2026-12-14-001",
           "baseline": {"CombinedDPS": 100.0, "TotalEHP": 5000.0, "worst_hit": 1000.0},
           "sections": {"提升输出": [e], "补短板": [], "无提升": []},
           "failed": [{"label": "装备 Boots", "error": "boom"}], "skipped": ["主技能不同"],
           "tree": {"removed": 3, "added": 5}}
    md = tp.render_md(rep)
    assert "攻略版本落后" in md and "## 提升输出" in md and "| 装备 Helmet | +30.0% |" in md
    assert "需求不满足:等级需 70(你 65)" in md and "红字警告" in md
    assert "## 补短板" in md and "(无)" in md and "装备 Boots:boom" in md and "主技能不同" in md
    assert "天赋树差异" in md and "3" in md and "5" in md
