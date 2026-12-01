from types import SimpleNamespace

import pytest

from fishreview import gpu_analysis


def test_queue_reserves_then_launches_without_waiting(monkeypatch):
    events = []

    def reserve(*args, **kwargs):
        events.append("reserved")
        return True

    def launch(job, args, *, wait):
        assert events == ["reserved"]
        assert wait is False
        assert args == [
            "videos",
            "uploads/user/video",
            "42",
            "--publish",
            "project",
            "signer",
            "video",
            "lease",
        ]
        events.append("launched")

    monkeypatch.setattr(gpu_analysis, "reserve_gpu_run", reserve)
    monkeypatch.setattr(gpu_analysis, "launch_gpu_job", launch)
    record = {"id": "video", "object_path": "uploads/user/video", "generation": "42"}
    gpu_analysis.queue_gpu_analysis(
        object(),
        SimpleNamespace(name="videos"),
        record,
        "lease",
        "job",
        100,
        "project",
        "signer",
    )
    assert events == ["reserved", "launched"]


def test_gpu_job_is_not_launched_when_weekly_allowance_is_exhausted(monkeypatch):
    monkeypatch.setattr(gpu_analysis, "reserve_gpu_run", lambda *a, **k: False)

    def launch(*args):
        pytest.fail("GPU must not launch after being denied budget")

    monkeypatch.setattr(gpu_analysis, "launch_gpu_job", launch)
    with pytest.raises(gpu_analysis.GpuAllowanceExhausted):
        gpu_analysis.run_gpu_analysis(object(), object(), {}, "lease", "job", 100)


def test_gpu_analysis_reserves_before_launch_and_returns_new_result(monkeypatch):
    events = []
    monkeypatch.setattr(
        gpu_analysis, "reserve_gpu_run", lambda *a, **k: not events.append("reserve")
    )

    def launch(job, args):
        assert job == "job"
        assert args == [
            "videos",
            "uploads/user/video",
            "42",
            "gpu-analysis-results/lease.json",
        ]
        events.append("launch")

    monkeypatch.setattr(gpu_analysis, "launch_gpu_job", launch)
    blob = SimpleNamespace(
        generation="43",
        size=17,
        reload=lambda **_: None,
        download_as_bytes=lambda **_: b'{"detections":[]}',
        delete=lambda **_: events.append("delete"),
    )
    bucket = SimpleNamespace(name="videos", blob=lambda _: blob)
    record = {"object_path": "uploads/user/video", "generation": "42"}
    assert gpu_analysis.run_gpu_analysis(
        object(), bucket, record, "lease", "job", 100
    ) == {"detections": []}
    assert events == ["reserve", "launch", "delete"]
