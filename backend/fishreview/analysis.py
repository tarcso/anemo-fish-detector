"""Fish detection and tracking for short underwater videos."""

MAX_ANALYSIS_PIXELS = 1920 * 1080


def video_frames(path):
    """Yield sampled frames with their timestamps in the original video."""
    import cv2

    capture = cv2.VideoCapture(path)
    if not capture.isOpened():
        capture.release()
        raise ValueError("Could not open video for analysis.")
    try:
        width = capture.get(cv2.CAP_PROP_FRAME_WIDTH)
        height = capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
        if not (width > 0 and height > 0 and width * height <= MAX_ANALYSIS_PIXELS):
            raise ValueError("Video resolution is unsupported for analysis.")
        fps = capture.get(cv2.CAP_PROP_FPS) or 30
        stride = max(1, round(fps / 5))
        index = 0
        while True:
            ok, image = capture.read()
            if not ok:
                break
            frame_height, frame_width = image.shape[:2]
            if frame_width * frame_height > MAX_ANALYSIS_PIXELS:
                raise ValueError("Video resolution is unsupported for analysis.")
            if index % stride == 0:
                milliseconds = capture.get(cv2.CAP_PROP_POS_MSEC)
                time = milliseconds / 1000 if milliseconds > 0 else index / fps
                yield time, image, frame_width, frame_height
            index += 1
    finally:
        capture.release()


def analyze_frames(frames, model):
    """Track fish in (timestamp, image, width, height) frames."""
    fish_classes = [
        index
        for index, name in model.names.items()
        if name.lower() in {"fish", "small_fish"}
    ]
    if not fish_classes:
        raise ValueError("The configured model has no fish class.")

    detections = []
    for time, frame, width, height in frames:
        result = model.track(
            frame,
            persist=True,
            tracker="bytetrack.yaml",
            classes=fish_classes,
            conf=0.1,
            verbose=False,
        )[0]
        for box in result.boxes:
            if int(box.cls[0]) not in fish_classes:
                continue
            x1, y1, x2, y2 = (float(value) for value in box.xyxy[0])
            detections.append(
                {
                    "time": round(time, 3),
                    "box": [
                        round(x1 / width, 6),
                        round(y1 / height, 6),
                        round(x2 / width, 6),
                        round(y2 / height, 6),
                    ],
                    "confidence": round(float(box.conf[0]), 6),
                    "track_id": int(box.id[0]) if box.id is not None else None,
                }
            )
    return {"detections": detections}


def analyze_video(path, model_path, *, device="cpu"):
    """Track the Community Fish Detector's single fish class with ByteTrack."""
    import cv2
    import numpy as np
    from rfdetr import from_checkpoint
    from ultralytics.engine.results import Boxes
    from ultralytics.trackers.byte_tracker import BYTETracker
    from ultralytics.utils import ROOT, YAML, IterableSimpleNamespace

    model = from_checkpoint(model_path, device=device)
    tracker = BYTETracker(
        IterableSimpleNamespace(**YAML.load(str(ROOT / "cfg/trackers/bytetrack.yaml")))
    )
    detections = []
    for time, frame, width, height in video_frames(path):
        prediction = model.predict(
            cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), threshold=0.1
        )
        data = np.column_stack(
            (
                prediction.xyxy,
                prediction.confidence,
                np.zeros(len(prediction.confidence)),
            )
        ).astype(np.float32)
        for *_, track_id, score, _class_id, index in tracker.update(
            Boxes(data, (height, width))
        ):
            box = prediction.xyxy[int(index)]
            detections.append(
                {
                    "time": round(time, 3),
                    "box": [
                        round(float(coordinate) / dimension, 6)
                        for coordinate, dimension in zip(
                            box, (width, height, width, height)
                        )
                    ],
                    "confidence": round(float(score), 6),
                    "track_id": int(track_id),
                }
            )
    return {"detections": detections}


def run_bounded_analysis(path, model_path):
    """Kill the inference worker before its Firestore reservation can expire."""
    import json
    import os
    import subprocess
    import sys
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "analysis.json"
        try:
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "fishreview.analysis",
                    path,
                    model_path,
                    str(output),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env={**os.environ, "OMP_NUM_THREADS": "2", "OPENBLAS_NUM_THREADS": "2"},
                check=True,
                timeout=180,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Video analysis timed out.") from exc
        if output.stat().st_size > 4 * 1024 * 1024:
            raise ValueError("Analysis exceeds storage limit.")
        return json.loads(output.read_text())


def summarize(detections, duration, threshold=0.25):
    """Summarize tracks and fish-visible periods at the selected confidence."""
    visible = [d for d in detections if d["confidence"] >= threshold]
    times = sorted({d["time"] for d in visible})
    intervals = []
    for time in times:
        end = round(min(duration, time + 0.2), 3)
        if intervals and time - intervals[-1][1] <= 0.1:
            intervals[-1][1] = end
        else:
            intervals.append([time, end])
    return {
        "unique_track_count": len(
            {d["track_id"] for d in visible if d["track_id"] is not None}
        ),
        "max_n": max(
            (sum(d["time"] == time for d in visible) for time in times), default=0
        ),
        "presence_intervals": intervals,
    }


def run_cli(path, model_path, output):
    import json
    import resource
    from pathlib import Path

    # The decoder may change resolution mid-stream before OpenCV can inspect a frame.
    resource.setrlimit(resource.RLIMIT_AS, (3 * 1024**3, 3 * 1024**3))
    Path(output).write_text(json.dumps(analyze_video(path, model_path)))


if __name__ == "__main__":
    import sys

    run_cli(sys.argv[1], sys.argv[2], sys.argv[3])
