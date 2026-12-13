# 数据新鲜度

- 检查时间:2026-12-13T23:12Z(在 GitHub Actions 上跑;登记表 data/ref/sources.yaml,程序 poe2radar/freshness.py)
- 结果:落后 7 个、等上游 2 个、最新 4 个

## 要处理

- **游戏版本(含热修号)**(落后):我们 1.0.0 Hotfix 6,上游 1.0.0 Hotfix 7。各上游:poepatchnotes.com 1.0.0 Hotfix 7;poe2k.com 1.0.0 Hotfix 7。
  - 怎么办:读官方补丁说明,改 data/ref/game_version.json:version 写三段(热修不升三段号),patch 写完整热修号 (如“1.0.0 Hotfix 5”);补丁改到数值的,把相关 KN 标“可能过期”。三段号变了,摘要的知识库版本落后提醒会自动列出要复核的条目。
- **说明书底子/词缀/宝石(RePoE)**(落后):我们 1.0.0.2.8,上游 1.0.0.3.3。过渡中:RePoE 1.0 的词条翻译导出是空的,说明书的交易编号改用 PoB2 dev 的 1.0 英文词条表按文字匹配,对不上的才用 0.5.5.10 表(scripts/book_interim)。
  - 怎么办:按 scripts/book_interim/README.md 的过渡做法刷新说明书(退役后改回 python -m poe2radar.book refresh),开 duet/book-<日期> PR。
- **说明书繁中名称(Exiled Exchange 2)**(落后):我们 v0.16.5,上游 v1.0.101。
  - 怎么办:按 docs/book/维护.md 刷新说明书(ee2 版本号随之更新)。
- **繁中识别对照表(查价、商店/仓库正则)**(落后):我们 ea5ef6ea9db8,上游 v1.0.101。
  - 怎么办:python -m poe2radar.zhdata --commit <上游新标签的提交号>(顺手改 zhdata.py 的 EE2_COMMIT),再跑 pytest 和 python -m poe2radar.shopregex。
- **说明书里的交易网站编号**(落后):我们 7b984ec1ccce,上游 bd9b284e84ab。
  - 怎么办:交易网站元数据变了(Mac 每轮刷新 data/ref),按 docs/book/维护.md 刷新说明书。
- **poe.ninja 价格快照**(落后):我们 2026-12-13T08:05Z(15 小时前),上游 ≤9 小时。
  - 怎么办:collect-prices 工作流(每 3 小时;Mac 每轮也会手动触发);超时看 GitHub Actions 页面 collect-prices 有没有跑、报什么错。
- **Mac 模拟引擎 pob4agents**(落后):我们 0.2.3,上游 0.2.6。
  - 怎么办:在 Mac 上按 nas/README.md「pob4agents 安装与升级」装新版(先验签名和 SHA256), 装在 ~/.local/share/pob4agents2;然后把这里的 current 和下面 pob2-engine 的 current 改成新版本。

## 等上游

- **说明书词缀权重(Craft of Exile)**:我们 1781640702,上游 1781640702。Craft of Exile 还停在 0.5(Forbidden Rites),没有 1.0 权重;说明书权重沿用 0.5,概率类结论要打折。
- **Mac 模拟引擎里的 PoB2 数据(dev 提交)**:我们 3a815eba,上游 868135ae474e。上游比我们多 7 个提交。PoB2 dev 有新提交,但 Mac 引擎是 pob4agents 发布包里的 PoB2 快照,要等 pob4agents 出新版再升级(上面 pob4agents 那条会先变成“落后”)。

## 最新

| 数据 | 我们 | 上游 |
|---|---|---|
| 说明书过渡做法用的 PoB2 词条表 | 8b7f8153c5a6 | 8b7f8153c5a6 |
| 交易网站元数据(items/stats/filters/leagues/static) | 2026-12-13T14:05Z(9 小时前) | ≤30 小时 |
| NeverSink 基础过滤器 | 1.0.0a | 1.0.0a |
| 暗影天赋树数据(伤害模型用) | 95be1a7d4014 | 95be1a7d4014 |

