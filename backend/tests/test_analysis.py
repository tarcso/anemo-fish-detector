import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from fishreview.analysis import (
    analyze_frames,
    analyze_video,
    run_bounded_analysis,
    run_cli,
    summarize,
    video_frames,
)


def test_tracking_emits_timestamped_fish_boxes_and_ids():
    class Model:
        def __init__(self):
            self.names = {0: "fish", 1: "small_fish", 2: "crab"}

        def track(self, frame, **options):
            assert options["persist"] is True
            assert options["tracker"] == "bytetrack.yaml"
            assert options["classes"] == [0, 1]
            return [
                SimpleNamespace(
                    boxes=[
                        SimpleNamespace(
                            cls=[0], conf=[0.91], id=[7], xyxy=[[10, 20, 50, 60]]
                        ),
                        SimpleNamespace(
                            cls=[2], conf=[0.99], id=[9], xyxy=[[0, 0, 10, 10]]
                        ),
                    ]
                )
            ]

    frames = [(1.25, object(), 100, 80)]
    result = analyze_frames(frames, Model())

    assert result["detections"] == [
        {"time": 1.25, "box": [0.1, 0.25, 0.5, 0.75], "confidence": 0.91, "track_id": 7}
    ]


def test_video_frames_samples_at_five_fps_and_keeps_source_timestamps(monkeypatch):
    class Capture:
        released = False

        def __init__(self, path):
            assert path == "video.mp4"
            self.index = 0

        def isOpened(self):
            return True

        def get(self, field):
            if field == 1:
                return 10
            if field == 3:
                return 100
            if field == 4:
                return 80
            return (self.index - 1) * 100

        def read(self):
            if self.index == 6:
                return False, None
            self.index += 1
            return True, SimpleNamespace(shape=(80, 100, 3))

        def release(self):
            self.released = True

    capture = Capture("video.mp4")
    monkeypatch.setitem(
        sys.modules,
        "cv2",
        SimpleNamespace(
            VideoCapture=lambda path: capture,
            CAP_PROP_FPS=1,
            CAP_PROP_POS_MSEC=2,
            CAP_PROP_FRAME_WIDTH=3,
            CAP_PROP_FRAME_HEIGHT=4,
        ),
    )
    frames = list(video_frames("video.mp4"))
    assert [item[0] for item in frames] == [0, 0.2, 0.4]
    assert [(item[2], item[3]) for item in frames] == [(100, 80)] * 3
    assert capture.released


def test_video_frames_rejects_oversized_stream_before_decoding(monkeypatch):
    class Capture:
        released = False

        def isOpened(self):
            return True

        def get(self, field):
            return 16384

        def read(self):
            raise AssertionError("Large frames must not be decoded")

        def release(self):
            self.released = True

    capture = Capture()
    monkeypatch.setitem(
        sys.modules,
        "cv2",
        SimpleNamespace(
            VideoCapture=lambda path: capture,
            CAP_PROP_FRAME_WIDTH=1,
            CAP_PROP_FRAME_HEIGHT=2,
            CAP_PROP_FPS=3,
        ),
    )
    with pytest.raises(ValueError, match="resolution"):
        list(video_frames("large.mp4"))
    assert capture.released


def test_analyze_video_loads_pretrained_model_and_tracks_frames(monkeypatch):
    import numpy as np

    from fishreview import analysis

    loaded = []

    class Model:
        def predict(self, frame, threshold):
            assert tuple(frame[0, 0]) == (30, 20, 10)
            return SimpleNamespace(
                xyxy=np.array([[10, 20, 50, 60]]), confidence=np.array([0.91])
            )

    def load(path, device):
        assert device == "cpu"
        loaded.append(path)
        return Model()

    monkeypatch.setitem(sys.modules, "rfdetr", SimpleNamespace(from_checkpoint=load))
    image = np.full((80, 100, 3), [10, 20, 30], dtype=np.uint8)
    monkeypatch.setattr(
        analysis,
        "video_frames",
        lambda path: [(0.0, image, 100, 80), (0.2, image, 100, 80)],
    )
    detections = analyze_video("video.mp4", "fish.pth")["detections"]
    assert loaded == ["fish.pth"]
    assert detections == [
        {"time": time, "box": [0.1, 0.25, 0.5, 0.75], "confidence": 0.91, "track_id": 1}
        for time in (0.0, 0.2)
    ]


def test_summary_counts_distinct_tracks_concurrency_and_presence_intervals():
    detections = [
        {"time": 0.0, "confidence": 0.9, "track_id": 1},
        {"time": 0.0, "confidence": 0.8, "track_id": 2},
        {"time": 0.2, "confidence": 0.7, "track_id": 1},
        {"time": 4.0, "confidence": 0.6, "track_id": 3},
        {"time": 5.0, "confidence": 0.2, "track_id": 4},
    ]
    assert summarize(detections, duration=6.0, threshold=0.25) == {
        "unique_track_count": 3,
        "max_n": 2,
        "presence_intervals": [[0.0, 0.4], [4.0, 4.2]],
    }


def test_analysis_worker_has_a_hard_deadline(monkeypatch, tmp_path):
    def timed_out(command, **options):
        assert command[:3] == [sys.executable, "-m", "fishreview.analysis"]
        assert options["timeout"] <= 180
        raise subprocess.TimeoutExpired(command, options["timeout"])

    monkeypatch.setattr(subprocess, "run", timed_out)
    with pytest.raises(ValueError, match="timed out"):
        run_bounded_analysis(str(tmp_path / "video.mp4"), "model.pt")


def test_worker_limits_address_space_before_decoding(monkeypatch, tmp_path):
    from fishreview import analysis

    limits = []
    monkeypatch.setattr("resource.setrlimit", lambda kind, value: limits.append(value))
    monkeypatch.setattr(
        analysis,
        "analyze_video",
        lambda path, model: (
            {"detections": []}
            if limits
            else (_ for _ in ()).throw(AssertionError("no memory cap"))
        ),
    )
    result = tmp_path / "result.json"
    run_cli("sample.mp4", "model.pt", result)
    assert limits == [(3 * 1024**3, 3 * 1024**3)]
    assert json.loads(result.read_text()) == {"detections": []}
