#!/bin/bash
# 把要发布的过滤器放进剪贴板,并在浏览器打开你的官网过滤器管理页;由你本人粘贴、保存(F3c)。
# 程序和 Dots 都不登录你的 PoE 账号,所以这一步只能你来点。
#   bash mac/publish_filter.sh          发布主分支最新的 filters/poe2radar.filter
#   bash mac/publish_filter.sh 3        发布第 3 档(1–6)
#   bash mac/publish_filter.sh pr 3     从 PR #3 的分支生成(不合并),用于演示或试用
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO"
mkdir -p state/publish
OUT="state/publish/poe2radar.filter"
if [ "${1:-}" = "pr" ]; then
  N="${2:?用法: publish_filter.sh pr <PR 编号>}"
  BR="$(gh pr view "$N" --repo ZaynShao/poe2radar --json headRefName --jq .headRefName)"
  git fetch -q origin "$BR"
  git show "origin/$BR:strategy/rules.yaml" > state/publish/rules.yaml
  .venv/bin/python -m poe2radar.filtergen --strategy state/publish/rules.yaml --out "$OUT"
  SRC="PR #$N($BR)"
else
  git pull -q --rebase --autostash || echo "git pull 失败,用本地版本"
  if [ -n "${1:-}" ] && [ "$1" != "pr" ]; then
    SRCF="$(ls filters/poe2radar-"$1"-*.filter 2>/dev/null | head -1 || true)"
    [ -n "$SRCF" ] || { echo "没有第 $1 档(可选 1–6)"; exit 1; }
    cp "$SRCF" "$OUT"; SRC="主分支第 $1 档($(basename "$SRCF"))"
  else
    cp filters/poe2radar.filter "$OUT"; SRC="主分支"
  fi
fi
osascript -e "set the clipboard to (read POSIX file \"$REPO/$OUT\" as «class utf8»)"
echo "已把$SRC的过滤器复制到剪贴板($(wc -c < "$OUT" | tr -d ' ') 字节)。"
if [ -f state/account.txt ]; then
  ENC="$(python3 -c 'import sys,urllib.parse;a=open("state/account.txt").read().strip();print(urllib.parse.quote(a.replace(" ","+").replace("#","-"),safe="+-"))')"
  open "https://www.pathofexile.com/account/view-profile/$ENC/item-filters"
fi
echo "接下来:在打开的页面找到对应的 poe2radar 过滤器 → Edit → 清空原内容并粘贴 → 保存(官网会做语法校验);游戏里在过滤器下拉框旁点刷新。"
