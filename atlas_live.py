"""Local, reversible session state and receding-horizon route search. AGPL-3.0-only."""

from atlas_routes import travel, LIMIT, crossing
from atlas_vision import choose
import math, heapq, threading, copy
from concurrent.futures import Future, CancelledError


def replan(base, day, origin, elapsed, pool, earth, done, key, old=None, cancel=None):
    """Budget includes travel back to the arena. A direct return is always available."""
    goal = base["days"][day][-1]
    target = tuple(goal["xy"])
    limit = LIMIT[day]
    weak = base["weak"]
    available = [s for s in pool if s.xy not in done]
    haskey = key and not any(s.kind == "gaol" and s.xy in done for s in pool)
    armed = any(s.affinity == weak and s.xy in done for s in pool)
    castle = any(s.kind == "castle" and s.xy in done for s in pool)
    previous = {tuple(s["xy"]) for s in base["days"][day][1:-1]}

    # Keep the search small enough to run between GUI updates.
    def permitted(s):
        if s.kind == "gaol" and not haskey:
            return False
        if not day and (s.kind in ("cellar", "castle") or s.risk == 2):
            return False
        if not day and elapsed < 90 and s.kind in ("boss", "gaol") and s.risk:
            return False
        return True

    pool = [
        s
        for s in available
        if permitted(s)
        and elapsed + s.cost + travel(origin, s.xy, earth) + travel(s.xy, target, earth)
        <= limit
    ]
    n = len(pool)
    coords = [s.xy for s in pool] + [origin]
    t = [[travel(a, b, earth) for b in coords] for a in coords]
    back = [travel(a, target, earth) for a in coords]
    start = (0.0, elapsed, (), 0, armed, False)
    beam = [start]
    best = (0.0, ())
    for depth in range(7):
        nxt = {}
        for score, at, path, flasks, gear, spent in beam:
            if cancel is not None and cancel.is_set():
                raise CancelledError()
            i = path[-1] if path else n
            for j, s in enumerate(pool):
                if j in path:
                    continue
                if s.kind == "cellar" and not (
                    castle or i != n and pool[i].kind == "castle"
                ):
                    continue
                med = s.kind == "flask"
                if med and flasks >= 2:
                    continue
                gaol = s.kind == "gaol"
                if gaol and spent:
                    continue
                trip = t[i][j]
                end = at + trip + s.cost
                if end + back[j] > limit or (end > 490 and back[j] > 90):
                    continue
                if end > 430 and back[j] > back[i] + 16:
                    continue
                if not day and at < 95 and s.risk and math.dist(origin, s.xy) > 32:
                    continue
                if s.risk == 2 and end > 510:
                    continue
                v = s.value - 0.055 * trip - 0.037 * s.cost + 1.4 * (s.xy in previous)
                if not path and s.xy == old:
                    v += 3.4
                if s.affinity == weak and not gear:
                    v += 11
                if med:
                    v += 5 if not flasks and elapsed < 330 else -2
                if s.kind == "boss":
                    v += 1.4
                if path:
                    before = path[-2] if len(path) > 1 else n
                    v -= max(0, t[before][i] + trip - t[before][j] - 42) * 0.048
                if len(path) >= 2:
                    v -= 6 * any(
                        crossing(coords[a], coords[b], coords[i], coords[j])
                        for a, b in zip((n,) + path, path[:-1])
                    )
                order = path + (j,)
                reward = score + v - 0.075 * (back[j] - back[n])
                if reward > best[0]:
                    best = (reward, order)
                tag = (frozenset(order), j)
                state = (
                    score + v,
                    end,
                    order,
                    flasks + med,
                    gear or s.affinity == weak,
                    spent or gaol,
                )
                if (
                    tag not in nxt
                    or state[0] - 0.05 * end > nxt[tag][0] - 0.05 * nxt[tag][1]
                ):
                    nxt[tag] = state
        beam = heapq.nlargest(
            14, nxt.values(), key=lambda s: s[0] - 0.04 * s[1] - 0.025 * back[s[2][-1]]
        )
        if not beam:
            break
    route = [
        dict(
            xy=origin,
            name="定位点",
            kind="player",
            seconds=0,
            stay=0,
            travel=0,
            aff="",
            risk=0,
        )
    ]
    for i in best[1]:
        s = pool[i]
        cost = travel(route[-1]["xy"], s.xy, earth)
        route.append(s.output(route[-1]["seconds"] + cost + s.cost, cost))
    cost = travel(route[-1]["xy"], target, earth)
    route.append(dict(goal, travel=cost, seconds=route[-1]["seconds"] + cost))
    days = list(base["days"])
    days[day] = route
    return dict(base, days=days, live=True, urgent=len(route) == 2)


