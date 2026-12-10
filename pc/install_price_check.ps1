# 安装“热键查价”小工具(P2):每次登录 Windows 时在后台启动(pythonw,无窗口),并立刻启动一次。
# 用法:powershell -ExecutionPolicy Bypass -File pc\install_price_check.ps1 [-Hotkey F2] [-Uninstall]
# 注意:本文件必须保存为 UTF-8 带 BOM(中文 Windows 的 PowerShell 5.1 否则按 GBK 读)。
param([string]$Hotkey = 'F2', [switch]$Uninstall)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$task = 'poe2radar-price-check'
if ($Uninstall) {
    Stop-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $task -Confirm:$false
    Get-CimInstance Win32_Process -Filter "Name like 'pythonw%'" |
        Where-Object { $_.CommandLine -like '*price_check.pyw*' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
    Write-Host "已卸载 $task"
    return
}
. (Join-Path $here 'config.ps1')
if ($Python -eq 'py') { $exe = 'pyw' } else { $exe = $Python -replace 'python\.exe$', 'pythonw.exe' }
$script = Join-Path $here 'price_check.pyw'
$argLine = ((@($PythonArgs) + @("`"$script`"", '--hotkey', $Hotkey)) | Where-Object { $_ }) -join ' '
$user = "$env:USERDOMAIN\$env:USERNAME"
$action = New-ScheduledTaskAction -Execute $exe -Argument $argLine -WorkingDirectory $RepoDir
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $task -Action $action -Trigger $trigger -Principal $principal -Settings $settings `
    -Description 'poe2radar 热键查价(见仓库 pc\README.md)' -Force | Out-Null
Start-ScheduledTask -TaskName $task
Write-Host "已安装并启动 $task(查价键 $Hotkey;程序 $exe $argLine)。卸载:加 -Uninstall"
