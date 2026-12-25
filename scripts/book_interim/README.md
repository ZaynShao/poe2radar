# 说明书 1.0 过渡期刷新做法(2026-12-13)

`python -m poe2radar.book refresh` 现在跑不通 1.0,原因有两个:

1. RePoE 1.0 导出(1.0.0.2.4、1.0.0.2.8)的词条翻译文件 `stat_translations/*.json` 全是空的(English 和 trade_stats 都为空),说明书算不出交易网站编号。
2. Craft of Exile 还没有 1.0 数据(页面写着跟到 0.5「Forbidden Rites」),云端也连不上它。

过渡做法(Duet 在云端做过一次,2026-12-13):

```bash
# 1) RePoE 1.0:raw.githubusercontent.com/repoe-fork/poe2/master/data/ 下载
#    mods.json mods_by_base.json base_items.json skill_gems.json → vendor/book/repoe/
# 2) 词条翻译:英文取 PoB2 dev 的 1.0 词条表,钉在提交 cce19dded62c037ef570ebbcb7080dc18adb83cb
#    (2026-12-24;主词条表 sha256 登记在 data/ref/sources.yaml 的 pob2-statdesc):
#    raw.githubusercontent.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/<提交>/src/Data/StatDescriptions/*.lua
#    → 某个目录(只读的数据,脚本放别处)。
#    后备:RePoE 0.5.5.10 最后一次导出(repoe-fork/poe2 提交 1905f2a)的 data/stat_translations/stat_descriptions.json。
#    按文字与交易网站 1.0 写法唯一匹配;对不上或有歧义的才用 0.5 表,再不行用 1.0 词缀文字;
#    有歧义的不猜,写进报告:
python -I scripts/book_interim/sd_build.py <PoB StatDescriptions 目录> <0.5 stat_descriptions.json> \
    vendor/book/repoe/mods.json data/ref/stats.json vendor/book/repoe/stat_descriptions.json <报告.json>
# 3) EE2:raw.githubusercontent.com/Kvan7/Exiled-Exchange-2/<标签>/renderer/public/data/{en,cmn-Hant}/items.ndjson
#    → vendor/book/ee2/en_items.ndjson、zh_items.ndjson
# 4) CoE 权重:2026-12-18 起 Craft of Exile 已有 1.0 数据(页面 current_version 1.0.0,v=1797218034),直接下载:
curl -o vendor/book/coe/poec_data.json "https://www.craftofexile.com/json/poe2/main/poec_data.json?v=<版本>"
#    (CoE 没有 1.0 数据时的旧做法:从 0.5 最后一版说明书反推,
#     git show 47748dd:data/ref/book/mods.json > /tmp/book05_mods.json
#     python -I scripts/book_interim/coe_from_book.py /tmp/book05_mods.json vendor/book/coe/poec_data.json)
# 5) 生成(参数:repoe 版本、coe 版本、ee2 标签)
python scripts/book_interim/refresh_offline.py 1.0.1.2.2 1797218034 v1.0.104
```

2026-12-18 刷新(repoe 1.0.0.5.2、coe 1797218034、ee2 v1.0.104、PoB2 dev 18719539,主词条表 sha256 未变):
无交易编号的词缀 34/2044 → 29/2043;有权重的词缀 1234 → 1410(权重换成 CoE 1.0)。RePoE 翻译导出仍为空,过渡做法继续。

2026-12-13 第二版(换成 PoB2 词条表)的结果:无交易编号的词缀 125/2044 → 34/2044。
还对不上的:暗影刺客钱币 8 条(文字多行或交易网站没有)、护符持续时间 5 条(“#% increased Duration”交易网站有歧义)、
“#% more Spell Damage” 21 条(交易网站有 3 个同文字编号)。

2026-12-25 刷新(repoe 1.0.1.2.2、coe 1797218034、ee2 v1.0.104、PoB2 dev cce19dde,主词条表 sha256 7d50c53d…):
无交易编号的词缀 29/2043 → 29/2051;原有词缀里只有 AssassinCoinHulkingForm1 的编号变了(换成交易网站的专门编号)。
**试过退役,没退成**:RePoE 1.0.1 的翻译恢复了,`book refresh` 能跑通,无编号的词缀还降到 6 条,但它把本地词缀指到全局编号
(“#% increased Armour (Local)” 1062208444 → 2866361420 等,共 177 条;0.5.5.10 的翻译表也是这样),
`gear.py` 按这些编号对装备门槛,会对不上,所以继续用过渡做法。

什么时候退役:RePoE 导出的翻译把本地词缀指到带“(Local)”的编号后(Craft of Exile 1.0 数据 12-18 已有),回到 `python -m poe2radar.book refresh`,
删掉本目录,并把 `poe2radar/book_build.py` 里临时放宽的覆盖率门槛改回去。
