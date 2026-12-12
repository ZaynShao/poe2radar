#!/bin/bash
# 下载 NeverSink(PoE2)固定版本的 1–6 档过滤器到 vendor/neversink/tiers/,第 2 档另存 vendor/neversink/semi-strict.filter。
# 用法:bash scripts/fetch_neversink.sh [版本];不给版本时读 scripts/neversink.ref(固定版本的唯一出处)
set -euo pipefail
REF="${1:-$(tr -d '[:space:]' < "$(dirname "$0")/neversink.ref")}"
REPO="NeverSinkDev/NeverSink-Filter-for-PoE2"
mkdir -p vendor/neversink/tiers
for t in 1-REGULAR 2-SEMI-STRICT 3-STRICT 4-VERY-STRICT 5-UBER-STRICT 6-UBER-PLUS-STRICT; do
  name="$(echo "$t" | tr 'A-Z' 'a-z')"
  curl -fsSL --retry 3 -o "vendor/neversink/tiers/$name.filter" \
    "https://raw.githubusercontent.com/$REPO/$REF/NeverSink%27s%20filter%202%20-%20$t.filter"
done
cp vendor/neversink/tiers/2-semi-strict.filter vendor/neversink/semi-strict.filter
echo "NeverSink $REF:已下载 1–6 档"
