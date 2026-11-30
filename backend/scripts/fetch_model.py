"""Install checksum-pinned underwater YOLO weights at build time."""

import hashlib
import os
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen

MODEL_URL = (
    "https://huggingface.co/dronefreak/brackish-yolov8s/resolve/"
    "53d3a378bf5a3c65fd9d438bc34f04b01bf186f5/best.pt"
)
MODEL_SHA256 = "2a96029dbbe0477e3cf6dc9f0427d0400037c884ff4d4b4573e4dfe0de86090b"


def fetch_model(url: str, target: Path, checksum: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            with urlopen(url, timeout=60) as response:
                while chunk := response.read(1024 * 1024):
                    digest.update(chunk)
                    temporary.write(chunk)
            if digest.hexdigest() != checksum:
                raise ValueError("Model checksum mismatch.")
            os.replace(temporary_path, target)
        finally:
            temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    fetch_model(MODEL_URL, Path(sys.argv[1]), MODEL_SHA256)
