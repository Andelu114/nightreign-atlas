"""Clock regression checks, no game, desktop capture or input required."""

import os, runpy, time
from pathlib import Path
from unittest.mock import patch
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QImage, QPainter, QColor, QPixmap
from PyQt6.QtCore import Qt
from atlas_tide import tide, draw_clock, hud_rect, ACCENT
from atlas_core import ID, Reader, make_pins
from atlas_win import area
from atlas_live import Run
import atlas_win
from atlas_routes import collect
from atlas_view import draw_pins
from atlas_vision import ROOT
import cv2

out = Path(os.environ.get("WORKDIR", ROOT / "local"))
run = Run()
assert tide(run, 1) is None
for day in (0, 1):
    run.setday(day, 100, "横幅")
    for t, target in [
        (0, (0, 270)),
        (269, (0, 1)),
        (270, (1, 180)),
        (449, (1, 1)),
        (450, (2, 210)),
        (659, (2, 1)),
        (660, (3, 180)),
        (839, (3, 1)),
    ]:
        state = tide(run, 100 + t)
        assert (state.phase, state.remaining) == target and state.day == day + 1
    assert tide(run, 940) is None
    assert (
        tide(run, 339).color == ACCENT
        and tide(run, 340).color == "#FFCC65"
        and tide(run, 360).color == "#FF776A"
    )
    run.day3 = True
    assert tide(run, 150) is None
for width in [1280, 1920, 2560, 3840]:
    client = (0, 0, width, width * 9 // 16)
    for dpr in (1, 1.25, 1.5, 2):
        x, y, w, h = hud_rect(client, lambda r: [round(v / dpr) for v in (*r, r[-1])])
        assert x > 0 and y > 0 and (x + w) * dpr <= client[2] and (y + h) * dpr < area(client)[1]
print("Both days, all phase edges, warnings, 16 DPI / size combinations OK")
app = QApplication([])
api = runpy.run_path(str(Path(__file__).with_name("atlas.pyw")))
atlas_win.foreground = lambda: None
scope = api["Panel"].updateLive.__globals__
scope["foreground"] = lambda: None
app.setStyle("Fusion")
app.setStyleSheet(api["STYLE"])
w = api["Panel"](app, True)
try:
    w.scan.suspend.set()
    w.bad = []
    w.prefs.update(on=True, route=False, first=True, timer=True)
    w.refresh()
    assert not w.hud.isVisible()
    now = time.monotonic()
    w.receive((now, None, None, None, 1, None))
    assert w.layer.first and "04:30" in w.tide_label.text()
    info = Reader().det.info
    pat = next(p for p in info.patterns if p.id == 12)
    pins = make_pins(info, pat)
    w.setcatalog({12: (collect(info, pat)[1], pat.earth_shifting)})
    rgb = cv2.cvtColor(
        cv2.resize(cv2.imread(str(ROOT / "samples/12.jpg")), (750, 750)), cv2.COLOR_BGR2RGB
    )
    w.cachemap((now, rgb))
    w.updateLive(("已定位", None, ID, [(12, pins)], now))
    assert w.run.mode[0] == "横幅"
    w.resize(1230, 950)
    w.grab().scaledToWidth(1050, Qt.TransformationMode.SmoothTransformation).save(
        str(out / "app34.png")
    )
    w.action("first")
    assert not w.layer.first and not w.preview.first
    w.action("first")
    w.update_tide(now + 449.9)
    assert w.layer.first
    w.update_tide(now + 450)
    assert not w.layer.first and "03:30" in w.tide_label.text()
    w.align_time(660)
    assert "二圈开始" not in w.tide_label.text() and "03:00" in w.tide_label.text()
    w.align_time(270)
    assert "首圈结束" in w.tide_label.text() and w.layer.first
    w.correct(10)
    assert "02:50" in w.tide_label.text()
    w.align_time(0)
    # Verify the actual independent Windows overlay away from the visible desktop.
    w.testing = False
    scope["foreground"] = lambda: (-15000, -15000, 3840, 2160)
    with patch.object(w, "save"):
        w.update_tide(time.monotonic())
        assert w.hud.isVisible() and not w.layer.isVisible() and w.hud.width() == 504
        assert w.hud.windowFlags() & Qt.WindowType.WindowTransparentForInput
        assert w.hud.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
        assert not w.hud.grab().isNull()
        w.action("timer")
        assert not w.hud.isVisible() and w.prefs["on"] and w.layer.first
        w.action("timer")
        w.action("on")
        assert not w.hud.isVisible() and not w.layer.first
        w.action("on")
        assert w.hud.isVisible()
        scope["foreground"] = lambda: None
        w.check()
        assert not w.hud.isVisible()
        w.testing = True
    w.receive((time.monotonic(), None, None, None, 2, None))
    assert not w.layer.first and "D2" in w.tide_label.text()
    w.receive((time.monotonic(), None, None, None, 3, None))
    assert not w.hud.isVisible() and "夜王" in w.tide_label.text()
    w.begin()
    assert not w.hud.isVisible() and not w.layer.first
    print("Native non-interactive HUD, alt-tab, F5, F6, D1 marker, calibration, D2/3, reset OK")
    # Draw the real timer and map together with a local replay frame.
    run = Run()
    run.setday(0, 0, "横幅")
    pic = QImage(900, 1012, QImage.Format.Format_ARGB32)
    pic.fill(QColor("#101920"))
    painter = QPainter(pic)
    for i, t in enumerate((31, 246, 260)):
        painter.save()
        painter.translate(15 + 293 * i, 17)
        draw_clock(painter, 282, 76, tide(run, t))
        painter.restore()
    painter.translate(0, 112)
    painter.drawPixmap(
        0,
        0,
        900,
        900,
        QPixmap.fromImage(QImage(rgb.data, 750, 750, rgb.strides[0], QImage.Format.Format_RGB888)),
    )
    draw_pins(painter, 900, pins, ID, w.prefs, False, None, True)
    painter.end()
    pic.save(str(out / "tide34.png"))
finally:
    w.stop()
