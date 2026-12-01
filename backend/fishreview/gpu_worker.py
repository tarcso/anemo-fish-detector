"""Cloud Run job entry point for GPU video analysis."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import torch
from google.cloud import storage

from .analysis import analyze_video, summarize
from .gpu_analysis import MAX_RESULT_BYTES
from .uploads import GoogleUploadCloud


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bucket")
    parser.add_argument("input_path")
    parser.add_argument("generation", type=int)
    parser.add_argument("output_path", nargs="?")
    parser.add_argument(
        "--publish", nargs=4, metavar=("PROJECT", "SIGNER", "VIDEO", "LEASE")
    )
    args = parser.parse_args()
    if args.publish:
        project, signer, video_id, lease = args.publish
        cloud = GoogleUploadCloud(project, args.bucket, signer)
        record = cloud.get(video_id)
        if (
            not record
            or record.get("analysis_lease") != lease
            or record.get("object_path") != args.input_path
            or str(record.get("generation")) != str(args.generation)
            or not cloud.renew_analysis(video_id, lease)
        ):
            raise ValueError("Invalid analysis reservation.")
        try:
            result = detect(args)
            result["duration"] = record["duration"]
            result["summary"] = summarize(result["detections"], record["duration"])
            cloud.write_analysis(record, result, lease)
        except Exception:
            cloud.release_analysis(video_id, lease)
            raise
        return
    result = detect(args)
    data = json.dumps(result, separators=(",", ":"), allow_nan=False).encode()
    if len(data) > MAX_RESULT_BYTES:
        raise ValueError("GPU result exceeds storage limit.")
    storage.Client().bucket(args.bucket).blob(args.output_path).upload_from_string(
        data, content_type="application/json", if_generation_match=0, timeout=30
    )


def detect(args):
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable.")
    bucket = storage.Client().bucket(args.bucket)
    with TemporaryDirectory() as directory:
        path = str(Path(directory) / "video")
        bucket.blob(args.input_path, generation=args.generation).download_to_filename(
            path, if_generation_match=args.generation, timeout=30
        )
        return analyze_video(path, "/app/models/cfd-nano.pth", device="cuda")


if __name__ == "__main__":
    main()
