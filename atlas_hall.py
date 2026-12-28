"""Roundtable detection from a small, normalized bottom-right HUD region."""

import cv2
import numpy as np

# Normalized to a 1920x1080 client. No scene colors or background images.
BOX = (1664, 988, 1878, 1042)


def _crescent():
    # The broken crescent has a thick left rim, a gap and a short lower arc.
    shape = np.zeros((30, 30), np.float32)
    cv2.ellipse(shape, (14, 16), (10, 10), 0, 145, 256, 1.0, 2)
    cv2.ellipse(shape, (14, 16), (10, 10), 0, 69, 119, 0.9, 2)
    for x, y, w in (
        (8, 10, 1.0),
        (9, 13, 0.7),
        (7, 15, 0.9),
        (11, 23, 0.8),
        (18, 7, 0.6),
        (21, 6, 0.5),
        (22, 11, 0.7),
        (22, 19, 0.5),
    ):
        cv2.circle(shape, (x, y), 1, w, -1)
    return cv2.GaussianBlur(shape, (5, 5), 1.2)


_MOON = _crescent()


def at_table(gray):
    # Require the icon, an empty dark middle, and a right-aligned number.
    # The in-expedition rune icon is a complete rosette at the TOP right.
    roi = cv2.GaussianBlur(gray[:, :56].astype(np.float32), (5, 5), 1.2)
    _, score, _, (x, y) = cv2.minMaxLoc(
        cv2.matchTemplate(roi, _MOON, cv2.TM_CCOEFF_NORMED)
    )
    if score < 0.72 or abs(x - 13) > 8 or abs(y - 11) > 7:
        return False
    blank = gray[y + 5 : y + 26, x + 36 : x + 80]
    digits = gray[y + 5 : y + 26, x + 165 : x + 185]
    bg, noise = cv2.meanStdDev(blank)
    base = float(bg[0, 0])
    if base > 90 or float(noise[0, 0]) > 13:
        return False
    ink = base + 25
    num = np.count_nonzero(digits > ink)
    return bool(14 <= num <= 250 and roi[y : y + 30, x : x + 30].max() > base + 20)


class Roundtable:
    """Debounce entry and departure, never count absence as a new run."""

    def __init__(self):
        self.inside = False
        self.next = -100.0
        self.pending = None

    def interrupt(self):
        # A focus change is not a scene transition.
        self.pending = None
        self.next = -100.0

    def see(self, present, now):
        self.next = now + (0.76 if present == self.inside else 0.35)
        if present == self.inside:
            self.pending = None
            return False
        if self.pending is None or now - self.pending > 2.2:
            self.pending = now
            return False
        if now - self.pending < 0.30:
            return False
        self.inside = present
        self.pending = None
        return True
