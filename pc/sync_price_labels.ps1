<#
poe2radar 价签 NAS 同步(PC 端)。说明见 pc\README.md 第 8 节。
从 NAS 上该联赛的 manifest 取价签 → 校验 schema/联赛/sha → 按 sha 构造固定子路径(不跟随
manifest 里的任意路径)→ 拷到本地暂存 → 回读重算 sha 二次校验 → 决定要不要 apply →
复用 update_price_labels.ps1 -Prices 写入 → 以它的 last-run.json 判断是否真的"完成"。

红线/判据:
- 未配置 $NasLabelsRoot:什么都不做,原来从 git 拉 names.csv 的方式不变。
- NAS 不通:保留前版、记一笔 skip,绝不回退到 git 价签再 apply。
- 同一 sha 且游戏文件标识未变且上次确实 applied 过 → 跳过(不重复写);游戏更新过(标识变)→
  即便 CSV 相同也重新验证并 apply。
- 只有 update_price_labels.ps1 报"完成"才算 applied;演练/跳过/失败都不算。
- 有风险(真写游戏)默认不做:要加 -Apply;不加就是演练(dry-run)。
- 防重入:全局锁;游戏在跑时由被复用的入口自己跳过。
注意:本文件必须保存为 UTF-8 带 BOM。
#>
param([switch]$Apply)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $here 'config.ps1')
$work = Join-Path $here 'work'; New-Item -ItemType Directory -Force $work | Out-Null
$logDir = Join-Path $here 'logs'; New-Item -ItemType Directory -Force $logDir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
Start-Transcript -Path (Join-Path $logDir "sync-$stamp.log") | Out-Null

$decision = 'skip'; $detail = ''; $copied = $false; $applied = $false; $sha = ''; $srcUtc = ''

function Get-FileSha256([string]$Path) {
    (Get-FileHash -Algorithm SHA256 -LiteralPath $Path).Hash.ToLower()
}
# 游戏文件标识:游戏更新后会变(用它判断"CSV 相同但游戏换了版本,得重新验证")
function Get-GameToken {
    foreach ($rel in 'Content.ggpk', 'Bundles2\_.index.bin') {
        $p = Join-Path $GameDir $rel
        if (Test-Path -LiteralPath $p -PathType Leaf) {
            $f = Get-Item -LiteralPath $p
            return "$rel|$($f.Length)|$($f.LastWriteTimeUtc.ToString('o'))"
        }
    }
    return 'unknown'
}

