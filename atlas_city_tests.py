"""Offline checks for the fixed Noklateo encounters and the overlay."""

import os, runpy
from pathlib import Path
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QPainter, QImage
import cv2
from atlas_core import Reader, make_pins, NOKLATEO, ID
from atlas_view import draw_pins
from atlas_vision import ROOT

app = QApplication([])
api = runpy.run_path(str(Path(__file__).with_name("atlas.pyw")))
app.setStyle("Fusion")
app.setStyleSheet(api["STYLE"])
work = Path(os.getenv("WORKDIR", ROOT / "local"))
info = Reader().det.info
maps = 0
for pattern in info.patterns:
    pins = make_pins(info, pattern)
    fixed = [p for p in pins if p.landmark]
    assert len(fixed) == (9 if pattern.earth_shifting == 5 else 0)
    if pattern.earth_shifting == 5:
        assert [(p.pos, p.text) for p in fixed] == list(NOKLATEO)
        assert len({p.pos for p in fixed}) == 9
        maps += 1
    if pattern.id == 235:
        city = pins
print("Noklateo maps", maps, "other maps", len(info.patterns) - maps)
w = api["Panel"](app, True)
w.scan.suspend.set()
try:
    w.prefs.update(on=True, boss=True, route=False, density=0, size=100)
    rgb = cv2.cvtColor(
        cv2.resize(cv2.imread(str(ROOT / "samples/235.jpg")), (750, 750)), cv2.COLOR_BGR2RGB
    )
    w.cachemap((235, rgb))
    w.updateLive(("已定位", None, None, [(235, city)], 235))
    assert not w.city.isHidden()

    class Record(QPainter):
        def drawText(self, *args):
            labels.append(args[-1])
            return super().drawText(*args)

    for side in (480, 720, 990, 1485):
        for t in (ID, (2.35, -235, -805)):
            out = QImage(side, side, QImage.Format.Format_ARGB32)
            out.fill(0xFF10202A)
            labels = []
            p = Record(out)
            draw_pins(p, side, city, t, w.prefs, True)
            p.end()
            found = sum(s in {n for _, n in NOKLATEO} for s in labels)
            print(side, t[0], found)
            from collections import Counter

            assert not Counter(n for _, n in NOKLATEO) - Counter(labels), labels
    w.grab().scaledToWidth(920).save(str(work / "city36.png"))
    w.city.click()
    assert w.preview.t[0] == 2.35
    pic = w.preview.grab()
    a = min(pic.width(), pic.height())
    pic.copy((pic.width() - a) // 2, (pic.height() - a) // 2, a, a).scaledToWidth(720).save(
        str(work / "city36-zoom.png")
    )
    w.clear()
    assert w.city.isHidden() and w.preview.t == ID
finally:
    w.stop()
