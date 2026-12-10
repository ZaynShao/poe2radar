from poe2radar.legend import price_contents, render

FILTER = '''Show # poe2radar:price-currency-s tier=S cat=currency conf=price
\tBaseType == "Divine Orb" "Omen of Light"
\tSetFontSize 45

Show # poe2radar:price-unique-a tier=A cat=unique conf=price
\tRarity Unique
\tBaseType == "Gold Ring"
\tSetFontSize 42
'''


def test_price_contents_parses_blocks():
    c = price_contents(FILTER)
    assert c["price-currency-s"] == ["Divine Orb", "Omen of Light"]
    assert c["price-unique-a"] == ["Gold Ring"]


def test_render_has_all_categories_and_samples():
    html = render(FILTER, "2026-12-11 00:00")
    assert "Divine Orb" in html and "Gold Ring" in html
    for label in ("通货", "暗金", "稀有装", "宝石", "地图"):
        assert label in html
