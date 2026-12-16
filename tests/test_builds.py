import base64
import json
import zlib

from poe2radar import pobxml
from poe2radar.builds import add_missing_equipment, collect, main

XML = '<?xml version="1.0"?><PathOfBuilding2><Build className="Ranger" level="90" ascendClassName="Deadeye"/></PathOfBuilding2>'
CODE = base64.urlsafe_b64encode(zlib.compress(XML.encode())).decode().rstrip("=")


def test_collect_ok_writes_latest(tmp_path):
    out = tmp_path / "pob2"
    out.mkdir()
    (out / "status.json").write_text(json.dumps({"state": "ok", "character": "MyWitch", "league": "Standard",
                                                 "level": 92, "class": "Infernalist", "time": 1796900000}))
    (out / "code.txt").write_text(CODE)
    r = collect(out, tmp_path / "builds")
    assert r["state"] == "ok"
    latest = json.loads((tmp_path / "builds" / "latest.json").read_text())
    assert latest["pob_code"] == CODE and latest["character"] == "MyWitch"
    assert latest["class"] == "Ranger" and latest["ascendancy"] == "Deadeye"
    assert latest["source"] == "pob2" and latest["fetched_at"].startswith("2026-")


def test_collect_failure_keeps_previous(tmp_path):
    out = tmp_path / "pob2"
    out.mkdir()
    builds = tmp_path / "builds"
    builds.mkdir()
    (builds / "latest.json").write_text('{"pob_code": "old"}')
    (out / "status.json").write_text(json.dumps({"state": "auth", "message": "需要重新登录"}))
    r = collect(out, builds)
    assert r["state"] == "auth"
    assert json.loads((builds / "latest.json").read_text())["pob_code"] == "old"
    assert collect(tmp_path / "missing", builds)["state"] == "no-status"


SKILLS_XML = ('<PathOfBuilding2><Build className="Shadow" level="31" ascendClassName="Assassin" mainSocketGroup="1"/>'
              '<Skills activeSkillSet="1"><SkillSet id="1">{groups}</SkillSet></Skills></PathOfBuilding2>')


def _gem(name, level=None, support=False, socketed=(), extra=()):
    props = [{"name": "[Attack], [Melee]", "values": [], "displayMode": 0}]
    if level is not None:
        props.append({"name": "Level", "values": [[str(level), 0]], "displayMode": 0, "type": 5})
    props.extend(extra)
    return {"typeLine": name, "support": support, "properties": props, "socketedItems": list(socketed)}


def _pob2_out(tmp_path, groups="", skills=None, raw_name="Hero"):
    out = tmp_path / "pob2"
    out.mkdir()
    (out / "status.json").write_text(json.dumps({"state": "ok", "character": "Hero", "league": "L", "level": 31,
                                                 "class": "Shadow1", "time": 1797229260}))
    (out / "code.txt").write_text(pobxml.encode(SKILLS_XML.format(groups=groups)))
    if skills is not None:
        (out / "character.json").write_text(json.dumps({"character": {"name": raw_name, "skills": skills}}))
    return out


def _groups(tmp_path):
    latest = json.loads((tmp_path / "builds" / "latest.json").read_text())
    import xml.etree.ElementTree as ET
    holder = ET.fromstring(pobxml.decode(latest["pob_code"])).find("Skills/SkillSet")
    return latest, [[dict(g.attrib) for g in grp.findall("Gem")] for grp in holder.findall("Skill")]


