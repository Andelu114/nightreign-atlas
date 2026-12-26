"""Nightreign Atlas, local desktop client. AGPL-3.0-only. See LICENSE and NOTICE.md."""

import os, sys, json, logging, time, traceback
from pathlib import Path
from logging.handlers import RotatingFileHandler

ROOT = Path(__file__).resolve().parent
os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="2", NROH_DATA_DIR=str(ROOT / "local"))
logging.basicConfig(
    level=logging.WARNING,
    handlers=[
        RotatingFileHandler(ROOT / "atlas.log", maxBytes=256000, backupCount=1, encoding="utf-8")
    ],
    format="%(asctime)s %(levelname)s %(message)s",
)


def fail(kind, err, tb):
    logging.error("Exception", exc_info=(kind, err, tb))
    if sys.stderr:
        traceback.print_exception(kind, err, tb)


sys.excepthook = fail
from PyQt6.QtCore import Qt, QTimer, QSize, QLockFile, QStandardPaths
from PyQt6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QPushButton,
    QComboBox,
    QSlider,
    QFrame,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QSystemTrayIcon,
    QMenu,
    QMessageBox,
    QDialog,
)
from PyQt6.QtNetwork import QLocalSocket, QLocalServer
from atlas_live import Run, RouteJob
from atlas_duo import clock
from atlas_tide import tide, TideHud, WalletHud, PHASES
from atlas_view import Preview, Layer, make_icon, LAYERS, COLORS
from atlas_win import Keys, Scan, foreground, area, logical, u
from atlas_core import ID
from atlas_routes import load_plans
from atlas_duo import Guide, selected
from PyQt6.QtGui import QPixmap, QImage

KEYS = {
    "wallet": "F4",
    "timer": "F5",
    "on": "F6",
    "skip": "F10",
    "undo": "Shift+F10",
    "route": "F7",
    "day": "F8",
    "details": "F9",
    "key": "Shift+F9",
    "night": "Shift+F1",
    "heal": "Shift+F2",
    "boss": "Shift+F3",
    "site": "Shift+F4",
    "again": "Shift+F5",
    "next": "Shift+F6",
}
ROUTE = {"route": "推荐路线", "day": "切换天数", "details": "游戏内清单", "key": "允许一座监牢"}
ACTIONS = {
    "wallet": "升级卢恩提示",
    "timer": "游戏缩圈倒计时",
    "skip": "跳过下一站",
    "undo": "撤销跳过",
    "on": "全部图层",
    **ROUTE,
    **LAYERS,
    "again": "重新识别",
    "next": "切换候选",
}
PATH = ROOT / "preferences-v35.json"
DEFAULTS = {
    "color": "自动",
    "timer": True,
    "wallet": True,
    "first": True,
    "demand": False,
    "route": False,
    "details": False,
    "on": True,
    "density": 0,
    "opacity": 93,
    "size": 100,
    **dict.fromkeys(LAYERS, True),
}
CHOICES = [
    mod + "F" + str(key) for mod in ("", "Ctrl+", "Shift+", "Ctrl+Shift+") for key in range(1, 12)
]


def load():
    p = DEFAULTS.copy()
    keys = KEYS.copy()
    try:
        src = next(
            f
            for f in (
                PATH,
                ROOT / "preferences-v34.json",
                ROOT / "preferences-v33.json",
                ROOT / "preferences-v32.json",
                ROOT / "preferences-v31.json",
            )
            if f.exists()
        )
        v = json.loads(src.read_text("utf8"))
        if src.name in ("preferences-v31.json", "preferences-v32.json"):
            v.update(route=False, details=False)
        for key, val in p.items():
            if type(v.get(key)) == type(val):
                p[key] = v[key]
        k = v.get("keys", {})
        k = {name: k.get(name, combo) for name, combo in KEYS.items()}
        for added in ("timer", "wallet"):
            if added not in v.get("keys", {}) and k[added] in [
                combo for name, combo in k.items() if name != added
            ]:
                k[added] = next(c for c in CHOICES if c not in k.values())
        if all(k.get(key) in CHOICES for key in keys) and len(set(k.values())) == len(keys):
            keys.update(k)
    except Exception:
        pass
    p.update(on=True, day=0, key=False)
    for name, lo, hi in [("density", 0, 2), ("opacity", 35, 100), ("size", 75, 150)]:
        p[name] = min(hi, max(lo, p[name]))
    return p, keys


