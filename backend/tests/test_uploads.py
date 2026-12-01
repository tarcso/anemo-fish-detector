import json
import subprocess
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from fishreview.auth import Account, current_account
from fishreview.main import Settings, create_app
from fishreview.uploads import GoogleUploadCloud, UploadQuotaExceeded, parse_frame_rate


def test_invalid_video_frame_rate_is_rejected_as_validation_error():
    with pytest.raises(ValueError, match="Invalid video metadata"):
        parse_frame_rate("0/0")
    assert parse_frame_rate("25/1") == 25.0


def test_server_media_inspection_accepts_seventy_seconds_but_not_longer(monkeypatch):
    class Blob:
        size = 100
        content_type = "video/mp4"
        generation = 42

        def reload(self, **kwargs):
            pass

        def download_to_filename(self, path, **kwargs):
            with open(path, "wb") as file:
                file.write(b"video")

    duration = "60.04"

    def probe(*args, **kwargs):
        return SimpleNamespace(
            stdout=json.dumps(
                {
                    "format": {"duration": duration, "format_name": "mov,mp4"},
                    "streams": [
                        {
                            "codec_type": "video",
                            "width": 1280,
                            "height": 720,
                            "avg_frame_rate": "25/1",
                        }
                    ],
                }
            ).encode()
        )

    monkeypatch.setattr(subprocess, "run", probe)
    cloud = object.__new__(GoogleUploadCloud)
    monkeypatch.setattr(
        cloud, "bucket", SimpleNamespace(blob=lambda path: Blob()), raising=False
    )
    record = {
        "object_path": "uploads/owner/video",
        "size": 100,
        "content_type": "video/mp4",
    }
    assert cloud.inspect(record)["duration"] == 60.04
    duration = "70"
    assert cloud.inspect(record)["duration"] == 70.0
    duration = "70.001"
    with pytest.raises(ValueError, match="Invalid video metadata"):
        cloud.inspect(record)


def test_upload_initiation_requires_configuration():
    app = create_app(Settings())
    app.dependency_overrides[current_account] = lambda: Account(uid="user-1")
    with TestClient(app) as client:
        response = client.post(
            "/api/uploads/initiate",
            json={"filename": "fish.mp4", "content_type": "video/mp4", "size": 100},
        )
    assert response.status_code == 503


def test_initiation_creates_owned_pending_record_and_scoped_upload():
    class Cloud:
        def create(self, record):
            self.record = record

        def sign(self, path, content_type, size):
            self.signed = (path, content_type, size)
            return "https://storage.googleapis.com/signed"

    cloud = Cloud()
    app = create_app(Settings(), upload_cloud=cloud)
    app.dependency_overrides[current_account] = lambda: Account(uid="user-1")
    with TestClient(app) as client:
        response = client.post(
            "/api/uploads/initiate",
            json={"filename": "fish.mp4", "content_type": "video/mp4", "size": 100},
        )
    assert response.status_code == 200
    data = response.json()
    assert cloud.record["uid"] == "user-1"
    assert cloud.record["status"] == "pending"
    assert cloud.record["object_path"].startswith("uploads/user-1/")
    assert cloud.record["object_path"] == cloud.signed[0]
    assert data["headers"]["x-goog-content-length-range"] == "100,100"
    assert data["headers"]["x-goog-if-generation-match"] == "0"


def test_daily_upload_quota_rejects_extra_attempts():
    class Cloud:
        def sign(self, path, content_type, size):
            raise AssertionError("quota must be checked before signing")

        def create(self, record):
            raise UploadQuotaExceeded

    app = create_app(Settings(), upload_cloud=Cloud())
    app.dependency_overrides[current_account] = lambda: Account(uid="owner")
    with TestClient(app) as client:
        response = client.post(
            "/api/uploads/initiate",
            json={"filename": "fish.mp4", "content_type": "video/mp4", "size": 100},
        )
    assert response.status_code == 429


