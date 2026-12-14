# 复制为 pc\config.ps1 后填写本机路径(config.ps1 不进 git)
$RepoDir  = 'C:\poe2radar\repo'                     # poe2radar 仓库
$ToolDir  = 'C:\poe2radar\poe2_price'               # weixiao030/poe2_price 克隆目录
$GameDir  = 'C:\Program Files (x86)\Grinding Gear Games\Path of Exile 2'   # 里面要有 Bundles2\_.index.bin
$Language = 'traditional chinese'                   # 按 README 第 2 步第 5 条核对
$EnglishGamePath = 'data/balance/baseitemtypes.datc64'   # 英文名字表(白装底子按英文名换算用),同样按第 5 条核对
$Python   = 'py'                                    # 或 python 的完整路径
$PythonArgs = @('-3')                               # 用 python.exe 时改成 @()
$Separator = ' '                                    # 名字与价格之间的分隔

# --- NAS 价签同步(可选,sync_price_labels.ps1 用)---
# 留空 = 不启用 NAS,保持原来从 git 拉 names.csv 的方式不变。
# 填了才会从 NAS 取价签;此时 sync 脚本是发车判据,NAS 不通不会回退到 git 再 apply。
$NasLabelsRoot = ''                                 # 例:'\\NAS-HOST\NAS-SHARE\poe2radar\price-labels'
$LeagueSlug    = 'conquerorsofwraeclast'            # 要同步哪个联赛(与 NAS 上的子目录名一致)
