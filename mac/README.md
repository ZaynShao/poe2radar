# Mac 定时任务(P1b,替代 NAS)

用户 12-11 决定:P1b/P2 全部在这台 Mac 上跑,NAS 暂停。只做匿名、只搜索(D5),不放任何凭据。

| 文件 | 作用 |
|---|---|
| `run_daily.sh` | 拉代码 → 触发价格采集和数据新鲜度检查 → 刷新交易元数据并记下本机事实(`data/ref/mac_facts.json`)→ 模板抽样(trade2 匿名直连,不走本机代理)→ 你的挂单(需 `state/account.txt`)→ 每日摘要 → 提交推送 |
| `install.sh` | 安装 launchd 任务 `com.poe2radar.daily`,每天 10:05、16:05、22:05;睡眠错过时醒来补跑一次;关机期间不跑 |
| `uninstall.sh` | 卸载 |

- 日志:`state/logs/daily-*.log`、`state/logs/launchd.log`(不进 git)。
- 立即试跑:`launchctl kickstart gui/$(id -u)/com.poe2radar.daily`
- 查看状态:`launchctl print gui/$(id -u)/com.poe2radar.daily | head -30`
- 账号名只放在 `state/account.txt`(不进 git),写进 `data/` 前会被去掉。
