"""Nightreign Atlas v3.4. AGPL-3.0-only.
Upstream detector and dataset: NeuraXmy/nightreign-overlay-helper v1.1.2.
This tracker, controller and renderer are local additions. Coordinates in 750-square map space.
"""

from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(1, str(Path(__file__).resolve().parent / "src"))
from dataclasses import dataclass
import time, cv2, numpy as np
from nightreign_overlay.plugins.map_detect.detector import MapDetector

cv2.setNumThreads(2)
N = 750
ID = (1.0, 0.0, 0.0)


def gray(rgb):
    return cv2.resize(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), (N, N), interpolation=cv2.INTER_LINEAR)


def small(g, n):
    return cv2.resize(g, (n, n), interpolation=cv2.INTER_AREA)


def norm(g):
    g = small(g, 174).astype("float32")
    # Bandpass and soft clip for resistance to lighting, labels, fog.
    d = g - cv2.GaussianBlur(g, (0, 0), 3.0)
    return np.clip(d, -22, 22)


def agreement(a, b):
    u = a[13:-13, 13:-13].ravel()
    v = b[13:-13, 13:-13].ravel()
    return float(u @ v / (np.sqrt((u @ u) * (v @ v)) + 0.01))


def mat(t, scale=1):
    z, x, y = t
    return np.float32([[z, 0, x * scale], [0, z, y * scale]])


def project(pos, t):
    z, x, y = t
    return (pos[0] * z + x, pos[1] * z + y)


def fit(src, dst, min_pts=9):
    if len(src) < min_pts:
        return None
    m, mask = cv2.estimateAffinePartial2D(
        src, dst, method=cv2.RANSAC, ransacReprojThreshold=4, maxIters=500
    )
    if m is None or abs(m[1, 0]) > 0.016 * m[0, 0]:
        return None
    good = mask.ravel() > 0
    if good.sum() < max(min_pts, 0.25 * len(src)):
        return None
    a, b = src[good], dst[good]
    if min(np.ptp(b, axis=0)) < 95 or cv2.contourArea(cv2.convexHull(b.astype("float32"))) < 6300:
        return None
    p = a - a.mean(0)
    s = float(np.sum(p * (b - b.mean(0))) / np.sum(p * p))
    if not 0.958 < s < 7:
        return None
    dx, dy = np.median(b - a * s, axis=0)
    if max(dx, dy) > 470 or min(dx, dy) + s * N < 280:
        return None
    if abs(s - 1) < 0.0025 and max(abs(dx), abs(dy)) < 1.8:
        return ID
    return (s, float(dx), float(dy))


class Tracker:
    """Lock to a fresh full-map screenshot, use optical flow for dragging and
    direct re-registration at zoom jumps. No accumulated transforms after a failed frame."""

    def __init__(self, ref):
        self.ref = ref.copy()
        self.thumb = norm(ref)
        self.sift = cv2.SIFT_create(nfeatures=2200, contrastThreshold=0.026)
        self.kp, self.desc = self.sift.detectAndCompute(self.ref, None)
        self.points = np.float32([k.pt for k in self.kp])
        self.last = ref
        self.t = ID
        self.steps = 0
        self.last_thumb = self.thumb
        self.strength = 1.0

    def score(self, thumb, t):
        g = cv2.warpAffine(
            self.ref,
            mat(t, 174 / N) * np.float32([[174 / N, 1, 1], [1, 174 / N, 1]]),
            (174, 174),
            borderMode=cv2.BORDER_REPLICATE,
        )
        return agreement(norm(g), thumb)

    def flow(self, img):
        pts = cv2.goodFeaturesToTrack(self.last, 180, 0.012, 24, blockSize=7)
        if pts is None:
            return None
        nxt, status, err = cv2.calcOpticalFlowPyrLK(
            self.last, img, pts, None, winSize=(23, 23), maxLevel=3
        )
        good = (status.ravel() > 0) & (err.ravel() < 24)
        z, x, y = self.t
        src = (pts.reshape(-1, 2)[good] - np.float32([x, y])) / z
        return fit(src, nxt.reshape(-1, 2)[good], 15)

    def match(self, img):
        size = 488
        kp, desc = self.sift.detectAndCompute(small(img, size), None)
        if desc is None or self.desc is None or len(desc) < 10:
            return
        matches = cv2.BFMatcher().knnMatch(desc, self.desc, k=2)
        good = [a for a, b in matches if a.distance < 0.79 * b.distance]
        idx = np.array([a.trainIdx for a in good], dtype=int)
        dst = np.float32([kp[a.queryIdx].pt for a in good])
        return fit(self.points[idx], (dst + 0.5) * (N / size) - 0.5, 8)

    def locate(self, img):
        thumb = norm(img)
        if agreement(thumb, self.thumb) > 0.67:
            t = ID
        elif self.t and agreement(thumb, self.last_thumb) > 0.975:
            return self.t
        else:
            t = None
            if self.t and self.steps < 12:
                t = self.flow(img)
                self.steps += 1
                if t and self.score(thumb, t) < 0.24:
                    t = None
            if not t:
                t = self.match(img)
                self.steps = 0
                if t and self.score(thumb, t) < 0.16:
                    t = None
        if t == ID:
            self.steps = 0
        self.t = t
        self.last = img
        self.last_thumb = thumb
        return t


