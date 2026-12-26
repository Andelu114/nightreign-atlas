"""Phase 3 replay suite. Uses the installed samples, plus optional upstream test data in WORKDIR."""

from pathlib import Path
import time, os, runpy, math
import cv2, numpy as np
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
from atlas_core import Reader, ID, make_pins
from atlas_routes import load_plans, collect, LIMIT
from atlas_live import Run
from atlas_vision import candidates, choose, Banner, Battle, bar, PLUG, ROOT

out = Path(os.environ.get("WORKDIR", ROOT / "local"))
tests = out / "upstream/tests/data"


def load(pic):
    return cv2.cvtColor(cv2.imread(str(pic)), cv2.COLOR_BGR2RGB)


cases = {
    "3": (422, 245),
    "16": (490, 188),
    "12": (148, 400),
    "235": (412, 346),
    "273": (352, 229),
    "187": (544, 596),
    "262": (418, 130),
    "1088": (64, 480),
    "1126-1176_hide": (426, 516),
    "1137": (414, 474),
    "1137_2": (414, 474),
    "1158": (390, 670),
    "1187": (352, 712),
    "251_hide": (610, 404),
    "207_hide": None,
}
count = 0
for f, xy in cases.items():
    pic = (tests / "map_detect" if tests.exists() else ROOT / "samples") / (f + ".jpg")
    if not pic.exists():
        continue
    hits = candidates(load(pic))
    count += 1
    if xy is None:
        assert not hits
    else:
        assert len(hits) == 1 and math.dist(xy, hits[0][1:3]) < 7, (f, hits)
assert count >= 7
assert not candidates(np.zeros((900, 900, 3), np.uint8))
print("Map token frames", count)
# Verify zoom inversion with fixed-size markers plus ambiguity handling.
im = cv2.resize(load(ROOT / "samples/3.jpg"), (750, 750))
for z in [1.25, 2, 3, 5]:
    src = cv2.warpAffine(im, np.float32([[z, 0, 360 - 422 * z], [0, z, 400 - 244 * z]]), (750, 750))
    src[355:445, 315:405] = im[199:289, 377:467]
    hits = candidates(src)
    assert hits, (z, hits)
    assert (
        math.dist(choose(hits, (z, 360 - 422 * z, 400 - 244 * z), "自动", None)[0], (422, 244)) < 4
    )
