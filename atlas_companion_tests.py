"""Local regression tests. Does not capture, play speech or modify preferences."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import runpy, time
import numpy as np
from PyQt6.QtWidgets import QApplication
from atlas_companion import Cues, Expedition, DayVotes, key_detour, night
from atlas_runes import Wallet
from atlas_core import Reader, Matches, make_pins, ID
from atlas_live import Run
from atlas_routes import collect, load_plans

q = QApplication([])
info = Reader().det.info
patterns = {p.id: p for p in info.patterns if p.nightlord < 8 and p.earth_shifting != 4}
plans = load_plans()
catalog = {p.id: (collect(info, p)[1], p.earth_shifting) for p in patterns.values()}
total = 0
for p in patterns.values():
    pins = make_pins(info, p)
    gaols = {pos for pos, c in p.constructions() if 600 <= c.pos_index % 2000 < 610}
    assert gaols == {a.pos for a in pins if a.feature == "监牢"}
    total += len(gaols)
    for d in (0, 1):
        origin = plans[str(p.id)][0]["days"][d][0]["xy"]
        key = key_detour(pins, origin, d)
        assert key and key.prison in gaols
        nxt = key_detour(pins, origin, d, {key.source})
        assert nxt and nxt.source != key.source
        assert key_detour(pins, origin, d, gaols) is None
assert total == 2200
print("360 layouts, 2200 gaols, both days and key alternatives passed")


def matches(ids):
    return Matches(
        info, [SimpleNamespace(pattern=patterns[n], score=200 - i * 60) for i, n in enumerate(ids)]
    )


m = matches([235, 239, 238])
pins = m[0][1]
r = Run()
r.bind(235, plans["235"], catalog[235], 0)
c = Cues()
lines = []
for d in (0, 1):
    epoch = d * 960
    r.setday(d, epoch, "横幅")
    for t in range(901):
        if d == 0 and t == 609:
            r.pos, r.last = (450, 500), epoch + t
        msg = c.poll(r, pins, epoch + t, True, True)
        if msg:
            lines.append((d, t, msg))
    assert not c.poll(r, pins, epoch + 901, True, True)
assert len(lines) == 6 and [l[1] for l in lines] == [5, 225, 615, 5, 225, 615], lines
assert "蚯蚓脸" in lines[0][2] and "龙人士兵" in lines[3][2]
assert "最近定位" in lines[2][2] and "集合点" not in lines[5][2]
for line in lines:
    print(line)
r.calibrate(-270, 1860)
assert not c.poll(r, pins, 1860, True, True)
c = Cues()
assert not c.poll(r, pins, 1860, False, True)
assert not c.poll(r, pins, 1860, True, False)
assert "缩圈" in c.poll(r, pins, 1861, True, True)
r.mode[1] = "估算"
assert not Cues().poll(r, pins, 1861, True, True)
v = DayVotes()
assert not v.see(3, 0) and v.see(3, 0.4) == 3
assert not v.see(1, 1) and not v.see(None, 1.4) and v.see(1, 1.8) == 1
assert not v.see(1, 2.1)
e = Expedition()
for t, lv in enumerate([6, 5, 1, 5, 6, 12, 1, 1, 12, 1, 1]):
    assert not e.observe(Wallet(lv, 0), t)
assert e.observe(Wallet(1, 0), 11)
assert not e.observe(Wallet(1, 0), 12)
print("Timers, voice triggers, stale location, game restart and false positives passed")

api = runpy.run_path(str(Path(__file__).with_name("atlas.pyw")))
w = api["Panel"](q, True)
w.scan.suspend.set()
try:
    w.prefs.update(wallet=True, voice=True, on=True, finder=True, route=False)
    w.setcatalog(catalog)
    now = time.monotonic()
    w.receive((now, None, None, None, 1, None))
    w.cachemap((now, np.zeros((750, 750, 3), np.uint8)))
    w.updateLive(("test", None, ID, m, now))
    assert w.confirmed and w.preview.detour
    first = w.preview.detour
    w.altkey.click()
    assert w.preview.detour.source != first.source
    w.action("finder")
    assert w.preview.detour is None
    w.action("finder")
    w.action("voice")
    assert not w.prefs["voice"]
    w.action("voice")
    w.receive((now, None, None, None, 2, None))
    w.run.starts[1] = now - 182
    w.cues.used.add((1, "intro"))
    target = w.run.pool[0]
    w.run.mark(target.xy, target.title, "手动跳过")
    w.action("next")
    assert not w.confirmed and w.run.day == 1 and w.run.elapsed(now) == 182
    w.confirm_choice()
    assert w.confirmed and w.seed == 239
    w.updateLive(("test", None, ID, matches([238, 235]), now + 1))
    assert w.run.day == 1 and w.run.elapsed(now) == 182 and (1, "intro") in w.cues.used
    w.action("next")
    assert target.xy in w.run.done
    w.receive((now, None, None, None, 3, None))
    w.receive((now, None, None, None, 1, None))
    assert w.preview.base.isNull() and not w.run.day3 and w.run.day == 0
    assert w.seed is None and not w.layer.pins and not w.run.done and not w.cues.used
    w.updateLive(("test", None, ID, m, now + 2))
    w.run.day3 = True
    w.updateLive(("test", None, ID, matches([12, 14, 13]), now + 3))
    assert w.seed == 12 and not w.run.day3
    with (
        patch.object(w, "save"),
        patch.object(w.wallet_hud, "display"),
        patch.dict(w.show_wallet.__globals__, foreground=lambda: (0, 0, 3840, 2160)),
    ):
        w.testing = False
        for offset, lv in [(-1, 12), (-0.8, 1), (-0.4, 1), (0, 1)]:
            w.show_wallet(((0, 0, 3840, 2160), time.monotonic() + offset, Wallet(lv, 0)))
        assert w.seed is None and w.scan.recheck.is_set() and w.preview.base.isNull()
        w.testing = True
    print(
        "Window reset, key toggle, candidate corrections, progress, consecutive runs and level fallback passed"
    )
finally:
    w.stop()
