"""Application-scoped LRU cache for derived embed fonts."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from app.app_config import (
    DEFAULT_FONT_CACHE_MAX_BYTES,
    font_cache_dir,
    load_app_config,
)

logger = logging.getLogger(__name__)

# Bump when instance/merge/subset output or key material changes.
FONT_CACHE_VERSION = 1

BuildFn = Callable[[Path], None]


def fonttools_version() -> str:
    try:
        import fontTools

        return str(getattr(fontTools, "version", "") or "unknown")
    except Exception:
        return "unknown"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def font_cache_max_bytes() -> int:
    try:
        cfg = load_app_config(create_if_missing=False)
        return int(cfg.get("font_cache_max_bytes", DEFAULT_FONT_CACHE_MAX_BYTES))
    except Exception:
        return DEFAULT_FONT_CACHE_MAX_BYTES


def cache_digest(
    *,
    kind: str,
    sources: Sequence[Path],
    extra: dict[str, Any] | None = None,
) -> str:
    payload = {
        "version": FONT_CACHE_VERSION,
        "fonttools": fonttools_version(),
        "kind": kind,
        "sources": [sha256_file(path) for path in sources],
        "extra": extra or {},
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def cache_entry_path(kind: str, digest: str, suffix: str) -> Path:
    ext = suffix if suffix.startswith(".") else f".{suffix}"
    return font_cache_dir() / kind / f"{digest}{ext}"


def _copy_into(src: Path, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    return dest


def _touch(path: Path) -> None:
    try:
        os.utime(path, None)
    except OSError:
        pass


def _iter_cache_files(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    files: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.name.startswith(".") or path.suffix == ".tmp":
            continue
        files.append(path)
    return files


def evict_font_cache(*, max_bytes: int, keep: Path | None = None) -> None:
    """Drop oldest cache files until total size is within ``max_bytes``."""
    if max_bytes <= 0:
        return
    root = font_cache_dir()
    files = _iter_cache_files(root)
    total = 0
    sized: list[tuple[float, int, Path]] = []
    for path in files:
        try:
            stat = path.stat()
        except OSError:
            continue
        sized.append((stat.st_mtime, stat.st_size, path))
        total += stat.st_size
    if total <= max_bytes:
        return
    sized.sort(key=lambda item: item[0])
    keep_resolved = keep.resolve() if keep is not None else None
    for _mtime, size, path in sized:
        if total <= max_bytes:
            break
        try:
            if keep_resolved is not None and path.resolve() == keep_resolved:
                continue
        except OSError:
            continue
        try:
            path.unlink(missing_ok=True)
            total -= size
        except OSError:
            logger.debug("could not evict font cache file %s", path, exc_info=True)


def _build_uncached(builder: BuildFn, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    builder(dest)
    return dest


def get_or_build_cached(
    *,
    kind: str,
    sources: Sequence[Path],
    dest: Path,
    suffix: str,
    builder: BuildFn,
    extra: dict[str, Any] | None = None,
) -> Path:
    """Copy a cached derived font to ``dest``, building and storing on miss.

    Cache I/O failures fall through to an uncached write at ``dest``. Builder
    errors still propagate.
    """
    dest = Path(dest)
    max_bytes = font_cache_max_bytes()
    if max_bytes <= 0:
        return _build_uncached(builder, dest)

    try:
        digest = cache_digest(kind=kind, sources=sources, extra=extra)
        cached = cache_entry_path(kind, digest, suffix)
        if cached.is_file() and cached.stat().st_size > 0:
            _touch(cached)
            return _copy_into(cached, dest)
    except Exception:
        logger.debug("font cache lookup failed; building uncached", exc_info=True)
        return _build_uncached(builder, dest)

    tmp_path: Path | None = None
    try:
        cached.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{cached.stem}.",
            suffix=".tmp",
            dir=str(cached.parent),
        )
        os.close(fd)
        tmp_path = Path(tmp_name)
        builder(tmp_path)
        if not tmp_path.is_file() or tmp_path.stat().st_size <= 0:
            raise OSError(f"font cache builder wrote no data: {tmp_path}")
        os.replace(tmp_path, cached)
        tmp_path = None
        evict_font_cache(max_bytes=max_bytes, keep=cached)
        _touch(cached)
        return _copy_into(cached, dest)
    except Exception as exc:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        # Builder failures should surface; only cache storage errors fall back.
        if dest.is_file() and dest.stat().st_size > 0:
            return dest
        if isinstance(exc, OSError):
            logger.debug("font cache store failed; building uncached", exc_info=True)
            return _build_uncached(builder, dest)
        raise
