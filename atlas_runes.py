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


@dataclass(frozen=True)
class WalletPending:
    """No unverified number or stale difference during the balance animation."""

    text: str = "正在核对卢恩…"
    need: int = 1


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


def fixed_read(left, right, debug=False):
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


# The icon is useful to validate that this is the in-game wallet, but its
# location is not a reliable baseline for either text block.
def emblem(right):
    score, pt = cv2.minMaxLoc(
        cv2.matchTemplate(right[:, :100].astype(np.float32), _ICON, cv2.TM_CCOEFF_NORMED)
    )[1::2]
    return score, pt[0] + 13 - 44, pt[1] + 13 - 38


def find_digits(g, scale, threshold):
    # Search a small strip, not the game frame. Score sub-pixel aligned
    # candidates jointly along one baseline. Don't accept a suffix by itself.
    if scale != 1:
        g = cv2.resize(g, None, fx=1 / scale, fy=1 / scale, interpolation=cv2.INTER_LINEAR)
    blurred = cv2.GaussianBlur(g, (3, 3), 0.55).astype("float32")
    scores = np.stack(
        [cv2.matchTemplate(blurred, t.reshape(17, 11), cv2.TM_CCOEFF_NORMED) for t in _BANK]
    )
    best = scores.max(0)
    peaks = (best >= threshold) & (best == cv2.dilate(best, np.ones((9, 9), np.uint8)))
    hits = []
    for y, x in zip(*np.nonzero(peaks)):
        sample = g[y : y + 17, x : x + 11]
        if int(sample.max()) - int(np.median(sample)) < 28:
            continue
        alternatives = scores[:, y, x]
        v = int(alternatives.argmax())
        gap = best[y, x] - np.partition(alternatives, -2)[-2]
        if gap < 0.062:
            continue
        hits.append((int(x) + 5, int(y) + 8, v, float(best[y, x])))
    return hits, g


def align_digits(left, right, scale, dx, dy):
    hits, g = find_digits(right[:, 78:], scale, 0.765)
    if not hits:
        return None

    # HUD margins and font size can change independently. Prefer a complete
    # chain with blanks on both sides; reject missing interior/leading digits.
    def blank(x, y):
        if any(abs(hx - x) <= 3 and abs(hy - y) <= 2 for hx, hy, _, _ in hits):
            return False
        roi = g[max(0, y - 7) : y + 8, max(0, x - 4) : x + 5]
        if roi.size == 0:
            return True
        return np.count_nonzero(roi.astype(float) > float(np.median(roi)) + 39) < 4

    choices = []
    for x, y, v, q in hits:
        if abs(x * scale + 78 - 203 - dx) > 14 or abs(y * scale - 40 - dy) > 6:
            continue
        if not blank(x + 11, y):
            continue
        line = [(x, y, v, q)]
        for j in range(1, 9):
            target = round(
                x
                - j * (12.0 / scale if scale in (1.10, 1.18) else 12.12 if scale == 1.30 else 11.37)
            )
            candidates = [a for a in hits if abs(a[0] - target) <= 2 and abs(a[1] - y) <= 1]
            if not candidates:
                if not blank(target, y):
                    line = []
                break
            line.append(max(candidates, key=lambda h: h[3]))
        if not line or len(line) > 8 or len(line) > 1 and line[-1][2] == 0:
            continue
        quality = sum(a[3] for a in line) / len(line)
        if quality < 0.79:
            continue
        choices.append((quality, int("".join(str(a[2]) for a in reversed(line))), y))
    if not choices:
        return None
    quality, amount, ry = max(choices)
    levels, lg = find_digits(left, scale, 0.70)
    options = []
    for x, y, v, q in levels:
        if abs(y * scale - (ry * scale - 7)) > 4 or abs(x * scale - 41 + dx) > 14:
            continue
        one = [a for a in levels if abs(a[0] + 11 - x) <= 2 and abs(a[1] - y) <= 1 and a[2] == 1]
        if v == 1 and any(
            abs(other[0] - x - 11) <= 2 and abs(other[1] - y) <= 1 for other in levels
        ):
            continue
        if one and v <= 5 and one[0][3] > 0.78:
            options.append((q + 0.07, 10 + v))
        elif v and q >= 0.78 and abs(x * scale - 41 + dx) < 11:
            # A faint leading 1 in a two-digit level must not turn 12 into 2.
            strip = lg[max(0, y - 7) : y + 8, max(0, x - 13) : max(0, x - 9)]
            if strip.size and (strip > np.median(strip) + 40).sum() > 5:
                continue
            options.append((q, v))
    if not options:
        return None
    options.sort(reverse=True)
    if len(options) > 1 and options[0][0] - options[1][0] < 0.035:
        return None
    return Wallet(options[0][1], amount)