def test_collect_adds_skill_groups_pob2_could_not_import(tmp_path):
    """Mac 版 PoB2 的宝石数据里查不到的技能会被它整组跳过;入库时按官方角色数据补回去,只写名字、等级、品质。"""
    skills = [_gem("Shadow Assault", 6, socketed=[_gem("Brutality I", support=True)]),
              _gem("Blade of Night", 8, extra=[{"name": "Quality", "values": [["+5%", 1]]}])]
    r = collect(_pob2_out(tmp_path, skills=skills), tmp_path / "builds")
    latest, groups = _groups(tmp_path)
    assert r["state"] == "ok" and r["skills_added"] == ["Shadow Assault", "Blade of Night"]
    assert latest["skills_added"] == ["Shadow Assault", "Blade of Night"]
    assert groups[0] == [{"nameSpec": "Shadow Assault", "level": "6", "quality": "0", "enabled": "true", "count": "1"},
                         {"nameSpec": "Brutality I", "level": "20", "quality": "0", "enabled": "true", "count": "1"}]
    assert groups[1][0]["quality"] == "5" and groups[1][0]["level"] == "8"


def test_collect_keeps_groups_pob2_already_imported(tmp_path):
    have = '<Skill enabled="true"><Gem nameSpec="Shadow Assault" level="6" quality="0" gemId="X"/></Skill>'
    r = collect(_pob2_out(tmp_path, groups=have, skills=[_gem("Shadow Assault", 6), _gem("Shroud", 6)]), tmp_path / "builds")
    _, groups = _groups(tmp_path)
    assert r["skills_added"] == ["Shroud"]
    assert [g[0]["nameSpec"] for g in groups] == ["Shadow Assault", "Shroud"] and groups[0][0]["gemId"] == "X"


def test_collect_uses_gem_own_level_when_gear_adds_levels(tmp_path):
    """装备加了技能等级时,官方数据的 Level 是加成后的总数,紧跟一条"N Levels from Gem";和 PoB2 一样取宝石自己的等级。"""
    extra = [{"name": "", "values": [["9 Levels from Gem", 0]]}]
    collect(_pob2_out(tmp_path, skills=[_gem("Shadow Assault", 12, extra=extra)]), tmp_path / "builds")
    assert _groups(tmp_path)[1][0][0]["level"] == "9"


def test_collect_ignores_raw_data_of_another_character(tmp_path):
    r = collect(_pob2_out(tmp_path, skills=[_gem("Shadow Assault", 6)], raw_name="Someone Else"), tmp_path / "builds")
    latest, groups = _groups(tmp_path)
    assert groups == [] and "skills_added" not in latest
    assert "没有技能宝石" in r["warning"]


def test_collect_warns_when_build_has_no_skill_gems(tmp_path):
    r = collect(_pob2_out(tmp_path), tmp_path / "builds")
    assert r["state"] == "ok" and "没有技能宝石" in r["warning"]


# —— 真实官方响应形状(character.equipment)下的确定性回填与整次刷新失败闭合 ——

# build:Weapon 2 Swap 已由 PoB 导入(Offhand2=Winter's Bite),Weapon 1 Swap 仍 itemId=0(PoB 丢了 Weapon2)。
EQUIP_XML = (
    '<PathOfBuilding2><Build className="Shadow" level="43" ascendClassName="Assassin" mainSocketGroup="1"/>'
    '<Skills activeSkillSet="1"><SkillSet id="1"/></Skills>'
    '<Items activeItemSet="1">'
    "<Item id=\"1\">Rarity: RARE\nWinter's Bite\nPhantom Kris\nItem Level: 50\nImplicits: 0\nAdds 5 to 9 Cold Damage</Item>"
    '<ItemSet id="1"><Slot name="Weapon 1 Swap" itemId="0"/><Slot name="Weapon 2 Swap" itemId="1"/></ItemSet>'
    '</Items></PathOfBuilding2>')


def _item(inv, name, base="Phantom Kris", **extra):
    # 真实角色 API 的稀有装:name 是稀有名,typeLine/baseType 是底子;词条是纯字符串数组(带 [A|B] 标记)。
    it = {"inventoryId": inv, "name": name, "baseType": base, "typeLine": base, "rarity": "Rare", "ilvl": 50}
    it.update(extra)
    return it


