from pathlib import Path
import sys, os, time, math
import numpy as np, cv2
from atlas_core import *
from atlas_win import area, logical
from atlas_view import draw_pins
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QImage, QPainter

Q = QApplication([])
w = Path(os.environ.get("WORKDIR", Path(__file__).resolve().parent / "local"))
r = Path(__file__).resolve().parent / "samples"
reader = Reader()
frames = 0
matched = 0
misses = []
errors = []
elapsed = []
for pic in ("3", "12", "16", "187", "235", "262", "273"):
    raw = cv2.cvtColor(cv2.imread(str(r / (pic + ".jpg"))), cv2.COLOR_BGR2RGB)
    rgb = cv2.resize(raw, (1485, 1485))
    reader.reset()
    assert not reader.read(rgb, 10)
    t = reader.read(rgb, 10.7)
    if not t:
        print(pic, "failed recognize", reader.state)
        continue
    print(pic, reader.options[0][0], flush=True)
    assert int(pic) == reader.options[0][0]
    matched += 1
    pins = reader.options[0][1]
    assert len([p for p in pins if p.kind == "night"]) == 2
    for i, (z, xc, yc) in enumerate(
        [
            (1.25, 360, 390),
            (1.6, 370, 400),
            (2, 445, 415),
            (2, 460, 418),
            (2, 487, 421),
            (2, 535, 432),
            (2.5, 570, 430),
            (3, 370, 360),
            (4, 442, 344),
            (5, 460, 330),
            (2, 250, 200),
            (1, 375, 375),
        ]
    ):
        dx = -(z - 1) * xc
        dy = -(z - 1) * yc
        frame = cv2.warpAffine(rgb, mat((z, dx, dy), 1485 / N), (1485, 1485))
        frame = cv2.convertScaleAbs(frame, alpha=0.92, beta=8)
        frame[-290:, :290] = rgb[-290:, :290]
        cv2.circle(frame, (740, 740), 26, (195, 191, 163), 4)
        tic = time.monotonic()
        t = reader.read(frame, 11 + i * 0.25)
        elapsed.append(round((time.monotonic() - tic) * 1000))
        frames += 1
        if not t:
            misses.append((pic, i))
            continue
        ds = []
        for p in pins:
            a = project(p.pos, (z, dx, dy))
            b = project(p.pos, t)
            if min(a) > 0 and max(a) < 750:
                ds.append(math.dist(a, b) * 1485 / N)
        errors.append(max(ds or [0]))
        if pic == "12" and i in (0, 3, 11):
            q = QImage(frame.data, 1485, 1485, frame.strides[0], QImage.Format.Format_RGB888).copy()
            paint = QPainter(q)
            draw_pins(
                paint,
                1485,
                pins,
                t,
                dict.fromkeys(["night", "heal", "site", "boss", "on"], True)
                | dict(size=100, density=0, opacity=93),
            )
            paint.end()
            q.scaledToWidth(700, Qt.TransformationMode.SmoothTransformation).save(
                str(w / f"overlay{i}.png")
            )
    for bad in (
        np.zeros_like(rgb),
        np.random.default_rng(1).integers(0, 255, (750, 750, 3), dtype=np.uint8),
    ):
        assert reader.read(bad, 18) == None
    assert reader.read(rgb, 20) == ID
assert matched == 7 and frames == 84 and not misses and max(errors) < 7
print(
    "maps,frames,misses,maxerr,mt,p90",
    matched,
    frames,
    misses,
    max(errors),
    np.median(elapsed),
    np.percentile(elapsed, 90),
)
