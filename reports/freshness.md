# 数据新鲜度

- 检查时间:2026-12-28T08:06Z(在 GitHub Actions 上跑;登记表 data/ref/sources.yaml,程序 poe2radar/freshness.py)
- 结果:落后 3 个、等上游 2 个、最新 8 个

## 要处理

- **说明书里的交易网站编号**(落后):我们 ae45b679fe4e,上游 63440cd0b69e。
  - 怎么办:交易网站元数据变了(Mac 每轮刷新 data/ref),按 docs/book/维护.md 刷新说明书。
- **NeverSink 基础过滤器**(落后):我们 1.0.3,上游 1.0.3a。
  - 怎么办:neversink-watch 会自动开 bot/neversink-<版本> 分支和 PR;审核白装底子增减后合并。没开就从该分支开 PR(AGENTS.md 第 4 条)。
- **Mac 模拟引擎 pob4agents**(落后):我们 0.2.19,上游 0.3.0。
  - 怎么办:在 Mac 上按 mac/README.md「模拟引擎 pob4agents 升级」装新版(先验签名和 SHA256), 装在 ~/.local/share/pob4agents2;然后把这里的 current 和下面 pob2-engine 的 current 改成新版本。

## 等上游

- **说明书底子/词缀/宝石(RePoE)**:我们 1.0.1.2.2,上游 1.0.1.2.2。RePoE 的词条翻译已恢复,但把本地词缀指到了全局交易编号(“#% increased Armour (Local)”→“#% increased Armour”等 177 条), 所以说明书的交易编号继续用过渡做法(PoB2 dev 英文词条表按文字匹配,scripts/book_interim)。
- **Mac 模拟引擎里的 PoB2 数据(dev 提交)**:我们 3d6df1a6,上游 cce19dded62c。上游比我们多 140 个提交。PoB2 dev 有新提交,但 Mac 引擎是 pob4agents 发布包里的 PoB2 快照,要等 pob4agents 出新版再升级(上面 pob4agents 那条会先变成“落后”)。

## 最新

| 数据 | 我们 | 上游 |
|---|---|---|
| 游戏版本(含热修号) | 1.0.1 Hotfix 5 | 1.0.1 Hotfix 5 |
| 说明书过渡做法用的 PoB2 词条表 | 7d50c53db7b3 | 7d50c53db7b3 |
| 说明书词缀权重(Craft of Exile) | 1797218034 | 1797218034 |
| 说明书繁中名称(Exiled Exchange 2) | v1.0.104 | v1.0.104 |
| 繁中识别对照表(查价、商店/仓库正则) | a025aebee21c | v1.0.104 |
| 交易网站元数据(items/stats/filters/leagues/static) | 2026-12-27T14:06Z(18 小时前) | ≤30 小时 |
| poe.ninja 价格快照 | 2026-12-28T08:05Z(0 小时前) | ≤9 小时 |
| 暗影天赋树数据(伤害模型用) | c03a9d305b81 | c03a9d305b81 |

