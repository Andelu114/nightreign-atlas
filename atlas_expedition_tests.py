import os, runpy, time
from pathlib import Path
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QTimer, Qt
import cv2, numpy as np
import atlas_win as aw
from atlas_vision import PLUG, ROOT

q = QApplication([])
q.setQuitOnLastWindowClosed(False)
client = (0, 0, 3840, 2160)


class MockCamera:
    def __init__(self):
        self.frames = []

        def banner(index):
            mat = np.zeros((720, 1280, 3), np.uint8)
            chs = cv2.imread(str(PLUG / f"day_timer/templates/chs_{index}.png"))
            w = round(chs.shape[1] * 45 / chs.shape[0])
            mat[368:413, 640 - w // 2 : 640 - w // 2 + w] = cv2.resize(chs, (w, 45))
            return cv2.resize(mat, (3840, 2160))

        def sample(i):
            mat = np.zeros((2160, 3840, 3), np.uint8)
            mat[342:1827, 2181:3666] = cv2.resize(
                cv2.imread(str(ROOT / f"samples/{i}.jpg")), (1485, 1485)
            )
            return mat

        for img, count in [
            (banner(1), 6),
            (sample(235), 14),
            (banner(2), 6),
            (banner(3), 6),
            (banner(1), 7),
            (sample(12), 22),
        ]:
            self.frames.extend([img] * count)
        self.index = 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def grab(self, rect):
        x, y, r, b = rect
        assert (r - x) * (b - y) < 3840 * 2160 / 3
        frame = self.frames[self.index]
        self.index += 1
        return cv2.cvtColor(frame[y:b, x:r], cv2.COLOR_BGR2BGRA)

    def front(self):
        return client if self.index < len(self.frames) else None


mem = MockCamera()
aw.foreground = mem.front
aw.mss.MSS = lambda: mem
api = runpy.run_path(str(Path(__file__).with_name("atlas.pyw")))
api["Panel"].updateLive.__globals__["foreground"] = lambda: None
w = api["Panel"](q, True)
events = []


def record(data):
    if data:
        if data[4]:
            events.append((data[4], w.seed, w.run.day3, len(w.run.done)))
        if w.seed == 235 and not w.run.done:
            w.run.mark((41, 102), "测试", "手动跳过")
            w.cues.used.add((0, "intro"))
    elif events:
        q.quit()


w.scan.stream.connect(record)
QTimer.singleShot(23000, q.quit)
q.exec()
print("day signals", events, "final", w.seed, w.run.done, w.cues.used)
w.stop()
assert [v[0] for v in events] == [1, 2, 3, 1]
assert w.seed == 12 and w.run.day == 0 and not w.run.day3 and not w.run.done and not w.cues.used
print("Consecutive 4K expeditions OK")
