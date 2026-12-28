"""Offline v3.8 regression. Uses existing sample data and off-screen test windows."""

from atlas_images import read_bgr
from pathlib import Path
import time, runpy
from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest
import cv2
from atlas_core import ID, Reader, make_pins, Pin
from atlas_view import draw_pins
from atlas_layout import Editor, geometry, normalize, BOXES
from atlas_intel import describe
from atlas_companion import Cues
from atlas_live import Run
from atlas_vision import ROOT
from atlas_routes import collect

app = QApplication([])
api = runpy.run_path(str(Path(__file__).with_name("atlas.pyw")))
app.setStyle("Fusion")
app.setStyleSheet(api["STYLE"])
r = Reader()
i = r.det.info
allmaps = {p.id: p for p in i.patterns if p.nightlord < 8 and p.earth_shifting != 4}
events = treasures = 0
img = QImage(540, 540, QImage.Format.Format_ARGB32)
for p in allmaps.values():
    data = describe(i, p, r.det._treasure_positions)
    assert data.lord and all(data.nights) and "待核实" not in str(data)
    assert data.bugs and 1 <= len(data.treasure) <= 3
    assert bool(data.event) == bool(p.event_flag) and (data.event_day in (1, 2)) == bool(
        p.event_flag
    )
    events += bool(data.event)
    treasures += len(data.treasure)
    pins = make_pins(i, p)
    res = [
        Pin(pt, k, "", 0)
        for k, coords in (("bugs", data.bugs), ("treasure", data.treasure))
        for pt in coords
    ]
    assert all(0 < x < 750 and 0 < y < 750 for x, y in [a.pos for a in res])
    pt = QPainter(img)
    try:
        assert draw_pins(pt, 540, pins, ID, api["DEFAULTS"], True, resources=res) > 0
    finally:
        pt.end()
assert (len(allmaps), events, treasures) == (360, 152, 955), (len(allmaps), events, treasures)
print("360 maps, 152 event forecasts, 955 treasure records, weak points and candidate layers OK")
v = describe(i, allmaps[235], r.det._treasure_positions)
assert v.treasure == ((187, 293), (606, 463)) and v.event == "黑夜势力" and v.event_day == 1
pins = make_pins(i, allmaps[235])
run = Run()
run.seed = 235
run.setday(0, 0, "横幅")
c = Cues()


def say(now, busy=False, allow=True, confirmed=True):
    return c.poll(run, pins, now, confirmed, allow, v, {"speak_bug": True}, busy)


assert not say(0, confirmed=False)
assert not say(1, busy=True)
assert not say(7, busy=True)
assert "黑夜势力" in say(8)
assert "蚯蚓脸" in say(9)
assert not say(10)
for idx, pt in enumerate(v.treasure):
    run.pos = pt
    run.last = 11 + idx
    assert "宝藏" in say(run.last)
    assert not say(run.last + 0.2)
run.pos = v.bugs[0]
run.last = 16
assert "护符虫" in say(16)
assert not say(225, busy=True)
assert "39秒" in say(231)
assert not say(232)
assert not say(615, allow=False)
assert "最后一次" in say(620)
run.setday(1, 950, "横幅")
assert not say(951)
assert "龙人士兵" in say(957)
assert "第一次" in say(1175)
assert "最后一次" in say(1565)
run.day3 = True
assert "夜王" in say(1800)
assert not say(1801) and len(c.used) >= 11
print("11+ distinct alerts, queued overlap, updated countdown, no duplicates OK", len(c.used))
w = api["Panel"](app, True)
w.scan.suspend.set()
try:
    dlg = Editor(w, w.prefs)
    dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    dlg.show()
    app.processEvents()
    stage = dlg.stage
    z, origin = stage.matrix()
    start = origin.toPoint() + QPoint(round(1450 * z), round(70 * z))
    end = start - QPoint(185, -47)
    QTest.mousePress(stage, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(stage, end)
    QTest.mouseRelease(stage, Qt.MouseButton.LeftButton, pos=end)
    assert dlg.layout_data["timer"][0] < 1300, dlg.layout_data
    dlg.sliders[0][0].setValue(135)
    dlg.sliders[1][0].setValue(67)
    assert dlg.layout_data["timer"][2:] == [135, 67]
    for k in BOXES:
        for width, height in ((1280, 720), (3840, 2160), (3440, 1440), (1280, 1024)):
            x, y, a, b = geometry(
                k, normalize({k: [2345, -150, 180, 1]}), (0, 0, width, height), lambda r: (*r, r[2])
            )
            assert x >= 0 and y >= 0 and x + a <= width + 1 and y + b <= height + 1
    dlg.reset()
    assert dlg.layout_data == normalize({})
    dlg.reject()
    w.setcatalog({235: (collect(i, allmaps[235])[1], 5)})
    rgb = cv2.cvtColor(read_bgr(str(ROOT / "samples/235.jpg")), cv2.COLOR_BGR2RGB)
    r.read(rgb, 12)
    r.read(rgb, 13)
    now = time.monotonic()
    w.receive((now, None, None, None, 1, None))
    w.updateLive(("ok", None, ID, r.options, now))
    assert (
        w.confirmed
        and w.intel == v
        and len(w.preview.resources) == 18
        and not w.intel_bar.isHidden()
    )
    for k in ("bugs", "treasure", "on"):
        w.action(k)
        assert not w.prefs[k]
        w.action(k)
    w.action("route")
    assert w.layer.plan
    w.prefs["details"] = True
    w.place_extras((-15000, -15000, 3840, 2160))
    for h in w.layer.panels:
        assert h.isVisible() and h.windowFlags() & Qt.WindowType.WindowTransparentForInput
        assert not h.grab().isNull()
        h.hide()
    w.action("next")
    assert not w.preview.resources and not w.confirmed
    w.confirm_choice()
    assert w.preview.resources and w.intel != v
    w.begin()
    assert not w.preview.resources and not w.intel and w.intel_bar.isHidden()
    print("Layout dragging, 16 geometry cases, overlay cards, toggles and expedition reset OK")
finally:
    w.stop()

