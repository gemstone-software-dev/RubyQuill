"""XDG app-wide TOML configuration (read via tomllib, write via tomli-w)."""

from __future__ import annotations

import getpass
import os
import socket
import tomllib
from pathlib import Path
from typing import Any

import tomli_w

from app.duration import DurationError, parse_duration

APP_NAME = "RubyQuill"

DEFAULT_LOCK_STALE_SECONDS = 30 * 60  # 30m
DEFAULT_WAL_CHECKPOINT_SECONDS = 30
DEFAULT_WAL_IDLE_FLUSH_SECONDS = 45
DEFAULT_WAL_MAX_FLUSH_SECONDS = 180
DEFAULT_LOCK_REQUEST_TIMEOUT_SECONDS = 45
DEFAULT_LOCK_SYNC_WAIT_SECONDS = 90
DEFAULT_LOCK_HEARTBEAT_DISK_SECONDS = 120
DEFAULT_GIT_AUTO_COMMIT_SECONDS = 10 * 60  # 10m
DEFAULT_SESSION_COOKIE_MAX_AGE_SECONDS = 30 * 24 * 60 * 60  # 30d
DEFAULT_SESSION_STORE_TTL_SECONDS = 5 * 7 * 24 * 60 * 60  # 5w

DEFAULT_LOCK_STALE = "30m"
DEFAULT_GIT_AUTO_COMMIT = "10m"
DEFAULT_SESSION_COOKIE_MAX_AGE = "30d"
DEFAULT_SESSION_STORE_TTL = "5w"
DEFAULT_USER_NAME_FALLBACK = "local_admin"


def default_user_name() -> str:
    try:
        name = getpass.getuser().strip()
    except Exception:
        name = ""
    return name or DEFAULT_USER_NAME_FALLBACK


def default_machine_name() -> str:
    try:
        name = socket.gethostname().strip()
    except Exception:
        name = ""
    return name or "localhost"


def xdg_config_home() -> Path:
    raw = os.environ.get("XDG_CONFIG_HOME")
    if raw:
        return Path(raw).expanduser()
    return Path.home() / ".config"


def xdg_data_home() -> Path:
    raw = os.environ.get("XDG_DATA_HOME")
    if raw:
        return Path(raw).expanduser()
    return Path.home() / ".local" / "share"


def default_projects_dir() -> Path:
    return xdg_data_home() / APP_NAME


def app_config_path() -> Path:
    return xdg_config_home() / APP_NAME / "config.toml"


def _pick_duration(
    raw: dict[str, Any],
    key: str,
    legacy_seconds_key: str | None,
    default_seconds: int,
) -> tuple[Any, int]:
    """Return (display_value, seconds). Prefer human key, then legacy *_seconds."""
    if key in raw and raw[key] is not None:
        display = raw[key]
        return display, parse_duration(display)
    if legacy_seconds_key and legacy_seconds_key in raw and raw[legacy_seconds_key] is not None:
        seconds = parse_duration(raw[legacy_seconds_key])
        return seconds, seconds
    return (
        {
            "lock_stale": DEFAULT_LOCK_STALE,
            "git_auto_commit": DEFAULT_GIT_AUTO_COMMIT,
            "session_cookie_max_age": DEFAULT_SESSION_COOKIE_MAX_AGE,
            "session_store_ttl": DEFAULT_SESSION_STORE_TTL,
        }.get(key, default_seconds),
        default_seconds,
    )


def _int_key(raw: dict[str, Any], key: str, default: int) -> int:
    if key in raw and raw[key] is not None:
        return int(raw[key])
    return default


