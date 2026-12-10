# 复制为 pc\config.ps1 后填写本机路径(config.ps1 不进 git)
$RepoDir  = 'C:\poe2radar\repo'                     # poe2radar 仓库
$ToolDir  = 'C:\poe2radar\poe2_price'               # weixiao030/poe2_price 克隆目录
$GameDir  = 'C:\Program Files (x86)\Grinding Gear Games\Path of Exile 2'   # 里面要有 Bundles2\_.index.bin
$Language = 'traditional chinese'                   # 按 README 第 2 步第 5 条核对
$EnglishGamePath = 'data/balance/baseitemtypes.datc64'   # 英文名字表(白装底子按英文名换算用),同样按第 5 条核对
$Python   = 'py'                                    # 或 python 的完整路径
$PythonArgs = @('-3')                               # 用 python.exe 时改成 @()
$Separator = ' '                                    # 名字与价格之间的分隔
