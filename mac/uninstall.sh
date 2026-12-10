#!/bin/bash
# 卸载 launchd 定时任务
LABEL=com.poe2radar.daily
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null && echo "已停止 $LABEL" || echo "$LABEL 未在运行"
rm -f "$HOME/Library/LaunchAgents/$LABEL.plist" && echo "已删除 plist"
