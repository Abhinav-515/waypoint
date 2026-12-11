import os
import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

from waypoint.sessions import (
    create_session,
    revoke_session,
    validate_csrf,
    validate_session,
)

router = APIRouter(prefix="/dashboard-auth", tags=["dashboard-auth"])

SESSION_COOKIE = "waypoint_admin_session"
CSRF_COOKIE = "waypoint_csrf"
SESSION_MAX_AGE = 8 * 60 * 60


class LoginRequest(BaseModel):
    token: str = Field(min_length=1, max_length=4096)


def require_dashboard_session(request: Request) -> str:
    session_id = request.cookies.get(SESSION_COOKIE)

    if not session_id or not validate_session(session_id):
        raise HTTPException(status_code=401, detail="Dashboard login required.")

    return session_id


def require_dashboard_csrf(
    request: Request,
    session_id: Annotated[str, Depends(require_dashboard_session)],
    csrf_header: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> str:
    origin = request.headers.get("origin")
    expected_origin = f"{request.url.scheme}://{request.url.netloc}"

    if not origin or origin.rstrip("/") != expected_origin.rstrip("/"):
        raise HTTPException(status_code=403, detail="Invalid request origin.")

    if not csrf_header or not validate_csrf(session_id, csrf_header):
        raise HTTPException(status_code=403, detail="Invalid CSRF token.")

    return session_id


@router.post("/login")
def dashboard_login(payload: LoginRequest, response: Response):
    expected_token = os.getenv("WAYPOINT_API_TOKEN")

    if not expected_token:
        raise HTTPException(
            status_code=503,
            detail="Dashboard authentication is not configured.",
        )

    if not secrets.compare_digest(payload.token, expected_token):
        raise HTTPException(
            status_code=401, detail="Invalid administrator credentials."
        )

    session_id, csrf_token = create_session()
    secure_cookie = os.getenv("COOKIE_SECURE", "true").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }

    response.set_cookie(
        key=SESSION_COOKIE,
        value=session_id,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        secure=secure_cookie,
        samesite="strict",
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE,
        value=csrf_token,
        max_age=SESSION_MAX_AGE,
        httponly=False,
        secure=secure_cookie,
        samesite="strict",
        path="/",
    )

    return {"authenticated": True, "csrf_token": csrf_token}


@router.get("/me")
def dashboard_me(
    session_id: Annotated[str, Depends(require_dashboard_session)],
):
    return {"authenticated": True}


@router.post("/logout")
def dashboard_logout(
    response: Response,
    session_id: Annotated[str, Depends(require_dashboard_csrf)],
):
    revoke_session(session_id)
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="strict")
    response.delete_cookie(CSRF_COOKIE, path="/", samesite="strict")

    return {"authenticated": False}
