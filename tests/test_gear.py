# tests/test_gear.py
import base64
import json
import zlib
from pathlib import Path

import pytest

from poe2radar import gear
from poe2radar.book_build import build
from tests.book_fixtures import tiny_src

REPO = Path(__file__).resolve().parents[1]
CODE = (REPO / "tests/fixtures/pob_sample.txt").read_text().strip()


def _db():
    db = build(tiny_src())
    db["sources"] = {"repoe": "t"}
    return db


STATS = {"result": [{"id": "explicit", "entries": [
    {"id": "explicit.stat_3299347043", "text": "# to maximum Life", "type": "explicit"},
    {"id": "explicit.stat_3372524247", "text": "#% to Fire Resistance", "type": "explicit"}]}]}


def _doc(**over):
    t = {"slot": "Body Armour", "priority": 1, "bases": ["Rusted Cuirass"],
         "mods": [{"stat": "explicit.stat_3299347043", "min_tier": 1}],
         "acquire": [{"way": "craft", "note": "精华 + 崇高石", "evidence": "机制.md 2026-12-11"}],
         "note": "要更多生命", "evidence": "poe.ninja 同类 BD 2026-12-11"}
    t.update(over)
    return {"updated": "2026-12-12", "slots": [t]}


def test_parse_pob_real_sample():
    items = gear.parse_pob(CODE)
    assert "Body Armour" in items and "Helmet" in items
    for it in items.values():
        assert it["rarity"] in ("NORMAL", "MAGIC", "RARE", "UNIQUE")
        assert it["base"] and isinstance(it["explicits"], list)
    assert all(isinstance(it["ilvl"], int) for it in items.values() if it["ilvl"] is not None)


def _pob_xml(xml):
    return base64.urlsafe_b64encode(zlib.compress(xml.encode())).decode().rstrip("=")


def test_parse_pob_025_reordered_attributes_and_active_item_set():
    code = _pob_xml("""<PathOfBuilding><Items activeItemSet="2">
        <Item variant="1" id="3">Rarity: MAGIC
Fine Simple Dagger
Item Level: 10
Implicits: 0
+4 to Accuracy Rating
</Item>
        <Item id="8">Rarity: RARE
Stone &amp; Steel
Rusted Cuirass
Implicits: 0
</Item>
        <ItemSet id="1"><Slot name="Weapon 1" itemId="8"/></ItemSet>
        <ItemSet title="Active" id="2">
          <Slot itemId="3" itemPbURL="" name="Weapon 1"/>
          <Slot itemId="8" name="Body Armour"/>
          <Slot itemId="0" name="Ring 1"/>
          <Slot itemId="99" name="Ring 2"/>
          <Slot name="Boots"/>
        </ItemSet></Items></PathOfBuilding>""")
    equipped = gear.parse_pob(code, ["Dagger", "Simple Dagger"])
    assert set(equipped) == {"Weapon 1", "Body Armour"}
    assert equipped["Weapon 1"]["base"] == "Simple Dagger"
    assert equipped["Weapon 1"]["ilvl"] == 10
    assert equipped["Weapon 1"]["explicits"] == ["+4 to Accuracy Rating"]
    assert equipped["Body Armour"]["name"] == "Stone & Steel"


def test_parse_pob_legacy_flat_slots():
    code = _pob_xml("""<PathOfBuilding><Items>
        <Item id="1">Rarity: NORMAL
Rusted Cuirass
Implicits: 0
</Item>
        <Slot name="Body Armour" itemId="1"/>
    </Items></PathOfBuilding>""")
    assert gear.parse_pob(code)["Body Armour"]["base"] == "Rusted Cuirass"


def test_line_value():
    assert gear.line_value("+45 to maximum Life", "# to maximum Life") == 45
    assert gear.line_value("{crafted}+12% to Fire Resistance", "#% to Fire Resistance") == 12
    assert gear.line_value("+45 to maximum Mana", "# to maximum Life") is None


