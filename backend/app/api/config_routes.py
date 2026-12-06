"""App-wide configuration API (XDG TOML)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Union

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.app_config import load_app_config, update_app_config
from app.config import reload_settings
from app.duration import DurationError

router = APIRouter(prefix="/api/config", tags=["config"])

DurationValue = Union[str, int]


class UpdateConfigBody(BaseModel):
    projects_dir: Optional[str] = None
    user_name: Optional[str] = Field(default=None, min_length=1)
    machine_name: Optional[str] = Field(default=None, min_length=1)
    lock_stale: Optional[DurationValue] = None
    session_cookie_max_age: Optional[DurationValue] = None
    session_store_ttl: Optional[DurationValue] = None
    git_auto_commit: Optional[DurationValue] = None
    wal_checkpoint_interval: Optional[DurationValue] = None
    wal_idle_flush: Optional[DurationValue] = None
    wal_max_flush: Optional[DurationValue] = None
    lock_request_timeout: Optional[DurationValue] = None
    lock_sync_wait: Optional[DurationValue] = None
    lock_heartbeat_disk: Optional[DurationValue] = None
    # Legacy aliases (still accepted; stored as human duration keys)
    lock_stale_seconds: Optional[DurationValue] = None
    git_auto_commit_interval_seconds: Optional[DurationValue] = None
    session_cookie_max_age_seconds: Optional[DurationValue] = None
    session_store_ttl_seconds: Optional[DurationValue] = None
    wal_checkpoint_interval_seconds: Optional[DurationValue] = None
    wal_idle_flush_seconds: Optional[DurationValue] = None
    wal_max_flush_seconds: Optional[DurationValue] = None
    lock_request_timeout_seconds: Optional[DurationValue] = None
    lock_sync_wait_seconds: Optional[DurationValue] = None
    lock_heartbeat_disk_seconds: Optional[DurationValue] = None


@router.get("")
def get_config() -> dict[str, Any]:
    cfg = load_app_config(create_if_missing=True)
    return {"config": cfg}


@router.put("")
def put_config(body: UpdateConfigBody) -> dict[str, Any]:
    updates = body.model_dump(exclude_none=True)
    if "projects_dir" in updates:
        updates["projects_dir"] = str(Path(updates["projects_dir"]).expanduser())
    try:
        cfg = update_app_config(updates)
    except DurationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    reload_settings()
    return {"config": cfg}
