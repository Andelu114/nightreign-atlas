"""Two-day, two-player static itinerary. AGPL-3.0-only.
Costs are planning estimates in seconds, NOT community drop rates, levels or a navigation mesh.
Use the seed-specific landing landmark (350-364); Start_190 denotes a different location.
"""

from __future__ import annotations
import sys, json, math, heapq
from pathlib import Path
from dataclasses import dataclass

BASE = Path(__file__).resolve().parent
sys.path.insert(1, str(BASE / "src"))
DATA = BASE / "duo.json"
# Expedition weakness priorities, vanilla. Each element is a preference, never guaranteed loot.
LORDS = [
    ("三头野兽", "圣"),
    ("碎身巨鳄", "毒"),
    ("慧心虫", "火"),
    ("征兆", "雷"),
    ("平衡律法的魔物", "圣"),
    ("暗中飞驰的猎人", "雷"),
    ("雾中裂缝", "火"),
    ("黑夜化形者", "圣"),
]
# First 11 minutes less margins for detours, underlevelled fights and shopping.
LIMIT = (610, 625)
TITLES = {"30": "要塞", "32": "营地", "34": "遗迹", "38": "大教堂"}
STRONG = {
    46520,
    46530,
    46560,
    46580,
    46590,
    46630,
    46660,
    46680,
    46700,
    46720,
    46740,
    46801,
    46802,
    46870,
    46880,
    46703,
    46704,
}
SOFT = {46510, 46550, 46570, 46640, 46690, 46710, 45510, 46503, 46606, 46605, 46504, 46505}
TOUGH = {30001, 30301, 32102, 32200, 34104, 34200, 38001}


@dataclass(frozen=True)
class Stop:
    xy: tuple
    kind: str
    title: str
    cost: int
    value: float
    risk: int = 0
    affinity: str = ""

    def output(self, elapsed, travel):
        return dict(
            xy=self.xy,
            kind=self.kind,
            name=self.title,
            seconds=elapsed,
            travel=travel,
            stay=self.cost,
            aff=self.affinity,
            risk=self.risk,
        )


def collect(info, p):
    from nightreign_overlay.plugins.map_detect.detector import CTYPE_SUBICON_MAP

    pool = []
    start = None
    for xy, c in p.constructions():
        cid = c.type
        tag = str(cid)
        place = c.pos_index % 2000
        name = info.get_name(cid) or ""
        attr = CTYPE_SUBICON_MAP.get(cid)
        affinity = {
            "HOLY": "圣",
            "THUNDER": "雷",
            "FIRE": "火",
            "POISON": "毒",
            "MAGIC": "魔",
            "BLEED": "出血",
            "FROST": "冻伤",
            "SLEEP": "睡眠",
            "FRENZY": "癫火",
            "CORRUPTION": "腐败",
        }.get(getattr(attr, "name", ""), "")
        if 350 <= place <= 364:
            start = Stop(
                xy,
                "spawn",
                ("落地教堂" if tag.startswith("41") else name or "落地点"),
                12 if tag.startswith("41") else 34,
                0,
            )
        elif tag.startswith(("41", "510")):
            pool.append(Stop(xy, "flask", "教堂 · 补瓶", 9, 9))
        elif info.is_boss_type(cid) and name:
            if place == 756:
                continue  # skip castle rooftop on balanced duo runs
            if place == 757:
                pool.append(Stop(xy, "cellar", "地下 · " + name, 78, 13, 2 if cid in STRONG else 1))
                continue
            gaol = 600 <= place < 610
            risk = 2 if cid in STRONG else 0 if cid in SOFT else 1
            pool.append(
                Stop(
                    xy,
                    "gaol" if gaol else "boss",
                    ("监牢 · " if gaol else "") + name,
                    (52, 71, 98)[risk] + (7 if gaol else 0),
                    (10, 12.8, 14.2)[risk] + 1.6 * gaol,
                    risk,
                )
            )
        elif info.is_castle_type(cid):
            pool.append(
                Stop(
                    xy,
                    "castle",
                    name or "中央城堡",
                    100 if cid != 49430 else 121,
                    19 if cid != 49430 else 16,
                    2,
                )
            )
        elif tag[:2] in TITLES or tag[:3] in ("501", "500"):
            base = TITLES.get(tag[:2], "锻造村" if tag.startswith("501") else "沼泽")
            risk = int(cid in TOUGH or tag.startswith(("501", "500")))
            pool.append(
                Stop(xy, "poi", base + " · " + name, 52 + 17 * risk, 9 + 1.6 * risk, risk, affinity)
            )
    return start, pool


