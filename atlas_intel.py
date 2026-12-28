"""Expedition facts, for base game maps. No new capture or I/O on the render path."""

from dataclasses import dataclass

# Damage types are *relative* recommendations for ordinary encounters, not bonus promises.
# https://mmachida.github.io/nightreigndb/
# https://nightfarerledger.com/codex/bosses/centipede-demon
TIPS = {
    "腐烂树灵": "火",
    "黑夜骑兵": "突刺或雷",
    "接肢君王": "物理，避圣",
    "铃珠猎人": "突刺或雷",
    "战地老将": "突刺",
    "偏地老将": "突刺",
    "王室幽魂": "斩击",
    "女王&剑圣": "火或斩击",
    "弗雷迪亚": "打击",
    "贪食魔龙": "雷",
    "蚯蚓脸": "斩击，避圣",
    "熔铁恶魔": "打击，避火",
    "石像鬼": "打击",
    "唤声船": "圣或打击",
    "百足恶魔": "魔力，避火",
    "熔炉&河马": "火或雷",
    "舞娘": "圣",
    "大土龙": "打击，避火",
    "龙人士兵": "斩击",
    "古龙": "突刺，避雷",
    "死鸟": "圣或打击",
    "坠星成兽": "元素伤害",
    "双神皮": "斩击",
    "无名王者": "先雷，落地换圣",
    "龙装骑兵": "突刺或魔力",
    "大树骑兵": "雷",
    "恶兆妖鬼": "斩击",
}
LORD_TIPS = (
    "圣，避火",
    "毒，避雷",
    "火",
    "雷，避火",
    "圣或火",
    "雷，避圣",
    "火",
    "圣，二阶段也可用雷",
)

# Approximate base-terrain reference coordinates, registered to 750x750.
# https://kamikouryaku.net/nightreign_eldenring/?スカラベ
# https://thefifthmatt.github.io/nightreign/ (actual scarab roll is per expedition)
SCARABS = (
    (268, 134),
    (396, 144),
    (435, 157),
    (218, 187),
    (570, 198),
    (270, 230),
    (415, 254),
    (241, 262),
    (527, 280),
    (302, 314),
    (358, 327),
    (143, 366),
    (449, 378),
    (178, 382),
    (298, 390),
    (444, 411),
    (176, 422),
    (151, 452),
    (492, 478),
    (615, 491),
    (250, 511),
    (307, 516),
    (220, 521),
    (349, 538),
    (508, 553),
    (591, 573),
    (220, 586),
    (362, 597),
    (176, 611),
)


def possible(earth, x, y):
    # Exclude changed quadrants conservatively. No DLC data inferred.
    if earth == 0:
        return True
    if earth == 1:
        return x > 375 or y > 365
    if earth == 2:
        return x < 205 or x > 495 or y > 350
    if earth == 3:
        return x < 385 or y < 365
    if earth == 5:
        return x > 395 or y < 325
    return False


@dataclass(frozen=True)
class Intel:
    lord: str
    weak: str
    nights: tuple
    event_day: int
    event: str
    treasure: tuple
    bugs: tuple

    def lines(self):
        return (
            f"夜王   {self.lord}   ·   {self.weak}",
            *(
                f"D{k + 1}   " + "   /   ".join(f"{name} · {tip}" for name, tip in row)
                for k, row in enumerate(self.nights)
            ),
        )

    def forecast(self):
        return f"D{self.event_day} 可能出现 {self.event}" if self.event else "未记录特殊事件"


def describe(info, p, positions):
    if p.nightlord not in range(8) or p.earth_shifting not in (0, 1, 2, 3, 5):
        return None
    nights = []
    for day in (1, 2):
        names = [info.get_name(getattr(p, f"day{day}_{k}boss")) for k in ("", "extra_")]
        nights.append(
            tuple((name, TIPS.get(name, "待核实")) for name in names if name and name != "无")
        )
    flag = p.event_flag
    day = 1 if 7700 <= flag <= 7707 else 2 if 7720 <= flag <= 7727 else 0
    if flag in (7705, 7725):
        event = info.get_name(p.event_value)
    elif flag in (7706, 7726) and p.event_value == 3090:
        event = "古代法师塔"
    else:
        event = (info.get_name(flag) or "").removeprefix("Day1").removeprefix("Day2") if day else ""
    return Intel(
        info.get_name(100000 + p.nightlord),
        LORD_TIPS[p.nightlord],
        tuple(nights),
        day,
        event or "",
        tuple(tuple(pt) for pt in positions.get((p.earth_shifting, p.treasure), ())),
        tuple(pt for pt in SCARABS if possible(p.earth_shifting, *pt)),
    )
