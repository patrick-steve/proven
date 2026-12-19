"""Build the Daytona snapshots the tiles start from (run once):  .venv/bin/python proven/build_images.py

BARE  = Python 3.12, nothing else            -> proven-bare-py312
OLDER = Python 3.11, pandas 1.5.3, numpy<2   -> proven-older-py311-pd153
NEWER = Daytona's default image (Python 3.14, pandas 2.3), no build needed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402  (loads DAYTONA_API_KEY from .env)
from daytona.v0 import CreateSnapshotParams, Image  # noqa: E402

IMAGES = {
    "proven-bare-py312": Image.debian_slim("3.12"),
    "proven-older-py311-pd153": Image.debian_slim("3.11").pip_install(["pandas==1.5.3", "numpy<2", "matplotlib<3.9"]),
}

if __name__ == "__main__":
    d = core.daytona()
    for name, img in IMAGES.items():
        try:
            d.snapshot.get(name)
            print(f"{name}: already built")
        except Exception:
            d.snapshot.create(CreateSnapshotParams(name=name, image=img), on_logs=lambda l: print(l, end=""))
            print(f"{name}: built")
