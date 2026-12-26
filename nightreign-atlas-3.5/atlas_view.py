"""Nightreign Atlas • vector markers & interactive preview. AGPL-3.0-only."""

from pathlib import Path
from PyQt6.QtCore import Qt, QRectF, QPointF, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPen, QPainter, QFont, QFontMetricsF, QPixmap, QPainterPath, QIcon
from PyQt6.QtWidgets import QWidget
import atlas_duo as duo
from atlas_core import project, N, ID
from atlas_tide import waypoint, ACCENT

COLORS = {"night": "#ffd488", "heal": "#7bf0d3", "boss": "#ffaba0", "site": "#bbd6ff"}
LAYERS = {"night": "两夜夜圈", "heal": "教堂补给", "boss": "野外与监牢", "site": "城堡与据点"}
ROOT = Path(__file__).resolve().parent


def draw_pins(p, side, pins, t, prefs, preview=False, plan=None, first=False):
    if not prefs["on"]:
        return 0
    p.save()
    p.setClipRect(QRectF(0, 0, side, side))
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    p.setOpacity(prefs["opacity"] / 100)
    size = max(11 if preview else 10, round(side * 0.018 * prefs["size"] / 100))
    zoom = t[0]
    mode = prefs["density"]
    limit = 6 if mode == 2 else (3 if mode == 1 or zoom < 1.27 else 5 if zoom < 1.95 else 6)
    budget = (
        (14 if preview else 23) if mode == 1 else 42 if mode == 2 else (20 if zoom < 1.27 else 34)
    )
    route = plan and prefs["route"]
    day = prefs.get("day", 0)
    used = []
    locations = []
    excluded = set(plan.get("omitted", ())) if plan else set()
    edges = []
    if route:
        locations, nums, edges = duo.path(p, side, t, plan, day, size)
        excluded |= {tuple(s["xy"]) for s in plan["days"][day]}
        if not preview:
            used.append(duo.ribbon(p, side, plan, day, size))
        if mode != 2 and zoom < 1.27:
            budget = len(locations) + (3 if mode == 1 else 7)
    ref = (
        next(
            (tuple(pin.pos) for pin in pins if pin.kind == "night" and pin.text.startswith("D1 ")),
            None,
        )
        if first
        else None
    )
    nav = len(locations)
    for pin in pins:
        is_ref = (
            ref is not None
            and tuple(pin.pos) == ref
            and pin.kind == "night"
            and pin.text.startswith("D1 ")
        )
        if (not prefs[pin.kind] and not is_ref) or pin.priority > limit:
            continue
        if tuple(pin.pos) in excluded and not is_ref:
            continue
        x, y = project(pin.pos, t)
        if not (3 < x < N - 3 and 3 < y < N - 3):
            continue
        if is_ref and any(tuple(p.pos) == ref for p, _ in locations[:nav]):
            continue
        locations.append((pin, QPointF(x * side / N, y * side / N)))

    # Reserve icon centres so labels do not cover other active points.
    anchors = [
        QRectF(pt.x() - r, pt.y() - r, r * 2, r * 2)
        for marker, pt in locations
        for r in [size * (0.91 if marker.kind == "route" else 0.28)]
    ]
    for pin, pt in locations:
        navpin = pin.kind == "route"
        marked = (
            ref is not None
            and tuple(pin.pos) == ref
            and (navpin or pin.kind == "night" and pin.text.startswith("D1 "))
        )
        if navpin:
            num = nums[-1 - pin.priority]
            c = QColor(duo.GOLD if num == "夜" else duo.color(day))
        else:
            c = QColor(COLORS[pin.kind])
            if not marked and any(r.contains(pt) for r in used + anchors[:nav]):
                continue
        if marked:
            c = QColor(ACCENT)
        main = pin.kind == "night" or marked
        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(round(size * (1.08 if main else 1)))
        f.setWeight(QFont.Weight.Bold if main else QFont.Weight.DemiBold)
        p.setFont(f)
        fm = QFontMetricsF(f)
        txt = pin.text
        if marked:
            txt = "首圈内" + ("  ·  " + txt if navpin or prefs["night"] else "")
        width = fm.horizontalAdvance(txt) + size * 0.78
        height = fm.height() + size * 0.16
        x, y = pt.x(), pt.y()
        gap = size * (1.30 if marked else 1.1 if navpin else 0.78)
        opts = [
            (-width / 2, gap),
            (-width / 2, -gap - height),
            (gap, -height / 2),
            (-width - gap, -height / 2),
            (gap, gap),
            (-width - gap, gap),
            (gap, -height - gap),
            (-width - gap, -height - gap),
        ]
        box = fallback = None
        if marked or len(used) < budget:
            for dx, dy in opts:
                r = QRectF(x + dx, y + dy, width, height)
                if r.left() < 2 or r.top() < 2 or r.right() > side - 2 or r.bottom() > side - 2:
                    continue
                if any(r.intersects(b) for b in used + (anchors[:nav] if navpin else anchors)):
                    continue
                if edges and duo.on_path(r, edges):
                    if (navpin or marked) and fallback is None:
                        fallback = r
                    continue
                box = r
                break
        if box is None:
            box = fallback
        if box:
            used.append(box.adjusted(-2, -2, 2, 2))
            start = QPointF(
                min(max(x, box.left()), box.right()), min(max(y, box.top()), box.bottom())
            )
            p.setPen(QPen(c, max(1, size * 0.07)))
            p.drawLine(pt, start)
            p.setPen(QPen(c, 1) if main else Qt.PenStyle.NoPen)
            p.setBrush(QColor(7, 16, 25, 231 if main else 209))
            p.drawRoundedRect(box, size * 0.29, size * 0.29)
            p.setPen(c)
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, txt)
        p.setPen(QPen(QColor("#09141b"), max(1.0, size * 0.085)))
        p.setBrush(c)
        radius = size * (0.29 if main else 0.205)
        if navpin:
            if len(num) > 1:
                p.setFont(duo.font(size * 0.65, True))
                rect = QRectF(x - size * 1.1, y - size * 0.79, size * 2.2, size * 1.58)
                p.drawRoundedRect(rect, size * 0.75, size * 0.75)
                p.drawText(rect, Qt.AlignmentFlag.AlignCenter, num)
            else:
                duo.badge(p, pt, size, num, c)
        elif pin.kind == "heal":
            p.drawEllipse(pt, radius * 1.42, radius * 1.42)
            p.drawLine(QPointF(x - radius, y), QPointF(x + radius, y))
            p.drawLine(QPointF(x, y - radius), QPointF(x, y + radius))
        elif pin.kind == "night":
            p.drawEllipse(pt, radius, radius)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(c, size * 0.09))
            p.drawEllipse(pt, size * 0.56, size * 0.56)
        else:
            p.drawEllipse(pt, radius, radius)
        if marked:
            waypoint(p, pt, size)
    p.restore()
    return len(used)


