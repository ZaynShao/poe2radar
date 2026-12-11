# tests/test_book_db.py
from poe2radar.book_build import build
from poe2radar.book_db import find_base, group_tiers, load_db, save_db, stat_match
from tests.book_fixtures import tiny_src


def test_save_load_roundtrip(tmp_path):
    db = build(tiny_src())
    save_db(db, {"repoe": "0.5.5.10"}, tmp_path)
    got = load_db(tmp_path)
    assert got["sources"] == {"repoe": "0.5.5.10"} and got["mods"] == db["mods"]
    assert load_db(tmp_path / "nope") is None


def test_save_is_stable(tmp_path):
    db = build(tiny_src())
    save_db(db, {}, tmp_path)
    a = (tmp_path / "mods.json").read_bytes()
    save_db(db, {}, tmp_path)
    assert (tmp_path / "mods.json").read_bytes() == a


def test_find_base_and_tiers():
    db = build(tiny_src())
    assert find_base(db, "rusted cuirass") == "Rusted Cuirass"
    assert find_base(db, "鏽蝕胸甲") == "Rusted Cuirass"
    assert find_base(db, "nothing") is None
    t = group_tiers(db, "Body Armour#1", "prefix", "IncreasedLife")
    assert [(x["tier"], x["of"], x["mod"], x["level"]) for x in t] == [(1, 2, "IncreasedLife2", 6), (2, 2, "IncreasedLife1", 1)]


def test_stat_match():
    db = build(tiny_src())
    m = db["mods"]["IncreasedLife1"]
    assert stat_match(m, "maximum life") and stat_match(m, "最大生命") and stat_match(m, "IncreasedLife")
    assert not stat_match(m, "Fire Resistance")


def test_find_base_fuzzy_fallback():
    db = build(tiny_src())
    assert find_base(db, "Rusted Cuiras") == "Rusted Cuirass"
    assert find_base(db, "鏽蝕胸") == "Rusted Cuirass"
    assert find_base(db, "zzzzzz") is None
