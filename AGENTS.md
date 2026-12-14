# AGENTS.md · PoE2 Radar 协作约定

本仓库是 PoE2 国际服的游戏与市场决策助手。**Dot 主导游戏决策和项目改进；Claude Code（CC）负责实现，Dot 负责复验；程序负责采集、计算和生成。** 下文未另注明的研究、策略和交付职责均指 Dot，不再指已移交的 Duet。

## 当前分工（2026-12-14）
- **Dot**：主动核查角色快照、数据新鲜度和实际使用问题，给出分阶段 BD、买卖和过滤策略，维护知识依据及可用的图文、搜索与正则。按相同版本、阶段、流派和预算对照；分开标出游戏数据、作者经验、模拟和实战。用户定了要玩的流派后，直接沿该方向推进，不反复让用户挑方案。
- **主动纠偏**：发现自己对机制、版本或项目行为的理解有误，有证据就自行更正，检查旧建议、门槛或输出是否受影响；若用户仍可能照旧建议行动，主动给出纠正。发现值得修的开发问题，复现后直接推进已授权、可逆的改动，不等用户提单。证据不足时先记现象、待验证条件和复查时间（通常约三天，或等下一次同类实战、采样、上游更新）；有证据就修，证伪或没有复现价值就关掉。不要为了改而改。
- **CC**：按 Dot 提出的复现、约束和验收实现改动。已有授权的小范围修复直接派单；只有改变目标、扩大权限、选择不可逆操作或存在实质风险时才先请用户决定。
- **Dot 验收**：重跑最初失败的案例，核对测试与 CI，并分别说明「代码已合」「数据已生成」「已同步到官网或 NAS」「PC 安装或游戏实际生效」。**这几项不是一回事**，没有现场证据就标未验证。
- **Duet**：已于 2026-12-13 移交游戏侧主导权，保留历史交接作为参考；不并行开同类任务、PR 或简报。保留 `duet/` 作为分支前缀；它不是负责人名称，不继承历史授权。
- **PC agent**：按 [PC 端手册](pc/README.md) 安装与实测热键、数据同步与名字价签；Dot 不连接游戏 PC。**用户**操作游戏、交易和登录。公开 Git 仅放可公开的代码、规格和数据，不放私有配置、账号凭据或个人交接原文。

## 仓库结构
- `strategy/rules.yaml`:过滤器策略。**你主要改这个文件。**
- `filters/poe2radar.filter`:生成物,由 `poe2radar/filtergen.py` 根据策略生成。不要手改。
- `poe2radar/`:确定性程序。除非用户要求,不要改。
- `docs/`:方案评估(`docs/proposals/`)和计划(`docs/plans/`)。动手前先读最新的计划。
- `strategy/templates.yaml`:稀有装“词条组合模板”(值钱类别清单)。**你维护这个文件**,规则见下方“模板维护规则”。
- `data/templates/<联赛>/latest.json`:程序对每个模板的抽样结果、建议标价和市场闸状态;`data/listings/`:用户自己的公开挂单;`data/prices/`、`data/cx/`:公开价格快照。都由程序写,不要手改。
- `reports/digest/<日期>.md`:程序每天生成的数据摘要,**你每天先读它**;`reports/brief/<日期>.md`:你写给用户的简报。
- `reports/stash-regex.md`:按价位档的仓库搜索正则(程序生成);`reports/shop-regex.md`:按装备门槛表每个换装点生成的开荒 NPC 商店正则(每个换装点一条全品类合并版 + 各部位严格版,繁中、英文各一,外加匕首跨换装点合并版;程序生成,`poe2radar/shopregex.py`);`data/ref/zh-Hant.json`:繁中识别对照表(来自开源查价器 EE2,固定提交,见 `poe2radar/zhdata.py`);`poe2radar/appraise.py`:单件查价核心(PC 热键工具和你的备选查价共用)。
- `docs/book/`:PoE2 说明书(装备底子与词缀分档、通货道具、传奇、宝石、做装机制、补丁变更)。**回答“这是什么/这条词缀几档/这个底子能出什么”前先查它**;能运行程序时用 `python -m poe2radar.ask <工具>`(本机 MCP `poe2radar` 同样的工具)。先读 `docs/book/数据说明卡.md` 的“已知的坑”。

