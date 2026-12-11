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
  refs: [Wyrmscale Coat]       # 涉及的物品/词缀(英文名或说明书 id),补丁变化时据此标过期
  question: 胸甲选闪避还是抗性?   # 可选:问题 → 候选 → 证据 → 结论
  candidates:
    - {option: 高抗低闪避胸甲, verdict: 否决, reason: "EHP −17.5%", evidence: 2026-12-12-001}
```

## 可信度规则
- 你自己推理的最高“推算”;“模拟”必须引用模拟存档(先用 `python -m poe2radar.simulate` 算);“数据”必须引用统计文件并写样本量;“实测”必须写 n;“官方”必须有链接;用户的游戏体感记“传说”。
- 推翻旧结论不删:改 `status: 已推翻` + `replaced_by: <新编号>`,新条目写清为什么推翻。
- 补丁/说明书更新后跑 `python -m poe2radar.kb mark-stale`,被标“可能过期”的逐条复核(重新模拟或找新依据),复核后改回“有效”并更新 `checked`,或推翻。
