"""Exercise Scan and UI with in-memory frames, without touching a game or screen."""

import runpy, time, sys, os
from pathlib import Path
from PyQt6.QtCore import QTimer, QMetaObject, Qt
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QImage
import numpy as np, cv2
import atlas_win as aw
from atlas_vision import ROOT, PLUG

q = QApplication([])
api = runpy.run_path(str(Path(__file__).with_name("atlas.pyw")))
q.setStyle("Fusion")
q.setStyleSheet(api["STYLE"])


class Replay:
    def __init__(self):
        self.frames = []
        self.client = (0, 0, 3840, 2160)
        self.pixels = []
        self.i = 0
        self.finished = False
        title = np.zeros((720, 1280, 3), np.uint8)
        chs = cv2.imread(str(PLUG / "day_timer/templates/chs_1.png"))
        title[368:413, 557:723] = cv2.resize(chs, (166, 45))
        self.add(cv2.resize(title, (2560, 1440)), 10)
        a = np.zeros((1440, 2560, 3), np.uint8)
        rgb = cv2.imread(str(ROOT / "samples/12.jpg"))
        a[228:1218, 1454:2444] = cv2.resize(rgb, (990, 990))
        self.add(a, 20)
        self.add(np.zeros_like(a), 6)

    def add(self, img, n):
        self.frames.extend([cv2.cvtColor(cv2.resize(img, (3840, 2160)), cv2.COLOR_BGR2BGRA)] * n)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def grab(self, rect):
        x, y, r, b = rect
        assert rect != self.client and 0 <= x < r <= 3840 and 0 <= y < b <= 2160
        self.pixels.append((r - x) * (b - y))
        f = self.frames[self.i]
        self.i += 1
        return f[y:b, x:r]

    def front(self):
        return self.client if self.i < len(self.frames) else None


mem = Replay()
demand = "--demand" in sys.argv
if demand:
    mem.frames = mem.frames[10:]

    class FakePad:
        checks = 0
        idle = False
        awake = False

        def pressed(self, now):
            FakePad.checks += 1
            if FakePad.checks == 8:
                FakePad.idle = mem.i == 0
                FakePad.awake = True
                return True
            if FakePad.checks == 40:
                QMetaObject.invokeMethod(q, "quit", Qt.ConnectionType.QueuedConnection)
            return False

    aw.ViewButton = FakePad
aw.foreground = mem.front
aw.mss.MSS = lambda: mem
# The panel must not create a visible overlay on the desktop during tests.
api["Panel"].updateLive.__globals__["foreground"] = lambda: None
w = api["Panel"](q, True)
w.budget.setCurrentIndex(int(demand))
w.change("route", "--route" in sys.argv)
seen = []


def record(data):
    if data is not None:
        seen.append((mem.i, w.run.pos, w.seed, w.run.day, w.run.mode.get(0), len(data) == 6))
    elif seen:
        q.quit()


w.scan.stream.connect(record)
QTimer.singleShot(21000, q.quit)
q.exec()
w.stop()
print(
    "End-to-end replay",
    len(seen),
    "frames",
    sum(s[1] is not None for s in seen),
    "with location",
    seen[-1:],
)
if demand:
    assert FakePad.idle and FakePad.awake and 20 <= mem.i <= 22 and FakePad.checks >= 40, (
        mem.i,
        FakePad.checks,
    )
    assert any(s[1] and s[2] == 12 and s[4] == "估算" for s in seen)
    print("No capture before wake or after close")
else:
    assert any(s[1] and s[2] == 12 and s[4] == "横幅" and s[5] for s in seen)
assert not hasattr(w, "mirror") and not hasattr(w, "video")
print(
    "average area %.1f%% vs whole screen, largest %.1f%%"
    % (np.mean(mem.pixels) / 82944, max(mem.pixels) / 82944)
)
assert max(mem.pixels) <= 1485**2
