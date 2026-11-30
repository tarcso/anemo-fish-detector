import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from google.api_core.exceptions import NotFound

from fishreview.uploads import GoogleUploadCloud


def test_firestore_reservation_is_single_flight_and_limits_retries(monkeypatch):
    from google.cloud import firestore

    monkeypatch.setattr(firestore, "transactional", lambda function: function)
    record: dict[str, Any] = {
        "id": "video",
        "uid": "owner",
        "status": "uploaded",
        "generation": "42",
    }

    class Document:
        def get(self, transaction=None):
            return SimpleNamespace(exists=True, to_dict=lambda: record.copy())

    class Transaction:
        def update(self, document, fields):
            record.update(fields)

    cloud = object.__new__(GoogleUploadCloud)
    cloud.db = SimpleNamespace(
        collection=lambda _: SimpleNamespace(document=lambda _: Document()),
        transaction=lambda: Transaction(),
    )
    assert cloud.reserve_analysis("video", "other") == ("missing", None)
    state, lease = cloud.reserve_analysis("video", "owner")
    assert state == "reserved" and lease
    assert record["analysis_attempts"] == 1
    assert record["analysis_started_at"] <= datetime.now(UTC)
    assert cloud.reserve_analysis("video", "owner") == ("busy", None)
    cloud.release_analysis("video", lease)
    assert cloud.reserve_analysis("video", "owner")[0] == "reserved"
    record["analysis_attempts"] = 3
    record["analysis_state"] = "failed"
    assert cloud.reserve_analysis("video", "owner") == ("limit", None)
    record["analysis_state"] = "deleting"
    record["analysis"] = {"path": "analysis/owner/video/result.json", "generation": "2"}
    assert cloud.reserve_analysis("video", "owner") == ("busy", None)


def test_saved_analysis_can_be_rerun_under_the_same_lease_and_attempt_limits(
    monkeypatch,
):
    from google.cloud import firestore

    monkeypatch.setattr(firestore, "transactional", lambda function: function)
    pointer = {"path": "analysis/owner/video/result.json", "generation": "2"}
    record = {
        "id": "video",
        "uid": "owner",
        "status": "uploaded",
        "generation": "42",
        "analysis": pointer,
        "analysis_state": "ready",
        "analysis_attempts": 1,
    }
    document = SimpleNamespace(
        get=lambda **_: SimpleNamespace(exists=True, to_dict=record.copy)
    )
    cloud = object.__new__(GoogleUploadCloud)
    cloud.db = SimpleNamespace(
        collection=lambda _: SimpleNamespace(document=lambda _: document),
        transaction=lambda: SimpleNamespace(
            update=lambda _, fields: record.update(fields)
        ),
    )
    assert cloud.reserve_analysis("video", "owner") == ("ready", None)
    state, lease = cloud.reserve_analysis("video", "owner", rerun=True)
    assert state == "reserved" and lease
    assert record["analysis"] == pointer
    assert cloud.reserve_analysis("video", "owner", rerun=True) == ("busy", None)
    cloud.release_analysis("video", lease)
    assert cloud.reserve_analysis("video", "owner", rerun=True)[0] == "reserved"
    cloud.release_analysis("video", record["analysis_lease"])
    assert cloud.reserve_analysis("video", "owner", rerun=True) == ("limit", None)


def test_active_lease_is_renewed_only_by_its_owner(monkeypatch):
    from google.cloud import firestore

    monkeypatch.setattr(firestore, "transactional", lambda function: function)
    record = {"analysis_state": "running", "analysis_lease": "lease-1"}

    class Document:
        def get(self, transaction=None):
            return SimpleNamespace(exists=True, to_dict=lambda: record.copy())

    class Transaction:
        def update(self, document, fields):
            record.update(fields)

    cloud = object.__new__(GoogleUploadCloud)
    cloud.db = SimpleNamespace(
        collection=lambda _: SimpleNamespace(document=lambda _: Document()),
        transaction=lambda: Transaction(),
    )
    assert cloud.renew_analysis("video", "wrong") is False
    assert "analysis_started_at" not in record
    assert cloud.renew_analysis("video", "lease-1") is True
    assert record["analysis_started_at"] <= datetime.now(UTC)


