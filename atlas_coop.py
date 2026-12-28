"""Local Seamless Co-op settings, launch and save safety. Never opens game memory."""

import ctypes as ct
from ctypes import wintypes as wt
import hashlib, os, logging, re, shutil, tempfile, time, winreg, subprocess
from pathlib import Path
from dataclasses import dataclass
from PyQt6.QtCore import Qt, QThread, QTimer
from PyQt6.QtWidgets import (
    QDialog,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QFrame,
    QSlider,
    QSpinBox,
    QCheckBox,
    QMessageBox,
)

PRESETS = {"原版": (100, 100, 100), "轻松": (80, 100, 100), "休闲": (60, 80, 80)}
NAMES = ("health_scaling", "damage_scaling", "posture_scaling")
GAME_ID = "2622380"
K = ct.WinDLL("kernel32", use_last_error=True)


class Entry(ct.Structure):
    _fields_ = [
        ("size", wt.DWORD),
        ("uses", wt.DWORD),
        ("pid", wt.DWORD),
        ("heap", ct.c_size_t),
        ("module", wt.DWORD),
        ("threads", wt.DWORD),
        ("parent", wt.DWORD),
        ("priority", wt.LONG),
        ("flags", wt.DWORD),
        ("exe", wt.WCHAR * 260),
    ]


K.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
K.CreateToolhelp32Snapshot.restype = wt.HANDLE
K.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
K.OpenProcess.restype = wt.HANDLE
K.CloseHandle.argtypes = [wt.HANDLE]
K.GetProcessTimes.argtypes = [wt.HANDLE] + [ct.POINTER(ct.c_ulonglong)] * 4
for api in (K.Process32FirstW, K.Process32NextW):
    api.argtypes = [wt.HANDLE, ct.POINTER(Entry)]


def process_start():
    """None if closed, 0 when start time is unavailable. Query-only metadata."""
    snap = K.CreateToolhelp32Snapshot(2, 0)
    if snap in (None, ct.c_void_p(-1).value):
        raise ct.WinError(ct.get_last_error())
    try:
        e = Entry()
        e.size = ct.sizeof(e)
        more = K.Process32FirstW(snap, ct.byref(e))
        launching = False
        while more:
            if e.exe.lower() == "nrsc_launcher.exe":
                launching = True
            if e.exe.lower() == "nightreign.exe":
                proc = K.OpenProcess(0x1000, False, e.pid)
                if not proc:
                    return 0
                try:
                    ts = [ct.c_ulonglong() for _ in range(4)]
                    if K.GetProcessTimes(proc, *[ct.byref(t) for t in ts]):
                        return ts[0].value / 1e7 - 11644473600
                    return 0
                finally:
                    K.CloseHandle(proc)
            more = K.Process32NextW(snap, ct.byref(e))
        if ct.get_last_error() != 18:
            raise ct.WinError(ct.get_last_error())
        return 0 if launching else None
    finally:
        K.CloseHandle(snap)


