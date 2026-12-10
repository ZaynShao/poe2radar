#!/usr/bin/env bash
# 在 NAS 宿主上下载 pob4agents(PoE2)发布包:先验 Ed25519 签名和 SHA256,通过后才解压。
# 只下载、校验、解压,不在宿主上执行它的任何程序;程序只在一次性容器里跑(见 run_pob2.sh)。
#   bash fetch_pob2.sh 0.1.14            # 下载、校验、解压
#   bash fetch_pob2.sh selftest 0.1.14   # 只做签名反向测试:真签名须通过、篡改副本须失败,不安装
# 国内网络不稳时用上游官方镜像:POB2_SOURCE=gitcode(同一签名校验)。
# 公钥取自已审查的上游安装脚本 install-poe2.sh(commit ae23210)。
set -euo pipefail
DIR="$(cd "$(dirname "$0")/../.." && pwd)"   # 脚本位于 <项目目录>/app/nas/
MODE=install
if [ "${1:-}" = "selftest" ]; then MODE=selftest; shift; fi
VER="${1:?用法: fetch_pob2.sh [selftest] <版本号,如 0.1.14>}"
TAG="poe2-v$VER"
NAME="pob4agents2-$VER-linux-x64.tar.gz"
case "${POB2_SOURCE:-github}" in
  gitcode) BASE="https://gitcode.com/Path-of-Agents/pob4agents/releases/download/$TAG" ;;
  *) BASE="https://github.com/Path-of-Agents/pob4agents/releases/download/$TAG" ;;
esac
KEYS=(l3DsmkCT6mnqf8EjFab6lZobva70LpYNbj7NVhXVKGI= fvwea+k3NZ54EzRFCoMYgvZLy3XTkKGXxo2UPmsNZIM=)

T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
get() { curl -fsSL --retry 3 --retry-all-errors --max-time "$3" -o "$2" "$1"; }

verify() { # key-b64 msg-file sig-b64:成功返回 0
  local d; d="$(mktemp -d -p "$T")"
  { printf '%s\n' '-----BEGIN PUBLIC KEY-----'
    { printf '\060\052\060\005\006\003\053\145\160\003\041\000'; printf '%s' "$1" | openssl base64 -d -A; } | openssl base64 -A
    printf '\n%s\n' '-----END PUBLIC KEY-----'; } >"$d/pub.pem"
  printf '%s' "$3" | openssl base64 -d -A >"$d/sig"
  openssl pkeyutl -verify -pubin -inkey "$d/pub.pem" -rawin -in "$2" -sigfile "$d/sig" >/dev/null 2>&1
}
signed_by_release_key() { # msg-file sig-file
  local sig k; sig="$(tr -d ' \r\n' <"$2")"
  for k in "${KEYS[@]}"; do if verify "$k" "$1" "$sig"; then return 0; fi; done
  return 1
}

# 每次先用 RFC 8032 第 7.1 节 TEST 2 自检:正确消息须通过、篡改消息须失败,防止 openssl 行为异常时“永远通过”。
printf '\162' >"$T/rfc_ok"; printf '\162x' >"$T/rfc_bad"
RFC_KEY=PUAXw+hDiVqStwqnTRt+vJyYLM8uxJaMwM1V8Sr0Zgw=
RFC_SIG=kqAJqfDUyrhyDoILX2QlQKKye1QWUD+Ps3YiI+vbadoIWsHkPhWZbkWPNhPQ8R2MOHsurrQwKu6wDSkWErsMAA==
verify "$RFC_KEY" "$T/rfc_ok" "$RFC_SIG" || { echo "openssl 自检失败:正确签名验不过,放弃"; exit 1; }
if verify "$RFC_KEY" "$T/rfc_bad" "$RFC_SIG"; then echo "openssl 自检失败:篡改消息竟然通过,放弃"; exit 1; fi

get "$BASE/SHA256SUMS.txt" "$T/SHA256SUMS.txt" 300
get "$BASE/SHA256SUMS.txt.sig" "$T/SHA256SUMS.txt.sig" 300

if [ "$MODE" = selftest ]; then
  signed_by_release_key "$T/SHA256SUMS.txt" "$T/SHA256SUMS.txt.sig" || { echo "反向测试失败:真签名没通过"; exit 1; }
  echo "真签名:通过"
  cp "$T/SHA256SUMS.txt" "$T/tampered.txt"; printf '0000  %s\n' "$NAME" >>"$T/tampered.txt"
  if signed_by_release_key "$T/tampered.txt" "$T/SHA256SUMS.txt.sig"; then echo "反向测试失败:篡改副本竟然通过"; exit 1; fi
  echo "篡改副本:被拒绝"
  echo "签名反向测试通过"
  exit 0
fi

signed_by_release_key "$T/SHA256SUMS.txt" "$T/SHA256SUMS.txt.sig" \
  || { echo "签名校验失败:SHA256SUMS.txt 不是由发布密钥签名的,放弃安装"; exit 1; }
echo "签名校验通过"

get "$BASE/$NAME" "$T/$NAME" 900
want="$(awk -v n="$NAME" '$2 == n || $2 == "*" n { print $1; exit }' "$T/SHA256SUMS.txt")"
got="$(sha256sum "$T/$NAME" | cut -d' ' -f1)"
[ -n "$want" ] && [ "$want" = "$got" ] || { echo "SHA256 不匹配,放弃安装"; exit 1; }
echo "SHA256 校验通过:$got"

dest="$DIR/tools/pob2-$VER"
rm -rf "$dest.new"; mkdir -p "$dest.new"
tar -xzf "$T/$NAME" -C "$dest.new"
for f in pob2 cpu_worker.cjs assets/ssot/lua/headless_runner.lua runtime/bin/luajit; do
  [ -e "$dest.new/$f" ] || { echo "发布包结构不对:缺少 $f"; rm -rf "$dest.new"; exit 1; }
done
rm -rf "$dest"; mv "$dest.new" "$dest"
ln -sfn "pob2-$VER" "$DIR/tools/pob2"
echo "已解压到 $dest(未执行)"
