# Nightreign Atlas · 黑夜君临随动地图

Windows 桌面助手，适合两人组队、一边用手柄玩一边看副屏。打开游戏地图时，助手会标记教堂、据点、野外首领和两夜的首领位置。关图后，副屏保留最近一次定位，右上角继续显示缩圈倒计时。

**[下载当前源码 ZIP](https://github.com/Andelu114/nightreign-atlas/archive/refs/heads/main.zip)** · Windows 10/11 x64 · 简体中文 · 游戏本体即可使用

## 3.8.2 离线语音支持

- 使用 F2 开关语音。在「布局」中可选择 8 个场景试听，再点一次停止。系统需有可用的 Windows 中文语音或自备匹配的离线音频。
- 公开版不含配音录音。没有匹配的语音包时，助手使用 Windows 中文语音。关闭「优先使用离线语音包」并保存，也可以直接使用系统语音。
- 自备语音包时，在 Start.cmd 同级创建 doubao 文件夹，将 voice-lines.json 复制到该文件夹并改名为 lines.json。将有使用授权的 24 kHz 单声道 16 位 PCM WAV 放在同一文件夹，文件名对应表中的标识，例如 one0.wav。动态方位、距离和倒计时片段见 atlas_doubao.py。重启助手后试听。
- 从 3.5 升级建议解压到新文件夹，双击新目录的 Start.cmd。旧版可留作备份。

## 3.8.1 卢恩显示修复

- 适配 4K 宽字距 HUD。余额动画期间短暂提示正在核对卢恩，连续两次读数一致后更新差额，避免保留旧数值。沿用 3.8 的快捷键和布局设置。

## 3.8 更新

- 确认地图后，游戏开图情报卡和副屏显示夜王及两夜首领的常规形态伤害建议，含相对低抗性。特殊事件按布局预告，未必触发。金色菱形标出 1–3 个宝藏参考点，绿色甲虫标出可能刷新护符虫的区域。虫点不保证刷新，特殊地形会略去部分区域。
- 点「布局」拖动计时、卢恩差额、开图情报和路线清单，分别调整大小和不透明度。保存后生效。副屏位置在正常退出或收起时保存。可在布局中试听语音，开关首圈和靠近提醒。靠近提醒要求最近 2.5 秒内取得定位。
- F2 控制中文语音。按事件播报，不限总次数。同一触发去重，语音重叠时缩圈优先。支持当天首领和方位、特殊事件预告、两次缩圈前约 45 秒、附近宝藏、可选虫点和第三天夜王。定位超过 25 秒只报缩圈时间，估算计时不报缩圈。切出、暂停、未确认地图时静音。

## 3.7 更新

- 新远征优先通过 DAY 1 横幅重置。持续识别还会检查稳定回到等级 1、已确认的地形或夜王变化等信号。仅重新识图或切换候选不会重置同局计时。仍有残留时点「新一局」并重新开全图。
- 封印监牢用淡紫色「牢」标出，优先显示首领名。副屏支持放大特殊地形。新增[雪山](https://thefifthmatt.github.io/nightreign/caligo/262.html)与[火山](https://thefifthmatt.github.io/nightreign/libra/187.html)参考位置。冰龙标记代表同一条龙的出没区域。
- 中文语音的最新规则见上方 3.8 说明。
- **F3** 控制副屏找钥匙。① 为可能有石剑钥匙的要塞或大教堂，② 为推荐监牢。手持钥匙与宝箱状态无法自动判定，点「换一处」可切换候选。参考[石剑钥匙攻略](https://www.pcgamer.com/games/rpg/elden-ring-nightreign-stonesword-key-locations/)。远近按地图直线估算，地形和战斗会增加耗时。
- 识图分数接近时，核对地图后点「确认此图」，也可按 Shift + F6 换一张。未确认地图时不播报、不推荐钥匙路线。

## 3.6 更新

- 在隐城和周边新增 9 处固定首领与精英遭遇标记。识图后点「放大隐城」查看，点 1× 回全图。红色圆环为[参考位置](https://thefifthmatt.github.io/nightreign/fulghor/235.html)，不能判断目标是否存活。鼠标悬停在副屏点位上可查看名称。
- 持续识别模式下自动校准等级与卢恩的位置和亮度。数字稳定后，游戏内与副屏都会显示差额。如果没出现，先看副屏下方「卢恩」一行的状态，也可用「升级计算器」手动核算。
- 只在游戏前台工作。关图后继续检测可见的数字，战术地图保留最近定位。切换「仅开图识别」可减少采集。

### 游戏内提示

倒计时已移到卢恩栏左侧。持续识别模式下，余额下方会多一行小字。浅金色表示升到下一级还差多少卢恩，青绿色表示已经够升级。15 级显示「已满级」。按 **F4** 可以单独隐藏或恢复这行提示。

![卢恩不足与足够升级时的界面示意](wallet.png)

助手根据游戏左上角的等级、右上角的余额和[普通远征升级费用](https://baspla.github.io/nightreign/)计算差额。请保持这两处数字可见，建议使用默认 HUD 和 16∶9、1080p 或更高分辨率。数字跳动或识别不稳定时，提示会暂时隐藏。识别结果仅供参考。

![缩圈倒计时在平时、最后 30 秒和最后 10 秒的显示效果](countdown.png)

## 第一次使用

1. 安装 [Python 3.13 Windows 64 位版](https://www.python.org/downloads/windows/)，保留 Python 启动器。
2. 将 ZIP 完整解压到有写入权限的独立文件夹。无需放进游戏目录。
3. 双击 **Start.cmd**。首次启动会在当前文件夹创建 Python 虚拟环境，从 PyPI 安装依赖，并从 GitHub 下载和校验固定版本的地图识别组件。首次下载较大，请等窗口完成初始化。
4. 让游戏保持在前台，建议使用 16∶9 无边框窗口。进入远征后，把游戏地图缩到最远，停留 1–2 秒。看到地图编号后即可正常缩放和拖动。
5. 双人图标同时出现时，用副屏下方的「我的颜色」指定自己。只有想使用助手的人需要安装。

## 游戏中常用的操作

| 按键 | 作用 |
| --- | --- |
| Shift + F7 / Shift + F8 | 开关宝藏 / 护符虫候选 |
| F2 | 开关中文语音 |
| F3 | 开关副屏找钥匙 |
| F4 | 显示或隐藏升级差额提示，默认开启 |
| F5 | 显示或隐藏游戏内缩圈倒计时 |
| F6 | 暂停识别并隐藏图层，再按恢复 |
| F7 | 开关双人路线推荐，初始关闭 |
| F8 | 切换 DAY 1 和 DAY 2 |
| F9 / Shift + F9 | 显示路线清单 / 允许安排一座监牢 |
| F10 / Shift + F10 | 跳过下一站 / 撤销跳过 |
| Shift + F1 至 F4 | 分别切换夜圈、教堂、首领和据点 |
| Shift + F5 / Shift + F6 | 重新识图 / 切换候选地图 |

快捷键可在「图层与按键」中修改。想减少采集时，选「仅开图识别」，用 Xbox 手柄的 View 键唤醒。此模式会停用升级差额提示，以及天数和战斗的自动识别。关闭窗口会收起到托盘，需彻底退出时请点「退出」。

### 怎么读缩圈提示

- 从 DAY 横幅开始计时，首圈在 04:30 开始、07:30 结束，二圈在 11:00 开始、14:00 结束。最后 30 秒变黄，最后 10 秒变红。漏掉横幅时从首次识图估算，点击「校时」即可对齐游戏提示。
- DAY 1 的青色四角标记指向第一夜首领所在的圈内参考点。[同一地图布局可能有不同的首圈](https://thefifthmatt.github.io/nightreign/)，完整边界请看游戏里的白圈。
- 选择路线推荐后，助手会按最近位置和预计剩余时间规划下一站。战斗结束判断可能出错，可以手动跳过或撤销。关闭推荐会停止路线重算，普通标记和倒计时仍可用。

### 识图停住了怎么办

先确认 F6 已开启，游戏在前台，地图无遮挡。退回完整地图按 Shift + F5，保持静止 1–2 秒。新远征若残留旧图，请点「新一局」。如果只有玩家位置没动，检查「我的颜色」。

## 工作方式与限制

助手在本机识别游戏窗口的局部画面，不读取游戏进程内存、不注入 DLL、不改游戏文件或存档。关闭地图后无法持续取得玩家坐标。游戏更新、HDR、遮挡和显示缩放都可能影响识别。第三方工具没有官方联机安全保证，请自行查阅[游戏服务条款](https://nightreign.eldenring.jp/termsofservice_en.html)。

## 手动安装与回放测试

在解压目录打开 PowerShell，运行以下命令。首次安装成功后可直接用最后一行启动。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.\.venv\Scripts\python.exe setup_assets.py
.\.venv\Scripts\pythonw.exe -E -s atlas.pyw
```

如资源下载失败，可从[固定提交的源码 ZIP](https://codeload.github.com/NeuraXmy/nightreign-overlay-helper/zip/4a6bc6aaf8269e191ab80f67fadc02f78448b09c)手动下载，再给 `setup_assets.py` 加上 `--archive 文件路径`。脚本会检查 SHA-256 校验值。

测试前请退出助手，避免全局快捷键冲突。测试使用上游样本和模拟画面，结果写入 `local/`。

```powershell
.\.venv\Scripts\python.exe atlas_tests.py
.\.venv\Scripts\python.exe atlas_tide_tests.py
.\.venv\Scripts\python.exe atlas_wallet_tests.py
.\.venv\Scripts\python.exe atlas_companion_tests.py
.\.venv\Scripts\python.exe atlas_intel_tests.py
.\.venv\Scripts\python.exe atlas_expedition_tests.py
.\.venv\Scripts\python.exe atlas_city_tests.py
.\.venv\Scripts\python.exe atlas_replay_tests.py
.\.venv\Scripts\python.exe atlas_freeze_tests.py
.\.venv\Scripts\python.exe atlas_duo_tests.py
```

## 许可与致谢

基于 [NeuraXmy / Nightreign Overlay Helper v1.1.2](https://github.com/NeuraXmy/nightreign-overlay-helper/tree/v1.1.2) 的识别模块和数据。感谢 Fuwish 提供地图数据支持。项目采用 [AGPL-3.0-only](LICENSE)，来源和改动见 [NOTICE.md](NOTICE.md)。
