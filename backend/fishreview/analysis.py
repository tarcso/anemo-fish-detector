"""Fish detection and tracking for short underwater videos."""


def video_frames(path):
    """Yield sampled frames with their timestamps in the original video."""
    import cv2

    capture = cv2.VideoCapture(path)
    if not capture.isOpened():
        capture.release()
        raise ValueError("Could not open video for analysis.")
    try:
        fps = capture.get(cv2.CAP_PROP_FPS) or 30
        stride = max(1, round(fps / 5))
        index = 0
        while True:
            ok, image = capture.read()
            if not ok:
                break
            if index % stride == 0:
                milliseconds = capture.get(cv2.CAP_PROP_POS_MSEC)
                time = milliseconds / 1000 if milliseconds > 0 else index / fps
                height, width = image.shape[:2]
                yield time, image, width, height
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


def analyze_video(path, model_path):
    """Run pretrained YOLO and ByteTrack on a local video file."""
    from ultralytics import YOLO

    return analyze_frames(video_frames(path), YOLO(model_path))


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
