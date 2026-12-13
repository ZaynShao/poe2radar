# 开荒商店正则

> 按装备门槛表 strategy/gear_targets.yaml(updated 2026-12-13)自动生成,门槛表一改这里跟着变。繁中词条写法来自 EE2 v0.16.5(1.0 开服前的数据),底子与分档来自说明书(RePoE 0.5.5.10)。

用法:整行复制(含引号)粘进 NPC 商店的搜索框,发亮的就是符合当前门槛的装备。繁中客户端用“繁中”那条,英文客户端用“英文”那条。每个换装点先给一条**全品类合并版**(一条扫全身:任一条命中就亮,比严格版宽),再给**各部位严格版**(底子和每条门槛都要满足)。

**全部未经游戏核对**:1.0 商店框认不认正则、空格是不是“都要满足”、| 是不是“任一”、长度上限、繁中实际字面,都还没在游戏里试过,核对清单在最后。

## 换装点 1:第 1 章(约 5–15 级)

### 全品类合并版

只有一段,命中下面任一条就亮:# to Level of all Melee Skills(≥1,门槛 ≥1)(Amulet);# to maximum Life(≥10,门槛 ≥10)(Amulet / Belt / Body Armour / Helmet);#% increased Movement Speed(≥10,门槛 ≥10)(Boots);Adds # to # Physical Damage to Attacks(有就行,门槛 T9)(Gloves / Ring 1 / Ring 2 / Weapon 1 / Weapon 2);底子是 中型生命藥劑(Medium Life Flask)、良質生命藥劑(Greater Life Flask)(Flask 1);底子是 中型魔力藥劑(Medium Mana Flask)、良質魔力藥劑(Greater Mana Flask)(Flask 2)。

繁中(87 字):

```
"近戰技能的等級.?\+?\d+|\d{2,}.?最大生命|增加.?\d{2,}%.?移動速度|附加.?\d+.?至.?\d+.?物理傷害|(中型|良質)(生命|魔力)藥劑"
```

英文(146 字):

```
"\d+ to Level of all Melee Skills|\d{2,} to maximum Life|\d{2,}% increased Movement|Adds \d+ to \d+ Physical|(Medium |Greater )(Life |Mana )Flask"
```

### 各部位严格版

**Amulet:任何项链(不挑底子)**

要同时满足:# to Level of all Melee Skills(≥1,门槛 ≥1) 或 # to maximum Life(≥10,门槛 ≥10)。

繁中(30 字):

```
"近戰技能的等級.?\+?\d+|\d{2,}.?最大生命"
```

英文(57 字):

```
"\d+ to Level of all Melee Skills|\d{2,} to maximum Life"
```

**Belt / Body Armour / Helmet:任何腰带 / 胸甲 / 头盔(不挑底子)**

要同时满足:# to maximum Life(≥10,门槛 ≥10);#% to Fire Resistance(≥6,门槛 ≥6) 或 #% to Cold Resistance(≥6,门槛 ≥6) 或 #% to Lightning Resistance(≥6,门槛 ≥6)。

繁中(82 字):

```
"\d{2,}.?最大生命" "([6-9]|\d{2,})%.?火焰抗性|([6-9]|\d{2,})%.?冰冷抗性|([6-9]|\d{2,})%.?閃電抗性"
```

英文(136 字):

```
"\d{2,} to maximum Life" "([6-9]|\d{2,})% to Fire Resistance|([6-9]|\d{2,})% to Cold Resistance|([6-9]|\d{2,})% to Lightning Resistance"
```

**Boots:任何鞋(不挑底子)**

要同时满足:#% increased Movement Speed(≥10,门槛 ≥10)。

繁中(19 字):

```
"增加.?\d{2,}%.?移動速度"
```

英文(28 字):

```
"\d{2,}% increased Movement"
```

**Flask 1:中型生命藥劑(Medium Life Flask)、良質生命藥劑(Greater Life Flask)**

