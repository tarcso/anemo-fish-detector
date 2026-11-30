import logging
import os
import re
import subprocess
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal
from uuid import uuid4

import firebase_admin
from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from google.api_core.exceptions import GoogleAPICallError
from google.auth.exceptions import GoogleAuthError
from pydantic import BaseModel, ConfigDict
from pydantic_settings import BaseSettings
from requests.exceptions import RequestException

from .auth import Account, current_account
from .uploads import (
    VIDEO_TYPES,
    GoogleUploadCloud,
    InitiateRequest,
    UploadQuotaExceeded,
    headers,
    new_record,
    object_path,
)

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    firebase_project_id: str = ""
    firebase_auth_emulator_host: str = ""
    frontend_origin: str = "http://localhost:3000"
    upload_bucket: str = ""
    upload_signing_service_account: str = ""


class CompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Health(BaseModel):
    status: Literal["ok"] = "ok"


def create_app(settings: Settings | None = None, upload_cloud=None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        project_id = settings.firebase_project_id.strip()
        # The Admin SDK reads this variable itself, not our Settings object.
        emulator_host = os.environ.get("FIREBASE_AUTH_EMULATOR_HOST", "")
        if emulator_host != settings.firebase_auth_emulator_host:
            raise RuntimeError(
                "Firebase Auth emulator settings must match the process environment."
            )
        if emulator_host and (
            not project_id.startswith("demo-")
            or not re.fullmatch(r"(?:127\.0\.0\.1|localhost):[0-9]+", emulator_host)
        ):
            raise RuntimeError(
                "The Firebase Auth emulator requires a loopback host and a demo-* project."
            )

        app.state.firebase_app = (
            firebase_admin.initialize_app(
                options={"projectId": project_id}, name=f"fishreview-{uuid4()}"
            )
            if project_id
            else None
        )
        try:
            yield
        finally:
            if app.state.firebase_app is not None:
                firebase_admin.delete_app(app.state.firebase_app)

    app = FastAPI(title="FishReview API", lifespan=lifespan)
    origins = [settings.frontend_origin]
    if re.fullmatch(
        r"http://(?:localhost|127\.0\.0\.1):[0-9]{1,5}", settings.frontend_origin
    ):
        port = settings.frontend_origin.rsplit(":", 1)[1]
        other_host = (
            "127.0.0.1" if "localhost" in settings.frontend_origin else "localhost"
        )
        origins.append(f"http://{other_host}:{port}")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.get("/health")
    def health() -> Health:
        return Health()

    @app.get(
        "/api/me",
        responses={
            401: {"description": "Missing or invalid Firebase ID token"},
            503: {"description": "Token verification unavailable"},
        },
    )
    def me(
        response: Response, account: Annotated[Account, Depends(current_account)]
    ) -> Account:
        response.headers["Cache-Control"] = "no-store"
        return account

    @app.get("/api/videos")
    def videos(
        response: Response,
        account: Annotated[Account, Depends(current_account)],
        page: Annotated[int, Query(ge=0, le=100000)] = 0,
    ):
        response.headers["Cache-Control"] = "no-store"
        cloud = get_upload_cloud()
        try:
            records = cloud.list_for_user(account.uid, page)
        except (GoogleAPICallError, GoogleAuthError, RequestException, OSError):
            raise HTTPException(
                status_code=503, detail="Video library is unavailable."
            ) from None
        return [
            {
                "id": record["id"],
                "filename": record["original_filename"],
                "content_type": record["content_type"],
                "size": record["size"],
                "duration": record["duration"],
                "timestamp": record["timestamp"],
            }
            for record in records
            if record.get("uid") == account.uid
            and record.get("status") == "uploaded"
            and record.get("object_path")
            == object_path(account.uid, record.get("id", ""))
        ]

    @app.get("/api/videos/{video_id}/playback")
    def playback(
        video_id: str,
        response: Response,
        account: Annotated[Account, Depends(current_account)],
    ):
        response.headers["Cache-Control"] = "no-store"
        cloud = get_upload_cloud()
        try:
            record = cloud.get(video_id)
        except (GoogleAPICallError, GoogleAuthError, RequestException, OSError):
            raise HTTPException(
                status_code=503, detail="Video library is unavailable."
            ) from None
        if (
            not record
            or record.get("id") != video_id
            or record.get("uid") != account.uid
            or record.get("status") != "uploaded"
            or not record.get("generation")
            or record.get("object_path") != object_path(account.uid, video_id)
        ):
            raise HTTPException(status_code=404, detail="Video not found.")
        try:
            url = cloud.sign_read(record)
        except (
            GoogleAPICallError,
            GoogleAuthError,
            RequestException,
            OSError,
            ValueError,
        ):
            raise HTTPException(
                status_code=503, detail="Video playback is unavailable."
            ) from None
        return {"url": url}

    def get_upload_cloud():
        if upload_cloud is not None:
            return upload_cloud
        if not (
            settings.firebase_project_id
            and settings.upload_bucket
            and settings.upload_signing_service_account
        ):
            raise HTTPException(
                status_code=503, detail="Video upload is not configured."
            )
        try:
            return GoogleUploadCloud(
                settings.firebase_project_id,
                settings.upload_bucket,
                settings.upload_signing_service_account,
            )
        except (
            GoogleAPICallError,
            GoogleAuthError,
            RequestException,
            OSError,
            ValueError,
        ) as exc:
            logger.warning("Upload cloud initialization failed: %s", type(exc).__name__)
            raise HTTPException(
                status_code=503, detail="Video upload is unavailable."
            ) from None

    @app.post("/api/uploads/initiate")
    def initiate(
        body: InitiateRequest, account: Annotated[Account, Depends(current_account)]
    ):
        if body.content_type not in VIDEO_TYPES:
            raise HTTPException(status_code=422, detail="Unsupported video type.")
        cloud = get_upload_cloud()
        record = new_record(account.uid, body)
        try:
            url = cloud.sign(record["object_path"], body.content_type, body.size)
            cloud.create(record)
        except UploadQuotaExceeded:
            raise HTTPException(
                status_code=429,
                detail="Daily upload limit reached. Try again tomorrow.",
            ) from None
        except (
            GoogleAPICallError,
            GoogleAuthError,
            RequestException,
            OSError,
            ValueError,
        ) as exc:
            logger.warning("Upload initiation failed: %s", type(exc).__name__)
            raise HTTPException(
                status_code=503, detail="Video upload is unavailable."
            ) from None
        return {
            "id": record["id"],
            "url": url,
            "headers": headers(body.content_type, body.size),
        }

    @app.post("/api/uploads/{upload_id}/complete")
    def complete(
        upload_id: str,
        account: Annotated[Account, Depends(current_account)],
        body: CompleteRequest | None = None,
    ):
        cloud = get_upload_cloud()
        try:
            record = cloud.get(upload_id)
        except (
            GoogleAPICallError,
            GoogleAuthError,
            RequestException,
            OSError,
            ValueError,
        ):
            raise HTTPException(
                status_code=503, detail="Video upload is unavailable."
            ) from None
        if (
            not record
            or record.get("uid") != account.uid
            or record.get("id") != upload_id
            or record.get("object_path") != object_path(account.uid, upload_id)
        ):
            raise HTTPException(status_code=404, detail="Upload not found.")
        if record.get("status") == "uploaded":
            return {"id": upload_id, "status": "uploaded"}
        if record.get("status") != "pending":
            raise HTTPException(status_code=409, detail="Upload cannot be completed.")
        try:
            reserved = cloud.reserve_verification(upload_id, account.uid)
        except (GoogleAPICallError, GoogleAuthError, RequestException, OSError):
            raise HTTPException(
                status_code=503, detail="Video verification is unavailable."
            ) from None
        if not reserved:
            raise HTTPException(
                status_code=429, detail="Verification attempt limit reached."
            )
        try:
            metadata = cloud.inspect(record)
        except (
            ValueError,
            KeyError,
            TypeError,
            StopIteration,
            subprocess.SubprocessError,
        ):
            raise HTTPException(
                status_code=422,
                detail="Could not validate uploaded video. Check the file and try again.",
            ) from None
        except (GoogleAPICallError, GoogleAuthError, RequestException, OSError):
            raise HTTPException(
                status_code=503, detail="Video verification is unavailable."
            ) from None
        try:
            cloud.complete(upload_id, {**metadata, "status": "uploaded"})
        except (GoogleAPICallError, GoogleAuthError, RequestException, OSError):
            raise HTTPException(
                status_code=503, detail="Video verification is unavailable."
            ) from None
        return {"id": upload_id, "status": "uploaded"}

    return app


app = create_app()
