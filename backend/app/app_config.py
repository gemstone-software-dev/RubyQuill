"""XDG app-wide TOML configuration (read via tomllib, write via tomli-w)."""

from __future__ import annotations

import getpass
import io
import os
import re
import socket
import tomllib
from pathlib import Path
from typing import Any, Union

import platformdirs
import tomli_w

from app.duration import DurationError, format_duration, parse_duration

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
DEFAULT_WAL_CHECKPOINT = "30s"
DEFAULT_WAL_IDLE_FLUSH = "45s"
DEFAULT_WAL_MAX_FLUSH = "3m"
DEFAULT_LOCK_REQUEST_TIMEOUT = "45s"
DEFAULT_LOCK_SYNC_WAIT = "90s"
DEFAULT_LOCK_HEARTBEAT_DISK = "2m"
DEFAULT_USER_NAME_FALLBACK = "local_admin"

DEFAULT_CLOUD_BACKUP_FREQUENCY = "6h"
DEFAULT_CLOUD_BACKUP_FREQUENCY_SECONDS = 6 * 60 * 60
DEFAULT_CLOUD_BACKUP_KEEP = 14
DEFAULT_CLOUD_BACKUP_PREFIX = "rubyquill/"
DEFAULT_CLOUD_BACKUP_REGION = "us-east-1"
DEFAULT_KEEP_PRINT_WORKDIR = False
DEFAULT_LOG_LEVEL = "info"
LOG_LEVELS = ("debug", "info", "warning", "error")
DEFAULT_FONT_CACHE_MAX = "128m"
DEFAULT_FONT_CACHE_MAX_BYTES = 128 * 1024 * 1024

ByteSizeInput = Union[str, int, float]

_BYTE_SIZE_RE = re.compile(
    r"^\s*([0-9]+(?:\.[0-9]+)?)\s*(b|k|kb|kib|m|mb|mib|g|gb|gib)?\s*$",
    re.IGNORECASE,
)
_BYTE_UNITS = {
    "": 1,
    "b": 1,
    "k": 1024,
    "kb": 1024,
    "kib": 1024,
    "m": 1024**2,
    "mb": 1024**2,
    "mib": 1024**2,
    "g": 1024**3,
    "gb": 1024**3,
    "gib": 1024**3,
}


class ByteSizeError(ValueError):
    """Invalid byte-size value."""


def parse_byte_size(value: ByteSizeInput) -> int:
    """Return whole bytes. Accepts int bytes or ``128m`` / ``1g`` / ``512k``.

    ``0`` disables a size-limited cache. Suffixes are binary (``m`` = 1024²).
    """
    if isinstance(value, bool):
        raise ByteSizeError("byte size must not be a boolean")
    if isinstance(value, (int, float)):
        if value < 0:
            raise ByteSizeError("byte size must be >= 0")
        return int(value)
    text = str(value).strip()
    if not text:
        raise ByteSizeError("byte size must not be empty")
    match = _BYTE_SIZE_RE.match(text)
    if not match:
        raise ByteSizeError(
            "byte size must be an integer number of bytes or a size like 128m or 1g"
        )
    amount = float(match.group(1))
    unit = (match.group(2) or "").lower()
    size = int(amount * _BYTE_UNITS[unit])
    if size < 0:
        raise ByteSizeError("byte size must be >= 0")
    return size


def format_byte_size(size: int) -> str:
    """Compact display form for a byte count."""
    if size <= 0:
        return "0"
    for suffix, unit in (("g", 1024**3), ("m", 1024**2), ("k", 1024)):
        if size % unit == 0:
            return f"{size // unit}{suffix}"
    return str(size)

