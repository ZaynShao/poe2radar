from poe2radar.gear_page import SLOTS, render, write_page

LATEST = {
    "updated": "2026-12-12", "build": {"character": "Me", "class": "Ranger", "ascendancy": "Deadeye", "level": 90},
    "book": {"repoe": "0.5.5.10"},
    "current": {"Body Armour": {"rarity": "RARE", "name": "Foe Shell", "base": "Rusted Cuirass", "ilvl": 70,
                                "implicits": [], "explicits": ["+45 to maximum Life"]}},
    "targets": [{"slot": "Body Armour", "priority": 1, "note": "要更多生命", "evidence": "ninja 2026-12-11",
                 "acquire": [{"way": "craft", "note": "精华 + 崇高石", "evidence": "机制.md"}],
                 "bases": [{"base": "Rusted Cuirass", "zh": "生鏽胸甲", "ilvl_min": 80, "price": None,
                            "mods": [{"stat": "explicit.stat_3299347043", "trade_text": "# to maximum Life",
                                      "zh": "+# 最大生命", "need": "T1", "need_level": 80, "current": 45,
                                      "tiers": [{"tier": 1, "level": 80, "min": 200, "max": 214}]}]}]}],
    "filter": [{"base": "Rusted Cuirass", "ilvl_min": 80}],
}


def test_render_contains_layout_and_targets():
    html = render(LATEST)
    assert html.startswith("<!DOCTYPE html>")
    for s in ("Helmet", "Body Armour", "Ring 1", "Amulet", "Belt"):
        assert s in SLOTS
    assert "Foe Shell" in html and "Rusted Cuirass" in html and "生鏽胸甲" in html
    assert "物品等级 ≥ 80" in html and "+# 最大生命" in html and "T1" in html and "200–214" in html
    assert "当前 45" in html and "做" in html and "需人工查价" in html
    assert "http" not in html.split("<body", 1)[0].replace("http-equiv", "")   # 不引外部资源


def test_empty_targets_and_escape():
    html = render({**LATEST, "targets": [], "current": {"Helmet": {"rarity": "RARE", "name": "<b>x</b>",
                                                                   "base": "Cap", "ilvl": 1, "implicits": [],
                                                                   "explicits": []}}})
    assert "还没有目标" in html and "&lt;b&gt;x&lt;/b&gt;" in html


def test_write_page_overwrites_single_file(tmp_path):
    p = tmp_path / "reports/gear/index.html"
    write_page(LATEST, p)
    write_page(LATEST, p)
    assert [x.name for x in p.parent.iterdir()] == ["index.html"]
    assert p.read_text(encoding="utf-8") == render(LATEST)


def test_trade_link_plain():
    h = render({**LATEST, "build": {**(LATEST.get("build") or {}), "league": "Fate of the Vaal"}})
    assert 'href="https://www.pathofexile.com/trade2/search/poe2/Fate%20of%20the%20Vaal"' in h and "打开交易网站" in h
    h = render({**LATEST, "build": {}})
    assert 'href="https://www.pathofexile.com/trade2/search/poe2"' in h and "需人工查价" in h


def test_render_class_target_without_base():
    t = {"slot": "Helmet", "priority": 1, "note": "", "evidence": "KN-0113", "acquire": [], "bases": [],
         "classes": [{"class": "Helmet", "zh": "头盔", "ilvl_min": 1,
                      "mods": [{"stat": None, "any_of": [], "trade_text": "#% to Fire Resistance / #% to Cold Resistance",
                                "zh": "火焰抗性 / 冰冷抗性", "need": "任一", "need_level": 1, "current": None,
                                "tiers": []}]}]}
    html = render({**LATEST, "targets": [t]})
    assert "任何头盔" in html and "不挑底子" in html and "任一" in html
