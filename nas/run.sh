#!/usr/bin/env bash
# 在 NAS 上以一次性容器运行 poe2radar 的交易任务。
#   sudo bash run.sh <命令>          带凭据:容器 poe-trade,凭据只读挂入(护栏 S1:只有这个容器挂凭据)
#   sudo bash run.sh --anon <命令>   匿名:容器 poe-trade-anon,不挂凭据文件,设 POE2RADAR_ANON=1
# 不走代理:直连家用宽带(实测直连更快),并显式清空代理变量。
set -euo pipefail
DIR="$(cd "$(dirname "$0")/../.." && pwd)"   # 脚本位于 <项目目录>/app/nas/
ANON=0
if [ "${1:-}" = "--anon" ]; then ANON=1; shift; fi
args=(--rm
  -e HTTP_PROXY= -e HTTPS_PROXY= -e http_proxy= -e https_proxy= -e ALL_PROXY= -e all_proxy=
  -e PYTHONDONTWRITEBYTECODE=1
  -v "$DIR/app:/app:ro" -v "$DIR/state:/state")
if [ "$ANON" = 1 ]; then
  args+=(--name poe-trade-anon -e POE2RADAR_ANON=1)
else
  args+=(--name poe-trade -v "$DIR/secret/poesessid:/run/secrets/poesessid:ro")
fi
exec docker run "${args[@]}" -w /app python:3.12-slim "$@"
