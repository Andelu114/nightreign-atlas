"""Editable input-transparent game widgets in a 16:9 safe area."""

from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import QPainter, QColor, QFont, QPen
from PyQt6.QtWidgets import (
    QWidget,
    QDialog,
    QLabel,
    QPushButton,
    QHBoxLayout,
    QVBoxLayout,
    QComboBox,
    QSlider,
    QCheckBox,
)
from atlas_tide import TideHud, draw_clock, draw_wallet, Tide
from atlas_runes import Wallet
from atlas_duo import details

# logical reference, top left and width/height
BOXES = {
    "timer": ("缩圈计时", 1368, 35, 252, 68),
    "wallet": ("卢恩差额", 1663, 90, 210, 24),
    "brief": ("开图情报", 36, 215, 440, 134),
    "details": ("路线清单", 755, 214, 268, 600),
}


def normalize(obj):
    out = {}
    for k, (_, x, y, w, h) in BOXES.items():
        try:
            a, b, s, o = obj[k]
            s = min(160, max(70, int(s)))
            o = min(100, max(25, int(o)))
            a = max(0, min(int(a), 1920 - round(w * s / 100)))
            b = max(0, min(int(b), 1080 - round(h * s / 100)))
            out[k] = [a, b, s, o]
        except (ValueError, TypeError, KeyError, IndexError, OverflowError):
            out[k] = [x, y, 100, 100]
    return out


def rect(k, layout):
    x, y, s, _ = layout[k]
    w, h = BOXES[k][-2:]
    return QRectF(x, y, w * s / 100, h * s / 100)


def geometry(k, layout, client, logical):
    a, b, w, h = client
    z = min(w / 1920, h / 1080)
    r = rect(k, layout)
    x, y, wide, _ = logical(
        (
            round(a + w / 2 + (r.x() - 960) * z),
            round(b + h / 2 + (r.y() - 540) * z),
            round(r.width() * z),
        )
    )
    return x, y, wide, round(wide * r.height() / r.width())


def paint_panel(p, w, h, rows):
    p.save()
    p.scale(w / 440, h / 134)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor("#476265"), 1.4))
    p.setBrush(QColor(8, 20, 29, 232))
    p.drawRoundedRect(QRectF(1, 1, 438, 132), 10, 10)
    for j, (line, col) in enumerate(zip(rows, ("#ffda94", "#cef8f0", "#cef8f0", "#b5c7de"))):
        f = QFont("Microsoft YaHei UI")
        for sz in range(18, 10, -1):
            f.setPixelSize(sz)
            f.setBold(j == 0)
            p.setFont(f)
            if p.fontMetrics().horizontalAdvance(line) <= 410:
                break
        p.setPen(QColor(col))
        p.drawText(QRectF(15, 7 + j * 30, 410, 30), Qt.AlignmentFlag.AlignVCenter, line)
    p.restore()


class MapHud(TideHud):
    def __init__(self, key):
        super().__init__()
        self.key = key

    def paintEvent(self, e):
        if not self.state:
            return
        p = QPainter(self)
        if self.key == "brief":
            paint_panel(p, self.width(), self.height(), self.state)
        else:
            plan, day = self.state
            p.scale(self.width() / 286, self.width() / 286)
            details(p, 286, self.height() * 286 / self.width(), plan, {"day": day}, True)
        p.end()


def configure(widget, k, layout):
    widget.client = None
    if layout[k][:3] == normalize({})[k][:3] and k in ("timer", "wallet"):
        widget.geometry_for = type(widget).geometry_for
    else:
        widget.geometry_for = lambda c, l: geometry(k, layout, c, l)
    widget.setWindowOpacity(layout[k][3] / 100)


