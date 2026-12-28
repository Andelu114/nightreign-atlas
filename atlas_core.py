"""Nightreign Atlas v1.0 / 2026-12-25. AGPL-3.0-only.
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
    landmark: bool = False
    feature: str = ""


# Approximate fixed encounters, manually located on the 750 px base map.
# https://thefifthmatt.github.io/nightreign/fulghor/235.html
# These are neither per-pattern POIs nor observations of a living boss.
NOKLATEO = (
    ((155, 595), "艾丝缇"),
    ((228, 522), "龙人士兵"),
    ((156, 498), "黑刀刺客"),
    ((238, 587), "黑刀刺客"),
    ((181, 521), "王室幽魂"),
    ((238, 565), "无头山妖"),
    ((254, 395), "罗蕾塔"),
    ((367, 413), "黄金河马"),
    ((369, 572), "飞龙"),
)


# Terrain encounter areas in map coordinates. The four dragon sightings
# represent one roaming enemy. Sources: The Fifth Matt, patterns 262 and 187.
TERRAIN = {
    1: (
        ((146, 186), "冰龙出没"),
        ((176, 265), "冰龙出没"),
        ((274, 211), "冰龙出没"),
        ((295, 146), "冰龙出没"),
        ((184, 157), "亚人剑圣"),
        ((334, 147), "亚人剑圣"),
        ((252, 143), "巨鸦"),
        ((314, 251), "雪原山妖"),
        ((234, 264), "飞龙"),
    ),
    2: (
        ((307, 195), "亚人女王"),
        ((454, 238), "亚人女王"),
        ((270, 225), "红狼"),
        ((382, 189), "火焰主教"),
        ((485, 160), "飞龙"),
        ((298, 322), "英雄石像鬼"),
        ((381, 323), "坠星成兽"),
        ((431, 314), "熔岩土龙"),
    ),
}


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
    if p.earth_shifting == 5:
        items.extend(Pin(pos, "boss", name, 2, True) for pos, name in NOKLATEO)
    for pos, name in TERRAIN.get(p.earth_shifting, ()):
        feature = "雪山" if p.earth_shifting == 1 else "火山"
        items.append(Pin(pos, "boss", name, 2, feature=feature))
    for pos, c in p.constructions():
        typ = c.type
        name = info.get_name(typ)
        tag = str(typ)
        feature = ""
        if info.is_boss_type(typ) and c.pos_index is not None and 600 <= c.pos_index % 2000 < 610:
            kind, text, pr, feature = "boss", name or "封印监牢", 1, "监牢"
        elif tag.startswith(("41", "510")):
            kind, text, pr = "heal", "圣杯瓶", 1
        elif info.is_boss_type(typ) and name:
            kind, text, pr = "boss", name, 3
        elif info.is_castle_type(typ) and name:
            kind, text, pr = "site", name, 2
        elif typ == 49400 or tag.startswith("379"):
            kind, text, pr = "site", "商人", 4
        elif tag.startswith(("30", "32", "34", "38", "500", "501", "524", "525")) and name:
            kind, text, pr = "site", name, 5
            if tag.startswith("30"):
                feature = "要塞"
            if tag.startswith("38"):
                feature = "大教堂"
        elif typ in (43300, 43301, 44010) and name:
            kind, text, pr = "site", name, 5
            if typ in (43300, 43301):
                feature = "腐败森林"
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
        items.append(Pin(pos, kind, text, pr, feature=feature))
    return tuple(sorted(items, key=lambda p: p.priority))


class Matches(list):
    """Keep the original list protocol for replay tests and cached candidates."""

    def __init__(self, info, results, positions=None):
        from atlas_intel import describe

        self.intel = {x.pattern.id: describe(info, x.pattern, positions or {}) for x in results}
        super().__init__((x.pattern.id, make_pins(info, x.pattern)) for x in results)
        winner = results[0]
        gap = winner.score - max((x.score for x in results[1:]), default=0)
        self.confident = winner.score >= 45 and gap >= 12
        self.family = (winner.pattern.nightlord, winner.pattern.earth_shifting)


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
        error = self.det._match_full_map(rgb)
        limit = self.det.config.full_map_error_threshold
        full = error <= limit
        # Resampling can shift the detected HUD radius by a pixel. For near
        # misses only, require the same strict HUD check at reference scale.
        if not full and error <= 6.25 and rgb.shape[:2] != (N, N):
            full = self.det._match_full_map(cv2.resize(rgb, (N, N))) <= limit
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
                    and abs(t[0] - 1) <= 0.015
                    and max(abs(t[1]), abs(t[2])) <= 9
                    and (
                        now - self.verified > 2100
                        or (self.closed is not None and now - self.closed > 4)
                    )
                )
                # Recheck obvious changes even after a short loading screen.
                # For ordinary brief map closes keep the cheaper tracker path.
                threshold = 0.83 if self.closed is not None and now - self.closed <= 30 else 0.91
                if not verify or agreement(self.tracker.thumb, norm(g)) > threshold:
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
        self.options = Matches(self.det.info, results, self.det._treasure_positions)
        self.tracker = Tracker(g)
        self.born = self.verified = now
        self.state = "已定位   1.00×"
        return ID
