import json
from datetime import UTC, datetime
from types import SimpleNamespace

from fishreview.uploads import GoogleUploadCloud


def test_firestore_reservation_is_single_flight_and_limits_retries(monkeypatch):
    from google.cloud import firestore

    monkeypatch.setattr(firestore, "transactional", lambda function: function)
    record = {"id": "video", "uid": "owner", "status": "uploaded", "generation": "42"}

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