底子需求等级 4–10(说明书 0.5.5.10 数据,1.0 可能不同)。要同时满足:底子是上面之一;#% increased Recovery rate(≥41,门槛 T6) 或 #% Chance to gain a charge when you kill an enemy(≥21,门槛 T3)。

繁中(86 字):

```
"中型生命藥劑|良質生命藥劑" "增加.?([5-9]\d|4[1-9]|\d{3,})%.?恢復率|時有.?([3-9]\d|2[1-9]|\d{3,})%.?機率獲得"
```

英文(124 字):

```
"Medium Life Flask|Greater Life Flask" "([5-9]\d|4[1-9]|\d{3,})% increased Recovery|([3-9]\d|2[1-9]|\d{3,})% Chance to gain"
```

**Flask 2:中型魔力藥劑(Medium Mana Flask)、良質魔力藥劑(Greater Mana Flask)**

底子需求等级 4–10(说明书 0.5.5.10 数据,1.0 可能不同)。要同时满足:底子是上面之一;#% increased Amount Recovered(≥41,门槛 T8) 或 Gains # Charges per Second(≥9,门槛 T3)。

繁中(70 字):

```
"中型魔力藥劑|良質魔力藥劑" "增加.?([5-9]\d|4[1-9]|\d{3,})%.?恢復量|獲得.?(9|\d{2,}).?充能"
```

英文(107 字):

```
"Medium Mana Flask|Greater Mana Flask" "([5-9]\d|4[1-9]|\d{3,})% increased Amount|Gains (9|\d{2,}) Charges"
```

**Gloves / Ring 1 / Ring 2:任何手套 / 戒指(不挑底子)**

要同时满足:Adds # to # Physical Damage to Attacks(有就行,门槛 T9)。

繁中(23 字):

```
"附加.?\d+.?至.?\d+.?物理傷害"
```

英文(26 字):

```
"Adds \d+ to \d+ Physical"
```

**Weapon 1 / Weapon 2:巫婆小刀(Crone Knife)、簡易匕首(Simple Dagger)**

底子需求等级 6–12(说明书 0.5.5.10 数据,1.0 可能不同)。要同时满足:底子是上面之一;Adds # to # Physical Damage(有就行,门槛 T9)。

繁中(35 字):

```
"巫婆小刀|簡易匕首" "附加.?\d+.?至.?\d+.?物理傷害"
```

英文(54 字):

```
"Crone Knife|Simple Dagger" "Adds \d+ to \d+ Physical"
```

## 换装点 2:16 级(第 2 章)

### 全品类合并版

只有一段,命中下面任一条就亮:# to Level of all Melee Skills(≥1,门槛 ≥1)(Amulet);# to maximum Life(≥30,门槛 ≥30)(Amulet / Belt / Body Armour / Helmet);#% increased Movement Speed(≥10,门槛 ≥10)(Boots);Adds # to # Physical Damage to Attacks(第一个数 ≥2,门槛 T7)(Gloves / Ring 1 / Ring 2 / Weapon 1 / Weapon 2);底子是 優質生命藥劑(Grand Life Flask)、巨型生命藥劑(Giant Life Flask)(Flask 1);底子是 優質魔力藥劑(Grand Mana Flask)、巨型魔力藥劑(Giant Mana Flask)(Flask 2)。

繁中(108 字):

```
"近戰技能的等級.?\+?\d+|([3-9]\d|\d{3,}).?最大生命|增加.?\d{2,}%.?移動速度|附加.?([2-9]|\d{2,}).?至.?\d+.?物理傷害|(優質|巨型)(生命|魔力)藥劑"
```

英文(164 字):

```
"\d+ to Level of all Melee Skills|([3-9]\d|\d{3,}) to maximum Life|\d{2,}% increased Movement|Adds ([2-9]|\d{2,}) to \d+ Physical|(Grand |Giant )(Life |Mana )Flask"
```

