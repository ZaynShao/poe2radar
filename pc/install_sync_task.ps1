<#
安装 NAS 价签同步的计划任务(PC 端)。说明见 pc\README.md 第 8 节。
装两个任务,都在用户登录后跑(拿得到用户的 SMB 权限;登录触发自带网络/延迟容忍):
  poe2radar-labels-sync-logon:登录后延迟 2 分钟同步一次。
  poe2radar-labels-sync-watch:登录后常驻,低开销轮询;游戏从运行到全部退出时同步一次。
有风险(真写游戏)默认关:不加 -Apply 只演练;要真写加 -Apply。
只有显式配置了 $NasLabelsRoot 才有意义;没配会提示并仍按你选择装(装了也只会 disabled 跳过)。
不动原来的 poe2radar-price-labels 任务。启用 NAS 后若不想让旧任务再按 git 数据改游戏,
按 README 第 8 节停用它(可逆)。
注意:本文件必须保存为 UTF-8 带 BOM。
#>
param([switch]$Apply, [int]$PollSeconds = 15, [switch]$Uninstall)
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$logonTask = 'poe2radar-labels-sync-logon'
$watchTask = 'poe2radar-labels-sync-watch'

if ($Uninstall) {
    foreach ($t in $logonTask, $watchTask) {
        Unregister-ScheduledTask -TaskName $t -Confirm:$false -ErrorAction SilentlyContinue
    }
    Write-Host "已卸载 $logonTask 和 $watchTask"
    return
}

. (Join-Path $here 'config.ps1')
if (-not $NasLabelsRoot) {
    Write-Warning '$NasLabelsRoot 没配:现在装了任务也只会跳过(disabled)。先在 config.ps1 填好 NAS 路径再启用。'
}
$mode = if ($Apply) { '写游戏(-Apply)' } else { '仅演练(dry-run)' }

$user = "$env:USERDOMAIN\$env:USERNAME"
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$common = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew

# 1) 登录后同步一次
$syncArg = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$(Join-Path $here 'sync_price_labels.ps1')`""
if ($Apply) { $syncArg += ' -Apply' }
$a1 = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $syncArg
$t1 = New-ScheduledTaskTrigger -AtLogOn -User $user; $t1.Delay = 'PT2M'
$s1 = $common | ForEach-Object { $_ }; $s1.ExecutionTimeLimit = 'PT30M'
Register-ScheduledTask -TaskName $logonTask -Action $a1 -Trigger $t1 -Principal $principal -Settings $s1 `
    -Description "poe2radar 价签 NAS 同步:登录后一次($mode)" -Force | Out-Null

# 2) 常驻监视游戏退出
$watchArg = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$(Join-Path $here 'watch_game_exit.ps1')`" -PollSeconds $PollSeconds"
if ($Apply) { $watchArg += ' -Apply' }
$a2 = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $watchArg
$t2 = New-ScheduledTaskTrigger -AtLogOn -User $user; $t2.Delay = 'PT2M'
# 常驻任务:不限时长,重启后随登录再起
$s2 = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName $watchTask -Action $a2 -Trigger $t2 -Principal $principal -Settings $s2 `
    -Description "poe2radar 价签 NAS 同步:游戏退出时($mode)" -Force | Out-Null

Write-Host "已安装 $logonTask + $watchTask($mode,轮询 ${PollSeconds}s)。"
Write-Host "卸载:powershell -ExecutionPolicy Bypass -File pc\install_sync_task.ps1 -Uninstall"
