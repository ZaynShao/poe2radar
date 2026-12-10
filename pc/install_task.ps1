# 安装 Windows 计划任务:登录时运行一次,之后每 3 小时一次;游戏开着时脚本自己跳过。
$script = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'update_price_labels.ps1'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`""
$t1 = New-ScheduledTaskTrigger -AtLogOn
$t2 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Hours 3)
Register-ScheduledTask -TaskName 'poe2radar-price-labels' -Action $action -Trigger @($t1, $t2) `
    -Description 'poe2radar 名字标价补丁(见仓库 pc\README.md)' -Force | Out-Null
Write-Host '已安装计划任务 poe2radar-price-labels(登录时 + 每 3 小时)。卸载:Unregister-ScheduledTask -TaskName poe2radar-price-labels -Confirm:$false'
