#!/bin/bash
# 发布当前 Git 中有确切来源的价签。支持已挂载的共享或已有 SSH 别名；不安装组件或改 NAS 权限。
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO"
if [ ! -f mac/nas.conf ]; then exit 0; fi
. mac/nas.conf
slug="${NAS_LEAGUE_SLUG:-}"
mounted="${NAS_LABELS_ROOT:-}"
mount_point="${NAS_LABELS_MOUNT_POINT:-}"
ssh_host="${NAS_LABELS_SSH_HOST:-}"
ssh_root="${NAS_LABELS_SSH_ROOT:-}"
if [ -z "$mounted$mount_point$ssh_host$ssh_root" ]; then exit 0; fi
if [[ ! "$slug" =~ ^[a-z0-9]+$ ]]; then echo 'NAS 价签联赛 slug 无效' >&2; exit 1; fi
if [ -n "$mounted" ] && [ -n "$ssh_host$ssh_root" ]; then echo '只能配置一种 NAS 发布方式' >&2; exit 1; fi
PY="${POE2RADAR_PYTHON:-$REPO/.venv/bin/python}"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
csv="data/labels/$slug/names.csv"
# names.csv 与 CX 原始来源都从修改 CSV 的同一提交取，不能用更晚的 CX 时间给旧 CSV 洗新。
rev="$(git log -1 --format=%H HEAD -- "$csv")"
[ -n "$rev" ] || { echo "Git 尚无 $csv" >&2; exit 1; }
git show "$rev:$csv" > "$tmp/names.csv"
cx="$(git ls-tree -r --name-only "$rev" -- "data/cx/$slug/" | grep -E '/[0-9]{4}-[0-9]{2}-[0-9]{2}/[0-9]{2}\.json\.gz$' | LC_ALL=C sort | tail -1)"
[ -n "$cx" ] || { echo "该批次缺少同联赛成交来源: $rev" >&2; exit 1; }
source_utc="$(git show "$rev:$cx" | "$PY" -c '
import gzip, json, sys
from datetime import datetime
doc = json.load(gzip.GzipFile(fileobj=sys.stdin.buffer))
slug = "".join(c for c in doc.get("league", "").lower() if c.isalnum())
if slug != sys.argv[1]:
    raise SystemExit("同提交的 CX 来源联赛不符")
value = doc["hour_utc"]
print(datetime.fromisoformat(value.replace("Z", "+00:00")).strftime("%Y-%m-%dT%H:%M:%SZ"))
' "$slug")"
if [[ ! "$source_utc" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$ ]]; then exit 1; fi
dry=""
if [ "${1:-}" = "--dry-run" ]; then dry="--dry-run"; fi
if [ -n "$mounted" ]; then
  # 不允许写到未挂载时残留的本地空目录。要求实际 SMB 挂载点，且目标位于其下。
  if [ -z "$mount_point" ] || [[ "$mounted" != "$mount_point/"* ]] || ! mount -t smbfs | grep -F " on $mount_point (smbfs" >/dev/null; then
    echo '未验证到预期 SMB 挂载，保留 NAS 原版' >&2; exit 1
  fi
  "$PY" -m poe2radar.naspublish --league "$slug" --csv "$tmp/names.csv" --nas-root "$mounted" --source-utc "$source_utc" ${dry:+$dry}
else
  # 远端参数只用单个、不含 shell 元字符的 SSH 别名和已存在的数据目录。
  if [[ ! "$ssh_host" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]] || [[ ! "$ssh_root" =~ ^/[A-Za-z0-9_./-]+/price-labels$ ]] || [[ "/$ssh_root/" == *"/../"* ]]; then
    echo 'NAS SSH 配置无效: use a configured SSH alias and an existing price-labels root' >&2; exit 1
  fi
  cp poe2radar/naspublish.py "$tmp/naspublish.py"
  remote='set -eu; umask 077; base="$1"; league="$2"; source="$3"; dry="${4:-}"; test -d "$base" || { echo "NAS price-labels root not found" >&2; exit 1; }; tmp=$(mktemp -d); trap '"'"'rm -rf -- "$tmp"'"'"' EXIT; tar -xf - -C "$tmp"; python3 "$tmp/naspublish.py" --league "$league" --csv "$tmp/names.csv" --nas-root "$base" --source-utc "$source" ${dry:+$dry}'
  # 远端命令由固定脚本及上面严格校验过的参数组成。归档只包含该批次 CSV 和发布模块。
  tar -C "$tmp" -cf - naspublish.py names.csv | ssh -o BatchMode=yes -o ConnectTimeout=8 "$ssh_host" "sh -c '$(
    printf '%s' "$remote" | sed "s/'/'\\\\''/g"
  )' sh $ssh_root $slug $source_utc $dry"
fi
