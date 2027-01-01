# 数据新鲜度

- 检查时间:2027-01-01T02:06Z(在 GitHub Actions 上跑;登记表 data/ref/sources.yaml,程序 poe2radar/freshness.py)
- 结果:落后 8 个、等上游 1 个、最新 4 个

## 要处理

- **游戏版本(含热修号)**(落后):我们 1.0.1 Hotfix 5,上游 1.0.1 Hotfix 9。各上游:poepatchnotes.com 1.0.1 Hotfix 9;poe2k.com 读取失败(HTTPError: HTTP Error 403: Forbidden)。
  - 怎么办:读官方补丁说明,改 data/ref/game_version.json:version 写三段(热修不升三段号),patch 写完整热修号 (如“1.0.0 Hotfix 5”);补丁改到数值的,把相关 KN 标“可能过期”。三段号变了,摘要的知识库版本落后提醒会自动列出要复核的条目。
- **说明书底子/词缀/宝石(RePoE)**(落后):我们 1.0.1.2.2,上游 1.0.1.2.3。
  - 怎么办:按 scripts/book_interim/README.md 的过渡做法刷新说明书,开 duet/book-<日期> PR。 顺带看 RePoE 自带翻译里 local_physical_damage_reduction_rating_+% 的 explicit 编号: 变成带“(Local)”的 1062208444 才能退役过渡做法(原因见下面 waiting)。
- **说明书繁中名称(Exiled Exchange 2)**(落后):我们 v1.0.104,上游 v1.0.106。
  - 怎么办:仅更新繁中时用 scripts/book_interim/refresh_ee2_locale.py;其他数据更新见 docs/book/维护.md。
- **繁中识别对照表(查价、商店/仓库正则)**(落后):我们 a025aebee21c,上游 v1.0.106。
  - 怎么办:python -m poe2radar.zhdata --commit <上游新标签的提交号>(顺手改 zhdata.py 的 EE2_COMMIT),再跑 pytest 和 python -m poe2radar.shopregex。
- **说明书里的交易网站编号**(落后):我们 ae45b679fe4e,上游 8c152e4147ea。
  - 怎么办:交易网站元数据变了(Mac 每轮刷新 data/ref),按 docs/book/维护.md 刷新说明书。
- **NeverSink 基础过滤器**(落后):我们 1.0.3,上游 1.0.3a。
  - 怎么办:neversink-watch 会自动开 bot/neversink-<版本> 分支和 PR;审核白装底子增减后合并。没开就从该分支开 PR(AGENTS.md 第 4 条)。
- **Mac 模拟引擎 pob4agents**(落后):我们 0.2.19,上游 0.3.2。
  - 怎么办:在 Mac 上按 mac/README.md「模拟引擎 pob4agents 升级」装新版(先验签名和 SHA256), 装在 ~/.local/share/pob4agents2;然后把这里的 current 和下面 pob2-engine 的 current 改成新版本。
- **暗影天赋树数据(伤害模型用)**(落后):我们 c03a9d305b81,上游 d50d1f8d2e02。
  - 怎么办:下载 PoB2 dev 新的 src/TreeData/1_0/tree.lua,用 research/extract_shadow_tree.py 重新生成 research/data/shadow_passive_tree_1_0.json, 重跑 research/assassin_dmg_model.py 看结论变没变,再把这里的 current 改成新文件的 sha256。

## 等上游

- **Mac 模拟引擎里的 PoB2 数据(dev 提交)**:我们 3d6df1a6,上游 66a0eb82fc49。上游比我们多 171 个提交。PoB2 dev 有新提交,但 Mac 引擎是 pob4agents 发布包里的 PoB2 快照,要等 pob4agents 出新版再升级(上面 pob4agents 那条会先变成“落后”)。

## 最新

| 数据 | 我们 | 上游 |
|---|---|---|
| 说明书过渡做法用的 PoB2 词条表 | 7d50c53db7b3 | 7d50c53db7b3 |
| 说明书词缀权重(Craft of Exile) | 1797218034 | 1797218034 |
| 交易网站元数据(items/stats/filters/leagues/static) | 2026-12-31T14:05Z(12 小时前) | ≤30 小时 |
| poe.ninja 价格快照 | 2027-01-01T02:05Z(0 小时前) | ≤9 小时 |