class Run:
    def __init__(self):
        self.seed = None
        self.day = 0
        self.starts = {}
        self.pause_at = None
        self.mode = {}
        self.done = {}
        self.history = {}
        self.pos = self.lock = self.pending = self.trial = None
        self.last = self.recalc = self.observe = -100.0
        self.fight = False
        self.day3 = False
        self.dirty = True
        self.plan = None
        self.reason = "等待地图"
        self.options = ()
        self.pool = []
        self.earth = 0
        self.key = False
        self.which = "自动"
        self.base = None
        self.logs = []

    def setday(self, day, now, source="手动"):
        if day != self.day or source == "横幅":
            self.resume(now)
        if day != self.day:
            self.pos = self.trial = self.pending = None
            self.fight = False
            self.last = -100
            self.day = day
        if day not in self.starts or source == "横幅":
            self.starts[day] = now
            self.mode[day] = source
        self.day3 = False
        self.dirty = True
        self.plan = None
        self.pending = None
        self.reason = "等待地图"

    def bind(self, seed, options, catalog, now, switch=False):
        if self.seed != seed:
            if self.seed is not None and switch:
                self.history[self.seed] = (dict(self.done), list(self.logs))
                saved, order = self.history.get(seed, ({}, []))
                self.done, self.logs = dict(saved), list(order)
                valid = {(s.xy, s.title) for s in catalog[0]}
                for xy in self.logs.copy():
                    if (xy, self.done[xy][0]) not in valid:
                        self.logs.remove(xy)
                        self.done.pop(xy)
                for xy, (name, why) in self.history[self.seed][0].items():
                    if (xy, name) in valid and xy not in self.done:
                        self.done[xy] = (name, why)
                        self.logs.append(xy)
                self.pending = self.plan = None
                self.fight = False
                self.reason = "已切换候选"
            elif self.seed is not None:
                self.__init__()
            self.seed = seed
            if self.day not in self.starts and not self.day3:
                self.setday(self.day, now, "估算")
        self.options = options
        self.pool, self.earth = catalog
        self.base = options[int(self.key)]
        self.dirty = True

    def resume(self, now):
        if self.pause_at is None:
            return
        if self.day in self.starts:
            self.starts[self.day] += max(0.0, now - self.pause_at)
        self.pause_at = None
        self.dirty = True

    def toggle_pause(self, now):
        if self.pause_at is not None:
            self.resume(now)
        elif self.day in self.starts and not self.day3 and self.elapsed(now) < 840:
            self.pause_at = now
        else:
            return False
        return True

    def elapsed(self, now):
        if self.pause_at is not None:
            now = self.pause_at
        # Keep exact phase boundaries stable when subtracting fractional timestamps.
        return max(0, int(now - self.starts.get(self.day, now) + 1e-7))

    def calibrate(self, seconds, now):
        if self.pause_at is not None:
            now = self.pause_at
        self.starts[self.day] = now - max(0, min(840, self.elapsed(now) + seconds))
        self.mode[self.day] = "校准"
        self.dirty = True

    def resetpos(self):
        self.pos = self.lock = self.trial = self.pending = None
        self.last = -100
        self.dirty = True

    def point(self, spots, t, now):
        hit = choose(spots, t, self.which, self.lock)
        if not hit:
            self.trial = None
            return
        p, c = hit
        if (
            self.trial is None
            or c != self.trial[1]
            or math.dist(p, self.trial[0]) > 16
            or now - self.trial[2] > 1.4
        ):
            self.trial = (p, c, now)
            return
        self.trial = (p, c, now)
        if self.pos and now - self.last < 2 and math.dist(p, self.pos) > 55:
            return
        self.lock = c
        if not self.pos:
            self.dirty = True
        self.pos = p
        self.last = now
        if self.pending is not None:
            event = self.pending
            self.pending = None
            if now - event <= 28:
                self.autoclear(p, now)

    def mark(self, xy, name, why):
        xy = tuple(xy)
        if xy in self.done:
            return
        self.done[xy] = (name, why)
        self.logs.append(xy)
        self.reason = why + " · " + name
        self.dirty = True

    def undo(self):
        self.pending = None
        if self.logs:
            name, _ = self.done.pop(self.logs.pop())
            self.reason = "已恢复候选 · " + name
            self.dirty = True

    def skip(self):
        self.pending = None
        if self.plan:
            d = self.plan["days"][self.day]
            if len(d) > 2:
                self.mark(d[1]["xy"], d[1]["name"], "手动跳过")

    def autoclear(self, p, now):
        if not self.base or self.day3:
            return False
        if (
            math.dist(p, self.base["days"][self.day][-1]["xy"]) < 34
            and self.elapsed(now) > 550
        ):
            return False
        matches = sorted(
            (
                (math.dist(p, s.xy), i, s)
                for i, s in enumerate(self.pool)
                if s.kind in ("boss", "poi", "gaol", "cellar", "castle")
                and s.xy not in self.done
            ),
            key=lambda u: u[0],
        )
        if (
            not matches
            or matches[0][0] > 36
            or len(matches) > 1
            and matches[1][0] < matches[0][0] + 12
        ):
            self.reason = "目标不明确 · 可手动跳过"
            return False
        s = matches[0][2]
        if s.kind in ("castle", "cellar"):
            return False
        self.mark(s.xy, s.title, "推定已击败")
        return True

    def combat(self, event, now):
        self.fight = event == "fight"
        if self.fight:
            self.pending = None
        if event == "empty" and self.base and not self.day3:
            if self.pos and now - self.last < 5 and self.autoclear(self.pos, now):
                self.pending = None
            else:
                self.pending = now
        if self.pending is not None and now - self.pending > 28:
            self.pending = None

    def due(self, now):
        if self.dirty or not self.plan or self.options[int(self.key)] is not self.base:
            return True
        moved = (
            self.pos and math.dist(self.plan["days"][self.day][0]["xy"], self.pos) > 14
        )
        return now - self.recalc >= (1.4 if moved else 9)

    def refresh(self, now, force=False, cancel=None):
        if not self.base or self.day3:
            self.plan = None
            return None
        elapsed = self.elapsed(now)
        base = self.options[int(self.key)]
        if base is not self.base:
            self.base = base
            self.dirty = True
        if not force and not self.due(now):
            return self.plan
        old = None
        if self.plan:
            d = self.plan["days"][self.day]
            if len(d) > 2:
                old = tuple(d[1]["xy"])
        self.dirty = False
        self.recalc = now
        if not self.pos and not self.done and elapsed < 50:
            self.plan = base
        else:
            pos = self.pos or tuple(base["days"][self.day][0]["xy"])
            self.plan = replan(
                base,
                self.day,
                pos,
                elapsed,
                self.pool,
                self.earth,
                self.done,
                self.key,
                old,
                cancel,
            )
            self.plan["assumed"] = not self.pos
            self.plan["omitted"] = set(self.done)
            self.plan["days"][self.day][0]["name"] = (
                "最近定位" if self.pos else "假定起点"
            )
        return self.plan


