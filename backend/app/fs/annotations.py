"""Per-annotation JSON beside each scene: ``<scene_id>.annotations/<anno_id>.json``."""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from typing import Any

from app.auth import get_current_user
from app.config import Settings, get_settings
from app.fs.atomic import (
    atomic_write_text,
    fs_path,
    path_exists,
    path_glob,
    path_is_dir,
    path_is_file,
    path_iterdir,
    path_mkdir,
    path_open,
    path_rmdir,
    path_unlink,
    path_walk_dirs,
)
from app.fs.paths import resolve_project
from app.fs.tree import find_scene_paths
from app.uuid7 import uuid7_str

_MARK_RE = re.compile(
    r"<mark\b([^>]*\bdata-rq-comment\b[^>]*)>(.*?)</mark>",
    re.I | re.S,
)
_NOTE_ATTR_RE = re.compile(
    r'\bdata-rq-comment(?:="([^"]*)")?',
    re.I,
)
_TAG_RE = re.compile(r"<[^>]+>")


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def annotations_dir_for_scene(
    project_slug: str,
    scene_id: str,
    *,
    settings: Settings | None = None,
    create: bool = True,
) -> Path:
    """Return ``…/<scene_id>.annotations/`` next to the scene HTML/JSON."""
    del settings  # path resolution uses process settings via find_scene_paths
    paths = find_scene_paths(project_slug, scene_id)
    if paths is None:
        raise FileNotFoundError(f"Scene not found: {scene_id}")
    html_path, _meta_path = paths
    path = html_path.parent / f"{scene_id}.annotations"
    if create:
        path_mkdir(path)
    return path


def _annotation_path_for_scene(
    project_slug: str,
    scene_id: str,
    annotation_id: str,
    *,
    settings: Settings | None = None,
    create_dir: bool = True,
) -> Path:
    return (
        annotations_dir_for_scene(
            project_slug, scene_id, settings=settings, create=create_dir
        )
        / f"{annotation_id}.json"
    )


def _find_annotation_path(
    project_slug: str,
    annotation_id: str,
    *,
    settings: Settings | None = None,
) -> Path | None:
    """Locate ``*.annotations/<annotation_id>.json`` under the project."""
    root = resolve_project(project_slug, settings)
    # Prefer legacy project-root store if still present (pre-layout-fix).
    legacy = root / "_annotations" / f"{annotation_id}.json"
    if path_is_file(legacy):
        return legacy
    for directory in path_walk_dirs(root, ".annotations"):
        if not path_is_dir(directory):
            continue
        candidate = directory / f"{annotation_id}.json"
        if path_is_file(candidate):
            return candidate
    return None


def _read_json(path: Path) -> dict[str, Any]:
    with path_open(path) as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid annotation JSON: {path}")
    return data


def _write_json(path: Path, data: dict[str, Any]) -> None:
    atomic_write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _strip_tags(html: str) -> str:
    return unescape(_TAG_RE.sub("", html or "")).strip()


def migrate_legacy_root_annotations(
    project_slug: str, *, settings: Settings | None = None
) -> int:
    """Move project-root ``_annotations/*.json`` into per-scene dirs. Returns count."""
    root = resolve_project(project_slug, settings)
    legacy_dir = root / "_annotations"
    if not path_is_dir(legacy_dir):
        return 0
    moved = 0
    for path in path_glob(legacy_dir, "*.json"):
        try:
            data = _read_json(path)
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        scene_id = str(data.get("scene_id") or "").strip()
        ann_id = str(data.get("id") or path.stem).strip()
        if not scene_id or not ann_id:
            continue
        try:
            dest = _annotation_path_for_scene(
                project_slug, scene_id, ann_id, settings=settings, create_dir=True
            )
        except FileNotFoundError:
            continue
        if not path_exists(dest):
            shutil.move(fs_path(path), fs_path(dest))
            moved += 1
        else:
            path_unlink(path, missing_ok=True)
    # Remove empty legacy dir
    try:
        if path_is_dir(legacy_dir) and not path_iterdir(legacy_dir):
            path_rmdir(legacy_dir)
    except OSError:
        pass
    return moved