def test_completion_checks_ownership_and_persists_server_media():
    class Cloud:
        def __init__(self):
            self.record = {
                "id": "a",
                "uid": "owner",
                "object_path": "uploads/owner/a",
                "size": 100,
                "content_type": "video/mp4",
                "status": "pending",
            }
            self.saved = None

        def get(self, upload_id):
            return self.record if upload_id == "a" else None

        def reserve_verification(self, upload_id, uid):
            assert uid == "owner"
            return True

        def inspect(self, record):
            return {
                "duration": 12.0,
                "resolution": {"width": 1920, "height": 1080},
                "frame_rate": 25.0,
                "generation": "42",
            }

        def complete(self, upload_id, metadata):
            self.saved = metadata

    cloud = Cloud()
    app = create_app(Settings(), upload_cloud=cloud)
    app.dependency_overrides[current_account] = lambda: Account(uid="other")
    with TestClient(app) as client:
        assert client.post("/api/uploads/a/complete").status_code == 404
        app.dependency_overrides[current_account] = lambda: Account(uid="owner")
        response = client.post("/api/uploads/a/complete")
    assert response.status_code == 200
    assert cloud.saved["status"] == "uploaded"
    assert cloud.saved["duration"] == 12.0


def test_verification_attempt_limit_skips_expensive_media_work():
    class Cloud:
        def get(self, upload_id):
            return {
                "id": upload_id,
                "uid": "owner",
                "object_path": f"uploads/owner/{upload_id}",
                "status": "pending",
            }

        def reserve_verification(self, upload_id, uid):
            assert uid == "owner"
            return False

        def inspect(self, record):
            raise AssertionError("ffprobe should not run")

    app = create_app(Settings(), upload_cloud=Cloud())
    app.dependency_overrides[current_account] = lambda: Account(uid="owner")
    with TestClient(app) as client:
        response = client.post("/api/uploads/a/complete")
    assert response.status_code == 429


def test_completion_rejects_client_supplied_metadata():
    class Cloud:
        def get(self, upload_id):
            return {
                "id": upload_id,
                "uid": "owner",
                "object_path": f"uploads/owner/{upload_id}",
                "status": "uploaded",
            }

    app = create_app(Settings(), upload_cloud=Cloud())
    app.dependency_overrides[current_account] = lambda: Account(uid="owner")
    with TestClient(app) as client:
        response = client.post(
            "/api/uploads/a/complete", json={"uid": "owner", "duration": 1}
        )
    assert response.status_code == 422


def test_library_lists_only_owners_completed_videos_without_storage_paths():
    class Cloud:
        def list_for_user(self, uid, page=0):
            assert uid == "owner"
            assert page == 0
            return [
                {
                    "id": "a",
                    "uid": "owner",
                    "object_path": "uploads/owner/a",
                    "status": "uploaded",
                    "original_filename": "fish.mp4",
                    "content_type": "video/mp4",
                    "size": 100,
                    "duration": 12,
                    "timestamp": "2026-01-01T00:00:00Z",
                },
                {
                    "id": "b",
                    "uid": "owner",
                    "object_path": "uploads/owner/b",
                    "status": "uploaded",
                    "original_filename": "reviewed.mp4",
                    "content_type": "video/mp4",
                    "size": 200,
                    "duration": 8,
                    "timestamp": "2026-01-02T00:00:00Z",
                    "analysis": {
                        "path": "analysis/owner/b/result.json",
                        "generation": "2",
                    },
                },
                {"id": "pending", "uid": "owner", "status": "pending"},
                {"id": "c", "uid": "other", "status": "uploaded"},
            ]

    app = create_app(Settings(), upload_cloud=Cloud())
    app.dependency_overrides[current_account] = lambda: Account(uid="owner")
    with TestClient(app) as client:
        response = client.get("/api/videos")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == [
        {
            "id": "a",
            "filename": "fish.mp4",
            "content_type": "video/mp4",
            "size": 100,
            "duration": 12,
            "timestamp": "2026-01-01T00:00:00Z",
            "has_analysis": False,
            "analysis_status": "idle",
        },
        {
            "id": "b",
            "filename": "reviewed.mp4",
            "content_type": "video/mp4",
            "size": 200,
            "duration": 8,
            "timestamp": "2026-01-02T00:00:00Z",
            "has_analysis": True,
            "analysis_status": "ready",
        },
    ]