@dataclass(frozen=True)
class Pin:
    pos: tuple
    kind: str
    text: str
    priority: int


def make_pins(info, p):
    items = []
    for day in (1, 2):
        name = info.get_name(getattr(p, f"day{day}_boss")) or "夜间首领"
        extra = info.get_name(getattr(p, f"day{day}_extra_boss"))
        items.append(
            Pin(
                getattr(p, f"day{day}_pos"),
                "night",
                f"D{day}  " + name + (" + " + extra if extra else ""),
                0,
            )
        )
    for pos, c in p.constructions():
        typ = c.type
        name = info.get_name(typ)
        tag = str(typ)
        if tag.startswith(("41", "510")):
            kind, text, pr = "heal", "圣杯瓶", 1
        elif info.is_boss_type(typ) and name:
            kind, text, pr = "boss", name, 3
        elif info.is_castle_type(typ) and name:
            kind, text, pr = "site", name, 2
        elif typ == 49400 or tag.startswith("379"):
            kind, text, pr = "site", "商人", 4
        elif tag.startswith(("30", "32", "34", "38", "500", "501", "524", "525")) and name:
            kind, text, pr = "site", name, 5
        elif tag.startswith(("400", "5110")) and name:
            kind, text, pr = "site", "塔 · " + name, 6
        elif tag.startswith(("4500", "4501", "51150")):
            kind, text, pr = "site", "马车", 6
        else:
            continue
        if pos == (328, 409) and kind == "boss":
            text = "楼顶 " + text
        elif pos == (355, 409) and kind == "boss":
            text = "地下 " + text
        elif c.is_underground:
            text = "↓ " + text
        items.append(Pin(pos, kind, text, pr))
    return tuple(sorted(items, key=lambda p: p.priority))


class Reader:
    def __init__(self):
        self.det = MapDetector(language="zh_CN")
        self.reset()

    def reset(self):
        self.tracker = None
        self.options = []
        self.top = None
        self.since = None
        self.next_probe = 0
        self.closed = None
        self.last_try = 0
        self.born = self.verified = 0
        self.state = "等待全图"

    def read(self, rgb, now=None):
        now = time.monotonic() if now is None else now
        g = gray(rgb)
        full = self.det._match_full_map(rgb) <= self.det.config.full_map_error_threshold
        if self.tracker:
            if self.closed and not full and now < self.next_probe:
                return None
            t = self.tracker.locate(g)
            # Never discard the last good reference just because the map was closed.
            # Different seeds can share terrain. Verify ambiguous full views before
            # reusing pins, without losing the ability to track zoomed views.
            if t:
                verify = (
                    full
                    and t == ID
                    and (
                        now - self.verified > 2100
                        or (self.closed is not None and now - self.closed > 30)
                    )
                )
                if not verify or agreement(self.tracker.thumb, norm(g)) > 0.91:
                    if verify:
                        self.verified = now
                    self.closed = self.since = None
                    self.state = f"已定位   {t[0]:.2f}×"
                    return t
            if self.closed is None:
                self.closed = now
            self.next_probe = now + (0.65 if now - self.closed > 1.5 else 0.22)
            if not full:
                self.since = None
                self.state = "待定位 · 可退回全图"
                return None
        if not full:
            self.top = self.since = None
            self.state = "等待全图"
            return None
        # Compare structure, not overall brightness. A pulsing tint or fog used
        # to reset the stability timer every frame, sometimes for the whole run.
        current = norm(g)
        if self.since is None or self.top is None or agreement(current, self.top) < 0.82:
            self.since = now
            self.top = current
        self.state = "正在匹配全图"
        if now - self.since < 0.40 or now - self.last_try < 0.9:
            return None
        self.last_try = now
        earth, score = self.det._match_earth_shifting(rgb)
        if earth is None or score < 0.2:
            self.state = "地形不明确"
            return None
        results = self.det._match_map_pattern(rgb, earth, topk=3)
        if not results or results[0].score < 32:
            self.state = "特征不足"
            return None
        self.since = self.closed = None
        self.options = [(x.pattern.id, make_pins(self.det.info, x.pattern)) for x in results]
        self.tracker = Tracker(g)
        self.born = self.verified = now
        self.state = "已定位   1.00×"
        return ID
