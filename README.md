# Nightreign Atlas · 黑夜君临随动地图 3.9.0

[下载发布包](https://github.com/Andelu114/nightreign-atlas/releases) · Windows 10/11 x64 · 简体中文 · 无需 DLC

打开游戏地图，助手会识别本局地图，在游戏和副屏标出教堂、监牢、首领与夜圈。关图后副屏保留上次定位，游戏内可查看缩圈倒计时和升级还差多少卢恩。助手通过画面识别工作，无法在关图后持续追踪坐标。

## 快速开始

1. 退出旧助手，包括托盘里的实例。把 ZIP 完整解压到有写入权限、准备长期使用的新文件夹，例如 `D:\NightreignAtlas`。无需放进游戏目录。
2. 双击 **Start.cmd**。首次启动需要联网，请等依赖和地图资源下载完。安装目录里的 `.venv` 和 `.atlas-tools` 由启动器管理，初始化后请保留在原路径。
3. 推荐使用 16∶9 无边框窗口。进入远征后打开地图，缩到全图并让自己的图标保持可见约一秒。识别结果接近时，核对后点「确认此图」。双人定位不准时，在副屏指定「我的颜色」。
4. 点「布局」调整计时、卢恩差额、情报卡和路线清单的位置、大小与透明度。点「图层与按键」修改快捷键。关闭窗口会收起到托盘，完全退出请点「退出」。

**地图助手可以单独使用。** 朋友无需安装助手。持续识别模式下，回到圆桌厅堂后会尝试清空上局并显示待机。中途退局后若旧标记仍在，点「新一局」并重开全图。选择「仅开图识别」可用 Xbox 手柄 View 键唤醒，此模式停用圆桌、卢恩、战斗和天数自动识别。

## 无缝联机管理

<img src="manager.png" width="480" alt="无缝联机管理面板，包括启动入口、难度倍率和备份选项">

- 需要联机的玩家请各自安装兼容的 [Seamless Co-op](https://www.nexusmods.com/eldenringnightreign/mods/3)，使用相同版本。发布包不含该 Mod。助手会查找本机 Steam 游戏库。未安装或找不到配置时，无缝启动按钮不可用。
- 在「无缝联机管理」选择启动官方版或无缝联机。游戏运行时请先退出再切换。调整联机倍率并保存时，助手会先备份 `nrsc_settings.ini`。
- 官方存档 `.sl2` 与无缝存档 `.co2` 各自独立。通过助手启动前、助手检测到游戏退出后会尝试备份。请让助手运行到备份完成。也可在退出游戏后点「立即备份」，在 `%LOCALAPPDATA%\Nightreign Atlas\Backups` 查看备份。
- 模式依据本次启动后的存档写入判断。识别为无缝联机后，房主或单人可启用本机 **F4** 跟随。客机可关闭跟随，在房主暂停和恢复时各按一次 **Ctrl + F11**。跟随依据本机按键，无法确认游戏是否接受暂停。如果计时偏了，使用「校时」修正。助手不会控制游戏缩圈或首领生成。

## 地图与语音

- 双人路线默认关闭。找钥匙时，① 表示有机会取得石剑钥匙的要塞或大教堂，② 表示推荐监牢。距离按直线估算，助手无法确认宝箱是否已开。
- 监牢标注首领名，副屏支持放大隐城。金色菱形代表宝藏参考点，绿色甲虫代表掉护符的粪金龟候选区域。事件、弱点与点位仅供参考，实际刷新以游戏为准。
- 卢恩数字变化后会等待读数稳定再显示升级差额。未识别时可在副屏查看状态或打开「升级计算器」。
- 语音按事件触发并去重，不限总次数。可在「布局」中试听。公开包使用已安装的 Windows 中文语音，未附带个人录音。
- 若有授权的离线语音，在 `Start.cmd` 同级新建 `doubao` 文件夹，把 `voice-lines.json` 复制进去并改名为 `lines.json`。将对应的 24 kHz、16 位、单声道 PCM WAV 放在同一目录，例如 `one0.wav`。动态片段见 `atlas_doubao.py`。重启助手，启用「优先使用离线语音包」后试听。

![游戏内缩圈倒计时](countdown.png)
![升级差额提示](wallet.png)

## 默认快捷键

| 按键 | 功能 |
| --- | --- |
| F2、F3 | 留给 Discord |
| F4 | 留给游戏，可选跟随本机暂停 |
| Ctrl + F11 | 仅暂停或恢复助手计时 |
| Ctrl + F7、F8、F9（均按住 Ctrl） | 分别开关语音、找钥匙、升级差额 |
| F5 | 缩圈倒计时 |
| F6 | 暂停识别并隐藏图层，再按恢复 |
| F7、F8 | 开关路线、切换天数 |
| F9、Shift + F9 | 路线清单、允许安排一座监牢 |
| F10、Shift + F10 | 跳过下一站、撤销跳过 |
| Shift + F1 | 夜圈 |
| Ctrl + F5、Ctrl + F6、Ctrl + F10 | 教堂、首领、据点 |
| Shift + F5、Shift + F6 | 重新识图、切换候选地图 |
| Shift + F7、Shift + F8 | 宝藏、护符虫候选点 |

## 安装排查

启动器优先使用已安装的 64 位 Python 3.13。未找到时会下载并校验 [uv 0.9.18](https://github.com/astral-sh/uv/releases/tag/0.9.18)，在当前文件夹安装独立的 Python 3.13.11。依赖来自 PyPI，识图组件来自固定版本的上游仓库。首次安装需能访问这些站点。

如果地图资源下载失败，手动下载[固定版本的上游 ZIP](https://codeload.github.com/NeuraXmy/nightreign-overlay-helper/zip/4a6bc6aaf8269e191ab80f67fadc02f78448b09c)，保留压缩格式，改名为 `upstream.zip` 放在 `Start.cmd` 旁，再运行启动器。脚本会校验 SHA-256。

在解压目录打开 PowerShell，可单独准备环境并检测识图组件。最后两条命令用于离线回归测试，测试前请退出运行中的助手。

```powershell
.\Start.cmd --check
.\.venv\Scripts\python.exe atlas_coop_tests.py
.\.venv\Scripts\python.exe atlas_hall_tests.py
```

## 许可与致谢

采用 [AGPL-3.0-only](LICENSE)。识别模块和数据基于 [NeuraXmy / Nightreign Overlay Helper v1.1.2](https://github.com/NeuraXmy/nightreign-overlay-helper/tree/v1.1.2)。感谢 Fuwish 提供地图数据支持。详见 [NOTICE.md](NOTICE.md) 和 [更新说明](CHANGELOG.md)。