def read_option(raw, key):
    pattern = (
        rb"(?im)^([ \t]*"
        + key.encode()
        + rb"[ \t]*=[ \t]*)([a-z0-9]+)(?=[ \t]*(?:[;#].*)?\r?$)"
    )
    matches = list(re.finditer(pattern, raw))
    if len(matches) != 1:
        raise ValueError("配置缺少或重复 " + key)
    return matches[0]


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def atomic(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


@dataclass
class Store:
    game: Path
    saves: Path
    backups: Path

    @property
    def ini(self):
        return self.game / "SeamlessCoop/nrsc_settings.ini"

    @property
    def launcher(self):
        return self.game / "nrsc_launcher.exe"

    def ready(self):
        return all(
            p.is_file()
            for p in (
                self.ini,
                self.launcher,
                self.game / "SeamlessCoop/nrsc.dll",
                self.game / "nightreign.exe",
            )
        )

    def settings(self):
        raw = self.ini.read_bytes()
        if read_option(raw, "save_file_extension")[2].lower() != b"co2":
            raise ValueError("需要独立 .co2 存档，已停止操作")
        values = tuple(int(read_option(raw, k)[2]) for k in NAMES)
        if max(values) > 1000:
            raise ValueError("数值超出编辑范围")
        return raw, values

    def update(self, old, values):
        if len(values) != 3 or not all(
            type(v) == int and 0 <= v <= 1000 for v in values
        ):
            raise ValueError("倍率应在 0 至 1000 之间")
        raw, prev = self.settings()
        if old != raw:
            raise ValueError("配置已在外部更改，请重开管理窗口")
        if tuple(values) == prev:
            return
        new = raw
        for k, v in zip(NAMES, values):
            start, end = read_option(new, k).span(2)
            new = new[:start] + str(v).encode() + new[end:]
        atomic(
            self.backups
            / "设置"
            / (
                "nrsc-"
                + time.strftime("%Y%m%d-%H%M%S")
                + "-"
                + str(time.time_ns())[-6:]
                + ".ini"
            ),
            raw,
        )
        if self.ini.read_bytes() != raw:
            raise ValueError("配置已变化，请重新打开")
        atomic(self.ini, new)
        if self.ini.read_bytes() != new:
            raise OSError("写入后校验失败")

    def files(self):
        return sorted(
            p
            for p in self.saves.glob("*/NR0000.*")
            if p.name.lower()
            in {"nr0000.sl2", "nr0000.co2", "nr0000.sl2.bak", "nr0000.co2.bak"}
            and p.parent.name.isdigit()
            and p.is_file()
        )

    def mode(self, start):
        if start is None:
            return "未启动"
        if not start:
            return "启动中 · 待确认"
        types = {
            p.suffix.lower()
            for p in self.files()
            if p.suffix.lower() in (".sl2", ".co2") and p.stat().st_mtime >= start
        }
        return {(".co2",): "无缝联机", (".sl2",): "官方版"}.get(
            tuple(types), "游戏运行中 · 待确认"
        )

    def backup(self):
        # Content-addressed snapshots retain both save families without rewriting duplicates.
        files = self.files()
        if not any(p.suffix.lower() in (".sl2", ".co2") for p in files):
            raise FileNotFoundError("未找到原版或无缝存档")
        if process_start() is not None:
            raise RuntimeError("请先退出游戏再备份")
        state = [(p.relative_to(self.saves), digest(p)) for p in files]
        code = hashlib.sha256(repr(state).encode()).hexdigest()[:20]
        parent = self.backups / "存档"
        parent.mkdir(parents=True, exist_ok=True)

        def verify(folder):
            return all(
                (folder / p).is_file() and digest(folder / p) == h for p, h in state
            )

        for previous in parent.glob("*-" + code):
            if verify(previous):
                return previous
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dest = parent / (stamp + "-" + code)
        with tempfile.TemporaryDirectory(dir=parent, prefix=".writing-") as tmp:
            staged = Path(tmp) / "saves"
            for p, h in state:
                (staged / p.parent).mkdir(parents=True, exist_ok=True)
                shutil.copy2(self.saves / p, staged / p)
            if (
                not verify(staged)
                or process_start() is not None
                or any(digest(self.saves / p) != h for p, h in state)
            ):
                raise RuntimeError("游戏已启动或存档正在变化，备份已取消")
            (staged / "SHA256.txt").write_text(
                "".join(f"{h}  {p}\n" for p, h in state), encoding="utf8"
            )
            staged.rename(dest)
        return dest

    def launch(self, coop):
        if process_start() is not None:
            raise RuntimeError("游戏已运行，不能重复启动")
        if coop:
            if not self.ready():
                raise FileNotFoundError("未找到无缝联机安装文件")
            self.settings()
            subprocess.Popen([str(self.launcher)], cwd=str(self.game))
        else:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"
            ) as key:
                steam = Path(winreg.QueryValueEx(key, "SteamExe")[0])
            if not steam.is_file() or steam.name.lower() != "steam.exe":
                raise FileNotFoundError("未找到 Steam")
            subprocess.Popen([str(steam), "-applaunch", GAME_ID], cwd=str(steam.parent))


class Backup(QThread):
    def __init__(self, store, task, parent):
        super().__init__(parent)
        self.store = store
        self.task = task
        self.error = None

    def run(self):
        try:
            self.folder = self.store.backup()
        except Exception as exc:
            logging.exception("Save backup failed")
            self.error = str(exc)


