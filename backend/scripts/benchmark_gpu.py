"""Run a bounded, one-off GPU inference benchmark without serving traffic."""

import argparse
import json
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from time import perf_counter

import torch
from google.cloud import storage

from fishreview.analysis import analyze_video


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bucket")
    parser.add_argument("object_name")
    args = parser.parse_args()
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable; refusing to benchmark CPU fallback.")
    with tempfile.TemporaryDirectory() as directory:
        clip = Path(directory) / "short.mp4"
        long_clip = Path(directory) / "long.mp4"
        storage.Client().bucket(args.bucket).blob(
            args.object_name
        ).download_to_filename(clip)
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-stream_loop",
                "-1",
                "-i",
                str(clip),
                "-t",
                "60",
                "-c",
                "copy",
                str(long_clip),
            ],
            check=True,
            timeout=30,
        )
        for path in (clip, long_clip):
            start = perf_counter()
            result = analyze_video(path, "/app/models/cfd-nano.pth", device="cuda")
            print(
                json.dumps(
                    {
                        "clip": path.name,
                        "gpu": torch.cuda.get_device_name(),
                        "seconds": round(perf_counter() - start, 2),
                        "tracks": Counter(d["track_id"] for d in result["detections"]),
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    main()
