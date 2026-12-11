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


def test_gear_rules_and_order():
    from poe2radar.filtergen import CATEGORIES, build_filter, gear_rules, render_rule
    latest = {"filter": [{"base": "Rusted Cuirass", "ilvl_min": 80}, {"base": "Gold Ring", "ilvl_min": 75}]}
    rules = gear_rules(latest)
    assert [r["id"] for r in rules] == ["gear-gold-ring", "gear-rusted-cuirass"]
    r = next(x for x in rules if x["id"] == "gear-rusted-cuirass")
    assert r["category"] == "gear" and r["action"] == "highlight" and r["tier"] == "S"
    assert r["match"] == {"base_type": ["Rusted Cuirass"], "item_level_min": 80, "rarity": ["Normal", "Magic", "Rare"]}
    assert "gear" in CATEGORIES and CATEGORIES["gear"]["rgb"] not in [c["rgb"] for k, c in CATEGORIES.items() if k != "gear"]
    text = render_rule(r)
    assert text.startswith("Show # poe2radar:gear-rusted-cuirass") and "Continue" not in text
    assert "ItemLevel >= 80" in text
    other = {"id": "x", "tier": "T2", "confidence": "high", "action": "highlight", "match": {"base_type": ["Gemini Bow"]},
             "note": "n"}
    out = build_filter(rules + [other], "BASE\n", strategy_version="v")
    assert out.index("gear-rusted-cuirass") < out.index("poe2radar:x ") and out.endswith("BASE\n")
    assert gear_rules({}) == [] and gear_rules({"filter": []}) == []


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
