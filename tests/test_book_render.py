from poe2radar.book_build import build
from poe2radar.book_render import MANUAL_PAGES, render_all
from tests.book_fixtures import tiny_src


def _db():
    db = build(tiny_src())
    db["sources"] = {"repoe": "0.5.5.10", "coe": "1781640702", "ee2": "v0.16.3", "trade2": "abc123"}
    return db


def test_pages_present_and_manual_untouched():
    pages = render_all(_db())
    assert set(pages) == {"README.md", "数据说明卡.md", "装备/Body Armour.md", "通货道具.md", "传奇/armour.md", "宝石.md"}
    assert not set(MANUAL_PAGES) & set(pages)


def test_class_page_has_tier_table():
    md = render_all(_db())["装备/Body Armour.md"]
    assert "程序生成" in md and "Rusted Cuirass" in md and "鏽蝕胸甲" in md
    assert "explicit.stat_3299347043" in md and "+# 最大生命" in md
    assert "| T1 | Healthy | 6 | +(20-29) to maximum Life | 1000 |" in md
    assert "| T1 | of the Whelpling | 1 | +(6-10)% to Fire Resistance | 未知 |" in md


def test_other_pages():
    pages = render_all(_db())
    assert "| Chaos Orb | 混沌石 |" in pages["通货道具.md"]
    assert "| Kaom's Heart | 卡蘭之心 | Rusted Cuirass |" in pages["传奇/armour.md"]
    assert "| Fireball | 火球 | active |" in pages["宝石.md"]
    card = pages["数据说明卡.md"]
    assert "不能用于算概率" in card and "0.5.5.10" in card and "词条文字" in card
    assert "装备/Body Armour.md" in pages["README.md"] and "python -m poe2radar.ask" in pages["README.md"]


def test_pipe_escaped():
    db = _db()
    db["items"]["Chaos Orb"]["description"] = "a|b\nc"
    assert "a\\|b<br>c" in render_all(db)["通货道具.md"]


def test_deterministic():
    assert render_all(_db()) == render_all(_db())
