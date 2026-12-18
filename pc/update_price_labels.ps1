<#
poe2radar 名字标价补丁(PC 端)。说明见 pc\README.md。
流程:游戏没开才继续 → git pull 本仓库 → 取最新 names.csv → 从游戏提取当前名字表
      → 用 weixiao030/poe2_price 的脚本按 metadata_path 加价 → 写回游戏。
每次都从“官方原表”重新加价,不在已加过价签的表上叠加:上游只认得并去掉“3E/<1E”这类价格,
不认得 ★,在旧表上重写会变成“★ ★”(2026-12-16 实测)。官方原表存在 pc\work\official-table.*。
支持两种安装:Steam 版(Bundles2\_.index.bin)和官方独立客户端(Content.ggpk),自动识别。
-DryRun:只生成补丁包和报告,不写游戏。
-Prices <csv>:用指定价格清单代替仓库里最新的 names.csv(测试用,不写 reports/pc/latest.md、不提交)。
注意:本文件必须保存为 UTF-8 带 BOM,否则中文 Windows 的 PowerShell 5.1 会按 GBK 读成乱码而无法运行。
#>
param([switch]$DryRun, [string]$Prices)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $here 'config.ps1')
$work = Join-Path $here 'work'; New-Item -ItemType Directory -Force $work | Out-Null
# 防重入:登录任务、退出游戏触发、手动运行可能撞在一起,它们共用 pc\work 和 Content.ggpk
try { $lock = [System.IO.File]::Open((Join-Path $work 'update.lock'), 'OpenOrCreate', 'ReadWrite', 'None') }
catch { Write-Host '跳过:已有一个价签更新在运行'; exit 2 }
$logDir = Join-Path $here 'logs'; New-Item -ItemType Directory -Force $logDir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
Start-Transcript -Path (Join-Path $logDir "labels-$stamp.log") | Out-Null
$status = '失败'; $detail = ''; $unchanged = $false
$rep = Join-Path $work 'report.json'
Remove-Item -LiteralPath $rep -Force -ErrorAction SilentlyContinue   # 不让上一次的报告混进本次状态

function Test-GameRunning {
    [bool](Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -like 'PathOfExile*' })
}

# git 会往 stderr 写普通提示(如换行符警告);PowerShell 5.1 在 Stop 模式下会把它当成致命错误,所以单独放宽
function Invoke-Git {
    $ErrorActionPreference = 'Continue'
    & git -c core.safecrlf=false -C $RepoDir @args 2>&1 | ForEach-Object { "$_" } |
        Where-Object { $_.Trim() -and $_ -ne 'System.Management.Automation.RemoteException' }
    $global:LASTEXITCODE = $LASTEXITCODE
}

# 开机登录后网络/代理可能还没起来(2026-12-13 实测:登录后 2 分钟仍连不上 GitHub):失败就等 30 秒重试,最多 5 次
function Invoke-GitPull {
    for ($i = 1; $i -le 5; $i++) {
        Invoke-Git pull --rebase --autostash -q
        if (-not $LASTEXITCODE) { return }
        if ($i -lt 5) { Write-Warning "git pull 失败(第 $i 次),30 秒后重试"; Start-Sleep -Seconds 30 }
    }
}

# 推送失败可能是网络,也可能是远端在本次运行期间有了新提交:等一会儿、先 rebase 再推
function Invoke-GitPush {
    for ($i = 1; $i -le 5; $i++) {
        Invoke-Git push -q
        if (-not $LASTEXITCODE) { return }
        if ($i -lt 5) {
            Write-Warning "git push 失败(第 $i 次),30 秒后重试"; Start-Sleep -Seconds 30
            Invoke-Git pull --rebase --autostash -q
        }
    }
    Write-Warning '状态提交没推上去,留在本地,下次运行再推'
}

function New-SingleEntryZip([string]$Source, [string]$EntryPath, [string]$ZipPath) {
    Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
    Remove-Item -LiteralPath $ZipPath -Force -ErrorAction SilentlyContinue
    $zipArchive = [System.IO.Compression.ZipFile]::Open($ZipPath, [System.IO.Compression.ZipArchiveMode]::Create)
    try {
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
            $zipArchive, $Source, $EntryPath, [System.IO.Compression.CompressionLevel]::Optimal) | Out-Null
    }
    finally { $zipArchive.Dispose() }
}

function Get-Sha256([string]$Path) { (Get-FileHash -Algorithm SHA256 -LiteralPath $Path).Hash.ToLower() }

