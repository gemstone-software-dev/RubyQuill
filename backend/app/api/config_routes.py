"""App-wide configuration API (XDG TOML)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Union

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.app_config import ByteSizeError, load_app_config, update_app_config
from app.config import get_settings, reload_settings
from app.duration import DurationError
from app.fs.cloud_backup import (
    clear_credentials,
    credentials_configured,
    save_credentials,
    test_connection,
)
from app.fs.instance import get_or_create_instance_id, regenerate_instance_id
from app.fs.sessions import (
    LEGACY_COOKIE_NAME,
    ensure_session,
    session_cookie_name,
)

router = APIRouter(prefix="/api/config", tags=["config"])

DurationValue = Union[str, int]


class CloudBackupUpdate(BaseModel):
    enabled: Optional[bool] = None
    endpoint: Optional[str] = None
    region: Optional[str] = None
    bucket: Optional[str] = None
    prefix: Optional[str] = None
    frequency: Optional[DurationValue] = None
    keep: Optional[int] = Field(default=None, ge=1)
    path_style: Optional[bool] = None


class CloudBackupCredentialsBody(BaseModel):
    access_key_id: str = Field(min_length=1)
    secret_access_key: str = Field(min_length=1)


class UpdateConfigBody(BaseModel):
    projects_dir: Optional[str] = None
    manuscripts_dir: Optional[str] = None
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
    cloud_backup: Optional[CloudBackupUpdate] = None
    font_cache_max: Optional[Union[str, int]] = None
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


def _set_session_cookie(response: Response, cookie_name: str, session_id: str) -> None:
    max_age = get_settings().session_cookie_max_age_seconds
    response.set_cookie(
        key=cookie_name,
        value=session_id,
        httponly=True,
        samesite="lax",
        path="/",
        max_age=max_age,
    )


def _with_instance_fields(cfg: dict[str, Any]) -> dict[str, Any]:
    inst = get_or_create_instance_id()
    out = dict(cfg)
    out["instance_id"] = inst
    out["session_cookie_name"] = session_cookie_name(inst)
    return out


def _public_config(cfg: dict[str, Any]) -> dict[str, Any]:
    """Attach instance fields + credentials_configured; never expose secrets."""
    out = _with_instance_fields(cfg)
    cb = dict(out.get("cloud_backup") or {})
    # Path is advanced/power-user only — omit from API responses for UI.
    cb.pop("credentials_file", None)
    cb["credentials_configured"] = credentials_configured()
    out["cloud_backup"] = cb
    out.pop("keep_print_workdir", None)
    out.pop("log_level", None)
    return out


@router.get("")
def get_config() -> dict[str, Any]:
    cfg = load_app_config(create_if_missing=True)
    return {"config": _public_config(cfg)}


@router.put("")
def put_config(body: UpdateConfigBody) -> dict[str, Any]:
    updates = body.model_dump(exclude_none=True)
    if "projects_dir" in updates:
        updates["projects_dir"] = str(Path(updates["projects_dir"]).expanduser())
    if "manuscripts_dir" in updates:
        updates["manuscripts_dir"] = str(
            Path(updates["manuscripts_dir"]).expanduser()
        )
    try:
        cfg = update_app_config(updates)
    except DurationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ByteSizeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    reload_settings()
    return {"config": _public_config(cfg)}


@router.post("/cloud-backup/test")
def post_cloud_backup_test() -> dict[str, Any]:
    """Probe HeadBucket with current cloud_backup settings (never returns secrets)."""
    return test_connection()


@router.put("/cloud-backup/credentials")
def put_cloud_backup_credentials(body: CloudBackupCredentialsBody) -> dict[str, Any]:
    """Write managed credentials file (never echoed back)."""
    try:
        save_credentials(body.access_key_id, body.secret_access_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"ok": True, "credentials_configured": True}


@router.delete("/cloud-backup/credentials")
def delete_cloud_backup_credentials() -> dict[str, Any]:
    """Remove managed credentials file."""
    try:
        cleared = clear_credentials()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"ok": True, "credentials_configured": False, "cleared": cleared}


@router.post("/instance-id/regenerate")
def post_regenerate_instance_id(
    request: Request, response: Response
) -> dict[str, Any]:
    try:
        old_id, new_id = regenerate_instance_id()
        old_cookie = session_cookie_name(old_id)
        new_cookie = session_cookie_name(new_id)
        sid = (
            request.cookies.get(old_cookie)
            or request.cookies.get(new_cookie)
            or request.cookies.get(LEGACY_COOKIE_NAME)
        )
        doc = ensure_session(sid)
        _set_session_cookie(response, new_cookie, doc["session_id"])
        if old_cookie != new_cookie:
            response.delete_cookie(key=old_cookie, path="/")
        if LEGACY_COOKIE_NAME != new_cookie:
            response.delete_cookie(key=LEGACY_COOKIE_NAME, path="/")
        cfg = _public_config(load_app_config(create_if_missing=True))
        return {"config": cfg, "session": doc}
    except OSError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
