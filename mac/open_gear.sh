#!/bin/bash
# 打开最新的装备页(先拉一次仓库)。用法:bash mac/open_gear.sh
REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO" && git pull --rebase --autostash -q || echo "git pull 失败,打开本地已有版本"
open "$REPO/reports/gear/index.html"