def _pob2_out_equip(tmp_path, equipment, xml=EQUIP_XML, char="Hero", envelope_key="equipment"):
    out = tmp_path / "pob2"
    out.mkdir()
    (out / "status.json").write_text(json.dumps({"state": "ok", "character": char, "league": "L", "level": 43,
                                                 "class": "Shadow", "time": 1797229260}))
    (out / "code.txt").write_text(pobxml.encode(xml))
    # 真实响应把装备放在 character.equipment(Dot 2026-12-16 核实);envelope_key 仅供反例测试用旧的 items 键。
    (out / "character.json").write_text(json.dumps({"character": {"name": char, envelope_key: equipment}}))
    return out


# 复现用的 Weapon2 主手,按 Dot 核实的真实字段给:explicit/implicit/rune 等纯字符串词条,外加 sockets/properties/mods。
# 实物理 69-180 / 1.75 APS,品质 +20%;fractured、rune 文本都要能原样进 item_text。
PHANTOM = _item(
    "Weapon2", "Gloom Edge",
    properties=[{"name": "Physical Damage", "values": [["69-180", 1]], "type": 9},
                {"name": "Attacks per Second", "values": [["1.75", 0]], "type": 13},
                {"name": "Quality", "values": [["+20%", 1]], "type": 6}],
    implicitMods=["Grants 5% increased [Attack] Speed"],
    explicitMods=["Adds 40 to 90 [Physical|Physical] Damage"],
    craftedMods=["+25 to [Dexterity|Dexterity]"],
    fracturedMods=["12% increased Attack Speed"],
    runeMods=["16% increased [Physical] Damage"],
    sockets=[{"group": 0, "type": "rune"}],
    mods={"explicit": [{"name": "of the Worthy", "tier": "S1"}]})


def test_collect_backfills_missing_swap_weapon_preserving_slot_and_mods(tmp_path):
    """真实 character.equipment 形状:PoB 丢了 Weapon2(Weapon 1 Swap),按官方数据确定性补回,保留槽位、
    implicit/explicit/crafted/fractured/rune 词缀与品质;sockets/properties/mods 等额外键不触发误判;不动已导入的 Weapon 2 Swap。"""
    r = collect(_pob2_out_equip(tmp_path, [PHANTOM]), tmp_path / "builds")
    assert r["state"] == "ok" and r["equipment_added"] == ["Weapon 1 Swap"] and "equipment_unfilled" not in r
    latest = json.loads((tmp_path / "builds" / "latest.json").read_text())
    assert latest["equipment_added"] == ["Weapon 1 Swap"]
    slots = pobxml.slot_items(pobxml.decode(latest["pob_code"]))
    w1 = slots["Weapon 1 Swap"]
    assert "Gloom Edge" in w1 and "Phantom Kris" in w1 and "Quality: +20%" in w1
    assert "5% increased Attack Speed" in w1             # implicit
    assert "Adds 40 to 90 Physical Damage" in w1         # explicit(标记已清理)
    assert "+25 to Dexterity" in w1                      # crafted
    assert "12% increased Attack Speed" in w1            # fractured
    assert "16% increased Physical Damage" in w1         # rune
    assert "Winter's Bite" in slots["Weapon 2 Swap"]     # PoB 已导入的那件保留不动


def test_collect_reads_character_equipment_not_items(tmp_path):
    """反例:同一件武器放在旧的 character.items 键下不应被读出(真实响应用 equipment,放错键会漏掉所有换装装备)。"""
    r = collect(_pob2_out_equip(tmp_path, [PHANTOM], envelope_key="items"), tmp_path / "builds")
    assert r["state"] == "ok" and r.get("equipment_added") is None   # items 键被忽略,没有任何装备补回


