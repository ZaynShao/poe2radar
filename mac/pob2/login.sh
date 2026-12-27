#!/bin/bash
# PoB2 授权失效后重新登录:打开 PoB2 → 按下它的授权按钮 → 浏览器弹出官网授权页 → 你点同意 → 接着导入角色并退出。
# 用法:bash mac/pob2/login.sh [角色名] [联赛];授权还有效时不弹浏览器,等于普通刷新。
# “同意”只能由用户本人点,60 秒内有效;不要放进定时任务。
echo "授权失效的话,浏览器会弹出官网授权页,请在 60 秒内点同意。"
POE2RADAR_LOGIN=1 exec bash "$(dirname "$0")/refresh_build.sh" "$@"
