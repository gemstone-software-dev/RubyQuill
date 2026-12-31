"""Seed / migrate project export template packs."""

from __future__ import annotations

import shutil
from pathlib import Path

from app.config import Settings, get_settings
from app.fs.paths import resolve_project

STOCK_BOOK = Path(__file__).resolve().parent / "templates" / "book"
STOCK_EPUB = Path(__file__).resolve().parent / "templates" / "epub"
# Bump when stock index.html / page.html / styles.css should refresh existing projects.
STOCK_VERSION = 14
# Bump when stock EPUB chrome / cover should refresh existing projects.
STOCK_EPUB_VERSION = 11

# Cover remains an export-pack template; title/copyright/dedication/content_note
# live as binder role scenes under front_matter/variations/.
_EPUB_PACK_FRONT_MATTER_FILES = ("cover.html",)


def stock_book_dir() -> Path:
    return STOCK_BOOK


def stock_epub_dir() -> Path:
    return STOCK_EPUB


def project_book_templates_dir(project_root: Path) -> Path:
    return project_root / "export" / "templates" / "book"


def project_epub_templates_dir(project_root: Path) -> Path:
    return project_root / "export" / "templates" / "epub"


def _write_version(path: Path, version: int) -> None:
    path.write_text(f"{version}\n", encoding="utf-8")


def _current_version(path: Path) -> int:
    if not path.is_file():
        return 0
    try:
        return int(path.read_text(encoding="utf-8").strip() or "0")
    except ValueError:
        return 0


def _ensure_book_pack(project_root: Path) -> bool:
    changed = False
    dest = project_book_templates_dir(project_root)
    version_path = dest / ".stock-version"

    if not dest.is_dir() or not (dest / "index.html").is_file():
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(STOCK_BOOK, dest)
        _write_version(version_path, STOCK_VERSION)
        return True

    for name in ("index.html", "page.html", "styles.css"):
        src = STOCK_BOOK / name
        target = dest / name
        if src.is_file() and not target.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)
            changed = True
    partial_src = STOCK_BOOK / "partials" / "toc.html"
    partial_dest = dest / "partials" / "toc.html"
    if partial_src.is_file() and not partial_dest.is_file():
        partial_dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(partial_src, partial_dest)
        changed = True

    if _current_version(version_path) < STOCK_VERSION:
        for name in ("index.html", "page.html", "styles.css"):
            src = STOCK_BOOK / name
            if src.is_file():
                shutil.copy2(src, dest / name)
        _write_version(version_path, STOCK_VERSION)
        changed = True
    return changed


def _ensure_epub_pack(project_root: Path) -> bool:
    changed = False
    dest = project_epub_templates_dir(project_root)
    version_path = dest / ".stock-version"

    if not dest.is_dir() or not (dest / "page.html").is_file():
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            shutil.rmtree(dest)
        # Copy chrome only (page + css + cover); omit role page files from pack.
        dest.mkdir(parents=True, exist_ok=True)
        for name in ("page.html", "styles.css"):
            src = STOCK_EPUB / name
            if src.is_file():
                shutil.copy2(src, dest / name)
        fm_dest = dest / "front_matter"
        fm_dest.mkdir(parents=True, exist_ok=True)
        for name in _EPUB_PACK_FRONT_MATTER_FILES:
            src = STOCK_EPUB / "front_matter" / name
            if src.is_file():
                shutil.copy2(src, fm_dest / name)
        _write_version(version_path, STOCK_EPUB_VERSION)
        return True

    for name in ("page.html", "styles.css"):
        src = STOCK_EPUB / name
        target = dest / name
        if src.is_file() and not target.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)
            changed = True

    fm_dest = dest / "front_matter"
    fm_dest.mkdir(parents=True, exist_ok=True)
    for name in _EPUB_PACK_FRONT_MATTER_FILES:
        src = STOCK_EPUB / "front_matter" / name
        target = fm_dest / name
        if src.is_file() and not target.is_file():
            shutil.copy2(src, target)
            changed = True

    if _current_version(version_path) < STOCK_EPUB_VERSION:
        for name in ("page.html", "styles.css"):
            src = STOCK_EPUB / name
            if src.is_file():
                shutil.copy2(src, dest / name)
        for name in _EPUB_PACK_FRONT_MATTER_FILES:
            src = STOCK_EPUB / "front_matter" / name
            if src.is_file():
                shutil.copy2(src, fm_dest / name)
        _write_version(version_path, STOCK_EPUB_VERSION)
        changed = True
    return changed


def ensure_export_layout(project_root: Path) -> bool:
    """Copy stock book + epub templates if missing. Returns True if anything changed."""
    changed = _ensure_book_pack(project_root) or _ensure_epub_pack(project_root)
    exports = project_root / "_exports"
    if not exports.is_dir():
        exports.mkdir(parents=True, exist_ok=True)
        (exports / "jobs").mkdir(parents=True, exist_ok=True)
        changed = True
    return changed


def reset_front_matter_templates(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> None:
    """Restore cover export template + Default role scenes, then recopy overrides."""
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    ensure_export_layout(root)
    dest = project_epub_templates_dir(root) / "front_matter"
    dest.mkdir(parents=True, exist_ok=True)
    for name in _EPUB_PACK_FRONT_MATTER_FILES:
        src = STOCK_EPUB / "front_matter" / name
        if src.is_file():
            shutil.copy2(src, dest / name)
    from app.fs.epub_matter import reset_front_matter_templates as reset_roles

    reset_roles(project_slug, settings=settings)


def reset_epub_front_matter_templates(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> None:
    """Compatibility alias for reset_front_matter_templates."""
    reset_front_matter_templates(project_slug, settings=settings)
