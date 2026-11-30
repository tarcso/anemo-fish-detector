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
            and 0 < duration <= 60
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
