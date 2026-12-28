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


def wide_hud(level, amount, shift=0, offset=0, shade=1.0):
    left = np.full((58, 80), 26, np.uint8)
    right = np.full((58, 248), 26, np.uint8)
    right[24 + offset : 51 + offset, 30 + shift : 57 + shift] = np.uint8(25 + _ICON * 160)
    for g, x, y, text in (
        (left, 41 - shift + 6 * (level >= 10), 29 + offset, str(level)),
        (right, 203 + shift, 35 + offset, str(amount)),
    ):
        for j, c in enumerate(text[::-1]):
            glyph = np.float32([int(k) for k in DIGITS[int(c)]]).reshape(17, 11)
            g[y - 9 : y + 10, x - j * 12 - 6 : x - j * 12 + 6] += np.uint8(
                cv2.resize(glyph, (12, 19)) * 22
            )
    return np.uint8(left * shade), np.uint8(right * shade)


# 4K: the digits are taller, sit higher and use a 12px advance after reduction.
for lv in range(1, 16):
    for value in (0, 1, 7, 60, 999, 1000, 3697, 3698, 6000, 6001, 10000, 123456, 9876543, 11111111):
        assert read(*wide_hud(lv, value)) == Wallet(lv, value), (lv, value)
for x, y, shade in ((-5, -2, 0.35), (4, 1, 0.8), (0, 0, 1)):
    for lv, value in ((1, 6000), (1, 5999), (2, 2302), (10, 7), (15, 1000)):
        assert read(*wide_hud(lv, value, x, y, shade)) == Wallet(lv, value)
print("4K 12px pitch, balance rollover, 1-8 digits and all levels passed")


for lv, amount in [(9, 9600), (12, 42000), (11, 1980), (7, 16127)]:
    for shift in (0, 15, -8):
        for light in (1.0, 0.25):
            pair = [
                cv2.warpAffine(
                    np.uint8(g * light),
                    np.float32([[1, 0, x], [0, 1, -6]]),
                    (g.shape[1], g.shape[0]),
                )
                for g, x in zip(fake_hud(lv, amount), (-shift, shift))
            ]
            assert read(*pair) == Wallet(lv, amount), (lv, amount, shift, light, read(*pair))
print("Shifted and low-brightness HUD checks passed")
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
        rolling = StableWallet()
        for lv, balance in [(1, 0), (1, 6000), (1, 6050), (2, 2352), (2, 162), (2, 7922)]:
            value = read(*wide_hud(lv, balance))
            t = time.monotonic()
            assert rolling.observe(value, t) is None
            w.show_wallet((client, t, None, "核对数字中"))
            assert w.wallet_hud.isVisible() and "核对" in w.wallet_hud.state.text
            stable = rolling.observe(value, t + 0.36)
            assert stable == Wallet(lv, balance)
            w.show_wallet((client, t, stable, "宽字距校准"))
            assert w.wallet_hud.state == stable and stable.text in w.wallet_status.text()
        w.show_wallet((client, time.monotonic(), None, "等待卢恩栏"))
        assert not w.wallet_hud.isVisible()
        w.show_wallet((client, time.monotonic(), a))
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