class RouteJob:
    # Never compute live routes in the Qt event loop. A single result is polled
    # by the UI, so there is no queue of stale jobs when opening the map often.
    def __init__(self, run, now):
        self.owner = run
        self.started = now
        self.cancel = threading.Event()
        self.result = Future()
        self.stamp = self.signature(run)
        snapshot = copy.copy(run)
        for name in ("starts", "mode", "done"):
            setattr(snapshot, name, getattr(run, name).copy())

        # Base routes, previous plans and the POI catalog are read-only inputs.
        def compute():
            try:
                snapshot.refresh(now, force=True, cancel=self.cancel)
                self.result.set_result(snapshot)
            except Exception as err:
                self.result.set_exception(err)

        threading.Thread(target=compute, name="AtlasRoute", daemon=True).start()

    @staticmethod
    def signature(r):
        return (
            r.seed,
            r.day,
            r.day3,
            r.key,
            r.starts.get(r.day),
            tuple(r.done),
            r.which,
        )

    def valid(self, run):
        return (
            run is self.owner
            and self.stamp == self.signature(run)
            and not self.cancel.is_set()
        )

    def apply(self, run):
        if not self.valid(run):
            return
        snap = self.result.result()
        if bool(run.pos) != bool(snap.pos):
            return
        run.base, run.plan = snap.base, snap.plan
        run.recalc, run.dirty = snap.recalc, False