def get_annotation(
    project_slug: str,
    annotation_id: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    migrate_legacy_root_annotations(project_slug, settings=settings)
    path = _find_annotation_path(project_slug, annotation_id, settings=settings)
    if path is None:
        raise FileNotFoundError(f"Annotation not found: {annotation_id}")
    return _read_json(path)


def list_for_scene(
    project_slug: str,
    scene_id: str,
    *,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    migrate_legacy_root_annotations(project_slug, settings=settings)
    try:
        directory = annotations_dir_for_scene(
            project_slug, scene_id, settings=settings, create=False
        )
    except FileNotFoundError:
        raise
    out: list[dict[str, Any]] = []
    if not path_is_dir(directory):
        return out
    for path in path_glob(directory, "*.json"):
        try:
            data = _read_json(path)
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        if data.get("deleted_at"):
            continue
        out.append(data)
    out.sort(key=lambda a: (a.get("created_at") or "", a.get("id") or ""))
    return out


def create_annotation(
    project_slug: str,
    scene_id: str,
    *,
    body: str,
    from_pos: int,
    to_pos: int,
    quote: str = "",
    prefix: str = "",
    suffix: str = "",
    review_id: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    user = get_current_user()
    now = _now_iso()
    annotation_id = uuid7_str()
    cleaned_body = (body or "").strip() or "note"
    quote_text = quote if quote else ""
    payload: dict[str, Any] = {
        "version": 1,
        "id": annotation_id,
        "review_id": review_id,
        "scene_id": scene_id,
        "kind": "comment",
        "author_id": user["id"],
        "author_display": user["id"],
        "created_at": now,
        "updated_at": now,
        "body": cleaned_body,
        "resolved": False,
        "resolved_at": None,
        "resolved_by": None,
        "parent_id": None,
        "anchor": {
            "from": int(from_pos),
            "to": int(to_pos),
            "quote": quote_text,
            "prefix": prefix or "",
            "suffix": suffix or "",
        },
    }
    path = _annotation_path_for_scene(
        project_slug, scene_id, annotation_id, settings=settings, create_dir=True
    )
    _write_json(path, payload)
    return payload


def update_annotation(
    project_slug: str,
    annotation_id: str,
    patch: dict[str, Any],
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    path = _find_annotation_path(project_slug, annotation_id, settings=settings)
    if path is None:
        raise FileNotFoundError(f"Annotation not found: {annotation_id}")
    data = _read_json(path)
    if "body" in patch and patch["body"] is not None:
        data["body"] = str(patch["body"]).strip() or "note"
    if "resolved" in patch and patch["resolved"] is not None:
        resolved = bool(patch["resolved"])
        data["resolved"] = resolved
        if resolved:
            user = get_current_user()
            data["resolved_at"] = _now_iso()
            data["resolved_by"] = user["id"]
        else:
            data["resolved_at"] = None
            data["resolved_by"] = None
    if "anchor" in patch and isinstance(patch["anchor"], dict):
        anchor = dict(data.get("anchor") or {})
        for key in ("from", "to", "quote", "prefix", "suffix"):
            if key in patch["anchor"] and patch["anchor"][key] is not None:
                anchor[key] = patch["anchor"][key]
        data["anchor"] = anchor
    data["updated_at"] = _now_iso()
    _write_json(path, data)
    return data


def delete_annotation(
    project_slug: str,
    annotation_id: str,
    *,
    settings: Settings | None = None,
) -> None:
    path = _find_annotation_path(project_slug, annotation_id, settings=settings)
    if path is None:
        raise FileNotFoundError(f"Annotation not found: {annotation_id}")
    path_unlink(path)
    # Remove empty annotations dir
    parent = path.parent
    try:
        if path_is_dir(parent) and parent.name.endswith(".annotations") and not path_iterdir(
            parent
        ):
            path_rmdir(parent)
    except OSError:
        pass


def read_annotations_bundle(
    project_slug: str,
    scene_id: str,
    *,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """All annotation records for a scene (for trash packing)."""
    try:
        directory = annotations_dir_for_scene(
            project_slug, scene_id, settings=settings, create=False
        )
    except FileNotFoundError:
        return []
    if not path_is_dir(directory):
        return []
    out: list[dict[str, Any]] = []
    for path in path_glob(directory, "*.json"):
        try:
            out.append(_read_json(path))
        except (OSError, ValueError, json.JSONDecodeError):
            continue
    return out


def write_annotations_bundle(
    project_slug: str,
    scene_id: str,
    annotations: list[dict[str, Any]],
    *,
    settings: Settings | None = None,
) -> None:
    """Restore annotation files next to a scene (e.g. after trash restore)."""
    if not annotations:
        return
    directory = annotations_dir_for_scene(
        project_slug, scene_id, settings=settings, create=True
    )
    for data in annotations:
        ann_id = str(data.get("id") or "").strip()
        if not ann_id:
            continue
        _write_json(directory / f"{ann_id}.json", data)


def remove_annotations_dir(
    project_slug: str,
    scene_id: str,
    *,
    settings: Settings | None = None,
) -> None:
    try:
        directory = annotations_dir_for_scene(
            project_slug, scene_id, settings=settings, create=False
        )
    except FileNotFoundError:
        return
    if path_is_dir(directory):
        shutil.rmtree(fs_path(directory), ignore_errors=True)


def migrate_marks_from_html(
    project_slug: str,
    scene_id: str,
    html: str,
    *,
    settings: Settings | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    """Convert legacy ``data-rq-comment`` marks into annotation files.

    Returns ``(cleaned_html, created_annotations)``. Idempotent when no marks.
    """
    if "data-rq-comment" not in (html or ""):
        return html, []

    settings = settings or get_settings()
    created: list[dict[str, Any]] = []

    def _repl(match: re.Match[str]) -> str:
        attrs = match.group(1) or ""
        inner = match.group(2) or ""
        note_m = _NOTE_ATTR_RE.search(attrs)
        note = (
            note_m.group(1)
            if note_m and note_m.group(1) is not None
            else ""
        ) or "note"
        quote = _strip_tags(inner)
        before = html[: match.start()]
        from_pos = len(re.sub(r"<[^>]+>", "", before))
        to_pos = from_pos + len(quote)
        ann = create_annotation(
            project_slug,
            scene_id,
            body=note,
            from_pos=from_pos,
            to_pos=to_pos,
            quote=quote,
            prefix="",
            suffix="",
            review_id=None,
            settings=settings,
        )
        created.append(ann)
        return inner

    cleaned = _MARK_RE.sub(_repl, html)
    return cleaned, created