class Stage(QWidget):
    def __init__(self, editor):
        super().__init__()
        self.owner = editor
        self.setMinimumSize(570, 320)
        self.drag = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def matrix(self):
        z = min(self.width() / 1920, self.height() / 1080)
        return z, QPointF((self.width() - 1920 * z) / 2, (self.height() - 1080 * z) / 2)

    def paintEvent(self, e):
        p = QPainter(self)
        z, origin = self.matrix()
        p.translate(origin)
        p.scale(z, z)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(QRectF(0, 0, 1920, 1080), QColor("#1a2a33"))
        p.setPen(QPen(QColor("#263c48"), 2))
        for j in range(120, 1920, 120):
            p.drawLine(j, 0, j, 1080)
        for j in range(120, 1080, 120):
            p.drawLine(0, j, 1920, j)
        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(24)
        p.setFont(f)
        for box, name in [
            (QRectF(46, 48, 515, 100), "角色血条"),
            (QRectF(1655, 33, 222, 50), "原生卢恩"),
            (QRectF(1090, 171, 742, 742), "游戏地图"),
            (QRectF(50, 850, 340, 190), "道具栏"),
        ]:
            p.fillRect(box, QColor("#0e1a23"))
            p.setPen(QColor("#819daa"))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, name)
        for k in self.owner.order():
            box = rect(k, self.owner.layout_data)
            p.save()
            p.translate(box.topLeft())
            p.setOpacity(self.owner.layout_data[k][3] / 100)
            w, h = box.width(), box.height()
            if k == "timer":
                draw_clock(p, w, h, Tide(1, 2, 45, 210, "横幅"))
            if k == "wallet":
                draw_wallet(p, w, h, Wallet(4, 13367))
            if k == "brief":
                paint_panel(
                    p,
                    w,
                    h,
                    (
                        "夜王   暗中飞驰的猎人 · 雷",
                        "D1   蚯蚓脸 · 斩击，避圣",
                        "D2   龙人士兵 · 斩击",
                        "D1 可能出现黑夜势力   /   宝藏 2",
                    ),
                )
            if k == "details":
                p.fillRect(QRectF(0, 0, w, h), QColor("#0b151e"))
                p.setPen(QColor("#ffe2a9"))
                p.drawText(
                    QRectF(0, 0, w, h),
                    Qt.AlignmentFlag.AlignCenter,
                    "路线清单\n\n① 教堂\n\n② 要塞\n\n③ 监牢",
                )
            p.restore()
            p.setPen(
                QPen(
                    QColor("#8be9cd" if k == self.owner.current() else "#668793"),
                    4 if k == self.owner.current() else 2,
                )
            )
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(box)
        p.end()

    def pos_at(self, e):
        z, offset = self.matrix()
        return (e.position() - offset) / z

    def mousePressEvent(self, e):
        pos = self.pos_at(e)
        for k in reversed(self.owner.order()):
            b = rect(k, self.owner.layout_data)
            if b.adjusted(-3, -5, 3, 5).contains(pos):
                self.owner.kind.setCurrentIndex(list(BOXES).index(k))
                self.drag = pos - b.topLeft()
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                break

    def mouseMoveEvent(self, e):
        if self.drag is not None:
            pt = self.pos_at(e) - self.drag
            self.owner.layout_data[self.owner.current()][:2] = [round(pt.x()), round(pt.y())]
            self.owner.clamp()

    def mouseReleaseEvent(self, e):
        self.drag = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)