def test_collect_reconstructs_non_rare_with_empty_name(tmp_path):
    """非稀有装备在官方数据里 name 为空(只有 typeLine):不因空名跳过或失败,照常按 typeLine 补回。"""
    ring = _item("Ring2", "", base="Sapphire Ring", typeLine="Sapphire Ring of the Whelpling",
                 rarity="Magic", implicitMods=["+20% to [Cold] Resistance"],
                 explicitMods=["+15% to [Fire] Resistance"])
    r = collect(_pob2_out_equip(tmp_path, [ring]), tmp_path / "builds")
    assert r["state"] == "ok" and r["equipment_added"] == ["Ring 2"]
    slots = pobxml.slot_items(pobxml.decode(json.loads((tmp_path / "builds" / "latest.json").read_text())["pob_code"]))
    assert "Sapphire Ring of the Whelpling" in slots["Ring 2"]


def test_collect_leaves_already_imported_slot_untouched(tmp_path):
    """官方数据里也有 Offhand2(= 已在 Weapon 2 Swap 的那件):不重复补、不覆盖。"""
    off = _item("Offhand2", "Winter's Bite", explicitMods=["Adds 5 to 9 Cold Damage"])
    r = collect(_pob2_out_equip(tmp_path, [off, PHANTOM]), tmp_path / "builds")
    assert r["equipment_added"] == ["Weapon 1 Swap"]     # 只补 Weapon 1 Swap,Weapon 2 Swap 不动
    slots = pobxml.slot_items(pobxml.decode(json.loads((tmp_path / "builds" / "latest.json").read_text())["pob_code"]))
    assert sum(1 for v in slots.values() if "Winter's Bite" in v) == 1


def test_collect_fails_whole_refresh_on_unknown_mod_category(tmp_path):
    """有 item_text 还原不了的词条类别(未知 *Mods)→ 整次刷新失败:不替换 latest.json(保留上一份),返回非 ok。"""
    builds = tmp_path / "builds"
    builds.mkdir()
    (builds / "latest.json").write_text('{"pob_code": "old", "character": "Hero"}', encoding="utf-8")
    amu = _item("Amulet", "Gloom Pendant", base="Amulet", explicitMods=["+50 to maximum Life"],
                mysteryMods=["does something we can't render"])
    r = collect(_pob2_out_equip(tmp_path, [amu]), builds)
    assert r["state"] == "equipment-incomplete" and "equipment_added" not in r
    u = [x for x in r["equipment_unfilled"] if x.get("slot") == "Amulet"][0]
    assert "mysteryMods" in u["reason"]
    assert json.loads((builds / "latest.json").read_text())["pob_code"] == "old"   # 上一份基线原样保留


def test_collect_fails_whole_refresh_on_unknown_inventory_id(tmp_path):
    """未知 inventoryId(未来新槽位):不猜槽位,整次刷新失败,不写出半成品基线。"""
    r = collect(_pob2_out_equip(tmp_path, [_item("SomeFutureSlot", "Mystery")]), tmp_path / "builds")
    assert r["state"] == "equipment-incomplete" and "equipment_added" not in r
    assert r["equipment_unfilled"][0]["inventoryId"] == "SomeFutureSlot" and "slot" not in r["equipment_unfilled"][0]
    assert not (tmp_path / "builds" / "latest.json").exists()


def test_main_returns_nonzero_and_does_not_publish_on_incomplete(tmp_path):
    """整次失败闭合要让 CLI 返回非零,且没有旧基线时也不写出任何 latest.json。"""
    out = _pob2_out_equip(tmp_path, [_item("SomeFutureSlot", "Mystery")])
    builds = tmp_path / "builds"
    assert main(["--pob2-out", str(out), "--out", str(builds)]) == 1
    assert not (builds / "latest.json").exists()


def test_add_missing_equipment_ignores_backpack_and_position_ambiguous(tmp_path):
    """背包 / 药剂 / 护符 / 珠宝不回填也不报(位置要按 API 顺序推断,红线禁止猜);因而不会连累整次刷新。"""
    items = [_item("MainInventory", "Junk"), _item("Flask1", "Life Flask", base="Flask"),
             _item("Charm1", "Charm"), _item("PassiveJewels", "Jewel")]
    xml, added, unfilled = add_missing_equipment(pobxml.decode(pobxml.encode(EQUIP_XML)), items)
    assert added == [] and unfilled == []