# --- 防重入:同一时刻只允许一个 sync 在跑(登录触发与游戏退出触发会撞在一起)---
$lockPath = Join-Path $work 'sync.lock'
$lock = $null
try { $lock = [System.IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None') }
catch { Write-Host '已有一个 sync 在运行,本次退出'; Stop-Transcript | Out-Null; exit 0 }

try {
    if (-not $NasLabelsRoot) {
        $decision = 'disabled'; $detail = '未配置 $NasLabelsRoot,保持原 git 方式不变,不同步'
        return
    }
    $leagueDir = Join-Path $NasLabelsRoot $LeagueSlug
    $manifestPath = Join-Path $leagueDir 'manifest.json'
    if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
        # NAS 不通 / 还没发布:保留前版,绝不回退 git
        $decision = 'nas-unreachable'; $detail = "NAS 上没有 manifest($manifestPath),保留前版,不回退 git"
        return
    }
    try { $m = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json }
    catch { $decision = 'invalid'; $detail = 'manifest 解析失败(损坏?),不动游戏'; return }

    # 校验 schema / 联赛 / sha
    if ($m.schema -ne 'poe2radar/price-labels/v1') { $decision = 'invalid'; $detail = "schema 不符:$($m.schema)"; return }
    if ($m.league -ne $LeagueSlug) { $decision = 'invalid'; $detail = "联赛不符:manifest=$($m.league) 期望=$LeagueSlug"; return }
    $sha = "$($m.sha256)".ToLower()
    if ($sha -notmatch '^[0-9a-f]{64}$') { $decision = 'invalid'; $detail = "sha256 不合法:$sha"; return }
    $srcUtc = "$($m.source_utc)"

    # 按 sha 构造固定子路径,绝不跟随 manifest 里的路径字段
    $nasCsv = Join-Path (Join-Path (Join-Path $leagueDir 'by-hash') $sha) 'names.csv'
    if (-not (Test-Path -LiteralPath $nasCsv -PathType Leaf)) {
        $decision = 'invalid'; $detail = "按 sha 构造的 CSV 不存在:$nasCsv"; return
    }

    # 决策:上次是否已对同一 sha + 同一游戏标识 apply 过
    $gameToken = Get-GameToken
    $statePath = Join-Path $work 'applied-state.json'
    $prior = $null
    if (Test-Path -LiteralPath $statePath) { try { $prior = Get-Content $statePath -Raw -Encoding UTF8 | ConvertFrom-Json } catch {} }
    if ($prior -and $prior.applied -eq $true -and "$($prior.sha256)" -eq $sha -and "$($prior.game_token)" -eq $gameToken) {
        $decision = 'skip'; $detail = "同一版本($($sha.Substring(0,12)))且游戏未更新,已应用过,跳过"
        return
    }

    # 拷到本地暂存 + 二次校验(回读重算 sha)
    $stageDir = Join-Path (Join-Path $work 'nas') $sha; New-Item -ItemType Directory -Force $stageDir | Out-Null
    $stageCsv = Join-Path $stageDir 'names.csv'
    $download = $stageCsv + '.' + [Guid]::NewGuid().ToString('N') + '.tmp'
    try {
        if (-not ((Test-Path -LiteralPath $stageCsv -PathType Leaf) -and (Get-FileSha256 $stageCsv) -eq $sha)) {
            Copy-Item -LiteralPath $nasCsv -Destination $download
            $got = Get-FileSha256 $download
            if ($got -ne $sha) { $decision = 'invalid'; $detail = "下载 sha 对不上(期望 $sha 实得 $got),不应用"; return }
            Move-Item -LiteralPath $download -Destination $stageCsv -Force
        }
        if ((Get-FileSha256 $stageCsv) -ne $sha) { $decision = 'invalid'; $detail = '暂存文件校验失败，不应用'; return }
    }
    catch { $decision = 'invalid'; $detail = "无法暂存 NAS CSV:$($_.Exception.Message)"; return }
    finally { Remove-Item -LiteralPath $download -Force -ErrorAction SilentlyContinue }
    $copied = $true   # sha 校验通过后才标 copied

    if (-not $Apply) {
        $decision = 'dry-run'; $detail = "已校验并暂存 $stageCsv(sha $($sha.Substring(0,12)),source $srcUtc);未写游戏(加 -Apply 才写)"
        return
    }

    # 复用现有入口写游戏(它自己再查一次游戏是否在跑 / ggpk 是否被占用 = 最后防游戏重开)
    # 删除旧回执,确保读到的是本次子进程写的新文件
    $lastRunPath = Join-Path $work 'last-run.json'
    if (Test-Path -LiteralPath $lastRunPath) { Remove-Item -LiteralPath $lastRunPath -Force }
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $here 'update_price_labels.ps1') -Prices $stageCsv
    $updaterExit = $LASTEXITCODE
    if (-not (Test-Path -LiteralPath $lastRunPath)) {
        $decision = 'error'; $detail = 'update_price_labels.ps1 未写出 last-run.json(子进程崩溃?)'; return
    }
    $lastRun = Get-Content $lastRunPath -Raw -Encoding UTF8 | ConvertFrom-Json
    # 验证 last-run.json 确实是本次同一暂存 CSV 写的,防止读到前次残留
    if ("$($lastRun.prices)" -ne "$stageCsv") {
        $decision = 'error'; $detail = "last-run.json.prices 不匹配(期望 $stageCsv 实得 $($lastRun.prices))"; return
    }
    $applied = ($updaterExit -eq 0 -and $lastRun.status -eq '完成' -and $lastRun.dryRun -eq $false)      # 只有"完成"算 applied,跳过/失败/演练都不算
    $decision = if ($lastRun.status -eq '完成' -and -not $applied) { 'error' } else { $lastRun.status }
    $detail = $lastRun.detail
    if ($applied) {
        # 写入游戏后文件 mtime 已变,重新读游戏标识再记录
        $gameToken = Get-GameToken
        @{ applied = $true; sha256 = $sha; game_token = $gameToken; source_utc = $srcUtc
           time = (Get-Date -Format 'yyyy-MM-ddTHH:mm:ssK') } | ConvertTo-Json |
            Set-Content -Path $statePath -Encoding UTF8
    }
}
catch { $decision = 'error'; $detail = $_.Exception.Message }
finally {
    Write-Host "${decision}:$detail"
    # 本地回执(不含凭据)
    $rcpt = @{ decision = $decision; detail = $detail; copied = $copied; applied = $applied
               sha256 = $sha; source_utc = $srcUtc; apply = [bool]$Apply
               time = (Get-Date -Format 'yyyy-MM-ddTHH:mm:ssK') }
    $rcptDir = Join-Path $work 'receipts'; New-Item -ItemType Directory -Force $rcptDir | Out-Null
    try { $rcpt | ConvertTo-Json | Set-Content -Path (Join-Path $rcptDir "$stamp.json") -Encoding UTF8 } catch {}
    # NAS 独立回执(尽力而为,失败不影响)
    if ($NasLabelsRoot -and $LeagueSlug) {
        try {
            $nasRcptDir = Join-Path (Join-Path $NasLabelsRoot $LeagueSlug) 'receipts'
            New-Item -ItemType Directory -Force $nasRcptDir -ErrorAction Stop | Out-Null
            $rcpt['host'] = $env:COMPUTERNAME
            $rcpt | ConvertTo-Json | Set-Content -Path (Join-Path $nasRcptDir "$($env:COMPUTERNAME)-$stamp.json") -Encoding UTF8 -ErrorAction Stop
        } catch {}
    }
    if ($lock) { $lock.Close() }
    Stop-Transcript | Out-Null
    switch ($decision) { '完成' { exit 0 } 'dry-run' { exit 0 } 'skip' { exit 0 } 'disabled' { exit 0 } default { exit 1 } }
}
