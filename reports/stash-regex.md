# 仓库搜索正则 · Conquerors of Wraeclast

> 价格时间 2026-12-30T08:05:56Z(UTC)。只含已通过市场闸的模板;每档按建议标价(快卖价)分:S ≥5 Div、A ≥1 Div、B ≥0.1 Div、C ≥0.02 Div。

用法:整行复制(含引号)粘进仓库或商人窗口的搜索框,发亮的就是可能值钱的;再对它按 Ctrl+C、按查价键看具体价格。正则只是粗筛(每个档位只按一条关键词条),以热键查价为准。搜索框长度上限待实测,超过 250 字已拆成多行。

## S 档

```
"([2-9]\d{2}|1[8-9]\d|17[0-9]|\d{4,})%.?物理傷害|技能的等級.{0,2}([3-9]|\d{2,})|技能的等級.{0,2}([4-9]|\d{2,})"
```

## A 档

```
"([2-9]\d{2}|1[6-9]\d|15[5-9]|\d{4,})%.?物理傷害|([3-9]|\d{2,}).?全部法術|([4-9]\d|3[5-9]|\d{3,})%.?移動速度|([4-9]|\d{2,}).?全部法術|技能的等級.{0,2}([5-9]|\d{2,})"
```

## B 档

```
"([2-9]\d{2}|1[6-9]\d|15[5-9]|\d{4,})%.?物理傷害|([4-9]\d|3[5-9]|\d{3,})%.?移動速度|([6-9]\d|5[0-9]|\d{3,})%.?物理傷害|技能的等級.{0,2}([5-9]|\d{2,})"
```
```
"物品等級: (9\d|8[2-9]|\d{3,})" "先祖頭冠|實用腰帶|帝金護身符|恆星項鍊|日耀項鍊|金光戒指"
```

## C 档

```
"([2-9]\d{2}|1[6-9]\d|15[5-9]|\d{4,})%.?物理傷害|([4-9]\d|3[5-9]|\d{3,})%.?移動速度|([4-9]|\d{2,}).?全部召喚"
```
```
"物品等級: (9\d|8[2-9]|\d{3,})" "儀式匕首|惡毒長袍|烏鋼鎧靴|蒼藍項鍊|血石項鍊|靈體曲刃|風暴匕首"
```
```
"物品等級: ([6-9]\d|5[0-9]|\d{3,})" "重革腰帶"
```
```
"物品等級: ([6-9]\d|5[4-9]|\d{3,})" "實用腰帶"
```

## 正则包含的模板档位

| 档 | 模板 | 档位 | 建议标价 |
|---|---|---|---|
| S | amulet-blue-melee-level | 基础条件(正则按:explicit.stat_9187492 ≥3) | 5D(同档 10/10 标 D) |
| A | amulet-blue-spell-level | 基础条件(正则按:explicit.stat_124131830 ≥3) | 2D(同档 10/10 标 D) |
| B | base-ancestral-tiara | 底子 | 3C(同档 10/10 标 C) |
| C | base-azure-amulet | 底子 | 20E(同档 1/10 标 E) |
| C | base-blacksteel-sabatons | 底子 | 30E(同档 6/10 标 E) |
| C | base-bloodstone-amulet | 底子 | 20E(同档 2/10 标 E) |
| B | base-gold-amulet | 底子 | 15C(同档 10/10 标 C) |
| B | base-gold-ring | 底子 | 20C(同档 10/10 标 C) |
| C | base-heavy-belt | 底子 | 20E(同档 6/10 标 E) |
| C | base-ritual-dagger | 底子 | 20E |
| B | base-solar-amulet | 底子 | 3C(同档 9/10 标 C) |
| C | base-spectral-kris | 底子 | 20E |
| B | base-stellar-amulet | 底子 | 3C(同档 10/10 标 C) |
| C | base-storm-dagger | 底子 | 20E |
| B | base-utility-belt | 底子 | 3C(同档 9/10 标 C) |
| C | base-utility-belt-chance | 底子 | 20E(同档 7/7 标 E) |
| C | base-vile-robe | 底子 | 2C(同档 10/10 标 C) |
| C | boots-daggerfoot-blue-ms35 | 基础条件(正则按:explicit.stat_2250533757 ≥35) | 2C(同档 7/10 标 C) |
| B | boots-ms35-life-res | 基础条件(正则按:移速 ≥35) | 10C(同档 5/10 标 C) |
| A | boots-sekhema-blue-ms35 | 基础条件(正则按:explicit.stat_2250533757 ≥35) | 1.5D(同档 7/10 标 D) |
| B | boots-tasalian-blue-ms35 | 基础条件(正则按:explicit.stat_2250533757 ≥35) | 10C(同档 7/10 标 C) |
| A | bow-blue-phys-pct | 基础条件(正则按:explicit.stat_1509134228 ≥155) | 1.5D(同档 10/10 标 D) |
| S | bow-blue-phys-pct | 增加≥170%物理傷害(正则按:explicit.stat_1509134228 ≥170) | 7D(同档 10/10 标 D) |
| B | dagger-blue-phys-pct | 基础条件(正则按:explicit.stat_1509134228 ≥155) | 20C(同档 7/10 标 C) |
| S | dagger-blue-phys-pct | 增加≥170%物理傷害(正则按:explicit.stat_1509134228 ≥170) | 5D(同档 10/10 标 D) |
| B | dagger-engraved-knife-phys | 基础条件(正则按:explicit.stat_1509134228 ≥50) | 7C(同档 10/10 标 C) |
| B | dagger-obsidian-dagger-phys | 基础条件(正则按:explicit.stat_1509134228 ≥50) | 5C(同档 9/10 标 C) |
| S | onemace-blue-melee-level | 基础条件(正则按:explicit.stat_9187492 ≥4) | 15D(同档 10/10 标 D) |
| C | onemace-blue-phys-pct | 基础条件(正则按:explicit.stat_1509134228 ≥155) | 1C(同档 10/10 标 C) |
| C | sceptre-blue-minion-level | 基础条件(正则按:explicit.stat_2162097452 ≥4) | 1C(同档 10/10 标 C) |
| A | staff-blue-spell-level | 基础条件(正则按:explicit.stat_124131830 ≥4) | 3D(同档 10/10 标 D) |
| A | twomace-blue-melee-level | 基础条件(正则按:explicit.stat_9187492 ≥5) | 2D(同档 10/10 标 D) |
| B | twosword-blue-melee-level | 基础条件(正则按:explicit.stat_9187492 ≥5) | 15C(同档 2/10 标 C) |
| B | twosword-blue-phys-pct | 基础条件(正则按:explicit.stat_1509134228 ≥155) | 15C(同档 1/10 标 C) |
| S | twosword-blue-phys-pct | 增加≥170%物理傷害(正则按:explicit.stat_1509134228 ≥170) | 5D(同档 10/10 标 D) |

## 正则表达不了的(请用热键查价)

- belt-ele-res-life:总元素抗 ≥70:条件都是合计值,单行正则表达不了
- ring-ele-res:总生命 ≥50:条件都是合计值,单行正则表达不了

