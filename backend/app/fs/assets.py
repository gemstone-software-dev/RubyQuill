"""Project image asset helpers under assets/images/."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import Settings, get_settings
from app.fs.atomic import atomic_write_text, replace_file
from app.fs.ops_wal import run_ops_tx
from app.fs.paths import resolve_project
from app.uuid7 import uuid7_str

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif"}
_IMAGE_EXT = IMAGE_EXT  # back-compat alias
_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _image_trash_sidecar(root: Path, token: str) -> Path:
    return root / "_trash" / f"{token}.image.json"


def _image_trash_bin_dir(root: Path) -> Path:
    path = root / "_trash" / "assets" / "images"
    path.mkdir(parents=True, exist_ok=True)
    return path


def images_dir(slug: str, settings: Settings | None = None) -> Path:
    root = resolve_project(slug, settings)
    path = root / "assets" / "images"
    path.mkdir(parents=True, exist_ok=True)
    return path


def fonts_dir(slug: str, settings: Settings | None = None) -> Path:
    root = resolve_project(slug, settings)
    path = root / "assets" / "fonts"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _image_item(slug: str, path: Path) -> dict[str, Any]:
    st = path.stat()
    return {
        "name": path.name,
        "path": f"assets/images/{path.name}",
        "size": st.st_size,
        "mtime": st.st_mtime,
        "url": f"/api/projects/{slug}/assets/images/{path.name}",
    }


def image_suffixes_compatible(incoming: str, stored: str) -> bool:
    """True when replace may keep the stored filename (``.jpg`` ≡ ``.jpeg``)."""
    a = Path(incoming).suffix.lower()
    b = Path(stored).suffix.lower()
    if a == b:
        return True
    return {a, b} <= {".jpg", ".jpeg"}


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    """Write bytes via a sibling temp + ``os.replace``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=str(path.parent),
    )
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        replace_file(tmp, path)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    try:
        dir_fd = os.open(str(path.parent), os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except OSError:
        pass


def list_images(slug: str, settings: Settings | None = None) -> list[dict[str, Any]]:
    settings = settings or get_settings()
    directory = images_dir(slug, settings)
    items: list[dict[str, Any]] = []
    for child in sorted(directory.iterdir()):
        if child.is_file() and child.suffix.lower() in _IMAGE_EXT:
            items.append(_image_item(slug, child))
    return items


def sanitize_filename(name: str) -> str:
    base = Path(name).name
    cleaned = _SAFE_NAME.sub("_", base).strip("._")
    if not cleaned:
        raise ValueError("Invalid filename")
    return cleaned


def save_image(
    slug: str,
    filename: str,
    data: bytes,
    settings: Settings | None = None,
) -> dict[str, Any]:
    if not data:
        raise ValueError("Empty file")
    safe = sanitize_filename(filename)
    suffix = Path(safe).suffix.lower()
    if suffix not in _IMAGE_EXT:
        raise ValueError(f"Unsupported image type: {suffix}")
    directory = images_dir(slug, settings)
    dest = directory / safe
    # Avoid overwrite collisions
    if dest.exists():
        stem = dest.stem
        n = 1
        while dest.exists():
            dest = directory / f"{stem}_{n}{dest.suffix}"
            n += 1
        safe = dest.name
    dest.write_bytes(data)
    return _image_item(slug, dest)


def replace_image(
    slug: str,
    name: str,
    data: bytes,
    *,
    incoming_filename: str | None = None,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    """Overwrite an existing library image, keeping its stored name."""
    if not data:
        raise ValueError("Empty file")
    settings = settings or get_settings()
    safe = sanitize_filename(name)
    suffix = Path(safe).suffix.lower()
    if suffix not in _IMAGE_EXT:
        raise ValueError(f"Unsupported image type: {suffix}")
    if incoming_filename:
        incoming = sanitize_filename(incoming_filename)
        in_suffix = Path(incoming).suffix.lower()
        if in_suffix not in _IMAGE_EXT:
            raise ValueError(f"Unsupported image type: {in_suffix}")
        if not image_suffixes_compatible(incoming, safe):
            raise ValueError(
                f"Replacement type {in_suffix} does not match stored {suffix}"
            )

    def _work() -> dict[str, Any]:
        dest = images_dir(slug, settings) / safe
        if not dest.is_file():
            raise FileNotFoundError(f"Image not found: {safe}")
        if dest.resolve().parent != images_dir(slug, settings).resolve():
            raise ValueError("Invalid image path")
        _atomic_write_bytes(dest, data)
        return _image_item(slug, dest)

    if not _ops:
        return _work()
    return run_ops_tx(
        slug,
        "replace_image",
        {"name": safe},
        _work,
        settings=settings,
    )


def resolve_image_file(
    slug: str, name: str, settings: Settings | None = None
) -> Path:
    safe = sanitize_filename(name)
    path = images_dir(slug, settings) / safe
    if not path.is_file():
        raise FileNotFoundError(f"Image not found: {safe}")
    # Path traversal guard
    if path.resolve().parent != images_dir(slug, settings).resolve():
        raise ValueError("Invalid image path")
    return path


def soft_delete_image(
    slug: str,
    name: str,
    *,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    """Move an image into project trash (binary + sidecar)."""
    settings = settings or get_settings()
    safe = sanitize_filename(name)

    def _work() -> dict[str, Any]:
        return _soft_delete_image_body(slug, safe, settings=settings)

    if not _ops:
        return _work()
    return run_ops_tx(
        slug,
        "soft_delete_image",
        {"name": safe},
        _work,
        settings=settings,
    )


def _soft_delete_image_body(
    slug: str,
    safe_name: str,
    *,
    settings: Settings,
) -> dict[str, Any]:
    from app.fs import trash as trash_fs

    root = resolve_project(slug, settings)
    src = images_dir(slug, settings) / safe_name
    if not src.is_file():
        # Idempotent: already trashed with this original name
        trash = root / "_trash"
        if trash.is_dir():
            for path in trash.glob("*.image.json"):
                try:
                    with open(path, encoding="utf-8") as fh:
                        payload = json.load(fh)
                except (OSError, json.JSONDecodeError):
                    continue
                if payload.get("name") == safe_name:
                    token = path.name[: -len(".image.json")]
                    return {
                        "id": token,
                        "trash_type": "image",
                        "title": safe_name,
                        "original_parent_title": "Images",
                        "deleted_at": payload.get("deleted_at"),
                        "trashed": True,
                        "name": safe_name,
                    }
        raise FileNotFoundError(f"Image not found: {safe_name}")

    token = uuid7_str()
    stored_as = f"{token}__{safe_name}"
    dest = _image_trash_bin_dir(root) / stored_as
    os.replace(src, dest)
    deleted_at = _now_iso()
    payload = {
        "trash_type": "image",
        "id": token,
        "name": safe_name,
        "original_relpath": f"assets/images/{safe_name}",
        "original_parent_title": "Images",
        "deleted_at": deleted_at,
        "stored_as": stored_as,
    }
    atomic_write_text(
        _image_trash_sidecar(root, token),
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
    )
    trash_fs._append_trash_order(root, token)  # noqa: SLF001
    return {
        "id": token,
        "trash_type": "image",
        "title": safe_name,
        "original_parent_title": "Images",
        "deleted_at": deleted_at,
        "trashed": True,
        "name": safe_name,
    }


def restore_image(
    slug: str,
    item_id: str,
    *,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    """Restore a trashed image back into assets/images/."""
    settings = settings or get_settings()

    def _work() -> dict[str, Any]:
        return _restore_image_body(slug, item_id, settings=settings)

    if not _ops:
        return _work()
    return run_ops_tx(
        slug,
        "restore_image",
        {"item_id": item_id},
        _work,
        settings=settings,
    )


def _restore_image_body(
    slug: str,
    item_id: str,
    *,
    settings: Settings,
) -> dict[str, Any]:
    from app.fs import trash as trash_fs

    root = resolve_project(slug, settings)
    sidecar = _image_trash_sidecar(root, item_id)
    if not sidecar.is_file():
        raise FileNotFoundError(f"Trashed image not found: {item_id}")
    with open(sidecar, encoding="utf-8") as fh:
        payload = json.load(fh)
    name = sanitize_filename(str(payload.get("name") or "image.png"))
    stored_as = str(payload.get("stored_as") or f"{item_id}__{name}")
    src = root / "_trash" / "assets" / "images" / stored_as
    if not src.is_file():
        raise FileNotFoundError(f"Trashed image binary missing: {stored_as}")

    directory = images_dir(slug, settings)
    dest = directory / name
    if dest.exists():
        stem = dest.stem
        n = 1
        while dest.exists():
            dest = directory / f"{stem}_{n}{dest.suffix}"
            n += 1
        name = dest.name

    os.replace(src, dest)
    sidecar.unlink(missing_ok=True)
    trash_fs._remove_trash_order(root, item_id)  # noqa: SLF001
    # Drop empty trash image dirs when possible
    bin_dir = root / "_trash" / "assets" / "images"
    try:
        if bin_dir.is_dir() and not any(bin_dir.iterdir()):
            bin_dir.rmdir()
            assets_dir = bin_dir.parent
            if assets_dir.is_dir() and not any(assets_dir.iterdir()):
                assets_dir.rmdir()
    except OSError:
        pass

    item = _image_item(slug, dest)
    item.update(
        {
            "id": item_id,
            "trash_type": "image",
        }
    )
    return item


def purge_trashed_image_binaries(root: Path) -> int:
    """Remove `_trash/assets/` tree; return count of files removed."""
    assets_trash = root / "_trash" / "assets"
    if not assets_trash.exists():
        return 0
    removed = 0
    for path in assets_trash.rglob("*"):
        if path.is_file():
            removed += 1
    shutil.rmtree(assets_trash, ignore_errors=True)
    return removed


def resolve_font_file(
    slug: str, rel_parts: list[str], settings: Settings | None = None
) -> Path:
    base = fonts_dir(slug, settings).resolve()
    candidate = base.joinpath(*rel_parts).resolve()
    if not str(candidate).startswith(str(base)):
        raise ValueError("Invalid font path")
    if not candidate.is_file():
        raise FileNotFoundError(f"Font not found: {'/'.join(rel_parts)}")
    return candidate