### 各部位严格版

**Amulet:任何项链(不挑底子)**

要同时满足:# to Level of all Melee Skills(≥1,门槛 ≥1) 或 # to maximum Life(≥30,门槛 ≥30)。

繁中(40 字):

```
"近戰技能的等級.?\+?\d+|([3-9]\d|\d{3,}).?最大生命"
```

英文(67 字):

```
"\d+ to Level of all Melee Skills|([3-9]\d|\d{3,}) to maximum Life"
```

**Belt / Body Armour / Helmet:任何腰带 / 胸甲 / 头盔(不挑底子)**

要同时满足:# to maximum Life(≥30,门槛 ≥30);#% to Fire Resistance(≥11,门槛 ≥11) 或 #% to Cold Resistance(≥11,门槛 ≥11) 或 #% to Lightning Resistance(≥11,门槛 ≥11)。

繁中(119 字):

```
"([3-9]\d|\d{3,}).?最大生命" "([2-9]\d|1[1-9]|\d{3,})%.?火焰抗性|([2-9]\d|1[1-9]|\d{3,})%.?冰冷抗性|([2-9]\d|1[1-9]|\d{3,})%.?閃電抗性"
```

英文(173 字):

```
"([3-9]\d|\d{3,}) to maximum Life" "([2-9]\d|1[1-9]|\d{3,})% to Fire Resistance|([2-9]\d|1[1-9]|\d{3,})% to Cold Resistance|([2-9]\d|1[1-9]|\d{3,})% to Lightning Resistance"
```

**Boots:任何鞋(不挑底子)**

要同时满足:#% increased Movement Speed(≥10,门槛 ≥10)。

繁中(19 字):

```
"增加.?\d{2,}%.?移動速度"
```

英文(28 字):

```
"\d{2,}% increased Movement"
```

**Flask 1:優質生命藥劑(Grand Life Flask)、巨型生命藥劑(Giant Life Flask)**

底子需求等级 16–23(说明书 0.5.5.10 数据,1.0 可能不同)。要同时满足:底子是上面之一;#% increased Recovery rate(≥41,门槛 T6) 或 #% Chance to gain a charge when you kill an enemy(≥21,门槛 T3)。

繁中(86 字):

```
"優質生命藥劑|巨型生命藥劑" "增加.?([5-9]\d|4[1-9]|\d{3,})%.?恢復率|時有.?([3-9]\d|2[1-9]|\d{3,})%.?機率獲得"
```

英文(121 字):

```
"Grand Life Flask|Giant Life Flask" "([5-9]\d|4[1-9]|\d{3,})% increased Recovery|([3-9]\d|2[1-9]|\d{3,})% Chance to gain"
```

**Flask 2:優質魔力藥劑(Grand Mana Flask)、巨型魔力藥劑(Giant Mana Flask)**

底子需求等级 16–23(说明书 0.5.5.10 数据,1.0 可能不同)。要同时满足:底子是上面之一;#% increased Amount Recovered(≥41,门槛 T8) 或 Gains # Charges per Second(≥9,门槛 T3)。

繁中(70 字):

```
"優質魔力藥劑|巨型魔力藥劑" "增加.?([5-9]\d|4[1-9]|\d{3,})%.?恢復量|獲得.?(9|\d{2,}).?充能"
```

英文(104 字):

```
"Grand Mana Flask|Giant Mana Flask" "([5-9]\d|4[1-9]|\d{3,})% increased Amount|Gains (9|\d{2,}) Charges"
```

**Gloves / Ring 1 / Ring 2:任何手套 / 戒指(不挑底子)**

要同时满足:Adds # to # Physical Damage to Attacks(第一个数 ≥2,门槛 T7)。

繁中(34 字):

```
"附加.?([2-9]|\d{2,}).?至.?\d+.?物理傷害"
```

