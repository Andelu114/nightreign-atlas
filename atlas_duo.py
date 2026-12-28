"""Static itinerary drawing shared between the preview and the click-through map. AGPL-3.0-only."""

from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import QPainter, QColor, QPen, QFont, QFontMetricsF, QPolygonF
from PyQt6.QtWidgets import QWidget
from atlas_core import N, project, Pin
import math

MINT = "#83f2dd"
GOLD = "#ffdb94"
INK = "#0d1b26"
LIGHT = "#eef7fa"
DIM = "#adbfcc"


def color(day):
    return MINT if day == 0 else "#cbbaff"


def font(sz, bold=False):
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(round(sz))
    f.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Medium)
    return f


def selected(plans, prefs):
    return plans[int(prefs["key"])] if plans else None


def number(i, s):
    return "起" if not i else "夜" if s["kind"] == "night" else str(i)


def title(s, plan):
    return s["name"] + (" · " + s["aff"] if s["aff"] == plan["weak"] else "")


def hint(s, plan):
    kind = s["kind"]
    if kind == "player":
        return "从此处重新估时"
    if kind == "spawn":
        return "拿圣杯瓶" if s["name"] == "落地教堂" else "搜装备，清小怪"
    if kind == "resume":
        return "升级，准备出发"
    if kind == "night":
        return "提前进圈，留时间升级"
    if kind == "flask":
        return "拿圣杯瓶后走"
    if kind == "gaol":
        return "需一把石剑钥匙"
    if kind == "castle":
        return "清主城精英，跳过楼顶"
    if kind == "cellar":
        return "下地牢打首领"
    if s["aff"] == plan["weak"]:
        return "优先找" + s["aff"] + "属性武器"
    if kind == "poi":
        return "清据点，拿强化"
    if s["risk"] == 2:
        return "强敌，进度慢可跳过"
    return "击败首领，拿卢恩"


def clock(n):
    return f"{n // 60:02d}:{n % 60:02d}"


def badge(p, pt, sz, text, c):
    p.setPen(QPen(QColor(INK), max(1.3, sz * 0.12)))
    p.setBrush(QColor(c))
    r = sz * 0.8
    p.drawEllipse(pt, r, r)
    p.setPen(QColor(INK))
    p.setFont(font(sz * 0.96, True))
    p.drawText(QRectF(pt.x() - r, pt.y() - r, r * 2, r * 2), Qt.AlignmentFlag.AlignCenter, text)


def path(p, side, t, plan, day, sz):
    stops = plan["days"][day]
    accent = color(day)
    p.save()
    nodes = []
    for i, s in enumerate(stops):
        pt = QPointF(*project(s["xy"], t)) * (side / N)
        name = title(s, plan)
        num = number(i, s)
        if s["kind"] == "cellar" and i > 0 and stops[i - 1]["kind"] == "castle":
            ix, prev, txt, _, xy = nodes.pop()
            nodes.append((ix, prev, txt + " ↓ " + s["name"].split(" · ")[-1], f"{i - 1}·{i}", xy))
        else:
            nodes.append((i, pt, name, num, tuple(s["xy"])))
    for (_, a, *_), (_, b, *_) in zip(nodes, nodes[1:]):
        d = b - a
        length = math.hypot(d.x(), d.y())
        if length < sz * 1.6:
            continue
        v = d / length
        normal = QPointF(-v.y(), v.x())
        for tone, width in [("#bd08151d", 0.37), (accent, 0.17)]:
            p.setPen(
                QPen(
                    QColor(tone), max(1, sz * width), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap
                )
            )
            p.drawLine(a, b)
        if length > sz * 3.1:
            m = a + d * 0.56
            p.setBrush(QColor(accent))
            p.setPen(QPen(QColor(INK), 0.8))
            p.drawPolygon(
                QPolygonF(
                    [
                        m + v * sz * 0.53,
                        m - v * sz * 0.45 + normal * sz * 0.42,
                        m - v * sz * 0.45 - normal * sz * 0.42,
                    ]
                )
            )
    p.restore()
    items = []
    for i, pt, name, num, xy in nodes:
        if (
            i == 0
            and plan.get("live")
            and (not plan.get("assumed") or len(nodes) > 1 and math.dist(xy, nodes[1][4]) < 20)
        ):
            continue
        if sz * 0.65 < pt.x() < side - sz * 0.65 and sz * 0.65 < pt.y() < side - sz * 0.65:
            items.append((Pin(xy, "route", name, -1 - i), pt))
    edges = [(a, b) for (_, a, *_), (_, b, *_) in zip(nodes, nodes[1:])]
    return items, {i: num for i, _, _, num, _ in nodes}, edges


