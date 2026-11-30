import os
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal
from uuid import uuid4

import firebase_admin
from fastapi import Depends, FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pydantic_settings import BaseSettings

from .auth import Account, current_account


class Settings(BaseSettings):
    firebase_project_id: str = ""
    firebase_auth_emulator_host: str = ""
    frontend_origin: str = "http://localhost:3000"


class Health(BaseModel):
    status: Literal["ok"] = "ok"


def create_app(settings: Settings | None = None) -> FastAPI:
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
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_methods=["GET"],
        allow_headers=["Authorization"],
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

    return app


app = create_app()
