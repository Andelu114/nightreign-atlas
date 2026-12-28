"""Regression tests for long sessions and disabled or stalled routes, using local samples."""

import sys, os, time, runpy, logging, threading
from pathlib import Path
from unittest.mock import patch
import cv2, numpy as np
import atlas_win, atlas_live
from atlas_core import Reader, ID
from atlas_vision import ROOT, candidates
from PyQt6.QtWidgets import QApplication


def sample(seed):
    return cv2.resize(cv2.imread(str(ROOT / f"samples/{seed}.jpg")), (990, 990))[:, :, ::-1].copy()


r = Reader()
a = sample(12)
black = np.zeros_like(a)
for i in range(6):
    t = r.read(cv2.convertScaleAbs(a, alpha=0.92 if i % 2 else 1), 10 + i * 0.16)
assert t == ID and r.options[0][0] == 12
born = r.born
for i in range(60):
    now = 12 + 45 * i
    assert r.read(black, now) is None
    for z in range(4):
        assert r.read(cv2.convertScaleAbs(a, alpha=0.92 if z % 2 else 1), now + 40 + z * 0.2) == ID
    assert r.born == born
print("60 reopen cycles / 45 simulated minutes: OK", flush=True)
assert r.read(black, 2900) is None
assert r.read(sample(16), 3000) is None
assert r.read(sample(16), 3001) == ID and r.options[0][0] == 16
print("Different seed on similar terrain OK", flush=True)
assert r.read(black, 3002) is None
assert r.read(sample(235), 3009) is None
assert r.read(sample(235), 3010) == ID and r.options[0][0] == 235
print("Fast restart with no visible day banner: rechecked the map", flush=True)
app = QApplication([])
api = runpy.run_path(str(Path(__file__).with_name("atlas.pyw")))
app.setStyle("Fusion")
app.setStyleSheet(api["STYLE"])
atlas_win.foreground = lambda: None
api["Panel"].updateLive.__globals__["foreground"] = lambda: None
w = api["Panel"](app, True)
out = Path(os.environ.get("WORKDIR", ROOT / "local"))


def ready():
    for i in range(300):
        app.processEvents()
        if w.scan.ready and w.catalog:
            return
        time.sleep(0.01)
    raise AssertionError("scan startup")


try:
    ready()
    w.bad = []
    w.change("route", False)
    w.resize(1200, 930)
    w.color.setCurrentText("自动")
    rgb = cv2.resize(a, (750, 750))
    r.reset()
    r.read(a, 5)
    r.read(a, 6)
    now = time.monotonic()
    w.cachemap((now, rgb))
    w.updateLive(("已定位", None, ID, r.options, now))
    spots = candidates(a)
    with patch.object(
        atlas_live, "replan", side_effect=AssertionError("must not search")
    ) as search:
        for day in (None, 2):
            for i in range(10):
                w.receive((time.monotonic(), ID, spots, "empty", day if i == 0 else None, rgb))
        for btn in ("details", "day", "key", "skip", "undo", "day"):
            w.action(btn)
        for i in range(2):
            w.receive((time.monotonic(), ID, spots, None, None, rgb))
        assert w.run.pos and w.run.day == 1 and not w.run.done
        assert not w.prefs["route"] and not w.scan.routing.is_set() and w.routebox.isHidden()
        assert w.preview.plan is w.guide.plan is w.layer.plan is w.run.plan is w.job is None
        assert w.preview.pins and w.preview.player and not search.called
    w.grab().scaledToWidth(950).save(str(out / "off33.png"))
    w.route_toggle.click()
    for i in range(50):
        time.sleep(0.01)
        w.tick()
        if w.layer.plan:
            break
    assert w.layer.plan and w.scan.routing.is_set() and not w.routebox.isHidden()
    w.grab().scaledToWidth(950).save(str(out / "on33.png"))
    pause = threading.Event()

    def stall(*args, **kwargs):
        pause.wait(5)
        raise RuntimeError("simulated route failure")

    with patch.object(atlas_live, "replan", side_effect=stall):
        w.correct(30)
        job = w.job
        assert job and not job.result.done()
        pos = w.run.pos
        changed = [(1, pos[0] + 9, pos[1], w.run.lock, 0)]
        for _ in range(5):
            w.receive((time.monotonic(), ID, changed, None, None, rgb))
        assert w.preview.player[0] == pos[0] + 9 and not job.result.done()
        w.action("route")
        assert job.cancel.is_set() and not w.layer.plan
        w.action("route")
        w.job.started -= 4
        with patch.object(logging, "exception") as err:
            w.tick()
            assert err.called and not w.prefs["route"] and w.route_error and w.job is None
        pause.set()
        w.tick()
        assert not w.layer.plan and w.preview.player
    print(
        "F7 OFF: no route, no exclusions, day change and positions OK. Stalled route: new positions, cancellation and timeout OK",
        flush=True,
    )
    old = w.scan
    old.requestInterruption()
    assert old.wait(2000)
    w.watch_scan(time.monotonic())
    assert w.scan is not old
    ready()
    assert not w.scan.routing.is_set()
    w.action("again")
    assert not w.run.lock
    w.plans = {}
    w.begin()
    w.cachemap((now, rgb))
    w.updateLive(("已定位", None, ID, r.options, now))
    for _ in range(3):
        w.receive((time.monotonic(), ID, spots, None, None, rgb))
    assert w.preview.player and w.preview.pins and not w.run.plan
    print("Scanner restart, recheck, no route database: OK")
finally:
    w.stop()
