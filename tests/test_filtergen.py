import pytest

from poe2radar.filtergen import Known, build_filter, infer_category, render_rule, style_lines, validate

KNOWN = Known(base_types={"Gemini Bow", "Recurve Bow"}, classes={"Bows", "Boots", "Rings"})


def rule(**over):
    r = {
        "id": "t2-rare-boots",
        "tier": "T2",
        "confidence": "medium",
        "action": "highlight",
        "match": {"class": ["Boots"], "rarity": ["Rare"]},
    }
    r.update(over)
    return r


def test_valid_rule_passes():
    assert validate([rule()], KNOWN) == []


def test_render_highlight_block_has_trace_comment_and_conditions():
    text = render_rule(rule(match={"class": ["Bows"], "base_type": ["Gemini Bow"],
                                   "rarity": ["Rare"], "item_level_min": 79}))
    lines = text.splitlines()
    assert lines[0] == "Show # poe2radar:t2-rare-boots tier=T2 cat=rare conf=medium"
    assert '\tClass == "Bows"' in lines
    assert '\tBaseType == "Gemini Bow"' in lines
    assert "\tRarity Rare" in lines
    assert "\tItemLevel >= 79" in lines
    assert any(l.startswith("\tMinimapIcon") for l in lines)


def test_explicit_mod_condition():
    text = render_rule(rule(match={"class": ["Boots"], "explicit_mod_any": ["Hellion's"]}))
    assert '\tHasExplicitMod >=1 "Hellion\'s"' in text.splitlines()


@pytest.mark.parametrize("conf,approved", [("low", True), ("medium", True), ("high", False)])
def test_hide_requires_high_confidence_and_approval(conf, approved):
    errs = validate([rule(action="hide", confidence=conf, approved=approved)], KNOWN)
    assert any("G4" in e for e in errs)


def test_hide_allowed_when_high_and_approved():
    r = rule(action="hide", confidence="high", approved=True)
    assert validate([r], KNOWN) == []
    assert render_rule(r).startswith("Hide # poe2radar:")


def test_unknown_base_type_rejected():
    errs = validate([rule(match={"base_type": ["Expert Hunting Bow"]})], KNOWN)
    assert any("Expert Hunting Bow" in e for e in errs)


def test_unknown_class_rejected():
    errs = validate([rule(match={"class": ["Boot"]})], KNOWN)
    assert any("Boot" in e for e in errs)


def test_unknown_match_key_rejected():
    errs = validate([rule(match={"colour": ["red"]})], KNOWN)
    assert any("colour" in e for e in errs)


def test_empty_match_rejected():
    assert validate([rule(match={})], KNOWN)


def test_duplicate_id_rejected():
    errs = validate([rule(), rule()], KNOWN)
    assert any("重复" in e for e in errs)


@pytest.mark.parametrize("bad", ['Gemini" Bow', "Gemini\nBow"])
def test_quote_or_newline_injection_rejected(bad):
    errs = validate([rule(match={"explicit_mod_any": [bad]})], KNOWN)
    assert errs


@pytest.mark.parametrize("field,value", [("tier", "T9"), ("confidence", "sure"), ("action", "delete")])
def test_bad_enums_rejected(field, value):
    assert validate([rule(**{field: value})], KNOWN)


def test_build_prepends_rules_to_base_and_is_deterministic():
    base = "Show\n\tBaseType == \"Gold\"\n"
    out1 = build_filter([rule()], base, strategy_version="abc")
    out2 = build_filter([rule()], base, strategy_version="abc")
    assert out1 == out2
    assert out1.index("poe2radar:t2-rare-boots") < out1.index('BaseType == "Gold"')
    assert out1.rstrip().endswith('BaseType == "Gold"')


def test_category_inferred_and_styles_differ_by_category():
    assert infer_category(rule(match={"rarity": ["Unique"]})) == "unique"
    assert infer_category(rule()) == "rare"
    assert infer_category(rule(category="currency")) == "currency"
    uniq = render_rule(rule(tier="T1", match={"rarity": ["Unique"], "base_type": ["Gemini Bow"]}))
    assert "\tPlayEffect Orange" in uniq and "\tMinimapIcon 0 Orange Star" in uniq
    rare = render_rule(rule(tier="T1"))
    assert "\tPlayEffect White" in rare and "\tMinimapIcon 0 White Diamond" in rare


