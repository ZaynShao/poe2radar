#!/bin/bash
# launchd 每天 10:05、16:05、22:05(本机时间)调用;Mac 睡眠错过时醒来补跑一次。
# 流程:拉代码 → 模板抽样(匿名直连)→ 仓库正则 → 你的挂单(含调价建议、X6 台账)→ 每日摘要 → 提交推送。日志在 state/logs/。
set -uo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO" || exit 1
mkdir -p state/logs
exec >>"state/logs/daily-$(date +%Y%m%d-%H%M).log" 2>&1
echo "== $(date '+%F %T') 开始 =="
PY="$REPO/.venv/bin/python"
git pull --rebase --autostash -q || echo "git pull 失败,继续用本地数据"
# GitHub 定时触发对新仓库很不可靠(12-10 到 12-12 只触发过 1 次):每次顺手手动触发价格采集,保证每天至少 3 次
GH="$(command -v gh || echo /opt/homebrew/bin/gh)"
"$GH" workflow run collect-prices || echo "触发价格采集失败(gh 未登录或无网络),不影响其余步骤"
# 数据新鲜度检查在 GitHub Actions 上跑(能连上游),定时触发不可靠,这里每轮顺手触发一次
"$GH" workflow run freshness || echo "触发数据新鲜度检查失败,不影响其余步骤"
if "$PY" -m poe2radar.refdata; then REFDATA_OK=1; else REFDATA_OK=0; echo "元数据刷新失败,沿用旧的 data/ref"; fi
# 记下只有 Mac 知道的事(元数据最后刷新成功的时间、本机 pob2 程序),新鲜度检查据此判断 data/ref 有没有过时
"$PY" -m poe2radar.freshness mac-facts --refdata-ok "$REFDATA_OK" || echo "记录本机事实失败"
"$PY" -m poe2radar.templates || echo "!! 模板校验未通过(开服后 stat 表可能变了),出错的模板会在抽样时被跳过,请按报错排查"
"$PY" -m poe2radar.sample --league auto || echo "抽样中途停止(见上方原因)"
"$PY" -m poe2radar.stashregex --league auto || echo "仓库正则生成失败"
"$PY" -m poe2radar.listings --league auto || echo "挂单追踪失败"
"$PY" -m poe2radar.digest --league auto || echo "摘要生成失败"
# 收到用户的 build 刷新请求时,在 main 上提交 requests/build_refresh(内容可为空或写角色名);这里执行后删除请求
if [ -f requests/build_refresh ]; then
  CHAR_REQ="$(tr -d '\n' < requests/build_refresh)"
  REFRESH_EXIT=0
  bash mac/pob2/refresh_build.sh ${CHAR_REQ:+"$CHAR_REQ"} || REFRESH_EXIT=$?
  if [ "$REFRESH_EXIT" -eq 0 ]; then
    git rm -q requests/build_refresh
  elif [ "$REFRESH_EXIT" -eq 4 ]; then
    echo "build_refresh: 刷新忙碌(exit 4),保留请求"
  else
    echo "build_refresh: 刷新失败(exit $REFRESH_EXIT),保留请求"
  fi
fi
"$PY" -m poe2radar.gear || echo "装备门槛生成失败(目标清单校验没过?见上方原因,请让 Duet 修)"
for path in data/ref data/templates data/listings reports/digest reports/stash-regex.md data/builds data/gear reports/gear requests; do [ -e "$path" ] && git add -A -- "$path"; done
if git diff --cached --quiet; then
  echo "没有新数据"
else
  git commit -q -m "data: 模板抽样与每日摘要 $(date -u +%Y-%m-%dT%H:%MZ)"
  # 推送用 gh 的登录凭据(存在 ~/.config/gh/hosts.yml),不走钥匙串:12-18 起 login 钥匙串打不开,osxkeychain 一直报 -25293
  git pull --rebase --autostash -q && git -c credential.helper= -c credential.helper="!$GH auth git-credential" push -q || echo "git push 失败,下次再推"
fi
# NAS 价签发布：可选；从同一 Git 提交取 CSV 与真实来源，不影响其他日常流程。
bash mac/publish_price_labels.sh || echo "NAS 价签发布失败，保留旧版(见上方原因)"
echo "== $(date '+%F %T') 结束 =="
