# tests/test_book_diff.py
import copy

from poe2radar.book_build import build
from poe2radar.book_diff import diff_db, is_empty, render_diff
from tests.book_fixtures import tiny_src


def test_diff_detects_changes():
    old = build(tiny_src())
    new = copy.deepcopy(old)
    new["mods"]["IncreasedLife2"]["text"] = "+(20-30) to maximum Life"
    del new["items"]["Chaos Orb"]
    new["gems"]["Ice Nova"] = {"zh": None, "type": "active", "color": "b", "tags": [], "attr": None, "support_text": None}
    d = diff_db(old, new)
    assert d["mods"]["changed"] == ["IncreasedLife2"]
    assert d["items"]["removed"] == ["Chaos Orb"] and d["gems"]["added"] == ["Ice Nova"]
    assert not is_empty(d)
    md = render_diff(d, old, new, "0.5.5.10", "1.0.0.1")
    assert "0.5.5.10 → 1.0.0.1" in md
    assert "+(20-29) to maximum Life(物品等级 6,权重 1000) → +(20-30) to maximum Life(物品等级 6,权重 1000)" in md
    assert "Chaos Orb" in md and "Ice Nova" in md


def test_no_change():
    db = build(tiny_src())
    d = diff_db(db, copy.deepcopy(db))
    assert is_empty(d) and "没有变化" in render_diff(d, db, db, "a", "a")
