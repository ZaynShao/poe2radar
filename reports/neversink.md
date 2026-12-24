# NeverSink 上游更新

- 检查时间:2026-12-24T07:30Z
- 状态:**已处理（仅升级基础过滤器，保留市场采样）**
- 版本:1.0.1a → 1.0.3

自动分支 bot/neversink-1.0.3 建议把白装底子候选从 62 缩到 20。核对 1.0.3 的 2-SEMI-STRICT 原文后发现，旧提取器只认 `$type->endgame->normalcraft->economy`，新版白装分组采用 `$type->endgame->normalcraft->any`。这不证明 42 个底子没有价值。12-24 10:05 的市场存档中，被删的 42 个有 33 个 active、9 个 trial，其中包括 Spectral Kris、Sirenscale Gloves 等已有市场证据的底子。

本次仅升级 `scripts/neversink.ref`，完整保留 62 个原有候选、采样门槛和市场闸；不扩大或缩小卖侧采样范围，也不改用户装备目标。旧提取器对新标签的兼容修复另交 CC（需要单独的回归测试），不要直接用其生成结果覆盖当前模板。后续由 RR3 的市场证据判断是否调整候选。

来源：[NeverSink 1.0.3 过滤器源码](https://github.com/NeverSinkDev/NeverSink-Filter-for-PoE2/blob/1.0.3/NeverSink%27s%20filter%202%20-%202-SEMI-STRICT.filter)，[市场快照](../data/templates/conquerorsofwraeclast/latest.json)。