def test_library_requests_a_later_page_from_the_same_account():
    class Cloud:
        def list_for_user(self, uid, page=0):
            assert uid == "owner"
            assert page == 1
            return []

    app = create_app(Settings(), upload_cloud=Cloud())
    app.dependency_overrides[current_account] = lambda: Account(uid="owner")
    with TestClient(app) as client:
        response = client.get("/api/videos?page=1")
    assert response.status_code == 200
    assert response.json() == []


def test_playback_url_is_only_signed_for_the_owner_of_a_completed_video():
    class Cloud:
        def __init__(self):
            self.record = {
                "id": "a",
                "uid": "owner",
                "object_path": "uploads/owner/a",
                "status": "uploaded",
                "generation": "42",
            }
            self.signed = False

        def get(self, upload_id):
            return self.record if upload_id == "a" else None

        def sign_read(self, record):
            self.signed = True
            assert record == self.record
            return "https://storage.googleapis.com/private-video?signature=temporary"

    cloud = Cloud()
    app = create_app(Settings(), upload_cloud=cloud)
    app.dependency_overrides[current_account] = lambda: Account(uid="other")
    with TestClient(app) as client:
        assert client.get("/api/videos/a/playback").status_code == 404
        assert not cloud.signed
        app.dependency_overrides[current_account] = lambda: Account(uid="owner")
        cloud.record["status"] = "pending"
        assert client.get("/api/videos/a/playback").status_code == 404
        cloud.record["status"] = "uploaded"
        response = client.get("/api/videos/a/playback")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "url": "https://storage.googleapis.com/private-video?signature=temporary"
    }
    assert cloud.signed


def test_delete_video_requires_owner_and_removes_the_owned_record():
    class Cloud:
        def __init__(self):
            self.calls = []

        def delete_video(self, video_id, uid):
            self.calls.append((video_id, uid))
            return "deleted" if (video_id, uid) == ("a", "owner") else "missing"

    cloud = Cloud()
    app = create_app(Settings(), upload_cloud=cloud)
    app.dependency_overrides[current_account] = lambda: Account(uid="other")
    with TestClient(app) as client:
        assert client.delete("/api/videos/a").status_code == 404
        app.dependency_overrides[current_account] = lambda: Account(uid="owner")
        response = client.delete("/api/videos/a")
    assert response.status_code == 204
    assert response.headers["cache-control"] == "no-store"
    assert cloud.calls == [("a", "other"), ("a", "owner")]


def test_delete_video_blocks_active_analysis_and_reports_retryable_failure():
    class Cloud:
        state = "busy"

        def delete_video(self, video_id, uid):
            assert (video_id, uid) == ("a", "owner")
            if self.state == "failed":
                raise OSError("Temporary storage failure")
            return self.state

    cloud = Cloud()
    app = create_app(Settings(), upload_cloud=cloud)
    app.dependency_overrides[current_account] = lambda: Account(uid="owner")
    with TestClient(app) as client:
        assert client.delete("/api/videos/a").status_code == 409
        cloud.state = "failed"
        response = client.delete("/api/videos/a")
        assert response.status_code == 503
        assert "retry" in response.json()["detail"].lower()
        preflight = client.options(
            "/api/videos/a",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "DELETE",
                "Access-Control-Request-Headers": "Authorization",
            },
        )
    assert preflight.status_code == 200
    assert "DELETE" in preflight.headers["access-control-allow-methods"]
