"""Orchestrate S3-compatible offsite backups of RubyQuill project zips."""

from __future__ import annotations

import json
import logging
import os
import tomllib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote

import tomli_w

from app.app_config import (
    APP_NAME,
    default_cloud_backup_credentials_file,
    xdg_data_home,
)
from app.config import CloudBackupSettings, Settings, get_settings
from app.fs.backup_restore import backup_project
from app.fs.paths import resolve_project
from app.fs.s3_compat import S3CompatClient, S3CompatError

logger = logging.getLogger(__name__)

CloudBackupStatus = Literal["uploaded", "skipped", "disabled", "error"]


@dataclass
class CloudBackupResult:
    status: CloudBackupStatus
    detail: str = ""
    key: str | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"status": self.status}
        if self.detail:
            out["detail"] = self.detail
        if self.key:
            out["key"] = self.key
        return out


@dataclass(frozen=True)
class CloudCredentials:
    access_key_id: str
    secret_access_key: str


def cloud_backup_state_path() -> Path:
    return xdg_data_home() / APP_NAME / "cloud_backup_state.json"


def managed_credentials_path(settings: Settings | None = None) -> Path:
    """Resolved credentials file path (config override or XDG default)."""
    settings = settings or get_settings()
    raw = (settings.cloud_backup.credentials_file or "").strip()
    if raw:
        return Path(raw).expanduser()
    return Path(default_cloud_backup_credentials_file())


def load_credentials(path: str | Path) -> CloudCredentials:
    cred_path = Path(str(path)).expanduser()
    if not cred_path.is_file():
        raise FileNotFoundError(f"Credentials file not found: {cred_path}")
    with open(cred_path, "rb") as fh:
        data = tomllib.load(fh)
    access = str(data.get("access_key_id") or "").strip()
    secret = str(data.get("secret_access_key") or "").strip()
    if not access or not secret:
        raise ValueError(
            "credentials file must set access_key_id and secret_access_key"
        )
    return CloudCredentials(access_key_id=access, secret_access_key=secret)


def credentials_configured(settings: Settings | None = None) -> bool:
    """True when the managed credentials file has both keys."""
    path = managed_credentials_path(settings)
    if not path.is_file():
        return False
    try:
        load_credentials(path)
        return True
    except (OSError, ValueError, tomllib.TOMLDecodeError):
        return False


