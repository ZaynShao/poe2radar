from poe2radar.pobxml import encode
from research.passive_tree.build import initial_spec


def test_planner_embeds_only_the_active_tree():
    code = encode("""<PathOfBuilding2>
        <Build level="77" characterName="private-character"/>
        <Items><Item id="7">private-item</Item></Items>
        <Tree activeSpec="2">
            <Spec nodes="99"/>
            <Spec treeVersion="1_0" classId="4" ascendClassId="1" nodes="1,2,3,4,5">
                <WeaponSet1 nodes="2"/>
                <WeaponSet2 nodes="3"/>
                <Overrides><AttributeOverride dexNodes="2"/></Overrides>
                <Sockets><Socket nodeId="4" itemId="7"/><Socket nodeId="5" itemId="0"/></Sockets>
            </Spec>
        </Tree>
    </PathOfBuilding2>""")
    plan = initial_spec({"pob_code": code, "character": "private-character"})
    assert plan["level"] == "77"
    assert plan["spec"]["nodes"] == "1,2,3,4,5"
    assert plan["sets"] == ["2", "3", ""]
    assert plan["attrs"] == {"dexNodes": "2"}
    assert plan["sockets"] == ["4"]
    assert code not in str(plan) and "private-" not in str(plan)


def test_simplified_only_text_is_shown_in_traditional():
    from research.passive_tree.s2t import to_traditional

    assert to_traditional("匕首伤害提高 12%") == "匕首傷害提高 12%"
    assert to_traditional("Dagger 12%") == "Dagger 12%"


def test_english_stat_lines_use_traditional_templates():
    from research.passive_tree.build import stat_translator

    translate = stat_translator({
        "{0}% increased [CriticalDamageBonus|Critical Damage Bonus]": "增加{0}%[CriticalDamageBonus|暴擊傷害加成]",
        "{0:+d} to Maximum [Darkness]": "{0:+d} 最大[Darkness|黑暗]",
        "{0}% increased Attack Speed per {1} Dexterity, up to a maximum of {2}%": "每 {1} 敏捷增加 {0}% 攻擊速度，最高 {2}%",
        "{0}% increased Damage if your Hits have Extracted Impale in the past 8 seconds": "過去 8 秒內擊中曾榨取穿刺時，增加 {0}% 傷害",
        "-1 second to Recharge Delay": "充能延遲 -1 秒",
        "{{broken {0}": "不該被採用",
    })
    assert translate("15% increased Critical Damage Bonus") == "增加15%暴擊傷害加成"
    assert translate("+5 to Maximum Darkness") == "+5 最大黑暗"
    assert translate("1% increased Attack Speed per 20 Dexterity, up to a maximum of 12%") == "每 20 敏捷增加 1% 攻擊速度，最高 12%"
    # 模板里写死的数字必须相同才算同一条词条。
    assert translate("16% increased Damage if your Hits have Extracted Impale in the past 8 seconds") == "過去 8 秒內擊中曾榨取穿刺時，增加 16% 傷害"
    assert translate("16% increased Damage if your Hits have Extracted Impale in the past 4 seconds") is None
    assert translate("-1 second to Recharge Delay") == "充能延遲 -1 秒"
    assert translate("Grants Skill: Bloodstalker") is None


def _saved(points, **extra):
    plan = {"version": "1_0", "classId": 4, "ascId": 1, "ascInternal": "Shadow1", "sourceLevel": 77,
            "level": 77, "quests": 24, "points": points, "sockets": [4], "attrs": {"2": "dex"}, "variants": {"9": 3}}
    return {"format": "poe2radar-tree-v1", "plan": plan, **extra}


def test_saved_plan_becomes_the_page_plan():
    from research.passive_tree.build import plan_spec

    page = plan_spec(_saved({"1": 0, "2": 0, "3": 1, "5": 2, "9": 0}))
    assert page["level"] == "77"
    assert page["spec"]["treeVersion"] == "1_0" and page["spec"]["classInternalId"] == "4"
    assert page["spec"]["ascendancyInternalId"] == "Shadow1"
    assert page["spec"]["nodes"] == "1,2,3,5,9"
    assert page["sets"] == ["3", "5", ""]
    assert page["attrs"] == {"dexNodes": "2", "intNodes": "", "strNodes": ""}
    assert page["variants"] == [{"nodeId": "9", "effectId": "3"}]
    assert page["sockets"] == ["4"]


def test_planned_points_are_the_target_minus_the_page_plan_in_order():
    from research.passive_tree.build import plan_spec, planned_points

    page = plan_spec(_saved({"1": 0, "2": 0, "3": 1}))
    target = _saved({"1": 0, "2": 0, "3": 1, "7": 0, "8": 2, "6": 0}, order=[8, 6])
    target["plan"]["attrs"]["6"] = "int"
    # 写了顺序的先排，其余按编号；属性点带上所选属性。
    assert planned_points(page, target) == [[8, 2], [6, 0, "int"], [7, 0]]


def test_templates_that_span_lines_are_matched_whole():
    from research.passive_tree.build import stat_translator

    translate = stat_translator({"{0}% of Damage is taken from Mana before Life if you've\nused a Mana Flask in the past 8 seconds":
                                 "若過去 8 秒內用過魔力藥劑，\n{0}% 傷害先由魔力扣除"})
    assert translate("2% of Damage is taken from Mana before Life if you've\nused a Mana Flask in the past 8 seconds") == "若過去 8 秒內用過魔力藥劑，\n2% 傷害先由魔力扣除"