# Human TOML key → (legacy *_seconds key, default display, default seconds)
_DURATION_SPECS: dict[str, tuple[str, str, int]] = {
    "lock_stale": ("lock_stale_seconds", DEFAULT_LOCK_STALE, DEFAULT_LOCK_STALE_SECONDS),
    "session_cookie_max_age": (
        "session_cookie_max_age_seconds",
        DEFAULT_SESSION_COOKIE_MAX_AGE,
        DEFAULT_SESSION_COOKIE_MAX_AGE_SECONDS,
    ),
    "session_store_ttl": (
        "session_store_ttl_seconds",
        DEFAULT_SESSION_STORE_TTL,
        DEFAULT_SESSION_STORE_TTL_SECONDS,
    ),
    "git_auto_commit": (
        "git_auto_commit_interval_seconds",
        DEFAULT_GIT_AUTO_COMMIT,
        DEFAULT_GIT_AUTO_COMMIT_SECONDS,
    ),
    "wal_checkpoint_interval": (
        "wal_checkpoint_interval_seconds",
        DEFAULT_WAL_CHECKPOINT,
        DEFAULT_WAL_CHECKPOINT_SECONDS,
    ),
    "wal_idle_flush": (
        "wal_idle_flush_seconds",
        DEFAULT_WAL_IDLE_FLUSH,
        DEFAULT_WAL_IDLE_FLUSH_SECONDS,
    ),
    "wal_max_flush": (
        "wal_max_flush_seconds",
        DEFAULT_WAL_MAX_FLUSH,
        DEFAULT_WAL_MAX_FLUSH_SECONDS,
    ),
    "lock_request_timeout": (
        "lock_request_timeout_seconds",
        DEFAULT_LOCK_REQUEST_TIMEOUT,
        DEFAULT_LOCK_REQUEST_TIMEOUT_SECONDS,
    ),
    "lock_sync_wait": (
        "lock_sync_wait_seconds",
        DEFAULT_LOCK_SYNC_WAIT,
        DEFAULT_LOCK_SYNC_WAIT_SECONDS,
    ),
    "lock_heartbeat_disk": (
        "lock_heartbeat_disk_seconds",
        DEFAULT_LOCK_HEARTBEAT_DISK,
        DEFAULT_LOCK_HEARTBEAT_DISK_SECONDS,
    ),
}

_LEGACY_TO_HUMAN = {
    legacy: human for human, (legacy, _, _) in _DURATION_SPECS.items()
}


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


def _env_dir(name: str) -> Path | None:
    raw = os.environ.get(name)
    if raw and str(raw).strip():
        return Path(raw).expanduser()
    return None


def app_config_dir() -> Path:
    """Per-user config directory. ``XDG_CONFIG_HOME`` wins on every OS."""
    base = _env_dir("XDG_CONFIG_HOME")
    if base is not None:
        return base / APP_NAME
    return Path(platformdirs.user_config_path(APP_NAME, appauthor=False))


def app_data_dir() -> Path:
    """Per-user data directory. ``XDG_DATA_HOME`` wins on every OS."""
    base = _env_dir("XDG_DATA_HOME")
    if base is not None:
        return base / APP_NAME
    return Path(platformdirs.user_data_path(APP_NAME, appauthor=False))


def app_cache_dir() -> Path:
    """Per-user cache directory. ``XDG_CACHE_HOME`` wins on every OS."""
    base = _env_dir("XDG_CACHE_HOME")
    if base is not None:
        return base / APP_NAME
    return Path(platformdirs.user_cache_path(APP_NAME, appauthor=False))


def app_log_dir() -> Path:
    """Per-user log directory."""
    base = _env_dir("XDG_STATE_HOME")
    if base is not None:
        return base / APP_NAME / "log"
    return Path(platformdirs.user_log_path(APP_NAME, appauthor=False))


def xdg_config_home() -> Path:
    """Parent of the app config directory (XDG override, else platform parent)."""
    return app_config_dir().parent


def xdg_data_home() -> Path:
    """Parent of the app data directory (XDG override, else platform parent)."""
    return app_data_dir().parent


