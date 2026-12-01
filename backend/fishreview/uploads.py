import logging
from datetime import UTC, datetime, timedelta
from fractions import Fraction
from urllib.parse import quote
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

MAX_SIZE = 250 * 1024 * 1024
VIDEO_TYPES = {"video/mp4", "video/quicktime", "video/webm"}
MAX_DAILY_UPLOADS = 20
MAX_VERIFICATION_ATTEMPTS = 3


class UploadQuotaExceeded(Exception):
    pass


def parse_frame_rate(value: str) -> float:
    try:
        return float(Fraction(value))
    except (ValueError, ZeroDivisionError, OverflowError) as exc:
        raise ValueError("Invalid video metadata.") from exc


def object_path(uid: str, upload_id: str) -> str:
    return f"uploads/{quote(uid, safe='')}/{upload_id}"


class InitiateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    filename: str = Field(min_length=1, max_length=255)
    content_type: str
    size: int = Field(gt=0, le=MAX_SIZE)


def headers(content_type, size):
    return {
        "Content-Type": content_type,
        "x-goog-content-length-range": f"{size},{size}",
        "x-goog-if-generation-match": "0",
    }


def new_record(uid, request):
    upload_id = str(uuid4())
    return {
        "id": upload_id,
        "uid": uid,
        "original_filename": request.filename,
        "object_path": object_path(uid, upload_id),
        "content_type": request.content_type,
        "size": request.size,
        "timestamp": datetime.now(UTC),
        "status": "pending",
    }


