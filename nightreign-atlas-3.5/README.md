# Nightreign Atlas · 黑夜君临随动地图

Windows 桌面助手，适合两人组队、一边用手柄玩一边看副屏。打开游戏地图时，助手会标记教堂、据点、野外首领和两夜的首领位置。关图后，副屏保留最近一次定位，右上角继续显示缩圈倒计时。

**[下载 3.5 源码 ZIP](https://github.com/Andelu114/nightreign-atlas/archive/refs/heads/main.zip)** · Windows 10/11 x64 · 简体中文 · 游戏本体即可使用

## 3.5 更新

倒计时已移到卢恩栏左侧。自动识别模式下，余额下方会多一行小字。浅金色表示升到下一级还差多少卢恩，青绿色表示已经够升级。15 级显示「已满级」。按 **F4** 可以单独隐藏或恢复这行提示。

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
.\.venv\Scripts\python.exe atlas_replay_tests.py
.\.venv\Scripts\python.exe atlas_freeze_tests.py
.\.venv\Scripts\python.exe atlas_duo_tests.py
```

## 许可与致谢

基于 [NeuraXmy / Nightreign Overlay Helper v1.1.2](https://github.com/NeuraXmy/nightreign-overlay-helper/tree/v1.1.2) 的识别模块和数据。感谢 Fuwish 提供地图数据支持。项目采用 [AGPL-3.0-only](LICENSE)，来源和改动见 [NOTICE.md](NOTICE.md)。