def test_validate_ok_and_errors():
    db = _db()
    assert gear.validate_targets(_doc(), db) == []
    errs = gear.validate_targets(_doc(bases=["Nope Vest"]), db)
    assert any("Nope Vest" in e for e in errs)
    errs = gear.validate_targets(_doc(mods=[{"stat": "explicit.stat_3299347043", "min_tier": 5}]), db)
    assert any("min_tier" in e for e in errs)
    errs = gear.validate_targets(_doc(mods=[{"stat": "explicit.stat_999", "min_tier": 1}]), db)
    assert any("stat_999" in e for e in errs)
    errs = gear.validate_targets(_doc(evidence=""), db)
    assert any("evidence" in e for e in errs)
    errs = gear.validate_targets(_doc(acquire=[{"way": "steal", "evidence": "x"}]), db)
    assert any("way" in e for e in errs)
    for bad in ("1", 1.5, True):
        errs = gear.validate_targets(_doc(mods=[{"stat": "explicit.stat_3299347043", "min_tier": bad}]), db)
        assert any("min_tier" in e for e in errs)
    errs = gear.validate_targets(_doc(mods=[{"stat": "explicit.stat_3299347043", "min_value": "abc"}]), db)
    assert any("min_value" in e for e in errs)
    errs = gear.validate_targets(_doc(acquire=["buy"]), db)
    assert any("acquire" in e for e in errs)
    errs = gear.validate_targets(_doc(mods=["x"]), db)
    assert any("mods" in e for e in errs)


def test_compute_thresholds():
    db = _db()
    out = gear.compute(_doc(mods=[{"stat": "explicit.stat_3299347043", "min_tier": 1},
                                  {"stat": "explicit.stat_3372524247", "min_value": 7}]),
                       db, {"pob_code": CODE, "character": "c"}, STATS, None)
    b = out["targets"][0]["bases"][0]
    assert b["base"] == "Rusted Cuirass" and b["zh"] == "鏽蝕胸甲"
    life, fire = b["mods"]
    assert (life["need"], life["need_level"]) == ("T1", 6)            # tiny 数据里 T1 生命要物品等级 6
    assert (fire["need"], fire["need_level"]) == ("≥7", 1)
    assert b["ilvl_min"] == 6
    assert life["tiers"][0] == {"tier": 1, "level": 6, "min": 20, "max": 29, "name": "Healthy"}   # 名字给过滤器认档位
    assert b["price"] is None
    assert out["filter"] == [{"base": "Rusted Cuirass", "ilvl_min": 6}]
    assert "Body Armour" in out["current"]
    assert out["current"]["Body Armour"]["class"] is None      # 武器门槛只算和目标同类的(12-20);这件底子不在 tiny 说明书里


def test_compute_price_from_active_base_template():
    tl = {"templates": {"b1": {"kind": "base", "gate": "active", "base_type": "Rusted Cuirass",
                               "steps": {"base": {"qf_div": 0.5}}}}}
    out = gear.compute(_doc(), _db(), {"pob_code": CODE}, STATS, tl)
    assert out["targets"][0]["bases"][0]["price"] == {"white_qf_div": 0.5, "source": "模板 b1(白板快卖价)"}


def test_compute_current_value():
    out = gear.compute(_doc(), _db(), {"pob_code": CODE}, STATS, None)
    m = out["targets"][0]["bases"][0]["mods"][0]
    assert "current" in m          # 当前装备上没有就是 None


def test_cli_rejects_invalid(tmp_path, monkeypatch):
    import yaml
    from poe2radar.book_db import save_db
    monkeypatch.chdir(tmp_path)
    save_db(build(tiny_src()), {"repoe": "t"}, tmp_path / "data/ref/book")
    (tmp_path / "data/builds").mkdir(parents=True)
    (tmp_path / "data/builds/latest.json").write_text(json.dumps({"pob_code": CODE}), encoding="utf-8")
    (tmp_path / "data/ref/stats.json").write_text(json.dumps(STATS), encoding="utf-8")
    (tmp_path / "strategy").mkdir()
    (tmp_path / "strategy/gear_targets.yaml").write_text(yaml.safe_dump(_doc(bases=["Nope"]), allow_unicode=True),
                                                        encoding="utf-8")
    assert gear.main(["--page", "none"]) == 1 and not (tmp_path / "data/gear/latest.json").exists()
    (tmp_path / "strategy/gear_targets.yaml").write_text(yaml.safe_dump(_doc(), allow_unicode=True), encoding="utf-8")
    assert gear.main(["--page", "none"]) == 0
    a = (tmp_path / "data/gear/latest.json").read_bytes()
    assert gear.main(["--page", "none"]) == 0 and (tmp_path / "data/gear/latest.json").read_bytes() == a


