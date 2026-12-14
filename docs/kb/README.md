# 知识库（Dot 维护）

现行职责和合并规则见 [AGENTS.md](../../AGENTS.md)。Dot 提交可复核的研究条目并验收；涉及程序时由 CC 实现。

目的:让研究结论正确沉淀——有依据、可复核、会过期、错了能改。CI 跑 `python -m poe2radar.kb check`,不合规的 PR 不能合并。

## 条目格式(docs/kb/*.yaml 的 entries 列表)
```yaml
- id: KN-0001                 # 递增,不复用
  claim: 锐眼 BD 胸甲优先闪避+生命,不要为抗性换低闪避底子
  why: 本 BD 有效血量主要来自闪避与偏斜;实测换高抗低闪避胸甲 EHP 下降
  confidence: 模拟            # 实测 / 官方 / 数据 / 模拟 / 推算 / 传说
  evidence:
    - {type: sim, ref: 2026-12-12-001}          # data/research/sims/<ref>.json
    - {type: data, ref: data/research/deadeye/latest.json, n: 120}
    - {type: ref, ref: 2026-12-14-001}   # data/research/refs/<ref>.json,参考 build(RB 规格)
  game_version: 1.0.0          # 写三段(如 1.0.0);比较时只取前三段,1.0.0.2 视同 1.0.0
  checked: 2026-12-12
  status: 有效                 # 有效 / 可能过期 / 已推翻
  refs: [Wyrmscale Coat]       # 必填(传说除外);写法见下“refs 怎么写”,补丁变化时据此标过期
  applies_to: [gear_targets]   # 必填,非空列表:这条知识进哪类决策,取值见下“applies_to 怎么写”
  question: 胸甲选闪避还是抗性?   # 可选:问题 → 候选 → 证据 → 结论
  candidates:
    - {option: 高抗低闪避胸甲, verdict: 否决, reason: "EHP −17.5%", evidence: 2026-12-12-001}
```

## refs 怎么写(必须和说明书变更页的 key 完全一致)
- **词缀(mods)**:写资料库键,如 `IncreasedLife13`。去哪找:变更页里的 `- 改动 IncreasedLife13:…` 那个词就是键;或查 `data/ref/book/mods.json` 的顶层键。
  不要写装备页标题里的家族名(`IncreasedLife`)或“名称”列的词(`Prime`),那样补丁时对不上,标不出过期。
- **底子 / 通货 / 传奇 / 宝石**:写英文名,如 `Wyrmscale Coat`,与变更页 `- 删除 Wyrmscale Coat:` 一致。
- `refs` 必须是列表且非空;只有“传说”可以不写。

## applies_to 怎么写(必填)
这条知识用在哪类决策,可以多选:
| 取值 | 含义 | 决策文件 |
|---|---|---|
| `templates` | 模板:什么值钱、模板条件怎么写 | `strategy/templates.yaml`、`strategy/bases.yaml` |
| `gear_targets` | 装备门槛:用户该换什么、门槛多高 | `strategy/gear_targets.yaml` |
| `rules` | 过滤器规则:该高亮什么 | `strategy/rules.yaml` |
| `pricing` | 定价与价签:怎么标价、用哪种石头 | `docs/specs/` 的定价/价签规格 |
| `qa` | 仅问答:开荒/界面/流程知识,不进任何决策文件 | — |

拿不准就标 `qa`。只标 `qa` 的条目不会出现在「闲置」提醒里;标了其他用途的,要么被决策文件引用,要么每天在摘要里列为闲置。

## 决策前必查(kb find)
改上表的决策文件、或给定价/装备建议之前,先查:
```bash
python -m poe2radar.kb find --applies templates [--q 移速] [--ref "Divine Orb"]
```
(本机 MCP / `python -m poe2radar.ask kb_find` 是同一个工具。)输出分两段:**有效**(可作依据)和**可能过期**(不能单独作依据,先按 why 复核)。已推翻的不列。用到的知识在依据里写 KN 编号:
- 模板:`evidence` 加一项 `{kb: KN-0011, date: 2026-12-12, claim: 这条知识怎么用在本模板}`(`kb` 也可写列表;有 `kb` 时可不写 `source`)。`python -m poe2radar.templates` 会校验:编号不存在或**已推翻 → 报错**(依据已知是错的,推翻条目的 PR 要一并改模板);**可能过期 → 只警告**(补丁后 mark-stale 会批量标记,报错会在开服/补丁时卡住所有 PR 和过滤器发布;复核由摘要驱动)。
- 装备门槛 / 过滤器规则 / 规格:在 `evidence` 或 `note` 里写 KN 编号即可(文字引用)。
- **闲置提醒**:摘要「知识库有 N 条知识闲置」列出有效、用途不只 qa、却没被上述决策文件(`strategy/` 下四个 yaml + `docs/specs/*.md`)任何一处提到编号的条目。该进决策就引用,不该就把 applies_to 改成 qa。

## 可信度规则
- 你自己推理的最高“推算”;“模拟”必须引用模拟存档(先用 `python -m poe2radar.simulate` 算);“数据”必须引用统计文件,且至少一条依据写样本量 n;“实测”必须写 n;“官方”必须有链接。
- **只有用户说法(`type: user`)的依据只能标“传说”**,其他任何可信度都不接受(实测也不行)。用户的游戏体感记“传说”。
- 推翻旧结论不删:改 `status: 已推翻` + `replaced_by: <新编号>`(不能指向自己),新条目写清为什么推翻。
- 补丁/说明书更新后跑 `python -m poe2radar.kb mark-stale`:它先过校验(未过则不改写),再按变更页的完整清单(同名 `.json`)把 refs 相关的“有效”结论标“可能过期”。被标的逐条复核(重新模拟或找新依据),复核后改回“有效”并更新 `checked`,或推翻。
- `type: ref`(参考 build)只说明“参考了谁的 build”,本身不是模拟依据:可信度标“模拟”仍须引用 `type: sim` 的模拟存档;只有 ref 没有 sim 的,最高“推算”。

## 校验细则(CI 会查)
- **模拟存档要真**:引用的 `data/research/sims/<ref>.json` 必须是合法 JSON 对象,`tool == pob4agents`、`id` 与文件名一致、`metrics` 非空、有 `build.sha` 与 `pob2Version`,且 `gamePatch` 等于条目的 `game_version`。程序**查不出存档里被手改的数字**,防线是 PR 评审 + git 历史。
- **红字**:引用的模拟若 `warnings` 含 `RED-TEXT`(PoB 没算的词条),条目的 `why` 必须写“红字”并说明对结论的影响。
- **版本落后**:摘要会列出 `game_version` 与**当前游戏版本**(`data/ref/game_version.json` 的 `version`,前三段比较)不同的“有效”结论,需复核。这个文件由维护流程在开服/补丁后更新(见 `docs/book/维护.md`「当前游戏版本」);不再用说明书数据版本(RePoE 落后于游戏时会漏报)。文件缺失时摘要会提醒补上。
- **按新版本复核**:能用说明书数据(1.0 的资料)或官方补丁说明核实的,改 `game_version` 和 `checked`;核实不了的标“可能过期”,在 why 末尾写“待核:……”说明还要核什么。不凭印象改结论。
- **mark-stale**:默认处理所有尚未处理的变更页,已处理页名记在 `docs/kb/.stale_marked`(每行一个);`--change <页>` 只处理指定页。
- **YAML 写错**:`kb check` 会报“文件名: YAML 格式错(第 N 行)”并退出 1。
- **注释只写在文件头**(mark-stale 会重写条目,条目内注释会丢)。
