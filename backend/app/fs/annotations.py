"""Per-annotation JSON store under ``_annotations/`` (not embedded in scene HTML)."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from typing import Any

from app.auth import get_current_user
from app.config import Settings, get_settings
from app.fs.atomic import atomic_write_text
from app.fs.paths import resolve_project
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


def annotations_dir(
    project_slug: str, settings: Settings | None = None
) -> Path:
    root = resolve_project(project_slug, settings)
    path = root / "_annotations"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _annotation_path(
    project_slug: str, annotation_id: str, settings: Settings | None = None
) -> Path:
    return annotations_dir(project_slug, settings) / f"{annotation_id}.json"


def _read_json(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid annotation JSON: {path}")
    return data


def _write_json(path: Path, data: dict[str, Any]) -> None:
    atomic_write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _strip_tags(html: str) -> str:
    return unescape(_TAG_RE.sub("", html or "")).strip()


def get_annotation(
    project_slug: str,
    annotation_id: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    path = _annotation_path(project_slug, annotation_id, settings)
    if not path.is_file():
        raise FileNotFoundError(f"Annotation not found: {annotation_id}")
    return _read_json(path)


def list_for_scene(
    project_slug: str,
    scene_id: str,
    *,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    directory = annotations_dir(project_slug, settings)
    out: list[dict[str, Any]] = []
    for path in directory.glob("*.json"):
        try:
            data = _read_json(path)
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        if data.get("scene_id") != scene_id:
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
    _write_json(_annotation_path(project_slug, annotation_id, settings), payload)
    return payload


def update_annotation(
    project_slug: str,
    annotation_id: str,
    patch: dict[str, Any],
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    data = get_annotation(project_slug, annotation_id, settings=settings)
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
    _write_json(_annotation_path(project_slug, annotation_id, settings), data)
    return data


def delete_annotation(
    project_slug: str,
    annotation_id: str,
    *,
    settings: Settings | None = None,
) -> None:
    path = _annotation_path(project_slug, annotation_id, settings)
    if not path.is_file():
        raise FileNotFoundError(f"Annotation not found: {annotation_id}")
    path.unlink()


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
        # Approximate offsets from tag-stripped prefix (editor reattaches by quote).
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
