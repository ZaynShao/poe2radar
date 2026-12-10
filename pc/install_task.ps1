# 安装 Windows 计划任务:每次开机后登录 Windows 时运行一次(延迟 2 分钟等网络/代理起来);游戏开着时脚本自己跳过。
# 用户 2026-12-11 决定:开机时一次就够。要恢复"另外每 3 小时一次",加 -Every3Hours。
# 不用"系统启动时"触发器:那会以 SYSTEM 在登录前运行,拿不到用户的 GitHub 凭据(Git Credential Manager)和用户的 Python。
# 注意:本文件必须保存为 UTF-8 带 BOM(中文 Windows 的 PowerShell 5.1 否则按 GBK 读)。
param([switch]$Every3Hours)
$script = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'update_price_labels.ps1'
$user = "$env:USERDOMAIN\$env:USERNAME"
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`""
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
