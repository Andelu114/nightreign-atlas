"""Offline scanner and Qt replay. Optional argument: a local Roundtable screenshot."""

from atlas_images import read_bgr
from pathlib import Path
import runpy, sys, time
import numpy as np
import cv2
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
import atlas_win as aw
from atlas_vision import ROOT
from atlas_hall import at_table, Roundtable, BOX, _MOON
from atlas_companion import DayVotes

day = DayVotes()
assert not day.see(1, 0) and day.see(1, 0.38) == 1
for i in range(2, 85):
    assert not day.see(1, i * 0.38)
for i in range(85, 102):
    assert not day.see(None, i * 0.38)
assert not day.see(1, 39) and day.see(1, 39.38) == 1
h = Roundtable()
assert not h.see(True, 0)
h.interrupt()
assert not h.see(True, 0.5) and not h.see(False, 1)
assert not h.see(True, 2) and h.see(True, 2.4)
assert not h.see(False, 3) and not h.see(True, 3.4) and h.inside
assert not h.see(False, 4) and h.see(False, 4.4) and not h.inside
g = np.zeros((54, 214), np.uint8) + 15
g[11:41, 13:43] += (_MOON * 185).astype(np.uint8)
assert not at_table(g)
cv2.putText(g, "123", (155, 34), 0, 0.65, 190, 2)
assert at_table(g)
assert not at_table(255 - g)
for val in [0, 15, 60, 185, 255]:
    assert not at_table(np.full_like(g, val))
print("Hall, transitions, false alarms, frozen & new DAY1 OK", flush=True)
client = (0, 0, 3840, 2160)


class Camera:
    def __init__(self):
        self.black = np.zeros((2160, 3840, 3), np.uint8)
        self.map = self.black.copy()
        self.map[342:1827, 2181:3666] = cv2.resize(
            read_bgr(str(ROOT / "samples/235.jpg")), (1485, 1485)
        )
        self.hall = self.black.copy()
        if len(sys.argv) > 1:
            self.hall = cv2.resize(read_bgr(sys.argv[1]), (3840, 2160))
        else:
            x, y, b, d = aw.runes.bounds(client, BOX)
            self.hall[y:d, x:b] = cv2.cvtColor(
                cv2.resize(g, (b - x, d - y)), cv2.COLOR_GRAY2BGR
            )
        self.img = self.map
        self.log = []
        self.focus = True

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def grab(self, rect):
        x, y, b, d = rect
        self.log.append(rect)
        assert (d - y) * (b - x) < 3840 * 2160 / 3
        return cv2.cvtColor(self.img[y:d, x:b], cv2.COLOR_BGR2BGRA)


cam = Camera()
aw.mss.MSS = lambda: cam
aw.foreground = lambda: client if cam.focus else None
qt = QApplication([])
qt.setQuitOnLastWindowClosed(False)
api = runpy.run_path(str(Path(__file__).with_name("atlas.pyw")))
qt.setStyle("Fusion")
qt.setStyleSheet(api["STYLE"])
api["Panel"].tick.__globals__["foreground"] = lambda: None
aw.Keys.register = lambda self, keys: []
w = api["Panel"](qt, True)
w.scan.monitor_hall = True
w.scan.wallet.set()
w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
w.show()


def wait(test, timeout=7):
    start = time.monotonic()
    while not test() and time.monotonic() - start < timeout:
        qt.processEvents()
        time.sleep(0.02)
    assert test(), (w.state.text(), w.seed, cam.log[-5:])


def hold(sec):
    end = time.monotonic() + sec
    wait(lambda: time.monotonic() > end, sec + 1)


try:
    wait(lambda: w.seed == 235, 12)
    born = w.born
    w.run.mark((41, 102), "测试", "手动跳过")
    w.cues.used.add((0, "intro"))
    w.skip_sites.add((99, 99))
    w.expedition.peak = 1
    w.run.pos = (101, 102)
    w.user_choice = 235
    cam.img = cam.black
    hold(1.3)
    cam.focus = False
    hold(0.5)
    assert w.seed == 235 and w.run.done and w.cues.used
    cam.focus = True
    cam.img = cam.hall
    wait(lambda: w.in_hall)
    hold(0.3)
    w.action("day")
    assert not w.run.starts and not w.run.done and not w.run.pos and w.run.day == 0
    assert (
        not w.user_choice
        and not w.skip_sites
        and not w.cues.used
        and not w.last_balance
    )
    assert (
        w.preview.base.isNull() and not w.preview.pins and not w.live and w.seed is None
    )
    assert not w.job and w.guide.plan is None and not w.confirmed and not w.intel
    assert all(
        not item.isVisible()
        for item in (w.layer, w.card, w.list_hud, w.wallet_hud, w.hud)
    )
    assert "圆桌厅堂" in w.state.text() and w.preview.in_hall
    if len(sys.argv) > 2:
        w.grab().save(sys.argv[2])
    cam.log.clear()
    hold(1.85)
    assert 1 <= len(cam.log) <= 4 and set(cam.log) == {aw.runes.bounds(client, BOX)}, (
        cam.log
    )
    print("Idle captures:", cam.log, flush=True)
    cam.img = cam.map
    wait(lambda: w.seed == 235 and not w.in_hall)
    assert w.born != born and w.preview.pins and not w.run.done and not w.cues.used
    assert (
        w.run.day == 0 and not w.preview.in_hall and w.run.elapsed(time.monotonic()) < 4
    )
    print(
        "4K early return, focus, clearing, idle, same map with NO new banner OK",
        flush=True,
    )
    cam.img = cam.hall
    wait(lambda: w.in_hall)
    w.scan.demand.set()
    wait(lambda: not w.in_hall)
    hold(0.5)
    cam.log.clear()
    hold(0.9)
    assert not cam.log
    w.scan.demand.clear()
    wait(lambda: w.in_hall)
    print("Demand mode zero idle grabs, continuous re-entry OK")
finally:
    w.stop()
