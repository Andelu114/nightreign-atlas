"""Packaged Chinese prompts. Decode locally and concatenate before async playback."""

import json
import logging
import re
import time
import wave
from pathlib import Path

PACK = Path(__file__).resolve().parent / "doubao"
CIRCLE = re.compile(r"还有([1-9]|[1-3][0-9]|4[0-5])秒，(第一次|最后一次)缩圈。")
GPS = re.compile(
    r"(从落点看，|从第一夜看，|按最近定位，)?集合点(?:就在附近|在(东南|西南|西北|东北|东|南|西|北)边，(较近|距离适中|较远))。$"
)
SOURCES = {"从落点看，": 14, "从第一夜看，": 15, "按最近定位，": 13}
DIRECTIONS = ("东", "东南", "南", "西南", "西", "西北", "北", "东北")
DEMO = "第一夜，蚯蚓脸。推荐斩击，避开圣属性。集合点在西北边，较远。"


def resolve(text, table):
    text = text.replace("推荐斩击，避开圣属性。", "推荐斩击，避圣。")
    nav = GPS.search(text)
    core = text[: nav.start()] if nav else text
    timer = CIRCLE.fullmatch(core)
    if timer:
        seconds = int(timer[1])
        first = timer[2] == "第一次"
        far = nav and nav[3] == "较远"
        if seconds == 45:
            parts = ["first45" if first else "far45" if far else "last45"]
        else:
            parts = [f"sec{seconds}", "nav16" if first else "nav17"]
    elif core in table:
        parts = [table[core]]
    else:
        return []
    if nav:
        source, direction, distance = nav.groups()
        if source:
            parts.append(f"nav{SOURCES[source]}")
        if not direction:
            parts.append("nav0")
        else:
            parts.append(f"nav{1 + DIRECTIONS.index(direction)}")
            parts.append(
                {
                    "较近": "nav9",
                    "距离适中": "nav10",
                    "较远": (
                        "navrush" if seconds <= 15 else "navfar" if first else "nav12"
                    )
                    if timer
                    else "nav11",
                }[distance]
            )
    return parts


class LocalPack:
    def __init__(self):
        self.sink = self.buffer = None
        self.until = 0.0
        self.table = json.loads((PACK / "lines.json").read_text(encoding="utf8"))
        self.samples = {}
        for key in (
            set(self.table.values())
            | {f"nav{i}" for i in range(22)}
            | {f"sec{i}" for i in range(1, 46)}
            | {"first45", "last45", "far45", "navfar", "navrush"}
        ):
            if not re.fullmatch("[a-z0-9]+", key):
                continue
            try:
                with wave.open(str(PACK / (key + ".wav"))) as src:
                    if src.getparams()[:3] != (1, 2, 24000) or not (
                        2400 < src.getnframes() < 288000
                    ):
                        continue
                    data = src.readframes(src.getnframes())
                    if len(data) == src.getnframes() * 2:
                        self.samples[key] = data
            except (OSError, wave.Error, EOFError):
                logging.warning("Unavailable audio %s", key)

    def render(self, text):
        keys = resolve(text, self.table)
        if not keys or not all(k in self.samples for k in keys):
            return None
        return (b"\0\0" * 1440).join(self.samples[k] for k in keys)

    def busy(self):
        if self.sink is None:
            return False
        from PyQt6.QtMultimedia import QAudio

        if (
            self.sink.state() == QAudio.State.ActiveState
            and time.monotonic() < self.until
        ):
            return True
        self.stop()
        return False

    def stop(self):
        if self.sink is not None:
            self.sink.reset()
            self.sink.deleteLater()
            self.sink = None
        if self.buffer is not None:
            self.buffer.close()
            self.buffer = None

    def play(self, text):
        from PyQt6.QtMultimedia import QAudioFormat, QAudioSink, QAudio, QMediaDevices
        from PyQt6.QtCore import QBuffer, QIODevice

        data = self.render(text)
        if not data:
            return False
        device = QMediaDevices.defaultAudioOutput()
        fmt = QAudioFormat()
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        fmt.setChannelCount(1)
        fmt.setSampleRate(24000)
        if device.isNull() or not device.isFormatSupported(fmt):
            return False
        self.stop()
        self.buffer = QBuffer()
        self.buffer.setData(data + bytes(4800))
        self.buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        self.sink = QAudioSink(device, fmt)
        self.sink.setVolume(0.82)
        self.until = time.monotonic() + len(data) / 48000 + 1.2
        self.sink.start(self.buffer)
        if self.sink.error() != QAudio.Error.NoError:
            self.stop()
            return False
        return True
