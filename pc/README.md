# 给 PC 端 agent 的说明:名字标价补丁(地上/背包/仓库里物品名后面显示价格)

> 读完照做即可。遇到本文没写到的情况,停下来把现象和日志告诉用户,不要自己猜着改游戏文件。

## 0. 这是什么、谁决定的
- 用户(2026-12-11)决定:在游戏 PC 上修改游戏的物品名字表,让通货等物品名后面显示价格,如“混沌石 170E”。**这会修改游戏文件,违反 GGG 使用条款,存在封号风险,用户已知悉并自己承担。**
- 名字后缀由 poe2radar 仓库生成:`data/labels/<联赛>/names.csv`(每 3 小时更新;装备门槛或模板一改也会马上重出)。名字是按“底子种类”改的,看不到单件的物品等级和词缀,所以只写底子层面的话(2026-12-16 起,规格 `docs/specs/2026-12-16-名字与热键-design.md`):
  - `混沌石 6E`:通货等,按官方 Currency Exchange 真实成交(带 metadata_path);**不到 1E 的不写**。
  - `★幻影曲刃 物%≈5D`:自己 BD 要的底子,★ 放在名字最前面,只写 ★(2026-12-18 起;不再写选它的原因和物品等级,单件够不够看过滤器的颜色)。角色快照超过 24 小时不写 ★。★ 放前面靠上游工具价格表的 `new_name` 列给整名:`pc/merge_labels.py` 用官方原表导出的繁中名拼成“★ + 原名 + 空格 + 其余后缀”。
  - `砥鋒匕首 物%≈5D`:蓝装只带这一条高档词缀时值多少(2026-12-18 起,规格 `docs/specs/2026-12-18-蓝装词缀与热键优先级-design.md`);价不随底子变的写到这一类的所有底子上。
  - `祭儀頭冠 白82+13C`:值钱的白装底子,“物品等级 ≥82 的白板”的一口价(实价)。
  - `雕紋小刀 物傷≈23E`:带这几条词缀时值多少。**≈ 是理想价,不是这件的实价**,这件到底有没有要按热键看。
  - 一个底子有几段时用 `|` 接起来,如 `★祭儀頭冠 白82+13C|物%≈5D`。后缀里没有空格。白装底子和词缀组合只有英文名,由 `pc/merge_labels.py` 用游戏英文名字表换算。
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
   git -C C:\poe2radar\poe2_price checkout 1713e317d418f98cb492d54ce11e31750f4ee6cb
   ```
   (2026-12-14 由 b008c7f 升到 1713e31:上游适配新赛季名字表——修了新表上 UTF-16 名字的对齐、生成后逐条读回校验;
   GGPK 提取改为只读打开;新增索引指纹与事务写入,本仓库脚本已改用。`BundleExtractor.exe` SHA256 `cec72fe3…662dddc`。)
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
   **退出游戏时也写一次**(用户 2026-12-16 决定):加 `-OnGameExit`,会多装一个常驻任务 `poe2radar-labels-exit`(`watch_game_exit.ps1 -FromGit -Apply -Ask`),
   每 15 秒看一次游戏进程在不在;全部退出并等 30 秒确认没重开后,**右下角弹窗问要不要更新**(用户 2026-12-17 要求,`label_prompt.pyw`)。点“更新价签”才跑一次 `update_price_labels.ps1`,
   写完在同一个窗里提示结果;点“这次不用”就不写,下次退出再问;不点就一直等着,游戏又开了窗口自己关掉。从 git 取价签,不需要 NAS。两个任务都经 `run_hidden.pyw` 启动,除了这个提示没有别的窗口。
   开机登录那次不弹窗,直接写。
   要恢复“另外每 3 小时一次”加 `-Every3Hours`。不用“系统启动时”触发器:那是 SYSTEM 账户在登录前跑,拿不到用户的 GitHub 凭据和 Python。
   独立客户端写入流程:提取前用 `--ggpk-index-sha256` 记下索引指纹 → 写前确认 `Content.ggpk` 没被占用 →
   `--patch-ggpk <ggpk> <zip> pc\work\ggpk-transaction <指纹>`(指纹变了写入器拒绝写,退出码 3,脚本记“跳过”)→
   `--verify-ggpk-zip` 读回校验;已提交但校验失败时按提交回执的新指纹写回写入前的那份名字表并校验,未提交则只读核对原表还在。
9. 本机 git 要能提交状态:仓库里配好 `user.name/user.email`(`git config --local`);全局代理连不上时在仓库里 `git config --local http.proxy ""`。

## 3. 日常
- 定时任务每次开机登录时跑一次,装了 `-OnGameExit` 的话每次退出游戏后约 30–45 秒弹窗,确认后也跑一次;用户想立刻更新:关游戏后运行一次 `update_price_labels.ps1`。价签没变化时不重写、不提交状态。
- 游戏打补丁后,名字表会被官方覆盖,下次运行会重新打。补丁打完游戏会自己马上重开,中间没有能写的空档,所以**打完补丁的第一局看不到价签**,退出后在弹窗里点“更新价签”,再开就有(2026-12-17 实测)。
- 每次都从**官方原表**重新加价签(存在 `pc\work\official-table.*`,不进 git),不在已加过价签的表上叠加:上游只去得掉 `3E`/`<1E` 这类纯价格,去不掉 `★…`、`白82+…`、`…≈…`,
  在旧表上重写会变成“★ ★”(2026-12-16 实测 22 件)。别删 `pc\work\`:删了之后脚本认不出旧价签,会报“已有带本补丁后缀的名字”并拒绝写,要先在启动器里修复游戏文件。
- 日志在 `pc\logs\`;状态写到仓库 `reports/pc/latest.md`(有推送权限就提交推送,没有就留在本地)。

## 4. 还原
- 最干净:用游戏平台校验/修复游戏文件(Steam:属性 → 已安装文件 → 验证完整性;独立客户端:启动器的检查文件),名字表回到官方原样。
- 先停用定时任务,否则会重新写上:`Unregister-ScheduledTask -TaskName poe2radar-price-labels -Confirm:$false`;装过 `-OnGameExit` 的再 `Stop-ScheduledTask -TaskName poe2radar-labels-exit; Unregister-ScheduledTask -TaskName poe2radar-labels-exit -Confirm:$false`。

## 5. 出问题时
- “提取名字表失败”:多半是语言目录名不对或游戏更新中,先核对第 2 步第 5 条。
- 生成补丁包时报表结构不对(signature / layout 之类):游戏更新改了表结构,上游工具需要更新。看 weixiao030/poe2_price 是否有新提交,告诉用户“需要更新固定版本”,不要自己改上游代码。
- 引擎报“游戏在运行”:关闭游戏后再跑。
- 任何报错:把 `pc\logs\` 最新一份的关键行(不含任何令牌)告诉用户,或写进 `reports/pc/latest.md`。
- 修改 `pc\*.ps1` 时保持 UTF-8 带 BOM(仓库测试会检查);改动经用户同意后可以提交 `pc/` 下的文件。

## 6. 热键查价(P2,2026-12-11 加入)
用途:在背包、仓库、商人窗口里查“这件值不值得卖、标多少”。游戏里悬停物品按 **Ctrl+C**(游戏自带的复制物品文字)就直接弹出提示(2026-12-18 起,用户要求把复制和查价合成一步);查价键(默认 **F2**)用来对剪贴板里的物品再查一次,游戏外也能用。点提示打开依据链接(交易网站搜索页),8 秒后自动关。
工具**不替用户按 Ctrl+C**(那等于往游戏发按键,违反 D5),只是在游戏在前台时看到用户自己按了 Ctrl+C / Ctrl+Alt+C,等游戏把物品文字放进剪贴板再查;复制的不是物品文字(如聊天)就什么都不做。

- **不改游戏文件**,和上面的名字标价补丁互不影响(补丁加在底子名后的价签,查价时会自动去掉)。
- 边界(红线 D5):只在用户按查价键时读一次剪贴板;不向游戏发送任何按键,不读屏,不读游戏内存,不碰账号。价格是本仓库的数据,本机查表,不访问交易网站;工具每 3 小时 `git pull --ff-only` 一次;拉到新数据、装备门槛或查价代码(`poe2radar/*.py`)后,下一次查价自动用上,不用重启。只有 `pc/price_check.pyw` 自己改了才要重启:再跑一次 `install_price_check.ps1 -Uninstall` 和安装。
- 只用 Python 标准库(ctypes + tkinter),不用装任何包。
- 收按键有两条路(2026-12-18 起):游戏不在前台时 F2 用系统热键;**游戏在前台时 Ctrl+C 和 F2 都走键盘钩子**。游戏 1.0.0.5(2026-12-17)起,自己在前台时会挡掉别的程序的系统热键,此后 F2 在游戏里一次都没收到过;用冒充游戏的窗口复现了两种挡法(原始输入屏蔽热键、游戏钩子吞键),钩子都能收到。钩子只认 F2、Ctrl+C、Ctrl+Alt+C,修饰键要完全一致,其他键原样放过、不记录、不拦截;每 5 秒重挂一次,排到游戏自己的钩子前面,所以游戏刚启动的头几秒可能按了没反应。日志里每次查价会写明是“复制”“钩子”(游戏里按 F2)还是“系统热键”。

安装:
1. 离线自测(不需要游戏):`py -3 pc\price_check.pyw --text-file pc\samples\rare_boots.txt`,应打印出“華麗脛甲 · 物品等级 79”和结论。
2. 安装并启动(每次登录 Windows 时自动在后台启动):`powershell -ExecutionPolicy Bypass -File pc\install_price_check.ps1`。查价键被别的软件占用时加 `-Hotkey F3`(或 `Ctrl+Shift+D` 这类组合)。屏幕右下角会闪一下“poe2radar 查价已启动”。
3. 请用户进游戏试 3 件物品(最好一件稀有鞋子、一件戒指、一件白装底子),确认:
   - 提示能弹出,并且**游戏没有失去焦点、没有被最小化**。游戏要用“窗口化全屏/无边框”模式,独占全屏时提示可能显示不出来。
   - 把这 3 件的 Ctrl+C 文字各存成一个 txt,放进仓库 `reports/pc/samples/`(物品文字不含账号信息;有“備註:”那行的话删掉),连同弹出的内容写进 `reports/pc/latest.md` 提交。Mac 端用这些真实样本核对解析。
4. 卸载:`powershell -ExecutionPolicy Bypass -File pc\install_price_check.ps1 -Uninstall`。日志在 `pc\logs\price_check.log`。

想让提示判断“缺的词缀还能不能做出来”,复制时用 **Ctrl+Alt+C**(高级复制,带前缀/后缀);普通 Ctrl+C 也能查,只是不知道前后缀还有没有空位。

提示里的几种结论:
- **值得卖**:建议标价(快卖价)/ 耐心价 / 可信度(A 或 B)/ 依据模板和档位 / 几小时前抽样。
- **需人工**:对上的模板还在试运行或可信度不够,不给价;点提示看同类挂单。
- **不值得**:对上的档位一口价低于最小计价单位。
- **没有匹配的模板**:现有模板没覆盖这件,不代表不值钱(模板只覆盖少数品类);词缀好的话去交易站按词条查一下。下面可能附“做装潜力”(带破裂词缀、物品等级 ≥82、还有空词缀位)。
- **接近组合,没全中**(2026-12-16):没有整套对上,但中了某个词缀组合的一部分。列出中了几条、缺哪条、现在是多少;“补齐后理想价 ≈…”是补齐之后的价,**不是这件现在的价**。
- **后续有用**(和自己 BD 有关,排在最前):这件是装备门槛里的目标底子或目标品类。逐条写核心词缀有没有、第几档、够不够目标;缺的那条还能不能做(已污染 / 物品等级够到第几档 / 前后缀有没有空位);角色快照在 24 小时内才和身上那件比,否则写明快照是多久前的。
- **认不出底子**:识别数据(`data/ref/zh-Hant.json`,来自开源查价器 EE2)比游戏旧,告诉用户“需要更新 EE2 数据”。

## 7. 下一步(还没做)
稀有装词条标记(鉴定后词条后面带模板门槛标记)需要改上游引擎的白名单并扩展词条说明表,等本页流程在 PC 上跑通后另行说明。

## 8. 从 NAS 取价签(可选,2026-12-14 加入)
用途:价签不再靠本机 git 拉,而是 Mac 发布到 NAS、游戏电脑从 NAS 取。**不配就什么都不变**(仍按第 2–3 节从 git 拉 names.csv)。

NAS 路径示例(各联赛是 `price-labels` 下的子目录):
```
\\NAS-HOST\NAS-SHARE\poe2radar\price-labels\conquerorsofwraeclast
    \manifest.json                         ← 指针(消费者只认它)
    \by-hash\<sha256>\names.csv            ← 不可变:目录名就是文件内容的 sha256
    \receipts\<机器名>-<时间>.json          ← 回执(尽力而为)
```

**一次性配置**
1. 在 `pc\config.ps1` 填(UTF-8 带 BOM):
   - `$NasLabelsRoot = '\\NAS-HOST\NAS-SHARE\poe2radar\price-labels'`
   - `$LeagueSlug = 'conquerorsofwraeclast'`(新赛季开服换这里)
   留空 `$NasLabelsRoot` = 不启用 NAS,保持原 git 方式。
2. 确认这台机器能访问该 UNC(用登录用户的 SMB 权限):`Test-Path '\\NAS-HOST\NAS-SHARE\poe2radar\price-labels\conquerorsofwraeclast\manifest.json'` 应为 True。

**先演练(不写游戏)**
```powershell
powershell -ExecutionPolicy Bypass -File pc\sync_price_labels.ps1
```
看输出和 `pc\work\receipts\<时间>.json`:`decision` 应是 `dry-run`,`copied=true`、`applied=false`;`pc\work\nas\<sha>\names.csv` 是暂存并二次校验过的价签。`decision=nas-unreachable` 表示 NAS/manifest 没取到(**此时不会回退 git、不会动游戏**);`invalid` 表示 schema/联赛/sha 对不上。

**真正写游戏**(关游戏后)
```powershell
powershell -ExecutionPolicy Bypass -File pc\sync_price_labels.ps1 -Apply
```
它复用 `update_price_labels.ps1 -Prices <暂存 csv>` 写入,并以后者写的 `pc\work\last-run.json` 的 `status` 判定:**只有“完成”才算 applied**,“跳过/失败/演练”都不算(不会把拷贝当成已应用)。成功后把 `applied/sha256/game_token/source_utc` 记到 `pc\work\applied-state.json`;下次同一 sha 且游戏文件未更新就跳过,游戏更新过(文件标识变)即使 CSV 相同也会重新验证并写入。

**装成自动触发**(登录后一次 + 游戏退出时)
```powershell
powershell -ExecutionPolicy Bypass -File pc\install_sync_task.ps1            # 仅演练(默认)
powershell -ExecutionPolicy Bypass -File pc\install_sync_task.ps1 -Apply     # 真写游戏
```
装两个登录任务:`...-sync-logon`(登录后延迟 2 分钟同步一次,等 SMB/网络就绪)和 `...-sync-watch`(常驻,低开销轮询进程名 `PathOfExile*`,**只检测进程是否存在**,从“在跑”变“全退”时同步一次)。两者共用一把锁防重入;写入前被复用的入口会再查一次游戏没开 = 最后防游戏重开。建议先用默认(演练)装一次,确认 `pc\work\receipts\` 回执正常,再加 `-Apply`。
- 启用 NAS 后,若不想让旧的 `poe2radar-price-labels` 任务再按 git 数据改游戏:`Disable-ScheduledTask -TaskName poe2radar-price-labels`(可逆,`Enable-ScheduledTask` 恢复)。不启用 NAS 时旧任务行为完全不变。`poe2radar-labels-exit`(第 2 节第 8 条)同理,启用 NAS 后也要停用。
- **启用前要先修**:`sync_price_labels.ps1` 用 `Content.ggpk` 的大小和修改时间判断游戏有没有更新。2026-12-16 实测一次游戏更新换掉了名字表,这两项却都没变,
  它会误判“已应用过”而跳过。应改用 `BundleExtractor.exe --ggpk-index-sha256` 的索引指纹。另外 `install_sync_task.ps1` 仍用 `-WindowStyle Hidden`,在 Windows Terminal 下会弹窗,也应改用 `run_hidden.pyw`。

**关闭 / 回滚**
1. 卸载同步任务:`powershell -ExecutionPolicy Bypass -File pc\install_sync_task.ps1 -Uninstall`。
2. `pc\config.ps1` 把 `$NasLabelsRoot` 清空 → 回到从 git 拉的老方式。
3. 想恢复旧定时任务:`Enable-ScheduledTask -TaskName poe2radar-price-labels`。
4. 要把游戏名字表还原成官方原样,按第 4 节(平台校验/修复游戏文件)。
- 日志在 `pc\logs\sync-*.log`;状态/回执在 `pc\work\`(都不进 git、不含凭据)。