def test_tier_strength_ladder():
    s, a, b, c = (style_lines("currency", t) for t in ("S", "A", "B", "C"))
    assert "SetFontSize 45" in s and any(x.startswith("PlayAlertSound") for x in s)
    assert any(x.startswith("PlayEffect") and x.endswith("Temp") for x in a)
    assert not any(x.startswith("PlayEffect") for x in b) and any(x.startswith("MinimapIcon 2") for x in b)
    assert not any(x.startswith("MinimapIcon") for x in c) and "SetFontSize 34" in c
    assert style_lines("rare", "T2") == style_lines("rare", "A")


def test_unknown_category_rejected():
    assert any("category" in e for e in validate([rule(category="weapon")], KNOWN))


# 生命:T1 200–214(物品等级 80)、T2 190–199(75)、T3 150–189(60)
_LIFE = {"stat": "explicit.stat_3299347043", "need": "T3", "need_level": 60, "current": 195.0,
         "tiers": [{"tier": 1, "level": 80, "min": 200, "max": 214}, {"tier": 2, "level": 75, "min": 190, "max": 199},
                   {"tier": 3, "level": 60, "min": 150, "max": 189}]}


def _gear_latest(fetched_at="2026-12-16T00:00:00Z"):
    b = lambda name, mods: {"base": name, "ilvl_min": 60, "drop_level": 1, "mods": mods}
    return {"build": {"fetched_at": fetched_at},
            "targets": [{"slot": "Body Armour", "priority": 1, "bases": [b("Rusted Cuirass", [_LIFE])]},
                        {"slot": "Ring 1", "priority": 1, "bases": [b("Gold Ring", [dict(_LIFE, current=None)])]},
                        {"slot": "Flask 1", "priority": 1, "bases": [b("Giant Life Flask", [])]}],
            "filter": [{"base": "Rusted Cuirass", "ilvl_min": 60}, {"base": "Gold Ring", "ilvl_min": 60}]}   # 药剂 in_filter: false


def _now(s="2026-12-16T02:00:00Z"):
    from datetime import datetime, timezone
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def test_gear_rules_and_order():
    from poe2radar.filtergen import CATEGORIES, build_filter, gear_rules, render_rule
    rules = gear_rules(_gear_latest(), now=_now())
    assert [r["id"] for r in rules] == ["gear-gold-ring", "gear-rusted-cuirass"]      # 药剂不进过滤器
    r = next(x for x in rules if x["id"] == "gear-rusted-cuirass")
    assert r["category"] == "gear" and r["action"] == "highlight" and r["tier"] == "S"
    assert "gear" in CATEGORIES and CATEGORIES["gear"]["rgb"] not in [c["rgb"] for k, c in CATEGORIES.items() if k != "gear"]
    text = render_rule(r)
    assert text.startswith("Show # poe2radar:gear-rusted-cuirass") and "Continue" not in text
    other = {"id": "x", "tier": "T2", "confidence": "high", "action": "highlight", "match": {"base_type": ["Gemini Bow"]},
             "note": "n"}
    out = build_filter(rules + [other], "BASE\n", strategy_version="v")
    assert out.index("gear-rusted-cuirass") < out.index("poe2radar:x ") and out.endswith("BASE\n")
    assert gear_rules({}) == [] and gear_rules({"filter": []}) == []


def test_gear_highlight_needs_the_item_level_that_matches_what_is_worn():
    """和名字上的 ★ 同一套判断:这一件的物品等级出不了身上现在的词缀档位,就不亮(用户 12-16)。"""
    from poe2radar.filtergen import gear_rules, render_rule
    by = {r["id"]: r for r in gear_rules(_gear_latest(), now=_now())}
    # 身上生命是 T2(195),T2 要物品等级 75;门槛表只要 T3(60)
    assert by["gear-rusted-cuirass"]["match"] == {"base_type": ["Rusted Cuirass"], "item_level_min": 75,
                                                  "rarity": ["Normal", "Magic", "Rare"]}
    assert "ItemLevel >= 75" in render_rule(by["gear-rusted-cuirass"])
    assert by["gear-gold-ring"]["match"]["item_level_min"] == 60           # 身上没有这条:按门槛要求的


def test_no_gear_highlight_without_a_fresh_character_snapshot():
    from poe2radar.filtergen import gear_rules
    assert gear_rules(_gear_latest(), now=_now("2026-12-18T02:00:00Z")) == []
    assert gear_rules(_gear_latest(fetched_at=None), now=_now()) == []


def test_gear_alert_sound_distinct():
    assert "PlayAlertSound 12 300" in style_lines("gear", "S")
    assert "PlayAlertSound 6 300" not in style_lines("gear", "S")
    assert "PlayAlertSound 6 300" in style_lines("currency", "S")


