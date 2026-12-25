# 开荒商店正则

> 按装备门槛表 strategy/gear_targets.yaml(updated 2026-12-25)自动生成,门槛表一改这里跟着变。繁中词条写法来自 EE2 v1.0.104(个别词条仍缺繁中;未逐条在游戏内核对),底子与分档来自说明书(RePoE 1.0.1.2.2)。

用法:整行复制(含引号)粘进 NPC 商店的搜索框,发亮的就是符合当前门槛的装备。繁中客户端用“繁中”那条,英文客户端用“英文”那条。每个换装点先给一条**全品类合并版**(一条扫全身:任一条命中就亮,比严格版宽),再给**各部位严格版**(底子和每条门槛都要满足)。

**全部未经游戏核对**:1.0 商店框认不认正则、空格是不是“都要满足”、| 是不是“任一”、长度上限、繁中实际字面,都还没在游戏里试过,核对清单在最后。

## 换装点 1:異界：現裝檔位優先，舊開荒數值僅作辨識下限

### 全品类合并版

只有一段,命中下面任一条就亮:# to Level of all Melee Skills(≥1,门槛 ≥1)(Amulet);# to maximum Life(≥60,门槛 ≥60)(Amulet / Body Armour / Helmet);#% increased Movement Speed(≥20,门槛 ≥20)(Boots);Adds # to # Physical Damage to Attacks(第一个数 ≥2,门槛 T7)(Gloves / Ring 1 / Ring 2);#% increased Physical Damage(≥85,门槛 T5)(Weapon 2 Swap);底子是 終極生命藥劑(Ultimate Life Flask)(Flask 1);底子是 終極魔力藥劑(Ultimate Mana Flask)(Flask 2)。

繁中(144 字):

```
"近戰技能的等級.?\+?\d+|([6-9]\d|\d{3,}).?最大生命|增加.?([2-9]\d|\d{3,})%.?移動速度|附加.?([2-9]|\d{2,}).?至.?\d+.?物理傷害|增加.?(9\d|8[5-9]|\d{3,})%.?物理傷害|終極(生命|魔力)藥劑"
```

英文(208 字):

```
"\d+ to Level of all Melee Skills|([6-9]\d|\d{3,}) to maximum Life|([2-9]\d|\d{3,})% increased Movement|Adds ([2-9]|\d{2,}) to \d+ Physical|(9\d|8[5-9]|\d{3,})% increased Physical|Ultimate (Life |Mana )Flask"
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

**Body Armour / Helmet:任何胸甲 / 头盔(不挑底子)**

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

**Flask 1:終極生命藥劑(Ultimate Life Flask)**

底子需求等级 60(说明书 1.0.1.2.2 数据)。要同时满足:底子是上面之一;#% increased Recovery rate(≥41,门槛 T6) 或 #% Chance to gain a charge when you kill an enemy(≥21,门槛 T3)。

繁中(79 字):

```
"終極生命藥劑" "增加.?([5-9]\d|4[1-9]|\d{3,})%.?恢復率|時有.?([3-9]\d|2[1-9]|\d{3,})%.?機率獲得"
```

英文(107 字):

```
"Ultimate Life Flask" "([5-9]\d|4[1-9]|\d{3,})% increased Recovery|([3-9]\d|2[1-9]|\d{3,})% Chance to gain"
```

**Flask 2:終極魔力藥劑(Ultimate Mana Flask)**

底子需求等级 60(说明书 1.0.1.2.2 数据)。要同时满足:底子是上面之一;#% increased Amount Recovered(≥41,门槛 T8) 或 Gains # Charges per Second(≥9,门槛 T3)。

繁中(63 字):

```
"終極魔力藥劑" "增加.?([5-9]\d|4[1-9]|\d{3,})%.?恢復量|獲得.?(9|\d{2,}).?充能"
```

英文(90 字):

```
"Ultimate Mana Flask" "([5-9]\d|4[1-9]|\d{3,})% increased Amount|Gains (9|\d{2,}) Charges"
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

**Weapon 2 Swap:穿甲匕首(Plate Piercer)、幻影曲刃(Phantom Kris)、靈體曲刃(Spectral Kris)**

底子需求等级 49–76(说明书 1.0.1.2.2 数据)。要同时满足:底子是上面之一;#% increased Physical Damage(≥85,门槛 T5);Adds # to # Physical Damage(第一个数 ≥6,门槛 T7)。

繁中(84 字):

```
"穿甲匕首|幻影曲刃|靈體曲刃" "增加.?(9\d|8[5-9]|\d{3,})%.?物理傷害" "附加.?([6-9]|\d{2,}).?至.?\d+.?物理傷害"
```

英文(122 字):

