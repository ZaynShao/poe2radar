#!/usr/bin/env bash
# 在一次性容器里运行 pob4agents 的 pob2。宿主上不执行它。
#   sudo bash run_pob2.sh '<容器内要执行的命令序列>'
# 只有访客模式:不挂凭据。--auth 已停用(S1 补漏:第三方代码一律不持有凭据);
# P3 的权重搜索改为 pob4agents 只生成查询,由 poe-trade 的白名单客户端执行。
# 交易网站请求走直连(清空代理变量);engine 用 --source gitcode 拉取。
set -euo pipefail
DIR="$(cd "$(dirname "$0")/../.." && pwd)"   # 脚本位于 <项目目录>/app/nas/
if [ "${1:-}" = "--auth" ]; then
  echo "已停用:pob4agents 不得持有凭据(S1)。P3 改为它只生成查询,由 poe-trade 的白名单客户端执行。" >&2
  exit 2
fi
CMD="${1:?用法: run_pob2.sh '<命令>'}"
TOOL="$(readlink -f "$DIR/tools/pob2")"
mkdir -p "$DIR/pob2home"
args=(--rm --name poe-pob2
  -e HTTP_PROXY= -e HTTPS_PROXY= -e http_proxy= -e https_proxy= -e ALL_PROXY= -e all_proxy=
  -e HOME=/home/pob2 -e PATH=/opt/pob2:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
  -v "$TOOL:/opt/pob2:ro" -v "$DIR/pob2home:/home/pob2")
exec docker run "${args[@]}" poe2radar/pob2-runtime:1 bash -c "${CMD}"