STYLE = """
QWidget{background:#101820;color:#e7e9e9;font:14px 'Microsoft YaHei UI';}
QFrame#panel{background:#17232e;border:1px solid #2a3944;border-radius:14px}
QLabel{background:transparent;border:none}
QLabel#title{font:bold 24px 'Microsoft YaHei UI';color:#fbdfa3;}
QLabel#section{font:bold 15px 'Microsoft YaHei UI';color:#ecf4f5;}
QLabel#muted{color:#9fb3bf;font-size:13px}
QLabel#state{color:#8fe0cb;font-size:14px}
QPushButton,QComboBox{border:1px solid #394954;border-radius:7px;padding:7px 11px;background:#20313f;}
QPushButton:hover,QComboBox:hover{background:#304353;border-color:#638093}
QPushButton:checked,QPushButton#main{background:#89dec8;border-color:#89dec8;color:#0b2225;font-weight:bold}
QPushButton:disabled{color:#6a7a82}
QPushButton[feature="true"]{text-align:left;background:#16202a;color:#8296a3;border-color:#31414b;padding:8px}
QComboBox::drop-down{border:none;width:18px}
QSlider{background:transparent;min-height:20px}
QSlider::groove:horizontal{height:4px;background:#3d5360;border-radius:2px}
QSlider::sub-page:horizontal{background:#82d7c3;border-radius:2px}
QSlider::handle:horizontal{background:#b1f0e1;width:14px;margin:-5px 0;border-radius:7px}
QMenu{border:1px solid #34434f;padding:6px} QMenu::item{padding:7px 22px;} QMenu::item:selected{background:#264353}
"""


def label(text, kind="muted"):
    l = QLabel(text)
    l.setObjectName(kind)
    return l


def btn(text, slot):
    b = QPushButton(text)
    b.clicked.connect(slot)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def row(*items):
    h = QHBoxLayout()
    h.setSpacing(8)
    for w in items:
        if w is None:
            h.addStretch()
        else:
            h.addWidget(w)
    return h


