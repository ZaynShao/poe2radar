# 安装 Windows 计划任务。说明见 pc\README.md 第 2 节第 8 条。
#   poe2radar-price-labels:每次开机后登录 Windows 时运行一次(延迟 2 分钟等网络/代理起来);游戏开着时脚本自己跳过。
#   poe2radar-labels-exit(加 -OnGameExit 才装):登录后常驻,每次退出游戏后写一次。用户 2026-12-16 决定:
#     游戏更新会把价签冲掉,而电脑很少重启,只靠登录时那次补不上。
#     用户 2026-12-17 要求:写之前弹窗确认,写完提示(-Ask,见 label_prompt.pyw)。
# 要恢复"另外每 3 小时一次",加 -Every3Hours。
# 不用"系统启动时"触发器:那会以 SYSTEM 在登录前运行,拿不到用户的 GitHub 凭据(Git Credential Manager)和用户的 Python。
# 注意:本文件必须保存为 UTF-8 带 BOM(中文 Windows 的 PowerShell 5.1 否则按 GBK 读)。
param([switch]$Every3Hours, [switch]$OnGameExit)
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$script = Join-Path $here 'update_price_labels.ps1'
. (Join-Path $here 'config.ps1')
# 用 pythonw 启动,没有窗口(powershell -WindowStyle Hidden 在 Windows Terminal 下仍会弹窗,见 run_hidden.pyw)
$pyw = if ($Python -eq 'py') { 'pyw' } else { $Python -replace 'python\.exe$', 'pythonw.exe' }
$runner = ((@($PythonArgs) + "`"$(Join-Path $here 'run_hidden.pyw')`"") | Where-Object { $_ }) -join ' '
$user = "$env:USERDOMAIN\$env:USERNAME"
$action = New-ScheduledTaskAction -Execute $pyw -Argument "$runner `"$script`""
$t1 = New-ScheduledTaskTrigger -AtLogOn -User $user
$t1.Delay = 'PT2M'
$triggers = @($t1)
if ($Every3Hours) { $triggers += New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Hours 3) }
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'poe2radar-price-labels' -Action $action -Trigger $triggers -Principal $principal -Settings $settings `
    -Description 'poe2radar 名字标价补丁(见仓库 pc\README.md)' -Force | Out-Null
$when = if ($Every3Hours) { '登录时 + 每 3 小时' } else { '每次开机登录时一次' }
Write-Host "已安装计划任务 poe2radar-price-labels($when)。卸载:Unregister-ScheduledTask -TaskName poe2radar-price-labels -Confirm:`$false"

if ($OnGameExit) {
    $watch = Join-Path $here 'watch_game_exit.ps1'
    $a2 = New-ScheduledTaskAction -Execute $pyw -Argument "$runner `"$watch`" -FromGit -Apply -Ask"
    $t2 = New-ScheduledTaskTrigger -AtLogOn -User $user
    # 常驻:不限时长;意外退出后每分钟重试,最多 3 次
    $s2 = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew `
        -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
    Stop-ScheduledTask -TaskName 'poe2radar-labels-exit' -ErrorAction SilentlyContinue   # 重装时换上新版脚本
    Register-ScheduledTask -TaskName 'poe2radar-labels-exit' -Action $a2 -Trigger $t2 -Principal $principal -Settings $s2 `
        -Description 'poe2radar 名字标价补丁:退出游戏后弹窗确认再写(见仓库 pc\README.md)' -Force | Out-Null
    Start-ScheduledTask -TaskName 'poe2radar-labels-exit'
    Write-Host "已安装并启动 poe2radar-labels-exit(退出游戏后弹窗确认再写)。卸载:Stop-ScheduledTask -TaskName poe2radar-labels-exit; Unregister-ScheduledTask -TaskName poe2radar-labels-exit -Confirm:`$false"
}