class Edge:
    """Sample only F4; never register it as a system hotkey or synthesize input."""

    def __init__(self):
        self.down = False

    def sample(self, down, eligible):
        fired = down and not self.down and eligible
        self.down = down
        return fired


def locate_game(root):
    """Use the local install layout or find the Steam library containing this game."""
    nearby = root.parent / "Game"
    if (nearby / "nightreign.exe").is_file():
        return nearby
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam = Path(winreg.QueryValueEx(key, "SteamExe")[0]).parent
        libraries = [steam]
        folders = steam / "steamapps/libraryfolders.vdf"
        if folders.is_file():
            for folder in re.findall(r'(?im)^\s*"path"\s*"([^"]+)"', folders.read_text(encoding="utf-8-sig",errors="replace")):
                path = Path(folder.replace("\\\\","\\"))
                if path.is_absolute() and not str(path).startswith("\\\\"):
                    libraries.append(path)
        for library in libraries:
            apps = library / "steamapps"
            if not (apps / f"appmanifest_{GAME_ID}.acf").is_file():
                continue
            game = apps / "common/ELDEN RING NIGHTREIGN/Game"
            if (game / "nightreign.exe").is_file():
                return game
    except OSError:
        logging.warning("Unable to find Steam library")
    return nearby



class CoOp:
    def __init__(self, panel, root):
        self.panel = panel
        self.store = Store(
            locate_game(root),
            Path(os.environ["APPDATA"]) / "Nightreign",
            Path(os.environ["LOCALAPPDATA"]) / "Nightreign Atlas" / "Backups",
        )
        self.edge = Edge()
        self.mode = "未启动"
        self.active = False
        self.job = None
        self.note = ""
        self.until = 0
        self.last_exit = None
        self.dialog = None
        self.poll = QTimer(panel)
        self.poll.timeout.connect(self.check)
        if not panel.testing:
            self.check()
            self.poll.start(2200)

    def check(self):
        try:
            start = process_start()
            active = start is not None
            mode = self.store.mode(start)
        except Exception:
            self.mode = "状态待确认"
            self.active = True
            self.render()
            return
        if self.until and not active and time.monotonic() >= self.until:
            self.note = "未检测到游戏启动，请检查 Steam 和启动器。"
            self.until = 0
        if self.active and not active:
            self.last_exit = time.monotonic()
            self.note = "游戏已退出，等待存档写入完成"
        if active:
            self.last_exit = None
            self.until = 0
            if not self.active:
                self.note = ""
        self.active, self.mode = active, mode
        if (
            self.last_exit is not None
            and time.monotonic() - self.last_exit > 3
            and not self.job
        ):
            self.last_exit = None
            self.start("exit")
        self.render()

    def start(self, task):
        if self.job or self.active or time.monotonic() < self.until:
            return
        self.last_exit = None
        self.note = "正在备份并校验存档…"
        self.job = Backup(self.store, task, self.panel)
        self.job.finished.connect(self.finished)
        self.job.start()
        self.render()

    def finished(self):
        job = self.job
        self.job = None
        job.deleteLater()
        if job.error:
            self.note = "备份失败 · " + job.error
        else:
            self.note = "存档已校验  ·  " + time.strftime(
                "%Y-%m-%d  %H:%M:%S", time.localtime(job.folder.stat().st_mtime)
            )
            if job.task in ("base", "coop"):
                try:
                    self.store.launch(job.task == "coop")
                    self.until = time.monotonic() + 30
                    self.note = "启动请求已发送 · 等待游戏窗口"
                except Exception as exc:
                    self.note = str(exc)
        self.render()

    def render(self):
        if hasattr(self.panel, "manager_button"):
            self.panel.manager_button.setToolTip(
                "无缝联机管理  ·  " + self.mode + "\n" + self.note
            )
        if hasattr(self.panel, "f4watch") and not self.panel.testing:
            watch = self.panel.f4watch
            enabled = self.mode == "无缝联机" and self.panel.prefs["follow_f4"]
            if enabled and not watch.isActive():
                watch.start(20)
            if not enabled and watch.isActive():
                watch.stop()
                self.edge = Edge()
        if self.dialog:
            self.dialog.render()

    def show(self):
        self.check()
        dlg = Manager(self)
        self.dialog = dlg
        try:
            dlg.exec()
        finally:
            self.dialog = None
            dlg.deleteLater()


