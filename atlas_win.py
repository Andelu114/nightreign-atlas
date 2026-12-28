"""Windows desktop capture and non-intercepting hotkeys. AGPL-3.0-only."""

import ctypes as ct
from ctypes import wintypes as w
import os, logging, time, threading
from PyQt6.QtCore import QThread, pyqtSignal, QAbstractNativeEventFilter, Qt
from PyQt6.QtGui import QGuiApplication
import numpy as np, cv2, mss
from atlas_core import Reader, make_pins, ID
import atlas_runes as runes
import atlas_hall as hall
from atlas_routes import collect
from atlas_vision import Banner, Battle, candidates
from atlas_companion import DayVotes

u = ct.WinDLL("user32", use_last_error=True)
u.GetForegroundWindow.restype = w.HWND
u.IsWindow.argtypes = [w.HWND]
u.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ct.c_int]
u.GetClientRect.argtypes = [w.HWND, ct.POINTER(w.RECT)]
u.ClientToScreen.argtypes = [w.HWND, ct.POINTER(w.POINT)]
u.SetWindowDisplayAffinity.argtypes = [w.HWND, w.DWORD]


def foreground():
    h = u.GetForegroundWindow()
    if not h:
        return None
    title = ct.create_unicode_buffer(256)
    u.GetWindowTextW(h, title, len(title))
    if title.value.strip().upper() != "ELDEN RING NIGHTREIGN":
        return None
    r = w.RECT()
    p = w.POINT(0, 0)
    if not u.GetClientRect(h, ct.byref(r)) or not u.ClientToScreen(h, ct.byref(p)):
        return None
    if r.right < 800 or r.bottom < 500:
        return None
    return (p.x, p.y, r.right, r.bottom)


def area(client):
    x, y, width, height = client
    k = min(width / 2560, height / 1440)
    return (round(x + width / 2 + 174 * k), round(y + height / 2 - 492 * k), round(990 * k))


def logical(region):
    # Windows screen origins remain in physical coordinates. Scale offsets per screen.
    x, y, n = region
    for sc in QGuiApplication.screens():
        b = sc.geometry()
        d = sc.devicePixelRatio()
        if (
            b.x() <= x + n / 2 < b.x() + b.width() * d
            and b.y() <= y + n / 2 < b.y() + b.height() * d
        ):
            k = round(n / d)
            return b.x() + round((x - b.x()) / d), b.y() + round((y - b.y()) / d), k, k
    return x, y, n, n


class Keys(QAbstractNativeEventFilter):
    def __init__(self, handler):
        super().__init__()
        self.handler = handler
        self.keys = {}

    def register(self, keys):
        self.close()
        bad = []
        for i, (name, combo) in enumerate(keys.items()):
            words = combo.split("+")
            code = 0x70 + int(words[-1][1:]) - 1
            mods = (
                0x4000
                | (2 if "Ctrl" in words else 0)
                | (4 if "Shift" in words else 0)
                | (1 if "Alt" in words else 0)
            )
            ident = 0x4950 + i
            if u.RegisterHotKey(None, ident, mods, code):
                self.keys[ident] = name
            else:
                bad.append(combo)
        return bad

    def close(self):
        for i in self.keys:
            u.UnregisterHotKey(None, i)
        self.keys.clear()

    def nativeEventFilter(self, kind, msg):
        if kind in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            e = w.MSG.from_address(int(msg))
            if e.message == 0x0312 and e.wParam in self.keys:
                self.handler(self.keys[e.wParam])
                return True, 0
        return False, 0