def resolve_app_config(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize raw TOML into display keys + resolved seconds."""
    projects = str(
        Path(str(raw.get("projects_dir") or default_projects_dir())).expanduser()
    )

    lock_display, lock_secs = _pick_duration(
        raw, "lock_stale", "lock_stale_seconds", DEFAULT_LOCK_STALE_SECONDS
    )
    git_display, git_secs = _pick_duration(
        raw,
        "git_auto_commit",
        "git_auto_commit_interval_seconds",
        DEFAULT_GIT_AUTO_COMMIT_SECONDS,
    )
    cookie_display, cookie_secs = _pick_duration(
        raw,
        "session_cookie_max_age",
        "session_cookie_max_age_seconds",
        DEFAULT_SESSION_COOKIE_MAX_AGE_SECONDS,
    )
    ttl_display, ttl_secs = _pick_duration(
        raw,
        "session_store_ttl",
        "session_store_ttl_seconds",
        DEFAULT_SESSION_STORE_TTL_SECONDS,
    )

    wal = raw.get("wal_checkpoint_interval_seconds", DEFAULT_WAL_CHECKPOINT_SECONDS)
    wal_secs = int(wal)

    user_name = str(raw.get("user_name") or default_user_name()).strip() or default_user_name()
    machine_name = (
        str(raw.get("machine_name") or default_machine_name()).strip()
        or default_machine_name()
    )

    return {
        "projects_dir": projects,
        "user_name": user_name,
        "machine_name": machine_name,
        "lock_stale": lock_display,
        "lock_stale_seconds": lock_secs,
        "session_cookie_max_age": cookie_display,
        "session_cookie_max_age_seconds": cookie_secs,
        "session_store_ttl": ttl_display,
        "session_store_ttl_seconds": ttl_secs,
        "git_auto_commit": git_display,
        "git_auto_commit_interval_seconds": git_secs,
        "wal_checkpoint_interval_seconds": wal_secs,
        "wal_idle_flush_seconds": _int_key(
            raw, "wal_idle_flush_seconds", DEFAULT_WAL_IDLE_FLUSH_SECONDS
        ),
        "wal_max_flush_seconds": _int_key(
            raw, "wal_max_flush_seconds", DEFAULT_WAL_MAX_FLUSH_SECONDS
        ),
        "lock_request_timeout_seconds": _int_key(
            raw, "lock_request_timeout_seconds", DEFAULT_LOCK_REQUEST_TIMEOUT_SECONDS
        ),
        "lock_sync_wait_seconds": _int_key(
            raw, "lock_sync_wait_seconds", DEFAULT_LOCK_SYNC_WAIT_SECONDS
        ),
        "lock_heartbeat_disk_seconds": _int_key(
            raw, "lock_heartbeat_disk_seconds", DEFAULT_LOCK_HEARTBEAT_DISK_SECONDS
        ),
    }


def default_app_config() -> dict[str, Any]:
    """Resolved defaults (used when keys are omitted)."""
    return resolve_app_config({"projects_dir": str(default_projects_dir())})


def default_config_toml_text(projects_dir: str | None = None) -> str:
    """First-run config file: projects_dir live; duration defaults commented out."""
    root = str(Path(projects_dir or default_projects_dir()).expanduser())
    return (
        f'projects_dir = "{root}"\n'
        f'# user_name = "{default_user_name()}"\n'
        f'# machine_name = "{default_machine_name()}"\n'
        "\n"
        "# Durations: seconds, or 30m / 12h / 7d / 2w / 1y (max 1y = 365d)\n"
        f'# lock_stale = "{DEFAULT_LOCK_STALE}"\n'
        f'# session_cookie_max_age = "{DEFAULT_SESSION_COOKIE_MAX_AGE}"\n'
        f'# session_store_ttl = "{DEFAULT_SESSION_STORE_TTL}"\n'
        f'# git_auto_commit = "{DEFAULT_GIT_AUTO_COMMIT}"\n'
        "\n"
        f"# wal_checkpoint_interval_seconds = {DEFAULT_WAL_CHECKPOINT_SECONDS}\n"
        f"# wal_idle_flush_seconds = {DEFAULT_WAL_IDLE_FLUSH_SECONDS}\n"
        f"# wal_max_flush_seconds = {DEFAULT_WAL_MAX_FLUSH_SECONDS}\n"
        f"# lock_request_timeout_seconds = {DEFAULT_LOCK_REQUEST_TIMEOUT_SECONDS}\n"
        f"# lock_sync_wait_seconds = {DEFAULT_LOCK_SYNC_WAIT_SECONDS}\n"
        f"# lock_heartbeat_disk_seconds = {DEFAULT_LOCK_HEARTBEAT_DISK_SECONDS}\n"
    )


def load_app_config(*, create_if_missing: bool = True) -> dict[str, Any]:
    """Load app TOML; optionally write defaults on first run. Returns resolved dict."""
    path = app_config_path()
    if not path.is_file():
        if create_if_missing:
            _write_text_config(default_config_toml_text())
        return default_app_config()

    with open(path, "rb") as fh:
        data = tomllib.load(fh)

    return resolve_app_config(data)


_STRING_CONFIG_KEYS = (
    "lock_stale",
    "session_cookie_max_age",
    "session_store_ttl",
    "git_auto_commit",
    "wal_checkpoint_interval_seconds",
    "wal_idle_flush_seconds",
    "wal_max_flush_seconds",
    "lock_request_timeout_seconds",
    "lock_sync_wait_seconds",
    "lock_heartbeat_disk_seconds",
    "user_name",
    "machine_name",
)


def save_app_config(config: dict[str, Any]) -> Path:
    """Write config TOML. Duration knobs stored as provided (string or int)."""
    path = app_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    payload: dict[str, Any] = {
        "projects_dir": str(
            Path(str(config.get("projects_dir") or default_projects_dir())).expanduser()
        ),
    }

    for key in _STRING_CONFIG_KEYS:
        if key in config and config[key] is not None:
            payload[key] = config[key]

    # Allow writing legacy second keys if callers only pass those.
    legacy_map = {
        "lock_stale_seconds": "lock_stale",
        "git_auto_commit_interval_seconds": "git_auto_commit",
        "session_cookie_max_age_seconds": "session_cookie_max_age",
        "session_store_ttl_seconds": "session_store_ttl",
    }
    for legacy, modern in legacy_map.items():
        if modern not in payload and legacy in config and config[legacy] is not None:
            payload[modern] = config[legacy]

    # Validate durations before write
    resolve_app_config(payload)

    tmp = path.with_suffix(".toml.tmp")
    with open(tmp, "wb") as fh:
        tomli_w.dump(payload, fh)
    tmp.replace(path)
    return path


def update_app_config(updates: dict[str, Any]) -> dict[str, Any]:
    """Merge updates into on-disk config and return resolved config."""
    path = app_config_path()
    raw: dict[str, Any] = {}
    if path.is_file():
        with open(path, "rb") as fh:
            raw = tomllib.load(fh)

    for key, value in updates.items():
        if value is None:
            continue
        if key in (
            "lock_stale",
            "session_cookie_max_age",
            "session_store_ttl",
            "git_auto_commit",
        ):
            parse_duration(value)  # validate early
            raw[key] = value
            if key == "lock_stale":
                raw.pop("lock_stale_seconds", None)
            elif key == "git_auto_commit":
                raw.pop("git_auto_commit_interval_seconds", None)
            elif key == "session_cookie_max_age":
                raw.pop("session_cookie_max_age_seconds", None)
            elif key == "session_store_ttl":
                raw.pop("session_store_ttl_seconds", None)
        elif key == "lock_stale_seconds":
            parse_duration(value)
            raw["lock_stale"] = value
            raw.pop("lock_stale_seconds", None)
        elif key == "git_auto_commit_interval_seconds":
            parse_duration(value)
            raw["git_auto_commit"] = value
            raw.pop("git_auto_commit_interval_seconds", None)
        elif key == "session_cookie_max_age_seconds":
            parse_duration(value)
            raw["session_cookie_max_age"] = value
            raw.pop("session_cookie_max_age_seconds", None)
        elif key == "session_store_ttl_seconds":
            parse_duration(value)
            raw["session_store_ttl"] = value
            raw.pop("session_store_ttl_seconds", None)
        elif key in (
            "wal_checkpoint_interval_seconds",
            "wal_idle_flush_seconds",
            "wal_max_flush_seconds",
            "lock_request_timeout_seconds",
            "lock_sync_wait_seconds",
            "lock_heartbeat_disk_seconds",
        ):
            raw[key] = int(value)
        elif key == "projects_dir":
            raw[key] = str(Path(str(value)).expanduser())
        elif key in ("user_name", "machine_name"):
            cleaned = str(value).strip()
            if not cleaned:
                raise ValueError(f"{key} must not be empty")
            raw[key] = cleaned
        else:
            raw[key] = value

    try:
        save_app_config(raw)
    except DurationError:
        raise
    return load_app_config(create_if_missing=False)


def _write_text_config(text: str) -> Path:
    path = app_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".toml.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    return path