英文(37 字):

```
"Adds ([2-9]|\d{2,}) to \d+ Physical"
```

**Weapon 1 / Weapon 2:剝皮刀(Skinning Knife)**

底子需求等级 16(说明书 0.5.5.10 数据,1.0 可能不同)。要同时满足:底子是上面之一;Adds # to # Physical Damage(第一个数 ≥6,门槛 T7)。

繁中(40 字):

```
"剝皮刀" "附加.?([6-9]|\d{2,}).?至.?\d+.?物理傷害"
```

英文(54 字):

```
"Skinning Knife" "Adds ([6-9]|\d{2,}) to \d+ Physical"
```

## 换装点 3:第 3–4 章(27–33 级起)

### 全品类合并版

只有一段,命中下面任一条就亮:# to Level of all Melee Skills(≥1,门槛 ≥1)(Amulet);# to maximum Life(≥40,门槛 ≥40)(Amulet / Belt / Body Armour / Helmet);#% increased Movement Speed(≥10,门槛 ≥10)(Boots);Adds # to # Physical Damage to Attacks(第一个数 ≥2,门槛 T7)(Gloves / Ring 1 / Ring 2);#% increased Physical Damage(≥50,门槛 ≥50)(Weapon 1 / Weapon 2);底子是 高階生命藥劑(Colossal Life Flask)、巨大生命藥劑(Gargantuan Life Flask)(Flask 1);底子是 高階魔力藥劑(Colossal Mana Flask)、巨大魔力藥劑(Gargantuan Mana Flask)(Flask 2)。

繁中(136 字):

```
"近戰技能的等級.?\+?\d+|([4-9]\d|\d{3,}).?最大生命|增加.?\d{2,}%.?移動速度|附加.?([2-9]|\d{2,}).?至.?\d+.?物理傷害|增加.?([5-9]\d|\d{3,})%.?物理傷害|(高階|巨大)(生命|魔力)藥劑"
```

英文(209 字):

```
"\d+ to Level of all Melee Skills|([4-9]\d|\d{3,}) to maximum Life|\d{2,}% increased Movement|Adds ([2-9]|\d{2,}) to \d+ Physical|([5-9]\d|\d{3,})% increased Physical|(Colossal |Gargantuan )(Life |Mana )Flask"
```

### 各部位严格版

**Amulet:任何项链(不挑底子)**

要同时满足:# to Level of all Melee Skills(≥1,门槛 ≥1) 或 # to maximum Life(≥40,门槛 ≥40)。

繁中(40 字):

```
"近戰技能的等級.?\+?\d+|([4-9]\d|\d{3,}).?最大生命"
```

英文(67 字):

```
"\d+ to Level of all Melee Skills|([4-9]\d|\d{3,}) to maximum Life"
```

**Belt / Body Armour / Helmet:任何腰带 / 胸甲 / 头盔(不挑底子)**

要同时满足:# to maximum Life(≥40,门槛 ≥40);#% to Fire Resistance(≥16,门槛 ≥16) 或 #% to Cold Resistance(≥16,门槛 ≥16) 或 #% to Lightning Resistance(≥16,门槛 ≥16)。

繁中(119 字):

```
"([4-9]\d|\d{3,}).?最大生命" "([2-9]\d|1[6-9]|\d{3,})%.?火焰抗性|([2-9]\d|1[6-9]|\d{3,})%.?冰冷抗性|([2-9]\d|1[6-9]|\d{3,})%.?閃電抗性"
```

英文(173 字):

```
"([4-9]\d|\d{3,}) to maximum Life" "([2-9]\d|1[6-9]|\d{3,})% to Fire Resistance|([2-9]\d|1[6-9]|\d{3,})% to Cold Resistance|([2-9]\d|1[6-9]|\d{3,})% to Lightning Resistance"
```

**Boots:任何鞋(不挑底子)**

