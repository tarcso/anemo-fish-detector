import logging
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth, exceptions
from google.auth.exceptions import DefaultCredentialsError
from pydantic import BaseModel

logger = logging.getLogger(__name__)
bearer = HTTPBearer(auto_error=False)


class Account(BaseModel):
    uid: str
    email: str | None = None


def unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=401,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"},
    )


def current_account(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Account:
    if credentials is None or len(credentials.credentials.split()) != 1:
        raise unauthorized(
            "Send a Firebase ID token in the Authorization bearer header."
        )

    firebase_app = request.app.state.firebase_app
    if firebase_app is None:
        raise HTTPException(
            status_code=503, detail="Firebase Authentication is not configured."
        )

    try:
        claims = auth.verify_id_token(credentials.credentials, app=firebase_app)
    except auth.ExpiredIdTokenError:
        raise unauthorized(
            "Firebase ID token expired. Refresh your session and try again."
        ) from None
    except (auth.InvalidIdTokenError, ValueError):
        raise unauthorized("Invalid Firebase ID token.") from None
    except (exceptions.FirebaseError, DefaultCredentialsError):
        logger.warning("Firebase token verification is unavailable.")
        raise HTTPException(
            status_code=503,
            detail="Firebase token verification is unavailable. Try again later.",
        ) from None

    return Account(uid=claims["uid"], email=claims.get("email"))
