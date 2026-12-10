#!/usr/bin/env bash
# 在一次性容器里运行 pob4agents 的 pob2。宿主上不执行它。
#   sudo bash run_pob2.sh [--auth] '<容器内要执行的命令序列>'
# 不带 --auth:不挂凭据(访客模式)。带 --auth:凭据以只读文件挂入,
# 容器内读进 pob2 进程的环境变量(pob2 读取后会立即清除),不进 Docker 配置。
# 交易网站请求走直连(清空代理变量);engine 用 --source gitcode 拉取。
set -euo pipefail
DIR="$(cd "$(dirname "$0")/../.." && pwd)"   # 脚本位于 <项目目录>/app/nas/
AUTH=0
if [ "${1:-}" = "--auth" ]; then AUTH=1; shift; fi
CMD="${1:?用法: run_pob2.sh [--auth] '<命令>'}"
TOOL="$(readlink -f "$DIR/tools/pob2")"
mkdir -p "$DIR/pob2home"
args=(--rm --name poe-pob2
  -e HTTP_PROXY= -e HTTPS_PROXY= -e http_proxy= -e https_proxy= -e ALL_PROXY= -e all_proxy=
  -e HOME=/home/pob2 -e PATH=/opt/pob2:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
  -v "$TOOL:/opt/pob2:ro" -v "$DIR/pob2home:/home/pob2")
if [ "$AUTH" = 1 ]; then
  args+=(-v "$DIR/secret/poesessid:/run/secrets/poesessid:ro")
  PRE='export POB2_POESESSID="$(cat /run/secrets/poesessid)"; '
else
  PRE=''
fi
exec docker run "${args[@]}" poe2radar/pob2-runtime:1 bash -c "${PRE}${CMD}"