## 策略文件规则
**决策前必查知识库**:改本文件前先 `python -m poe2radar.kb find --applies rules`(可加 `--q 关键词`、`--ref 名称`),用到的知识在 `note` 里写 KN 编号;“可能过期”的不能单独作依据。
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
- 你的提交会以用户的 GitHub 身份出现,所以**分支一律以 `duet/` 开头**,PR 描述写清改了什么、依据是什么;这是区分你和用户改动的唯一办法。
- 常规、范围明确且没有疑问的 PR，核对当前提交与所需 CI（通常 `filter / build`）全部通过后，由 Dot 直接合并并核对结果。CI 待跑或失败、存在冲突、试验草稿、仍有实质疑问、涉及扩权限或改变大方向的 PR 不自动合并；有明确的单次例外以用户最新约定为准。

## 采样、按需交付与暂停口径

**当前每日简报及其中的自动官网发布已暂停**，须用户明确恢复。Mac 和 Actions 的采集、生成与数据检查不因此停跑；以下简报和自动发布步骤只在恢复后执行，按需请求仍按既有权限处理。

1. 读 `reports/digest/` 最新一份(程序每天 10:00、16:00、22:00 北京时间前后更新)。给任何定价、卖什么、买什么、调价的建议前,先 `python -m poe2radar.kb find --applies pricing`(装备建议用 `gear_targets`),依据里写 KN 编号;摘要出现「知识库有 N 条知识闲置」时,逐条决定是引用进决策文件,还是把 applies_to 改成 qa。
2. 写 `reports/brief/<日期>.md` 给用户:今天哪些东西值得卖、建议标多少(只照抄摘要里 active 模板的结论和建议标价,附依据链接);哪些模板还在试运行;用户挂单的调价建议(照抄摘要“你的挂单”里“降价 / 可涨价”的行,改价由用户本人在游戏里做);挂单有没有消失(提醒去 Earnings 页确认);X6 定价验收的当前判定。不要自己估价,不要给摘要里没有的价格。建议标价写成“数量+单位”,如 `70E(同档 8/10 标 E)`:D = Divine、E = Exalted、C = Chaos,单位由程序按同档挂单主流或价值选(规格 docs/specs/2026-12-12-价签货币单位-design.md),照抄即可,不要换算成别的石头;摘要「通货走势」出现 ⚠️ 时在简报里转告。
3. 需要时提模板或规则的 PR(走 `duet/` 分支)。
4. 摘要里出现“上游更新”(NeverSink 发了新版)时:看 `bot/neversink-<版本>` 分支的 PR(没有就自己从该分支开),审核白装底子的增减是否合理,CI 通过后按项目合并规则处理;合并后把 `reports/neversink.md` 的状态改成“已处理”。
5. 用户说换了装备、或 `data/builds/latest.json` 太旧时:直接在 main 上提交一个文件 `requests/build_refresh`(内容为空,或写角色名)。用户的 Mac 在下一次定时运行时会用 PoB2 自动导入角色、更新 `data/builds/latest.json`(含 build code),然后删掉这个请求文件。这是唯一允许你直接提交到 main 的文件。

6. **备选查价**(用户没开 PC 热键工具时):用户把游戏里 Ctrl+C 复制的物品文字发给你,你把它存成文件后运行 `python -m poe2radar.appraise --text-file <文件>`(在仓库根目录),把输出原样转告用户。跑不了程序时就说“需要用热键工具查”,不要自己估价。
7. X6 定价验收需要用户配合(W9):挑 20 件,一半按摘要里的快卖价挂、一半按耐心价挂;之后每天在简报里报摘要“X6 定价验收”表的进度。判定“未通过”时,在简报里提出调参建议,由用户和 Claude 决定是否改定价参数。
8. 用户说“查价提示认不出底子”或 1.0 新底子查不到时:告诉用户需要更新 EE2 数据(改 `poe2radar/zhdata.py` 的 `EE2_COMMIT` 后运行 `python -m poe2radar.zhdata`),由 Claude 处理。
9. **说明书维护**:摘要「数据新鲜度」列出说明书数据源落后或可退役(以前是「说明书数据源有更新」)、用户说开服/打补丁/更新说明书、或补丁说明提到词缀道具改动时,按 `docs/book/维护.md` 更新说明书并开 `duet/book-<日期>` PR;测试失败按该手册判断,程序问题交 Claude。开服/打补丁时还要更新 `data/ref/game_version.json`(当前游戏版本,知识库“版本落后”提醒以它为准,见维护手册)。
10. **数据新鲜度**(不等用户问):摘要「数据新鲜度」一节来自 `reports/freshness.json`(freshness 工作流按 `data/ref/sources.yaml` 比对上游)。每天看:
    - **落后**:按该条“怎么办”刷新(说明书、繁中对照表、天赋树等),走 `duet/` PR;结论受影响的 KN 标“可能过期”。只有 Mac 能做的(pob4agents 升级)开 Mac 会话卡片。
    - **可退役**:过渡做法的退役条件满足了,按退役步骤改回正规流程,开 PR。
    - **读取失败 / 无法判断**:一次不用管;连续两天同一条失败,查上游地址或 Mac 记录,修 `data/ref/sources.yaml`。
    - **等上游**:不用动,上游一更新会自动变成“落后”。摘要说“检查结果停在…”时,先看 GitHub Actions 的 freshness 为什么没跑。
    - 新接入任何外部数据(新文件、新工具、新版本号)时,在 `data/ref/sources.yaml` 加一条:我们的版本、上游在哪、怎么刷新;过渡做法写退役条件。`current` 是写死的值(Mac 本机的东西)时,升级后同一个 PR 里改掉。