def test_parse_pob_magic_base_and_entities():
    import base64
    import zlib
    xml = ('<PathOfBuilding2><Items>'
           '<Item id="1">Rarity: MAGIC\nHale Rusted Cuirass of the Whelpling\nItem Level: 10\nImplicits: 0\n+5 to Spirit</Item>'
           '<Item id="2">Rarity: UNIQUE\nRaindancer&apos;s Charm\nGolden Charm\nImplicits: 0</Item>'
           '</Items><Slot name="Body Armour" itemId="1"/><Slot name="Charm 1" itemId="2"/></PathOfBuilding2>')
    code = base64.urlsafe_b64encode(zlib.compress(xml.encode())).decode()
    items = gear.parse_pob(code, {"Rusted Cuirass", "Cuirass"})
    assert items["Body Armour"]["base"] == "Rusted Cuirass"
    assert items["Body Armour"]["name"] == "Hale Rusted Cuirass of the Whelpling"
    assert items["Charm 1"]["name"] == "Raindancer's Charm"
    assert gear.parse_pob(code)["Body Armour"]["base"] == "Hale Rusted Cuirass of the Whelpling"


def test_validate_structure_errors():
    db = _db()
    for bad in ([], "x", 5):
        assert gear.validate_targets(bad, db), bad
    assert gear.validate_targets({"slots": "x"}, db)
    assert any("slots" in e for e in gear.validate_targets({"slots": {"a": 1}}, db))
    assert any("对象" in e for e in gear.validate_targets({"slots": ["x"]}, db))
    assert any("slot" in e for e in gear.validate_targets(_doc(slot="Chest"), db))
    assert gear.validate_targets(_doc(slot="Weapon 1 Swap"), db) == []
    for bad in ("1", 1.5, True):
        assert any("priority" in e for e in gear.validate_targets(_doc(priority=bad), db)), bad
    assert any("mods" in e for e in gear.validate_targets(_doc(mods=[]), db))
    d = _doc()
    del d["slots"][0]["mods"]
    assert any("mods" in e for e in gear.validate_targets(d, db))


def test_parse_pob_uses_active_item_set():
    import base64
    import zlib
    xml = ('<PathOfBuilding2><Items activeItemSet="2">'
           '<Item id="1">Rarity: RARE\nA\nCap\nItem Level: 1\nImplicits: 0\n</Item>'
           '<Item id="2">Rarity: RARE\nB\nCap\nItem Level: 2\nImplicits: 0\n</Item>'
           '<ItemSet id="1" title="x"><Slot name="Helmet" itemId="1"/></ItemSet>'
           '<ItemSet id="2" title="y"><Slot name="Helmet" itemId="2"/></ItemSet></Items></PathOfBuilding2>')
    code = base64.urlsafe_b64encode(zlib.compress(xml.encode())).decode()
    assert gear.parse_pob(code)["Helmet"]["name"] == "B"
    xml2 = xml.replace('activeItemSet="2"', 'activeItemSet="1"')
    code = base64.urlsafe_b64encode(zlib.compress(xml2.encode())).decode()
    assert gear.parse_pob(code)["Helmet"]["name"] == "A"


LIFE, FIRE = "explicit.stat_3299347043", "explicit.stat_3372524247"


