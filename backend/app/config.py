"""Application configuration (loaded from XDG TOML)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field

from app.app_config import (
    DEFAULT_CLOUD_BACKUP_FREQUENCY,
    DEFAULT_CLOUD_BACKUP_FREQUENCY_SECONDS,
    DEFAULT_CLOUD_BACKUP_KEEP,
    DEFAULT_CLOUD_BACKUP_PREFIX,
    DEFAULT_CLOUD_BACKUP_REGION,
    DEFAULT_FONT_CACHE_MAX_BYTES,
    DEFAULT_GIT_AUTO_COMMIT_SECONDS,
    DEFAULT_KEEP_PRINT_WORKDIR,
    DEFAULT_LOCK_HEARTBEAT_DISK_SECONDS,
    DEFAULT_LOCK_REQUEST_TIMEOUT_SECONDS,
    DEFAULT_LOCK_STALE_SECONDS,
    DEFAULT_LOCK_SYNC_WAIT_SECONDS,
    DEFAULT_LOG_LEVEL,
    DEFAULT_SESSION_COOKIE_MAX_AGE_SECONDS,
    DEFAULT_SESSION_STORE_TTL_SECONDS,
    DEFAULT_WAL_CHECKPOINT_SECONDS,
    DEFAULT_WAL_IDLE_FLUSH_SECONDS,
    DEFAULT_WAL_MAX_FLUSH_SECONDS,
    default_cloud_backup_credentials_file,
    default_machine_name,
    default_manuscripts_dir,
    default_projects_dir,
    default_user_name,
    load_app_config,
)

DEFAULT_USER_ID = "local_admin"


class CloudBackupSettings(BaseModel):
    """S3-compatible offsite backup settings (secrets live in credentials_file)."""

    enabled: bool = False
    endpoint: str = ""
    region: str = DEFAULT_CLOUD_BACKUP_REGION
    bucket: str = ""
    prefix: str = DEFAULT_CLOUD_BACKUP_PREFIX
    frequency: str = DEFAULT_CLOUD_BACKUP_FREQUENCY
    frequency_seconds: int = DEFAULT_CLOUD_BACKUP_FREQUENCY_SECONDS
    keep: int = DEFAULT_CLOUD_BACKUP_KEEP
    credentials_file: str = Field(default_factory=default_cloud_backup_credentials_file)
    path_style: bool = True


class Settings(BaseModel):
    """Runtime settings for the local RubyQuill server."""

    projects_dir: Path = Field(default_factory=default_projects_dir)
    manuscripts_dir: Path = Field(default_factory=default_manuscripts_dir)
    default_user_id: str = DEFAULT_USER_ID
    user_name: str = Field(default_factory=default_user_name)
    machine_name: str = Field(default_factory=default_machine_name)
    lock_stale_seconds: int = DEFAULT_LOCK_STALE_SECONDS
    wal_checkpoint_interval_seconds: int = DEFAULT_WAL_CHECKPOINT_SECONDS
    wal_idle_flush_seconds: int = DEFAULT_WAL_IDLE_FLUSH_SECONDS
    wal_max_flush_seconds: int = DEFAULT_WAL_MAX_FLUSH_SECONDS
    lock_request_timeout_seconds: int = DEFAULT_LOCK_REQUEST_TIMEOUT_SECONDS
    lock_sync_wait_seconds: int = DEFAULT_LOCK_SYNC_WAIT_SECONDS
    lock_heartbeat_disk_seconds: int = DEFAULT_LOCK_HEARTBEAT_DISK_SECONDS
    git_auto_commit_interval_seconds: int = DEFAULT_GIT_AUTO_COMMIT_SECONDS
    session_cookie_max_age_seconds: int = DEFAULT_SESSION_COOKIE_MAX_AGE_SECONDS
    session_store_ttl_seconds: int = DEFAULT_SESSION_STORE_TTL_SECONDS
    keep_print_workdir: bool = DEFAULT_KEEP_PRINT_WORKDIR
    log_level: str = DEFAULT_LOG_LEVEL
    font_cache_max_bytes: int = DEFAULT_FONT_CACHE_MAX_BYTES
    cloud_backup: CloudBackupSettings = Field(default_factory=CloudBackupSettings)
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        ]
    )


def settings_from_app_config(*, create_if_missing: bool = True) -> Settings:
    cfg = load_app_config(create_if_missing=create_if_missing)
    cb = cfg.get("cloud_backup") or {}
    return Settings(
        projects_dir=Path(str(cfg["projects_dir"])).expanduser(),
        manuscripts_dir=Path(str(cfg["manuscripts_dir"])).expanduser(),
        user_name=str(cfg["user_name"]),
        machine_name=str(cfg["machine_name"]),
        default_user_id=str(cfg["user_name"]),
        lock_stale_seconds=int(cfg["lock_stale_seconds"]),
        wal_checkpoint_interval_seconds=int(cfg["wal_checkpoint_interval_seconds"]),
        wal_idle_flush_seconds=int(cfg["wal_idle_flush_seconds"]),
        wal_max_flush_seconds=int(cfg["wal_max_flush_seconds"]),
        lock_request_timeout_seconds=int(cfg["lock_request_timeout_seconds"]),
        lock_sync_wait_seconds=int(cfg["lock_sync_wait_seconds"]),
        lock_heartbeat_disk_seconds=int(cfg["lock_heartbeat_disk_seconds"]),
        git_auto_commit_interval_seconds=int(
            cfg["git_auto_commit_interval_seconds"]
        ),
        session_cookie_max_age_seconds=int(cfg["session_cookie_max_age_seconds"]),
        session_store_ttl_seconds=int(cfg["session_store_ttl_seconds"]),
        keep_print_workdir=bool(cfg.get("keep_print_workdir", DEFAULT_KEEP_PRINT_WORKDIR)),
        log_level=str(cfg.get("log_level", DEFAULT_LOG_LEVEL)),
        font_cache_max_bytes=int(
            cfg.get("font_cache_max_bytes", DEFAULT_FONT_CACHE_MAX_BYTES)
        ),
        cloud_backup=CloudBackupSettings(
            enabled=bool(cb.get("enabled", False)),
            endpoint=str(cb.get("endpoint") or ""),
            region=str(cb.get("region") or DEFAULT_CLOUD_BACKUP_REGION),
            bucket=str(cb.get("bucket") or ""),
            prefix=str(cb.get("prefix") or DEFAULT_CLOUD_BACKUP_PREFIX),
            frequency=str(cb.get("frequency") or DEFAULT_CLOUD_BACKUP_FREQUENCY),
            frequency_seconds=int(
                cb.get("frequency_seconds") or DEFAULT_CLOUD_BACKUP_FREQUENCY_SECONDS
            ),
            keep=int(cb.get("keep") or DEFAULT_CLOUD_BACKUP_KEEP),
            credentials_file=str(
                cb.get("credentials_file") or default_cloud_backup_credentials_file()
            ),
            path_style=bool(cb.get("path_style", True)),
        ),
    )


@lru_cache
def get_settings() -> Settings:
    settings = settings_from_app_config(create_if_missing=True)
    # One-time split of combined project folders. Imported here to avoid a cycle.
    from app.fs.layout_migrate import migrate_library

    settings = migrate_library(settings)
    settings.projects_dir.mkdir(parents=True, exist_ok=True)
    settings.manuscripts_dir.mkdir(parents=True, exist_ok=True)
    return settings


def reload_settings() -> Settings:
    """Clear cache and reload from TOML (e.g. after PUT /api/config)."""
    clear = getattr(get_settings, "cache_clear", None)
    if callable(clear):
        clear()
    return get_settings()
