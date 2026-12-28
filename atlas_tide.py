"""Local phase clock and non-interactive in-game HUD. AGPL-3.0-only."""

from dataclasses import dataclass
from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import QColor, QPainter, QPen, QFont
from PyQt6.QtWidgets import QWidget

# Same schedule as plugins/day_timer/config.py. Seconds from the start of each day.
PHASES = ((270, "首圈开始"), (450, "首圈结束"), (660, "二圈开始"), (840, "二圈结束"))
ACCENT = "#78EFE1"


@dataclass(frozen=True)
class Tide:
    day: int
    phase: int
    remaining: int
    duration: int
    source: str
    paused: bool = False

    @property
    def label(self):
        return PHASES[self.phase][1]

    @property
    def clock(self):
        return f"{self.remaining // 60:02d}:{self.remaining % 60:02d}"

    @property
    def color(self):
        if self.paused:
            return "#FFCC65"
        if self.remaining <= 10:
            return "#FF776A"
        if self.remaining <= 30:
            return "#FFCC65"
        return "#FFAA66" if self.phase % 2 else ACCENT


def tide(run, now):
    if run.day3 or run.day not in run.starts:
        return None
    elapsed = run.elapsed(now)
    start = 0
    for i, (end, _) in enumerate(PHASES):
        if elapsed < end:
            return Tide(
                run.day + 1,
                i,
                end - elapsed,
                end - start,
                run.mode.get(run.day, "估算"),
                getattr(run, "pause_at", None) is not None,
            )
        start = end
    return None


def hud_rect(client, logical):
    x, y, width, height = client
    # End before the entire native wallet, including the floating income line.
    scale = min(width / 1920, height / 1080)
    width_px = max(216, round(252 * scale))
    left = round(x + width / 2 + 660 * scale) - width_px
    top = round(y + height / 2 - 505 * scale)
    x, y, w, _ = logical((left, top, width_px))
    return x, y, w, round(w * 72 / 268)


def draw_clock(p, width, height, state):
    p.save()
    p.scale(width / 268, height / 72)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    c = QColor(state.color)
    p.setPen(QPen(c if state.remaining <= 30 else QColor("#617884"), 1.5))
    p.setBrush(QColor(8, 17, 25, 231))
    p.drawRoundedRect(QRectF(1, 1, 266, 70), 11, 11)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawRoundedRect(QRectF(8, 12, 4, 42), 2, 2)

    def text(box, value, px, color, digits=False):
        font = QFont("Consolas" if digits else "Microsoft YaHei UI")
        font.setPixelSize(px)
        font.setWeight(QFont.Weight.Bold)
        p.setFont(font)
        p.setPen(color)
        p.drawText(
            QRectF(*box),
            Qt.AlignmentFlag.AlignVCenter
            | (Qt.AlignmentFlag.AlignRight if digits else Qt.AlignmentFlag.AlignLeft),
            value,
        )

    source = {"横幅": "", "校准": "校准", "手动": "手动", "估算": "估算"}.get(
        state.source, "估算"
    )
    if state.paused:
        source = "已暂停"
    text((22, 5, 112, 22), f"DAY {state.day}   {source}", 14, QColor("#D4E4EB"))
    text((21, 24, 114, 31), state.label, 21, QColor("#FFFFFF"))
    text((124, 3, 130, 55), state.clock, 44, c, True)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#394C59"))
    p.drawRoundedRect(QRectF(20, 59, 228, 4), 2, 2)
    p.setBrush(c)
    p.drawRoundedRect(
        QRectF(20, 59, max(3, 228 * state.remaining / state.duration), 4), 2, 2
    )
    p.restore()


class TideHud(QWidget):
    def __init__(self):
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.state = None
        self.client = None

    geometry_for = staticmethod(hud_rect)

    def display(self, state, client, logical):
        if not state or not client:
            self.hide()
            self.client = None
            self.state = None
            return
        if self.client != client:
            self.setGeometry(*self.geometry_for(client, logical))
            self.client = client
        if self.state != state:
            self.state = state
            self.update()
        if not self.isVisible():
            self.show()

    def paintEvent(self, e):
        if self.state:
            p = QPainter(self)
            draw_clock(p, self.width(), self.height(), self.state)
            p.end()


def waypoint(p, pt, size):
    # Corner brackets designate one point, never a claimed circle perimeter.
    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)
    for color, stroke in [("#061925", 0.38), (ACCENT, 0.19)]:
        p.setPen(
            QPen(
                QColor(color),
                max(1.25, size * stroke),
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
            )
        )
        for dx in (-1, 1):
            for dy in (-1, 1):
                tip = pt + QPointF(size * dx, size * dy)
                p.drawLine(tip, tip - QPointF(dx * size * 0.47, 0))
                p.drawLine(tip, tip - QPointF(0, dy * size * 0.47))
    p.restore()


def wallet_rect(client, logical):
    x, y, width, height = client
    scale = min(width / 1920, height / 1080)
    px = max(152, round(210 * scale))
    left = round(x + width / 2 + 913 * scale) - px
    top = round(y + height / 2 - 450 * scale)
    x, y, w, _ = logical((left, top, px))
    return x, y, w, max(16, round(w * 24 / 210))


def draw_wallet(p, width, height, wallet):
    p.save()
    p.scale(width / 210, height / 24)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    font = QFont("Microsoft YaHei UI")
    font.setPixelSize(15)
    font.setWeight(QFont.Weight.DemiBold)
    p.setFont(font)
    w = min(208, p.fontMetrics().horizontalAdvance(wallet.text) + 24)
    rect = QRectF(209 - w, 0.5, w, 23)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(6, 14, 24, 214))
    p.drawRoundedRect(rect, 5, 5)
    p.setPen(QColor("#FFDA94" if wallet.need else ACCENT))
    p.drawText(rect, Qt.AlignmentFlag.AlignCenter, wallet.text)
    p.restore()


class WalletHud(TideHud):
    geometry_for = staticmethod(wallet_rect)

    def paintEvent(self, e):
        if self.state:
            p = QPainter(self)
            draw_wallet(p, self.width(), self.height(), self.state)
            p.end()
