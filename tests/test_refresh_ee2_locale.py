"""refresh_ee2_locale.py 的窄回归测试。"""
import json
import sys
from pathlib import Path
import tempfile

import pytest

sys.path.insert(0, ".")
from scripts.book_interim.refresh_ee2_locale import _derive_mod_zh, refresh
from poe2radar.book_build import zh_by_trade_id, zh_names
from poe2radar.book_db import load_db, save_db


# ---------------------------------------------------------------------------
# _derive_mod_zh 单元测试
# ---------------------------------------------------------------------------

def test_derive_mod_zh_exact_english():
    zh_stats = {"# to maximum Life": {"zh": [["+# 最大生命", False]]}}
    zh_ids = {}
    mod = {"trade_text": "# to maximum Life", "trade": ["explicit.stat_123"]}
    assert _derive_mod_zh(mod, zh_stats, zh_ids) == "+# 最大生命"


def test_derive_mod_zh_fallback_trade_id():
    zh_stats = {}
    zh_ids = {"explicit.stat_123": {"zh": [["#% 火焰抗性", False]]}}
    mod = {"trade_text": None, "trade": ["explicit.stat_123"]}
    assert _derive_mod_zh(mod, zh_stats, zh_ids) == "#% 火焰抗性"


def test_derive_mod_zh_none_when_missing():
    mod = {"trade_text": "unknown text", "trade": []}
    assert _derive_mod_zh(mod, {}, {}) is None


# ---------------------------------------------------------------------------
# refresh() 集成测试(用临时目录)
# ---------------------------------------------------------------------------

def _make_tiny_db(tmp: Path):
    """写入最小 DB:一个 base,一个 unique,一个 gem,一个 item,一个 mod。"""
    bases = {"Rusted Cuirass": {"zh": "舊繁中底子", "class": "Body Armour",
                                "drop_level": 1, "implicits": [], "pool": "Body Armour#1",
                                "props": {}, "req": {}, "tags": []}}
    items = {"Chaos Orb": {"zh": None, "class": "StackableCurrency",
                           "description": None, "directions": None, "stack": 20}}
    uniques = {"Kaom's Heart": {"zh": None, "base": "Rusted Cuirass",
                                "base_zh": None, "category": "armour"}}
    gems = {"Fireball": {"zh": None, "type": "active", "color": "b",
                         "tags": [], "attr": {}, "support_text": None}}
    mods = {"IncreasedLife1": {"name": "Hale", "affix": "prefix", "group": "IncreasedLife",
                               "level": 1, "text": "+(10-19) to maximum Life",
                               "stats": [], "trade": ["explicit.stat_3299347043"],
                               "trade_text": "# to maximum Life", "zh": None, "weight": 1000}}
    pools = {"Body Armour#1": {"class": "Body Armour", "bases": ["Rusted Cuirass"],
                               "prefix": {"IncreasedLife": ["IncreasedLife1"]}, "suffix": {}}}
    coverage = {"counts": {"bases": 1, "gems": 1, "items": 1, "mods": 1, "pools": 1, "uniques": 1},
                "mods_no_trade": 0.0, "mods_no_zh": 1.0, "bases_no_zh": 0.0,
                "items_no_zh": 1.0, "uniques_no_zh": 1.0, "gems_no_zh": 1.0}
    db = {"pools": pools, "bases": bases, "mods": mods, "items": items,
          "uniques": uniques, "gems": gems, "coverage": coverage}
    sources = {"ee2": "v0.16.5", "repoe": "1.0.0.2.8", "coe": "111", "trade2": "abc"}
    save_db(db, sources, tmp / "data/ref/book")
    return db, sources


def _make_items_ndjson(tmp: Path) -> Path:
    lines = [
        json.dumps({"namespace": "ITEM", "refName": "Rusted Cuirass", "name": "鏽蝕胸甲新"}),
        json.dumps({"namespace": "ITEM", "refName": "Chaos Orb", "name": "混沌石"}),
        json.dumps({"namespace": "UNIQUE", "refName": "Kaom's Heart", "name": "卡蘭之心"}),
        json.dumps({"namespace": "GEM", "refName": "Fireball", "name": "火球術"}),
    ]
    p = tmp / "items.ndjson"
    p.write_text("\n".join(lines), encoding="utf-8")
    return p


def _make_zh_hant(tmp: Path):
    doc = {
        "source": "test",
        "stats": {"# to maximum Life": {"zh": [["+# 最大生命", False]], "ids": {"explicit": ["explicit.stat_3299347043"]}}},
        "stats_multi": {},
        "bases": {}
    }
    out = tmp / "data/ref/zh-Hant.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def test_refresh_updates_zh_fields(tmp_path):
    _make_tiny_db(tmp_path)
    _make_zh_hant(tmp_path)
    ndjson = _make_items_ndjson(tmp_path)

    rc = refresh(str(ndjson), "v1.0.101", repo=tmp_path)
    assert rc == 0

    db = load_db(tmp_path / "data/ref/book")
    # bases: 新值覆盖旧值
    assert db["bases"]["Rusted Cuirass"]["zh"] == "鏽蝕胸甲新"
    # items: null → 新值
    assert db["items"]["Chaos Orb"]["zh"] == "混沌石"
    # uniques zh + base_zh
    assert db["uniques"]["Kaom's Heart"]["zh"] == "卡蘭之心"
    assert db["uniques"]["Kaom's Heart"]["base_zh"] == "鏽蝕胸甲新"
    # gems
    assert db["gems"]["Fireball"]["zh"] == "火球術"
    # mods: zh_stats 英文精确匹配
    assert db["mods"]["IncreasedLife1"]["zh"] == "+# 最大生命"
    # sources: ee2 updated, others preserved
    assert db["sources"]["ee2"] == "v1.0.101"
    assert db["sources"]["repoe"] == "1.0.0.2.8"
    assert db["sources"]["coe"] == "111"
    # non-zh fields unchanged
    assert db["pools"]["Body Armour#1"]["bases"] == ["Rusted Cuirass"]
    assert db["mods"]["IncreasedLife1"]["weight"] == 1000


def test_refresh_preserves_zh_when_missing_from_ndjson(tmp_path):
    """新 ndjson 中不含对应条目时,旧繁中值保留。"""
    _make_tiny_db(tmp_path)
    _make_zh_hant(tmp_path)
    # ndjson 只含 Chaos Orb,不含 Rusted Cuirass
    lines = [json.dumps({"namespace": "ITEM", "refName": "Chaos Orb", "name": "混沌石"})]
    ndjson = tmp_path / "items.ndjson"
    ndjson.write_text("\n".join(lines), encoding="utf-8")

    rc = refresh(str(ndjson), "v1.0.102", repo=tmp_path)
    assert rc == 0

    db = load_db(tmp_path / "data/ref/book")
    # Rusted Cuirass 旧值 "舊繁中底子" 应保留
    assert db["bases"]["Rusted Cuirass"]["zh"] == "舊繁中底子"
    # Chaos Orb 有新值
    assert db["items"]["Chaos Orb"]["zh"] == "混沌石"
