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

## PoB2 角色导入与重新登录

- `pob2/refresh_build.sh`:用 PoB2 自己的授权导入角色,无人值守,授权失效时只报错、不弹浏览器。
- `pob2/login.sh`:授权失效后由用户运行。自动按下 PoB2 的授权按钮、弹出官网授权页,用户在 60 秒内点同意,然后接着导入并退出。
- `pob2/install_hook.sh`:把钩子装进 `/Applications` 的 PoB2。改了钩子或 PoB2 更新后要重跑,PoB2 要先关掉。
- 授权期限(GGG 开发者文档,2026-12-27 查):访问凭据 10 小时,续期凭据 7 天且续期不能延长,所以最多约 7 天要登录一次。
- 不到 7 天就失效:PoB2 0.25.0 / 0.26.0 导入途中续期后不存盘(上游 [PR #2919](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/pull/2919),0.27.0 才修),钩子已在退出前补存。手动打开 PoB2 查价页有同类问题,钩子管不到。

## NAS 价签交付（可选）

复制 `mac/nas.conf.example` 为不入 Git 的 `mac/nas.conf`。填目标联赛与一种传输：
- SMB：已挂载的共享根和其中已存在的 `price-labels` 目录。脚本核对挂载点，NAS 掉线时不写本地残留目录。
- SSH：已有 SSH 别名和 NAS 上已存在的绝对 `price-labels` 路径；NAS 需有 Python 3。只传价签 CSV 和发布程序，不传账号配置。

用 `bash mac/publish_price_labels.sh --dry-run` 先验输入和来源。去掉 `--dry-run` 才发布。日常任务在同步后调用同一入口；价签及最新 CX 源时间从**修改该 CSV 的同一 Git 提交**取，不用发布时间、不用随后才拉到的 CX 小时标旧价。没有可验证来源或共享不可用时失败并留旧版，不阻断采样。
发布先写不可变内容并回读哈希，再原子换 manifest。Windows 如何取用、开机登录和退出游戏触发、如何回滚，见 [PC README §8](../pc/README.md)。

## 模拟引擎 pob4agents 升级

装在 `~/.local/share/pob4agents2`(程序 `bin/`,引擎数据 `engine/`),`~/.local/bin/pob2` 是指向它的链接。2026-12-14 从 0.2.3 升到 0.2.8 时的做法:

1. 从上游发布页 `Path-of-Agents/pob4agents` 的 `poe2-v<版本>` 下载到一个新的空目录:`SHA256SUMS.txt`、`SHA256SUMS.txt.sig`、`pob4agents2-<版本>-macos-arm64.tar.gz`、`pob2-engine.zip`、`pob2-zh-pack.zip`(引擎和程序之间的桥接数据在这个包里,不只是汉化,缺了装不上)。
2. 校验:用 `nas/fetch_pob2.sh` 里同一组发布公钥验 `SHA256SUMS.txt` 的 Ed25519 签名,再逐个文件核对 SHA256。不通过就停。
3. 先在隔离目录试:程序解压到临时目录;两个 zip 解到同一个种子目录,再把程序包里的 `runtime/bin/luajit`、`lua-utf8.so` 复制到种子目录的 `bin/`;然后 `POB2_RUNTIME_DIR=<临时目录> POB2_DAEMON_PORT=<空闲端口> <新 pob2> --offline bootstrap --from-dir <种子目录>`。只设这两个变量:多设 `POB2_DATA_DIR` 会让桥接数据装不进去,报“找不到引擎”。
4. 用隔离实例跑真引擎测试:`POB2_BIN=<新 pob2> POB2_RUNTIME_DIR=<临时目录> POB2_DAEMON_PORT=<端口> POE2RADAR_REAL_POB=1 python -m pytest -q`,并挑一份存档(`data/research/market/`)新旧各算一遍,看基线和增益变没变。变了就按 RR6、RR7 撤回或重算受影响的结论。
5. 切换:确认没有模拟在跑(`pgrep -fl "pob2 _daemon"`;别的会话的进程不要停,等它跑完),整个目录备份成 `~/.local/share/pob4agents2.bak-v<旧版本>-<日期>`,替换 `bin/`,再用新程序 `--offline bootstrap --from-dir <种子目录>` 装引擎数据。
6. 改 `data/ref/sources.yaml` 里 `pob4agents` 和 `pob2-engine` 的 `current`,跑全量测试(带 `POE2RADAR_REAL_POB=1`),开 PR。

回退:停掉 pob2 后台进程,把备份目录换回原位。

2026-12-18 从 0.2.8 升到 0.2.19:0.2.9–0.2.19 各版的 PoB2 引擎都还钉在 `3d6df1a6`(PobTools-zh `data-30`),引擎数据和 0.2.8 逐字节相同,只换了程序。
Blade of Night / Shadow Assault 主 DPS 新旧一致。备份在 `~/.local/share/pob4agents2.bak-v0.2.8-2026-12-18`。
所以 1.0 新词条(暗影上限、Final Strikes、穿刺上限等)仍未解析,要等 pob4agents 换新的 PoB2 钉点。
重新用官方安装脚本装时设 `POB2_VERSION=0.2.19` 固定版本,别装到未验证的新版。
