"""Exercise saved route data, preview and overlay locally, without the game."""

import sys, os, runpy, json, math
from pathlib import Path
from atlas_routes import load_plans, collect, LIMIT, LORDS
from atlas_core import Reader, make_pins, ID
from atlas_duo import details
from atlas_view import draw_pins, Layer
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPainter

app = QApplication([])
plans = load_plans()
info = Reader().det.info
work = Path(os.environ.get("WORKDIR", Path(__file__).resolve().parent / "local"))
seeds = {str(p.id): p for p in info.patterns if p.nightlord < 8 and p.earth_shifting != 4}
assert set(seeds) == set(plans)
canvas = QImage(800, 570, QImage.Format.Format_ARGB32)
prefs = dict(
    on=True,
    route=True,
    key=False,
    details=True,
    day=0,
    size=100,
    density=0,
    opacity=93,
    night=True,
    heal=True,
    site=True,
    boss=True,
)
count = 0
for seed, p in seeds.items():
    origin, targets = collect(info, p)
    pins = make_pins(info, p)
    for key, plan in enumerate(plans[seed]):
        assert plan, seed
        assert (plan["lord"], plan["weak"]) == LORDS[p.nightlord]
        a, b = plan["days"]
        assert tuple(a[0]["xy"]) == origin.xy
        assert a[-1]["xy"] == b[0]["xy"]
        seen = set()
        assert sum(s["kind"] == "gaol" for d in (a, b) for s in d) <= key
        for day, d in enumerate([a, b]):
            assert tuple(d[-1]["xy"]) == getattr(p, f"day{day + 1}_pos")
            assert d[-1]["seconds"] <= LIMIT[day]
            assert len(d) <= 10
            for left, right in zip(d, d[1:]):
                assert left["seconds"] + right["travel"] + right["stay"] == right["seconds"]
            for s in d[1:-1]:
                tag = tuple(s["xy"])
                assert tag not in seen, (seed, tag)
                seen.add(tag)
            prefs.update(day=day, key=bool(key))
            canvas.fill(Qt.GlobalColor.transparent)
            painter = QPainter(canvas)
            details(painter, 280, 560, plan, prefs)
            painter.translate(282, 0)
            assert draw_pins(painter, 510, pins, ID, prefs, False, plan) > 0
            painter.end()
            count += 1
print("Days rendered", count)
g = runpy.run_path(str(Path(__file__).with_name("atlas.pyw")))
panel = g["Panel"](app, True)
try:
    panel.scan.suspend.set()
    panel.setcatalog({p.id: (collect(info, p)[1], p.earth_shifting) for p in seeds.values()})
    assert not panel.bad, panel.bad
    panel.prefs.update(route=True, details=False, day=0, key=False)
    panel.refresh()
    # Feed our own Qt filter the same WM_HOTKEY payloads received during gameplay.
    import ctypes, ctypes.wintypes as wt

    def shortcut(name):
        msg = wt.MSG()
        msg.message = 0x0312
        msg.wParam = next(k for k, v in panel.hot.keys.items() if v == name)
        assert panel.hot.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg)) == (
            True,
            0,
        )

    # Keep playback in memory. The test layer stays off screen.
    for seed in ("12", "187", "235", "273"):
        p = seeds[seed]
        pins = make_pins(info, p)
        import cv2

        sample = Path(__file__).resolve().parent / "samples" / (seed + ".jpg")
        rgb = cv2.cvtColor(cv2.resize(cv2.imread(str(sample)), (750, 750)), cv2.COLOR_BGR2RGB)
        panel.cachemap((p.id, rgb))
        panel.updateLive(("Test", None, None, [(p.id, pins)], p.id))
        assert not panel.preview.base.isNull()
        assert panel.layer.plan == plans[seed][0] and panel.prefs["day"] == 0
        shortcut("details")
        assert panel.prefs["details"]
        layer = panel.layer
        layer.pins = pins
        layer.resize(1100, 800)
        for day in (0, 1):
            if day:
                shortcut("day")
            assert panel.prefs["day"] == day
            for t in [ID, (2, -370, -395), (5, -1350, -1540)]:
                layer.t = t
                im = layer.grab().toImage()
                assert not im.isNull()
                if seed == "12" and t == ID:
                    out = QImage(1375, 1000, QImage.Format.Format_ARGB32)
                    out.fill(0xFF101820)
                    paint = QPainter(out)
                    paint.drawPixmap(375, 0, 1000, 1000, panel.preview.base)
                    im.setDevicePixelRatio(1.0)
                    paint.drawImage(
                        0,
                        0,
                        im.scaled(
                            1375,
                            1000,
                            Qt.AspectRatioMode.IgnoreAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        ),
                    )
                    paint.end()
                    out.save(str(work / f"day{day + 1}.png"))
                    im.scaledToWidth(1100, Qt.TransformationMode.SmoothTransformation).save(
                        str(work / f"layer{day}.png")
                    )
        shortcut("details")
        shortcut("key")
        assert panel.layer.plan == plans[seed][1]
        shortcut("route")
        assert not panel.prefs["route"]
        shortcut("route")
        shortcut("on")
        assert panel.scan.paused.is_set()
        shortcut("on")
        assert not panel.scan.paused.is_set()
    panel.updateLive(("Test", None, None, [(9999, ())], 9999))
    assert panel.layer.plan is None and panel.guide.plan is None
    print("All shortcuts registered. Layer, day, key, pause and fallback OK")
finally:
    panel.stop()
