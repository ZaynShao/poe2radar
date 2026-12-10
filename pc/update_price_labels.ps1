<#
poe2radar 名字标价补丁(PC 端)。说明见 pc\README.md。
流程:游戏没开才继续 → git pull 本仓库 → 取最新 names.csv → 从游戏提取当前名字表
      → 用 weixiao030/poe2_price 的脚本按 metadata_path 加价(先去掉旧价)→ 写回游戏。
-DryRun:只生成补丁包和报告,不写游戏。
#>
param([switch]$DryRun)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $here 'config.ps1')
$logDir = Join-Path $here 'logs'; New-Item -ItemType Directory -Force $logDir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmm'
Start-Transcript -Path (Join-Path $logDir "labels-$stamp.log") | Out-Null
$status = '失败'; $detail = ''
try {
    if (Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -like 'PathOfExile*' }) {
        $status = '跳过'; $detail = '游戏正在运行'; return
    }
    git -C $RepoDir pull --rebase --autostash -q
    $csv = Get-ChildItem (Join-Path $RepoDir 'data\labels') -Recurse -Filter names.csv -ErrorAction SilentlyContinue |
           Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $csv) { $status = '跳过'; $detail = '仓库里还没有 data/labels/*/names.csv(开服后成交数据积累几小时才会有)'; return }
    $index = Join-Path $GameDir 'Bundles2\_.index.bin'
    $exe = Join-Path $ToolDir '物价补丁\tools\BundleExtractor\BundleExtractor.exe'
    $py  = Join-Path $ToolDir '物价补丁\tools\poe2_name_price_patch.py'
    $gamePath = "data/balance/$Language/baseitemtypes.datc64"
    $work = Join-Path $here 'work'; New-Item -ItemType Directory -Force $work | Out-Null
    $dat = Join-Path $work 'baseitemtypes.datc64'; $zip = Join-Path $work 'poe2radar-names.zip'; $rep = Join-Path $work 'report.json'

    & $exe $index $gamePath $dat
    if ($LASTEXITCODE) { throw "提取名字表失败(退出码 $LASTEXITCODE),核对语言目录 $Language" }
    # 白装底子行只有英文名:提取英文名字表并导出,用 merge_labels.py 换成 metadata_path
    $enDat = Join-Path $work 'baseitemtypes_en.datc64'; $enCsv = Join-Path $work 'names_en.csv'; $merged = Join-Path $work 'prices_merged.csv'
    & $exe $index $EnglishGamePath $enDat
    if ($LASTEXITCODE) { throw "提取英文名字表失败(退出码 $LASTEXITCODE),核对 config.ps1 的 EnglishGamePath" }
    & $Python @PythonArgs $py export --source $enDat --output $enCsv
    & $Python @PythonArgs (Join-Path $here 'merge_labels.py') $csv.FullName $enCsv $merged
    if ($LASTEXITCODE) { throw "合成价格表失败(退出码 $LASTEXITCODE)" }
    & $Python @PythonArgs $py build --source $dat --prices $merged --output-zip $zip --game-path $gamePath `
        --separator $Separator --keep-existing-price --report $rep
    if ($LASTEXITCODE) { throw "生成补丁包失败(退出码 $LASTEXITCODE),见上方输出" }
    if ($DryRun) { $status = '演练'; $detail = "补丁包 $zip 已生成,未写入游戏;价格清单 $($csv.FullName)"; return }
    & $exe --patch-bundles $index $zip
    if ($LASTEXITCODE) { throw "写入游戏失败(退出码 $LASTEXITCODE)" }
    $status = '完成'; $detail = "价格清单 $($csv.FullName)"
}
catch { $detail = $_.Exception.Message }
finally {
    Write-Host "$status:$detail"
    $rp = Join-Path $RepoDir 'reports\pc'; New-Item -ItemType Directory -Force $rp | Out-Null
    $md = "# PC 端名字标价补丁状态`n`n- 时间:$(Get-Date -Format 'yyyy-MM-dd HH:mm') (本机)`n- 结果:$status`n- 说明:$detail`n"
    if (Test-Path (Join-Path $here 'work\report.json')) {
        try { $r = Get-Content (Join-Path $here 'work\report.json') -Raw | ConvertFrom-Json
              $md += "- 报告:改名 $($r.patched_names) 个;警告 $($r.warnings.Count) 条`n" } catch {}
    }
    Set-Content -Path (Join-Path $rp 'latest.md') -Value $md -Encoding UTF8
    git -C $RepoDir add reports/pc/latest.md 2>$null
    git -C $RepoDir commit -q -m "pc: 名字标价补丁 $status $(Get-Date -Format 'yyyy-MM-dd HH:mm')" 2>$null
    git -C $RepoDir push -q 2>$null   # 没有推送权限就留在本地
    Stop-Transcript | Out-Null
}