def xdg_cache_home() -> Path:
    """Parent of the app cache directory (XDG override, else platform parent)."""
    return app_cache_dir().parent


def font_cache_dir() -> Path:
    return app_cache_dir() / "fonts"


def default_projects_dir() -> Path:
    """Machine-local project root: pointers, WAL, and local git."""
    return app_data_dir()


def default_manuscripts_dir() -> Path:
    """Default folder for new manuscript trees.

    When ``XDG_DATA_HOME`` is set (container, tests), manuscripts stay under
    that data root. Otherwise they default to the user's Documents folder.
    """
    if _env_dir("XDG_DATA_HOME") is not None:
        return app_data_dir() / "manuscripts"
    return Path(platformdirs.user_documents_path()) / APP_NAME


def app_config_path() -> Path:
    return app_config_dir() / "config.toml"


def default_cloud_backup_credentials_file() -> str:
    return str(app_config_dir() / "cloud_backup.credentials.toml")


def default_cloud_backup_config() -> dict[str, Any]:
    return {
        "enabled": False,
        "endpoint": "",
        "region": DEFAULT_CLOUD_BACKUP_REGION,
        "bucket": "",
        "prefix": DEFAULT_CLOUD_BACKUP_PREFIX,
        "frequency": DEFAULT_CLOUD_BACKUP_FREQUENCY,
        "frequency_seconds": DEFAULT_CLOUD_BACKUP_FREQUENCY_SECONDS,
        "keep": DEFAULT_CLOUD_BACKUP_KEEP,
        "credentials_file": default_cloud_backup_credentials_file(),
        "path_style": True,
    }


