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
