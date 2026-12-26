"""Offline regression cases for the native wallet and the independent help line."""

import time, runpy
from pathlib import Path
from unittest.mock import patch
import cv2
import numpy as np
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
from atlas_digits import DIGITS
from atlas_runes import COST, Wallet, StableWallet, _ICON, bounds, LEVEL_BOX, WALLET_BOX, read, crop
from atlas_tide import hud_rect, wallet_rect
import atlas_win


def fake_hud(level, runes):
    left = np.full((58, 80), 25, np.uint8)
    right = np.full((58, 248), 25, np.uint8)
    right[25:52, 31:58] = np.uint8(25 + _ICON * 160)
    for arr, x, y, text in [
        (left, 41 + 5.5 * (level >= 10), 33, str(level)),
        (right, 203, 40, str(runes)),
    ]:
        for j, c in enumerate(text[::-1]):
            px = round(x - j * 11.37)
            arr[y - 8 : y + 9, px - 5 : px + 6] = np.uint8(
                [int(d) * 21 + 25 for d in DIGITS[int(c)]]
            ).reshape(17, 11)
    return left, right


assert sum(COST) == 513116
for lv in range(1, 16):
    for have in (0, 123, 976, 2918, 31438, 60000, 123456, 2023033):
        result = read(*fake_hud(lv, have))
        assert result == Wallet(lv, have), (lv, have, result)
    if lv < 15:
        assert Wallet(lv, COST[lv] - 1).need == 1
        assert "够升级了" in Wallet(lv, COST[lv]).text
        assert "够升级了" in Wallet(lv, COST[lv] + 1).text
assert "满级" in Wallet(15, 0).text
assert Wallet(7, 31717).text.endswith("还差 420")
assert read(np.zeros((58, 80), np.uint8), np.zeros((58, 248), np.uint8)) is None
stable = StableWallet()
a, b = Wallet(7, 31717), Wallet(7, 33001)
for t, v, expect in [
    (0, a, None),
    (0.75, a, a),
    (1.5, b, None),
    (2.25, b, b),
    (3, None, None),
    (4, a, None),
    (10, a, None),
]:
    assert stable.observe(v, t) == expect
for width in [1280, 1920, 2560, 3840]:
    client = (0, 0, width, width * 9 // 16)
    for dpi in [1, 1.25, 1.5, 2]:
        logical = lambda rect: [round(v / dpi) for v in (*rect, rect[-1])]
        x, y, w, h = hud_rect(client, logical)
        a1, b1, c1, d1 = bounds(client, WALLET_BOX)
        x2, y2, w2, h2 = wallet_rect(client, logical)
        assert (x + w) * dpi < a1 and y2 * dpi >= d1 and (x2 + w2) * dpi <= width
print("120 numeric cases, all cost boundaries, stale data and 16 HUD geometries passed")

app = QApplication([])
api = runpy.run_path(str(Path(__file__).with_name("atlas.pyw")))
client = (-15000, -15000, 3840, 2160)
scope = api["Panel"].updateLive.__globals__
scope["foreground"] = lambda: client
atlas_win.foreground = lambda: None
w = api["Panel"](app, True)
try:
    with patch.object(w, "save"):
        w.testing = False
        w.prefs.update(on=True, route=False, timer=True, wallet=True, demand=False)
        w.refresh()
        assert w.scan.wallet.is_set()
        w.show_wallet((client, time.monotonic(), a))
        assert (
            w.wallet_hud.isVisible()
            and w.wallet_hud.windowFlags() & Qt.WindowType.WindowTransparentForInput
        )
        assert not w.wallet_hud.grab().isNull()
        w.action("timer")
        assert w.wallet_hud.isVisible()
        w.action("wallet")
        assert not w.wallet_hud.isVisible() and not w.scan.wallet.is_set()
        w.action("wallet")
        w.show_wallet((client, time.monotonic(), b))
        w.wallet_time -= 2
        w.check()
        assert not w.wallet_hud.isVisible()
        w.show_wallet((client, time.monotonic(), b))
        scope["foreground"] = lambda: None
        w.check()
        assert not w.wallet_hud.isVisible()
        w.capture_mode(1)
        assert not w.scan.wallet.is_set()
        w.capture_mode(0)
        assert w.scan.wallet.is_set()
        w.action("on")
        assert not w.scan.wallet.is_set()
        print("Wallet display, F4, F5, F6, focus loss, timeout and demand mode passed")
finally:
    w.stop()
