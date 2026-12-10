# 给 PC 端 agent 的说明:名字标价补丁(地上/背包/仓库里物品名后面显示价格)

> 读完照做即可。遇到本文没写到的情况,停下来把现象和日志告诉用户,不要自己猜着改游戏文件。

## 0. 这是什么、谁决定的
- 用户(2026-12-11)决定:在游戏 PC 上修改游戏的物品名字表,让通货等物品名后面显示价格,如“混沌石 170E”。**这会修改游戏文件,违反 GGG 使用条款,存在封号风险,用户已知悉并自己承担。**
- 价格由 poe2radar 仓库生成:`data/labels/<联赛>/names.csv`(每 3 小时更新)。通货等按官方 Currency Exchange 真实成交量加权(带 metadata_path);白装好底子按“该底子 82 级白板”的一口价(只有英文名,由 `pc/merge_labels.py` 用游戏英文名字表换算)。
- 改表和写回游戏用开源工具 **weixiao030/poe2_price**(作者“weixiao030”)的现成组件:`BundleExtractor.exe`(提取/写回,带游戏运行检查与事务备份)和 `poe2_name_price_patch.py`(按 metadata_path 给名字加价)。按其《使用许可》:仅个人自用、不分发、保留原作者署名与风险提示。

## 1. 红线
- 只在游戏**完全关闭**时改(脚本和引擎都会检查)。
- 只改一张表:`data/balance/<客户端语言>/baseitemtypes.datc64`(物品显示名)。不改别的游戏文件,不改游戏程序,不注入任何东西。
- 不自动化游戏客户端(不点、不按键、不读屏);不碰 PoE 账号和任何凭据。
- GitHub 登录由用户本人完成(`gh auth login` 或 Git Credential Manager);你不要索要、记录或回显令牌。

## 2. 一次性安装(Windows)
1. 准备:Git、Python 3.10+(`py -3 --version` 能用)。
2. 克隆本仓库(私有,需用户先登录 GitHub),比如到 `C:\poe2radar\repo`。
3. 克隆开源工具并固定版本(已在 Mac 端核对过的提交):
   ```powershell
   git clone https://github.com/weixiao030/poe2_price.git C:\poe2radar\poe2_price
   git -C C:\poe2radar\poe2_price checkout b008c7ff023861e5007f770073824faf65d34563
   ```
   需要的文件都在 `物价补丁\tools\` 下:`BundleExtractor\BundleExtractor.exe`、`BundleExtractor\oo2core.dll`、`poe2_name_price_patch.py`。
   上游仓库约 3.5 GB(含发布包)。可以只拉需要的部分:`git clone --filter=blob:none --no-checkout ...` 后在 **PowerShell** 里
   `git sparse-checkout set --no-cone '/物价补丁/tools/' '/README.md' '/使用许可.md'` 再 checkout 固定提交(Git Bash 会把 `/物价补丁/...` 错改成 `C:/Program Files/Git/...`)。
4. 复制 `pc\config.example.ps1` 为 `pc\config.ps1`(不进 git),填本机路径:仓库目录、工具目录、游戏目录、客户端语言、Python 命令。
   游戏目录两种都支持,脚本自动识别:Steam 版里有 `Bundles2\_.index.bin`;**官方独立客户端**里是一个 `Content.ggpk`(本机就是这种,2026-12-11)。
   `config.ps1` 有中文注释,要存成 UTF-8 **带 BOM**(中文 Windows 的 PowerShell 5.1 按 GBK 读不带 BOM 的文件)。
5. 确认语言目录名:
   ```powershell
   # Steam 版(Bundles2):列出全部文件
   & "C:\poe2radar\poe2_price\物价补丁\tools\BundleExtractor\BundleExtractor.exe" --list "<游戏目录>\Bundles2\_.index.bin" C:\poe2radar\files.tsv
   Select-String -Path C:\poe2radar\files.tsv -Pattern 'balance/.*/baseitemtypes.datc64'
   # 独立客户端(Content.ggpk):直接试提取,成功即目录名对(只读,不改游戏)
   & "C:\poe2radar\poe2_price\物价补丁\tools\BundleExtractor\BundleExtractor.exe" --extract-ggpk "<游戏目录>\Content.ggpk" "data/balance/traditional chinese/baseitemtypes.datc64" C:\poe2radar\probe.datc64
   ```
   客户端语言在 `文档\My Games\Path of Exile 2\poe2_production_Config.ini` 的 `language=`(zh-TW → `traditional chinese`)。
   用户用中文客户端:国际服一般是 `traditional chinese`。把实际看到的目录名填进 `config.ps1` 的 `$Language`;
   英文表(没有语言子目录的那一个,一般是 `data/balance/baseitemtypes.datc64`)填进 `$EnglishGamePath`。
6. 先演练(不写游戏):`powershell -ExecutionPolicy Bypass -File pc\update_price_labels.ps1 -DryRun`。看 `pc\work\report.json`:替换了多少行、有无警告。
7. 关闭游戏,正式跑一次:`powershell -ExecutionPolicy Bypass -File pc\update_price_labels.ps1`。进游戏看混沌石、神圣石等通货名字后面是否带价。
8. 装定时任务(用户 2026-12-11 决定:**每次开机登录 Windows 时跑一次**,延迟 2 分钟;游戏开着时自动跳过):`powershell -ExecutionPolicy Bypass -File pc\install_task.ps1`。
   要恢复“另外每 3 小时一次”加 `-Every3Hours`。不用“系统启动时”触发器:那是 SYSTEM 账户在登录前跑,拿不到用户的 GitHub 凭据和 Python。
   独立客户端写入流程:写前确认 `Content.ggpk` 没被占用 → `--patch-ggpk` → `--verify-ggpk-zip` 读回校验;失败自动写回写入前的那份名字表并校验。
9. 本机 git 要能提交状态:仓库里配好 `user.name/user.email`(`git config --local`);全局代理连不上时在仓库里 `git config --local http.proxy ""`。

## 3. 日常
- 定时任务每次开机自己跑一次;用户想立刻更新:关游戏后运行一次 `update_price_labels.ps1`。
- 游戏打补丁后,名字表会被官方覆盖,下次运行会自动重新打。
- 日志在 `pc\logs\`;状态写到仓库 `reports/pc/latest.md`(有推送权限就提交推送,没有就留在本地)。

## 4. 还原
- 最干净:用游戏平台校验/修复游戏文件(Steam:属性 → 已安装文件 → 验证完整性;独立客户端:启动器的检查文件),名字表回到官方原样。
- 然后停用定时任务:`Unregister-ScheduledTask -TaskName poe2radar-price-labels -Confirm:$false`。

## 5. 出问题时
- “提取名字表失败”:多半是语言目录名不对或游戏更新中,先核对第 2 步第 5 条。
- 生成补丁包时报表结构不对(signature / layout 之类):游戏更新改了表结构,上游工具需要更新。看 weixiao030/poe2_price 是否有新提交,告诉用户“需要更新固定版本”,不要自己改上游代码。
- 引擎报“游戏在运行”:关闭游戏后再跑。
- 任何报错:把 `pc\logs\` 最新一份的关键行(不含任何令牌)告诉用户,或写进 `reports/pc/latest.md`。

## 6. 下一步(还没做)
稀有装词条标记(鉴定后词条后面带模板门槛标记)需要改上游引擎的白名单并扩展词条说明表,等本页流程在 PC 上跑通后另行说明。
