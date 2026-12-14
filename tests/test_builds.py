import base64
import json
import zlib

from poe2radar import pobxml
from poe2radar.builds import collect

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