def on_path(rect, edges):
    # Liang-Barsky segment clipping, so label placement can prefer a clear view of arrows.
    r = rect.adjusted(-2, -2, 2, 2)
    for a, b in edges:
        dx, dy = b.x() - a.x(), b.y() - a.y()
        lo, hi = 0.0, 1.0
        for den, num in (
            (-dx, a.x() - r.left()),
            (dx, r.right() - a.x()),
            (-dy, a.y() - r.top()),
            (dy, r.bottom() - a.y()),
        ):
            if not den:
                if num < 0:
                    break
            elif den < 0:
                lo = max(lo, num / den)
            else:
                hi = min(hi, num / den)
            if lo > hi:
                break
        else:
            return True
    return False


def ribbon(p, side, plan, day, sz):
    p.save()
    p.setFont(font(sz, True))
    txt = f" DAY {day + 1}    /    {plan['lord']}  ·  优先{plan['weak']}属性 "
    if plan.get("urgent"):
        txt += "   直接进圈 "
    w = QFontMetricsF(p.font()).horizontalAdvance(txt) + sz
    box = QRectF(6, 6, w, sz * 2)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(8, 20, 29, 231))
    p.drawRoundedRect(box, sz * 0.4, sz * 0.4)
    p.setPen(QColor(color(day)))
    p.drawText(box, Qt.AlignmentFlag.AlignCenter, txt)
    p.restore()
    return box


def details(p, w, h, plan, prefs, overlay=False):
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    day = prefs["day"]
    accent = color(day)
    if not plan:
        p.setPen(QColor(DIM))
        p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "等待本体地图 · 打开完整地图")
        p.restore()
        return
    stops = plan["days"][day]
    rh = min(51, (h - 112) / len(stops))
    H = rh * len(stops) + 112
    p.translate(0, (h - H) / 2 if overlay else 0)
    p.setPen(QPen(QColor("#334653"), 1))
    p.setBrush(QColor(13, 27, 38, 235))
    p.drawRoundedRect(QRectF(1, 1, w - 2, H - 2), 12, 12)

    def text(x, y, wide, val, sz, col, b=False, align=Qt.AlignmentFlag.AlignLeft):
        f = font(sz, b)
        p.setFont(f)
        p.setPen(QColor(col))
        val = QFontMetricsF(f).elidedText(val, Qt.TextElideMode.ElideRight, wide)
        p.drawText(QRectF(x, y - 12, wide, 24), align | Qt.AlignmentFlag.AlignVCenter, val)

    text(
        15,
        24,
        w - 30,
        f"DAY {day + 1}    /    目标 Lv. " + ("7–8" if not day else "12–14"),
        16,
        accent,
        True,
    )
    text(15, 50, w - 30, plan["lord"] + "   ·   优先" + plan["weak"] + "属性", 14, GOLD, True)
    p.setPen(QPen(QColor("#37505b"), 1.5))
    p.drawLine(QPointF(26, 69 + rh / 2), QPointF(26, H - 43 - rh / 2))
    for i, s in enumerate(stops):
        y = 69 + (i + 0.5) * rh
        c = GOLD if s["kind"] == "night" else accent
        badge(p, QPointF(26, y), 14, number(i, s), c)
        text(48, y - 9, w - 112, s["name"], 14, LIGHT, True)
        text(48, y + 10, w - 61, hint(s, plan), 12, c if s["aff"] == plan["weak"] else DIM)
        text(w - 64, y - 9, 49, clock(s["seconds"]), 13, c, True, Qt.AlignmentFlag.AlignRight)
    text(
        14,
        H - 21,
        w - 28,
        ("立即赶往夜圈  ·  剩余时间不足" if plan.get("urgent") else "从定位点起算  ·  预计完成用时")
        if plan.get("live")
        else "当日累计估时  ·  落后就跳站进圈",
        12,
        DIM,
    )
    p.restore()


class Guide(QWidget):
    def __init__(self, prefs):
        super().__init__()
        self.prefs = prefs
        self.plan = None
        self.setMinimumSize(280, 440)

    def paintEvent(self, e):
        p = QPainter(self)
        details(p, self.width(), self.height(), self.plan, self.prefs)
        p.end()
