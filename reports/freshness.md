# 数据新鲜度

- 检查时间:2026-12-19T22:35Z(在 GitHub Actions 上跑;登记表 data/ref/sources.yaml,程序 poe2radar/freshness.py)
- 结果:落后 8 个、等上游 1 个、最新 4 个

## 要处理

- **游戏版本(含热修号)**(落后):我们 1.0.0b Hotfix 2,上游 1.0.0c Hotfix 5。各上游:poepatchnotes.com 1.0.0c Hotfix 5;poe2k.com 1.0.0c Hotfix 5。
  - 怎么办:读官方补丁说明,改 data/ref/game_version.json:version 写三段(热修不升三段号),patch 写完整热修号 (如“1.0.0 Hotfix 5”);补丁改到数值的,把相关 KN 标“可能过期”。三段号变了,摘要的知识库版本落后提醒会自动列出要复核的条目。
- **说明书底子/词缀/宝石(RePoE)**(落后):我们 1.0.0.5.2,上游 1.0.0.5.3。过渡中:RePoE 1.0 的词条翻译导出是空的,说明书的交易编号改用 PoB2 dev 的 1.0 英文词条表按文字匹配,对不上的才用 0.5.5.10 表(scripts/book_interim)。
  - 怎么办:按 scripts/book_interim/README.md 的过渡做法刷新说明书(退役后改回 python -m poe2radar.book refresh),开 duet/book-<日期> PR。
- **说明书过渡做法用的 PoB2 词条表**(落后):我们 8b7f8153c5a6,上游 e9ff859f941d。
  - 怎么办:PoB2 dev 的主词条表变了:把 scripts/book_interim/README.md 第 2 步钉的提交换成 dev 最新,按过渡做法重新生成说明书, 看“无交易编号的词缀”数有没有下降;然后把这里的 current 改成新文件的 sha256(钉在 868135a 时的值见 git 历史)。
- **繁中识别对照表(查价、商店/仓库正则)**(落后):我们 dc2a099b925d,上游 v1.0.104。
  - 怎么办:python -m poe2radar.zhdata --commit <上游新标签的提交号>(顺手改 zhdata.py 的 EE2_COMMIT),再跑 pytest 和 python -m poe2radar.shopregex。
- **说明书里的交易网站编号**(落后):我们 667a34877d48,上游 a04bde043c8b。
  - 怎么办:交易网站元数据变了(Mac 每轮刷新 data/ref),按 docs/book/维护.md 刷新说明书。
- **交易网站元数据(items/stats/filters/leagues/static)**(落后):我们 2026-12-18T08:06Z(38 小时前),上游 ≤30 小时。
  - 怎么办:Mac 每轮(约 10:05/16:05/22:05)自动跑 python -m poe2radar.refdata;超时说明 Mac 没跑或刷新失败,看 Mac 上 state/logs/daily-*.log。
- **Mac 模拟引擎 pob4agents**(落后):我们 0.2.19,上游 0.2.22。
  - 怎么办:在 Mac 上按 mac/README.md「模拟引擎 pob4agents 升级」装新版(先验签名和 SHA256), 装在 ~/.local/share/pob4agents2;然后把这里的 current 和下面 pob2-engine 的 current 改成新版本。
- **暗影天赋树数据(伤害模型用)**(落后):我们 95be1a7d4014,上游 62ee342dcd7d。
  - 怎么办:从 PoB2 dev 新的 src/TreeData/1_0/tree.lua 重新生成 research/data/shadow_passive_tree_1_0.json(_meta 写新提交号), 重跑 research/assassin_dmg_model.py 看结论变没变,再把这里的 current 改成新文件的 sha256。

## 等上游

- **Mac 模拟引擎里的 PoB2 数据(dev 提交)**:我们 3d6df1a6,上游 a88756563536。上游比我们多 34 个提交。PoB2 dev 有新提交,但 Mac 引擎是 pob4agents 发布包里的 PoB2 快照,要等 pob4agents 出新版再升级(上面 pob4agents 那条会先变成“落后”)。

## 最新

| 数据 | 我们 | 上游 |
|---|---|---|
| 说明书词缀权重(Craft of Exile) | 1797218034 | 1797218034 |
| 说明书繁中名称(Exiled Exchange 2) | v1.0.104 | v1.0.104 |
| poe.ninja 价格快照 | 2026-12-19T19:06Z(3 小时前) | ≤9 小时 |
| NeverSink 基础过滤器 | 1.0.1a | 1.0.1a |

