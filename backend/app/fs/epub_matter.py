"""EPUB front-matter role scenes under ``front_matter/epub/``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.config import Settings, get_settings
from app.fs.atomic import atomic_write_text
from app.fs.paths import resolve_project
from app.uuid7 import uuid7_str

EPUB_MATTER_RELPATH = "front_matter/epub"
EPUB_FOLDER_ID = "front-matter-epub"
EPUB_FOLDER_TYPE = "front_matter_epub"

# Display title + compile role key
EPUB_FRONT_ROLES: tuple[tuple[str, str], ...] = (
    ("title", "Title"),
    ("copyright", "Copyright"),
    ("dedication", "Dedication"),
    ("content_note", "Content Note"),
)

EPUB_ROLE_KEYS = frozenset(r for r, _ in EPUB_FRONT_ROLES)

_OLD_COPYRIGHT_STOCK = (
    '<div class="rq-colophon" data-rq-epub-role="copyright">\n'
    '  <p class="rq-copyright">© <$year> <$copyright></p>\n'
    '  <div class="rq-imprint">\n'
    "    <$imprint_logo>\n"
    '    <p class="rq-imprint-name"><$imprint></p>\n'
    "  </div>\n"
    "</div>"
)

_OLD_TITLE_STOCK = (
    '<div class="rq-title-block" data-rq-epub-role="title">\n'
    '  <h1 class="rq-book-title"><$title></h1>\n'
    '  <p class="rq-book-author"><$author></p>\n'
    "</div>"
)

# TipTap-friendly bodies with <$placeholders> (Export fields inject at compile).
EPUB_FRONT_ROLE_BODIES: dict[str, str] = {
    "title": (
        '<div class="rq-title-block" data-rq-epub-role="title">\n'
        '  <h1 class="rq-book-title"><$title></h1>\n'
        '  <p class="rq-book-subtitle"><$subtitle></p>\n'
        '  <p class="rq-book-author"><$author></p>\n'
        "</div>\n"
    ),
    "copyright": (
        '<div class="rq-colophon" data-rq-epub-role="copyright">\n'
        '  <p class="rq-copyright">© <$year> <$copyright></p>\n'
        '  <p class="rq-isbn"><$isbn></p>\n'
        '  <p class="rq-edition"><$edition></p>\n'
        '  <div class="rq-imprint">\n'
        "    <$imprint_logo>\n"
        '    <p class="rq-imprint-name"><$imprint></p>\n'
        "  </div>\n"
        '  <p class="rq-printer-line"><$printer_line></p>\n'
        "</div>\n"
    ),
    "dedication": (
        '<p class="rq-dedication" data-rq-epub-role="dedication"><$dedication></p>\n'
    ),
    "content_note": (
        '<p class="rq-content-note" data-rq-epub-role="content_note"><$content_note></p>\n'
    ),
}


def _now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def epub_matter_dir(project_root: Path) -> Path:
    return project_root / EPUB_MATTER_RELPATH


def scene_header(scene_id: str, title: str) -> str:
    return (
        f'<!-- rq:scene id="{scene_id}" title="{title}" meta="{scene_id}.json" -->\n'
    )


def stock_body_for_role(role: str) -> str:
    body = EPUB_FRONT_ROLE_BODIES.get(role)
    if not body:
        raise KeyError(f"Unknown EPUB front role: {role}")
    return body.strip() + "\n"


def ensure_epub_front_matter(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> bool:
    """Create ``front_matter/epub`` + role scenes if missing. Returns True if changed."""
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    folder = epub_matter_dir(root)
    changed = False
    folder.mkdir(parents=True, exist_ok=True)

    meta_path = folder / "_folder.json"
    if not meta_path.is_file():
        write_meta = {
            "id": EPUB_FOLDER_ID,
            "type": EPUB_FOLDER_TYPE,
            "title": "EPUB",
            "order": [],
        }
        atomic_write_text(
            meta_path, json.dumps(write_meta, indent=2, ensure_ascii=False) + "\n"
        )
        changed = True

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    order = list(meta.get("order") or [])
    # Map existing role -> scene id
    role_to_id: dict[str, str] = {}
    for sid in order:
        sp = folder / f"{sid}.json"
        if not sp.is_file():
            continue
        try:
            sm = json.loads(sp.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        role = sm.get("epub_role")
        if isinstance(role, str) and role in EPUB_ROLE_KEYS:
            role_to_id[role] = sid
            if role in {"copyright", "title"}:
                html_path = folder / f"{sid}.html"
                if html_path.is_file():
                    raw = html_path.read_text(encoding="utf-8")
                    from app.compile.placeholders import strip_scene_header

                    body = strip_scene_header(raw).strip()
                    old_stock = (
                        _OLD_COPYRIGHT_STOCK if role == "copyright" else _OLD_TITLE_STOCK
                    )
                    if body == old_stock:
                        title = str(
                            sm.get("title")
                            or ("Copyright" if role == "copyright" else "Title")
                        )
                        atomic_write_text(
                            html_path,
                            scene_header(sid, title) + stock_body_for_role(role),
                        )
                        changed = True

    new_order = list(order)
    for role, title in EPUB_FRONT_ROLES:
        if role in role_to_id:
            continue
        scene_id = uuid7_str()
        html_path = folder / f"{scene_id}.html"
        json_path = folder / f"{scene_id}.json"
        body = stock_body_for_role(role)
        atomic_write_text(html_path, scene_header(scene_id, title) + body)
        scene_meta: dict[str, Any] = {
            "id": scene_id,
            "title": title,
            "status": "draft",
            "epub_role": role,
            "pov": None,
            "setting": None,
            "notes": "",
            "summary": "",
            "checkpoint_id": None,
            "word_count": 0,
            "character_count": 0,
            "token_count": 0,
            "created_at": _now_iso(),
            "updated_at": _now_iso(),
        }
        atomic_write_text(
            json_path, json.dumps(scene_meta, indent=2, ensure_ascii=False) + "\n"
        )
        new_order.append(scene_id)
        role_to_id[role] = scene_id
        changed = True

    # Stable order: title, copyright, dedication, content_note then any extras
    preferred = [role_to_id[r] for r, _ in EPUB_FRONT_ROLES if r in role_to_id]
    extras = [s for s in new_order if s not in preferred]
    final_order = preferred + extras
    if final_order != list(meta.get("order") or []) or meta.get("type") != EPUB_FOLDER_TYPE:
        meta["id"] = EPUB_FOLDER_ID
        meta["type"] = EPUB_FOLDER_TYPE
        meta["title"] = meta.get("title") or "EPUB"
        meta["order"] = final_order
        atomic_write_text(
            meta_path, json.dumps(meta, indent=2, ensure_ascii=False) + "\n"
        )
        changed = True
    return changed


def reset_epub_role_scenes(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> None:
    """Rewrite role scene bodies from stock templates."""
    settings = settings or get_settings()
    ensure_epub_front_matter(project_slug, settings=settings)
    root = resolve_project(project_slug, settings)
    folder = epub_matter_dir(root)
    meta = json.loads((folder / "_folder.json").read_text(encoding="utf-8"))
    for sid in meta.get("order") or []:
        json_path = folder / f"{sid}.json"
        html_path = folder / f"{sid}.html"
        if not json_path.is_file() or not html_path.is_file():
            continue
        sm = json.loads(json_path.read_text(encoding="utf-8"))
        role = sm.get("epub_role")
        if role not in EPUB_ROLE_KEYS:
            continue
        title = str(sm.get("title") or dict(EPUB_FRONT_ROLES).get(role, role))
        body = stock_body_for_role(str(role))
        atomic_write_text(html_path, scene_header(sid, title) + body)
        sm["updated_at"] = _now_iso()
        atomic_write_text(
            json_path, json.dumps(sm, indent=2, ensure_ascii=False) + "\n"
        )


def load_epub_role_bodies(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> dict[str, str]:
    """Return ``{role: body_html}`` (no scene header) for present role scenes."""
    from app.compile.placeholders import strip_scene_header

    settings = settings or get_settings()
    ensure_epub_front_matter(project_slug, settings=settings)
    root = resolve_project(project_slug, settings)
    folder = epub_matter_dir(root)
    meta = json.loads((folder / "_folder.json").read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    for sid in meta.get("order") or []:
        json_path = folder / f"{sid}.json"
        html_path = folder / f"{sid}.html"
        if not json_path.is_file() or not html_path.is_file():
            continue
        sm = json.loads(json_path.read_text(encoding="utf-8"))
        role = sm.get("epub_role")
        if role not in EPUB_ROLE_KEYS:
            continue
        raw = html_path.read_text(encoding="utf-8")
        out[str(role)] = strip_scene_header(raw).strip()
    return out


def is_epub_role_scene_meta(meta: dict[str, Any] | None) -> bool:
    if not meta:
        return False
    role = meta.get("epub_role")
    return isinstance(role, str) and role in EPUB_ROLE_KEYS
