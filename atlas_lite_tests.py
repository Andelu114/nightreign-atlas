"""Local gameplay readback budget and reduced-area recognition checks."""

from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtCore import Qt
from atlas_win import hud_roi, map_hint, area, map_pixels
from atlas_vision import ROOT, Battle, Banner, candidates, PLUG
import cv2, numpy as np


class Camera:
    def grab(self, rect):
        x, y, r, b = rect
        assert 0 <= x < r <= self.screen.shape[1] and 0 <= y < b <= self.screen.shape[0]
        assert (r - x) * (b - y) <= self.screen.shape[1] * self.screen.shape[0] * 0.27
        self.pixels.append((r - x) * (b - y))
        return self.screen[y:b, x:r]


cam = Camera()
for width in (1280, 1920, 2560, 3840):
    client = (0, 0, width, width * 9 // 16)
    cam.screen = np.zeros((client[3], width, 4), np.uint8)
    cam.pixels = []
    x, y, w = area(client)
    for f in (ROOT / "samples").glob("*.jpg"):
        cam.screen[y : y + w, x : x + w] = cv2.cvtColor(
            cv2.resize(cv2.imread(str(f)), (w, w)), cv2.COLOR_BGR2BGRA
        )
        h, wide = hud_roi(cam, client, Battle(), False)
        assert wide and map_hint(h), (width, f)
        assert len(candidates(map_pixels(cam, area(client)))) == 1, (width, f)
    cam.screen.fill(0)
    cam.pixels = []
    for day in (1, 2, 3):
        tile = cv2.imread(str(PLUG / f"day_timer/templates/chs_{day}.png"))
        w = round(tile.shape[1] * width / 1707)
        x, y = (width - w) // 2, round(368 * width / 1280)
        h = round(45 * width / 1280)
        cam.screen[y : y + h, x : x + w] = cv2.cvtColor(
            cv2.resize(tile, (w, h)), cv2.COLOR_BGR2BGRA
        )
        assert Banner().detect(hud_roi(cam, client, Battle(), False)[0]) == day
        cam.screen.fill(0)
    cam.pixels = []
    battle = Battle()
    t = 0
    events = []
    for w in list(range(610, 9, -16)) + [0] * 10:
        x, y, r, b = [round(v * width / 1280) for v in (325, 560, 325 + w, 567)]
        cam.screen[y:b, :, :] = 0
        cam.screen[y:b, x:r, :3] = [39, 65, 135]
        hud, wide = hud_roi(cam, client, battle, True)
        event = battle.read(hud, t)
        events.append(event)
        t += 0.18 if battle.anchor else 0.38
    assert events.count("empty") == 1
    print(width, "HUD test pixels, excluding map rechecks", sum(cam.pixels), "time", round(t, 2))
print("28 map samples, 12 banners and 4 synthetic fights OK")
