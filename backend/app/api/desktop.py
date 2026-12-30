"""Lets a second desktop launch bring the running window to the front."""

from __future__ import annotations

import secrets
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException

router = APIRouter(prefix="/api/desktop", tags=["desktop"])

TOKEN_HEADER = "X-RubyQuill-Desktop-Token"

_window: tuple[str, Callable[[], None]] | None = None


def register_window(token: str, show: Callable[[], None]) -> None:
    """Called by the desktop launcher once its window is on screen."""
    global _window
    _window = (token, show)


def unregister_window() -> None:
    global _window
    _window = None


@router.post("/show", status_code=204, include_in_schema=False)
def show_window(token: Annotated[str, Header(alias=TOKEN_HEADER)] = "") -> None:
    window = _window
    if window is None:
        raise HTTPException(404, "No desktop window")
    expected, show = window
    if not secrets.compare_digest(token.encode(), expected.encode()):
        raise HTTPException(403, "Invalid desktop token")
    show()
