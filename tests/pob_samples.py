"""RB 测试共用的 PoB XML 样本(结构与真实 PoB2 导出一致,内容精简)。"""

USER_XML = """<?xml version="1.0" encoding="UTF-8"?>
<PathOfBuilding2>
<Build level="90" className="Ranger" ascendClassName="Deadeye" mainSocketGroup="2"/>
<Skills activeSkillSet="1">
<SkillSet id="1">
<Skill enabled="true" mainActiveSkill="1"><Gem nameSpec="Bow Shot" skillId="MeleeBowPlayer" level="20" quality="0" enabled="true"/></Skill>
<Skill enabled="true" mainActiveSkill="1">
<Gem nameSpec="Lightning Rod" skillId="LightningRodPlayer" level="19" quality="20" enabled="true"/>
<Gem nameSpec="Multishot I" skillId="SupportMultishotPlayer" level="1" quality="0" enabled="true"/>
<Gem nameSpec="Close Combat I" skillId="SupportCloseCombatPlayer" level="1" quality="0" enabled="true"/>
</Skill>
</SkillSet>
</Skills>
<Items activeItemSet="1">
<Item id="1">Rarity: RARE
Doom Coat
Wyrmscale Coat
LevelReq: 60
Implicits: 0
+50 to maximum Life</Item>
<ItemSet id="1"><Slot name="Body Armour" itemId="1"/><Slot name="Helmet" itemId="0"/></ItemSet>
</Items>
</PathOfBuilding2>"""

REF_XML = """<?xml version="1.0" encoding="UTF-8"?>
<PathOfBuilding2>
<Build level="92" className="Ranger" ascendClassName="Deadeye" mainSocketGroup="1"/>
<Skills activeSkillSet="1">
<SkillSet id="1">
<Skill enabled="true" mainActiveSkill="1">
<Gem nameSpec="Lightning Rod" skillId="LightningRodPlayer" level="20" quality="20" enabled="true"/>
<Gem nameSpec="Multishot I" skillId="SupportMultishotPlayer" level="1" quality="0" enabled="true"/>
<Gem nameSpec="Heft" skillId="SupportHeftPlayer" gemId="Metadata/Items/Gems/SkillGemHeftSupport" level="1" quality="0" enabled="true"/>
</Skill>
</SkillSet>
</Skills>
<Items activeItemSet="1">
<Item id="1">Rarity: RARE
Storm Shell
Wyrmscale Coat
LevelReq: 65
Implicits: 0
+90 to maximum Life
+30% to Fire Resistance</Item>
<Item id="2">Rarity: RARE
Gale Crown
Ancestral Tiara
LevelReq: 70
Implicits: 0
+40 to maximum Life</Item>
<ItemSet id="1"><Slot name="Body Armour" itemId="1"/><Slot name="Helmet" itemId="2"/></ItemSet>
</Items>
</PathOfBuilding2>"""
