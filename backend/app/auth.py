"""Auth stubs — local identity from app config; project role derived from owner."""

from __future__ import annotations

from typing import TypedDict

from app.config import get_settings


class CurrentUser(TypedDict):
    id: str
    machine: str
    role: str


def get_current_user(*, project_owner: str | None = None) -> CurrentUser:
    """Return the local actor from config.toml.

    When ``project_owner`` is provided, ``role`` is ``owner`` if the local
    ``user_name`` matches, otherwise ``editor``. Without a project context the
    role defaults to ``owner`` (single-install admin).
    """
    settings = get_settings()
    user_id = settings.user_name
    if project_owner is None:
        role = "owner"
    else:
        role = "owner" if user_id == project_owner else "editor"
    return {
        "id": user_id,
        "machine": settings.machine_name,
        "role": role,
    }


def require_project_owner(project_owner: str) -> CurrentUser:
    """Raise PermissionError unless the local user owns the project."""
    user = get_current_user(project_owner=project_owner)
    if user["role"] != "owner":
        raise PermissionError(
            f"Only the project owner ({project_owner}) may perform this action"
        )
    return user