class Panel(QWidget):
    def __init__(self, qt, testing=False):
        super().__init__()
        self.qt = qt
        self.setWindowTitle("黑夜君临 · 随动地图")
        self.resize(1210, 940)
        self.run = Run()
        self.catalog = {}
        self.prefs, self.keys = load()
        self.testing = testing
        self.plans = load_plans()
        self.seed = None
        self.source = label("等待全图")
        self.guide = Guide(self.prefs)
        self.rbuttons = {}
        self.hidden_since = 0
        self.live = None
        self.born = None
        self.index = 0
        self.hud = TideHud()
        self.wallet_hud = WalletHud()
        self.wallet_time = -100
        self.layer = Layer(self.prefs)
        self.preview = Preview(self.prefs)
        self.scan = Scan()
        self.retired = []
        self.retry_at = 0
        self.job = None
        self.map_at = None
        self.route_error = False
        self.ambiguous = False
        self.map_info = label("等待全图")
        self.route_toggle = btn("", lambda: self.action("route"))
        self.route_toggle.setCheckable(True)
        self.route_toggle.setToolTip("关闭后停止路线计算和战斗识别，保留地图、定位和所有常规标记。")
        self.recover = btn("重新识别", lambda: self.action("again"))
        self.hot = Keys(self.action)
        self.qt.installNativeEventFilter(self.hot)
        self.buttons = {}
        self.state = label("正在载入地图…", "state")
        self.state.setMinimumWidth(130)
        self.master = btn("", lambda: self.action("on"))
        self.master.setCheckable(True)
        root = QVBoxLayout(self)
        root.setContentsMargins(23, 20, 23, 19)
        root.setSpacing(14)
        self.budget = QComboBox()
        self.budget.addItems(["自动识别", "仅开图识别"])
        self.budget.setToolTip(
            "仅开图时由 Xbox View 键唤醒，也可用重新识别快捷键。关闭战斗与 DAY 自动识别。"
        )
        self.budget.setCurrentIndex(int(self.prefs["demand"]))
        if self.prefs["demand"]:
            self.scan.demand.set()
        self.budget.currentIndexChanged.connect(self.capture_mode)
        root.addLayout(
            row(
                label("随动地图", "title"),
                label("3.5"),
                self.route_toggle,
                self.budget,
                btn("图层与按键", lambda: self.settings.exec()),
                btn("新一局", self.begin),
                None,
                self.state,
                self.master,
            )
        )
        body = QHBoxLayout()
        body.setSpacing(18)
        root.addLayout(body, 1)
        left = QVBoxLayout()
        left.setSpacing(8)
        self.mapbox = QWidget()
        self.mapbox.setLayout(left)
        left.setContentsMargins(0, 0, 0, 0)
        body.addWidget(self.mapbox, 10)
        self.zoomLabel = label("1.00 ×", "state")
        self.location = label("打开地图并保持玩家图标可见", "state")
        left.addLayout(row(label("战术地图", "section"), self.source, None, self.location))
        left.addWidget(self.preview, 1)
        self.preview.changed.connect(lambda z: self.zoomLabel.setText(f"{z:.2f} ×"))
        left.addLayout(
            row(
                label("滚轮缩放 · 左键拖动"),
                self.zoomLabel,
                None,
                *[btn(f"{z}×", lambda _, z=z: self.preview.zoom(z)) for z in (1, 2, 3, 5)],
            )
        )
        self.timertext = label("等待 DAY 横幅或首次定位", "state")
        self.tide_label = label("等待 DAY 横幅或首次识图", "state")
        self.timer_toggle = btn("", lambda: self.action("timer"))
        self.timer_toggle.setCheckable(True)
        self.timer_toggle.setToolTip("开关游戏右上角的缩圈倒计时。关图后继续计时。")
        self.first_toggle = btn("首圈内点", lambda: self.action("first"))
        self.first_toggle.setCheckable(True)
        self.first_toggle.setToolTip("第一天标出首圈内的第一夜首领位置。首圈边界以游戏白圈为准。")
        left.addLayout(
            row(
                self.timer_toggle,
                self.tide_label,
                None,
                self.first_toggle,
                btn("校时", self.align_dialog),
            )
        )
        self.eventtext = label("全图停留 1 秒，定位后自动重算")
        self.color = QComboBox()
        self.color.addItems(["自动", "蓝", "绿", "红", "灰"])
        self.color.setCurrentText(self.prefs["color"])
        self.run.which = self.color.currentText()
        self.color.currentTextChanged.connect(self.playercolor)
        left.itemAt(left.count() - 1).layout().addWidget(label("  我的颜色"))
        left.itemAt(left.count() - 1).layout().addWidget(self.color)
        route = QVBoxLayout()
        route.setSpacing(9)
        self.routebox = routebox = QWidget()
        routebox.setLayout(route)
        routebox.setFixedWidth(358)
        route.setContentsMargins(0, 0, 0, 0)
        body.addWidget(routebox)
        self.routehead = label("本体   /   动态")
        route.addLayout(row(label("双人路线", "section"), None, self.routehead))
        route.addLayout(row(self.timertext, None))
        route.addWidget(self.guide, 1)
        self.eventtext.setWordWrap(True)
        route.addWidget(self.eventtext)
        route.addLayout(
            row(
                label("剩余时间"),
                None,
                btn("−30 秒", lambda: self.correct(30)),
                btn("+30 秒", lambda: self.correct(-30)),
            )
        )
        for n in ("day", "details", "key"):
            b = btn("", lambda _, k=n: self.action(k))
            b.setCheckable(n != "day")
            b.setStyleSheet("QPushButton{padding:7px 5px;font-size:13px}")
            self.rbuttons[n] = b
        route.addWidget(self.rbuttons["day"])
        route.addLayout(row(self.rbuttons["details"], self.rbuttons["key"]))
        self.skipbtn = btn("", lambda: self.action("skip"))
        self.undobtn = btn("", lambda: self.action("undo"))
        route.addLayout(row(self.skipbtn, self.undobtn))
        self.settings = QDialog(self)
        self.settings.setWindowTitle("图层与快捷键")
        tools = QVBoxLayout(self.settings)
        side = QFrame()
        side.setObjectName("panel")
        side.setFixedWidth(320)
        tools.addWidget(side)
        box = QVBoxLayout(side)
        box.setContentsMargins(18, 16, 18, 16)
        box.setSpacing(9)
        box.addLayout(row(label("地图图层", "section"), None, btn("快捷键", self.editkeys)))
        for name in LAYERS:
            b = btn("", lambda _, n=name: self.action(n))
            b.setProperty("feature", True)
            b.setCheckable(True)
            b.setStyleSheet(
                "QPushButton:checked{background:#1c303b;color:"
                + COLORS[name]
                + ";border:1px solid #425661;text-align:left;}"
            )
            box.addWidget(b)
            self.buttons[name] = b
        self.wallet_button = btn("", lambda: self.action("wallet"))
        self.wallet_button.setCheckable(True)
        self.wallet_button.setToolTip(
            "自动识别模式下，在原生卢恩栏下显示升下一级所差的卢恩。隐藏 HUD 时也会隐藏提示。"
        )
        box.addWidget(self.wallet_button)
        box.addSpacing(3)
        self.mode = QComboBox()
        self.mode.addItems(["自动 · 放大后增加据点", "精简 · 只看重点", "详细 · 显示全部类别"])
        self.mode.setCurrentIndex(self.prefs["density"])
        self.mode.currentIndexChanged.connect(lambda v: self.change("density", v))
        box.addWidget(self.mode)
        for key, name, start in [("size", "标记字号", 75), ("opacity", "不透明度", 35)]:
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(start, 150 if key == "size" else 100)
            slider.setValue(self.prefs[key])
            number = label(str(slider.value()) + "%", "state")
            number.setMinimumWidth(45)
            slider.valueChanged.connect(
                lambda v, k=key, t=number: (t.setText(str(v) + "%"), self.change(k, v))
            )
            box.addLayout(row(label(name), slider, number))
        box.addStretch()
        caution = label("漏识别 DAY 横幅时，可手动换天。", "state")
        box.addWidget(caution)
        self.tip = label(
            "每局先打开完整地图，静止约 1 秒。\\n识别后可直接用手柄缩放或拖动。".replace(
                "\\n", "\n"
            )
        )
        self.tip.setWordWrap(True)
        box.addWidget(self.tip)
        self.retry = btn("重新识别", lambda: self.action("again"))
        self.next = btn("切换候选", lambda: self.action("next"))
        box.addLayout(row(self.retry, self.next))
        self.note = label("仅在游戏位于前台且地图定位成功时绘制标记。")
        self.note.setMinimumWidth(300)
        self.note.setWordWrap(True)
        root.addLayout(
            row(
                self.note,
                None,
                self.map_info,
                self.recover,
                btn("退出", self.stop),
                btn("收起到托盘", self.hide_to_tray),
            )
        )
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.menu = QMenu()
        self.menu.addAction("打开随动地图", self.restore)
        self.menu.addAction("显示 / 隐藏全部", lambda: self.action("on"))
        self.menu.addAction("开关路线推荐", lambda: self.action("route"))
        self.menu.addAction("重新识别", lambda: self.action("again"))
        self.menu.addSeparator()
        self.menu.addAction("退出", self.stop)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(
            lambda r: self.restore() if r == QSystemTrayIcon.ActivationReason.Trigger else None
        )
        if not testing:
            self.tray.show()
        self.register()
        self.refresh()
        self.save()
        self.statusclock = QTimer(self)
        self.statusclock.timeout.connect(self.tick)
        self.statusclock.start(300)
        self.guard = QTimer(self)
        self.guard.timeout.connect(self.check)
        self.guard.start(85)
        self.start_scan()

    def start_scan(self):
        scan = self.scan
        if self.prefs["demand"]:
            scan.demand.set()
        if not self.prefs["on"]:
            scan.paused.set()
        if self.prefs["route"]:
            scan.routing.set()
        if self.prefs["wallet"] and not self.testing and not self.prefs["demand"]:
            scan.wallet.set()
        scan.balance.connect(self.show_wallet)
        scan.matched.connect(self.cachemap)
        scan.scenes.connect(self.setcatalog)
        scan.stream.connect(self.receive)
        scan.data.connect(self.updateLive)
        scan.start()
        if not self.testing:
            logging.warning(
                "Atlas 3.5 scan started, route=%s, demand=%s",
                self.prefs["route"],
                self.prefs["demand"],
            )

    def watch_scan(self, now):
        self.retired = [old for old in self.retired if old.isRunning()]
        scan = self.scan
        if now < self.retry_at or (
            scan.isRunning() and now - scan.heartbeat < (7 if scan.ready else 18)
        ):
            return
        self.retry_at = now + 15
        self.layer.hide()
        if len(self.retired) >= 2:
            self.state.setText("采集无响应 · 请重启助手")
            return
        logging.warning(
            "Restarting scanner after %.1fs, running=%s", now - scan.heartbeat, scan.isRunning()
        )
        scan.requestInterruption()
        for signal in (scan.matched, scan.scenes, scan.stream, scan.data, scan.balance):
            signal.disconnect()
        self.retired.append(scan)
        self.scan = Scan()
        self.live = None
        self.state.setText("正在恢复识别")
        self.start_scan()
        self.scan.wake.set()

    def show_wallet(self, observation):
        if isinstance(self.sender(), Scan) and self.sender() is not self.scan:
            return
        if (
            not observation
            or not self.prefs["wallet"]
            or not self.prefs["on"]
            or self.prefs["demand"]
            or self.testing
        ):
            self.wallet_hud.hide()
            return
        client, at, value = observation
        if not value or time.monotonic() - at > 1.1 or client != foreground():
            self.wallet_hud.hide()
            return
        self.wallet_time = at
        self.wallet_hud.display(value, client, logical)

    def check(self):
        if self.wallet_hud.isVisible() and (
            time.monotonic() - self.wallet_time > 1.65 or foreground() != self.wallet_hud.client
        ):
            self.wallet_hud.hide()
        if self.hud.isVisible() and not foreground():
            self.hud.hide()
        if self.layer.isVisible() and (
            not foreground() or time.monotonic() - self.hidden_since > 0.55
        ):
            self.layer.hide()

    def cachemap(self, data):
        if isinstance(self.sender(), Scan) and self.sender() is not self.scan:
            return
        born, rgb = data
        self.preview.base = QPixmap.fromImage(
            QImage(rgb.data, 750, 750, rgb.strides[0], QImage.Format.Format_RGB888)
        )
        if self.seed is None:
            self.preview.zoom(1)
        self.map_at = time.monotonic()
        self.preview.update()

    def setcatalog(self, catalog):
        if isinstance(self.sender(), Scan) and self.sender() is not self.scan:
            return
        self.catalog = catalog
        self.state.setText("等待游戏前台")
        if not self.testing:
            logging.warning("Scanner ready, routes=%d, hotkey conflicts=%s", len(catalog), self.bad)

    def capture_mode(self, index):
        if index:
            self.scan.demand.set()
            self.run.pending = None
            self.run.fight = False
        else:
            self.scan.demand.clear()
        self.change("demand", bool(index))
        self.statusnote()

    def align_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("缩圈校时")
        layout = QVBoxLayout(dlg)
        layout.addWidget(label("看到游戏开始缩圈时，点击对应按钮对齐时间。", "state"))
        layout.addWidget(label("开局 00:00　首缩 04:30　次缩 11:00　夜幕 14:00"))

        def align(sec):
            self.align_time(sec)
            dlg.accept()

        layout.addLayout(
            row(
                btn("今日开始", lambda: align(0)),
                btn("首圈开始", lambda: align(PHASES[0][0])),
                btn("二圈开始", lambda: align(PHASES[2][0])),
            )
        )
        layout.addLayout(
            row(
                label("倒计时微调"),
                None,
                btn("−10 秒", lambda: self.correct(10)),
                btn("+10 秒", lambda: self.correct(-10)),
            )
        )
        status = label("", "state")
        layout.addWidget(status)

        def show_status():
            status.setText(self.tide_label.text())

        timer = QTimer(dlg)
        timer.timeout.connect(show_status)
        timer.start(250)
        show_status()
        layout.addWidget(btn("完成", dlg.accept))
        dlg.exec()
        dlg.deleteLater()

    def align_time(self, elapsed):
        now = time.monotonic()
        self.run.setday(self.run.day, now, "手动")
        self.run.calibrate(elapsed - self.run.elapsed(now), now)
        self.syncplan()
        self.update_tide(now)

    def update_tide(self, now):
        normal = self.prefs["on"]
        r = self.run
        state = tide(r, now) if normal else None
        if not normal:
            msg = "已暂停显示"
        elif r.day3:
            msg = "DAY 3  ·  夜王战"
        elif state:
            source = "  ·  " + state.source if state.source != "横幅" else ""
            msg = f"D{state.day}  {state.label}  {state.clock}{source}"
        elif r.day in r.starts:
            msg = f"DAY {r.day + 1}  ·  夜间首领"
        else:
            msg = "等待首次识图" if self.prefs["demand"] else "等待 DAY 横幅或首次识图"
        if self.tide_label.text() != msg:
            self.tide_label.setText(msg)
        first = bool(self.prefs["first"] and state and state.day == 1 and state.phase < 2)
        if first != self.layer.first:
            self.layer.first = self.preview.first = first
            self.layer.update()
            self.preview.update()
        show = state and self.prefs["timer"] and not self.testing
        self.hud.display(state, foreground() if show else None, logical)

    def correct(self, delta):
        if not self.run.starts:
            return
        self.run.calibrate(delta, time.monotonic())
        self.update_tide(time.monotonic())
        self.syncplan()

    def playercolor(self, c):
        self.run.which = c
        self.run.resetpos()
        self.ambiguous = False
        self.change("color", c)

    def clear(self):
        self.wallet_hud.hide()
        self.run = Run()
        self.run.which = self.color.currentText()
        self.seed = None
        self.born = None
        self.live = None
        self.prefs.update(day=0, key=False)
        self.map_at = None
        self.ambiguous = False
        self.preview.base = QPixmap()
        self.preview.pins = ()
        self.preview.player = None
        self.layer.hide()
        self.source.setText("等待全图")
        self.location.setText("等待定位")
        self.refresh()

    def begin(self):
        self.clear()
        self.scan.recheck.set()

    def receive(self, data):
        if isinstance(self.sender(), Scan) and self.sender() is not self.scan:
            return
        self.scan.inflight.clear()
        if not data or not self.prefs["on"]:
            self.run.fight = False
            return
        now, t, spots, event, day, current = data
        if time.monotonic() - now > 1.5:
            return
        if day == 1:
            self.clear()
        if day in (1, 2):
            self.run.setday(day - 1, now, "横幅")
            self.prefs["day"] = day - 1
            self.syncplan()
        if day == 3:
            self.run.day3 = True
            self.syncplan()
        if current is not None and self.seed is not None:
            self.preview.base = QPixmap.fromImage(
                QImage(current.data, 750, 750, current.strides[0], QImage.Format.Format_RGB888)
            )
            self.preview.update()
        if t:
            self.map_at = now
        if self.seed is None:
            if day:
                self.update_tide(now)
            return
        if t and spots is not None:
            self.run.point(spots, t, now)
            self.ambiguous = len(spots) > 1 and self.run.which == "自动" and not self.run.lock
        if self.prefs["route"] and self.run.base:
            self.run.combat(event, now)
        self.tick()

    def tick(self):
        now = time.monotonic()
        s = self.run
        self.watch_scan(now)
        self.update_tide(now)
        if not self.prefs["on"]:
            self.map_info.setText("已暂停")
            return
        if self.map_at is None:
            self.map_info.setText("等待全图")
        elif now - self.map_at < 1:
            self.map_info.setText("地图更新中")
        else:
            self.map_info.setText(f"上次识图  {int(now - self.map_at)} 秒前")
        if self.prefs["route"] and (
            self.job is not None or s.base and (s.dirty or now - s.recalc >= 1.4)
        ):
            self.syncplan()
        age = now - s.last
        fresh = age < 1 and bool(self.live and self.live[2])
        if self.preview.player != s.pos or self.preview.fresh != fresh:
            self.preview.player = s.pos
            self.preview.fresh = fresh
            self.preview.update()
        if s.day3:
            self.timertext.setText("DAY 3   /   夜王战")
        elif s.day in s.starts:
            sec = s.elapsed(now)
            self.timertext.setText(
                f"DAY {s.day + 1}   /   距夜幕 {clock(max(0, 840 - sec))}   ·   {s.mode[s.day]}"
            )
        else:
            self.timertext.setText(
                "等待首次定位" if self.prefs["demand"] else "等待 DAY 横幅或首次定位"
            )
        if s.pos:
            self.location.setText(
                (f"{s.lock}色 · 正在定位" if fresh else f"{s.lock}色 · {int(age)} 秒前定位")
                + f"     {s.pos[0]} , {s.pos[1]}"
            )
        else:
            self.location.setText(
                "多人图标 · 请选择下方「我的颜色」"
                if self.ambiguous
                else "打开地图并保持玩家图标可见"
            )
        if not self.prefs["route"]:
            return
        prompt = (
            "血条已消失 · 请立即开地图核对"
            if s.pending
            else "战斗中 · 正在识别血条"
            if s.fight
            else s.reason
            if s.done or s.reason != "等待地图"
            else "按路线前进，战斗结束后开图定位"
            if s.pos
            else "全图停留 1 秒，定位后自动重算"
        )
        self.eventtext.setText(prompt)
        self.eventtext.setToolTip(prompt)
        self.routehead.setText(
            "已排除 " + str(len(s.done)) + " 站" if s.done else "本体   /   动态"
        )
        self.undobtn.setEnabled(bool(s.logs))
        self.skipbtn.setEnabled(bool(s.plan and len(s.plan["days"][s.day]) > 2))
        self.guide.setToolTip(
            "本局已排除\n" + "\n".join(n + " · " + why for n, why in s.done.values())
        )

    def syncplan(self):
        r = self.run
        r.key = self.prefs["key"]
        if not self.prefs["route"] or not r.base or r.day3:
            if self.job:
                self.job.cancel.set()
                self.job = None
            r.plan = None
            self.publish(None)
            return
        if not self.prefs["on"]:
            return
        now = time.monotonic()
        try:
            if self.job:
                job = self.job
                if not job.valid(r):
                    job.cancel.set()
                    self.job = None
                elif job.result.done():
                    self.job = None
                    job.apply(r)
                elif now - job.started > 3:
                    raise TimeoutError("route computation stalled")
                else:
                    return
            if r.due(now):
                if not r.pos and not r.done and r.elapsed(now) < 50:
                    # Cached starting itinerary. No route search on the UI thread.
                    r.base = r.plan = r.options[int(r.key)]
                    r.dirty = False
                    r.recalc = now
                else:
                    self.job = RouteJob(r, now)
            self.publish(r.plan)
        except Exception:
            logging.exception("Route calculation disabled")
            self.route_error = True
            self.change("route", False)

    def publish(self, plan):
        if self.guide.plan is plan:
            return
        self.guide.plan = self.preview.plan = self.layer.plan = plan
        self.guide.update()
        self.preview.update()
        self.layer.update()

    def register(self):
        self.bad = self.hot.register(self.keys)
        self.statusnote()

    def statusnote(self):
        if self.bad:
            msg = "快捷键被占用，点“快捷键”更换：" + "、".join(self.bad)
        elif self.route_error:
            msg = "路线计算异常，已关闭推荐。地图继续更新。"
        elif self.prefs["demand"]:
            msg = "Xbox View 或 " + self.keys["again"] + " 唤醒识图，关图后保留最近定位。"
        else:
            msg = "开图时更新，关图保留最近定位。双人定位不动时，请指定我的颜色。"
        self.note.setText(msg)

    def editkeys(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("键盘快捷键")
        grid = QGridLayout(dlg)
        fields = {}
        for i, name in enumerate(ACTIONS):
            c = QComboBox()
            c.addItems(CHOICES)
            c.setCurrentText(self.keys[name])
            fields[name] = c
            grid.addWidget(label(ACTIONS[name], "section"), i, 0)
            grid.addWidget(c, i, 1)

        def save():
            keymap = {n: c.currentText() for n, c in fields.items()}
            if len(set(keymap.values())) != len(keymap):
                QMessageBox.warning(dlg, "快捷键重复", "请为每一项选择不同的快捷键。")
                return
            self.keys = keymap
            self.register()
            self.refresh()
            self.save()
            dlg.accept()

        grid.addWidget(
            btn("恢复默认", lambda: [c.setCurrentText(KEYS[n]) for n, c in fields.items()]),
            len(ACTIONS) + 1,
            0,
        )
        grid.addWidget(btn("保存", save), len(ACTIONS) + 1, 1)
        dlg.exec()

    def save(self):
        if self.testing:
            return
        tmp = PATH.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({**self.prefs, "keys": self.keys}, ensure_ascii=False, indent=2), "utf8"
        )
        tmp.replace(PATH)

    def change(self, k, v):
        self.prefs[k] = v
        self.refresh()
        self.save()

    def action(self, name):
        if name in ("skip", "undo", "key", "details") and not self.prefs["route"]:
            return
        if name == "route":
            self.route_error = False
            self.change("route", not self.prefs["route"])
            if not self.testing:
                logging.warning("Route enabled=%s", self.prefs["route"])
            self.tick()
        elif name in ("skip", "undo"):
            if self.prefs["on"]:
                self.run.skip() if name == "skip" else self.run.undo()
                self.syncplan()
                self.tick()
        elif name == "day":
            self.prefs["day"] = 1 - self.prefs["day"]
            self.run.setday(self.prefs["day"], time.monotonic())
            self.refresh()
            self.save()
        elif name == "details":
            self.change("details", not self.prefs["details"])
        elif name == "again":
            self.run.resetpos()
            self.map_at = None
            self.live = None
            self.index = 0
            self.layer.hide()
            self.scan.recheck.set()
            self.state.setText("已重置 · 等待全图")
        elif name == "next":
            if self.live and self.live[3]:
                self.index = (self.index + 1) % len(self.live[3])
                self.updateLive(self.live)
        else:
            self.change(name, not self.prefs[name])

    def refresh(self):
        on = self.prefs["on"]
        route = self.prefs["route"]
        self.route_toggle.setText(
            ("路线推荐：开" if route else "路线推荐：关") + "  " + self.keys["route"]
        )
        self.route_toggle.setChecked(route)
        self.timer_toggle.setText("缩圈倒计时  " + self.keys["timer"])
        self.timer_toggle.setChecked(self.prefs["timer"])
        self.wallet_button.setText(
            "升级差额  " + self.keys["wallet"] + ("  ·  仅自动模式" if self.prefs["demand"] else "")
        )
        self.wallet_button.setChecked(self.prefs["wallet"])
        if on and self.prefs["wallet"] and not self.prefs["demand"] and not self.testing:
            self.scan.wallet.set()
        else:
            self.scan.wallet.clear()
            self.wallet_hud.hide()
        self.first_toggle.setChecked(self.prefs["first"])
        self.update_tide(time.monotonic())
        self.routebox.setVisible(route)
        self.recover.setText("重新识别  " + self.keys["again"])
        self.statusnote()
        if route:
            self.scan.routing.set()
        else:
            self.scan.routing.clear()
            self.run.pending = None
            self.run.fight = False
            self.prefs["details"] = False
        self.skipbtn.setText("跳过  " + self.keys["skip"])
        self.undobtn.setText("撤销  " + self.keys["undo"])
        self.master.setText(("已开启" if on else "全部隐藏") + "   " + self.keys["on"])
        self.master.setChecked(on)
        self.tray.setToolTip("黑夜君临 · 随动地图   " + self.master.text())
        for n, b in self.rbuttons.items():
            if n != "day":
                b.setChecked(self.prefs[n] and (n != "details" or self.prefs["route"]))
            title = {"route": "路线", "day": "切换天数", "key": "含监牢", "details": "游戏清单"}[n]
            b.setText(title + "  " + self.keys[n])
        self.rbuttons["key"].setToolTip("两天合计最多安排一座监牢，需要石剑钥匙。新地图默认关闭。")
        self.rbuttons["details"].setToolTip("在游戏地图左侧显示当天清单")
        self.syncplan()
        for name, b in self.buttons.items():
            b.setChecked(self.prefs[name])
            b.setText(
                ("●  " if self.prefs[name] else "○  ") + LAYERS[name] + "      " + self.keys[name]
            )
        if not on:
            self.scan.paused.set()
            self.receive(None)
            self.timertext.setText("已暂停 · 计时继续")
            self.layer.hide()
            self.state.setText("已暂停")
        else:
            if self.scan.paused.is_set():
                self.state.setText("等待游戏前台")
            self.scan.paused.clear()
        self.preview.update()
        self.layer.update()
        self.next.setEnabled(bool(self.live and len(self.live[3]) > 1))

    def updateLive(self, data):
        if isinstance(self.sender(), Scan) and self.sender() is not self.scan:
            return
        state, region, t, opts, born = data
        if not self.prefs["on"]:
            return
        same_match = bool(born and self.born == born)
        if born and self.born != born:
            self.index = next(
                (i for i, (s, _) in enumerate(opts) if s == self.seed and self.index != 0), 0
            )
            self.born = born
        self.live = data
        self.next.setEnabled(len(opts) > 1)
        if opts:
            self.index %= len(opts)
            seed, pins = opts[self.index]
            if self.seed != seed or self.preview.pins is not pins:
                if self.seed != seed:
                    self.prefs["key"] = False
                    if seed in self.catalog and str(seed) in self.plans:
                        self.run.bind(
                            seed,
                            self.plans[str(seed)],
                            self.catalog[seed],
                            time.monotonic(),
                            same_match,
                        )
                    else:
                        # The timer does not depend on route catalog coverage.
                        if self.run.seed is not None and self.run.seed != seed and not same_match:
                            self.run = Run()
                        self.run.seed = seed
                        self.run.plan = self.run.base = None
                        self.run.setday(self.run.day, time.monotonic(), "估算")
                    self.run.which = self.color.currentText()
                    self.prefs["day"] = self.run.day
                self.seed = seed
                self.source.setText(f"  本局  #{seed}")
                self.preview.pins = pins
                self.refresh()
            state += f"   ·   #{seed}   {self.index + 1}/{len(opts)}"
        self.state.setText(state)
        client = foreground()
        if not t or not opts or not client or region != area(client):
            self.layer.hide()
            return
        x, y, w, h = logical(region)
        margin = (
            round(w * 0.375)
            if self.prefs["details"] and self.prefs["route"] and self.layer.plan
            else 0
        )
        rect = (x - margin, y, w + margin, h)
        if self.layer.geometry().getRect() != rect:
            self.layer.setGeometry(*rect)
        changed = self.layer.pins is not pins or self.layer.t != t
        self.layer.pins = pins
        self.layer.t = t
        self.hidden_since = time.monotonic()
        if not self.layer.isVisible():
            self.layer.show()
            # Keep our own Qt labels out of later screen samples on supported Windows versions.
            u.SetWindowDisplayAffinity(int(self.layer.winId()), 0x11)
        if changed:
            self.layer.update()

    def restore(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def hide_to_tray(self):
        if self.tray.isVisible() and QSystemTrayIcon.isSystemTrayAvailable():
            self.hide()
        else:
            self.showMinimized()

    def closeEvent(self, e):
        e.ignore()
        self.hide_to_tray()

    def stop(self):
        self.hot.close()
        self.wallet_hud.hide()
        self.hud.hide()
        self.scan.requestInterruption()
        self.layer.hide()
        self.tray.hide()
        if self.job:
            self.job.cancel.set()
        if not self.scan.wait(2500) or any(not old.wait(200) for old in self.retired):
            logging.warning("Closing Atlas with stalled capture")
            logging.shutdown()
            os._exit(0)
        self.qt.quit()


if __name__ == "__main__":
    test = "--smoke" in sys.argv
    qt = QApplication(sys.argv[:1])
    qt.setQuitOnLastWindowClosed(False)
    name = "NightreignAtlasLocal-v32" + ("-test" if test else "")
    single = QLocalServer()
    if not test:
        socket = QLocalSocket()
        socket.connectToServer(name)
        if socket.waitForConnected(350):
            socket.disconnectFromServer()
            sys.exit(0)
        single.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if not single.listen(name):
            raise RuntimeError(single.errorString())
    qt.setStyle("Fusion")
    qt.setStyleSheet(STYLE)
    qt.setWindowIcon(make_icon())
    panel = Panel(qt, test)
    if not test:
        screen = next((s for s in qt.screens() if s != qt.primaryScreen()), qt.primaryScreen())
        bounds = screen.availableGeometry()
        h = min(bounds.height() - 86, 990)
        panel.resize(min(bounds.width() - 48, h + 255), h)
        panel.move(bounds.center() - panel.rect().center())

    def reopen():
        while single.hasPendingConnections():
            conn = single.nextPendingConnection()
            conn.disconnectFromServer()
            conn.deleteLater()
        panel.restore()

    single.newConnection.connect(reopen)
    if test:

        def smoke():
            print(
                "preview",
                len(panel.preview.pins),
                "conflicts",
                panel.bad,
                "worker",
                panel.scan.isRunning(),
            )
            panel.grab().save(sys.argv[-1])
            panel.stop()

        QTimer.singleShot(1700, smoke)
    else:
        panel.show()
    sys.exit(qt.exec())