def test_analysis_is_written_to_private_storage_and_referenced_in_firestore(
    monkeypatch,
):
    from google.cloud import firestore

    monkeypatch.setattr(firestore, "transactional", lambda function: function)

    class Blob:
        generation = "12"

        def reload(self, **kwargs):
            pass

        def download_as_bytes(self, **kwargs):
            assert kwargs["if_generation_match"] == 12
            return sent["data"]

    class Bucket:
        def blob(self, path, **kwargs):
            assert path.startswith("analysis/owner/video/")
            assert path.endswith(".json")
            return Blob()

    updates = []
    sent = {}
    state = {"analysis_state": "running", "analysis_lease": "lease-1"}

    class Document:
        def get(self, transaction=None):
            return SimpleNamespace(exists=True, to_dict=lambda: state.copy())

    class Transaction:
        def update(self, document, fields):
            updates.append(fields)
            state.update(fields)

    cloud = object.__new__(GoogleUploadCloud)
    cloud.bucket = Bucket()
    cloud.db = SimpleNamespace(
        collection=lambda name: SimpleNamespace(document=lambda identifier: Document()),
        transaction=lambda: Transaction(),
    )
    cloud.sign = lambda path, content_type, size: (
        "https://storage.googleapis.com/signed"
    )

    def put(url, data, headers, timeout):
        assert url.endswith("/signed")
        assert headers["Content-Type"] == "application/json"
        assert headers["x-goog-if-generation-match"] == "0"
        assert timeout > 0
        sent["data"] = data
        return SimpleNamespace(raise_for_status=lambda: None)

    monkeypatch.setattr("requests.put", put)
    record = {"id": "video", "uid": "owner", "object_path": "uploads/owner/video"}
    result = {"detections": [], "summary": {"max_n": 0}, "duration": 5.0}
    pointer = cloud.write_analysis(record, result, "lease-1")
    assert updates == [{"analysis": pointer, "analysis_state": "ready"}]
    record["analysis"] = pointer
    assert cloud.read_analysis(record) == result
    assert json.loads(sent["data"]) == result


def test_deleting_owned_video_removes_exact_video_and_analysis_generations(monkeypatch):
    from google.cloud import firestore

    monkeypatch.setattr(firestore, "transactional", lambda function: function)
    record = {
        "id": "video",
        "uid": "owner",
        "status": "uploaded",
        "object_path": "uploads/owner/video",
        "generation": "42",
        "analysis": {"path": "analysis/owner/video/result.json", "generation": "12"},
    }
    state = {"deleted": False}
    removed = []

    class Document:
        def get(self, transaction=None):
            return SimpleNamespace(
                exists=not state["deleted"], to_dict=lambda: record.copy()
            )

        def delete(self, **kwargs):
            state["deleted"] = True

    class Transaction:
        def update(self, document, fields):
            record.update(fields)

    class Blob:
        def __init__(self, path, generation):
            self.path = path
            self.generation = generation

        def delete(self, **kwargs):
            assert kwargs["if_generation_match"] == self.generation
            removed.append((self.path, self.generation))

    cloud = object.__new__(GoogleUploadCloud)
    monkeypatch.setattr(
        cloud,
        "db",
        SimpleNamespace(
            collection=lambda _: SimpleNamespace(document=lambda _: Document()),
            transaction=lambda: Transaction(),
        ),
        raising=False,
    )
    monkeypatch.setattr(
        cloud,
        "bucket",
        SimpleNamespace(blob=lambda path, generation: Blob(path, generation)),
        raising=False,
    )
    assert cloud.delete_video("video", "other") == "missing"
    assert not removed and not state["deleted"]
    assert cloud.delete_video("video", "owner") == "deleted"
    assert removed == [
        ("uploads/owner/video", 42),
        ("analysis/owner/video/result.json", 12),
    ]
    assert record["status"] == "uploaded"
    assert record["analysis_state"] == "deleting"
    assert state["deleted"]
    assert cloud.delete_video("video", "owner") == "missing"


