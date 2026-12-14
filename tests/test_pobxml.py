from poe2radar import pobxml
from tests.pob_samples import REF_XML, USER_XML


def test_encode_decode_roundtrip():
    assert pobxml.decode(pobxml.encode(USER_XML)) == USER_XML
    assert pobxml.decode(pobxml.encode(USER_XML) + "\n") == USER_XML     # 复制时带换行也能解


def test_slot_items_active_set_and_skips_empty():
    items = pobxml.slot_items(USER_XML)
    assert list(items) == ["Body Armour"]
    assert items["Body Armour"].splitlines()[:3] == ["Rarity: RARE", "Doom Coat", "Wyrmscale Coat"]
    assert set(pobxml.slot_items(REF_XML)) == {"Body Armour", "Helmet"}


def test_build_info_and_main_skill():
    assert pobxml.build_info(USER_XML) == {"class": "Ranger", "ascendancy": "Deadeye", "level": 90,
                                           "main_skill": "Lightning Rod"}
    assert pobxml.main_skill(REF_XML) == ("LightningRodPlayer", "Lightning Rod")
    assert [g["nameSpec"] for g in pobxml.main_supports(USER_XML)] == ["Multishot I", "Close Combat I"]


def test_swap_support_keeps_position_and_attrs():
    heft = next(g for g in pobxml.main_supports(REF_XML) if g["nameSpec"] == "Heft")
    new = pobxml.swap_support(USER_XML, "SupportCloseCombatPlayer", heft)
    sups = pobxml.main_supports(new)
    assert [g["nameSpec"] for g in sups] == ["Multishot I", "Heft"]
    assert sups[1]["gemId"] == "Metadata/Items/Gems/SkillGemHeftSupport"
    assert pobxml.slot_items(new) == pobxml.slot_items(USER_XML)                 # 只动宝石
    assert pobxml.decode(pobxml.encode(new)) == new


def test_swap_support_missing_gem_raises():
    import pytest
    with pytest.raises(ValueError):
        pobxml.swap_support(USER_XML, "SupportNopePlayer", {"nameSpec": "X", "skillId": "SupportXPlayer"})


GROUPS_XML = ('<PathOfBuilding2><Build mainSocketGroup="1"/><Skills activeSkillSet="2">'
              '<SkillSet id="1"><Skill><Gem nameSpec="Old"/></Skill></SkillSet>'
              '<SkillSet id="2"><Skill><Gem nameSpec="Bloodstalker"/><Gem nameSpec="Conceal"/></Skill>'
              '<Skill><Gem nameSpec="Shadow Assault"/><Gem nameSpec="Brutality I"/></Skill></SkillSet></Skills></PathOfBuilding2>')


def test_skill_names_reads_first_gem_of_each_group_in_active_set():
    assert pobxml.skill_names(GROUPS_XML) == ["Bloodstalker", "Shadow Assault"]
    assert pobxml.skill_names("<PathOfBuilding2><Build/></PathOfBuilding2>") == []


def test_set_main_skill_points_main_group_at_named_skill():
    import pytest
    out = pobxml.set_main_skill(GROUPS_XML, "Shadow Assault")
    assert 'mainSocketGroup="2"' in out and pobxml.build_info(out)["main_skill"] == "Shadow Assault"
    with pytest.raises(ValueError, match="Bloodstalker、Shadow Assault"):
        pobxml.set_main_skill(GROUPS_XML, "Conceal")          # 辅助宝石不算


def test_add_skill_groups_appends_to_active_set():
    out = pobxml.add_skill_groups(GROUPS_XML, [[{"nameSpec": "Shroud", "level": "6"}, {"nameSpec": "Conceal", "level": "20"}]])
    assert pobxml.skill_names(out) == ["Bloodstalker", "Shadow Assault", "Shroud"]
    assert pobxml.skill_names(pobxml.add_skill_groups("<PathOfBuilding2><Build/></PathOfBuilding2>", [[{"nameSpec": "A"}]])) == []