def travel(a, b, earth):
    # Penalise long cross-zone chords, in particular those passing through the castle.
    d = math.dist(a, b)
    k = 0.45 if earth == 0 else 0.49
    t = d * k + 4 + max(d - 155, 0) * 0.14
    if d > 120 and min(math.dist(a, (342, 409)), math.dist(b, (342, 409))) > 65:
        dx, dy = b[0] - a[0], b[1] - a[1]
        v = ((342 - a[0]) * dx + (409 - a[1]) * dy) / (d * d)
        if 0 < v < 1 and math.dist((342, 409), (a[0] + v * dx, a[1] + v * dy)) < 55:
            t += 26
    return round(t)


def crossing(a, b, c, d):
    def side(x, y, z):
        return (y[0] - x[0]) * (z[1] - x[1]) - (z[0] - x[0]) * (y[1] - x[1])

    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def penalty(coords):
    edges = list(zip(coords, coords[1:]))
    return sum(
        7 for i, (a, b) in enumerate(edges) for c, d in edges[i + 2 :] if crossing(a, b, c, d)
    )


def search(origin, goal, stops, day, weak, earth, used=0, got=False, key=False, rescue=False):
    n = len(stops)
    points = [s.xy for s in stops] + [origin.xy]
    costs = [[travel(a, b, earth) for b in points] for a in points]
    final = [travel(a, goal.xy, earth) for a in points]
    target = LIMIT[day]
    opening = origin.title == "落地教堂" and day == 0
    # score, elapsed, visited, order, bottles, combats, affinity, key spent
    beam = [(0.0, origin.cost, used, (), int(opening), 0, got, False)]
    best = {}
    for depth in range(9):
        nxt = {}
        for score, seconds, mask, order, flasks, won, armed, spent in beam:
            i = order[-1] if order else n
            finish = seconds + final[i]
            if finish <= target and won >= 2:
                # Prefer a useful night approach over high theoretical value out in the rain.
                reward = (
                    score
                    - (30 if final[i] > 120 else 0)
                    - 0.052 * final[i]
                    - max(0, final[i] - 57) * 0.052
                )
                if not flasks:
                    reward -= 19 if not day else 4
                if won < 3:
                    reward -= 10
                reward -= penalty([origin.xy] + [points[j] for j in order] + [goal.xy])
                prev = best.get(mask)
                if prev is None or reward > prev[0]:
                    best[mask] = (reward, order, mask, armed, spent)
            if depth == 8:
                continue
            for j, s in enumerate(stops):
                if mask >> j & 1:
                    continue
                med = s.kind == "flask"
                if med and flasks >= 2:
                    continue
                gaol = s.kind == "gaol"
                if gaol and (not key or spent):
                    continue
                if s.kind == "cellar" and (i == n or stops[i].kind != "castle"):
                    continue
                if day == 0:
                    if s.kind in ("cellar", "castle") or s.risk >= 2:
                        continue
                    if won == 0 and (s.kind in ("boss", "gaol") or s.risk):
                        continue
                    if won < 2 and s.risk and s.kind in ("boss", "gaol"):
                        continue
                trip = costs[i][j]
                end = seconds + trip + s.cost
                if end + final[j] > target:
                    continue
                # More weight on returning to the night's arena throughout the late game.
                if end > 455 and final[j] > 123:
                    continue
                if seconds >= 350 and final[j] > final[i] + 23:
                    continue
                if end > 525 and s.risk == 2:
                    continue
                if trip > (205 if rescue and not depth else 150):
                    continue
                if trip > 110:
                    bonus_dist = (trip - 110) * 0.24
                else:
                    bonus_dist = 0
                bonus = 0
                if s.affinity == weak and not armed:
                    bonus += 15 if day == 0 else 12
                if med:
                    bonus += (
                        (6 if not flasks else -1)
                        + (4 if not day and not depth and not flasks else 0)
                        + (max(0, 200 - end) * 0.021 if day == 0 and not flasks else 0)
                    )
                if s.kind == "castle" and day:
                    bonus += 3.5
                if s.kind == "boss" and day:
                    bonus += 1.6
                if s.kind == "poi" and day == 0 and won == 0:
                    bonus += 2
                if s.risk == 2:
                    bonus -= 2.2
                # discourage turning back and crossing planned segments
                if len(order) > 0:
                    before = order[-2] if len(order) > 1 else n
                    bonus -= max(0, costs[before][i] + trip - costs[before][j] - 42) * 0.045
                val = score + s.value + bonus - bonus_dist - trip * 0.054 - s.cost * 0.030
                newmask = mask | 1 << j
                k = (newmask, j)
                state = (
                    val,
                    end,
                    newmask,
                    order + (j,),
                    flasks + med,
                    won + (not med),
                    armed or s.affinity == weak,
                    spent or gaol,
                )
                if k not in nxt or val - 0.042 * end > nxt[k][0] - 0.042 * nxt[k][1]:
                    nxt[k] = state
        if not nxt:
            break
        beam = heapq.nlargest(
            112 if rescue else 48,
            nxt.values(),
            key=lambda v: v[0] - 0.043 * v[1] - 0.017 * final[v[3][-1]],
        )
    return sorted(best.values(), reverse=True)[: 12 if rescue else 4]