def resolve_cloud_backup_config(raw: Any) -> dict[str, Any]:
    """Normalize a [cloud_backup] table (or missing) into resolved keys."""
    base = default_cloud_backup_config()
    if not isinstance(raw, dict):
        return base

    enabled = bool(raw.get("enabled", False))
    endpoint = str(raw.get("endpoint") or "").strip()
    region = str(raw.get("region") or DEFAULT_CLOUD_BACKUP_REGION).strip() or (
        DEFAULT_CLOUD_BACKUP_REGION
    )
    bucket = str(raw.get("bucket") or "").strip()
    # Collapse leading/duplicate slashes; ensure trailing `/` when non-empty
    prefix_raw = str(raw.get("prefix") or DEFAULT_CLOUD_BACKUP_PREFIX).strip().replace(
        "\\", "/"
    )
    prefix_parts = [p for p in prefix_raw.split("/") if p]
    prefix = "/".join(prefix_parts) + "/" if prefix_parts else ""

    freq_display, freq_seconds = _pick_duration(
        raw,
        "frequency",
        "frequency_seconds",
        DEFAULT_CLOUD_BACKUP_FREQUENCY,
        DEFAULT_CLOUD_BACKUP_FREQUENCY_SECONDS,
    )

    keep_raw = raw.get("keep", DEFAULT_CLOUD_BACKUP_KEEP)
    try:
        keep = int(keep_raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("cloud_backup.keep must be an integer") from exc
    if keep < 1:
        raise ValueError("cloud_backup.keep must be >= 1")

    creds = raw.get("credentials_file")
    if creds is None or str(creds).strip() == "":
        credentials_file = default_cloud_backup_credentials_file()
    else:
        credentials_file = str(Path(str(creds)).expanduser())

    path_style = raw.get("path_style")
    if path_style is None:
        path_style = True
    else:
        path_style = bool(path_style)

    return {
        "enabled": enabled,
        "endpoint": endpoint,
        "region": region,
        "bucket": bucket,
        "prefix": prefix,
        "frequency": freq_display,
        "frequency_seconds": freq_seconds,
        "keep": keep,
        "credentials_file": credentials_file,
        "path_style": path_style,
    }


def cloud_backup_toml_payload(resolved: dict[str, Any]) -> dict[str, Any]:
    """Human-facing keys for writing the [cloud_backup] table."""
    return {
        "enabled": bool(resolved.get("enabled", False)),
        "endpoint": str(resolved.get("endpoint") or ""),
        "region": str(resolved.get("region") or DEFAULT_CLOUD_BACKUP_REGION),
        "bucket": str(resolved.get("bucket") or ""),
        "prefix": str(resolved.get("prefix") or DEFAULT_CLOUD_BACKUP_PREFIX),
        "frequency": str(
            resolved.get("frequency") or DEFAULT_CLOUD_BACKUP_FREQUENCY
        ),
        "keep": int(resolved.get("keep") or DEFAULT_CLOUD_BACKUP_KEEP),
        "credentials_file": str(
            resolved.get("credentials_file")
            or default_cloud_backup_credentials_file()
        ),
        "path_style": bool(resolved.get("path_style", True)),
    }


def _as_bool(value: Any, *, key: str, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off", ""}:
        return False
    raise ValueError(f"{key} must be a boolean")


def _as_log_level(value: Any) -> str:
    if value is None:
        return DEFAULT_LOG_LEVEL
    level = str(value).strip().lower()
    if level not in LOG_LEVELS:
        raise ValueError(f"log_level must be one of: {', '.join(LOG_LEVELS)}")
    return level


def _display_for_seconds(seconds: int, preferred_default: str) -> str:
    """Prefer the known default string when seconds match; else compact format."""
    try:
        if parse_duration(preferred_default) == seconds:
            return preferred_default
    except DurationError:
        pass
    return format_duration(seconds)


def _pick_duration(
    raw: dict[str, Any],
    key: str,
    legacy_seconds_key: str,
    default_display: str,
    default_seconds: int,
) -> tuple[str, int]:
    """Return (display_value, seconds). Prefer human key, then legacy *_seconds."""
    if key in raw and raw[key] is not None:
        display = raw[key]
        seconds = parse_duration(display)
        if isinstance(display, str) and display.strip():
            return display.strip(), seconds
        return _display_for_seconds(seconds, default_display), seconds
    if legacy_seconds_key in raw and raw[legacy_seconds_key] is not None:
        seconds = parse_duration(raw[legacy_seconds_key])
        return _display_for_seconds(seconds, default_display), seconds
    return default_display, default_seconds


def resolve_app_config(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize raw TOML into display keys + resolved seconds."""
    projects = str(
        Path(str(raw.get("projects_dir") or default_projects_dir())).expanduser()
    )
    manuscripts = str(
        Path(
            str(raw.get("manuscripts_dir") or default_manuscripts_dir())
        ).expanduser()
    )

    user_name = str(raw.get("user_name") or default_user_name()).strip() or default_user_name()
    machine_name = (
        str(raw.get("machine_name") or default_machine_name()).strip()
        or default_machine_name()
    )

    out: dict[str, Any] = {
        "projects_dir": projects,
        "manuscripts_dir": manuscripts,
        "user_name": user_name,
        "machine_name": machine_name,
    }
    layout_raw = raw.get("layout_version", 1)
    try:
        out["layout_version"] = int(layout_raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("layout_version must be an integer") from exc

    for human, (legacy, default_display, default_seconds) in _DURATION_SPECS.items():
        display, seconds = _pick_duration(
            raw, human, legacy, default_display, default_seconds
        )
        out[human] = display
        out[legacy] = seconds

    out["cloud_backup"] = resolve_cloud_backup_config(raw.get("cloud_backup"))
    out["keep_print_workdir"] = _as_bool(
        raw.get("keep_print_workdir"),
        key="keep_print_workdir",
        default=DEFAULT_KEEP_PRINT_WORKDIR,
    )
    out["log_level"] = _as_log_level(raw.get("log_level"))
    cache_raw = raw.get("font_cache_max", DEFAULT_FONT_CACHE_MAX)
    if cache_raw is None:
        cache_raw = DEFAULT_FONT_CACHE_MAX
    cache_bytes = parse_byte_size(cache_raw)
    if isinstance(cache_raw, str) and cache_raw.strip():
        out["font_cache_max"] = cache_raw.strip()
    else:
        out["font_cache_max"] = format_byte_size(cache_bytes)
    out["font_cache_max_bytes"] = cache_bytes
    return out


def default_app_config() -> dict[str, Any]:
    """Resolved defaults (used when keys are omitted)."""
    return resolve_app_config(
        {
            "projects_dir": str(default_projects_dir()),
            "manuscripts_dir": str(default_manuscripts_dir()),
            "layout_version": 2,
        }
    )


def default_config_toml_text(
    projects_dir: str | None = None,
    manuscripts_dir: str | None = None,
) -> str:
    """First-run config file: directory keys live; duration defaults commented out."""
    root = str(Path(projects_dir or default_projects_dir()).expanduser())
    manuscripts = str(
        Path(manuscripts_dir or default_manuscripts_dir()).expanduser()
    )
    buf = io.BytesIO()
    tomli_w.dump(
        {
            "projects_dir": root,
            "manuscripts_dir": manuscripts,
            "layout_version": 2,
        },
        buf,
    )
    live = buf.getvalue().decode("utf-8").rstrip() + "\n"
    return (
        live
        + f'# user_name = "{default_user_name()}"\n'
        f'# machine_name = "{default_machine_name()}"\n'
        "\n"
        "# Durations: seconds, or 30m / 12h / 7d / 2w / 1y (max 1y = 365d)\n"
        f'# lock_stale = "{DEFAULT_LOCK_STALE}"\n'
        f'# session_cookie_max_age = "{DEFAULT_SESSION_COOKIE_MAX_AGE}"\n'
        f'# session_store_ttl = "{DEFAULT_SESSION_STORE_TTL}"\n'
        f'# git_auto_commit = "{DEFAULT_GIT_AUTO_COMMIT}"\n'
        "\n"
        f'# wal_checkpoint_interval = "{DEFAULT_WAL_CHECKPOINT}"\n'
        f'# wal_idle_flush = "{DEFAULT_WAL_IDLE_FLUSH}"\n'
        f'# wal_max_flush = "{DEFAULT_WAL_MAX_FLUSH}"\n'
        f'# lock_request_timeout = "{DEFAULT_LOCK_REQUEST_TIMEOUT}"\n'
        f'# lock_sync_wait = "{DEFAULT_LOCK_SYNC_WAIT}"\n'
        f'# lock_heartbeat_disk = "{DEFAULT_LOCK_HEARTBEAT_DISK}"\n'
        "\n"
        "# Offsite S3-compatible backups (secrets live in credentials_file)\n"
        "# [cloud_backup]\n"
        "# enabled = false\n"
        '# endpoint = ""\n'
        f'# region = "{DEFAULT_CLOUD_BACKUP_REGION}"\n'
        '# bucket = ""\n'
        f'# prefix = "{DEFAULT_CLOUD_BACKUP_PREFIX}"\n'
        f'# frequency = "{DEFAULT_CLOUD_BACKUP_FREQUENCY}"\n'
        f"# keep = {DEFAULT_CLOUD_BACKUP_KEEP}\n"
        f'# credentials_file = "{default_cloud_backup_credentials_file()}"\n'
        "# path_style = true\n"
        "\n"
        "# Keep Typst print workdirs after PDF compile (debugging)\n"
        f"# keep_print_workdir = {str(DEFAULT_KEEP_PRINT_WORKDIR).lower()}\n"
        "\n"
        "# Server log detail: debug (adds HTTP requests), info, warning, error\n"
        f'# log_level = "{DEFAULT_LOG_LEVEL}"\n'
        "\n"
        "# App-wide derived-font cache (0 disables). Suffixes: 128m / 1g\n"
        f'# font_cache_max = "{DEFAULT_FONT_CACHE_MAX}"\n'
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


def _normalize_updates(updates: dict[str, Any]) -> dict[str, Any]:
    """Map API/UI updates onto human TOML keys; drop legacy companions."""
    raw: dict[str, Any] = {}
    for key, value in updates.items():
        if value is None:
            continue
        if key in _DURATION_SPECS:
            seconds = parse_duration(value)
            if isinstance(value, str) and value.strip():
                raw[key] = value.strip()
            else:
                raw[key] = format_duration(seconds)
            raw.pop(_DURATION_SPECS[key][0], None)
        elif key in _LEGACY_TO_HUMAN:
            human = _LEGACY_TO_HUMAN[key]
            seconds = parse_duration(value)
            default_display = _DURATION_SPECS[human][1]
            if isinstance(value, str) and value.strip() and any(
                ch.isalpha() for ch in value
            ):
                raw[human] = value.strip()
            else:
                raw[human] = _display_for_seconds(seconds, default_display)
            raw.pop(key, None)
        elif key in ("projects_dir", "manuscripts_dir"):
            raw[key] = str(Path(str(value)).expanduser())
        elif key == "layout_version":
            raw[key] = int(value)
        elif key in ("user_name", "machine_name"):
            cleaned = str(value).strip()
            if not cleaned:
                raise ValueError(f"{key} must not be empty")
            raw[key] = cleaned
        elif key == "cloud_backup":
            if not isinstance(value, dict):
                raise ValueError("cloud_backup must be a table/object")
            raw[key] = value
        elif key in ("font_cache_max", "font_cache_max_bytes"):
            size = parse_byte_size(value)
            if key == "font_cache_max" and isinstance(value, str) and value.strip():
                raw["font_cache_max"] = value.strip()
            else:
                raw["font_cache_max"] = format_byte_size(size)
            raw.pop("font_cache_max_bytes", None)
        else:
            raw[key] = value
    return raw


def save_app_config(config: dict[str, Any]) -> Path:
    """Write config TOML using human duration keys (suffixed strings)."""
    path = app_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    resolved = resolve_app_config(config)
    payload: dict[str, Any] = {
        "projects_dir": resolved["projects_dir"],
        "manuscripts_dir": resolved["manuscripts_dir"],
        "user_name": resolved["user_name"],
        "machine_name": resolved["machine_name"],
    }
    if int(resolved.get("layout_version") or 1) >= 2:
        payload["layout_version"] = int(resolved["layout_version"])
    for human in _DURATION_SPECS:
        payload[human] = resolved[human]
    payload["cloud_backup"] = cloud_backup_toml_payload(resolved["cloud_backup"])
    if resolved.get("keep_print_workdir"):
        payload["keep_print_workdir"] = True
    if resolved["log_level"] != DEFAULT_LOG_LEVEL:
        payload["log_level"] = resolved["log_level"]
    if resolved.get("font_cache_max") != DEFAULT_FONT_CACHE_MAX:
        payload["font_cache_max"] = resolved["font_cache_max"]

    # Validate before write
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

    # Drop legacy second keys whenever we touch the human form.
    normalized = _normalize_updates(updates)
    for key, value in normalized.items():
        if key == "cloud_backup" and isinstance(value, dict):
            existing = raw.get("cloud_backup")
            merged = dict(existing) if isinstance(existing, dict) else {}
            merged.update(value)
            raw["cloud_backup"] = merged
            continue
        raw[key] = value
        if key in _DURATION_SPECS:
            raw.pop(_DURATION_SPECS[key][0], None)

    try:
        save_app_config(raw)
    except (DurationError, ByteSizeError):
        raise
    return load_app_config(create_if_missing=False)


def _write_text_config(text: str) -> Path:
    path = app_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".toml.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    return path
