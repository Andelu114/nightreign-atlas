"""Local pixel-only observations for Atlas 3.0. AGPL-3.0-only."""

import cv2, numpy as np, math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLUG = ROOT / "src/nightreign_overlay/plugins"


# The player token has concentric white rims and a radial pointer. Work in normalised HUD pixels.
def annulus(rad):
    y, x = np.mgrid[-18:19, -18:19]
    d = np.hypot(x, y) / rad
    return (
        np.exp(-(((d - 1) / 0.08) ** 2))
        + 0.8 * np.exp(-(((d - 0.63) / 0.085) ** 2))
        - 0.28 * np.exp(-(((d - 0.82) / 0.12) ** 2))
    ).astype("float32")


RINGS = [annulus(r) for r in (12.5, 13.5, 14.5)]
angles = np.arange(120) * math.pi / 60
DX, DY = [(u[:, None] * np.arange(43)).astype("float32") for u in (np.cos(angles), np.sin(angles))]


def candidates(rgb, debug=False):
    small = cv2.resize(rgb, (375, 375), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY).astype("float32")
    response = np.maximum.reduce([cv2.matchTemplate(gray, k, cv2.TM_CCOEFF_NORMED) for k in RINGS])
    spots = np.argwhere(
        (response == cv2.dilate(response, np.ones((15, 15), np.uint8))) & (response > 0.19)
    )
    if not len(spots):
        return []
    large = cv2.resize(rgb, (750, 750), interpolation=cv2.INTER_AREA)
    out = []
    for j, i in sorted(spots, key=lambda p: -response[tuple(p)])[:9]:
        x, y = int(i * 2 + 36), int(j * 2 + 36)
        if x < 150 and y > 600:
            continue
        strip = cv2.remap(large, DX + x, DY + y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        gray = cv2.cvtColor(strip, cv2.COLOR_RGB2GRAY).astype(float)
        inner = gray[:, 14:20].max(1)
        rim = gray[:, 23:30].max(1)
        middle = gray[:, 20:24].min(1)
        double = np.minimum(inner, rim) - middle
        tip = gray[:, 21:33].mean(1)
        tip = tip + np.roll(tip, 1) * 0.5 + np.roll(tip, -1) * 0.5
        peak = tip - tip.mean()
        score = float(response[j, i])
        k = int(peak.argmax())
        hsv = cv2.cvtColor(strip[:, 6:26], cv2.COLOR_RGB2HSV)
        hue = hsv[:, :, 0]
        sat = hsv[:, :, 1]
        counts = [
            np.mean(mask & (sat > 57))
            for mask in (
                (hue > 87) & (hue < 125),
                (hue > 28) & (hue < 85),
                (hue < 10) | (hue > 166),
            )
        ]
        color = ("蓝", "绿", "红")[int(np.argmax(counts))] if max(counts) > 0.21 else "灰"
        quality = float(np.mean(double > 14))
        if debug:
            print(
                x,
                y,
                color,
                round(score, 2),
                round(quality, 2),
                int(peak.max()),
                int(tip.max() / 2),
                round(max(counts), 2),
            )
        if (
            quality > 0.78
            and score > (0.315 if color == "灰" else 0.265)
            and peak.max() > (47 if quality > 0.91 and score > 0.33 else 74)
            and tip.max() > 290
        ):
            out.append(
                (round(score + 0.3 * quality + 0.001 * float(peak.max()), 3), x, y, color, k * 3)
            )
    return sorted(out, reverse=True)


def choose(spots, t, which, locked):
    if not t:
        return None
    wanted = which if which != "自动" else locked
    valid = [s for s in spots if not wanted or s[3] == wanted]
    if len(valid) != 1:
        return None
    _, x, y, col, _ = valid[0]
    z, dx, dy = t
    pos = (round((x - dx) / z), round((y - dy) / z))
    if min(pos) < 0 or max(pos) > 750:
        return None
    return pos, col


def white(rgb):
    return cv2.inRange(cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV), (0, 0, 187), (179, 95, 255))