def route(info, p, key=False, rescue=False):
    if p.nightlord >= 8 or p.earth_shifting == 4:
        return None
    start, stops = collect(info, p)
    if start is None:
        return None
    lord, weak = LORDS[p.nightlord]

    def night(k):
        extra = getattr(p, f"day{k}_extra_boss")
        boss = info.get_name(getattr(p, f"day{k}_boss")) or "夜间首领"
        if extra > 0 and info.get_name(extra):
            boss += " + " + info.get_name(extra)
        return Stop(getattr(p, f"day{k}_pos"), "night", boss, 0, 0)

    first, last = night(1), night(2)
    resume = Stop(first.xy, "resume", "第一夜终点", 0, 0)
    # Evaluate competing first-day routes against day two to avoid consuming its best targets.
    day1 = search(start, first, stops, 0, weak, p.earth_shifting, key=key, rescue=rescue)
    candidates = []
    for rank, seq, used, armed, spent in day1:
        after = search(
            resume, last, stops, 1, weak, p.earth_shifting, used, armed, key and not spent, rescue
        )
        if not after:
            continue
        score, seq2, _, equipped, _ = after[0]
        candidates.append((rank + score * 0.84 + equipped * 4, seq, seq2))
    if not candidates:
        return None if rescue else route(info, p, key, True)
    _, a, b = max(candidates)

    def build(origin, seq, goal):
        result = [origin.output(origin.cost, 0)]
        prev = origin
        for s in [stops[i] for i in seq] + [goal]:
            tr = travel(prev.xy, s.xy, p.earth_shifting)
            result.append(s.output(result[-1]["seconds"] + tr + s.cost, tr))
            prev = s
        return result

    return {"lord": lord, "weak": weak, "days": [build(start, a, first), build(resume, b, last)]}


def load_plans():
    try:
        return json.loads(DATA.read_text(encoding="utf8"))
    except (OSError, ValueError):
        import logging

        logging.exception("Route database unavailable")
        return {}


if __name__ == "__main__":
    from atlas_core import Reader
    import time

    info = Reader().det.info
    plans = {}
    t = time.monotonic()
    for p in info.patterns:
        if p.nightlord >= 8 or p.earth_shifting == 4:
            continue
        plans[p.id] = [route(info, p, k) for k in [False, True]]
        if p.id % 80 == 0:
            print(p.id, round(time.monotonic() - t, 2), flush=True)
    assert all(all(pair) for pair in plans.values())
    DATA.write_text(json.dumps(plans, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    print(
        "Routes",
        len(plans),
        "missed",
        [(k, i) for k, v in plans.items() for i, x in enumerate(v) if not x],
    )
