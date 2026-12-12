"""Project image asset helpers under assets/images/."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from app.config import Settings, get_settings
from app.fs.paths import resolve_project

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif"}
_IMAGE_EXT = IMAGE_EXT  # back-compat alias
_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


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


def list_images(slug: str, settings: Settings | None = None) -> list[dict[str, Any]]:
    settings = settings or get_settings()
    directory = images_dir(slug, settings)
    items: list[dict[str, Any]] = []
    for child in sorted(directory.iterdir()):
        if child.is_file() and child.suffix.lower() in _IMAGE_EXT:
            rel = f"assets/images/{child.name}"
            items.append(
                {
                    "name": child.name,
                    "path": rel,
                    "size": child.stat().st_size,
                    "url": f"/api/projects/{slug}/assets/images/{child.name}",
                }
            )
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
        raise ValueError("Empty upload")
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
    return {
        "name": safe,
        "path": f"assets/images/{safe}",
        "size": len(data),
        "url": f"/api/projects/{slug}/assets/images/{safe}",
    }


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
