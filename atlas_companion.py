"""Independent session hints, key detours and quiet local Chinese speech."""

from __future__ import annotations
import math, logging
from dataclasses import dataclass
from atlas_tide import PHASES


class Expedition:
    """Observe stable HUD values only. A one-level loss, pause or map close cannot start a run."""

    def __init__(self):
        self.peak = 0
        self.low = 0
        self.low_at = -100

    def observe(self, value, now, late=False):
        if value is None:
            self.low = 0
            return False
        if value.level == 1 and (self.peak >= 4 or late):
            if self.low == 0 or now - self.low_at > 3.5:
                self.low_at = now
                self.low = 0
            self.low += 1
            if self.low >= 3 and now - self.low_at >= 0.55:
                self.__init__()
                return True
        else:
            self.low = 0
        self.peak = max(self.peak, value.level)
        return False


class DayVotes:
    def __init__(self):
        self.prev = self.reported = None
        self.at = self.sent = -100
        self.misses = 0

    def see(self, hit, now):
        if not hit:
            self.misses += 1
            # A distinct DAY 1 can follow an early quit even at level 1.
            # A frozen banner or a couple of dropped frames cannot re-arm it.
            if self.reported == 1 and self.misses >= 3 and now - self.at >= 5:
                self.reported = None
            return None
        if hit == 1 and now - self.at > 22:
            self.reported = None
        self.misses = 0
        match = hit == self.prev and now - self.at < 1.35
        self.prev, self.at = hit, now
        if match and hit != self.reported:
            self.reported, self.sent = hit, now
            return hit
        return None


@dataclass(frozen=True)
class Detour:
    source: tuple
    prison: tuple
    place: str
    enemy: str
    extra: float


def night(pins, day):
    return next((p for p in pins if p.kind == "night" and p.text.startswith(f"D{day + 1} ")), None)


def key_detour(pins, pos, day, done=()):
    target = night(pins, day)
    if not pos or not target:
        return None
    best = None
    for site in pins:
        if site.feature not in ("要塞", "大教堂") or site.pos in done:
            continue
        for goal in pins:
            if goal.feature != "监牢" or goal.pos in done:
                continue
            to_site = math.dist(pos, site.pos)
            to_gaol = math.dist(site.pos, goal.pos)
            back = math.dist(goal.pos, target.pos)
            extra = max(0, to_site + to_gaol + back - math.dist(pos, target.pos))
            score = extra + 0.48 * to_site + 0.18 * to_gaol
            if best is None or score < best[0]:
                best = score, Detour(site.pos, goal.pos, site.feature, goal.text, extra)
    return best[1] if best else None


def bearing(origin, goal):
    dx, dy = goal[0] - origin[0], goal[1] - origin[1]
    d = math.hypot(dx, dy)
    if d < 36:
        return "就在附近"
    direction = ("东", "东南", "南", "西南", "西", "西北", "北", "东北")[
        round(math.atan2(dy, dx) * 4 / math.pi) % 8
    ]
    distance = "较近" if d < 115 else "距离适中" if d < 235 else "较远"
    return f"在{direction}边，{distance}"


