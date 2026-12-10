#!/usr/bin/env bash
# 探针⑦:凭据隔离检查。只输出 通过/不通过,绝不打印凭据内容。
set -uo pipefail
DIR="$(cd "$(dirname "$0")/../.." && pwd)"   # 脚本位于 <项目目录>/app/nas/
F="$DIR/secret/poesessid"
ok=1
[ -f "$F" ] || { echo "未录入凭据(跳过内容相关检查)"; }
perm=$(stat -c '%a %U' "$F" 2>/dev/null || echo "missing"); echo "权限: $perm"; [ "$perm" = "600 root" ] || ok=0
sudo -u nobody test -r "$F" 2>/dev/null && { echo "不通过:非 root 用户可读"; ok=0; } || echo "通过:非 root 用户不可读"
for c in $(docker ps --format '{{.Names}}'); do
  [ "$c" = "poe-trade" ] && continue
  if [ "$(docker inspect -f '{{.HostConfig.Privileged}}' "$c")" = "true" ]; then
    echo "不通过:容器 $c 是特权模式,理论上能读到宿主上的任何文件(包括凭据)"; ok=0
  fi
  if docker inspect -f '{{range .Mounts}}{{.Source}}{{"\n"}}{{end}}' "$c" | grep -q "docker\.sock"; then
    echo "不通过:容器 $c 挂载了 docker.sock,能借 Docker 读到凭据"; ok=0
  fi
  if docker inspect -f '{{range .Mounts}}{{.Source}}{{"\n"}}{{end}}' "$c" | grep -qE "^(/|/tmp|/tmp/zfsv3|/tmp/zfsv3/nvme11|$(dirname "$(dirname "$DIR")")|$(dirname "$DIR")|$DIR|$DIR/secret)/?$"; then
    echo "不通过:容器 $c 挂载了包含凭据的上级目录"; ok=0
  else
    echo "通过:容器 $c 看不到凭据目录"
  fi
done
[ -f "$F" ] && grep -rIl --exclude-dir=secret -F -f "$F" "$DIR" 2>/dev/null | head -1 | grep -q . && { echo "不通过:凭据出现在 secret 以外的文件里"; ok=0; } || echo "通过:secret 以外的目录(app/state/tools/pob2home)里没有凭据"
[ $ok = 1 ] && echo "结论:隔离检查通过" || echo "结论:隔离检查不通过"
