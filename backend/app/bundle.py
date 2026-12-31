"""Paths for a source checkout and for a PyInstaller one-folder build."""

from __future__ import annotations

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = APP_DIR.parent
REPO_DIR = BACKEND_DIR.parent
ICON_NAME = "RubyQuill.ico"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_root() -> Path | None:
    """PyInstaller extract / onedir folder, or ``None`` when not frozen."""
    raw = getattr(sys, "_MEIPASS", None)
    if is_frozen() and raw:
        return Path(raw)
    return None


def frozen_static_dir() -> Path | None:
    """Bundled SPA folder in a frozen build, if the UI is present."""
    root = bundle_root()
    if root is None:
        return None
    for candidate in (root / "static", root / "app" / "static"):
        if (candidate / "index.html").is_file():
            return candidate
    return root / "static"


def icon_path() -> Path | None:
    """Windows icon generated at packaging time, if it is on disk."""
    candidates: list[Path] = []
    root = bundle_root()
    if root is not None:
        candidates.append(root / ICON_NAME)
    if is_frozen():
        candidates.append(Path(sys.executable).resolve().parent / ICON_NAME)
    candidates.append(REPO_DIR / "build" / ICON_NAME)
    for path in candidates:
        if path.is_file():
            return path
    return None