class Banner:
    """Match Chinese day banners against the bundled day_timer assets."""

    def __init__(self):
        self.templates = []
        for day in range(1, 4):
            a = cv2.imread(str(PLUG / f"day_timer/templates/chs_{day}.png"))
            if a is None:
                continue
            mask = white(a[:, :, ::-1])
            x, y, w, h = cv2.boundingRect(mask)
            mask = mask[y : y + h, x : x + w]
            for height in (34, 36, 38, 40, 42, 44, 46, 48, 50):
                self.templates.append((day, cv2.resize(mask, (round(w / h * height), height))))

    def detect(self, screen):
        roi = screen[356:423, 516:764]
        mask = white(roi)
        if not 200 < cv2.countNonZero(mask) < 6500:
            return None
        scores = [0.0] * 3
        for day, m in self.templates:
            if m.shape[1] >= mask.shape[1]:
                continue
            hit = cv2.matchTemplate(mask, m, cv2.TM_CCOEFF_NORMED)
            mid = (hit.shape[1] - 1) // 2
            scores[day - 1] = max(scores[day - 1], float(hit[:, max(0, mid - 8) : mid + 9].max()))
        top, other = sorted(scores, reverse=True)[:2]
        if top > 0.55 and top - other > 0.045:
            return scores.index(top) + 1


def bar(screen, anchor=None):
    """Find runs of the amber/red enemy meter at the bottom centre. Return left, y, fill in pixels."""
    a = screen[440:670, 155:1125]
    r, g, b = cv2.split(a.astype("int16"))
    red = (
        (r > 70) & (r < 235) & (r - g > 23) & (r - b > 35) & (g - b > -5) & (g > 14) & (g < 155)
    ).astype("uint8")
    red = cv2.morphologyEx(red, cv2.MORPH_CLOSE, np.ones((1, 5), np.uint8))
    red = cv2.morphologyEx(red, cv2.MORPH_OPEN, np.ones((3, 7), np.uint8))
    stats = cv2.connectedComponentsWithStats(red, 8)[2][1:]
    opts = []
    for x, y, w, h, n in stats:
        x, y, w, h, n = map(int, (x, y, w, h, n))
        if not 3 <= h <= 17 or not 28 <= x <= 298 or n < 0.67 * w * h:
            continue
        mid = y + h // 2
        if anchor:
            if abs(anchor[0] - x) > 8 or abs(anchor[1] - mid) > 6:
                continue
        elif w < 110 or w / h < 12:
            continue
        if w > 970 - 2 * x + 28:
            continue
        # Flat health fill, dark depleted portion. Reject orange scenery.
        if np.std(r[mid, x + 2 : x + w - 2]) > 29:
            continue
        if (
            x + w + 22 < a.shape[1]
            and x + w < 970 - x - 64
            and np.median(a[mid, x + w + 22 : 970 - x].max(axis=1)) > 146
        ):
            continue
        opts.append((x, mid, w))
    return max(opts, key=lambda o: o[2], default=None)


class Battle:
    def __init__(self):
        self.anchor = None
        self.start = self.last = self.peak = self.lows = self.frames = self.low = 0
        self.declined = False

    def read(self, screen, now):
        b = bar(screen, self.anchor)
        if b:
            x, y, w = b
            if self.anchor is None:
                self.anchor = x, y
                self.start = now
            self.frames += 1
            self.last = now
            self.peak = max(self.peak, w)
            if w < self.peak * 0.72:
                self.declined = True
            if w < min(self.peak * 0.26, (970 - 2 * x) * 0.105):
                self.lows += 1
                self.low = now
            elif w > self.peak * 0.35:
                self.lows = 0
        elif self.anchor is not None and now - self.last > 0.95:
            ok = (
                self.declined
                and self.lows >= 2
                and self.peak >= 145
                and self.frames >= 6
                and self.last - self.start > 1.7
                and now - self.low < 2.5
            )
            self.__init__()
            if ok:
                return "empty"
        return "fight" if self.anchor and self.frames >= 3 else None