class GoogleUploadCloud:
    def __init__(self, project, bucket, signer):
        import google.auth
        from google.cloud import firestore, storage

        self.credentials, _ = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        self.db = firestore.Client(project=project)
        self.bucket = storage.Client(project=project).bucket(bucket)
        self.signer = signer

    def sign(self, path, content_type, size):
        from google.auth.transport.requests import Request

        self.credentials.refresh(Request())
        return self.bucket.blob(path).generate_signed_url(
            version="v4",
            expiration=timedelta(minutes=10),
            method="PUT",
            content_type=content_type,
            headers={
                k: v
                for k, v in headers(content_type, size).items()
                if k != "Content-Type"
            },
            service_account_email=self.signer,
            access_token=self.credentials.token,
        )

    def create(self, record):
        from google.cloud import firestore

        quota = self.db.collection("upload_quotas").document(
            f"{quote(record['uid'], safe='')}--{datetime.now(UTC):%Y%m%d}"
        )
        upload = self.db.collection("uploads").document(record["id"])

        @firestore.transactional
        def reserve(transaction):
            snapshot = quota.get(transaction=transaction)
            count = (snapshot.to_dict() or {}).get("count", 0)
            if count >= MAX_DAILY_UPLOADS:
                raise UploadQuotaExceeded
            transaction.set(quota, {"count": count + 1})
            transaction.create(upload, record)

        reserve(self.db.transaction())

    def get(self, upload_id):
        snapshot = self.db.collection("uploads").document(upload_id).get()
        return snapshot.to_dict() if snapshot.exists else None

    def delete_video(self, video_id, uid):
        from google.api_core.exceptions import NotFound
        from google.cloud import firestore

        document = self.db.collection("uploads").document(video_id)

        @firestore.transactional
        def reserve(transaction):
            snapshot = document.get(transaction=transaction)
            record = snapshot.to_dict() if snapshot.exists else None
            if (
                not record
                or record.get("id") != video_id
                or record.get("uid") != uid
                or record.get("status") not in {"uploaded", "deleting"}
                or record.get("object_path") != object_path(uid, video_id)
                or not record.get("generation")
            ):
                return None
            started = record.get("analysis_started_at")
            if record.get("analysis_state") == "running" and (
                not isinstance(started, datetime)
                or datetime.now(UTC) - started < timedelta(minutes=10)
            ):
                return "busy"
            video_generation = int(record["generation"])
            if video_generation <= 0:
                raise ValueError("Invalid video generation.")
            objects = [(record["object_path"], video_generation)]
            pointer = record.get("analysis")
            if pointer:
                prefix = f"analysis/{quote(uid, safe='')}/{video_id}/"
                if (
                    not isinstance(pointer, dict)
                    or not isinstance(pointer.get("path"), str)
                    or not pointer["path"].startswith(prefix)
                ):
                    raise ValueError("Invalid analysis path.")
                generation = int(pointer["generation"])
                if generation <= 0:
                    raise ValueError("Invalid analysis generation.")
                objects.append((pointer["path"], generation))
            if record.get("analysis_state") != "deleting":
                transaction.update(document, {"analysis_state": "deleting"})
            return objects

        objects = reserve(self.db.transaction())
        if objects is None:
            return "missing"
        if objects == "busy":
            return "busy"
        for path, generation in objects:
            try:
                self.bucket.blob(path, generation=generation).delete(
                    if_generation_match=generation, timeout=30
                )
            except NotFound:
                pass  # A failed earlier attempt may have removed this generation.
        document.delete(timeout=30)
        return "deleted"

    def reserve_verification(self, upload_id, uid):
        from google.cloud import firestore

        upload = self.db.collection("uploads").document(upload_id)

        @firestore.transactional
        def reserve(transaction):
            snapshot = upload.get(transaction=transaction)
            record = snapshot.to_dict() if snapshot.exists else None
            if (
                not record
                or record.get("uid") != uid
                or record.get("status") != "pending"
                or record.get("object_path") != object_path(uid, upload_id)
                or record.get("verification_attempts", 0) >= MAX_VERIFICATION_ATTEMPTS
            ):
                return False
            transaction.update(
                upload,
                {"verification_attempts": record.get("verification_attempts", 0) + 1},
            )
            return True

        return reserve(self.db.transaction())

    def list_for_user(self, uid: str, page: int = 0) -> list[dict]:
        from google.cloud.firestore_v1.base_query import FieldFilter

        query = self.db.collection("uploads").where(
            filter=FieldFilter("uid", "==", uid)
        )
        query = query.where(filter=FieldFilter("status", "==", "uploaded"))
        query = query.order_by("__name__").offset(page * 100).limit(100)
        return [
            record
            for snapshot in query.stream()
            if (record := snapshot.to_dict()) is not None
        ]

    def sign_read(self, record):
        from google.auth.transport.requests import Request

        self.credentials.refresh(Request())
        return self.bucket.blob(record["object_path"]).generate_signed_url(
            version="v4",
            expiration=timedelta(minutes=10),
            method="GET",
            query_parameters={"generation": record["generation"]},
            service_account_email=self.signer,
            access_token=self.credentials.token,
        )

    def inspect(self, record):
        import json
        import math
        import subprocess
        import tempfile

        blob = self.bucket.blob(record["object_path"])
        blob.reload(timeout=20, retry=None)
        if (
            blob.size != record["size"]
            or blob.content_type != record["content_type"]
            or not blob.generation
        ):
            raise ValueError("Object does not match upload.")
        generation = blob.generation
        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/video"
            blob.download_to_filename(
                path,
                if_generation_match=generation,
                timeout=60,
                retry=None,
                raw_download=True,
            )
            result = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-max_alloc",
                    "67108864",
                    "-protocol_whitelist",
                    "file,pipe",
                    "-f",
                    {
                        "video/mp4": "mov",
                        "video/quicktime": "mov",
                        "video/webm": "matroska",
                    }[record["content_type"]],
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "format=duration,format_name:stream=codec_type,width,height,avg_frame_rate",
                    "-of",
                    "json",
                    path,
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=20,
                check=True,
            )
            if len(result.stdout) > 65536:
                raise ValueError("Media metadata too large.")
            info = json.loads(result.stdout)
        names = set(info["format"]["format_name"].split(","))
        expected = {
            "video/mp4": {"mp4"},
            "video/quicktime": {"mov"},
            "video/webm": {"webm"},
        }
        if not names.intersection(expected[record["content_type"]]):
            raise ValueError("Video container does not match type.")
        duration = float(info["format"]["duration"])
        stream = next(s for s in info["streams"] if s["codec_type"] == "video")
        width, height = int(stream["width"]), int(stream["height"])
        fps = parse_frame_rate(stream["avg_frame_rate"])
        if not (
            math.isfinite(duration)
            and 0 < duration <= 70
            and 0 < width <= 16384
            and 0 < height <= 16384
            and math.isfinite(fps)
            and 0 < fps <= 1000
        ):
            raise ValueError("Invalid video metadata.")
        return {
            "duration": duration,
            "resolution": {"width": width, "height": height},
            "frame_rate": fps,
            "generation": str(generation),
        }

    def complete(self, upload_id, metadata):
        self.db.collection("uploads").document(upload_id).update(metadata)

    def download_video(self, record, path):
        blob = self.bucket.blob(
            record["object_path"], generation=int(record["generation"])
        )
        blob.download_to_filename(
            path,
            if_generation_match=int(record["generation"]),
            timeout=60,
            retry=None,
        )

    def reserve_analysis(self, video_id, uid, *, rerun=False):
        from google.cloud import firestore

        document = self.db.collection("uploads").document(video_id)

        @firestore.transactional
        def reserve(transaction):
            snapshot = document.get(transaction=transaction)
            record = snapshot.to_dict() if snapshot.exists else None
            if (
                not record
                or record.get("id") != video_id
                or record.get("uid") != uid
                or record.get("status") != "uploaded"
                or not record.get("generation")
            ):
                return "missing", None
            if record.get("analysis_state") == "deleting":
                return "busy", None
            if record.get("analysis") and not rerun:
                return "ready", None
            started = record.get("analysis_started_at")
            now = datetime.now(UTC)
            if (
                record.get("analysis_state") == "running"
                and isinstance(started, datetime)
                and now - started < timedelta(minutes=10)
            ):
                return "busy", None
            attempts = record.get("analysis_attempts", 0)
            if attempts >= 3:
                return "limit", None
            lease = str(uuid4())
            transaction.update(
                document,
                {
                    "analysis_state": "running",
                    "analysis_lease": lease,
                    "analysis_started_at": now,
                    "analysis_attempts": attempts + 1,
                },
            )
            return "reserved", lease

        return reserve(self.db.transaction())

    def release_analysis(self, video_id, lease, *, restore_attempt=False):
        from google.cloud import firestore

        document = self.db.collection("uploads").document(video_id)

        @firestore.transactional
        def release(transaction):
            snapshot = document.get(transaction=transaction)
            record = snapshot.to_dict() if snapshot.exists else None
            if (
                record
                and record.get("analysis_state") == "running"
                and record.get("analysis_lease") == lease
            ):
                updates = {"analysis_state": "failed"}
                if restore_attempt:
                    updates["analysis_attempts"] = max(
                        0, record.get("analysis_attempts", 0) - 1
                    )
                transaction.update(document, updates)

        release(self.db.transaction())

    def renew_analysis(self, video_id, lease):
        from google.cloud import firestore

        document = self.db.collection("uploads").document(video_id)

        @firestore.transactional
        def renew(transaction):
            snapshot = document.get(transaction=transaction)
            record = snapshot.to_dict() if snapshot.exists else None
            if (
                not record
                or record.get("analysis_state") != "running"
                or record.get("analysis_lease") != lease
            ):
                return False
            transaction.update(document, {"analysis_started_at": datetime.now(UTC)})
            return True

        return renew(self.db.transaction())

    def write_analysis(self, record, result, lease):
        import json

        import requests
        from google.api_core.exceptions import GoogleAPICallError, NotFound
        from google.auth.exceptions import GoogleAuthError
        from google.cloud import firestore

        path = f"analysis/{quote(record['uid'], safe='')}/{record['id']}/{uuid4()}.json"
        data = json.dumps(result, separators=(",", ":"), allow_nan=False).encode(
            "utf-8"
        )
        if len(data) > 4 * 1024 * 1024:
            raise ValueError("Analysis exceeds storage limit.")
        url = self.sign(path, "application/json", len(data))
        requests.put(
            url,
            data=data,
            headers=headers("application/json", len(data)),
            timeout=60,
        ).raise_for_status()
        blob = self.bucket.blob(path)
        blob.reload(timeout=20, retry=None)
        pointer = {"path": path, "generation": str(blob.generation)}
        document = self.db.collection("uploads").document(record["id"])

        @firestore.transactional
        def finish(transaction):
            snapshot = document.get(transaction=transaction)
            current = snapshot.to_dict() if snapshot.exists else None
            if (
                not current
                or current.get("analysis_state") != "running"
                or current.get("analysis_lease") != lease
            ):
                raise ValueError("Analysis reservation expired.")
            transaction.update(
                document, {"analysis": pointer, "analysis_state": "ready"}
            )
            return current.get("analysis")

        previous = finish(self.db.transaction())
        if previous:
            try:
                previous_path = previous["path"]
                previous_generation = int(previous["generation"])
                if (
                    previous_path.startswith(path.rsplit("/", 1)[0] + "/")
                    and previous_generation > 0
                ):
                    self.bucket.blob(
                        previous_path, generation=previous_generation
                    ).delete(
                        if_generation_match=previous_generation, timeout=30, retry=None
                    )
            except NotFound:
                pass
            except (
                GoogleAPICallError,
                GoogleAuthError,
                requests.RequestException,
                OSError,
                KeyError,
                TypeError,
                ValueError,
                AttributeError,
            ):
                logging.getLogger(__name__).warning(
                    "Could not remove superseded analysis."
                )
        return pointer

    def read_analysis(self, record):
        import json

        pointer = record["analysis"]
        prefix = f"analysis/{quote(record['uid'], safe='')}/{record['id']}/"
        if not pointer["path"].startswith(prefix):
            raise ValueError("Invalid analysis path.")
        generation = int(pointer["generation"])
        blob = self.bucket.blob(pointer["path"], generation=generation)
        data = blob.download_as_bytes(
            if_generation_match=generation, timeout=30, retry=None
        )
        if len(data) > 4 * 1024 * 1024:
            raise ValueError("Analysis exceeds storage limit.")
        return json.loads(data)