multi = [(0.9, 100, 200, "红", 20), (0.8, 240, 330, "蓝", 30)]
assert choose(multi, ID, "自动", None) is None
assert choose(multi, ID, "红", None)[0] == (100, 200)
banner = Banner()
assert banner.detect(cv2.resize(load(PLUG / "day_timer/tutorial/3.jpg"), (1280, 720))) == 1
for day in (1, 2, 3):
    pic = load(PLUG / f"day_timer/templates/chs_{day}.png")
    bannerframe = np.zeros((720, 1280, 3), np.uint8)
    w = round(pic.shape[1] * 0.75)
    bannerframe[368:413, 640 - w // 2 : 640 - w // 2 + w] = cv2.resize(pic, (w, 45))
    assert banner.detect(bannerframe) == day
if tests.exists():
    for f in ["game", "game2"]:
        a = load(tests / f"entertainment/self_down/{f}.png")
        sample = np.zeros((720, 1280, 3), np.uint8)
        x = 256 if f == "game" else 197
        sample[640 - len(a) // 2 : 640, x : x + 768] = cv2.resize(a, (768, len(a) // 2))
        assert bar(sample, (227, 91) if f == "game" else (228, 153))


# Synthetic fight sequences, including withdrawal with a partially depleted bar.
def fight(widths):
    tracker = Battle()
    events = []
    for i, w in enumerate(widths + [0] * 12):
        a = np.zeros((720, 1280, 3), np.uint8)
        a[560:567, 325 : 325 + w] = [135, 65, 39]
        events.append(tracker.read(a, i * 0.15))
    return events


assert "empty" not in fight([610, 530, 510, 440, 370, 360, 300] * 4)
assert fight(list(range(610, 10, -20))).count("empty") == 1
print("Zoom, colour lock, day banners, bar and retreat OK")
app = QApplication([])
r = Reader()
plans = load_plans()
catalog = {
    p.id: (collect(r.det.info, p)[1], p.earth_shifting)
    for p in r.det.info.patterns
    if str(p.id) in plans
}
count = 0
for seed, cat in catalog.items():
    s = Run()
    s.bind(seed, plans[str(seed)], cat, 0)
    for day in [0, 1]:
        s.setday(day, 0)
        for sec in (60, 360, 650):
            s.pos = tuple(s.base["days"][day][0]["xy"])
            plan = s.refresh(sec, True)
            d = plan["days"][day]
            assert d[-1]["xy"] == s.base["days"][day][-1]["xy"]
            assert len(d) == 2 or d[-1]["seconds"] + sec <= LIMIT[day]
            assert not any(q["kind"] == "gaol" for q in d)
            assert not any(tuple(q["xy"]) in s.done for q in d[1:-1])
            if len(d) > 2:
                s.skip()
            if sec == 650:
                assert len(d) == 2
            count += 1
print("Route transitions", count)
s = Run()
s.bind(12, plans["12"], catalog[12], 100)
wolf = next(s for s in s.pool if s.title == "红狼")
hit = [(0.89, *wolf.xy, "蓝", 20)]
for t in (150, 150.3, 150.6):
    s.point(hit, ID, t)
assert not s.done
s.combat("empty", 178)
assert not s.done and s.pending
for t in (181, 181.3):
    s.point(hit, ID, t)
assert wolf.xy in s.done
assert wolf.xy not in [tuple(q["xy"]) for q in s.refresh(182)["days"][0][1:-1]]
s.undo()
assert not s.done
s.combat("empty", 183)
assert wolf.xy in s.done
s.setday(1, 200, "横幅")
assert wolf.xy in s.done and s.elapsed(220) == 20 and not s.pos
s.resetpos()
print("Pass-by, low HP disappearance, post-fight fix, undo, day change OK")
g = runpy.run_path(str(Path(__file__).with_name("atlas.pyw")))
app.setStyle("Fusion")
app.setStyleSheet(g["STYLE"])
panel = g["Panel"](app, True)
try:
    panel.change("route", True)
    panel.resize(1209, 954)
    panel.scan.suspend.set()
    panel.setcatalog(catalog)
    now = time.monotonic()
    pic = load(ROOT / "samples/12.jpg")
    rgb = cv2.resize(pic, (750, 750))
    panel.receive((now - 0.7, None, None, None, 1, None))
    p = next(p for p in r.det.info.patterns if p.id == 12)
    pins = make_pins(r.det.info, p)
    panel.cachemap((now, rgb))
    panel.updateLive(("已定位", None, ID, [(12, pins)], now))
    for t in (now - 0.32, now):
        panel.receive((t, ID, candidates(pic), None, None, rgb))
    for i in range(100):
        panel.tick()
        if panel.layer.plan and panel.layer.plan.get("live"):
            break
        time.sleep(0.01)
    assert panel.run.pos and panel.layer.plan.get("live")
    assert not hasattr(panel, "mirror") and not hasattr(panel, "video")
    assert "mirror" not in panel.keys and panel.mapbox.isHidden() == False
    assert panel.preview.player and panel.preview.base.width() == 750
    panel.grab().scaledToWidth(1209, Qt.TransformationMode.SmoothTransformation).save(
        str(out / "display32.png")
    )
    panel.action("skip")
    assert panel.run.done
    panel.action("undo")
    assert not panel.run.done
    panel.correct(30)
    assert 30 <= panel.run.elapsed(time.monotonic()) < 36
    panel.receive((now, None, None, None, 2, None))
    assert panel.run.day == panel.prefs["day"] == 1
    panel.action("day")
    assert panel.run.day == 0
    panel.action("on")
    assert panel.scan.paused.is_set()
    panel.action("on")
    panel.begin()
    assert panel.seed is None and not panel.run.done and not panel.preview.player
    print("UI OK, unavailable hotkeys", panel.bad)
finally:
    panel.stop()