要同时满足:#% increased Movement Speed(≥10,门槛 ≥10)。

繁中(19 字):

```
"增加.?\d{2,}%.?移動速度"
```

英文(28 字):

```
"\d{2,}% increased Movement"
```

**Flask 1:高階生命藥劑(Colossal Life Flask)、巨大生命藥劑(Gargantuan Life Flask)**

底子需求等级 30–40(说明书 0.5.5.10 数据,1.0 可能不同)。要同时满足:底子是上面之一;#% increased Recovery rate(≥41,门槛 T6) 或 #% Chance to gain a charge when you kill an enemy(≥21,门槛 T3)。

繁中(86 字):

```
"高階生命藥劑|巨大生命藥劑" "增加.?([5-9]\d|4[1-9]|\d{3,})%.?恢復率|時有.?([3-9]\d|2[1-9]|\d{3,})%.?機率獲得"
```

英文(129 字):

```
"Colossal Life Flask|Gargantuan Life Flask" "([5-9]\d|4[1-9]|\d{3,})% increased Recovery|([3-9]\d|2[1-9]|\d{3,})% Chance to gain"
```

**Flask 2:高階魔力藥劑(Colossal Mana Flask)、巨大魔力藥劑(Gargantuan Mana Flask)**

底子需求等级 30–40(说明书 0.5.5.10 数据,1.0 可能不同)。要同时满足:底子是上面之一;#% increased Amount Recovered(≥41,门槛 T8) 或 Gains # Charges per Second(≥9,门槛 T3)。

繁中(70 字):

```
"高階魔力藥劑|巨大魔力藥劑" "增加.?([5-9]\d|4[1-9]|\d{3,})%.?恢復量|獲得.?(9|\d{2,}).?充能"
```

英文(112 字):

```
"Colossal Mana Flask|Gargantuan Mana Flask" "([5-9]\d|4[1-9]|\d{3,})% increased Amount|Gains (9|\d{2,}) Charges"
```

**Gloves / Ring 1 / Ring 2:任何手套 / 戒指(不挑底子)**

要同时满足:Adds # to # Physical Damage to Attacks(第一个数 ≥2,门槛 T7)。

繁中(34 字):

```
"附加.?([2-9]|\d{2,}).?至.?\d+.?物理傷害"
```

英文(37 字):

```
"Adds ([2-9]|\d{2,}) to \d+ Physical"
```

**Weapon 1 / Weapon 2:紋刻小刀(Engraved Knife)、黑曜石匕首(Obsidian Dagger)**

底子需求等级 27–33(说明书 0.5.5.10 数据,1.0 可能不同)。要同时满足:底子是上面之一;#% increased Physical Damage(≥50,门槛 ≥50);Adds # to # Physical Damage(第一个数 ≥6,门槛 T7)。

繁中(77 字):

```
"紋刻小刀|黑曜石匕首" "增加.?([5-9]\d|\d{3,})%.?物理傷害" "附加.?([6-9]|\d{2,}).?至.?\d+.?物理傷害"
```

英文(109 字):

```
"Engraved Knife|Obsidian Dagger" "([5-9]\d|\d{3,})% increased Physical" "Adds ([6-9]|\d{2,}) to \d+ Physical"
```

## 换装点 4:进图前(约 54–65 级)

### 全品类合并版

只有一段,命中下面任一条就亮:# to Level of all Melee Skills(≥1,门槛 ≥1)(Amulet);# to maximum Life(≥60,门槛 ≥60)(Amulet / Belt / Body Armour / Helmet);#% increased Movement Speed(≥20,门槛 ≥20)(Boots);Adds # to # Physical Damage to Attacks(第一个数 ≥2,门槛 T7)(Gloves / Ring 1 / Ring 2);#% increased Physical Damage(≥75,门槛 ≥75)(Weapon 1 / Weapon 2);底子是 卓越生命藥劑(Transcendent Life Flask)、終極生命藥劑(Ultimate Life Flask)(Flask 1);底子是 卓越魔力藥劑(Transcendent Mana Flask)、終極魔力藥劑(Ultimate Mana Flask)(Flask 2)。

