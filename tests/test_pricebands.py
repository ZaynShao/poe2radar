from poe2radar.pricebands import TIER_MIN_DIV, build_price_rules, tier_for

BASES = {"Divine Orb", "Chaos Orb", "Exalted Orb", "Omen of Light", "Greater Rune of Leadership",
         "Gold Ring", "Ultimate Life Flask", "Breach Splinter"}


def ex(name, cat, div):
    return {"source": "ninja-exchange", "category": cat, "id": name.lower(), "name": name, "divine": div}


def uq(name, base, div, listings=20):
    return {"source": "ninja-unique", "category": "UniqueAccessories", "name": name, "base_type": base,
            "divine": div, "listings": listings}


SNAP = {"rows": [
    ex("Divine Orb", "Currency", 1.0),
    ex("Chaos Orb", "Currency", 0.2),
    ex("Exalted Orb", "Currency", 0.004),                 # 低于 C 档,不出规则
    ex("Omen of Light", "Ritual", 7.0),
    ex("Greater Rune of Leadership", "Runes", 0.05),
    ex("Breach Splinter", "Breach", 0.03),
    ex("Uncut Skill Gem (Level 20)", "UncutGems", 3.0),  # 不是基底名,跳过
    uq("Andvarius", "Gold Ring", 2.5),
    uq("Ventor's Gamble", "Gold Ring", 0.3),               # 同底子取最高价 → A
    uq("Fake Ring", "Gold Ring", 6000, listings=2),        # 挂单太少,不参与
    uq("Cheap Flask", "Ultimate Life Flask", 0.01),
]}


def test_tier_thresholds():
    assert tier_for(5.0) == "S" and tier_for(4.99) == "A" and tier_for(1.0) == "A"
    assert tier_for(0.1) == "B" and tier_for(0.02) == "C" and tier_for(0.019) is None
    assert TIER_MIN_DIV["S"] == 5.0


def test_build_rules_groups_by_category_and_tier():
    rules, skipped = build_price_rules(SNAP, BASES)
    by_id = {r["id"]: r for r in rules}
    assert by_id["price-currency-a"]["match"] == {"base_type": ["Divine Orb"]}
    assert by_id["price-currency-b"]["match"] == {"base_type": ["Chaos Orb"]}
    assert by_id["price-currency-s"]["match"] == {"base_type": ["Omen of Light"]}   # 预兆归通货类
    assert by_id["price-socketable-c"]["match"]["base_type"] == ["Greater Rune of Leadership"]
    assert by_id["price-fragment-c"]["match"]["base_type"] == ["Breach Splinter"]
    u = by_id["price-unique-a"]
    assert u["match"] == {"rarity": ["Unique"], "base_type": ["Gold Ring"]} and u["category"] == "unique"
    assert all(r["confidence"] == "price" and r["action"] == "highlight" for r in rules)
    assert not any("Exalted Orb" in r["match"]["base_type"] for r in rules)
    assert not any("Ultimate Life Flask" in r["match"]["base_type"] for r in rules)
    assert "Uncut Skill Gem (Level 20)" in skipped
    assert [r["tier"] for r in rules] == sorted((r["tier"] for r in rules), key="SABC".index)


def test_empty_snapshot():
    assert build_price_rules(None, BASES) == ([], [])