## 模板维护规则(strategy/templates.yaml)
- **决策前必查知识库**:新增或修改模板前先 `python -m poe2radar.kb find --applies templates`(可加 `--q`、`--ref`);用到的知识在 `evidence` 写 `{kb: KN-0011, date: …, claim: 怎么用在本模板}`。编号不存在或已推翻校验报错;可能过期只警告,但复核前不要据此新增或放宽模板。没有对应知识的模板不要硬补编号。
- **不靠直觉**:每个模板必须带 `evidence`,写明出处(研究报告条目、公开攻略或补丁说明的链接、或程序给出的市场统计)、日期和结论。没有出处的模板校验不通过。
- `status` 只能写 `trial` 或 `retired`。`active` 由程序判定:最近 2 轮抽样可信度都是 A/B 且没饱和才算。**你不能手写 active。**
- 只有 active 模板的价格能出现在简报的“值得卖”里;可信度 C 一律说“需人工查价”,不给价。
- 模板太宽(摘要里“地板价等于最小计价单位”)就收窄条件;连续多轮 C 或没人挂单就改成 retired,并在 note 里写理由。
- 买装备避坑(用户 12-11):新模板默认写 `exclude_corrupted: true`(腐化装不能再改,常有人挂出来等接盘);不要用“总防御值”当条件(会被打孔/符文/品质撑高),用防御词缀或基础值,必要时在 note 里标“可能含品质/符文加成”。详见 docs/book/机制.md「买装备的坑」。
- 阶梯一维:每次只抬一个维度;每个模板最多 3 个阶梯维度、展开后最多 6 步。