def hud_roi(camera, client, battle, initialized):
    # The common 720p reference space contains only the banner, left of the bar
    # and map medallion. Never request a full game frame.
    cx, cy, cw, ch = client
    scale = min(cw / 1280, ch / 720)
    ox = cx + (cw - 1280 * scale) / 2
    oy = cy + (ch - 720 * scale) / 2
    x0 = 155 if initialized else 516
    y0 = 356
    x1, y1 = 840, 670 if initialized else 610
    if battle.anchor is not None and battle.frames >= 3:
        # Follow the current bar only. Check the map again on the regular probe.
        if battle.frames % 3 != 0:
            y0 = 440 + battle.anchor[1] - 22
            y1 = y0 + 44
    rect = (
        round(ox + x0 * scale),
        round(oy + y0 * scale),
        round(ox + x1 * scale),
        round(oy + y1 * scale),
    )
    raw = np.asarray(camera.grab(rect))
    small = cv2.resize(raw, (x1 - x0, y1 - y0), interpolation=cv2.INTER_LINEAR)
    roi = np.zeros((720, 840, 3), np.uint8)
    cv2.cvtColor(small, cv2.COLOR_BGRA2RGB, dst=roi[y0:y1, x0:x1])
    return roi, y0 == 356


def map_hint(hud):
    # The nightlord token is fixed near the lower left of the map.
    # This is a cheap wake-up hint. The real map matcher always validates it.
    crop = hud[500:609, 727:836]
    gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
    if np.ptp(gray) < 38:
        return False
    gray = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX)
    rings = cv2.HoughCircles(
        gray, cv2.HOUGH_GRADIENT, 1, 20, param1=110, param2=21, minRadius=42, maxRadius=54
    )
    return rings is not None and any(abs(x - 54) < 9 and abs(y - 54) < 9 for x, y, r in rings[0])


def map_pixels(camera, reg):
    x, y, n = reg
    raw = np.asarray(camera.grab((x, y, x + n, y + n)))
    if n > 1040:
        raw = cv2.resize(raw, (990, 990), interpolation=cv2.INTER_LINEAR)
    return cv2.cvtColor(raw, cv2.COLOR_BGRA2RGB)


class ViewButton:
    """Read-only Xbox View polling. Probe missing controller slots infrequently."""

    def __init__(self):
        self.slots = []
        self.next = 0
        self.held = False
        self.state = (ct.c_ushort * 8)()
        try:
            self.poll = ct.WinDLL("xinput1_4").XInputGetState
            self.poll.argtypes = [w.DWORD, ct.c_void_p]
            self.poll.restype = w.DWORD
        except (OSError, AttributeError):
            self.poll = None

    def pressed(self, now):
        down = False
        if self.poll:
            probe = now >= self.next
            slots = range(4) if probe else self.slots
            if probe:
                self.next = now + 4
            live = []
            for idx in slots:
                if self.poll(idx, ct.byref(self.state)) == 0:
                    live.append(idx)
                    down |= bool(self.state[2] & 0x0020)
            self.slots = live
        new = down and not self.held
        self.held = down
        return new


