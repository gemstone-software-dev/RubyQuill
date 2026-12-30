"""Detect cloud-sync roots so Shared can turn on for folders inside them."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from app.config import Settings, get_settings
from app.fs.paths import project_config_path, resolve_project


def _existing(path: Path) -> Path | None:
    try:
        resolved = path.expanduser().resolve()
    except OSError:
        return None
    return resolved if resolved.exists() else None


def _dropbox_roots_from_info(info_path: Path) -> list[Path]:
    if not info_path.is_file():
        return []
    try:
        data = json.loads(info_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    roots: list[Path] = []
    if not isinstance(data, dict):
        return roots
    for value in data.values():
        if isinstance(value, dict):
            raw = value.get("path")
            if isinstance(raw, str) and raw.strip():
                found = _existing(Path(raw))
                if found is not None:
                    roots.append(found)
    return roots


def detected_sync_roots() -> list[Path]:
    """Return known sync-client roots that exist on this machine."""
    roots: list[Path] = []
    home = Path.home()

    if sys.platform == "win32":
        for key in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
            raw = os.environ.get(key)
            if raw:
                found = _existing(Path(raw))
                if found is not None:
                    roots.append(found)
        # OneDrive for Business folders are often named "OneDrive - Org".
        try:
            for child in home.iterdir():
                if child.is_dir() and child.name.lower().startswith("onedrive"):
                    found = _existing(child)
                    if found is not None:
                        roots.append(found)
        except OSError:
            pass
        local = os.environ.get("LOCALAPPDATA")
        if local:
            roots.extend(_dropbox_roots_from_info(Path(local) / "Dropbox" / "info.json"))
    elif sys.platform == "darwin":
        icloud = home / "Library" / "Mobile Documents" / "com~apple~CloudDocs"
        found = _existing(icloud)
        if found is not None:
            roots.append(found)
        cloud_storage = home / "Library" / "CloudStorage"
        if cloud_storage.is_dir():
            try:
                for child in cloud_storage.iterdir():
                    if child.is_dir():
                        found = _existing(child)
                        if found is not None:
                            roots.append(found)
            except OSError:
                pass
        roots.extend(_dropbox_roots_from_info(home / ".dropbox" / "info.json"))
    else:
        for name in ("Dropbox", "Nextcloud", "ownCloud", "Google Drive", "pCloudDrive"):
            found = _existing(home / name)
            if found is not None:
                roots.append(found)
        roots.extend(_dropbox_roots_from_info(home / ".dropbox" / "info.json"))

    # Preserve order, drop duplicates.
    unique: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        key = str(root).lower()
        if key not in seen:
            seen.add(key)
            unique.append(root)
    return unique


def path_in_sync_root(path: Path, roots: list[Path] | None = None) -> bool:
    try:
        resolved = path.expanduser().resolve()
    except OSError:
        return False
    for root in roots if roots is not None else detected_sync_roots():
        try:
            if resolved == root or resolved.is_relative_to(root):
                return True
        except (OSError, ValueError):
            continue
    return False


def maybe_enable_shared(slug: str, settings: Settings | None = None) -> bool:
    """Turn Shared on when the manuscript is inside a sync root.

    A writer who set Shared by hand is left alone. Returns the resulting flag.
    """
    settings = settings or get_settings()
    cfg_path = project_config_path(slug, settings)
    if not cfg_path.is_file():
        return False
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    if bool(data.get("shared_manual")):
        return bool(data.get("shared"))
    content = resolve_project(slug, settings)
    if path_in_sync_root(content) and not bool(data.get("shared")):
        data["shared"] = True
        cfg_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return True
    return bool(data.get("shared"))
