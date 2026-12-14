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

## NAS 价签交付（可选）

复制 `mac/nas.conf.example` 为不入 Git 的 `mac/nas.conf`。填目标联赛与一种传输：
- SMB：已挂载的共享根和其中已存在的 `price-labels` 目录。脚本核对挂载点，NAS 掉线时不写本地残留目录。
- SSH：已有 SSH 别名和 NAS 上已存在的绝对 `price-labels` 路径；NAS 需有 Python 3。只传价签 CSV 和发布程序，不传账号配置。

用 `bash mac/publish_price_labels.sh --dry-run` 先验输入和来源。去掉 `--dry-run` 才发布。日常任务在同步后调用同一入口；价签及最新 CX 源时间从**修改该 CSV 的同一 Git 提交**取，不用发布时间、不用随后才拉到的 CX 小时标旧价。没有可验证来源或共享不可用时失败并留旧版，不阻断采样。
发布先写不可变内容并回读哈希，再原子换 manifest。Windows 如何取用、开机登录和退出游戏触发、如何回滚，见 [PC README §8](../pc/README.md)。