class Manager(QDialog):
    def __init__(self, owner):
        super().__init__(owner.panel)
        self.owner = owner
        self.setWindowTitle("无缝联机管理")
        self.setMinimumWidth(560)
        self.setStyleSheet("""
          QFrame#box {background:#162530;border-radius:12px;border:1px solid #2b404b}
          QSpinBox {background:#101b25;border:1px solid #3d5460;border-radius:5px;padding:4px;color:#94e7d2}
          QPushButton#main:disabled {color:#71899a;background:#20313f;border-color:#394954}
          QPushButton:checked {color:#0d2d29;background:#8ae0cb}
          QCheckBox {spacing:8px;background:transparent}
          QLabel, QPushButton {font-size:14px}
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(21, 18, 21, 18)
        root.setSpacing(11)

        def label(txt, kind="muted"):
            w = QLabel(txt)
            w.setObjectName(kind)
            return w

        def button(txt, fn):
            b = QPushButton(txt)
            b.setAutoDefault(False)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(fn)
            return b

        def row(*items):
            line = QHBoxLayout()
            for item in items:
                if item is None:
                    line.addStretch()
                else:
                    line.addWidget(item)
            return line

        def box():
            frame = QFrame()
            frame.setObjectName("box")
            layout = QVBoxLayout(frame)
            layout.setContentsMargins(16, 13, 16, 14)
            layout.setSpacing(9)
            root.addWidget(frame)
            return layout

        self.mode = label("", "state")
        root.addLayout(row(label("无缝联机管理", "title"), None, self.mode))
        self.base = button("启动官方版   ·   .sl2", lambda: self.start("base"))
        self.coop = button("启动无缝联机   ·   .co2", lambda: self.start("coop"))
        self.coop.setObjectName("main")
        root.addLayout(row(self.base, self.coop))
        self.hint = label("")
        self.hint.setWordWrap(True)
        root.addWidget(self.hint)
        scale = box()
        self.apply = button("保存倍率", self.write)
        self.apply.setObjectName("main")
        self.kind = label("", "state")
        scale.addLayout(
            row(label("多人属性增长倍率", "section"), self.kind, None, self.apply)
        )
        self.presets = {}
        for title, values in PRESETS.items():
            b = button(title, lambda _, v=values: self.preset(v))
            b.setCheckable(True)
            self.presets[title] = b
        self.reset = button("撤销修改", lambda: self.preset(self.before))
        scale.addLayout(row(*self.presets.values(), self.reset))
        grid = QGridLayout()
        self.fields = []
        self.sliders = []
        for i, (name, hint) in enumerate(
            (
                ("敌人血量", "降低后多人战时血量增幅变小"),
                ("敌人伤害", "降低后多人战时伤害增幅变小"),
                ("敌人架势", "降低后更容易打出失衡"),
            )
        ):
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(0, 200)
            slider.setSingleStep(5)
            slider.setPageStep(10)
            slider.setToolTip(hint)
            value = QSpinBox()
            value.setRange(0, 1000)
            value.setSuffix(" %")
            value.setFixedWidth(95)
            value.setKeyboardTracking(False)

            def adjust(x, bar=slider):
                bar.setMaximum(max(200, x))
                bar.setValue(x)

            value.valueChanged.connect(adjust)
            slider.valueChanged.connect(value.setValue)
            self.fields.append(value)
            self.sliders.append(slider)
            grid.addWidget(label(name, "section"), i, 0)
            grid.addWidget(slider, i, 1)
            grid.addWidget(value, i, 2)
        grid.setColumnStretch(1, 1)
        scale.addLayout(grid)
        scale.addWidget(
            label("100% 保留原版多人增幅，0% 取消额外增幅。保存后下次启动生效。")
        )
        self.info = label("", "state")
        self.info.setWordWrap(True)
        scale.addWidget(self.info)
        self.raw = None
        self.before = (100, 100, 100)
        try:
            self.raw, self.before = owner.store.settings()
        except Exception as exc:
            self.info.setText("未找到无缝联机配置，请先单独安装 Mod。" if isinstance(exc,FileNotFoundError) else "配置不可用 · " + str(exc))
        for field in self.fields:
            field.valueChanged.connect(self.changed)
        self.preset(self.before)
        if self.raw is None:
            for w in [*self.fields, *self.sliders, *self.presets.values()]:
                w.setEnabled(False)

        group = box()
        self.follow = QCheckBox("房主 / 单人  ·  跟随游戏 F4 暂停与恢复计时")
        self.follow.setChecked(owner.panel.prefs["follow_f4"])
        self.follow.toggled.connect(
            lambda checked: owner.panel.change("follow_f4", checked)
        )
        group.addWidget(self.follow)
        self.sync_hint = label(
            "仅跟随本机按键。队友暂停或漏同步时，用 "
            + owner.panel.keys["sync"]
            + " 单独切换助手计时。"
        )
        self.sync_hint.setWordWrap(True)
        group.addWidget(self.sync_hint)
        files = box()
        self.back = button("立即备份", lambda: owner.start("manual"))
        files.addLayout(
            row(
                label("存档保护", "section"),
                None,
                self.back,
                button("打开备份目录", self.open_folder),
            )
        )
        files.addWidget(
            label("助手启动游戏前、检测到退出后自动备份。原版和无缝进度独立。")
        )
        self.status = label("", "state")
        self.status.setWordWrap(True)
        files.addWidget(self.status)
        root.addLayout(
            row(
                label("F2 / F3 留给 Discord    ·    F4 留给游戏"),
                None,
                button("完成", self.close),
            )
        )
        self.render()

    def values(self):
        return tuple(f.value() for f in self.fields)

    def preset(self, v):
        for field, x in zip(self.fields, v):
            field.setValue(x)
        self.changed()

    def changed(self):
        current = self.values()
        dirty = current != self.before and self.raw is not None
        self.kind.setText(
            ""
            if self.raw is None
            else ("自定义" if current not in PRESETS.values() else "")
        )
        for title, b in self.presets.items():
            b.setChecked(PRESETS[title] == current and self.raw is not None)
        self.apply.setEnabled(
            dirty and self.owner.job is None and time.monotonic() >= self.owner.until
        )
        self.reset.setEnabled(dirty)
        if self.raw is not None:
            self.info.setText(
                ("未保存    ·    当前文件  " if dirty else "已保存    ·    ")
                + "   /   ".join(f"{v}%" for v in self.before)
            )

    def write(self):
        try:
            self.owner.store.update(self.raw, self.values())
            self.raw, self.before = self.owner.store.settings()
            self.changed()
            return True
        except Exception as exc:
            QMessageBox.warning(self, "未保存倍率", str(exc))
            return False

    def start(self, task):
        if task == "coop" and self.values() != self.before:
            if (
                QMessageBox.question(self, "保存修改", "先保存当前倍率并启动无缝联机？")
                != QMessageBox.StandardButton.Yes
            ):
                return
            if not self.write():
                return
        self.owner.start(task)

    def open_folder(self):
        try:
            folder = self.owner.store.backups
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(folder)
        except OSError as err:
            QMessageBox.warning(self, "无法打开目录", str(err))

    def render(self):
        c = self.owner
        self.mode.setText(
            ("运行中   ·   " if c.mode in ("无缝联机", "官方版") else "") + c.mode
        )
        lock = c.active or c.job is not None or time.monotonic() < c.until
        self.base.setEnabled(not lock)
        self.coop.setEnabled(not lock and c.store.ready() and self.raw is not None)
        self.back.setEnabled(not lock)
        self.hint.setText(
            "请先退出当前游戏再切换版本。模式按本次启动后写入的存档识别。"
            if c.active
            else "通过 Steam 邀请同版本好友。无缝联机使用独立存档。"
        )
        self.status.setText(
            c.note
            or (
                "退出游戏后可手动备份"
                if c.active
                else "每次备份都会校验文件，相同内容只保存一份。"
            )
        )
        self.changed()

    def reject(self):
        if self.raw is not None and self.values() != self.before:
            if (
                QMessageBox.question(self, "尚未保存", "放弃对倍率的修改？")
                != QMessageBox.StandardButton.Yes
            ):
                return
        super().reject()
