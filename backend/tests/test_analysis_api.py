from fastapi.testclient import TestClient

from fishreview.auth import Account, current_account
from fishreview.main import Settings, create_app


def test_analyze_only_runs_on_owned_uploaded_video_and_persists_results():
    class Cloud:
        def __init__(self):
            self.record = {
                "id": "a",
                "uid": "owner",
                "status": "uploaded",
                "object_path": "uploads/owner/a",
                "generation": "42",
                "duration": 6.0,
            }
            self.saved = None
            self.state = "reserved"
            self.renewed = 0

        def get(self, video_id):
            return self.record if video_id == "a" else None

        def download_video(self, record, path):
            assert record is self.record
            with open(path, "wb") as file:
                file.write(b"video")

        def reserve_analysis(self, video_id, uid, *, rerun=False):
            assert video_id == "a" and uid == "owner"
            if self.saved is not None and not rerun:
                return "ready", None
            return self.state, "lease-1"

        def renew_analysis(self, video_id, lease):
            self.renewed += 1
            return True

        def write_analysis(self, record, result, lease):
            assert lease == "lease-1"
            self.saved = result
            return {"path": "analysis/owner/a/one.json", "generation": "3"}

        def release_analysis(self, video_id, lease):
            self.state = "failed"

    cloud = Cloud()
    ran = []

    def runner(path, model_path):
        ran.append((path, model_path))
        return {
            "detections": [
                {
                    "time": 1.0,
                    "box": [0.1, 0.2, 0.3, 0.4],
                    "confidence": 0.9,
                    "track_id": 1,
                }
            ]
        }

    app = create_app(Settings(), upload_cloud=cloud, analysis_runner=runner)
    app.dependency_overrides[current_account] = lambda: Account(uid="other")
    with TestClient(app) as client:
        assert client.post("/api/videos/a/analyze").status_code == 404
        assert ran == []
        app.dependency_overrides[current_account] = lambda: Account(uid="owner")
        response = client.post("/api/videos/a/analyze")
        assert response.status_code == 200
        assert len(ran) == 1
        response = client.post("/api/videos/a/analyze?rerun=true")
    assert response.status_code == 200
    assert len(ran) == 2
    assert cloud.renewed >= 1
    assert cloud.saved["summary"]["unique_track_count"] == 1
    assert cloud.saved["summary"]["presence_intervals"] == [[1.0, 1.2]]
    assert response.json() == cloud.saved


def test_repeated_analysis_reads_existing_result_without_running_again():
    class Cloud:
        def get(self, video_id):
            return {
                "id": "a",
                "uid": "owner",
                "status": "uploaded",
                "object_path": "uploads/owner/a",
                "generation": "42",
                "analysis": {"path": "analysis/owner/a/one.json", "generation": "3"},
            }

        def read_analysis(self, record):
            return {"detections": [], "duration": 2, "summary": {"max_n": 0}}

        def reserve_analysis(self, video_id, uid):
            return "ready", None

    def should_not_run(*args):
        raise AssertionError("Inference should not run twice.")

    app = create_app(Settings(), upload_cloud=Cloud(), analysis_runner=should_not_run)
    app.dependency_overrides[current_account] = lambda: Account(uid="owner")
    with TestClient(app) as client:
        assert client.post("/api/videos/a/analyze").json()["detections"] == []


def test_in_progress_analysis_rejects_duplicate_compute():
    class Cloud:
        def get(self, video_id):
            return {
                "id": "a",
                "uid": "owner",
                "status": "uploaded",
                "object_path": "uploads/owner/a",
                "generation": "42",
            }

        def reserve_analysis(self, video_id, uid):
            return "busy", None

    def should_not_run(*args):
        raise AssertionError("Concurrent inference should not run.")

    app = create_app(Settings(), upload_cloud=Cloud(), analysis_runner=should_not_run)
    app.dependency_overrides[current_account] = lambda: Account(uid="owner")
    with TestClient(app) as client:
        assert client.post("/api/videos/a/analyze").status_code == 409


def test_analysis_reservation_detects_deleted_video_before_compute():
    class Cloud:
        def get(self, video_id):
            return {
                "id": "a",
                "uid": "owner",
                "status": "uploaded",
                "object_path": "uploads/owner/a",
                "generation": "42",
            }

        def reserve_analysis(self, video_id, uid):
            return "missing", None

    app = create_app(Settings(), upload_cloud=Cloud())
    app.dependency_overrides[current_account] = lambda: Account(uid="owner")
    with TestClient(app) as client:
        assert client.post("/api/videos/a/analyze").status_code == 404


def test_saved_analysis_is_only_read_for_its_owner():
    class Cloud:
        def get(self, video_id):
            return {
                "id": "a",
                "uid": "owner",
                "status": "uploaded",
                "object_path": "uploads/owner/a",
                "generation": "42",
                "analysis": {"path": "analysis/owner/a/one.json", "generation": "3"},
            }

        def read_analysis(self, record):
            return {"detections": [], "duration": 6, "summary": {"max_n": 0}}

    app = create_app(Settings(), upload_cloud=Cloud())
    app.dependency_overrides[current_account] = lambda: Account(uid="other")
    with TestClient(app) as client:
        assert client.get("/api/videos/a/analysis").status_code == 404
        app.dependency_overrides[current_account] = lambda: Account(uid="owner")
        response = client.get("/api/videos/a/analysis")
    assert response.status_code == 200
    assert response.json()["summary"]["max_n"] == 0


def test_failed_inference_releases_reserved_analysis():
    class Cloud:
        released = False

        def get(self, video_id):
            return {
                "id": "a",
                "uid": "owner",
                "status": "uploaded",
                "object_path": "uploads/owner/a",
                "generation": "42",
            }

        def reserve_analysis(self, video_id, uid):
            return "reserved", "lease-1"

        def renew_analysis(self, video_id, lease):
            return True

        def download_video(self, record, path):
            raise OSError("unavailable")

        def release_analysis(self, video_id, lease):
            assert (video_id, lease) == ("a", "lease-1")
            self.released = True

    cloud = Cloud()
    app = create_app(Settings(), upload_cloud=cloud)
    app.dependency_overrides[current_account] = lambda: Account(uid="owner")
    with TestClient(app) as client:
        assert client.post("/api/videos/a/analyze").status_code == 503
    assert cloud.released


def test_analysis_rejects_oversized_verified_video_before_reservation():
    class Cloud:
        def get(self, video_id):
            return {
                "id": "a",
                "uid": "owner",
                "status": "uploaded",
                "object_path": "uploads/owner/a",
                "generation": "42",
                "resolution": {"width": 16384, "height": 16384},
            }

        def reserve_analysis(self, video_id, uid):
            raise AssertionError("Should not reserve for oversized video")

    app = create_app(Settings(), upload_cloud=Cloud())
    app.dependency_overrides[current_account] = lambda: Account(uid="owner")
    with TestClient(app) as client:
        response = client.post("/api/videos/a/analyze")
    assert response.status_code == 422