class Editor(QDialog):
    def __init__(self, parent, prefs):
        super().__init__(parent)
        self.setWindowTitle("自定义布局 · 拖动预览中的组件")
        self.resize(918, 660)
        self.layout_data = normalize(prefs["positions"])
        main = QVBoxLayout(self)
        main.addWidget(
            QLabel(
                "拖动方框调整位置，或从下方选择组件。预览中会显示所有组件，保存后按勾选状态显示。"
            )
        )
        self.kind = QComboBox()
        self.kind.addItems([v[0] for v in BOXES.values()])
        self.stage = Stage(self)
        main.addWidget(self.stage, 1)
        actions = QHBoxLayout()
        actions.addWidget(self.kind)
        self.sliders = []
        for title, lo, hi in [("大小", 70, 160), ("不透明度", 25, 100)]:
            s = QSlider(Qt.Orientation.Horizontal)
            s.setRange(lo, hi)
            s.valueChanged.connect(self.adjust)
            lab = QLabel()
            lab.setMinimumWidth(46)
            self.sliders.append((s, lab))
            actions.addWidget(QLabel(title))
            actions.addWidget(s)
            actions.addWidget(lab)
        main.addLayout(actions)
        self.flags = {}
        for group in [
            [
                ("timer", "计时"),
                ("wallet", "卢恩"),
                ("brief", "开图情报"),
                ("details", "路线清单（需开启路线）"),
                ("intelbar", "副屏情报"),
            ],
            [
                ("treasure", "宝藏"),
                ("bugs", "护符虫候选"),
                ("speak_first", "首圈语音"),
                ("speak_near", "靠近宝藏语音"),
                ("speak_bug", "靠近虫点语音"),
            ],
        ]:
            row = QHBoxLayout()
            for k, title in group:
                b = QCheckBox(title)
                b.setChecked(prefs[k])
                self.flags[k] = b
                row.addWidget(b)
            main.addLayout(row)
        row = QHBoxLayout()
        main.addLayout(row)
        for title, fn in (
            ("位置恢复默认", self.reset),
            ("取消", self.reject),
            ("保存布局", self.accept),
        ):
            b = QPushButton(title)
            b.clicked.connect(fn)
            row.addWidget(b)
        voice_row = QHBoxLayout()
        self.flags["doubao"] = QCheckBox("优先使用离线语音包")
        self.flags["doubao"].setChecked(prefs.get("doubao", True))
        self.flags["doubao"].setToolTip("需另备语音文件。没有匹配录音时使用 Windows 中文语音。")
        self.voice_examples = QComboBox()
        for label, line in (
            ("开局与弱点", "第一夜，蚯蚓脸。推荐斩击，避圣。集合点在西北边，较远。"),
            ("首次缩圈", "还有45秒，第一次缩圈。按最近定位，集合点在东边，较近。"),
            ("末圈 · 远", "还有45秒，最后一次缩圈。按最近定位，集合点在东南边，较远。"),
            ("末圈 · 紧急", "还有12秒，最后一次缩圈。按最近定位，集合点在北边，较远。"),
            ("宝藏", "附近有宝藏参考点。"),
            ("护符虫", "附近可能有护符虫。"),
            ("特殊事件", "今天可能出现，黑夜势力。"),
            ("夜王", "夜王，三头野兽。推荐圣，避火。"),
        ):
            self.voice_examples.addItem(label, line)
        self.voice_status = QLabel("播放中再点一次可停止")
        self.demo = QPushButton("语音试听")
        self.demo.clicked.connect(self.play)
        self.sample = None
        for widget in (self.flags["doubao"], self.voice_examples, self.demo, self.voice_status):
            voice_row.addWidget(widget)
        voice_row.addStretch()
        main.insertLayout(main.count() - 1, voice_row)
        self.flags["doubao"].toggled.connect(self.stop_sample)
        self.voice_examples.currentIndexChanged.connect(self.stop_sample)
        self.finished.connect(self.stop_sample)
        self.kind.currentIndexChanged.connect(self.select)
        self.select()

    def play(self):
        from atlas_companion import Speaker

        if self.sample is None:
            self.sample = Speaker()
        if self.sample.busy():
            self.stop_sample()
            return
        self.sample.offline = self.flags["doubao"].isChecked()
        if self.sample.say(self.voice_examples.currentData()):
            self.voice_status.setText(self.sample.last_voice + " · 再点可停止")
        else:
            self.voice_status.setText("请检查播放设备和中文语音包")

    def stop_sample(self, *args):
        if self.sample:
            self.sample.stop()
        self.voice_status.setText("播放中再点一次可停止")

    def current(self):
        return list(BOXES)[self.kind.currentIndex()]

    def order(self):
        return [k for k in BOXES if k != self.current()] + [self.current()]

    def reset(self):
        self.layout_data = normalize({})
        self.select()

    def clamp(self):
        self.layout_data = normalize(self.layout_data)
        self.stage.update()

    def adjust(self):
        for j, (slider, lab) in enumerate(self.sliders):
            self.layout_data[self.current()][2 + j] = slider.value()
            lab.setText(str(slider.value()) + "%")
        self.clamp()

    def select(self):
        for j, (slider, lab) in enumerate(self.sliders):
            slider.blockSignals(True)
            slider.setValue(self.layout_data[self.current()][2 + j])
            slider.blockSignals(False)
        self.adjust()
