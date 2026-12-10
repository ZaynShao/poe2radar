#!/bin/bash
# 把 poe2radar 自动导入钩子装进 PoB2 Mac 版(P1-Task14)。PoB2 每次更新后重跑一次。
# 只做三件事:复制钩子文件;在 Main.lua 末尾加一段“仅当 POE2RADAR_AUTOIMPORT=1 时加载钩子”的补丁;本机 ad-hoc 重新签名。
# 平时手动打开 PoB2 时不设这个环境变量,钩子完全不生效。
set -euo pipefail
APP="${POB2_APP:-/Applications/Path of Building (PoE2).app}"
SRC="$APP/Contents/Resources/src"
HERE="$(cd "$(dirname "$0")" && pwd)"
[ -f "$SRC/Modules/Main.lua" ] || { echo "找不到 $SRC/Modules/Main.lua,PoB2 没装在默认位置?可用 POB2_APP 指定" >&2; exit 1; }
cp "$HERE/poe2radar_autoimport.lua" "$SRC/poe2radar_autoimport.lua"
if ! grep -q 'poe2radar hook' "$SRC/Modules/Main.lua"; then
  python3 - "$SRC/Modules/Main.lua" <<'PY'
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
hook = '''-- poe2radar hook (begin):仅当环境变量 POE2RADAR_AUTOIMPORT=1 时加载自动导入钩子
if os.getenv("POE2RADAR_AUTOIMPORT") == "1" then
	local poe2radarOrigInit = main.Init
	main.Init = function(self, ...)
		poe2radarOrigInit(self, ...)
		LoadModule("poe2radar_autoimport", self)
	end
end
-- poe2radar hook (end)
'''
i = s.rstrip().rfind("return main")
assert i >= 0, "Main.lua 结尾不是 return main,PoB2 结构变了,钩子需要更新"
open(p, "w", encoding="utf-8").write(s[:i] + hook + s[i:])
PY
  echo "已给 Main.lua 打补丁"
else
  echo "Main.lua 已有补丁,只更新钩子文件"
fi
codesign --force --deep -s - "$APP"
echo "已安装钩子并本机重新签名:$APP"
