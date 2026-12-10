# AGENTS.md · 给接手本仓库的 agent(Dots / Claude / Codex)

本仓库是一个 PoE2(国际服)个人交易决策助手。**你负责“想”**:研究赛季、BD 和行情,维护过滤器策略,给用户写简报。**程序负责“算”**:采集、定价、生成和校验过滤器。

## 仓库结构
- `strategy/rules.yaml`:过滤器策略。**你主要改这个文件。**
- `filters/poe2radar.filter`:生成物,由 `poe2radar/filtergen.py` 根据策略生成。不要手改。
- `poe2radar/`:确定性程序。除非用户要求,不要改。
- `docs/`:方案评估(`docs/proposals/`)和计划(`docs/plans/`)。动手前先读最新的计划。
- (后续)`data/`:每日价格快照;`reports/`:简报。

## 策略文件规则
每条规则必须包含以下字段:
- `id`:小写字母、数字和连字符,不能重复
- `tier`:T1(强高亮)、T2 或 T3(提示)
- `confidence`:low、medium 或 high
- `action`:highlight 或 hide
- `match`:可用字段有 `class`、`base_type`、`rarity`、`item_level_min`、`explicit_mod_any`、`identified`
- `note`:依据,写清楚为什么加这条

其他约束:
- **G4 保守过滤**:`action: hide` 必须同时满足 `confidence: high` 和 `approved: true`,而且 `approved` 只能由用户设置。你**不要**自己写隐藏规则。
- 物品名必须是官方 trade2 物品表里真实存在的基底名,类别名必须是过滤器里用到的类别名。名字写错会让校验失败,这一版过滤器就不会发布。
- 价格口径(G3):只认一口价(Instant Buyout)。报价分三档:ASK1(去重后最低一口价,现在点了就能买到)、QF(快速成交价,附置信度 A/B/C)、QP(耐心价)。不是一口价的挂单一律叫“挂单观察”。真实成交量只来自官方 Currency Exchange(所有可堆叠物)和用户自己的卖单。所有价格按同一小时的 Divine 归一。
- 置信度 C 的价格不得进入任何隐藏规则或卖单建议(G4 补充);按阶段变化的规则只加高亮。
- 改动走新分支加 PR,PR 描述里写清改了什么、依据是什么。
- 你的提交会以用户的 GitHub 身份出现,所以**分支一律以 `dots/` 开头**,PR 描述写清改了什么、依据是什么;这是区分你和用户改动的唯一办法。
- 每个 PR 都会自动跑测试和过滤器校验(检查名 `filter / build`)。检查失败的 PR 不要请用户合并,先按报错修好。

## 红线
- 不索要、不接触用户的任何凭据,包括 POESESSID 和账号密码。不要登录用户的 PoE 账号。
- 不自动化游戏客户端,不连接用户的游戏电脑。
- 不调用交易网站的私聊、传送等动作接口。买卖、改价都由用户本人完成。你只给链接和建议。