def test_classes_any_of_and_top_level_fields():
    db = _db()
    slot = _doc(bases=None, classes=["Body Armour"],
                mods=[{"stat": LIFE, "min_value": 10},
                      {"any_of": [{"stat": FIRE, "min_value": 6}, {"stat": LIFE, "min_tier": 1}]}])
    del slot["slots"][0]["bases"]
    slot["stages"] = {1: "第 1 章"}
    slot["notes"] = ["护符知识库没有"]
    assert gear.validate_targets(slot, db) == []
    out = gear.compute(slot, db, {}, STATS, None)
    t = out["targets"][0]
    assert t["bases"] == [] and out["filter"] == []                    # 按品类的不进过滤器
    c = t["classes"][0]
    assert c["class"] == "Body Armour" and c["zh"] == "胸甲"
    life, anyof = c["mods"]
    assert life["need"] == "≥10" and anyof["need"] == "任一" and anyof["stat"] is None
    assert [a["stat"] for a in anyof["any_of"]] == [FIRE, LIFE]
    assert out["stages"] == {1: "第 1 章"} and out["notes"] == ["护符知识库没有"]


def test_classes_and_any_of_errors():
    db = _db()
    both = _doc(classes=["Body Armour"])
    assert any("classes" in e for e in gear.validate_targets(both, db))
    nope = _doc(classes=["Starship"])
    del nope["slots"][0]["bases"]
    assert any("Starship" in e for e in gear.validate_targets(nope, db))
    one = _doc(mods=[{"any_of": [{"stat": LIFE, "min_value": 1}]}])
    assert any("any_of" in e for e in gear.validate_targets(one, db))
    badalt = _doc(mods=[{"any_of": [{"stat": LIFE, "min_value": 1}, {"stat": "explicit.stat_999", "min_value": 1}]}])
    assert any("stat_999" in e for e in gear.validate_targets(badalt, db))
    alone = _doc(classes=["Body Armour"], shop_base_alone=True)
    del alone["slots"][0]["bases"]
    assert any("shop_base_alone" in e for e in gear.validate_targets(alone, db))
    assert gear.validate_targets(_doc(shop_base_alone=True), db) == []
    assert any("stages" in e for e in gear.validate_targets({**_doc(), "stages": {"x": 1}}, db))
    assert any("notes" in e for e in gear.validate_targets({**_doc(), "notes": [1]}, db))


def test_in_filter_false_keeps_base_out_of_filter():
    db = _db()
    doc = _doc(in_filter=False)
    assert gear.validate_targets(doc, db) == []
    out = gear.compute(doc, db, {}, STATS, None)
    assert out["filter"] == [] and out["targets"][0]["bases"][0]["base"] == "Rusted Cuirass"
    assert any("in_filter" in e for e in gear.validate_targets(_doc(in_filter="no"), db))


def test_tag_is_validated_and_carried_to_output():
    db = _db()
    assert gear.validate_targets(_doc(tag="破甲"), db) == []
    for bad in ("破 甲", "太长了超过六个字", "a|b", 3, ""):
        assert any("tag" in e for e in gear.validate_targets(_doc(tag=bad), db)), bad
    out = gear.compute(_doc(tag="破甲"), db, {"pob_code": CODE}, STATS, None)
    assert out["targets"][0]["tag"] == "破甲"
    assert gear.compute(_doc(), db, {"pob_code": CODE}, STATS, None)["targets"][0]["tag"] is None


def test_output_says_prefix_or_suffix_and_when_the_character_was_read():
    out = gear.compute(_doc(), _db(), {"pob_code": CODE, "fetched_at": "2026-12-16T01:00:00Z"}, STATS, None)
    assert out["targets"][0]["bases"][0]["mods"][0]["affix"] == "prefix"      # 生命是前缀
    assert out["build"]["fetched_at"] == "2026-12-16T01:00:00Z"


def test_output_carries_the_level_the_base_starts_dropping_at():
    db = _db()
    out = gear.compute(_doc(), db, {"pob_code": CODE}, STATS, None)
    assert out["targets"][0]["bases"][0]["drop_level"] == db["bases"]["Rusted Cuirass"]["drop_level"]


def test_compute_marks_class_on_worn_items():
    # 武器门槛只拿和目标同类的身上武器比(12-20),所以身上每件都要写上说明书里的类别
    db = _db()
    db["bases"]["Wyrmscale Coat"] = dict(db["bases"]["Rusted Cuirass"])
    out = gear.compute(_doc(), db, {"pob_code": CODE}, STATS, None)
    assert out["current"]["Body Armour"]["class"] == "Body Armour"
