#!/bin/bash
# 用 PoB2 自己的授权自动导入角色并保存(P1-Task14),结果写到 data/builds/。
# 用法:bash mac/pob2/refresh_build.sh [角色名] [联赛];缺省角色名读 state/character.txt,再缺省取 PoB2 上次导入的角色。
# PoB2 窗口会弹出 10–20 秒后自动退出。失败(未授权、超时)时退出码非 0,data/ 不变。
# 并发保护:mkdir 锁(state/refresh_build.lock)。已占用退出码 4,绝不删除预存在的锁(含空锁);
# 陈旧锁须在确认无在运行的 refresh/PoB2 后手动 rmdir state/refresh_build.lock。
set -uo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
APP="${POB2_APP:-/Applications/Path of Building (PoE2).app}"
BIN="$APP/Contents/MacOS/PathOfBuilding-PoE2"
CHAR="${1:-$(cat "$REPO/state/character.txt" 2>/dev/null || true)}"
LEAGUE="${2:-}"
OUT="$REPO/state/pob2"
LOCK="$REPO/state/refresh_build.lock"
LOCK_OWNED=0

mkdir -p "$REPO/state"

if ! mkdir "$LOCK" 2>/dev/null; then
  echo "refresh_build: 忙碌——锁 $LOCK 已存在,退出。陈旧锁需手动确认无在运行的 refresh/PoB2 后再 rmdir。"
  exit 4
fi
LOCK_OWNED=1
echo $$ >"$LOCK/pid"
trap 'if [ "$LOCK_OWNED" = 1 ]; then rm -f "$LOCK/pid"; rmdir "$LOCK" 2>/dev/null || true; fi' EXIT

# PoB2 的授权凭据续期时会换新;两个实例同时开着,后退出的那个会把旧凭据写回、导致授权失效,所以必须先关掉手动打开的 PoB2。
if pgrep -f "Contents/MacOS/PathOfBuilding-PoE2" >/dev/null; then
  echo "PoB2 正开着,请先关闭再运行(两个实例同时写设置会让授权失效)"; exit 3
fi
rm -rf "$OUT" && mkdir -p "$OUT"
touch "$OUT/.started"
cd "$OUT"
env POE2RADAR_AUTOIMPORT=1 POE2RADAR_OUT="$OUT" ${CHAR:+POE2RADAR_CHAR="$CHAR"} ${LEAGUE:+POE2RADAR_LEAGUE="$LEAGUE"} \
  "$BIN" >"$OUT/pob2.log" 2>&1 &
PID=$!
for _ in $(seq 1 180); do
  kill -0 "$PID" 2>/dev/null || break
  sleep 1
done
kill "$PID" 2>/dev/null && echo "PoB2 超过 180 秒未退出,已结束进程"
cd "$REPO"
# PoB2 会把最近一次官方 API 响应(这里是角色原始数据,不含 token)写到它的工作目录;Mac 版启动后会切到应用包里的 src/。
# 只收本次运行新写的那份,留在 state/(不进 git):PoB2 认不出的技能宝石靠它补回(见 poe2radar/builds.py)。
for RAW in "$OUT/poe_api_response.json" "$APP/Contents/Resources/src/poe_api_response.json"; do
  if [ "$RAW" -nt "$OUT/.started" ]; then cp "$RAW" "$OUT/character.json"; break; fi
done
"$REPO/.venv/bin/python" -m poe2radar.builds --pob2-out "$OUT"