```
"Plate Piercer|Phantom Kris|Spectral Kris" "(9\d|8[5-9]|\d{3,})% increased Physical" "Adds ([6-9]|\d{2,}) to \d+ Physical"
```

## 匕首合并版(不知道在哪个换装点时用)

任何一个换装点的匕首底子,并且带下面任一条词条:#% increased Physical Damage(≥85,门槛 T5);Adds # to # Physical Damage(第一个数 ≥6,门槛 T7)。比严格版宽,会多亮一些。

繁中(82 字):

```
"穿甲匕首|幻影曲刃|靈體曲刃" "增加.?(9\d|8[5-9]|\d{3,})%.?物理傷害|附加.?([6-9]|\d{2,}).?至.?\d+.?物理傷害"
```

英文(120 字):

```
"Plate Piercer|Phantom Kris|Spectral Kris" "(9\d|8[5-9]|\d{3,})% increased Physical|Adds ([6-9]|\d{2,}) to \d+ Physical"
```

## 门槛表没写的、拿不准的

- 12-25 01:56 北京時間 90 級快照（data/builds/latest.json）：I 組雙 Honed Dagger（Victory Fang、Apocalypse Thirst），II 組 Falchion＋Sabre。匕首底材標記只表示機制候選（KN-0147），不代表更高輸出；副武器劍不參與匕首詞綴檔位比較。為保持現有測試，舊表暫以 Weapon 2 Swap 表示匕首類候選；並不是建議 II 組換匕首。待修正硬編碼的槽位測試後搬至 I 組。
- 12-25 04:05 北京時間 91 級快照：腰帶已換 Wrath Snare（Plate Belt），17% 右戒指效果（破裂詞條）、37% 冰抗、42% 電抗；左戒是 Grip of Kulemak（Abyssal Signet），右戒 Pandemonium Coil（Ruby Ring）2–52 閃電點傷、28% 電抗。夜刃及潛影突襲仍連處刑 III，但懦夫的遺產已卸下，不得假定常駐低血。梅吉諾德的力量泉源也是舊配置（KN-0137、KN-0141）。實際處刑觸發、傷害、榮耀循環及抗性須重新核對技能、品質和遊戲面板。
- 胸甲已換 Morior Invictus，項鏈已換 Portent Amulet（+30 精魂、授予 19 級黑暗斗篷）；不再以舊胸甲 +51、舊項鏈 +39 精魂計算。更換前核對實際清圖技能組的精魂需求、抗性與防禦，不因舊生命下限就判定升級。匕首額外幽影上限和元素詞條仍須先模擬，不設無依據的硬門檻（KN-0109、KN-0139）。

## 在游戏里核对(核完告诉我结果,我改知识库和生成器)

1. 1.0 的 NPC 商店搜索框认不认正则:把当前换装点的“全品类合并版”整行粘进去,带移速的鞋、带攻击附加物理的戒指手套应该发亮(KN-0005 还没在 1.0 核对)。
2. 同一段里的 | 是不是“任一”:合并版只有一段,鞋、戒指、药剂应该各自都能亮;如果什么都不亮或只亮一类,告诉我。
3. 几段引号之间的空格是不是“都要满足”:换装点 3 匕首那条要求底子对、物理伤害提高够、附加物理也够,三样缺一样就不该亮。如果只满足一样也亮了,说明空格是“任一”,告诉我。
4. 搜索框长度上限:最长的一条有 208 字。粘进去后看框里是不是整条都在;被截断的话告诉我截在第几个字(资料有 50 / 250 两说)。
5. 繁中字面:在商店里对物品按 Ctrl+C,看是不是“附加 X 至 Y 物理傷害”“攻擊附加 X 至 Y 物理傷害”“增加 N% 物理傷害”“增加 N% 移動速度”“+N 最大生命”“+N% 火焰抗性”“全部近戰技能的等級 +1”。不一样的话把复制出来的那一行发给我。
6. 底子繁中名:匕首(巫婆小刀、簡易匕首、剝皮刀、紋刻小刀、黑曜石匕首、格擋匕首)和药剂(中型 / 良質 / 優質 / 巨型 / 高階 / 巨大 / 卓越 / 終極 生命藥劑、魔力藥劑)和游戏里一致吗。
7. 第一章的戒指那条会让所有鍛鐵戒指(Iron Ring)都亮,因为它底子自带攻击附加物理;如果嫌吵告诉我,我改成第一个数 ≥2。

说明:附加伤害按“附加 X 至 Y”里的 X 算门槛,所以同一个 X 的低一档也会亮,影响很小。依据:商店可粘正则 KN-0005(可能过期)、繁中客户端要换中文词 KN-0017(可能过期)、攻略商店正则写法 KN-0041 / KN-0083。