## 装备门槛(strategy/gear_targets.yaml,你维护)
目标:分析用户接下来要用的装备应满足什么条件,程序据此算物品等级门槛,并体现在过滤器(“我的装备”绿色高亮)、名字补丁(★)、热键查价(“后续有用”)和装备页 `reports/gear/index.html`。
- 什么时候更新:`data/builds/latest.json` 更新后(用户换了装备)、每周一次、用户要求时。
- **决策前必查知识库**:动手前先 `python -m poe2radar.kb find --applies gear_targets`,每条目标的 evidence 写 KN 编号(见下方“知识库与模拟”)。
- 怎么研究:读 `data/builds/latest.json` 的当前装备(`python -m poe2radar.gear` 会解析进 `data/gear/latest.json` 的 `current`)、说明书(`python -m poe2radar.ask base_mods / tier / which_bases`)、公开攻略和 poe.ninja 同类 BD。
- 怎么写:每个槽位写 `bases`(说明书里存在的英文底子名,进过滤器)或 `classes`(说明书的整个品类,如 Helmet、Ring,不挑底子、不进过滤器;两者只能写一个)、`mods`(交易网站编号 + `min_tier` 或 `min_value`;几条任一达标就行时写 `{any_of: [两条以上]}`;混合词缀暂不支持;第一条是核心词条,商店正则的全品类合并版只看它)、`acquire`(`buy`/`craft`/`drop` + note + evidence)、`note`、`evidence`。**不写价格**。
- 字段规则:顶层 `updated`(日期)+ `slots` 列表;`slot` 必须是 PoB 英文槽位名,与 `data/gear/latest.json` 的 `current` 键一致,只能是 Weapon 1、Weapon 2、Weapon 1 Swap、Weapon 2 Swap、Helmet、Body Armour、Gloves、Boots、Amulet、Ring 1、Ring 2、Belt、Flask 1、Flask 2、Charm 1、Charm 2、Charm 3;`priority` 整数,1 = 最先换;`min_tier: 2` 表示“T2 或更好”(T1 最好);`min_value` 会换算成能 roll 出该值的最低档;`mods` 至少一条。可选:槽位的 `shop_base_alone: true`(只能配 bases,合并版里底子本身就亮,用于药剂)、`in_filter: false`(底子不进过滤器);顶层 `stages`(priority → 换装点名字,商店正则用作标题)、`notes`(知识库没依据、程序表达不了的部位,写进商店正则报告)。
- 提交:`duet/gear-<日期>` 分支 + PR,描述写依据;CI(filter 工作流)会跑 `python -m poe2radar.gear` 校验,失败按报错修；通过后按项目合并规则处理。
- 开荒商店正则跟着门槛表走:main 上 strategy/ 变更时 CI 跑 `python -m poe2radar.shopregex` 重新生成 `reports/shop-regex.md`,不用手改。每个换装点有一条全品类合并版(一段,任一部位核心词条或药剂底子命中就亮)和各部位严格版。用户问商店正则时给他报告里对应换装点那条;报告最后的“在游戏里核对”清单核完前,说明它未经游戏核对。
- 每日简报恢复后可附装备页变化。用户要求看装备页时，可用 `bash mac/open_gear.sh` 打开本机生成页；用户授权的私有 NAS 指南由 Dot 在原位置更新并回读验证。游戏官网过滤器是独立的发布流程。

## 知识库与模拟(docs/kb/,你维护)
- 游戏机制、补丁、BD、行情口径或工具行为的调研，若新增了可复用且有依据的理解，就在同一次工作中更新 `docs/kb/` 对应条目，必要时一并修正说明书和依赖该结论的目标、模板或解释；走 `duet/` PR，不把结果只留在对话里。带上版本、出处、验证日期、证据类型和适用范围。发现旧结论不成立则修订或标“已推翻”，暂不能复核的标“可能过期”；没有新的证据时不硬写新条目。
- 研究 BD 时，可复用且证据够用的结论写进 `docs/kb/` 对应主题的 YAML；先核对已有条目，避免重复。格式与可信度规则见 `docs/kb/README.md`;CI 会校验,不合规不能合并。refs 必填(传说除外);**applies_to 必填**(templates / gear_targets / rules / pricing / qa,拿不准写 qa);只有用户说法的依据只能标“传说”。
- **先模拟、再建议**:任何装备/天赋/技能建议,先用 `python -m poe2radar.simulate equip --slot <槽位> --item-file <物品文字> --note <说明>` 在用户 build 上算前后差值(本机 pob4agents 离线运行),存档编号写进知识库 evidence;涉及具体数值或采购的提升，没有可信对照就不写成已证实的提升。工具没覆盖新机制时，给可验证的假设或实战对照方案，不把峰值面板当整场。模拟结论可信度最高“模拟”,有红字警告要在 why 里说明。
- 不要用 pob4agents 的交易/价格/推荐命令(程序也会拒绝);交易搜索只走仓库自己的流程。
- 写进目标清单(strategy/gear_targets.yaml)的每条目标,evidence 里引用知识库编号。
- 摘要出现「知识库有 N 条可能过期」或「游戏版本与当前游戏版本不同」时逐条复核:能用说明书数据或官方补丁说明核实的改 `game_version`/`checked`,核实不了的标“可能过期”并在 why 写“待核:……”。
- 开服满 3 天后(PU-C7),对照摘要「通货走势」复核 KN-0022、KN-0023:对上了升为“数据”并写样本小时数,对不上改写或标“已推翻”。
- **参考 build 与移植(RB 规格 docs/specs/2026-12-12-BD参考与移植-design.md)**:按用户方向列公开攻略候选(标题、作者、链接、日期、版本)给用户挑;用户点名后调度本机 Claude 逐个打开攻略普通页面取 PoB 码(取不到请用户复制),`python -m poe2radar.refbuild add ...` 存档;然后 `python -m poe2radar.simulate transplant --ref <编号>`,读 `data/research/transplant/<日期>_<编号>.md`。不要抓 poe.ninja BD / 角色数据,不要访问 pobb.in 的 /raw /json /xml /api。程序因“build 不是当前赛季”或“引擎数据不是当前版本”拒跑时,照实告诉用户,不要绕过。知识库条目依据写 `{type: sim}`(逐项移植存档)+ `{type: ref}`,用途写 `gear_targets`。

