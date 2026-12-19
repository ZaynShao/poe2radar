# 仓库搜索正则 · Conquerors of Wraeclast

> 价格时间 2026-12-19T14:05:59Z(UTC)。只含已通过市场闸的模板;每档按建议标价(快卖价)分:S ≥5 Div、A ≥1 Div、B ≥0.1 Div、C ≥0.02 Div。

用法:整行复制(含引号)粘进仓库或商人窗口的搜索框,发亮的就是可能值钱的;再对它按 Ctrl+C、按查价键看具体价格。正则只是粗筛(每个档位只按一条关键词条),以热键查价为准。搜索框长度上限待实测,超过 250 字已拆成多行。

## A 档

```
"([4-9]\d|3[5-9]|\d{3,})%.?移動速度"
```

## B 档

```
"([2-9]|\d{2,}).?全部投射|([2-9]|\d{2,}).?全部法術|([4-9]\d|3[5-9]|\d{3,})%.?移動速度|([6-9]\d|5[0-9]|\d{3,})%.?物理傷害"
```
```
"物品等級: (9\d|8[2-9]|\d{3,})" "三相戒指|先祖頭冠|實用腰帶|惡毒長袍|日耀項鍊|海妖鱗手套|藍玉戒指|金光戒指|黃玉戒指"
```

## C 档

```
"([3-9]\d|2[5-9]|\d{3,})%.?移動速度"
```
```
"物品等級: (9\d|8[2-9]|\d{3,})" "捷足輕鞋|新月匕首|毀滅者之弓|紫晶戒指"
```
```
"物品等級: (9\d|8[1-9]|\d{3,})" "狂戰者之弓"
```

## 正则包含的模板档位

| 档 | 模板 | 档位 | 建议标价 |
|---|---|---|---|
| B | amulet-plus2-projectiles-res | 基础条件(正则按:explicit.stat_1202301673 ≥2) | 3C(同档 10/10 标 C) |
| B | amulet-plus2-spells-res | 基础条件(正则按:explicit.stat_124131830 ≥2) | 3C(同档 10/10 标 C) |
| C | base-amethyst-ring | 底子 | 2C(同档 10/10 标 C) |
| B | base-ancestral-tiara | 底子 | 7C(同档 10/10 标 C) |
| C | base-crescent-dagger | 底子 | 1C(同档 10/10 标 C) |
| C | base-daggerfoot-shoes | 底子 | 2C(同档 10/10 标 C) |
| B | base-gold-ring | 底子 | 15C(同档 9/10 标 C) |
| C | base-obliterator-bow | 底子 | 1C(同档 9/10 标 C) |
| B | base-prismatic-ring | 底子 | 3C(同档 10/10 标 C) |
| B | base-sapphire-ring | 底子 | 2C(同档 9/10 标 C) |
| B | base-sirenscale-gloves | 底子 | 2C(同档 10/10 标 C) |
| B | base-solar-amulet | 底子 | 7C(同档 7/10 标 C) |
| B | base-topaz-ring | 底子 | 3C(同档 8/10 标 C) |
| B | base-utility-belt | 底子 | 3C(同档 10/10 标 C) |
| B | base-vile-robe | 底子 | 3C(同档 10/10 标 C) |
| C | base-warmonger-bow | 底子 | 1C(同档 10/10 标 C) |
| B | boots-ms-res | 移速 ≥35(正则按:移速 ≥35) | 7C(同档 10/10 标 C) |
| C | boots-ms-res | 总生命 ≥70(正则按:移速 ≥25) | 2C(同档 10/10 标 C) |
| A | boots-ms35-life-res | 基础条件(正则按:移速 ≥35) | 3D(同档 10/10 标 D) |
| B | dagger-engraved-knife-phys | 基础条件(正则按:explicit.stat_1509134228 ≥50) | 3C(同档 9/10 标 C) |

## 正则表达不了的(请用热键查价)

- belt-ele-res-life:总元素抗 ≥70:条件都是合计值,单行正则表达不了