繁中(153 字):

```
"近戰技能的等級.?\+?\d+|([6-9]\d|\d{3,}).?最大生命|增加.?([2-9]\d|\d{3,})%.?移動速度|附加.?([2-9]|\d{2,}).?至.?\d+.?物理傷害|增加.?([8-9]\d|7[5-9]|\d{3,})%.?物理傷害|(卓越|終極)(生命|魔力)藥劑"
```

英文(228 字):

```
"\d+ to Level of all Melee Skills|([6-9]\d|\d{3,}) to maximum Life|([2-9]\d|\d{3,})% increased Movement|Adds ([2-9]|\d{2,}) to \d+ Physical|([8-9]\d|7[5-9]|\d{3,})% increased Physical|(Transcendent |Ultimate )(Life |Mana )Flask"
```

### 各部位严格版

**Amulet:任何项链(不挑底子)**

要同时满足:# to Level of all Melee Skills(≥1,门槛 ≥1) 或 # to maximum Life(≥60,门槛 ≥60)。

繁中(40 字):

```
"近戰技能的等級.?\+?\d+|([6-9]\d|\d{3,}).?最大生命"
```

英文(67 字):

```
"\d+ to Level of all Melee Skills|([6-9]\d|\d{3,}) to maximum Life"
```

**Belt / Body Armour / Helmet:任何腰带 / 胸甲 / 头盔(不挑底子)**

要同时满足:# to maximum Life(≥60,门槛 ≥60);#% to Fire Resistance(≥20,门槛 ≥20) 或 #% to Cold Resistance(≥20,门槛 ≥20) 或 #% to Lightning Resistance(≥20,门槛 ≥20)。

繁中(98 字):

```
"([6-9]\d|\d{3,}).?最大生命" "([2-9]\d|\d{3,})%.?火焰抗性|([2-9]\d|\d{3,})%.?冰冷抗性|([2-9]\d|\d{3,})%.?閃電抗性"
```

英文(152 字):

```
"([6-9]\d|\d{3,}) to maximum Life" "([2-9]\d|\d{3,})% to Fire Resistance|([2-9]\d|\d{3,})% to Cold Resistance|([2-9]\d|\d{3,})% to Lightning Resistance"
```

**Boots:任何鞋(不挑底子)**

要同时满足:#% increased Movement Speed(≥20,门槛 ≥20)。

繁中(29 字):

```
"增加.?([2-9]\d|\d{3,})%.?移動速度"
```

英文(38 字):

```
"([2-9]\d|\d{3,})% increased Movement"
```

**Flask 1:卓越生命藥劑(Transcendent Life Flask)、終極生命藥劑(Ultimate Life Flask)**

底子需求等级 50–60(说明书 0.5.5.10 数据,1.0 可能不同)。要同时满足:底子是上面之一;#% increased Recovery rate(≥41,门槛 T6) 或 #% Chance to gain a charge when you kill an enemy(≥21,门槛 T3)。

繁中(86 字):

```
"卓越生命藥劑|終極生命藥劑" "增加.?([5-9]\d|4[1-9]|\d{3,})%.?恢復率|時有.?([3-9]\d|2[1-9]|\d{3,})%.?機率獲得"
```

英文(131 字):

```
"Transcendent Life Flask|Ultimate Life Flask" "([5-9]\d|4[1-9]|\d{3,})% increased Recovery|([3-9]\d|2[1-9]|\d{3,})% Chance to gain"
```

**Flask 2:卓越魔力藥劑(Transcendent Mana Flask)、終極魔力藥劑(Ultimate Mana Flask)**

