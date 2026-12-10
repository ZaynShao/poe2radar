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
- `tier`:T1(强高亮)、T2 或 T3(提示);分别按 S/A/B 档的强度显示
- `category`(可选):currency / fragment / socketable / unique / rare / gem / map,决定主色和小地图图标形状;不写时按稀有度和类别自动推断(暗金→unique,宝石→gem,其余→rare)。图例见 `reports/filter-legend.html`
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
4. 摘要里出现“上游更新”(NeverSink 发了新版)时:看 `bot/neversink-<版本>` 分支的 PR(没有就自己从该分支开),审核白装底子的增减是否合理,CI 通过后请用户合并;合并后把 `reports/neversink.md` 的状态改成“已处理”。
5. 用户说换了装备、或 `data/builds/latest.json` 太旧时:直接在 main 上提交一个文件 `requests/build_refresh`(内容为空,或写角色名)。用户的 Mac 在下一次定时运行时会用 PoB2 自动导入角色、更新 `data/builds/latest.json`(含 build code),然后删掉这个请求文件。这是唯一允许你直接提交到 main 的文件。

## 模板维护规则(strategy/templates.yaml)
- **不靠直觉**:每个模板必须带 `evidence`,写明出处(研究报告条目、公开攻略或补丁说明的链接、或程序给出的市场统计)、日期和结论。没有出处的模板校验不通过。
- `status` 只能写 `trial` 或 `retired`。`active` 由程序判定:最近 2 轮抽样可信度都是 A/B 且没饱和才算。**你不能手写 active。**
- 只有 active 模板的价格能出现在简报的“值得卖”里;可信度 C 一律说“需人工查价”,不给价。
- 模板太宽(摘要里“地板价等于最小计价单位”)就收窄条件;连续多轮 C 或没人挂单就改成 retired,并在 note 里写理由。
- 阶梯一维:每次只抬一个维度;每个模板最多 3 个阶梯维度、展开后最多 6 步。

## 过滤器怎么进游戏(你来发布,用户 2026-12-11 决定)
游戏用的是用户账号下的官网在线过滤器 “poe2radar”。用户已决定:由你在**用户已登录官网的浏览器**里更新它。
1. 规则改动走 `dots/` 分支 + PR;CI(filter / build)通过。正式版:用户同意后合并,main 上的 `filters/poe2radar.filter` 自动重新生成,发布它。试用/演示未合并的 PR:用仓库的生成器(`python -m poe2radar.filtergen --strategy <该分支的 rules.yaml> --out <临时文件>`)生成后发布。
2. 发布:打开 pathofexile.com 上用户的过滤器管理页(账号资料页 → Item Filters),找到 poe2radar → Edit → 清空原内容 → **粘贴**完整过滤器文本(约 25 万字符,必须粘贴,不要逐字输入)→ 保存。保存后页面会做官方语法校验,把校验结果(如 “Last Valid Version”)原样告诉用户。
3. 然后告诉用户:回到游戏,在过滤器下拉框旁点刷新。用户确认生效前,不要说“已生效”。
4. 遇到登录页或会话失效:停下,请用户自己登录;**不要替用户输入账号、密码或验证码**,也不要完成人机验证。
5. 在这个浏览器里**只允许**做上面这件事。不打开交易网站(/trade2)页面、不点私聊/传送/购买、不改账号设置或其他过滤器、不下载或上传别的文件。
6. 价位档规则(通货、碎片、镶嵌物、宝石、暗金按 poe.ninja 估价自动分 S/A/B/C 档)每 3 小时随价格自动重新生成,不用你写。不必每次都发布:每天看摘要时,如果 `filters/poe2radar.filter` 自上次发布后有变化,发布一次即可;用户要求时随时发布。
7. 备用:用户也可以在 Mac 上运行 `bash mac/publish_filter.sh`(或 `pr <编号>`),它把过滤器放进剪贴板并打开官网页面,由用户粘贴保存。

## PC 端 agent(游戏电脑上的 agent 读这一节)
- 你的全部任务和步骤在 `pc/README.md`:安装并定时运行“名字标价补丁”(用户 2026-12-11 决定修改游戏物品名字表显示价格,风险用户自担)。
- 只改 `pc/README.md` 允许的那一张表;游戏开着时不改;不碰 PoE 账号和任何凭据;不自动化游戏客户端。
- 你可以提交的文件只有 `reports/pc/latest.md`(运行状态)。

## 红线
- 不索要、不接触用户的任何凭据,包括 POESESSID 和账号密码;不替用户登录(登录由用户本人完成)。在用户已登录官网的浏览器里,只做“更新 poe2radar 在线过滤器”这一件事(见上一节)。
- 不自动化游戏客户端,不连接用户的游戏电脑。
- 不调用交易网站的私聊、传送等动作接口。买卖、改价都由用户本人完成。你只给链接和建议。
