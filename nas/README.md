# NAS 运行手册(poe-trade)

NAS 在本项目里只做一件事:**保管官网会话凭据(POESESSID),用它搜交易网站**,包括 pob4agents 的权重升级搜索。结果只往外推,NAS 不开任何入站端口。红线和凭据护栏 S1–S7 见仓库根目录的 `CLAUDE.md`。

## 目录结构

项目目录位于 NAS 数据根下的 `poe2radar/`(下文称“项目目录”)。脚本都按自身位置推算项目目录,所以仓库里不写死路径。

| 路径 | 属主/权限 | 内容 |
|---|---|---|
| `app/` | 登录用户 | 从仓库拷来的代码:`poe2radar/` 包和本目录 `nas/` |
| `secret/` | root,700 | `poesessid`(root,600)。**只有它放凭据** |
| `state/` | root | 运行输出:`probes/` 探针结果、`session.lock`(凭据失效锁) |
| `tools/` | 登录用户 | `pob2-<版本>/`(pob4agents 发布包,只解压不在宿主上执行),软链 `pob2` 指向当前版本 |
| `pob2home/` | root | pob2 在容器里的 HOME:引擎、已加载的 build |

## 脚本一览

| 脚本 | 在哪运行 | 作用 |
|---|---|---|
| `set_poesessid.sh` | NAS,**由用户本人**用 `sudo` 运行 | 隐藏输入录入凭据(S2),写入 `secret/poesessid`,同时清除失效锁 |
| `run.sh [--anon] <命令>` | NAS,sudo | 一次性 `python:3.12-slim` 容器,运行 `poe2radar` 的交易任务和探针,代理变量清空、直连。默认是 `poe-trade` 容器,凭据只读挂载;`--anon` 起 `poe-trade-anon` 容器,**不挂凭据**(P1 起日常抽样都用它) |
| `run_pob2.sh '<命令>'` | NAS,sudo | 一次性 `poe2radar/pob2-runtime:1` 容器,运行 pob2,只有访客模式。`--auth` 已于 12-11 停用(S1 补漏:第三方代码不持有凭据) |
| `pob2.Dockerfile` | NAS 构建一次 | 运行时镜像:ubuntu 24.04 + `libatomic1`。pob2 本体以只读方式挂载,不打进镜像 |
| `fetch_pob2.sh <版本>` | NAS,登录用户 | 下载 pob4agents 发布包。先做 openssl 自检,再验 Ed25519 签名和 SHA256,全部通过才解压;宿主上不执行它 |
| `fetch_pob2.sh selftest <版本>` | NAS | 签名反向测试:真签名必须通过,篡改副本必须被拒绝 |
| `check_isolation.sh` | NAS,sudo | 隔离检查,只输出通过或不通过,绝不打印凭据内容(见下文) |

## 首次部署

以下命令在 Mac 上、仓库根目录执行。`$P` 代表 NAS 上的项目目录。

```bash
# 1. 拷代码(之后每次改 nas/ 或 poe2radar/ 都重拷一次)
tar --exclude='__pycache__' -czf - poe2radar nas | ssh nas-remote "tar -xzf - -C $P/app"
# 2. 拉 Python 镜像,构建 pob2 运行时镜像
ssh nas-remote "sudo docker pull python:3.12-slim && cd $P/app/nas && sudo docker build -t poe2radar/pob2-runtime:1 -f pob2.Dockerfile ."
# 3. 安装 pob4agents(版本号以上游 releases 为准)
ssh nas-remote "bash $P/app/nas/fetch_pob2.sh 0.1.14"
# 4. 用户本人录入凭据(交互,输入不回显)
ssh -t nas-remote "sudo bash $P/app/nas/set_poesessid.sh"
# 5. 隔离检查
ssh nas-remote "sudo bash $P/app/nas/check_isolation.sh"
```

## 日常命令

```bash
# 登录态搜索探针:搜一次、取一次详情,打印限速头
ssh nas-remote "sudo bash $P/app/nas/run.sh python -m poe2radar.probes.session_probe --league Standard"
# pob2 访客模式。pob2 有 daemon,多条命令要放在同一个容器里顺序执行
ssh nas-remote "sudo bash $P/app/nas/run_pob2.sh 'pob2 bootstrap; pob2 load <build 链接>; pob2 summary'"
# 匿名任务(不挂凭据),例如拉 trade2 元数据
ssh nas-remote "sudo bash $P/app/nas/run.sh --anon python -m poe2radar.refdata --out /state/ref --lock /state/anon.lock"
# pob2 登录态权重搜索已停用;接法见 P3 计划(pob4agents 只生成查询,由 poe-trade 白名单客户端执行)
```

