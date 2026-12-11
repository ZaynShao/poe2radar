# 知识库(Dots 维护)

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
  game_version: 0.5.5
  checked: 2026-12-12
  status: 有效                 # 有效 / 可能过期 / 已推翻
  refs: [Wyrmscale Coat]       # 必填(传说除外);写法见下“refs 怎么写”,补丁变化时据此标过期
  question: 胸甲选闪避还是抗性?   # 可选:问题 → 候选 → 证据 → 结论
  candidates:
    - {option: 高抗低闪避胸甲, verdict: 否决, reason: "EHP −17.5%", evidence: 2026-12-12-001}
```

## refs 怎么写(必须和说明书变更页的 key 完全一致)
- **词缀(mods)**:写资料库键,如 `IncreasedLife13`。去哪找:变更页里的 `- 改动 IncreasedLife13:…` 那个词就是键;或查 `data/ref/book/mods.json` 的顶层键。
  不要写装备页标题里的家族名(`IncreasedLife`)或“名称”列的词(`Prime`),那样补丁时对不上,标不出过期。
- **底子 / 通货 / 传奇 / 宝石**:写英文名,如 `Wyrmscale Coat`,与变更页 `- 删除 Wyrmscale Coat:` 一致。
- `refs` 必须是列表且非空;只有“传说”可以不写。

## 可信度规则
- 你自己推理的最高“推算”;“模拟”必须引用模拟存档(先用 `python -m poe2radar.simulate` 算);“数据”必须引用统计文件并写样本量;“实测”必须写 n;“官方”必须有链接。
- **只有用户说法(`type: user`)的依据只能标“传说”**,“推算”不接受。用户的游戏体感记“传说”。
- 推翻旧结论不删:改 `status: 已推翻` + `replaced_by: <新编号>`(不能指向自己),新条目写清为什么推翻。
- 补丁/说明书更新后跑 `python -m poe2radar.kb mark-stale`:它先过校验(未过则不改写),再按变更页的完整清单(同名 `.json`)把 refs 相关的“有效”结论标“可能过期”。被标的逐条复核(重新模拟或找新依据),复核后改回“有效”并更新 `checked`,或推翻。
