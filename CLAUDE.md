> **本项目 hub(人面板 + glossary + 日志)**:~/Documents/开发驾驶舱/项目/流放之路agent/hub.md
> **启动先读**:① 本文件 ② hub ③ hub 指的最新日志 ④ glossary.md ⑤ docs/proposals/2026-12-10-方案评估.html(暂代 STATUS)⑥ docs/plans/ 最新计划
> **收尾 / 每完成一个段落**:往 ~/Documents/开发驾驶舱/项目/流放之路agent/日志/<date>.md 记一笔 + 同步 hub「当前焦点」
> **产物落点**:设计/审计/提案 → docs/specs|audits|proposals/(进 git);**每日进度/交接日志 → 驾驶舱 项目/流放之路agent/日志/**;中间产物 → state/(gitignore)。交付物绝不落 .claude。
> **编号纪律**:引用编号必带命名空间(RK1 / R1,别写裸 1);每次出现就地展开含义(RK1(读仓库无合规全自动路线))。

# poe2radar · PoE2 交易决策助手

PoE2 国际服。Duet 为主脑(研究/策略/简报),GitHub 私有仓库为契约层,确定性程序(采集/定价/过滤器生成与校验)跑 GitHub Actions;NAS 只跑一个持有官网会话凭据的 `poe-trade` 容器。架构与决策见方案评估(D1–D9)。

## 红线(不可违反)
- **D5(程序只搜索不动作)**:不调用交易网站的私聊/传送等动作接口;不自动化游戏客户端;不定时读屏/读剪贴板;改价、传送、购买一律由用户本人完成。
- **凭据护栏 S1–S7**:POESESSID 只存在 NAS 的 root 0600 文件里,只挂进 `poe-trade` 容器;由用户本人隐藏输入录入,任何 agent(包括 Claude、Duet、Dots、Codex、阿管/Hermes)不经手、不读取、不回显;代码只允许 trade2 的 search/fetch;遵守限速头、用一半余量;401/403 立即停用并提示换凭据;不伪装浏览器、不绕限速;泄露即在官网退出登录。
- **G4(保守过滤)**:低置信度规则永远不能隐藏物品;任何隐藏规则需人工批准。
- 数据源只用公开 API 与交易网站搜索;遵守各数据源条款与限速。

## 开发约定
- Python 3.9 兼容(本机系统 Python 3.9;Actions 用更高版本)。依赖尽量少:PyYAML、pytest。
- 测试:`.venv/bin/python -m pytest -q`。新逻辑先写测试。
- 生成物 `filters/` 进 git(可追踪、可回滚);下载的第三方文件放 `vendor/`、运行中间产物放 `state/`,都不进 git。
