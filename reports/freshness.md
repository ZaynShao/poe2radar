# 数据新鲜度

- 检查时间:2026-12-13T14:05Z(在 GitHub Actions 上跑;登记表 data/ref/sources.yaml,程序 poe2radar/freshness.py)
- 结果:落后 4 个、无法判断 1 个、等上游 4 个、最新 4 个

## 要处理

- **游戏版本(含热修号)**(落后):我们 1.0.0 Hotfix 6,上游 1.0.0 Hotfix 7。各上游:poepatchnotes.com 1.0.0 Hotfix 7;poe2k.com 1.0.0 Hotfix 7。
  - 怎么办:读官方补丁说明,改 data/ref/game_version.json:version 写三段(热修不升三段号),patch 写完整热修号 (如“1.0.0 Hotfix 5”);补丁改到数值的,把相关 KN 标“可能过期”。三段号变了,摘要的知识库版本落后提醒会自动列出要复核的条目。
- **说明书底子/词缀/宝石(RePoE)**(落后):我们 1.0.0.2.8,上游 1.0.0.3.3。过渡中:RePoE 1.0 的词条翻译导出是空的,说明书的交易编号改用 PoB2 dev 的 1.0 英文词条表按文字匹配,对不上的才用 0.5.5.10 表(scripts/book_interim)。
  - 怎么办:按 scripts/book_interim/README.md 的过渡做法刷新说明书(退役后改回 python -m poe2radar.book refresh),开 duet/book-<日期> PR。
- **说明书里的交易网站编号**(落后):我们 7b984ec1ccce,上游 824aea478505。
  - 怎么办:交易网站元数据变了(Mac 每轮刷新 data/ref),按 docs/book/维护.md 刷新说明书。
- **Mac 模拟引擎 pob4agents**(落后):我们 0.2.3,上游 0.2.6。
  - 怎么办:在 Mac 上按 nas/README.md「pob4agents 安装与升级」装新版(先验签名和 SHA256), 装在 ~/.local/share/pob4agents2;然后把这里的 current 和下面 pob2-engine 的 current 改成新版本。
- **交易网站元数据(items/stats/filters/leagues/static)**(无法判断):我们 -,上游 ≤30 小时。原因:Mac 记录 data/ref/mac_facts.json 的 refdata_ok_at 还没有记录(Mac 下一轮跑完会写;一直没有说明 Mac 没在跑)。
  - 怎么办:Mac 每轮(约 10:05/16:05/22:05)自动跑 python -m poe2radar.refdata;超时说明 Mac 没跑或刷新失败,看 Mac 上 state/logs/daily-*.log。

## 等上游

- **说明书词缀权重(Craft of Exile)**:我们 1781640702,上游 1781640702(Forbidden Rites)。Craft of Exile 还停在 0.5(Forbidden Rites),没有 1.0 权重;说明书权重沿用 0.5,概率类结论要打折。
- **说明书繁中名称(Exiled Exchange 2)**:我们 v0.16.5,上游 v0.16.5。EE2 v0.16.5 是 1.0 开服当天(12-11)的版本,缺 1.0 新底子、大部分新宝石和幽影词缀;book_build.py 的繁中覆盖门槛临时放宽, EE2 出新版后刷新说明书并把门槛改回。
- **繁中识别对照表(查价、商店/仓库正则)**:我们 ea5ef6ea9db8,上游 v0.16.5。同上:EE2 还没出 1.0 后的版本,繁中商店正则暂时写不出幽影上限等 1.0 新词条。
- **Mac 模拟引擎里的 PoB2 数据(dev 提交)**:我们 3a815eba,上游 868135ae474e。上游比我们多 7 个提交。PoB2 dev 有新提交,但 Mac 引擎是 pob4agents 发布包里的 PoB2 快照,要等 pob4agents 出新版再升级(上面 pob4agents 那条会先变成“落后”)。

## 最新

| 数据 | 我们 | 上游 |
|---|---|---|
| 说明书过渡做法用的 PoB2 词条表 | 8b7f8153c5a6 | 8b7f8153c5a6 |
| poe.ninja 价格快照 | 2026-12-13T08:05Z(6 小时前) | ≤9 小时 |
| NeverSink 基础过滤器 | 1.0.0a | 1.0.0a |
| 暗影天赋树数据(伤害模型用) | 95be1a7d4014 | 95be1a7d4014 |