def test_multi_tier_outputs(tmp_path, monkeypatch):
    import json
    from poe2radar import filtergen
    monkeypatch.chdir(tmp_path)
    (tmp_path / "strategy").mkdir()
    (tmp_path / "strategy/rules.yaml").write_text(
        "rules:\n  - id: bow\n    tier: T2\n    confidence: high\n    action: highlight\n"
        "    match: {base_type: [Gemini Bow]}\n    note: n\n", encoding="utf-8")
    (tmp_path / "items.json").write_text(json.dumps({"result": [{"id": "weapon", "entries": [{"type": "Gemini Bow"}]}]}),
                                         encoding="utf-8")
    tiers = tmp_path / "tiers"
    tiers.mkdir()
    (tiers / "1-regular.filter").write_text('Show\n\tClass == "Bows"\n# REGULAR\n', encoding="utf-8")
    (tiers / "2-semi-strict.filter").write_text('Show\n\tClass == "Bows"\n# SEMI\n', encoding="utf-8")
    base = tmp_path / "base.filter"
    base.write_text((tiers / "2-semi-strict.filter").read_text(encoding="utf-8"), encoding="utf-8")
    args = ["--strategy", "strategy/rules.yaml", "--base", str(base), "--items", "items.json",
            "--out", "out/poe2radar.filter", "--prices", "none", "--gear", "none", "--tiers-dir", str(tiers)]
    assert filtergen.main(args) == 0
    main = (tmp_path / "out/poe2radar.filter").read_text(encoding="utf-8")
    t1 = (tmp_path / "out/poe2radar-1-regular.filter").read_text(encoding="utf-8")
    t2 = (tmp_path / "out/poe2radar-2-semi-strict.filter").read_text(encoding="utf-8")
    assert t2 == main
    assert t1.endswith("# REGULAR\n") and t2.endswith("# SEMI\n")
    assert t1.split('Show\n\tClass == "Bows"')[0] == t2.split('Show\n\tClass == "Bows"')[0]   # 规则块与头部相同
    assert filtergen.main(args) == 0
    assert (tmp_path / "out/poe2radar-1-regular.filter").read_text(encoding="utf-8") == t1
    assert filtergen.main(args[:-2] + ["--tiers-dir", "none"]) == 0


def test_weapon_gear_rules_match_real_mod_tiers_not_just_item_level():
    """用户 12-18:武器目标底子按实际词缀档位亮最高档;没鉴定的稀有装看物品等级 + 阶段 ≥4;其余交给 NeverSink。"""
    from poe2radar.filtergen import gear_rules, render_rule, validate
    from test_stars import _t, _weapons
    latest = dict(_weapons(), filter=[{"base": "Phantom Kris"}, {"base": "Spectral Kris"}])
    by = {r["id"]: r for r in gear_rules(latest, now=_t())}
    mods, unid = by["gear-weapon-mods"], by["gear-weapon-unid"]
    assert mods["match"] == {"class": ["Daggers"], "rarity": ["Magic", "Rare"], "identified": True,
                             "explicit_mod_any": ["Merciless", "Tyrannical", "Cruel", "Bloodthirsty", "Vicious",
                                                  "Flaring", "Tempered", "Razor-sharp", "Annealed", "Gleaming"]}
    assert unid["match"] == {"class": ["Daggers"], "rarity": ["Rare"], "identified": False,
                             "item_level_min": 33, "unid_tier_min": 4}
    text = render_rule(unid)
    assert "\tIdentified False" in text and "\tUnidentifiedItemTier >= 4" in text and "\tItemLevel >= 33" in text
    assert 'HasExplicitMod >=1 "Merciless"' in render_rule(mods)
    assert "gear-phantom-kris" not in by and "gear-spectral-kris" not in by       # 武器不再按物品等级亮
    assert validate(list(by.values()), KNOWN._replace(classes=KNOWN.classes | {"Daggers"})) == []
    # 旧的门槛数据没有类别:退回按这几个底子匹配
    old = dict(latest, targets=[dict(t, bases=[{k: v for k, v in b.items() if k != "class"} for b in t["bases"]])
                                for t in latest["targets"]])
    assert {r["id"]: r for r in gear_rules(old, now=_t())}["gear-weapon-mods"]["match"]["base_type"] == \
        ["Phantom Kris", "Spectral Kris"]
    assert any("unid_tier_min" in e for e in validate([dict(unid, match=dict(unid["match"], unid_tier_min=9))], KNOWN))