# 补丁包里那份名字表的 sha256(包里只有一个文件)
function Get-ZipTableSha256([string]$ZipPath) {
    Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
    $z = [System.IO.Compression.ZipFile]::OpenRead($ZipPath)
    try {
        $files = @($z.Entries | Where-Object { $_.Name })
        if ($files.Count -ne 1) { throw "补丁包里应只有 1 个文件,实际 $($files.Count) 个" }
        $s = $files[0].Open(); $h = [System.Security.Cryptography.SHA256]::Create()
        try { -join ($h.ComputeHash($s) | ForEach-Object { $_.ToString('x2') }) } finally { $s.Dispose(); $h.Dispose() }
    }
    finally { $z.Dispose() }
}

try {
    if (Test-GameRunning) { $status = '跳过'; $detail = '游戏正在运行'; return }
    if (-not $Prices) {
        Invoke-GitPull
        if ($LASTEXITCODE) { Write-Warning "git pull 重试后仍失败(退出码 $LASTEXITCODE),用本地已有数据继续" }
    }
    if ($Prices) {
        $csv = Get-Item -LiteralPath $Prices
    }
    else {
        $csv = Get-ChildItem (Join-Path $RepoDir 'data\labels') -Recurse -Filter names.csv -ErrorAction SilentlyContinue |
               Sort-Object LastWriteTime -Descending | Select-Object -First 1
    }
    if (-not $csv) { $status = '跳过'; $detail = '仓库里还没有 data/labels/*/names.csv(开服后成交数据积累几小时才会有)'; return }

    $index = Join-Path $GameDir 'Bundles2\_.index.bin'
    $ggpk  = Join-Path $GameDir 'Content.ggpk'
    if (Test-Path -LiteralPath $index -PathType Leaf) { $mode = 'Bundles2' }
    elseif (Test-Path -LiteralPath $ggpk -PathType Leaf) { $mode = 'GGPK' }
    else { throw "游戏目录里既没有 Bundles2\_.index.bin 也没有 Content.ggpk:$GameDir" }
    Write-Host "安装类型:$mode"

    $exe = Join-Path $ToolDir '物价补丁\tools\BundleExtractor\BundleExtractor.exe'
    $py  = Join-Path $ToolDir '物价补丁\tools\poe2_name_price_patch.py'
    $gamePath = "data/balance/$Language/baseitemtypes.datc64"
    $dat = Join-Path $work 'baseitemtypes.datc64'; $zip = Join-Path $work 'poe2radar-names.zip'
    $enDat = Join-Path $work 'baseitemtypes_en.datc64'; $enCsv = Join-Path $work 'names_en.csv'; $merged = Join-Path $work 'prices_merged.csv'
    Remove-Item -LiteralPath $dat, $zip, $enDat, $enCsv, $merged -Force -ErrorAction SilentlyContinue

    # 独立客户端:提取前先记下 GGPK 索引指纹(上游 1713e31 起支持)。写入时指纹对不上 = 提取后游戏/启动器
    # 改过 Content.ggpk(比如正在更新),写入器会拒绝写(退出码 3),避免把旧表盖到新版本上
    if ($mode -eq 'GGPK') {
        $digest = @(& $exe --ggpk-index-sha256 $ggpk)
        $indexSha = "$($digest | Select-Object -Last 1)".Trim()
        if ($LASTEXITCODE -or $indexSha -notmatch '^[0-9A-Fa-f]{64}$') {
            throw "读取 Content.ggpk 索引指纹失败(退出码 $LASTEXITCODE):游戏或启动器可能在更新,或上游工具不是 README 固定的版本"
        }
        Write-Host "GGPK 索引指纹:$indexSha"
    }

    # 从游戏提取一个文件(两种安装用不同的命令)
    function Export-GameFile([string]$GamePath, [string]$Out) {
        if ($mode -eq 'GGPK') { & $exe --extract-ggpk $ggpk $GamePath $Out | Out-Host } else { & $exe $index $GamePath $Out | Out-Host }
        ($LASTEXITCODE -eq 0) -and (Test-Path -LiteralPath $Out)
    }

    if (-not (Export-GameFile $gamePath $dat)) { throw "提取名字表失败(退出码 $LASTEXITCODE),核对语言目录 $Language" }
    # 找官方原表:游戏里这份是我们写进去的(sha 有记录)→ 用当时存下的原表;否则它就是(更新后的)官方原表
    $officialDat = Join-Path $work 'official-table.datc64'; $officialState = Join-Path $work 'official-table.json'
    $datSha = Get-Sha256 $dat; $source = $dat; $appliedShas = @(); $known = $null
    if ((Test-Path -LiteralPath $officialDat) -and (Test-Path -LiteralPath $officialState)) {
        try { $known = Get-Content -LiteralPath $officialState -Raw -Encoding UTF8 | ConvertFrom-Json } catch {}
    }
    if ($known -and $known.game_path -eq $gamePath -and @($known.applied_sha256) -contains $datSha -and
        (Get-Sha256 $officialDat) -eq $known.official_sha256) {
        $source = $officialDat; $appliedShas = @($known.applied_sha256)
        Write-Host '游戏里是本脚本写过的名字表,改从保存的官方原表重新加价'
    }
    else {
        # 没有记录却带着本补丁的后缀(★… / …≈… / 白82+…)= 记录丢了(如删过 pc\work)。上游只去得掉纯价格,硬写会叠加,也不能把它当原表存
        $curCsv = Join-Path $work 'names_current.csv'
        & $Python @PythonArgs $py export --source $dat --output $curCsv | Out-Host
        if ($LASTEXITCODE) { throw "导出当前名字表失败(退出码 $LASTEXITCODE)" }
        $patched = @(Import-Csv -LiteralPath $curCsv -Encoding UTF8 | Where-Object { $_.name -match '^★|\s(?:\S*[★≈]\S*|白\d+\+\S*)$' }).Count
        if ($patched) { throw "游戏名字表里已有 $patched 个带本补丁后缀(★ / ≈ / 白82+)的名字,但本机没有对应的官方原表记录,不写:请在启动器里检查/修复游戏文件后重跑" }
        Write-Host '游戏里是官方名字表(首次写入,或游戏更新过)'
    }
    # 白装底子行只有英文名:提取英文名字表并导出,用 merge_labels.py 换成 metadata_path
    if (-not (Export-GameFile $EnglishGamePath $enDat)) { throw "提取英文名字表失败(退出码 $LASTEXITCODE),核对 config.ps1 的 EnglishGamePath" }
    & $Python @PythonArgs $py export --source $enDat --output $enCsv
    if ($LASTEXITCODE) { throw "导出英文名字表失败(退出码 $LASTEXITCODE)" }
    # ★ 放名字最前面(用户 12-18):合成时要官方原表的繁中名,导出一份给 merge_labels.py 拼整名(上游 new_name 列)
    $srcCsv = Join-Path $work 'names_source.csv'
    & $Python @PythonArgs $py export --source $source --output $srcCsv | Out-Host
    if ($LASTEXITCODE) { throw "导出官方原表失败(退出码 $LASTEXITCODE)" }
    & $Python @PythonArgs (Join-Path $here 'merge_labels.py') $csv.FullName $enCsv $merged $srcCsv $Separator
    if ($LASTEXITCODE) { throw "合成价格表失败(退出码 $LASTEXITCODE)" }
    & $Python @PythonArgs $py build --source $source --prices $merged --output-zip $zip --game-path $gamePath `
        --separator $Separator --keep-existing-price --report $rep
    if ($LASTEXITCODE) { throw "生成补丁包失败(退出码 $LASTEXITCODE),见上方输出" }
    if ($DryRun) { $status = '演练'; $detail = "补丁包 $zip 已生成,未写入游戏;安装类型 $mode;价格清单 $($csv.FullName)"; return }

    $newSha = Get-ZipTableSha256 $zip
    if ($newSha -eq $datSha) { $unchanged = $true; $status = '完成'; $detail = '游戏里的价签已是最新,不用重写'; return }
    # 写之前就记下原表和将要写入的 sha:中途断掉也能认出来(没写成的 sha 留在记录里无害)
    if ($source -eq $dat) { Copy-Item -LiteralPath $dat -Destination $officialDat -Force }
    @{ game_path = $gamePath; official_sha256 = (Get-Sha256 $officialDat); applied_sha256 = @(@($appliedShas) + $newSha | Select-Object -Unique -Last 50)
       time = (Get-Date -Format 'yyyy-MM-ddTHH:mm:ssK') } | ConvertTo-Json | Set-Content -LiteralPath $officialState -Encoding UTF8

    if ($mode -eq 'GGPK') {
        # 写前再确认:游戏没开,且 Content.ggpk 没被任何程序(游戏、启动器、更新)占用
        if (Test-GameRunning) { $status = '跳过'; $detail = '写入前发现游戏已启动'; return }
        try { $fs = [System.IO.File]::Open($ggpk, 'Open', 'ReadWrite', 'None'); $fs.Close() }
        catch { $status = '跳过'; $detail = 'Content.ggpk 正被占用(游戏/启动器/更新中),本次不写'; return }
        # 还原包 = 写入前游戏里的那份名字表;写入或读回校验失败时写回它
        $restore = Join-Path $work 'restore-before-write.zip'
        New-SingleEntryZip $dat $gamePath $restore
        # 事务写入:带事务目录和期望的索引指纹;成功提交时写入器打印 GGPK-COMMITTED: <新指纹>
        # (只收 stdout:PS 5.1 重定向 native stderr 会变成致命错误,读不到提交回执)
        $txDir = Join-Path $work 'ggpk-transaction'
        function Invoke-GgpkPatch([string]$ZipPath, [string]$Expected) {
            $lines = @(& $exe --patch-ggpk $ggpk $ZipPath $txDir $Expected)
            $result = @{ code = $LASTEXITCODE; committed = $null }
            foreach ($line in $lines) {
                Write-Host $line
                if ("$line" -cmatch '^GGPK-COMMITTED: ([0-9A-F]{64})$') { $result.committed = $Matches[1] }
            }
            $result
        }
        $w = Invoke-GgpkPatch $zip $indexSha
        if ($w.code -eq 3) { $status = '跳过'; $detail = '提取后 Content.ggpk 索引变了(游戏/启动器在更新?),写入器已取消,游戏文件未改'; return }
        $ok = ($w.code -eq 0)
        if ($ok) { & $exe --verify-ggpk-zip $ggpk $zip | Out-Host; $ok = ($LASTEXITCODE -eq 0) }
        if (-not $ok) {
            if (-not $w.committed) {
                # 没确认提交:写入器已回滚,不再额外写。只读核对一次原表还在
                & $exe --verify-ggpk-zip $ggpk $restore | Out-Host
                if ($LASTEXITCODE) { throw "写入 Content.ggpk 失败(退出码 $($w.code)),且原表核对没通过:请在启动器里检查/修复游戏文件" }
                throw "写入 Content.ggpk 失败(退出码 $($w.code)),未提交;已核对游戏里仍是原表"
            }
            Write-Warning '写入后读回校验失败,正在写回写入前的名字表'
            $r = Invoke-GgpkPatch $restore $w.committed
            $restored = ($r.code -eq 0)
            if ($restored) { & $exe --verify-ggpk-zip $ggpk $restore | Out-Host; $restored = ($LASTEXITCODE -eq 0) }
            if (-not $restored) { throw '写入 Content.ggpk 失败,且写回原表也没通过校验:请在启动器里检查/修复游戏文件' }
            throw '写入 Content.ggpk 失败,已写回写入前的名字表并校验通过'
        }
    }
    else {
        if (Test-GameRunning) { $status = '跳过'; $detail = '写入前发现游戏已启动'; return }
        & $exe --patch-bundles $index $zip
        if ($LASTEXITCODE) { throw "写入游戏失败(退出码 $LASTEXITCODE)" }
    }
    $status = '完成'; $detail = "安装类型 $mode;价格清单 $($csv.FullName)"
}
catch { $detail = $_.Exception.Message }
finally {
    Write-Host "${status}:$detail"
    # 机器可读的本次结果:不含任何凭据,供 sync_price_labels.ps1 判断“到底 applied 了没有”
    # (光看退出码不行:catch 吃掉异常后脚本仍会正常结束)。always 写,-Prices 时也写。
    $patched = $null
    if (Test-Path $rep) { try { $patched = (Get-Content $rep -Raw -Encoding UTF8 | ConvertFrom-Json).patched_names } catch {} }
    $lastRun = @{ status = $status; detail = $detail; dryRun = [bool]$DryRun; unchanged = $unchanged
                 prices = $(if ($Prices) { "$Prices" } else { if ($csv) { "$($csv.FullName)" } else { '' } })
                 patched_names = $patched; time = (Get-Date -Format 'yyyy-MM-ddTHH:mm:ssK') }
    try { $lastRun | ConvertTo-Json | Set-Content -Path (Join-Path $work 'last-run.json') -Encoding UTF8 } catch {}
    if (-not $Prices -and -not $unchanged) {   # 测试用价格清单、或价签没变化:不写状态、不提交
        $rp = Join-Path $RepoDir 'reports\pc'; New-Item -ItemType Directory -Force $rp | Out-Null
        $md = "# PC 端名字标价补丁状态`n`n- 时间:$(Get-Date -Format 'yyyy-MM-dd HH:mm') (本机)`n- 结果:$status`n- 说明:$detail`n"
        if (Test-Path $rep) {
            try { $r = Get-Content $rep -Raw -Encoding UTF8 | ConvertFrom-Json
                  $md += "- 报告:改名 $($r.patched_names) 个;警告 $($r.warnings.Count) 条`n" } catch {}
        }
        Set-Content -Path (Join-Path $rp 'latest.md') -Value $md -Encoding UTF8
        Invoke-Git add reports/pc/latest.md
        Invoke-Git commit -q -m "pc: 名字标价补丁 $status $(Get-Date -Format 'yyyy-MM-dd HH:mm')" -- reports/pc/latest.md
        Invoke-GitPush   # 推不上去(没权限/没网)就留在本地,下次运行再推
    }
    Stop-Transcript | Out-Null
    $lock.Close()
    # 退出码:完成/演练=0,失败=1,跳过=2(调用方主要看 last-run.json 的 status,退出码作兜底)
    switch ($status) { '完成' { $code = 0 } '演练' { $code = 0 } '跳过' { $code = 2 } default { $code = 1 } }
    exit $code
}