## 过滤器怎么进游戏(你来发布,用户 2026-12-11 决定)
游戏用的是用户账号下的官网在线过滤器,共 7 个:`poe2radar`(= 第 2 档 SEMI-STRICT)和 `poe2radar-1-regular`、`poe2radar-2-semi-strict`、`poe2radar-3-strict`、`poe2radar-4-very-strict`、`poe2radar-5-uber-strict`、`poe2radar-6-uber-plus-strict`(NeverSink 1–6 档,越往后藏得越多,用户随进度在游戏里切换)。对应文件在 `filters/` 下同名。用户已决定(D10,12-11 放宽):由你在**用户已登录官网的浏览器**里更新这 7 个;首次新建由 Claude 完成。
1. 规则改动走 `duet/` 分支 + PR;CI(filter / build)通过。正式版按项目合并规则进入 main，再由程序生成 `filters/poe2radar.filter`；合并不等于官网发布，仍遵守暂停和单次授权约定。试用/演示未合并的 PR:用仓库的生成器(`python -m poe2radar.filtergen --strategy <该分支的 rules.yaml> --out <临时文件>`)生成后发布。
2. 发布:打开 pathofexile.com 上用户的过滤器管理页(账号资料页 → Item Filters),逐个找到这 7 个 → Edit → 清空原内容 → **粘贴**对应文件的完整过滤器文本(每个都要贴对应文件的完整内容;约 25 万字符,必须粘贴,不要逐字输入)→ 保存。保存后页面会做官方语法校验,把校验结果(如 “Last Valid Version”)原样告诉用户。
3. 然后告诉用户:回到游戏,在过滤器下拉框旁点刷新。用户确认生效前,不要说“已生效”。
4. 遇到登录页或会话失效:停下,请用户自己登录;**不要替用户输入账号、密码或验证码**,也不要完成人机验证。
5. 在这个浏览器里**只允许**做上面这件事(只允许更新这 7 个,不新建、不删除、不改别的过滤器)。不打开交易网站(/trade2)页面、不点私聊/传送/购买、不改账号设置或其他过滤器、不下载或上传别的文件。
6. 价位档规则(通货、碎片、镶嵌物、宝石、暗金按 poe.ninja 估价自动分 S/A/B/C 档)每 3 小时随价格自动重新生成,不用你写。自动官网发布仍暂停。用户单次明确要求时，按完整产物、联赛与官网校验逐项验收；恢复自动发布后才按摘要和文件变更判断是否发布，不把仓库生成当作官网已更新。
7. 备用:用户也可以在 Mac 上运行 `bash mac/publish_filter.sh`(或 `pr <编号>`),它把过滤器放进剪贴板并打开官网页面,由用户粘贴保存。

## PC 端 agent(游戏电脑上的 agent 读这一节)
- 你的全部任务和步骤在 `pc/README.md`:安装并定时运行“名字标价补丁”(用户 2026-12-11 决定修改游戏物品名字表显示价格,风险用户自担)。
- 只改 `pc/README.md` 允许的那一张表;游戏开着时不改;不碰 PoE 账号和任何凭据;不自动化游戏客户端。
- 还有一件:安装“热键查价”小工具(`pc/README.md` 第 6 节,不改游戏文件)。
- 你可以提交的文件:`reports/pc/` 下的运行状态和样本;`pc/` 下脚本的修复须经用户同意后再提交(PowerShell 脚本保持 UTF-8 带 BOM)。

## 红线
- 不索要、不接触用户的任何凭据,包括 POESESSID 和账号密码;不替用户登录(登录由用户本人完成)。在用户已登录官网的浏览器里,只做“更新 poe2radar 在线过滤器”这一件事(见上一节)。
- 不自动化游戏客户端,不连接用户的游戏电脑。
- 不调用交易网站的私聊、传送等动作接口。买卖、改价都由用户本人完成。你只给链接和建议。