def test_deletion_refuses_to_interrupt_active_analysis(monkeypatch):
    from google.cloud import firestore

    monkeypatch.setattr(firestore, "transactional", lambda function: function)
    record = {
        "id": "video",
        "uid": "owner",
        "status": "uploaded",
        "object_path": "uploads/owner/video",
        "generation": "42",
        "analysis_state": "running",
        "analysis_started_at": datetime.now(UTC),
    }

    class Document:
        def get(self, transaction=None):
            return SimpleNamespace(exists=True, to_dict=lambda: record.copy())

    class Transaction:
        def update(self, document, fields):
            raise AssertionError("active analysis must not be interrupted")

    cloud = object.__new__(GoogleUploadCloud)
    monkeypatch.setattr(
        cloud,
        "db",
        SimpleNamespace(
            collection=lambda _: SimpleNamespace(document=lambda _: Document()),
            transaction=lambda: Transaction(),
        ),
        raising=False,
    )
    assert cloud.delete_video("video", "owner") == "busy"


def test_deletion_retries_remaining_objects_after_a_partial_failure(monkeypatch):
    from google.cloud import firestore

    monkeypatch.setattr(firestore, "transactional", lambda function: function)
    record = {
        "id": "video",
        "uid": "owner",
        "status": "uploaded",
        "object_path": "uploads/owner/video",
        "generation": "42",
        "analysis": {"path": "analysis/owner/video/result.json", "generation": "12"},
    }
    state = {"deleted": False, "fail_once": True}
    removed = set()

    class Document:
        def get(self, transaction=None):
            return SimpleNamespace(
                exists=not state["deleted"], to_dict=lambda: record.copy()
            )

        def delete(self, **kwargs):
            state["deleted"] = True

    class Transaction:
        def update(self, document, fields):
            record.update(fields)

    class Blob:
        def __init__(self, path, generation):
            self.path = path

        def delete(self, **kwargs):
            if self.path in removed:
                raise NotFound("Already removed")
            if self.path.startswith("analysis/") and state["fail_once"]:
                state["fail_once"] = False
                raise OSError("Temporary storage failure")
            removed.add(self.path)

    cloud = object.__new__(GoogleUploadCloud)
    monkeypatch.setattr(
        cloud,
        "db",
        SimpleNamespace(
            collection=lambda _: SimpleNamespace(document=lambda _: Document()),
            transaction=lambda: Transaction(),
        ),
        raising=False,
    )
    monkeypatch.setattr(
        cloud,
        "bucket",
        SimpleNamespace(blob=lambda path, generation: Blob(path, generation)),
        raising=False,
    )
    with pytest.raises(OSError):
        cloud.delete_video("video", "owner")
    assert record["status"] == "uploaded" and not state["deleted"]
    assert record["analysis_state"] == "deleting"
    assert removed == {"uploads/owner/video"}
    assert cloud.delete_video("video", "owner") == "deleted"
    assert removed == {"uploads/owner/video", "analysis/owner/video/result.json"}
    assert state["deleted"]


def test_deletion_rejects_foreign_analysis_pointer_without_marking_record(monkeypatch):
    from google.cloud import firestore

    monkeypatch.setattr(firestore, "transactional", lambda function: function)
    record = {
        "id": "video",
        "uid": "owner",
        "status": "uploaded",
        "object_path": "uploads/owner/video",
        "generation": "42",
        "analysis": {
            "path": "analysis/another-user/video/result.json",
            "generation": "12",
        },
    }

    class Document:
        def get(self, transaction=None):
            return SimpleNamespace(exists=True, to_dict=lambda: record.copy())

    class Transaction:
        def update(self, document, fields):
            record.update(fields)

    cloud = object.__new__(GoogleUploadCloud)
    monkeypatch.setattr(
        cloud,
        "db",
        SimpleNamespace(
            collection=lambda _: SimpleNamespace(document=lambda _: Document()),
            transaction=lambda: Transaction(),
        ),
        raising=False,
    )
    with pytest.raises(ValueError, match="Invalid analysis path"):
        cloud.delete_video("video", "owner")
    assert record["status"] == "uploaded"