底子需求等级 50–60(说明书 0.5.5.10 数据,1.0 可能不同)。要同时满足:底子是上面之一;#% increased Amount Recovered(≥41,门槛 T8) 或 Gains # Charges per Second(≥9,门槛 T3)。

繁中(70 字):

```
"卓越魔力藥劑|終極魔力藥劑" "增加.?([5-9]\d|4[1-9]|\d{3,})%.?恢復量|獲得.?(9|\d{2,}).?充能"
```

英文(114 字):

```
"Transcendent Mana Flask|Ultimate Mana Flask" "([5-9]\d|4[1-9]|\d{3,})% increased Amount|Gains (9|\d{2,}) Charges"
```

**Gloves:任何手套(不挑底子)**

要同时满足:Adds # to # Physical Damage to Attacks(第一个数 ≥2,门槛 T7);#% increased Attack Speed(≥5,门槛 ≥5) 或 # to maximum Life(≥50,门槛 ≥50)。

繁中(85 字):

```
"附加.?([2-9]|\d{2,}).?至.?\d+.?物理傷害" "增加.?([5-9]|\d{2,})%.?攻擊速度|([5-9]\d|\d{3,}).?最大生命"
```

英文(105 字):

```
"Adds ([2-9]|\d{2,}) to \d+ Physical" "([5-9]|\d{2,})% increased Attack|([5-9]\d|\d{3,}) to maximum Life"
```

**Ring 1 / Ring 2:任何戒指(不挑底子)**

要同时满足:Adds # to # Physical Damage to Attacks(第一个数 ≥2,门槛 T7);# to maximum Life(≥50,门槛 ≥50);#% to Fire Resistance(≥20,门槛 ≥20) 或 #% to Cold Resistance(≥20,门槛 ≥20) 或 #% to Lightning Resistance(≥20,门槛 ≥20)。

繁中(133 字):

```
"附加.?([2-9]|\d{2,}).?至.?\d+.?物理傷害" "([5-9]\d|\d{3,}).?最大生命" "([2-9]\d|\d{3,})%.?火焰抗性|([2-9]\d|\d{3,})%.?冰冷抗性|([2-9]\d|\d{3,})%.?閃電抗性"
```

英文(190 字):

```
"Adds ([2-9]|\d{2,}) to \d+ Physical" "([5-9]\d|\d{3,}) to maximum Life" "([2-9]\d|\d{3,})% to Fire Resistance|([2-9]\d|\d{3,})% to Cold Resistance|([2-9]\d|\d{3,})% to Lightning Resistance"
```

**Weapon 1 / Weapon 2:格擋匕首(Parrying Dagger)**

底子需求等级 52(说明书 0.5.5.10 数据,1.0 可能不同)。要同时满足:底子是上面之一;#% increased Physical Damage(≥75,门槛 ≥75);Adds # to # Physical Damage(第一个数 ≥6,门槛 T7)。

繁中(78 字):

```
"格擋匕首" "增加.?([8-9]\d|7[5-9]|\d{3,})%.?物理傷害" "附加.?([6-9]|\d{2,}).?至.?\d+.?物理傷害"
```

英文(101 字):

```
"Parrying Dagger" "([8-9]\d|7[5-9]|\d{3,})% increased Physical" "Adds ([6-9]|\d{2,}) to \d+ Physical"
```

## 匕首合并版(不知道在哪个换装点时用)

任何一个换装点的匕首底子,并且带下面任一条词条:Adds # to # Physical Damage(有就行,门槛 T9);#% increased Physical Damage(≥50,门槛 ≥50)。比严格版宽,会多亮一些。

繁中(83 字):

```
"巫婆小刀|簡易匕首|剝皮刀|紋刻小刀|黑曜石匕首|格擋匕首" "附加.?\d+.?至.?\d+.?物理傷害|增加.?([5-9]\d|\d{3,})%.?物理傷害"
```

英文(153 字):

