"""Read local image paths, including Unicode paths on Windows."""
from pathlib import Path

import cv2
import numpy as np


def read_bgr(path):
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    if not data:
        return None
    return cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