def make_icon():
    pic = QPixmap(96, 96)
    pic.fill(Qt.GlobalColor.transparent)
    p = QPainter(pic)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor("#10232d"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(1, 1, 94, 94, 21, 21)
    p.setPen(QPen(QColor("#91daca"), 4))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(16, 16, 64, 64)
    p.translate(48, 48)
    p.rotate(25)
    p.setPen(Qt.PenStyle.NoPen)
    for color in ("#ffda8e", "#64cdc2"):
        z = QPainterPath()
        z.moveTo(0, -41)
        z.lineTo(-12, 0)
        z.lineTo(12, 0)
        z.closeSubpath()
        p.fillPath(z, QColor(color))
        p.rotate(180)
    p.end()
    return QIcon(pic)


class Preview(QWidget):
    changed = pyqtSignal(float)

    def __init__(self, prefs):
        super().__init__()
        self.prefs = prefs
        self.base = QPixmap()
        self.player = None
        self.fresh = False
        self.plan = None
        self.pins = ()
        self.first = False
        self.setMinimumSize(310, 310)
        self.drag = None
        self.t = ID
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def span(self):
        return min(self.width(), self.height())

    def transform(self, z, x, y):
        lo = N * (1 - z)
        self.t = z, min(0, max(lo, x)), min(0, max(lo, y))
        self.changed.emit(z)
        self.update()

    def zoom(self, z, pt=None):
        a, b, c = self.t
        z = max(1.0, min(z, 5.0))
        x, y = (N / 2, N / 2) if pt is None else pt
        self.transform(z, x - (x - b) * z / a, y - (y - c) * z / a)

    def mousePressEvent(self, e):
        self.drag = e.position()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseReleaseEvent(self, e):
        self.drag = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mouseMoveEvent(self, e):
        if self.drag is not None:
            d = (e.position() - self.drag) * N / self.span()
            self.drag = e.position()
            z, x, y = self.t
            self.transform(z, x + d.x(), y + d.y())

    def wheelEvent(self, e):
        s = self.span()
        pt = e.position() - QPointF((self.width() - s) / 2, (self.height() - s) / 2)
        self.zoom(self.t[0] * 1.2 ** (e.angleDelta().y() / 120), (pt.x() * N / s, pt.y() * N / s))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        s = self.span()
        p.translate((self.width() - s) / 2, (self.height() - s) / 2)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, s, s), 10, 10)
        p.setClipPath(clip)
        if self.base.isNull():
            p.fillRect(QRectF(0, 0, s, s), QColor("#14232e"))
            p.setPen(QColor("#a8bfcc"))
            p.drawText(
                QRectF(0, 0, s, s),
                Qt.AlignmentFlag.AlignCenter,
                "等待本局地图\n\n开局将地图缩到全图，停留 1 秒",
            )
            p.end()
            return
        z, x, y = self.t
        p.drawPixmap(QRectF(0, 0, s, s), self.base, QRectF(-x / z, -y / z, N / z, N / z))
        draw_pins(p, s, self.pins, self.t, self.prefs, True, self.plan, self.first)
        if self.prefs["on"] and self.player:
            pt = QPointF(*project(self.player, self.t)) * (s / N)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            r = max(10, s * 0.023)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#071f2e"), 4))
            p.drawEllipse(pt, r, r)
            p.setPen(
                QPen(
                    QColor("#7cf6ff" if self.fresh else "#ffc778"),
                    2,
                    Qt.PenStyle.SolidLine if self.fresh else Qt.PenStyle.DashLine,
                )
            )
            p.drawEllipse(pt, r, r)
        p.end()


class Layer(QWidget):
    def __init__(self, prefs):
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
        self.prefs = prefs
        self.plan = None
        self.pins = ()
        self.first = False
        self.t = ID

    def paintEvent(self, event):
        p = QPainter(self)
        side = min(self.width(), self.height())
        left = self.width() - side
        if (
            self.prefs["on"]
            and self.plan
            and self.prefs["route"]
            and self.prefs["details"]
            and left > 0
        ):
            p.save()
            p.setOpacity(self.prefs["opacity"] / 100)
            scale = min((left - 8) / 286, side / 590)
            p.scale(scale, scale)
            duo.details(p, 286, side / scale, self.plan, self.prefs, True)
            p.restore()
        p.translate(left, 0)
        draw_pins(p, side, self.pins, self.t, self.prefs, False, self.plan, self.first)
        p.end()
