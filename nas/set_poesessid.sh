#!/usr/bin/env bash
# 凭据录入(护栏 S2):由你本人在 NAS 上运行,输入不回显,任何 agent 都不经手。
#   ssh -t nas-remote 'sudo bash <NAS 项目目录>/app/nas/set_poesessid.sh'
set -euo pipefail
DIR="$(cd "$(dirname "$0")/../.." && pwd)"   # 脚本位于 <项目目录>/app/nas/
install -d -m 700 -o root -g root "$DIR/secret"
install -d -m 755 "$DIR/state"
read -rs -p "粘贴 POESESSID(输入不会显示,回车结束): " V; echo
if ! [[ "$V" =~ ^[A-Za-z0-9]{20,64}$ ]]; then
  unset V; echo "格式看起来不对(应为一串字母数字),未写入。"; exit 1
fi
umask 077
printf '%s' "$V" > "$DIR/secret/poesessid"
unset V
chown root:root "$DIR/secret/poesessid"; chmod 600 "$DIR/secret/poesessid"
rm -f "$DIR/state/session.lock"
echo "已写入:仅 root 可读(600)。失效锁已清除。"
