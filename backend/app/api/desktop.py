"""Desktop window: focus requests, and saving a file the user just chose."""

from __future__ import annotations

import secrets
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request

from app.fs.atomic import fs_path

router = APIRouter(prefix="/api/desktop", tags=["desktop"])

TOKEN_HEADER = "X-RubyQuill-Desktop-Token"

_window: tuple[str, Callable[[], None]] | None = None
_save_lock = threading.Lock()
_approved_save: Path | None = None


def register_window(token: str, show: Callable[[], None]) -> None:
    """Called by the desktop launcher once its window is on screen."""
    global _window
    _window = (token, show)


def unregister_window() -> None:
    global _window, _approved_save
    _window = None
    with _save_lock:
        _approved_save = None


def approve_save_path(path: str | Path) -> None:
    """Remember the path from the Save dialog until the page writes it."""
    global _approved_save
    resolved = Path(path).expanduser().resolve()
    with _save_lock:
        _approved_save = resolved


def clear_save_path() -> None:
    global _approved_save
    with _save_lock:
        _approved_save = None


def take_save_path() -> Path | None:
    """Return the approved path and forget it. A second write is refused."""
    global _approved_save
    with _save_lock:
        path = _approved_save
        _approved_save = None
        return path


@router.post("/show", status_code=204, include_in_schema=False)
def show_window(token: Annotated[str, Header(alias=TOKEN_HEADER)] = "") -> None:
    window = _window
    if window is None:
        raise HTTPException(404, "No desktop window")
    expected, show = window
    if not secrets.compare_digest(token.encode(), expected.encode()):
        raise HTTPException(403, "Invalid desktop token")
    show()


@router.post("/save", include_in_schema=False)
async def save_chosen_file(request: Request) -> dict[str, str]:
    """Write the request body to the path the Save dialog just returned."""
    if _window is None:
        raise HTTPException(404, "No desktop window")
    path = take_save_path()
    if path is None:
        raise HTTPException(409, "No save location was chosen")
    parent = path.parent
    if not parent.is_dir():
        raise HTTPException(400, f"Folder not found: {parent}")
    body = await request.body()
    try:
        with open(fs_path(path), "wb") as handle:
            handle.write(body)
    except OSError as exc:
        raise HTTPException(500, f"Could not save the file: {exc}") from exc
    return {"path": str(path)}
