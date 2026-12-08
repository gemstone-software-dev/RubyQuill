"""App-wide browser session cookie + XDG store."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from app.config import get_settings
from app.fs.sessions import (
    LEGACY_COOKIE_NAME,
    ensure_session,
    session_cookie_name,
    touch_session,
)
from app.fs.instance import get_or_create_instance_id

router = APIRouter(prefix="/api/session", tags=["session"])


class SessionTouchBody(BaseModel):
    active_tab_id: Optional[str] = None
    open_project_slug: Optional[str] = None
    clear_project: bool = False


def _set_cookie(response: Response, cookie_name: str, session_id: str) -> None:
    max_age = get_settings().session_cookie_max_age_seconds
    response.set_cookie(
        key=cookie_name,
        value=session_id,
        httponly=True,
        samesite="lax",
        path="/",
        max_age=max_age,
    )


def _clear_cookie(response: Response, cookie_name: str) -> None:
    response.delete_cookie(key=cookie_name, path="/")


def _session_cookie_for_request(request: Request) -> tuple[str, str | None, bool]:
    cookie_name = session_cookie_name(get_or_create_instance_id())
    sid = request.cookies.get(cookie_name)
    migrated_legacy = False
    if sid is None:
        sid = request.cookies.get(LEGACY_COOKIE_NAME)
        migrated_legacy = sid is not None
    return cookie_name, sid, migrated_legacy


@router.get("")
@router.post("")
def get_or_create_session(request: Request, response: Response) -> dict[str, Any]:
    cookie_name, cookie_sid, migrated_legacy = _session_cookie_for_request(request)
    try:
        doc = ensure_session(cookie_sid)
        _set_cookie(response, cookie_name, doc["session_id"])
        if migrated_legacy and cookie_name != LEGACY_COOKIE_NAME:
            _clear_cookie(response, LEGACY_COOKIE_NAME)
        return {"session": doc}
    except OSError as exc:
        raise HTTPException(
            status_code=503,
            detail=(
                f"Session store unavailable ({type(exc).__name__}). "
                "Retry, or clear site cookies for this origin and reload."
            ),
        ) from exc


@router.patch("")
def patch_session(
    request: Request, response: Response, body: SessionTouchBody
) -> dict[str, Any]:
    cookie_name, cookie_sid, migrated_legacy = _session_cookie_for_request(request)
    try:
        doc = ensure_session(cookie_sid)
        doc = touch_session(
            doc["session_id"],
            active_tab_id=body.active_tab_id,
            open_project_slug=body.open_project_slug,
            clear_project=body.clear_project,
        )
        _set_cookie(response, cookie_name, doc["session_id"])
        if migrated_legacy and cookie_name != LEGACY_COOKIE_NAME:
            _clear_cookie(response, LEGACY_COOKIE_NAME)
        return {"session": doc}
    except OSError as exc:
        raise HTTPException(
            status_code=503,
            detail=(
                f"Session store unavailable ({type(exc).__name__}). "
                "Retry, or clear site cookies for this origin and reload."
            ),
        ) from exc
