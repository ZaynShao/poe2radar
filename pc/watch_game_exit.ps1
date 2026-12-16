<#
poe2radar 游戏退出监视(PC 端)。说明见 pc\README.md 第 3 节(-FromGit)和第 8 节(NAS)。
低开销轮询进程名 PathOfExile*;从“有进程”变成“全部退出”时,触发一次价签写入:
  默认:sync_price_labels.ps1(从 NAS 取价签)。
  -FromGit:update_price_labels.ps1(从本仓库 git 取价签,不需要 NAS;由 install_task.ps1 -OnGameExit 安装)。
退出后先等 -SettleSeconds 秒再确认一次:客户端更新时会自己退出又重开(2026-12-13 实测 20 秒内重开),这种不算退出。
被复用的入口会在写入前再查一次游戏是否在跑 = 最后防游戏重开。
只检测进程是否存在:不读游戏内存、不发送按键、不结束进程、不碰账号。
默认 -Apply 关(只演练);装任务时按用户选择传入。
注意:本文件必须保存为 UTF-8 带 BOM。
#>
param([int]$PollSeconds = 15, [int]$SettleSeconds = 30, [switch]$Apply, [switch]$FromGit)
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$target = Join-Path $here $(if ($FromGit) { 'update_price_labels.ps1' } else { 'sync_price_labels.ps1' })
$childArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $target)
if ($FromGit) { if (-not $Apply) { $childArgs += '-DryRun' } }
elseif ($Apply) { $childArgs += '-Apply' }
$logDir = Join-Path $here 'logs'; New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir $(if ($FromGit) { 'watch-git.log' } else { 'watch-nas.log' })

function Write-Log([string]$Text) {
    try { Add-Content -LiteralPath $log -Value "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $Text" -Encoding UTF8 } catch {}
}
function Test-GameRunning {
    [bool](Get-Process -Name 'PathOfExile*' -ErrorAction SilentlyContinue)
}

$wasRunning = Test-GameRunning
Write-Log "开始监视(轮询 ${PollSeconds}s,退出后等 ${SettleSeconds}s);游戏在跑:$wasRunning;触发:$(Split-Path -Leaf $target);写游戏:$([bool]$Apply)"
while ($true) {
    Start-Sleep -Seconds $PollSeconds
    $running = Test-GameRunning
    if ($wasRunning -and -not $running) {
        Start-Sleep -Seconds $SettleSeconds
        if (Test-GameRunning) { Write-Log '游戏退出后又很快重开(多半在更新),这次不触发'; continue }
        # 合并/防重入由被调用脚本的锁保证
        & powershell @childArgs | Out-Null
        Write-Log "游戏已退出,触发一次,退出码 $LASTEXITCODE"
        $running = Test-GameRunning
    }
    $wasRunning = $running
}