class Scan(QThread):
    presence = pyqtSignal(object)
    balance = pyqtSignal(object)
    stream = pyqtSignal(object)
    scenes = pyqtSignal(object)
    data = pyqtSignal(object)
    matched = pyqtSignal(object)
    example = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self.recheck = threading.Event()
        self.paused = threading.Event()
        self.suspend = threading.Event()
        self.inflight = threading.Event()
        self.demand = threading.Event()
        self.wake = threading.Event()
        self.routing = threading.Event()
        self.wallet = threading.Event()
        self.heartbeat = time.monotonic()
        self.ready = False
        self.monitor_hall = True

    def run(self):
        try:
            reader = Reader()
            catalog = {}
            try:
                for p in reader.det.info.patterns:
                    if p.nightlord < 8 and p.earth_shifting != 4:
                        catalog[p.id] = (collect(reader.det.info, p)[1], p.earth_shifting)
            except Exception:
                logging.exception("Partial route catalog, map scanning remains available")
            self.ready = True
            self.scenes.emit(catalog)
            table = hall.Roundtable()
            banner = Banner()
            battle = Battle()
            votes = DayVotes()
            last_banner = last_spot = last_map = -100.0
            pad = ViewButton()
            until = 0.0
            routing = False
            quiet = False
            active = False
            last_probe = -100.0
            old = None
            last_match = None
            wallet_filter = runes.StableWallet()
            next_wallet = -100
            wallet_error = -100
            wallet_summary = -100
            samples = confirmed = 0
            status = "waiting"
            while not self.isInterruptionRequested():
                try:
                    with mss.MSS() as camera:
                        while not self.isInterruptionRequested():
                            self.heartbeat = time.monotonic()
                            if routing != self.routing.is_set():
                                routing = self.routing.is_set()
                                battle = Battle()
                            if self.recheck.is_set():
                                self.recheck.clear()
                                if table.inside:
                                    self.presence.emit((time.monotonic(), False))
                                table = hall.Roundtable()
                                self.wake.set()
                                active = False
                                last_probe = -100.0
                                reader.reset()
                                wallet_filter = runes.StableWallet()
                                next_wallet = -100
                                self.balance.emit(None)
                                votes.prev = None
                                battle = Battle()
                                break
                            client = foreground()
                            if not client or self.paused.is_set() or self.suspend.is_set():
                                had_focus = old is not None
                                if had_focus:
                                    table.interrupt()
                                    wallet_filter = runes.StableWallet()
                                    self.balance.emit(None)
                                    if reader.tracker and reader.closed is None:
                                        reader.closed = time.monotonic()
                                    battle = Battle()
                                    votes.prev = None
                                    self.stream.emit(None)
                                    self.data.emit(("等待游戏前台", None, None, [], None))
                                old = None
                                until = 0.0
                                quiet = False
                                active = False
                                last_probe = -100.0
                                self.msleep(200)
                                if had_focus:
                                    # Re-open capture handles after focus, sleep or display changes.
                                    break
                                continue
                            reg = area(client)
                            if old is not None and old != reg:
                                reader.reset()
                                wallet_filter = runes.StableWallet()
                                self.balance.emit(None)
                            old = reg
                            x, y, n = reg
                            tic = time.monotonic()
                            demand = self.demand.is_set()
                            # Demand mode never samples outside View. While the Murk
                            # counter is visible we need only this small wake-up probe.
                            if demand and table.inside:
                                table = hall.Roundtable()
                                self.presence.emit((tic, False))
                            if self.monitor_hall and not demand:
                                if tic >= table.next:
                                    counter = runes.crop(camera, client, hall.BOX)
                                    if foreground() != client:
                                        table.interrupt()
                                        continue
                                    if table.see(hall.at_table(counter), tic):
                                        if table.inside:
                                            reader.reset()
                                            votes = DayVotes()
                                            battle = Battle()
                                            wallet_filter = runes.StableWallet()
                                            active = quiet = False
                                            until = 0.0
                                            last_probe = last_banner = next_wallet = -100.
                                            last_match = None
                                            self.wake.clear()
                                        self.presence.emit((tic, table.inside))
                                if table.inside:
                                    self.msleep(max(20, min(190, int(1000 * (table.next - tic)))))
                                    continue
                            # In continuous mode read the two wallet HUD rectangles.
                            # Reset across disabled periods; never confirm a pre-pause value.
                            if demand or not self.wallet.is_set():
                                if next_wallet != -100:
                                    next_wallet = -100
                                    wallet_filter = runes.StableWallet()
                            # Demand mode must never sample the game while waiting for View.
                            if not demand and self.wallet.is_set() and tic >= next_wallet:
                                next_wallet = tic + 0.36
                                try:
                                    left = runes.crop(camera, client, runes.LEVEL_BOX)
                                    right = runes.crop(camera, client, runes.WALLET_BOX)
                                    if foreground() != client:
                                        wallet_filter = runes.StableWallet()
                                        self.balance.emit(None)
                                        continue
                                    raw, status = runes.read_status(left, right)
                                    value = wallet_filter.observe(raw, tic)
                                    if raw and table.pending is None:
                                        # Confirmed expedition HUD makes an extra grab unnecessary.
                                        table.next = tic + 0.70
                                    if raw and not value:
                                        status = "核对数字中"
                                    samples += 1
                                    confirmed += int(value is not None)
                                    if tic - wallet_summary >= 60:
                                        if wallet_summary > 0:
                                            logging.warning(
                                                "Wallet HUD %dx%d stable=%d/%d status=%s",
                                                client[2],
                                                client[3],
                                                confirmed,
                                                samples,
                                                status,
                                            )
                                        wallet_summary = tic
                                        samples = confirmed = 0
                                    self.balance.emit((client, tic, value, status))
                                except Exception:
                                    if tic - wallet_error > 60:
                                        logging.exception("Wallet read failed")
                                        wallet_error = tic
                                    self.balance.emit(None)
                                    wallet_filter = runes.StableWallet()
                                    next_wallet = tic + 3
                            if demand:
                                pressed = pad.pressed(tic)
                                if self.wake.is_set() or (pressed and not active):
                                    until = tic + 2.6
                                self.wake.clear()
                                if not active and tic > until:
                                    if not quiet:
                                        self.data.emit(
                                            (
                                                "仅开图识别 · 等待 View",
                                                reg,
                                                None,
                                                reader.options,
                                                reader.born,
                                            )
                                        )
                                        quiet = True
                                        battle = Battle()
                                        votes.prev = None
                                    self.msleep(34)
                                    continue
                                active = True
                            else:
                                if self.wake.is_set():
                                    until = tic + 2.6
                                self.wake.clear()
                                if tic < until:
                                    active = True
                            quiet = False
                            t = day = event = rgb = None
                            hud = None
                            if not active:
                                hud, wide = hud_roi(
                                    camera, client, battle, routing and bool(reader.options)
                                )
                                if foreground() != client:
                                    continue
                                if wide and tic - last_banner > 0.26:
                                    last_banner = tic
                                    hit = banner.detect(hud)
                                    if votes.see(hit, tic):
                                        day = hit
                                        if day == 1:
                                            reader.reset()
                                            wallet_filter = runes.StableWallet()
                                            battle = Battle()

                                # A periodic fallback also wakes on a zoomed map or a dim HUD.
                                if wide and (map_hint(hud) or tic - last_probe > 1.65):
                                    active = True
                            if active:
                                last_probe = tic
                                rgb = map_pixels(camera, reg)
                                if foreground() != client:
                                    continue
                                t = reader.read(rgb, tic)
                                active = bool(
                                    t or reader.since is not None and tic - reader.since < 2.5
                                )
                            if demand:
                                active = bool(t)
                                if t:
                                    until = 0
                            if routing and not t and hud is not None and reader.options:
                                event = battle.read(hud, tic)
                            spots = None
                            if t and tic - last_spot > 0.17:
                                spots = candidates(rgb)
                                last_spot = tic
                            if t and tic - battle.last > 2.3:
                                battle = Battle()
                            current = None
                            if t == ID and tic - last_map > 0.65:
                                current = cv2.resize(rgb, (750, 750), interpolation=cv2.INTER_AREA)
                                last_map = tic
                            if foreground() != client:
                                continue
                            # Never display an old capture after a slow CNN run or alt-tab.
                            # Discard late drawing transforms, not the observation itself.
                            # A slow capture must not permanently starve the tactical map.
                            overlay_t = t if time.monotonic() - tic <= 0.45 else None
                            if (
                                rgb is not None
                                and t == ID
                                and reader.born
                                and reader.born != last_match
                            ):
                                last_match = reader.born
                                self.matched.emit(
                                    (
                                        reader.born,
                                        cv2.resize(rgb, (750, 750), interpolation=cv2.INTER_AREA),
                                    )
                                )
                                logging.warning("Map lock %s", [i for i, _ in reader.options])
                            self.data.emit(
                                (reader.state, reg, overlay_t, reader.options, reader.born)
                            )
                            if not self.inflight.is_set() or day or event == "empty":
                                self.inflight.set()
                                self.stream.emit((tic, t, spots, event, day, current))
                            delay = (
                                0.135
                                if active
                                else 0.22
                                if demand
                                else 0.18
                                if battle.anchor
                                else 0.38
                            )
                            self.msleep(max(12, int(1000 * (delay - (time.monotonic() - tic)))))
                except Exception:
                    logging.exception("Capture or registration failure")
                    self.data.emit(("采集失败 · 正在重试", None, None, [], None))
                    reader.reset()
                    active = False
                    battle = Battle()
                    self.stream.emit(None)
                    self.msleep(1800)
        except Exception:
            logging.exception("Engine startup failed")
            self.data.emit(("载入失败 · 请查看日志", None, None, [], None))
