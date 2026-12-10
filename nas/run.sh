#!/usr/bin/env bash
# 在 NAS 上以一次性容器运行 poe2radar 的交易任务(护栏 S1:只有这个容器挂载凭据)。
# 不走代理:直连家用宽带(实测直连更快),并显式清空代理变量。
#   sudo bash run.sh python -m poe2radar.probes.session_probe --league Standard
set -euo pipefail
DIR="$(cd "$(dirname "$0")/../.." && pwd)"   # 脚本位于 <项目目录>/app/nas/
exec docker run --rm --name poe-trade \
  -e HTTP_PROXY= -e HTTPS_PROXY= -e http_proxy= -e https_proxy= -e ALL_PROXY= -e all_proxy= \
  -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$DIR/app:/app:ro" -v "$DIR/state:/state" \
  -v "$DIR/secret/poesessid:/run/secrets/poesessid:ro" \
  -w /app python:3.12-slim "$@"
