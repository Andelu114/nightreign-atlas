"""Nightreign Atlas, local desktop client. AGPL-3.0-only. See LICENSE and NOTICE.md."""

import os, sys, json, logging, time, traceback
from pathlib import Path
from logging.handlers import RotatingFileHandler

VERSION = "3.9.0"
ROOT = Path(__file__).resolve().parent
os.environ.update(
    OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="2", NROH_DATA_DIR=str(ROOT / "local")
)
logging.basicConfig(
    level=logging.WARNING,
    handlers=[
        RotatingFileHandler(
            ROOT / "atlas.log", maxBytes=256000, backupCount=1, encoding="utf-8"
        )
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
    QSpinBox,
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
from atlas_coop import CoOp
from atlas_duo import clock
from atlas_tide import tide, TideHud, WalletHud, PHASES
from atlas_view import Preview, Layer, make_icon, LAYERS, COLORS
from atlas_win import Keys, Scan, foreground, area, logical, u
from atlas_core import ID, Pin
from atlas_layout import MapHud, Editor, configure, normalize
from atlas_companion import Expedition, Cues, Speaker, key_detour
from atlas_runes import Wallet, WalletPending
from atlas_routes import load_plans
from atlas_duo import Guide, selected
from PyQt6.QtGui import QPixmap, QImage

KEYS = {
    "treasure": "Shift+F7",
    "bugs": "Shift+F8",
    "sync": "Ctrl+F11",
    "voice": "Ctrl+F7",
    "finder": "Ctrl+F8",
    "wallet": "Ctrl+F9",
    "timer": "F5",
    "on": "F6",
    "skip": "F10",
    "undo": "Shift+F10",
    "route": "F7",
    "day": "F8",
    "details": "F9",
    "key": "Shift+F9",
    "night": "Shift+F1",
    "heal": "Ctrl+F5",
    "boss": "Ctrl+F6",
    "site": "Ctrl+F10",
    "again": "Shift+F5",
    "next": "Shift+F6",
}
ROUTE = {
    "route": "推荐路线",
    "day": "切换天数",
    "details": "游戏内清单",
    "key": "允许一座监牢",
}
ACTIONS = {
    "sync": "暂停或恢复助手计时",
    "voice": "中文语音",
    "finder": "副屏找钥匙",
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
PATH = ROOT / "preferences-v38.json"
DEFAULTS = {
    "follow_f4": True,
    "positions": {},
    "panel": [],
    "brief": True,
    "intelbar": True,
    "doubao": True,
    "speak_first": True,
    "speak_near": True,
    "speak_bug": False,
    "voice": True,
    "finder": True,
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
    mod + "F" + str(key)
    for mod in ("", "Ctrl+", "Shift+", "Ctrl+Shift+")
    for key in range(1, 12)
    if key not in (2, 3, 4)
]


def load():
    p = DEFAULTS.copy()
    keys = KEYS.copy()
    try:
        src = next(
            f
            for f in (
                PATH,
                ROOT / "preferences-v37.json",
                ROOT / "preferences-v36.json",
                ROOT / "preferences-v35.json",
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
        # Preserve other custom mappings. No modifier combination owns F2/F3/F4.
        prior = v.get("keys", {})
        mapped = {}
        for name in KEYS:
            combo = prior.get(name)
            if combo in CHOICES and combo not in mapped.values():
                mapped[name] = combo
        for name, default in KEYS.items():
            if name not in mapped:
                mapped[name] = (
                    default
                    if default not in mapped.values()
                    else next(
                        c
                        for c in CHOICES
                        if c not in mapped.values() and c not in KEYS.values()
                    )
                )
        keys.update(mapped)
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
        self.game_handle = None
        self.speaker = Speaker()
        self.cues = Cues()
        self.expedition = Expedition()
        self.confirmed = False
        self.family = None
        self.min_capture = -1
        self.in_hall = False
        self.user_choice = None
        self.run = Run()
        self.catalog = {}
        self.prefs, self.keys = load()
        self.speaker.offline = self.prefs["doubao"]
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
        self.intel = self.rendered_info = None
        self.card = MapHud("brief")
        self.list_hud = MapHud("details")
        self.layer.panels = (self.card, self.list_hud)
        self.apply_positions()
        self.card_text = ()
        self.intel_bar = label("", "state")
        self.intel_bar.setWordWrap(True)
        self.intel_bar.setStyleSheet(
            "padding:5px 10px; color:#bbeee6; background:#192e37; border-radius:5px;"
        )
        self.intel_bar.hide()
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
        self.route_toggle.setToolTip(
            "关闭后停止路线计算和战斗识别，保留地图、定位和所有常规标记。"
        )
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
        self.manager_button = btn("无缝联机管理", lambda: self.coop.show())
        self.manager_button.setStyleSheet(
            "color:#a3ecdc;border-color:#40746e;background:#1b393c"
        )
        self.coop = CoOp(self, ROOT)
        self.budget = QComboBox()
        self.budget.addItems(["持续识别", "仅开图识别"])
        self.budget.setToolTip(
            "持续识别会在圆桌厅堂自动清空上一局并待机。仅开图识别由 Xbox View 键唤醒，停用圆桌、卢恩、战斗与 DAY 自动识别。"
        )
        self.budget.setCurrentIndex(int(self.prefs["demand"]))
        if self.prefs["demand"]:
            self.scan.demand.set()
        self.budget.currentIndexChanged.connect(self.capture_mode)
        root.addLayout(
            row(
                label("随动地图", "title"),
                label(VERSION),
                self.route_toggle,
                self.budget,
                btn("图层与按键", lambda: self.settings.exec()),
                btn("布局", self.edit_layout),
                self.manager_button,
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
        self.zoom_area = (2.35, -235, -805)
        self.city = btn("放大隐城", lambda: self.preview.transform(*self.zoom_area))
        self.skip_sites = set()
        self.altkey = btn("换一处", self.next_key_site)
        self.altkey.setToolTip(
            "如果这里没有钥匙，试试另外一个据点。不会影响路线或击败记录。"
        )
        self.altkey.setFixedWidth(92)
        self.altkey.hide()
        self.city.setToolTip(
            "在副屏查看隐城及周边固定首领。位置仅供参考，按 1× 回全图。"
        )
        self.city.hide()
        self.voice_toggle = btn("语音", lambda: self.action("voice"))
        self.voice_toggle.setCheckable(True)
        self.voice_toggle.setToolTip(
            "按事件播报，无次数上限。仅限游戏前台。可在布局中调整首圈和靠近提醒。"
        )
        self.finder_toggle = btn("找钥匙", lambda: self.action("finder"))
        self.finder_toggle.setCheckable(True)
        self.finder_toggle.setToolTip(
            "只在副屏高亮可能有石剑钥匙的要塞或大教堂，以及沿途的封印监牢。不会自动假定已拿到钥匙。"
        )
        self.key_tip = label("", "state")
        self.key_tip.setWordWrap(True)
        self.key_tip.setStyleSheet(
            "color:#ffdf91;padding:3px 7px;background:#263136;border-radius:4px"
        )
        self.key_tip.hide()
        self.confirm_map = btn("确认此图", self.confirm_choice)
        self.confirm_map.hide()
        self.zoomLabel = label("1.00 ×", "state")
        self.location = label("打开地图并保持玩家图标可见", "state")
        left.addLayout(
            row(
                label("战术地图", "section"),
                self.source,
                self.confirm_map,
                None,
                self.location,
            )
        )
        left.addWidget(self.intel_bar)
        left.addWidget(self.preview, 1)
        left.addLayout(row(self.key_tip, self.altkey))
        self.preview.changed.connect(lambda z: self.zoomLabel.setText(f"{z:.2f} ×"))
        left.addLayout(
            row(
                self.voice_toggle,
                self.finder_toggle,
                self.zoomLabel,
                self.city,
                None,
                *[
                    btn(f"{z}×", lambda _, z=z: self.preview.zoom(z))
                    for z in (1, 2, 3, 5)
                ],
            )
        )
        self.timertext = label("等待 DAY 横幅或首次定位", "state")
        self.tide_label = label("等待 DAY 横幅或首次识图", "state")
        self.timer_toggle = btn("", lambda: self.action("timer"))
        self.timer_toggle.setCheckable(True)
        self.timer_toggle.setToolTip("开关游戏右上角的缩圈倒计时。关图后继续计时。")
        self.pause_button = btn("暂停计时", lambda: self.toggle_clock("手动"))
        self.pause_button.setCheckable(True)
        self.first_toggle = btn("首圈内点", lambda: self.action("first"))
        self.first_toggle.setCheckable(True)
        self.first_toggle.setToolTip(
            "第一天标出首圈内的第一夜首领位置。首圈边界以游戏白圈为准。"
        )
        left.addLayout(
            row(
                self.timer_toggle,
                self.tide_label,
                None,
                self.pause_button,
                self.first_toggle,
                btn("校时", self.align_dialog),
            )
        )
        self.wallet_status = label("等待游戏前台", "state")
        self.wallet_status.setToolTip(
            "持续识别只读取左上角等级和右上角卢恩。看不到差额时请保持两个数字可见。"
        )
        self.manual = btn("升级计算器", self.calculate)
        self.manual.setToolTip(
            "自动识别不清晰时，可以输入等级和余额核算升级差额。不会修改识别结果。"
        )
        self.last_balance = None
        left.addLayout(
            row(label("卢恩", "section"), self.wallet_status, None, self.manual)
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
        box.setSpacing(5)
        box.addLayout(
            row(label("地图图层", "section"), None, btn("快捷键", self.editkeys))
        )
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
            "持续识别模式下，在原生卢恩栏下显示升下一级所差的卢恩。隐藏 HUD 时也会隐藏提示。"
        )
        box.addWidget(self.wallet_button)
        box.addSpacing(3)
        self.mode = QComboBox()
        self.mode.addItems(
            ["自动 · 放大后增加据点", "精简 · 只看重点", "详细 · 显示全部类别"]
        )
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
        caution = label("新远征自动重置，必要时点「新一局」。", "state")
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
        self.menu.addAction("无缝联机管理", self.coop.show)
        self.menu.addAction("重新识别", lambda: self.action("again"))
        self.menu.addSeparator()
        self.menu.addAction("退出", self.stop)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(
            lambda r: self.restore()
            if r == QSystemTrayIcon.ActivationReason.Trigger
            else None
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
        self.f4watch = QTimer(self)
        self.f4watch.setTimerType(Qt.TimerType.PreciseTimer)
        self.f4watch.timeout.connect(self.follow_pause)
        if not testing:
            self.coop.render()
        self.start_scan()

    def apply_positions(self):
        layout = self.prefs["positions"] = normalize(self.prefs["positions"])
        for key, widget in (
            ("timer", self.hud),
            ("wallet", self.wallet_hud),
            ("brief", self.card),
            ("details", self.list_hud),
        ):
            configure(widget, key, layout)

    def edit_layout(self):
        dlg = Editor(self, self.prefs)
        if dlg.exec():
            self.prefs.update({k: b.isChecked() for k, b in dlg.flags.items()})
            self.prefs["positions"] = dlg.layout_data
            self.speaker.offline = self.prefs["doubao"]
            self.apply_positions()
            self.refresh()
            self.save()
        dlg.deleteLater()

    def update_intel(self):
        info = self.intel if self.confirmed and self.prefs["on"] else None
        if info is not self.rendered_info:
            self.rendered_info = info
            resources = (
                ()
                if not info
                else tuple(
                    Pin(pt, k, text, 0)
                    for k, text, points in (
                        ("treasure", "宝藏 · 布局参考", info.treasure),
                        ("bugs", "护符虫 · 候选点，随机刷新", info.bugs),
                    )
                    for pt in points
                )
            )
            self.layer.resources = self.preview.resources = resources
            self.preview.update()
            self.layer.update()
        self.intel_bar.setVisible(bool(info and self.prefs["intelbar"]))
        if not info:
            self.card.hide()
            return
        lines = info.lines()
        from html import escape

        self.intel_bar.setText(
            "<b style='color:#ffdb94'>"
            + escape(lines[0])
            + "</b>　　"
            + "　　".join(escape(t) for t in lines[1:])
            + "<br>"
            + escape(info.forecast())
            + (
                f"　　<span style='color:#ffca5e'>◆ 宝藏 {len(info.treasure)}</span>"
                if self.prefs["treasure"]
                else ""
            )
            + (
                f"　　<span style='color:#bbf86a'>◉ 护符虫候选 {len(info.bugs)}</span>"
                if self.prefs["bugs"]
                else ""
            )
        )
        self.intel_bar.setToolTip(
            "常规战推荐伤害类型，部分是相对低抗性。特殊事件和护符虫不保证出现。"
        )
        self.card_text = (
            *lines,
            info.forecast()
            + (f"    /    宝藏 {len(info.treasure)}" if self.prefs["treasure"] else ""),
        )

    def place_extras(self, client):
        brief = self.prefs["brief"] and self.confirmed and self.intel
        plan = (
            self.layer.plan if self.prefs["details"] and self.prefs["route"] else None
        )
        for widget, state in (
            (self.card, self.card_text if brief else None),
            (self.list_hud, (plan, self.prefs["day"]) if plan else None),
        ):
            was = widget.isVisible()
            widget.display(state, client, logical)
            if not was and widget.isVisible():
                u.SetWindowDisplayAffinity(int(widget.winId()), 0x11)

    def remember(self):
        if self.testing or not self.isVisible() or self.isMinimized():
            return
        g = self.normalGeometry() if self.isMaximized() else self.geometry()
        if g.isValid():
            self.prefs["panel"] = [
                self.screen().name(),
                *g.getRect(),
                self.isMaximized(),
            ]
            self.save()

    def place_panel(self, qt):
        screens = qt.screens()
        screen = next(
            (s for s in screens if s != qt.primaryScreen()), qt.primaryScreen()
        )
        b = screen.availableGeometry()
        h = min(b.height() - 86, 990)
        self.resize(min(b.width() - 48, h + 255), h)
        self.move(b.center() - self.rect().center())
        saved = self.prefs["panel"]
        if len(saved) == 6:
            name, x, y, w, h, maximized = saved
            sc = next((s for s in screens if s.name() == name), None)
            if sc and all(type(n) == int for n in (x, y, w, h)):
                b = sc.availableGeometry()
                w = min(b.width() - 12, max(720, w))
                h = min(b.height() - 48, max(540, h))
                self.setGeometry(
                    min(max(x, b.x() + 5), b.right() - w - 4),
                    min(max(y, b.y() + 32), b.bottom() - h - 5),
                    w,
                    h,
                )
                if maximized:
                    self.setWindowState(Qt.WindowState.WindowMaximized)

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
        scan.monitor_hall = not self.testing
        scan.presence.connect(self.on_presence)
        scan.balance.connect(self.show_wallet)
        scan.matched.connect(self.cachemap)
        scan.scenes.connect(self.setcatalog)
        scan.stream.connect(self.receive)
        scan.data.connect(self.updateLive)
        scan.start()
        if not self.testing:
            logging.warning(
                f"Atlas {VERSION} scan started, route=%s, demand=%s",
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
            "Restarting scanner after %.1fs, running=%s",
            now - scan.heartbeat,
            scan.isRunning(),
        )
        scan.requestInterruption()
        for signal in (
            scan.matched,
            scan.scenes,
            scan.stream,
            scan.data,
            scan.balance,
            scan.presence,
        ):
            signal.disconnect()
        self.retired.append(scan)
        self.on_presence((now, False))
        self.scan = Scan()
        self.live = None
        self.state.setText("正在恢复识别")
        self.start_scan()
        self.scan.wake.set()

    def calculate(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("升级计算器 · 普通远征")
        layout = QGridLayout(dlg)
        level = QSpinBox()
        level.setRange(1, 15)
        amount = QSpinBox()
        amount.setRange(0, 99999999)
        if self.last_balance:
            level.setValue(self.last_balance.level)
            amount.setValue(self.last_balance.runes)
        for i, (name, spin) in enumerate([("当前等级", level), ("持有卢恩", amount)]):
            spin.setMinimumWidth(175)
            spin.setStyleSheet(
                "QSpinBox{background:#213541;padding:7px;border-radius:4px;}"
            )
            layout.addWidget(label(name), i, 0)
            layout.addWidget(spin, i, 1)
        result = label("", "state")

        def update_result():
            result.setText(Wallet(level.value(), amount.value()).text)

        for spin in (level, amount):
            spin.valueChanged.connect(update_result)
        update_result()
        layout.addWidget(result, 2, 0, 1, 2)
        layout.addWidget(btn("关闭", dlg.accept), 3, 0, 1, 2)
        dlg.exec()

    def on_presence(self, data):
        if isinstance(self.sender(), Scan) and self.sender() is not self.scan:
            return
        at, inside = data
        if inside == self.in_hall:
            return
        self.in_hall = self.preview.in_hall = inside
        if inside:
            self.min_capture = max(at, self.min_capture)
            self.clear()
            self.card.hide()
            self.list_hud.hide()
            self.hud.hide()
            self.routehead.setText("待机")
            self.eventtext.setText("等待下一次远征")
            self.eventtext.setToolTip("")
            self.guide.setToolTip("")
            self.undobtn.setEnabled(False)
            self.skipbtn.setEnabled(False)
        else:
            self.source.setText("等待全图")
            self.state.setText("等待远征" if self.prefs["on"] else "已暂停")
            self.refresh()
        self.preview.update()
        self.tick()
        if not self.testing:
            logging.warning(
                "Roundtable %s", "entered, expedition cleared" if inside else "left"
            )

    def wallet_idle(self):
        if not self.prefs["on"]:
            return "已暂停"
        if self.in_hall:
            return "圆桌待机"
        if not self.prefs["wallet"]:
            return "提示已关闭  ·  " + self.keys["wallet"]
        if self.prefs["demand"]:
            return "切换至持续识别后可用"
        return "等待游戏前台" if not foreground() else "等待等级与卢恩"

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
            self.wallet_status.setText(self.wallet_idle())
            self.expedition.observe(None, 0)
            return
        client, at, value, *extra = observation
        if self.sender() is self.scan and at < self.min_capture:
            return
        if time.monotonic() - at > 1.1 or client != foreground():
            self.wallet_hud.hide()
            self.wallet_status.setText(self.wallet_idle())
            return
        if not value:
            # A new balance needs a matching second sample. Keep the line in place,
            # but never pass a rolling value on to the level-reset detector.
            if (
                extra
                and extra[0] == "核对数字中"
                and self.wallet_hud.isVisible()
                and self.wallet_hud.client == client
                and 0 <= at - self.wallet_time <= 1.55
            ):
                self.wallet_hud.display(WalletPending(), client, logical)
            else:
                self.wallet_hud.hide()
            self.expedition.observe(None, at)
            self.wallet_status.setText(extra[0] if extra else "等待等级与卢恩")
            return
        self.wallet_time = at
        if self.expedition.observe(value, at, self.run.day3 or self.run.day == 1):
            self.begin()
            self.state.setText("新远征 · 等待全图")
            logging.warning("New expedition: confirmed level reset")
            return
        self.last_balance = value
        self.wallet_status.setText(
            f"Lv.{value.level}   ·   {value.runes:,}   /   {value.text}"
        )
        self.wallet_hud.display(value, client, logical)

    def check(self):
        if self.wallet_time > 0 and (
            time.monotonic() - self.wallet_time > 1.65
            or self.wallet_hud.isVisible()
            and foreground() != self.wallet_hud.client
        ):
            self.wallet_time = -100
            self.wallet_hud.hide()
            self.wallet_status.setText(self.wallet_idle())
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
        if self.sender() is self.scan and born < self.min_capture:
            return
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
            logging.warning(
                "Scanner ready, routes=%d, hotkey conflicts=%s", len(catalog), self.bad
            )

    def capture_mode(self, index):
        if index:
            self.scan.demand.set()
            self.run.pending = None
            self.run.fight = False
        else:
            self.scan.demand.clear()
        self.change("demand", bool(index))
        self.statusnote()

    def follow_pause(self):
        # F4 stays entirely with the game. Ignore autorepeat and modifier chords.
        if self.coop.mode != "无缝联机" or not self.prefs["follow_f4"]:
            return
        down = bool(u.GetAsyncKeyState(0x73) & 0x8000)
        eligible = (
            down
            and not self.coop.edge.down
            and not self.in_hall
            and bool(foreground())
            and not any(
                u.GetAsyncKeyState(k) & 0x8000 for k in (0x10, 0x11, 0x12, 0x5B, 0x5C)
            )
        )
        if self.coop.edge.sample(down, eligible):
            self.toggle_clock("本机 F4")

    def toggle_clock(self, source):
        now = time.monotonic()
        if self.in_hall or not self.run.toggle_pause(now):
            self.update_tide(now)
            return
        if self.run.pause_at is not None:
            self.speaker.stop()
            self.cues.queue.clear()
            if self.job:
                self.job.cancel.set()
                self.job = None
        if not self.testing:
            logging.warning(
                "Atlas clock paused=%s via %s", self.run.pause_at is not None, source
            )
        self.update_tide(now)
        self.tick()

    def align_dialog(self):
        if self.in_hall:
            return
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
        if self.in_hall:
            return
        now = time.monotonic()
        self.run.setday(self.run.day, now, "手动")
        self.run.calibrate(elapsed - self.run.elapsed(now), now)
        self.syncplan()
        self.update_tide(now)

    def update_tide(self, now):
        normal = self.prefs["on"] and not self.in_hall
        r = self.run
        state = tide(r, now) if normal else None
        paused = r.pause_at is not None
        self.pause_button.setEnabled(paused or bool(state))
        self.pause_button.setChecked(paused)
        self.pause_button.setText("恢复计时" if paused else "暂停计时")
        self.pause_button.setToolTip(
            "只调整助手计时，快捷键 "
            + self.keys["sync"]
            + "。本机房主按 F4 时可自动跟随。"
        )
        if self.in_hall and self.prefs["on"]:
            msg = "圆桌待机"
        elif not normal:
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
        if paused and normal:
            msg = "已暂停  ·  " + msg
        if self.tide_label.text() != msg:
            self.tide_label.setText(msg)
        first = bool(
            self.prefs["first"] and state and state.day == 1 and state.phase < 2
        )
        if first != self.layer.first:
            self.layer.first = self.preview.first = first
            self.layer.update()
            self.preview.update()
        show = state and self.prefs["timer"] and not self.testing
        self.hud.display(state, foreground() if show else None, logical)

    def correct(self, delta):
        if self.in_hall or not self.run.starts:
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
        self.speaker.stop()
        self.cues = Cues()
        self.expedition = Expedition()
        self.confirmed = False
        self.user_choice = None
        self.family = None
        self.intel = None
        self.confirm_map.hide()
        self.skip_sites.clear()
        self.preview.detour = None
        self.layer.pins = ()
        self.layer.t = ID
        if self.job:
            self.job.cancel.set()
            self.job = None
        self.wallet_hud.hide()
        self.last_balance = None
        self.wallet_time = -100
        self.wallet_status.setText(self.wallet_idle())
        self.run = Run()
        self.index = 0
        self.run.which = self.color.currentText()
        self.seed = None
        self.born = None
        self.live = None
        self.prefs.update(day=0, key=False)
        self.map_at = None
        self.ambiguous = False
        self.preview.base = QPixmap()
        self.preview.pins = ()
        self.city.hide()
        self.preview.transform(1, 0, 0)
        self.preview.player = None
        self.layer.hide()
        self.source.setText("等待全图")
        self.location.setText("等待定位")
        self.refresh()

    def begin(self):
        self.min_capture = time.monotonic()
        if self.in_hall:
            self.on_presence((self.min_capture, False))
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
        if (
            self.sender() is self.scan and now < self.min_capture
        ) or time.monotonic() - now > 1.5:
            return
        if day == 1:
            self.min_capture = now
            self.clear()
            if not self.testing:
                logging.warning("New expedition: day one banner")
        if day in (1, 2):
            self.skip_sites.clear()
            self.run.setday(day - 1, now, "横幅")
            self.prefs["day"] = day - 1
            self.syncplan()
        if day == 3:
            self.run.resume(now)
            self.run.day3 = True
            self.syncplan()
        if current is not None and self.seed is not None:
            self.preview.base = QPixmap.fromImage(
                QImage(
                    current.data,
                    750,
                    750,
                    current.strides[0],
                    QImage.Format.Format_RGB888,
                )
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
            self.ambiguous = (
                len(spots) > 1 and self.run.which == "自动" and not self.run.lock
            )
        if self.prefs["route"] and self.run.base:
            self.run.combat(event, now)
        self.tick()

    def confirm_choice(self):
        if self.seed is not None:
            self.user_choice = self.seed
            self.confirmed = True
            self.confirm_map.hide()
            self.source.setText(f"本局  #{self.seed} · 已确认")
            self.update_intel()
            self.update_finder()

    def next_key_site(self):
        if self.preview.detour:
            self.skip_sites.add(self.preview.detour.source)
        else:
            self.skip_sites.clear()
        self.update_finder()

    def update_finder(self):
        enabled = (
            self.prefs["finder"]
            and self.prefs["on"]
            and not self.run.day3
            and not self.in_hall
        )
        choice = None
        if enabled:
            r = self.run
            if not self.confirmed:
                text = "找钥匙  ·  等待确认地图"
            else:
                pos = r.pos
                source = "最近定位"
                if not pos and r.base:
                    pos = r.base["days"][r.day][0]["xy"]
                    source = "落点估算" if not r.day else "第一夜位置估算"
                choice = key_detour(
                    self.preview.pins, pos, r.day, set(r.done) | self.skip_sites
                )
                if not choice and self.skip_sites:
                    self.skip_sites.clear()
                    choice = key_detour(self.preview.pins, pos, r.day, r.done)
                if choice:
                    tag = "绕路较多" if choice.extra > 130 else "可顺路"
                    text = f"{source}  ·  ① {choice.place} · 可能有石剑钥匙   →   ② {choice.enemy}监牢  ·  {tag}"
                else:
                    text = "等待定位" if not pos else "没有可用的钥匙和监牢组合"
            if self.key_tip.text() != text:
                self.key_tip.setText(text)
        self.key_tip.setVisible(enabled)
        self.altkey.setVisible(enabled and choice is not None)
        if choice != self.preview.detour:
            self.preview.detour = choice
            self.preview.update()

    def update_voice(self, now):
        if self.run.pause_at is not None:
            return
        ready = self.prefs["voice"] and self.prefs["on"] and not self.testing
        active = ready and bool(foreground())
        if not active:
            self.speaker.stop()
        line = self.cues.poll(
            self.run,
            self.preview.pins,
            now,
            self.confirmed,
            active,
            self.intel,
            self.prefs,
            self.speaker.busy(),
        )
        if line:
            if not self.speaker.say(line):
                self.voice_toggle.setText("语音不可用")
                self.voice_toggle.setToolTip("请检查 Windows 中文语音包和播放设备。")
            else:
                self.voice_toggle.setToolTip(self.speaker.last_voice + "  ·  " + line)

    def tick(self):
        now = time.monotonic()
        s = self.run
        self.watch_scan(now)
        if not self.testing:
            if foreground():
                self.game_handle = u.GetForegroundWindow()
            elif self.game_handle and not u.IsWindow(self.game_handle):
                self.game_handle = None
                self.begin()
                logging.warning("Game window closed, reset expedition")
        s = self.run
        if self.in_hall and self.prefs["on"]:
            self.state.setText("圆桌厅堂 · 待机")
            self.map_info.setText("低频检测中")
            self.source.setText("")
            self.timertext.setText("等待出发")
            self.location.setText("已清空上一局")
            return
        self.update_finder()
        self.update_voice(now)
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
        if s.pause_at is not None:
            self.timertext.setText(
                f"DAY {s.day + 1}   /   已暂停   ·   距夜幕 {clock(max(0, 840 - s.elapsed(now)))}"
            )
        elif s.day3:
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
                (
                    f"{s.lock}色 · 正在定位"
                    if fresh
                    else f"{s.lock}色 · {int(age)} 秒前定位"
                )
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
        if not self.prefs["on"] or r.pause_at is not None:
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
            msg = (
                "Xbox View 或 " + self.keys["again"] + " 唤醒识图，关图后保留最近定位。"
            )
        else:
            msg = (
                "已暂停识图、计时和语音提醒。"
                if self.in_hall
                else "开图时更新，关图保留最近定位。双人定位不动时，请指定我的颜色。"
            )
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
            r, col = i % 10, (i // 10) * 2
            grid.addWidget(label(ACTIONS[name], "section"), r, col)
            grid.addWidget(c, r, col + 1)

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
            btn(
                "恢复默认",
                lambda: [c.setCurrentText(KEYS[n]) for n, c in fields.items()],
            ),
            11,
            0,
        )
        grid.addWidget(label("F2 / F3 留给 Discord，F4 留给游戏。"), 10, 0, 1, 4)
        grid.addWidget(btn("保存", save), 11, 3)
        dlg.exec()

    def save(self):
        if self.testing:
            return
        tmp = PATH.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({**self.prefs, "keys": self.keys}, ensure_ascii=False, indent=2),
            "utf8",
        )
        tmp.replace(PATH)

    def change(self, k, v):
        self.prefs[k] = v
        if k == "follow_f4":
            self.coop.render()
        self.refresh()
        self.save()

    def action(self, name):
        if name == "sync":
            self.toggle_clock("手动快捷键")
            return
        if self.in_hall and name in ("day", "skip", "undo", "again", "next"):
            return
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
            self.confirmed = False
            self.update_intel()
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
        self.update_intel()
        on = self.prefs["on"]
        route = self.prefs["route"]
        self.route_toggle.setText(
            ("路线推荐：开" if route else "路线推荐：关") + "  " + self.keys["route"]
        )
        self.route_toggle.setChecked(route)
        for setting, control, title in (
            (
                "voice",
                self.voice_toggle,
                "离线语音"
                if self.speaker.offline and self.speaker.pack
                else "系统语音",
            ),
            ("finder", self.finder_toggle, "找钥匙"),
        ):
            control.setText(title + "  " + self.keys[setting])
            control.setChecked(self.prefs[setting])
        if not on or not self.prefs["voice"]:
            self.speaker.stop()
        self.update_finder()
        self.timer_toggle.setText("缩圈倒计时  " + self.keys["timer"])
        self.timer_toggle.setChecked(self.prefs["timer"])
        self.wallet_button.setText(
            "升级差额  "
            + self.keys["wallet"]
            + ("  ·  仅持续模式" if self.prefs["demand"] else "")
        )
        self.wallet_button.setChecked(self.prefs["wallet"])
        if (
            not on
            or not self.prefs["wallet"]
            or self.prefs["demand"]
            or self.wallet_time < 0
        ):
            self.wallet_time = -100
            self.wallet_status.setText(self.wallet_idle())
        if (
            on
            and self.prefs["wallet"]
            and not self.prefs["demand"]
            and not self.testing
        ):
            self.scan.wallet.set()
        else:
            self.scan.wallet.clear()
            self.wallet_hud.hide()
        self.first_toggle.setChecked(self.prefs["first"])
        self.update_tide(time.monotonic())
        self.routebox.setVisible(route and not self.in_hall)
        self.recover.setText("重新识别  " + self.keys["again"])
        self.statusnote()
        if route:
            self.scan.routing.set()
        else:
            self.scan.routing.clear()
            self.run.pending = None
            self.run.fight = False
            self.list_hud.hide()
        self.skipbtn.setText("跳过  " + self.keys["skip"])
        self.undobtn.setText("撤销  " + self.keys["undo"])
        self.master.setText(("已开启" if on else "全部隐藏") + "   " + self.keys["on"])
        self.master.setChecked(on)
        self.tray.setToolTip("黑夜君临 · 随动地图   " + self.master.text())
        for n, b in self.rbuttons.items():
            if n != "day":
                b.setChecked(self.prefs[n] and (n != "details" or self.prefs["route"]))
            title = {
                "route": "路线",
                "day": "切换天数",
                "key": "含监牢",
                "details": "游戏清单",
            }[n]
            b.setText(title + "  " + self.keys[n])
        self.rbuttons["key"].setToolTip(
            "两天合计最多安排一座监牢，需要石剑钥匙。新地图默认关闭。"
        )
        self.rbuttons["details"].setToolTip("在游戏地图左侧显示当天清单")
        self.syncplan()
        for name, b in self.buttons.items():
            b.setChecked(self.prefs[name])
            b.setText(
                ("●  " if self.prefs[name] else "○  ")
                + LAYERS[name]
                + "      "
                + self.keys[name]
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
        if self.in_hall or not self.prefs["on"]:
            return
        if self.sender() is self.scan and born and born < self.min_capture:
            return
        family = getattr(opts, "family", None)
        strong = getattr(opts, "confident", False)
        same_match = bool(born and self.born == born)
        if (
            opts
            and born
            and not same_match
            and self.seed is not None
            and family is not None
        ):
            # A fresh lock does not by itself imply a new expedition.
            different = bool(
                strong and self.family is not None and self.family != family
            )
            previous_finished = self.run.day3 and strong and self.seed != opts[0][0]
            if different or previous_finished:
                fresh = self.preview.base
                self.clear()
                self.preview.base = fresh
                self.map_at = time.monotonic()
                if not self.testing:
                    logging.warning(
                        "New expedition: changed confirmed map family or finished run"
                    )
            else:
                same_match = True
        if strong and family is not None:
            self.family = family
        if born and self.born != born:
            self.index = next(
                (i for i, (s, _) in enumerate(opts) if s == self.user_choice), 0
            )
            self.born = born
        self.live = data
        self.next.setEnabled(len(opts) > 1)
        if opts:
            self.index %= len(opts)
            seed, pins = opts[self.index]
            self.confirmed = (self.index == 0 and strong) or self.user_choice == seed
            self.confirm_map.setVisible(not self.confirmed)
            latest = getattr(opts, "intel", {}).get(seed)
            if self.intel is not latest or self.rendered_info is not (
                latest if self.confirmed else None
            ):
                self.intel = latest
                self.update_intel()
            if self.seed != seed or self.preview.pins is not pins:
                if self.seed != seed:
                    self.skip_sites.clear()
                    if not same_match:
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
                        if (
                            self.run.seed is not None
                            and self.run.seed != seed
                            and not same_match
                        ):
                            self.run = Run()
                        self.run.seed = seed
                        self.run.plan = self.run.base = None
                        self.run.setday(self.run.day, time.monotonic(), "估算")
                    self.run.which = self.color.currentText()
                    self.prefs["day"] = self.run.day
                self.seed = seed
                self.source.setText(
                    f"  本局  #{seed}" + ("" if self.confirmed else " · 待核对")
                )
                if (
                    self.seed is not None
                    and self.preview.pins
                    and any(p.landmark for p in self.preview.pins)
                    != any(p.landmark for p in pins)
                ):
                    self.preview.transform(1, 0, 0)
                self.preview.pins = pins
                region_name = next(
                    (
                        "隐城" if p.landmark else p.feature
                        for p in pins
                        if p.landmark or p.feature in ("雪山", "火山", "腐败森林")
                    ),
                    None,
                )
                self.city.setVisible(bool(region_name))
                if region_name:
                    self.zoom_area, tip = {
                        "隐城": (
                            (2.35, -235, -805),
                            "进城可选两翼黑刀路线，城内深处是艾丝缇。龙人士兵位于水道。",
                        ),
                        "雪山": (
                            (2.35, -205, -106),
                            "多个冰龙标记表示同一条冰龙的出没范围。",
                        ),
                        "火山": (
                            (2.25, -470, -155),
                            "沿火山口往下，火焰主教和熔岩土龙位于不同高度。",
                        ),
                        "腐败森林": (
                            (2.35, -820, -740),
                            "放大查看东南区域的首领和腐败营地。",
                        ),
                    }[region_name]
                    self.city.setText("放大" + region_name)
                    self.city.setToolTip(tip + " 位置仅供参考，点 1× 看全图。")
                self.refresh()
            state += f"   ·   #{seed}   {self.index + 1}/{len(opts)}"
        self.state.setText(state)
        client = foreground()
        if not t or not opts or not client or region != area(client):
            self.layer.hide()
            return
        x, y, w, h = logical(region)
        rect = (x, y, w, h)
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
        self.place_extras(client)
        if changed:
            self.layer.update()

    def restore(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def hide_to_tray(self):
        self.remember()
        if self.tray.isVisible() and QSystemTrayIcon.isSystemTrayAvailable():
            self.hide()
        else:
            self.showMinimized()

    def closeEvent(self, e):
        e.ignore()
        self.hide_to_tray()

    def stop(self):
        self.f4watch.stop()
        self.coop.poll.stop()
        if self.coop.job:
            self.coop.job.finished.disconnect()
            self.coop.job.wait()
        self.remember()
        self.speaker.stop()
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
        # Explicit Exit must not be vetoed by the title-bar close-to-tray handler.
        self.qt.exit(0)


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
        panel.place_panel(qt)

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
