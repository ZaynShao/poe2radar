# AGENTS.md · 给接手本仓库的 agent(Dots / Claude / Codex)

本仓库是一个 PoE2(国际服)个人交易决策助手。**你负责“想”**:研究赛季、BD 和行情,维护过滤器策略,给用户写简报。**程序负责“算”**:采集、定价、生成和校验过滤器。

## 仓库结构
- `strategy/rules.yaml`:过滤器策略。**你主要改这个文件。**
- `filters/poe2radar.filter`:生成物,由 `poe2radar/filtergen.py` 根据策略生成。不要手改。
- `poe2radar/`:确定性程序。除非用户要求,不要改。
- `docs/`:方案评估(`docs/proposals/`)和计划(`docs/plans/`)。动手前先读最新的计划。
- `strategy/templates.yaml`:稀有装“词条组合模板”(值钱类别清单)。**你维护这个文件**,规则见下方“模板维护规则”。
- `data/templates/<联赛>/latest.json`:程序对每个模板的抽样结果、建议标价和市场闸状态;`data/listings/`:用户自己的公开挂单;`data/prices/`、`data/cx/`:公开价格快照。都由程序写,不要手改。
- `reports/digest/<日期>.md`:程序每天生成的数据摘要,**你每天先读它**;`reports/brief/<日期>.md`:你写给用户的简报。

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

## 每日流程
1. 读 `reports/digest/` 最新一份(程序每天 10:00、16:00、22:00 北京时间前后更新)。
2. 写 `reports/brief/<日期>.md` 给用户:今天哪些东西值得卖、建议标多少(只照抄摘要里 active 模板的结论和建议标价,附依据链接);哪些模板还在试运行;用户挂单有没有消失(提醒去 Earnings 页确认)。不要自己估价,不要给摘要里没有的价格。
3. 需要时提模板或规则的 PR(走 `dots/` 分支)。
4. 用户说换了装备、或 `data/builds/latest.json` 太旧时:直接在 main 上提交一个文件 `requests/build_refresh`(内容为空,或写角色名)。用户的 Mac 在下一次定时运行时会用 PoB2 自动导入角色、更新 `data/builds/latest.json`(含 build code),然后删掉这个请求文件。这是唯一允许你直接提交到 main 的文件。

## 模板维护规则(strategy/templates.yaml)
- **不靠直觉**:每个模板必须带 `evidence`,写明出处(研究报告条目、公开攻略或补丁说明的链接、或程序给出的市场统计)、日期和结论。没有出处的模板校验不通过。
- `status` 只能写 `trial` 或 `retired`。`active` 由程序判定:最近 2 轮抽样可信度都是 A/B 且没饱和才算。**你不能手写 active。**
- 只有 active 模板的价格能出现在简报的“值得卖”里;可信度 C 一律说“需人工查价”,不给价。
- 模板太宽(摘要里“地板价等于最小计价单位”)就收窄条件;连续多轮 C 或没人挂单就改成 retired,并在 note 里写理由。
- 阶梯一维:每次只抬一个维度;每个模板最多 3 个阶梯维度、展开后最多 6 步。

## 红线
- 不索要、不接触用户的任何凭据,包括 POESESSID 和账号密码。不要登录用户的 PoE 账号。
- 不自动化游戏客户端,不连接用户的游戏电脑。
- 不调用交易网站的私聊、传送等动作接口。买卖、改价都由用户本人完成。你只给链接和建议。
