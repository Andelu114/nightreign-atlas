"""Low-frequency level and wallet recognition. Only the two HUD crops are used."""

from dataclasses import dataclass
import cv2
import numpy as np
from atlas_digits import DIGITS

# Index = current level. Cost to reach the next one in a standard expedition.
COST = (
    0,
    3698,
    7922,
    12348,
    16978,
    21818,
    26869,
    32137,
    37624,
    43335,
    49271,
    55439,
    61840,
    68479,
    75358,
)
LEVEL_BOX = (64, 26, 144, 84)
WALLET_BOX = (1648, 30, 1896, 88)
_BANK = np.array([[float(i) for i in item] for item in DIGITS], np.float32)
_BANK -= _BANK.mean(axis=1, keepdims=True)
_BANK /= np.linalg.norm(_BANK, axis=1, keepdims=True)
_yy, _xx = np.mgrid[-13:14, -13:14]
_rad = np.hypot(_xx, _yy)
_ICON = (
    np.exp(-(((_rad - 10.7) / 1.55) ** 2))
    + 0.82 * np.exp(-((_rad / 3.2) ** 2))
    + 0.24 * (_rad < 11)
).astype("float32")


@dataclass(frozen=True)
class Wallet:
    level: int
    runes: int

    @property
    def need(self):
        return max(0, COST[self.level] - self.runes) if self.level < 15 else 0

    @property
    def text(self):
        if self.level == 15:
            return "Lv.15  已满级"
        return f"升到 Lv.{self.level + 1}  " + (f"还差 {self.need:,}" if self.need else "够升级了")


def bounds(client, box):
    x, y, w, h = client
    scale = min(w / 1920, h / 1080)
    x0 = x + w / 2 - 960 * scale
    y0 = y + h / 2 - 540 * scale
    return tuple(round((y0 if i % 2 else x0) + v * scale) for i, v in enumerate(box))


def crop(camera, client, box):
    frame = np.asarray(camera.grab(bounds(client, box)))
    gray = cv2.cvtColor(frame, cv2.COLOR_BGRA2GRAY)
    size = (box[2] - box[0], box[3] - box[1])
    return cv2.resize(
        gray, size, interpolation=cv2.INTER_AREA if gray.shape[1] >= size[0] else cv2.INTER_LINEAR
    )


def digit(g, x, y, scale):
    # Score the glyph over a small grid of subpixel translations.
    w, h = round(scale * 11), round(scale * 17)
    patch = cv2.getRectSubPix(g, (w + 4, h + 4), (float(x), float(y)))
    if w != 11 or h != 17:
        patch = cv2.resize(patch, (15, 21), interpolation=cv2.INTER_AREA)
    patch = cv2.GaussianBlur(patch, (3, 3), 0.55)
    grid = (
        np.lib.stride_tricks.sliding_window_view(patch, (17, 11)).reshape(-1, 187).astype("float32")
    )
    grid -= grid.mean(axis=1, keepdims=True)
    scores = (grid @ _BANK.T) / (np.sqrt((grid * grid).sum(axis=1, keepdims=True)) + 1e-6)
    shift = np.array([0.09, 0.022, 0, 0.022, 0.09], dtype="float32")
    scores -= (shift[None, :] + shift[:, None]).reshape(-1, 1)
    best = scores.max(axis=0)
    first, second = best.argsort()[-2:][::-1]
    return int(first), round(float(best[first]), 3), round(float(best[first] - best[second]), 3)


def number(g, x, y, scale, n, debug=False):
    pitch = 11.37 * scale
    results = [digit(g, x - j * pitch, y, scale) for j in range(n)]
    if debug:
        print(results, end=" ")
    if any(score < 0.69 or gap < 0.085 for _, score, gap in results):
        return None
    return int("".join(str(d) for d, *_ in results[::-1]))


def read(left, right, debug=False):
    # Locate the small circular rune emblem, avoiding floating income above the wallet.
    score, pt = cv2.minMaxLoc(
        cv2.matchTemplate(right[:, :85].astype(np.float32), _ICON, cv2.TM_CCOEFF_NORMED)
    )[1::2]
    dx, dy = pt[0] + 13 - 44, pt[1] + 13 - 38
    if debug:
        print("icon", round(score, 2), dx, dy, end=" ")
    if score < 0.42 or abs(dx) > 10 or abs(dy) > 8:
        return None
    rx, ry = 1851 - 1648 + dx, 70 - 30 + dy
    lx, ly = 105 - 64 - dx, 59 - 26 + dy
    scale = 1.0

    def span(g, x, y, margin):
        band = g[int(y - 11) : int(y + 11), int(x - margin) : int(x + 7)]
        if not band.size:
            return None
        profile = band.max(axis=0).astype(float)
        floor = float(np.median(band))
        if profile.max() - floor < 48:
            return None
        filled = np.flatnonzero(profile > floor + 0.46 * (profile.max() - floor))
        if not len(filled):
            return None
        return margin - filled[0]

    dist = span(right, rx, ry, 104)
    if dist is None:
        return None
    count = 1 + round((dist - 4) / (11.37 * scale))
    if debug:
        print("dist", dist, "n", count, end=" ")
    if not 1 <= count <= 8 or abs(dist - 4 - (count - 1) * 11.37 * scale) > 3.35:
        return None
    amount = number(right, rx, ry, scale, count, debug)
    if amount is None or len(str(amount)) != count:
        return None
    band = left[ly - 8 : ly + 8, lx - 11 : lx + 12].astype(float)
    if not band.size or band.max() - np.median(band) < 48:
        return None
    ink = np.flatnonzero(band.max(0) > np.median(band) + 0.5 * (band.max() - np.median(band)))
    if not len(ink):
        return None
    dual = ink[-1] - ink[0] >= 12
    level = number(left, lx + (5.5 if dual else 0), ly, scale, 2 if dual else 1, debug)
    if not level or level > 15 or (dual and level < 10):
        return None
    return Wallet(level, amount)


class StableWallet:
    def __init__(self):
        self.last = None
        self.at = -10

    def observe(self, value, now):
        reliable = value is not None and value == self.last and 0.25 <= now - self.at <= 1.7
        self.last = value
        self.at = now
        return value if reliable else None
