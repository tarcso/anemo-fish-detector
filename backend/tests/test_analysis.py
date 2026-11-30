import sys
from types import SimpleNamespace

from fishreview.analysis import analyze_frames, analyze_video, summarize, video_frames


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
            return 10 if field == 1 else (self.index - 1) * 100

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
            VideoCapture=lambda path: capture, CAP_PROP_FPS=1, CAP_PROP_POS_MSEC=2
        ),
    )
    frames = list(video_frames("video.mp4"))
    assert [item[0] for item in frames] == [0, 0.2, 0.4]
    assert [(item[2], item[3]) for item in frames] == [(100, 80)] * 3
    assert capture.released


def test_analyze_video_loads_pretrained_model_and_tracks_frames(monkeypatch):
    from fishreview import analysis

    loaded = []

    class Model:
        def __init__(self):
            self.names = {0: "fish"}

        def track(self, frame, **options):
            return [SimpleNamespace(boxes=[])]

    def load(path):
        loaded.append(path)
        return Model()

    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=load))
    monkeypatch.setattr(
        analysis, "video_frames", lambda path: [(0.0, object(), 100, 80)]
    )
    assert analyze_video("video.mp4", "brackish.pt") == {"detections": []}
    assert loaded == ["brackish.pt"]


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
