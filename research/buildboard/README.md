# 配装板(buildboard)

把一整套配置(装备 + 技能 + 天赋)按阶段画成一页,版式照 PoB2 / poe.ninja 的角色页:装备格、技能连接、面板数值、可拖动缩放的天赋树。每一套都整套载入本机模拟引擎算一遍,页面上的数是整套同时生效的结果。

- `plan-<日期>.yaml`:方案文件,人写的。每个 loadout 写清换哪几格、技能怎么改、天赋点哪些。没写的槽位 = 现有装备不动。
- `build.py`:生成器。读方案 + 角色快照(方案文件里 `build:` 指的那份;12-16 这版用 `data/research/builds/2026-12-15-lv43.json`,不读也不改 `data/builds/latest.json`)+ market 存档里的实物,调本机 pob4agents 离线计算,输出自包含 HTML,并把每一套的整套模拟存进 `data/research/sims/`。
- `engine.py`:改存档 XML 和调引擎的小封装。只用离线命令,不用 pob4agents 的交易、价格、推荐命令。
- `template.html`:页面模板(纯前端,不联网,不带游戏图标)。
- `luatable.py`:读引擎天赋树数据用的极简 Lua 表解析。

## 怎么跑

引擎和别的会话共用,用自己的后台进程:

```bash
export POB2_RUNTIME_DIR=<自己的临时目录>
export POB2_ENGINE_DIR=$HOME/.local/share/pob4agents2/engine
export POB2_DAEMON_PORT=<一个空闲端口>
python research/buildboard/build.py --plan research/buildboard/plan-2026-12-16.yaml --out docs/research/2026-12-16-配装板.html
```

不要设 `POB2_DATA_DIR`。跑完用 `pob2 --json stop` 停掉自己的进程。调试时加 `--no-archive` 就不写模拟存档。

## 边界

- 页面上的建议是方案文件作者的提案;天赋路线和成套配法由 Dot 定。
- 引擎不算的东西(月神强化、日蚀、Shade 冲刺、捷的爆炸、裂碎刺刃、任务奖励)页面上都标了,不要把面板数当游戏里的数。
- 天赋树的坐标和节点文字来自本机引擎的 `TreeData/1_0/tree.lua`,内嵌在页面里;升华只列清单,没有画进树。
- 词条的繁中写法查 `data/ref/zh-Hant.json`,对不上的保留英文。
- 这是 `research/` 下的研究脚本,没有接进 `poe2radar/`,也没有测试;要不要收进正式程序由 Dot 提验收。