class Cues:
    """One cue per distinct trigger. No global cooldown or per-run quota."""

    def __init__(self):
        self.used = set()
        self.waiting = {}
        self.queue = []
        self.active_seed = None

    def poll(self, run, pins, now, confirmed, allow, intel=None, prefs=None, busy=False):
        prefs = prefs or {}
        d = run.day
        if self.active_seed != run.seed:
            self.queue.clear()
            self.active_seed = run.seed
        if not allow or not confirmed:
            self.queue.clear()
            return None
        epoch = 2 if run.day3 else d
        self.queue = [entry for entry in self.queue if entry[1] == epoch and entry[2] > now]

        def emit(code, text, ttl=30, urgent=False):
            if code in self.used or any(e[3] == code for e in self.queue):
                return
            entry = (text, epoch, now + ttl, code)
            if urgent:
                self.queue.insert(0, entry)
            else:
                self.queue.append(entry)

        def pop():
            if busy or not self.queue:
                return None
            line, _, _, key = self.queue.pop(0)
            self.used.add(key)
            return line

        if run.day3:
            if intel:
                emit("nightlord", f"夜王，{intel.lord}。推荐{intel.weak}。")
            return pop()
        if d not in (0, 1) or d not in run.starts:
            return None
        elapsed = run.elapsed(now)
        boss = night(pins, d)
        if not boss:
            return None
        fresh = run.pos and 0 <= now - run.last <= 25
        reliable = run.mode.get(d) in ("横幅", "手动", "校准")

        def valid(code):
            if code == (d, "first"):
                return (
                    reliable
                    and prefs.get("speak_first", True)
                    and 1 <= PHASES[0][0] - elapsed <= 45
                )
            if code == (d, "shrink"):
                return reliable and 1 <= PHASES[2][0] - elapsed <= 45
            if code[0] in ("treasure", "bugs"):
                k = code[0]
                return (
                    prefs.get(k, True)
                    and prefs.get("speak_near" if k == "treasure" else "speak_bug", k == "treasure")
                    and fresh
                    and math.dist(run.pos, code[1]) <= 24
                )
            return True

        self.queue = [e for e in self.queue if valid(e[3])]
        if reliable:
            for phase, code, name in ((0, "first", "第一次缩圈"), (2, "shrink", "最后一次缩圈")):
                if phase == 0 and not prefs.get("speak_first", True):
                    continue
                left = PHASES[phase][0] - elapsed
                if 1 <= left <= 45:
                    msg = f"{name}即将开始。"
                    emit((d, code), msg, left, True)
        if (d, "intro") not in self.used:
            start = self.waiting.setdefault(d, now)
            if now - start >= (1.2 if fresh else 5):
                name = (
                    boss.text.split(maxsplit=1)[-1]
                    .replace(" + ", "和")
                    .replace("･", "")
                    .replace("&", "和")
                )
                msg = ("第一夜，" if d == 0 else "第二夜，") + name + "。"
                if intel and intel.nights[d]:
                    msg += "推荐" + "，以及".join(x[1] for x in intel.nights[d]) + "。"
                if fresh:
                    msg += "集合点" + bearing(run.pos, boss.pos) + "。"
                elif elapsed <= 150 and run.base and d == 0:
                    msg += (
                        "从落点看，集合点" + bearing(run.base["days"][0][0]["xy"], boss.pos) + "。"
                    )
                elif elapsed <= 150 and d == 1 and night(pins, 0):
                    msg += "从第一夜看，集合点" + bearing(night(pins, 0).pos, boss.pos) + "。"
                emit((d, "intro"), msg)
        if intel:
            if intel.event and intel.event_day == d + 1:
                emit((d, "event"), f"今天可能出现，{intel.event.replace('Boss', '首领')}。")
            if fresh and now - run.last <= 2.5:
                for k, spots, text in (
                    ("treasure", intel.treasure, "附近有宝藏参考点。"),
                    ("bugs", intel.bugs, "附近可能有护符虫。"),
                ):
                    if not prefs.get(k, True) or not prefs.get(
                        "speak_near" if k == "treasure" else "speak_bug", k == "treasure"
                    ):
                        continue
                    for pt in spots:
                        if math.dist(run.pos, pt) <= 24:
                            emit((k, pt), text, 12)
        line = pop()
        if line and reliable:
            for phase, name in ((0, "第一次缩圈"), (2, "最后一次缩圈")):
                left = PHASES[phase][0] - elapsed
                if line.startswith(name) and left > 0:
                    line = line.replace(name + "即将开始", f"还有{left}秒，" + name)
                    if fresh:
                        line += "按最近定位，集合点" + bearing(run.pos, boss.pos) + "。"
        return line


class Speaker:
    """Qt's non-blocking Windows voice. No network, microphone or volume changes."""

    def __init__(self):
        self.tts = None
        self.failed = False
        self.pack = None
        self.offline = True
        self.last_voice = ""
        try:
            from atlas_doubao import LocalPack, PACK
            if (PACK / "lines.json").is_file() and any(PACK.glob("*.wav")):
                self.pack = LocalPack()
        except Exception:
            logging.exception("Local pack unavailable, will try Windows speech")

    def prepare(self):
        if self.tts is not None:
            return True
        if self.failed:
            return False
        try:
            from PyQt6.QtTextToSpeech import QTextToSpeech

            for engine in ("sapi", "winrt"):
                if engine not in QTextToSpeech.availableEngines():
                    continue
                t = QTextToSpeech(engine)
                locale = next((l for l in t.availableLocales() if l.name() == "zh_CN"), None)
                if not locale:
                    continue
                t.setLocale(locale)
                if (
                    t.locale().name() == "zh_CN"
                    and t.availableVoices()
                    and t.state() == t.State.Ready
                ):
                    t.setRate(0.16)
                    t.setVolume(0.80)
                    self.tts = t
                    return True
        except Exception:
            logging.exception("Chinese speech initialization")
        self.failed = True
        return False

    def busy(self):
        if self.pack and self.pack.busy():
            return True
        return self.tts is not None and self.tts.state() in (
            self.tts.State.Speaking,
            self.tts.State.Paused,
            self.tts.State.Synthesizing,
        )

    def say(self, text):
        if self.busy():
            return False
        if self.offline and self.pack:
            try:
                if self.pack.play(text):
                    self.last_voice = "离线语音"
                    return True
            except Exception:
                logging.exception("Offline playback failed")
                self.pack.stop()
        self.last_voice = "系统语音"
        if self.prepare():
            try:
                if self.tts.state() == self.tts.State.Ready:
                    self.tts.say(text)
                    return True
            except Exception:
                logging.exception("Voice unavailable")
        return False

    def stop(self):
        if self.pack:
            self.pack.stop()
        if self.tts is not None:
            try:
                if self.tts.state() != self.tts.State.Ready:
                    self.tts.stop()
            except Exception:
                logging.exception("Voice stop")