def save_credentials(
    access_key_id: str,
    secret_access_key: str,
    *,
    settings: Settings | None = None,
) -> Path:
    """Write managed credentials TOML with mode 0600. Returns path written."""
    access = access_key_id.strip()
    secret = secret_access_key.strip()
    if not access or not secret:
        raise ValueError("access_key_id and secret_access_key are required")
    path = managed_credentials_path(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "access_key_id": access,
        "secret_access_key": secret,
    }
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "wb") as fh:
        tomli_w.dump(payload, fh)
    os.chmod(tmp, 0o600)
    tmp.replace(path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def clear_credentials(*, settings: Settings | None = None) -> bool:
    """Remove managed credentials file. Returns True if a file was removed."""
    path = managed_credentials_path(settings)
    if not path.is_file():
        return False
    path.unlink()
    return True


def _load_state() -> dict[str, Any]:
    path = cloud_backup_state_path()
    if not path.is_file():
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_state(state: dict[str, Any]) -> None:
    path = cloud_backup_state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


def project_content_mtime(project_slug: str, settings: Settings) -> float:
    """Max mtime of regular files under the project content root."""
    root = resolve_project(project_slug, settings)
    newest = 0.0
    if not root.is_dir():
        return newest
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        try:
            newest = max(newest, path.stat().st_mtime)
        except OSError:
            continue
    return newest


def normalize_object_prefix(prefix: str) -> str:
    """Normalize a key prefix: no leading slash, collapsed ``//``, trailing ``/``.

    Empty / whitespace-only prefixes stay empty (no leading ``/`` on object keys).
    """
    raw = (prefix or "").strip().replace("\\", "/")
    parts = [p for p in raw.split("/") if p]
    if not parts:
        return ""
    return "/".join(parts) + "/"


def s3_project_segment(slug: str) -> str:
    """Decode the API/filesystem slug for an S3 key path segment.

    Filesystem slugs are percent-encoded (``My%20Novel``). Passing that form
    into MinIO causes a second encode on the wire (``%2520``), which breaks
    consoles like RustFS. Decode once here; the SDK encodes for HTTP.
    """
    name = unquote(slug).strip()
    # Decoded titles must not introduce extra key components
    name = name.replace("/", "_").replace("\\", "_")
    if not name or name in {".", ".."}:
        raise ValueError(f"Invalid S3 project segment from slug {slug!r}")
    return name


def _object_key(prefix: str, slug: str, when: datetime | None = None) -> str:
    when = when or datetime.now(timezone.utc)
    # Include microseconds so rapid force-uploads in the same second stay unique
    stamp = when.strftime("%Y%m%d-%H%M%S") + f"{when.microsecond:06d}Z"
    segment = s3_project_segment(slug)
    base = normalize_object_prefix(prefix)
    return f"{base}{segment}/{segment}-{stamp}.zip"


def _make_client(
    cfg: CloudBackupSettings, creds: CloudCredentials
) -> S3CompatClient:
    return S3CompatClient(
        access_key_id=creds.access_key_id,
        secret_access_key=creds.secret_access_key,
        region=cfg.region,
        endpoint=cfg.endpoint,
        path_style=cfg.path_style,
    )


def _prune_old(
    client: S3CompatClient,
    *,
    bucket: str,
    prefix: str,
    keep: int,
) -> int:
    """Delete oldest objects under prefix beyond keep. Returns delete count."""
    objects = client.list_all_objects(bucket, prefix=prefix)
    # Prefer key sort (includes timestamp); fall back to last_modified
    objects.sort(key=lambda o: (o.last_modified, o.key))
    if len(objects) <= keep:
        return 0
    doomed = objects[: len(objects) - keep]
    deleted = 0
    for obj in doomed:
        try:
            client.delete_object(bucket, obj.key)
            deleted += 1
        except S3CompatError as exc:
            logger.warning("cloud backup prune failed for %s: %s", obj.key, exc)
    return deleted


def test_connection(settings: Settings | None = None) -> dict[str, Any]:
    """HeadBucket against configured cloud backup settings."""
    settings = settings or get_settings()
    cfg = settings.cloud_backup
    if not cfg.bucket.strip():
        return {"ok": False, "detail": "cloud_backup.bucket is not set"}
    try:
        creds = load_credentials(
            cfg.credentials_file or default_cloud_backup_credentials_file()
        )
    except (OSError, ValueError) as exc:
        return {"ok": False, "detail": str(exc)}

    try:
        with _make_client(cfg, creds) as client:
            client.head_bucket(cfg.bucket.strip())
    except S3CompatError as exc:
        return {"ok": False, "detail": str(exc)}
    except Exception as exc:  # noqa: BLE001 — soft surface to API
        logger.exception("cloud backup test failed")
        return {"ok": False, "detail": str(exc)}
    return {"ok": True, "detail": f"Reached bucket {cfg.bucket.strip()}"}


def run_cloud_backup(
    project_slug: str,
    *,
    force: bool = False,
    settings: Settings | None = None,
    client: S3CompatClient | None = None,
) -> CloudBackupResult:
    """Zip and upload a project backup; prune retention. Soft-fails as status=error."""
    settings = settings or get_settings()
    cfg = settings.cloud_backup

    if not cfg.enabled:
        return CloudBackupResult(status="disabled", detail="cloud_backup.enabled is false")

    if not cfg.bucket.strip():
        return CloudBackupResult(
            status="error", detail="cloud_backup.bucket is not set"
        )

    try:
        resolve_project(project_slug, settings)
    except FileNotFoundError as exc:
        return CloudBackupResult(status="error", detail=str(exc))

    content_mtime = project_content_mtime(project_slug, settings)
    state = _load_state()
    slug_state = state.get(project_slug) if isinstance(state.get(project_slug), dict) else {}
    last_mtime = float(slug_state.get("content_mtime") or 0.0) if slug_state else 0.0
    if not force and content_mtime > 0 and content_mtime <= last_mtime:
        return CloudBackupResult(
            status="skipped",
            detail="No changes since last successful cloud backup",
            key=str(slug_state.get("key") or "") or None,
        )

    try:
        creds = load_credentials(
            cfg.credentials_file or default_cloud_backup_credentials_file()
        )
    except (OSError, ValueError) as exc:
        return CloudBackupResult(status="error", detail=str(exc))

    key = _object_key(cfg.prefix, project_slug)
    owns_client = client is None
    zip_path: Path | None = None
    try:
        zip_path = backup_project(project_slug, settings)
        body = zip_path.read_bytes()
        if client is None:
            client = _make_client(cfg, creds)
        client.put_object(
            cfg.bucket.strip(),
            key,
            body,
            content_type="application/zip",
        )
        project_prefix = (
            f"{normalize_object_prefix(cfg.prefix)}"
            f"{s3_project_segment(project_slug)}/"
        )
        _prune_old(
            client,
            bucket=cfg.bucket.strip(),
            prefix=project_prefix,
            keep=max(1, int(cfg.keep)),
        )
        state[project_slug] = {
            "content_mtime": content_mtime,
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "key": key,
        }
        _save_state(state)
        return CloudBackupResult(status="uploaded", key=key)
    except S3CompatError as exc:
        logger.warning("cloud backup upload failed for %s: %s", project_slug, exc)
        return CloudBackupResult(status="error", detail=str(exc))
    except Exception as exc:  # noqa: BLE001
        logger.exception("cloud backup failed for %s", project_slug)
        return CloudBackupResult(status="error", detail=str(exc))
    finally:
        if zip_path is not None:
            try:
                zip_path.unlink(missing_ok=True)
            except OSError:
                pass
        if owns_client and client is not None:
            client.close()
