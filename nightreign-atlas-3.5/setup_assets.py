"""Prepare the pinned upstream detector, its assets and offline test fixtures."""
import argparse
import hashlib
from pathlib import Path, PurePosixPath
import shutil
import tempfile
import urllib.request
import zipfile

BASE = Path(__file__).resolve().parent
REV = "4a6bc6aaf8269e191ab80f67fadc02f78448b09c"
URL = f"https://codeload.github.com/NeuraXmy/nightreign-overlay-helper/zip/{REV}"
EXPECTED = "2b3bfa51596bbfc9a5268a1081be9f3e7a0a19df722b0a0b5165d78322c09bcc"
SAMPLES = {f"tests/data/map_detect/{n}.jpg" for n in (3, 12, 16, 187, 235, 262, 273)}


def destination(name):
    if name in SAMPLES:
        return Path("samples") / PurePosixPath(name).name
    if name in {"LICENSE", "README.md"}:
        return Path("src") / ("UPSTREAM-" + name)
    if not name.startswith("src/nightreign_overlay/"):
        return None
    if name.endswith(".py") or name.startswith((
        "src/nightreign_overlay/plugins/map_detect/data/",
        "src/nightreign_overlay/plugins/day_timer/templates/",
        "src/nightreign_overlay/plugins/day_timer/tutorial/",
        "src/nightreign_overlay/resources/licenses/",
    )):
        return Path(name)
    return None


def extract(path):
    with path.open("rb") as raw:
        if hashlib.file_digest(raw, "sha256").hexdigest() != EXPECTED:
            raise ValueError("Unexpected upstream archive. No files extracted.")
    prefix = f"nightreign-overlay-helper-{REV}/"
    with zipfile.ZipFile(path) as z:
        for item in z.infolist():
            if item.is_dir() or not item.filename.startswith(prefix):
                continue
            selected = destination(item.filename[len(prefix):])
            if selected is None:
                continue
            target = BASE / selected
            if not target.resolve().is_relative_to(BASE):
                raise ValueError("Unsafe file path")
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(item) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
    (BASE / "local").mkdir(exist_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Use a previously downloaded, pinned GitHub ZIP")
    args = parser.parse_args()
    if args.archive:
        extract(args.archive)
    else:
        print("Downloading Nightreign Overlay Helper v1.1.2 from GitHub ...", flush=True)
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "source.zip"
            with urllib.request.urlopen(URL, timeout=120) as response, archive.open("wb") as dest:
                shutil.copyfileobj(response, dest)
            extract(archive)
    print("Verified and prepared the map detector and samples.")
