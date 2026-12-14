<#
poe2radar 游戏退出监视(PC 端)。说明见 pc\README.md 第 8 节。
低开销轮询进程名 PathOfExile*;从“有进程”变成“全部退出”时,触发一次价签同步
(sync_price_labels.ps1)。被复用的入口会在写入前再查一次游戏是否在跑 = 最后防游戏重开。
只检测进程是否存在:不读游戏内存、不发送按键、不结束进程、不碰账号。
默认 -Apply 关(只演练);装任务时按用户选择传入。
注意:本文件必须保存为 UTF-8 带 BOM。
#>
param([int]$PollSeconds = 15, [switch]$Apply)
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$sync = Join-Path $here 'sync_price_labels.ps1'

function Test-GameRunning {
    [bool](Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -like 'PathOfExile*' })
}

$wasRunning = Test-GameRunning
while ($true) {
    Start-Sleep -Seconds $PollSeconds
    $running = Test-GameRunning
    if ($wasRunning -and -not $running) {
        # 刚从“在跑”变成“全退”:同步一次(合并/防重入由 sync 的锁保证)
        $args = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $sync)
        if ($Apply) { $args += '-Apply' }
        & powershell @args
    }
    $wasRunning = $running
}
