"""Install checksum-pinned Community Fish Detector weights at build time."""

import hashlib
import os
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen

MODEL_URL = (
    "https://github.com/filippovarini/community-fish-detector/releases/download/"
    "2026.07.06-release/cfd-rf-detr-nano-640-2026.02.02.cp-011.20260706-release.pth"
)
MODEL_SHA256 = "e3eac301b778e251c3826eae247cc783e1f2dab3fd71a18de92bf3e8999c6f10"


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
