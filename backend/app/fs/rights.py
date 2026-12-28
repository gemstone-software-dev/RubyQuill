"""Rights & permissions records under ``rights/``.

Storage only: license PDFs, receipts, screenshots, and emails kept with the
book. Nothing here is interpreted, and compile never reads this folder.
HTML uploads are stored inside a zip so they are never served as a page.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import Settings, get_settings
from app.fs.assets import _atomic_write_bytes, sanitize_filename
from app.fs.atomic import atomic_write_text
from app.fs.ops_wal import run_ops_tx
from app.fs.paths import resolve_project
from app.uuid7 import uuid7_str

RIGHTS_DIRNAME = "rights"
NOTES_NAME = "_notes.json"
PARENT_TITLE = "Rights & Permissions"
MAX_RIGHTS_BYTES = 50 * 1024 * 1024
MAX_NOTE_CHARS = 4000

RIGHTS_EXT = frozenset(
    {
        ".pdf",
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".gif",
        ".heic",
        ".txt",
        ".md",
        ".rtf",
        ".doc",
        ".docx",
        ".odt",
        ".eml",
        ".msg",
        ".zip",
    }
)

# Stored as a zip of the original file; never written or served as HTML.
HTML_EXT = frozenset({".html", ".htm", ".xhtml"})

# Served inline only for types browsers render without running scripts.
INLINE_MEDIA_TYPES: dict[str, str] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".txt": "text/plain; charset=utf-8",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def rights_dir(slug: str, settings: Settings | None = None) -> Path:
    root = resolve_project(slug, settings)
    path = root / RIGHTS_DIRNAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def _trash_sidecar(root: Path, token: str) -> Path:
    return root / "_trash" / f"{token}.rights.json"


def _trash_bin_dir(root: Path) -> Path:
    path = root / "_trash" / RIGHTS_DIRNAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def _notes_path(directory: Path) -> Path:
    return directory / NOTES_NAME


def _read_notes(directory: Path) -> dict[str, str]:
    path = _notes_path(directory)
    if not path.is_file():
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            payload = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}
    notes = payload.get("notes") if isinstance(payload, dict) else None
    if not isinstance(notes, dict):
        return {}
    return {str(k): str(v) for k, v in notes.items() if isinstance(v, str) and v}


def _write_notes(directory: Path, notes: dict[str, str]) -> None:
    path = _notes_path(directory)
    cleaned = {k: v for k, v in sorted(notes.items()) if v}
    if not cleaned:
        path.unlink(missing_ok=True)
        return
    atomic_write_text(
        path,
        json.dumps({"version": 1, "notes": cleaned}, indent=2, ensure_ascii=False)
        + "\n",
    )


def _clean_note(note: str | None) -> str:
    text = (note or "").strip()
    if len(text) > MAX_NOTE_CHARS:
        raise ValueError(f"Note is longer than {MAX_NOTE_CHARS} characters")
    return text


def _is_listed(path: Path) -> bool:
    if not path.is_file() or path.name.startswith((".", "_")):
        return False
    # Hand-dropped HTML stays on disk but is not listed or served.
    return path.suffix.lower() not in HTML_EXT


def _item(slug: str, path: Path, note: str) -> dict[str, Any]:
    st = path.stat()
    return {
        "name": path.name,
        "path": f"{RIGHTS_DIRNAME}/{path.name}",
        "size": st.st_size,
        "mtime": st.st_mtime,
        "note": note,
        "url": f"/api/projects/{slug}/rights/{path.name}",
    }


def _unique_dest(directory: Path, name: str) -> Path:
    dest = directory / name
    if dest.exists():
        stem = dest.stem
        n = 1
        while dest.exists():
            dest = directory / f"{stem}_{n}{dest.suffix}"
            n += 1
    return dest


def _checked_name(name: str) -> str:
    safe = sanitize_filename(name)
    suffix = Path(safe).suffix.lower()
    if suffix not in RIGHTS_EXT and suffix not in HTML_EXT:
        raise ValueError(f"Unsupported file type: {suffix or safe}")
    return safe


def _zip_html(inner_name: str, data: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(inner_name, data)
    return buf.getvalue()


def list_rights(slug: str, settings: Settings | None = None) -> list[dict[str, Any]]:
    """List every visible file in ``rights/``, including ones added by hand."""
    directory = rights_dir(slug, settings)
    notes = _read_notes(directory)
    return [
        _item(slug, child, notes.get(child.name, ""))
        for child in sorted(directory.iterdir(), key=lambda p: p.name.lower())
        if _is_listed(child)
    ]


def save_rights_file(
    slug: str,
    filename: str,
    data: bytes,
    *,
    note: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    if not data:
        raise ValueError("Empty upload")
    if len(data) > MAX_RIGHTS_BYTES:
        raise ValueError(
            f"File is larger than {MAX_RIGHTS_BYTES // (1024 * 1024)} MB"
        )
    safe = _checked_name(filename)
    text = _clean_note(note)
    wrapped_from: str | None = None
    if Path(safe).suffix.lower() in HTML_EXT:
        wrapped_from = safe
        data = _zip_html(safe, data)
        safe = f"{Path(safe).stem}.zip"
    directory = rights_dir(slug, settings)
    dest = _unique_dest(directory, safe)
    _atomic_write_bytes(dest, data)
    notes = _read_notes(directory)
    notes.pop(dest.name, None)
    if text:
        notes[dest.name] = text
    _write_notes(directory, notes)
    item = _item(slug, dest, text)
    if wrapped_from:
        item["wrapped_from"] = wrapped_from
    return item


def resolve_rights_file(
    slug: str, name: str, settings: Settings | None = None
) -> Path:
    safe = sanitize_filename(name)
    directory = rights_dir(slug, settings)
    path = directory / safe
    if path.resolve().parent != directory.resolve():
        raise ValueError("Invalid file path")
    if not _is_listed(path):
        raise FileNotFoundError(f"File not found: {safe}")
    return path


def set_note(
    slug: str,
    name: str,
    note: str | None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    path = resolve_rights_file(slug, name, settings)
    text = _clean_note(note)
    directory = path.parent
    notes = _read_notes(directory)
    notes.pop(path.name, None)
    if text:
        notes[path.name] = text
    _write_notes(directory, notes)
    return _item(slug, path, text)


def soft_delete_rights_file(
    slug: str,
    name: str,
    *,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    """Move a rights file into project trash, keeping its note in the sidecar."""
    settings = settings or get_settings()
    safe = sanitize_filename(name)

    def _work() -> dict[str, Any]:
        return _soft_delete_body(slug, safe, settings=settings)

    if not _ops:
        return _work()
    return run_ops_tx(
        slug, "soft_delete_rights", {"name": safe}, _work, settings=settings
    )


def _trash_item(token: str, name: str, deleted_at: Any) -> dict[str, Any]:
    return {
        "id": token,
        "trash_type": "rights",
        "title": name,
        "original_parent_title": PARENT_TITLE,
        "deleted_at": deleted_at,
        "trashed": True,
        "name": name,
    }


def _soft_delete_body(slug: str, safe_name: str, *, settings: Settings) -> dict[str, Any]:
    from app.fs import trash as trash_fs

    root = resolve_project(slug, settings)
    directory = rights_dir(slug, settings)
    src = directory / safe_name
    if not _is_listed(src):
        trash = root / "_trash"
        if trash.is_dir():
            for path in trash.glob("*.rights.json"):
                try:
                    with open(path, encoding="utf-8") as fh:
                        payload = json.load(fh)
                except (OSError, json.JSONDecodeError):
                    continue
                if payload.get("name") == safe_name:
                    token = path.name[: -len(".rights.json")]
                    return _trash_item(token, safe_name, payload.get("deleted_at"))
        raise FileNotFoundError(f"File not found: {safe_name}")

    token = uuid7_str()
    stored_as = f"{token}__{safe_name}"
    os.replace(src, _trash_bin_dir(root) / stored_as)
    notes = _read_notes(directory)
    note = notes.pop(safe_name, "")
    _write_notes(directory, notes)
    deleted_at = _now_iso()
    payload = {
        "trash_type": "rights",
        "id": token,
        "name": safe_name,
        "note": note,
        "original_relpath": f"{RIGHTS_DIRNAME}/{safe_name}",
        "original_parent_title": PARENT_TITLE,
        "deleted_at": deleted_at,
        "stored_as": stored_as,
    }
    atomic_write_text(
        _trash_sidecar(root, token),
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
    )
    trash_fs._append_trash_order(root, token)  # noqa: SLF001
    return _trash_item(token, safe_name, deleted_at)


def restore_rights_file(
    slug: str,
    item_id: str,
    *,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    """Restore a trashed rights file (and its note) back into ``rights/``."""
    settings = settings or get_settings()

    def _work() -> dict[str, Any]:
        return _restore_body(slug, item_id, settings=settings)

    if not _ops:
        return _work()
    return run_ops_tx(
        slug, "restore_rights", {"item_id": item_id}, _work, settings=settings
    )


def _restore_body(slug: str, item_id: str, *, settings: Settings) -> dict[str, Any]:
    from app.fs import trash as trash_fs

    root = resolve_project(slug, settings)
    sidecar = _trash_sidecar(root, item_id)
    if not sidecar.is_file():
        raise FileNotFoundError(f"Trashed file not found: {item_id}")
    with open(sidecar, encoding="utf-8") as fh:
        payload = json.load(fh)
    name = sanitize_filename(str(payload.get("name") or "file.pdf"))
    if Path(name).suffix.lower() not in RIGHTS_EXT:
        raise ValueError(f"Unsupported file type: {Path(name).suffix.lower() or name}")
    stored_as = str(payload.get("stored_as") or f"{item_id}__{name}")
    src = root / "_trash" / RIGHTS_DIRNAME / stored_as
    if not src.is_file():
        raise FileNotFoundError(f"Trashed file missing: {stored_as}")

    directory = rights_dir(slug, settings)
    dest = _unique_dest(directory, name)
    os.replace(src, dest)
    note = str(payload.get("note") or "")
    if note:
        notes = _read_notes(directory)
        notes[dest.name] = note
        _write_notes(directory, notes)
    sidecar.unlink(missing_ok=True)
    trash_fs._remove_trash_order(root, item_id)  # noqa: SLF001
    bin_dir = root / "_trash" / RIGHTS_DIRNAME
    try:
        if bin_dir.is_dir() and not any(bin_dir.iterdir()):
            bin_dir.rmdir()
    except OSError:
        pass

    item = _item(slug, dest, note)
    item.update({"id": item_id, "trash_type": "rights"})
    return item


def purge_trashed_rights_binaries(root: Path) -> int:
    """Remove ``_trash/rights/``; return count of files removed."""
    bin_dir = root / "_trash" / RIGHTS_DIRNAME
    if not bin_dir.exists():
        return 0
    removed = sum(1 for path in bin_dir.rglob("*") if path.is_file())
    shutil.rmtree(bin_dir, ignore_errors=True)
    return removed