## 凭据:录入、失效与泄露

- **录入**:只能由用户本人运行 `set_poesessid.sh`。任何 agent 都不经手凭据,也不读取或回显它。获取方法:在浏览器隐私窗口登录 pathofexile.com,在开发者工具的 Cookies 里复制 `POESESSID`,然后直接关闭窗口,**不要点退出**。
- **失效**:`poe2radar/trade.py` 遇到 401 或 403 会写 `state/session.lock` 并停止,之后不再发请求、不自动重试(S5)。用户重新录入后,锁会被清除。pob2 遇到同样情况会自动降级为访客模式,并给出提示。
- **泄露**:在官网退出登录,凭据立即作废。必要时再改密码,然后重新录入。

## pob4agents 安装与升级

- 升级:运行 `fetch_pob2.sh <新版本>`,软链 `tools/pob2` 会切到新版本,旧版本目录保留,可以手动删除。
- 2026-12-10 实测:GitHub 下载偶尔被代理断开,脚本自带重试可以解决。GitCode 镜像(`POB2_SOURCE=gitcode`)下载 `SHA256SUMS.txt` 返回 403,暂时不可用。pob2 的引擎用 `pob2 bootstrap --source gitcode` 可以正常拉取。
- 上游代码审查记录(commit `ae23210`):凭据只发往 `www.pathofexile.com`;trade2 只调用 search 和 fetch;没有私聊、传送调用,也没有遥测;只有显式执行 `cookbook submit` 时才会向作者站点上传数据。**不要用 cookbook 相关命令。**

## 隔离检查(探针⑦)

`check_isolation.sh` 检查以下几项:
- 凭据文件权限是否为 600 且属主为 root;
- 非 root 用户能否读到它;
- 每个运行中的容器有没有开特权模式、有没有挂载 `docker.sock`、有没有挂载凭据的任何上级目录;
- `secret/` 以外的目录(app、state、tools、pob2home)里有没有出现凭据。

## 2026-12-10 实测数据

- 交易网站限额(每个时间窗口):
  - 匿名(Mac 经代理,只有 Ip 规则):search 为 5/10s、15/60s、30/300s、600/6h;fetch 为 12/4s、16/12s、50/300s、1000/6h。
  - 登录(NAS 直连,Account 和 Ip 两条规则):search 为 Account 3/5s,外加 Ip 8/10s、15/60s、60/300s、600/3h;fetch 为 Account 6/4s,外加 Ip 12/4s、16/12s、100/300s、1000/3h。
- 一次 `pob2 trade recommend --fetch 20`:实际走的是登录态权重搜索(`authTier=auth`);请求数为 1 次 search 加 2 次 fetch(由紧接着跑的探针读限速计数器反推);耗时约 9 秒;没有触发限速。
- NAS 直连 pathofexile.com 比走默认代理快(0.7 秒对 3.6 秒),所以容器一律清空代理变量。

## 已知问题

1. **wechat 容器是特权模式**(属于阿管项目)。理论上它能读到宿主上的任何文件,所以隔离检查当前结论是“不通过”。需要用户决定:给它去掉特权,还是接受这个风险。本项目不改动它。
2. **pob2 不会主动按限速头控速**。单次调用只发几个请求,但调用频率必须由我们这边控制,不能高频循环调用。
3. **pob2 的“红字闸门”(RED-TEXT-GATE)**:build 里有 PoB 模拟不了的词缀行时,pob2 要求先由人确认,才能信任换装和市场推荐的结果。用样例 build 测试时两个槽位都给出 0 件升级,要用用户自己的 build 并完成确认后再评估推荐质量。
4. NAS 的默认代理(privoxy)跑在阿管的 `openclaw-codex` 容器里。本项目的容器都直连,不受它停机影响;但 `fetch_pob2.sh` 在宿主上运行,会走这个代理。
5. 不要用 `sudo setsid nohup … &` 把任务放到后台:ssh 一断开,进程就会被静默杀掉。长任务改用 `sudo systemd-run --unit=… --collect`(阿管迁移支线踩过这个坑)。