def wide_read(left, right, dx, dy):
    """4K HUD variant. Glyph scale, advance and vertical offset vary independently."""
    if abs(dx) > 14 or abs(dy) > 10:
        return None
    # In the 1920 reference frame, 24 physical pixels between 4K digits
    # correspond to a 12 px advance, even though the glyphs are taller.
    x = 203 + dx
    y = 36 + dy
    if x + 9 > right.shape[1] or y + 11 > right.shape[0]:
        return None
    band = right[y - 10 : y + 11, x - 91 : x + 9]
    bg = float(np.median(band))
    spread = float(band.max()) - bg
    if spread < 48:
        return None
    ink = band > bg + 0.47 * spread
    cols = np.flatnonzero(ink.sum(axis=0) >= 2)
    rows = np.flatnonzero(ink.sum(axis=1) >= 1)
    if len(cols) < 2 or len(rows) < 10 or rows[0] > 5 or not 12 <= rows[-1] - rows[0] <= 19:
        return None
    # Check both ends: a missed leading glyph must not turn 16,000 into 6,000.
    n = 1 + round((91 - cols[0] - 4) / 12)
    if not 1 <= n <= 8 or abs(91 - cols[0] - 4 - (n - 1) * 12) > 3.4 or not 91 <= cols[-1] <= 98:
        return None
    cy = y - 10 + (rows[0] + rows[-1]) / 2
    if abs(cy - y) > 1.8:
        return None
    # Refine subpixel alignment jointly, without accumulating a pitch error.
    amounts = []
    for scale in (1.18, 1.10):
        line = [digit(right, x + 0.6 - 12 * j, cy, scale) for j in range(n)]
        if any(q < 0.735 or gap < 0.085 for _, q, gap in line):
            continue
        if n > 1 and line[-1][0] == 0:
            continue
        q = sum(h[1] for h in line) / n
        if q >= 0.80:
            amounts.append((q, int("".join(str(h[0]) for h in line[::-1]))))
    if not amounts or len({v for _, v in amounts}) > 1:
        return None
    amount = max(amounts)[1]
    cx = 40 - dx
    ly = cy - 6.5
    # The ring behind the level can look like ink. Score both a centred
    # digit and a complete 10..15 pair, never just the trailing digit.
    options = {}
    for scale in (1.18, 1.10):
        a, q, m = digit(left, cx, ly, scale)
        if a and q >= 0.8 and m >= 0.085:
            options[a] = max(options.get(a, 0), q)
        b, r, g = digit(left, cx - 6, ly, scale)
        if b == 1 and r >= 0.77 and g >= 0.075:
            c, s, h = digit(left, cx + 6, ly, scale)
            if c <= 5 and s >= 0.745 and h >= 0.075:
                options[10 + c] = max(options.get(10 + c, 0), (r + s) / 2)
    if len(options) != 1:
        return None
    return Wallet(next(iter(options)), amount)


def read_status(left, right, debug=False):
    score, dx, dy = emblem(right)
    if score < 0.385 or abs(dx) > 37 or abs(dy) > 23:
        return None, "等待卢恩栏"

    # Exposure changes (including dim SDR captures on HDR displays) should
    # not turn the last digit into apparently empty space.
    def contrast(g):
        lo, hi = cv2.minMaxLoc(g)[:2]
        if 16 < hi - lo < 130:
            return cv2.convertScaleAbs(g, alpha=190 / (hi - lo), beta=-lo * 190 / (hi - lo))
        return g

    left, right = contrast(left), contrast(right)
    fast = fixed_read(left, right, debug)
    if fast:
        return fast, "正常"
    wide = wide_read(left, right, dx, dy)
    if wide:
        return wide, "宽字距校准"
    for scale in (1.10, 1.0, 1.30, 0.86, 1.18, 0.72):
        result = align_digits(left, right, scale, dx, dy)
        if result:
            return result, "自动校准"
    return None, "等待等级与余额清晰"


def read(left, right, debug=False):
    return read_status(left, right, debug)[0]


class StableWallet:
    def __init__(self):
        self.last = None
        self.at = -10

    def observe(self, value, now):
        reliable = value is not None and value == self.last and 0.25 <= now - self.at <= 1.7
        self.last = value
        self.at = now
        return value if reliable else None