```
"Crone Knife|Simple Dagger|Skinning Knife|Engraved Knife|Obsidian Dagger|Parrying Dagger" "Adds \d+ to \d+ Physical|([5-9]\d|\d{3,})% increased Physical"
```

## 门槛表没写的、拿不准的

- Phantom Kris(49 级)、Charged Dirk(58 级):说明书数据还是 0.5.5,没有这两个 1.0 底子,校验不过。它们和第 3–4 章、进图前的匕首同门槛(KN-0094),价格看 dagger-* 模板。
- 匕首后缀“+1 to Shade Limit”(55 级,KN-0109):说明书的匕首词缀池里没有这条;而且只对暗影突袭路线有用,等选路后再加。
- 护符(Charm 1–3):知识库没有护符的门槛(KN-0098 只读了生命药剂),没写。
- 项链的精魂:小波排在近战技能等级之后(KN-0113),但说明书里精魂词缀挂两个交易编号,门槛表暂不支持,没写进项链。
- 生命药剂的“即时回复比例”(Fubgun 首选,KN-0039)同样挂两个交易编号,写不进;生命药剂先用作者角色上的回复速度和击杀回充(KN-0098)。
- 魔力药剂的底子等级取自说明书 0.5.5(和生命药剂同一档),知识库只核过生命药剂的等级(KN-0098)。
- 防具走护甲系还是闪避系两派相反(KN-0069),所以头、胸、手、鞋都不挑底子;你定了再改成具体底子。
- 鞋子在第 3–4 章、防具和项链的生命抗性数、进图前手套的生命数,知识库没给数,是我按“换装点开始等级能出的最高档”定的(推算)。
- 说明书底子和分档是 0.5.5.10 的数据,1.0 可能不同;繁中写法来自 EE2 v0.16.5(开服前)。

## 在游戏里核对(核完告诉我结果,我改知识库和生成器)

1. 1.0 的 NPC 商店搜索框认不认正则:把当前换装点的“全品类合并版”整行粘进去,带移速的鞋、带攻击附加物理的戒指手套应该发亮(KN-0005 还没在 1.0 核对)。
2. 同一段里的 | 是不是“任一”:合并版只有一段,鞋、戒指、药剂应该各自都能亮;如果什么都不亮或只亮一类,告诉我。
3. 几段引号之间的空格是不是“都要满足”:换装点 3 匕首那条要求底子对、物理伤害提高够、附加物理也够,三样缺一样就不该亮。如果只满足一样也亮了,说明空格是“任一”,告诉我。
4. 搜索框长度上限:最长的一条有 228 字。粘进去后看框里是不是整条都在;被截断的话告诉我截在第几个字(资料有 50 / 250 两说)。
5. 繁中字面:在商店里对物品按 Ctrl+C,看是不是“附加 X 至 Y 物理傷害”“攻擊附加 X 至 Y 物理傷害”“增加 N% 物理傷害”“增加 N% 移動速度”“+N 最大生命”“+N% 火焰抗性”“全部近戰技能的等級 +1”。不一样的话把复制出来的那一行发给我。
6. 底子繁中名:匕首(巫婆小刀、簡易匕首、剝皮刀、紋刻小刀、黑曜石匕首、格擋匕首)和药剂(中型 / 良質 / 優質 / 巨型 / 高階 / 巨大 / 卓越 / 終極 生命藥劑、魔力藥劑)和游戏里一致吗。
7. 第一章的戒指那条会让所有鍛鐵戒指(Iron Ring)都亮,因为它底子自带攻击附加物理;如果嫌吵告诉我,我改成第一个数 ≥2。

说明:附加伤害按“附加 X 至 Y”里的 X 算门槛,所以同一个 X 的低一档也会亮,影响很小。依据:商店可粘正则 KN-0005(可能过期)、繁中客户端要换中文词 KN-0017(可能过期)、攻略商店正则写法 KN-0041 / KN-0083。

