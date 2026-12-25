"""Front-matter format role scenes under ``front_matter/variations/``."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from app.config import Settings, get_settings
from app.fs.atomic import atomic_write_text
from app.fs.paths import resolve_project
from app.uuid7 import uuid7_str

LEGACY_EPUB_MATTER_RELPATH = "front_matter/epub"
VARIATIONS_RELPATH = "front_matter/variations"
DEFAULT_FORMAT = "default"
OPTIONAL_FORMATS: tuple[str, ...] = ("html", "epub", "print")
FORMAT_KEYS: tuple[str, ...] = (DEFAULT_FORMAT, *OPTIONAL_FORMATS)
FORMAT_TITLES: dict[str, str] = {
    "default": "Default",
    "html": "HTML",
    "epub": "EPUB",
    "print": "Print",
}
FORMAT_FOLDER_TYPE = "front_matter_format"
LEGACY_EPUB_FOLDER_TYPE = "front_matter_epub"
FORMAT_FOLDER_TYPES = frozenset({FORMAT_FOLDER_TYPE, LEGACY_EPUB_FOLDER_TYPE})

# Compatibility aliases used by older call sites / tests.
EPUB_MATTER_RELPATH = f"{VARIATIONS_RELPATH}/{DEFAULT_FORMAT}"
EPUB_FOLDER_ID = "front-matter-format-default"
EPUB_FOLDER_TYPE = FORMAT_FOLDER_TYPE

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

_OLD_DEDICATION_STOCK = (
    '<p class="rq-dedication" data-rq-epub-role="dedication"><$dedication></p>'
)
_OLD_CONTENT_NOTE_STOCK = (
    '<p class="rq-content-note" data-rq-epub-role="content_note"><$content_note></p>'
)

_OLD_STOCK_BODIES: dict[str, str] = {
    "copyright": _OLD_COPYRIGHT_STOCK,
    "title": _OLD_TITLE_STOCK,
    "dedication": _OLD_DEDICATION_STOCK,
    "content_note": _OLD_CONTENT_NOTE_STOCK,
}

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
        '<div class="rq-dedication" data-rq-epub-role="dedication"><$dedication></div>\n'
    ),
    "content_note": (
        '<div class="rq-content-note" data-rq-epub-role="content_note">'
        "<$content_note></div>\n"
    ),
}


def _now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def format_relpath(fmt: str) -> str:
    if fmt not in FORMAT_KEYS:
        raise ValueError(f"Unknown front matter format: {fmt}")
    return f"{VARIATIONS_RELPATH}/{fmt}"


def format_folder_id(fmt: str) -> str:
    return f"front-matter-format-{fmt}"


def is_format_folder_type(folder_type: str | None) -> bool:
    return folder_type in FORMAT_FOLDER_TYPES


def is_format_relpath(relpath: str | None) -> bool:
    if not relpath:
        return False
    cleaned = relpath.replace("\\", "/").strip("/")
    if cleaned == LEGACY_EPUB_MATTER_RELPATH:
        return True
    prefix = VARIATIONS_RELPATH + "/"
    if not cleaned.startswith(prefix):
        return False
    fmt = cleaned[len(prefix) :]
    return fmt in FORMAT_KEYS


def epub_matter_dir(project_root: Path) -> Path:
    return project_root / format_relpath(DEFAULT_FORMAT)


def scene_header(scene_id: str, title: str) -> str:
    return (
        f'<!-- rq:scene id="{scene_id}" title="{title}" meta="{scene_id}.json" -->\n'
    )


def stock_body_for_role(role: str) -> str:
    body = EPUB_FRONT_ROLE_BODIES.get(role)
    if not body:
        raise KeyError(f"Unknown EPUB front role: {role}")
    return body.strip() + "\n"


def _write_folder_meta(folder: Path, meta: dict[str, Any]) -> None:
    atomic_write_text(
        folder / "_folder.json", json.dumps(meta, indent=2, ensure_ascii=False) + "\n"
    )


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _normalize_format_folder_meta(folder: Path, fmt: str) -> bool:
    meta_path = folder / "_folder.json"
    if not meta_path.is_file():
        return False
    meta = _read_json(meta_path)
    changed = False
    wanted_id = format_folder_id(fmt)
    wanted_title = FORMAT_TITLES[fmt]
    if meta.get("id") != wanted_id:
        meta["id"] = wanted_id
        changed = True
    if meta.get("type") != FORMAT_FOLDER_TYPE:
        meta["type"] = FORMAT_FOLDER_TYPE
        changed = True
    if meta.get("format") != fmt:
        meta["format"] = fmt
        changed = True
    if meta.get("title") != wanted_title:
        meta["title"] = wanted_title
        changed = True
    if "order" not in meta or not isinstance(meta.get("order"), list):
        meta["order"] = []
        changed = True
    if changed:
        _write_folder_meta(folder, meta)
    return changed


def _folder_has_role_scenes(folder: Path) -> bool:
    meta_path = folder / "_folder.json"
    if not folder.is_dir() or not meta_path.is_file():
        return False
    try:
        meta = _read_json(meta_path)
    except json.JSONDecodeError:
        return False
    for sid in meta.get("order") or []:
        sp = folder / f"{sid}.json"
        if not sp.is_file():
            continue
        try:
            sm = _read_json(sp)
        except json.JSONDecodeError:
            continue
        if sm.get("epub_role") in EPUB_ROLE_KEYS:
            return True
    return False


def migrate_legacy_epub_folder(project_root: Path) -> bool:
    """Move ``front_matter/epub`` to ``front_matter/variations/default``."""
    variations = project_root / VARIATIONS_RELPATH
    variations.mkdir(parents=True, exist_ok=True)
    dest = project_root / format_relpath(DEFAULT_FORMAT)
    legacy = project_root / LEGACY_EPUB_MATTER_RELPATH
    changed = False

    dest_ready = _folder_has_role_scenes(dest)
    if dest_ready:
        if legacy.is_dir():
            shutil.rmtree(legacy)
            changed = True
        if dest.is_dir():
            changed = _normalize_format_folder_meta(dest, DEFAULT_FORMAT) or changed
        return changed

    if legacy.is_dir() and (legacy / "_folder.json").is_file():
        if dest.exists():
            shutil.rmtree(dest)
        shutil.move(str(legacy), str(dest))
        _normalize_format_folder_meta(dest, DEFAULT_FORMAT)
        return True

    if dest.is_dir():
        changed = _normalize_format_folder_meta(dest, DEFAULT_FORMAT) or changed
    return changed


def _ensure_role_scenes(folder: Path, fmt: str) -> bool:
    changed = False
    folder.mkdir(parents=True, exist_ok=True)
    meta_path = folder / "_folder.json"
    if not meta_path.is_file():
        _write_folder_meta(
            folder,
            {
                "id": format_folder_id(fmt),
                "type": FORMAT_FOLDER_TYPE,
                "format": fmt,
                "title": FORMAT_TITLES[fmt],
                "order": [],
            },
        )
        changed = True

    meta = _read_json(meta_path)
    order = list(meta.get("order") or [])
    role_to_id: dict[str, str] = {}
    for sid in order:
        sp = folder / f"{sid}.json"
        if not sp.is_file():
            continue
        try:
            sm = _read_json(sp)
        except json.JSONDecodeError:
            continue
        role = sm.get("epub_role")
        if isinstance(role, str) and role in EPUB_ROLE_KEYS:
            role_to_id[role] = sid
            old_stock = _OLD_STOCK_BODIES.get(str(role))
            if old_stock:
                html_path = folder / f"{sid}.html"
                if html_path.is_file():
                    raw = html_path.read_text(encoding="utf-8")
                    from app.compile.placeholders import strip_scene_header

                    body = strip_scene_header(raw).strip()
                    if body == old_stock:
                        title = str(
                            sm.get("title")
                            or dict(EPUB_FRONT_ROLES).get(str(role), role)
                        )
                        atomic_write_text(
                            html_path,
                            scene_header(sid, title) + stock_body_for_role(str(role)),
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

    preferred = [role_to_id[r] for r, _ in EPUB_FRONT_ROLES if r in role_to_id]
    extras = [s for s in new_order if s not in preferred]
    final_order = preferred + extras
    if (
        final_order != list(meta.get("order") or [])
        or meta.get("type") != FORMAT_FOLDER_TYPE
        or meta.get("format") != fmt
        or meta.get("title") != FORMAT_TITLES[fmt]
        or meta.get("id") != format_folder_id(fmt)
    ):
        meta["id"] = format_folder_id(fmt)
        meta["type"] = FORMAT_FOLDER_TYPE
        meta["format"] = fmt
        meta["title"] = FORMAT_TITLES[fmt]
        meta["order"] = final_order
        _write_folder_meta(folder, meta)
        changed = True
    return changed


def ensure_front_matter_formats(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> bool:
    """Migrate legacy EPUB chrome, then seed Default role scenes."""
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    changed = migrate_legacy_epub_folder(root)
    default_dir = root / format_relpath(DEFAULT_FORMAT)
    changed = _ensure_role_scenes(default_dir, DEFAULT_FORMAT) or changed
    for fmt in OPTIONAL_FORMATS:
        folder = root / format_relpath(fmt)
        if folder.is_dir() and (folder / "_folder.json").is_file():
            changed = _ensure_role_scenes(folder, fmt) or changed
    return changed


def ensure_epub_front_matter(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> bool:
    """Compatibility wrapper: ensure Default format role scenes."""
    return ensure_front_matter_formats(project_slug, settings=settings)


def list_present_formats(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> list[str]:
    settings = settings or get_settings()
    ensure_front_matter_formats(project_slug, settings=settings)
    root = resolve_project(project_slug, settings)
    present = [DEFAULT_FORMAT]
    for fmt in OPTIONAL_FORMATS:
        folder = root / format_relpath(fmt)
        if folder.is_dir() and (folder / "_folder.json").is_file():
            present.append(fmt)
    return present


def _copy_role_folder(src: Path, dest: Path, fmt: str) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    src_meta = _read_json(src / "_folder.json")
    new_order: list[str] = []
    for sid in src_meta.get("order") or []:
        src_html = src / f"{sid}.html"
        src_json = src / f"{sid}.json"
        if not src_html.is_file() or not src_json.is_file():
            continue
        sm = _read_json(src_json)
        role = sm.get("epub_role")
        if role not in EPUB_ROLE_KEYS:
            continue
        new_id = uuid7_str()
        title = str(sm.get("title") or dict(EPUB_FRONT_ROLES).get(str(role), role))
        from app.compile.placeholders import strip_scene_header

        body = strip_scene_header(src_html.read_text(encoding="utf-8"))
        if not body.endswith("\n"):
            body += "\n"
        atomic_write_text(dest / f"{new_id}.html", scene_header(new_id, title) + body)
        copied = dict(sm)
        copied["id"] = new_id
        copied["title"] = title
        copied["updated_at"] = _now_iso()
        copied["created_at"] = copied.get("created_at") or _now_iso()
        atomic_write_text(
            dest / f"{new_id}.json",
            json.dumps(copied, indent=2, ensure_ascii=False) + "\n",
        )
        new_order.append(new_id)
    _write_folder_meta(
        dest,
        {
            "id": format_folder_id(fmt),
            "type": FORMAT_FOLDER_TYPE,
            "format": fmt,
            "title": FORMAT_TITLES[fmt],
            "order": new_order,
        },
    )
    _ensure_role_scenes(dest, fmt)


def create_format_folder(
    project_slug: str,
    fmt: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Create an optional format folder by copying current Default role bodies."""
    if fmt not in OPTIONAL_FORMATS:
        raise ValueError("Format must be html, epub, or print")
    settings = settings or get_settings()
    ensure_front_matter_formats(project_slug, settings=settings)
    root = resolve_project(project_slug, settings)
    dest = root / format_relpath(fmt)
    if dest.is_dir() and (dest / "_folder.json").is_file():
        raise ValueError(f"{FORMAT_TITLES[fmt]} front matter already exists")
    if dest.exists():
        shutil.rmtree(dest)
    src = root / format_relpath(DEFAULT_FORMAT)
    _copy_role_folder(src, dest, fmt)
    return {
        "format": fmt,
        "path": format_relpath(fmt),
        "title": FORMAT_TITLES[fmt],
    }


def delete_format_folder(
    project_slug: str,
    fmt: str,
    *,
    settings: Settings | None = None,
) -> None:
    """Remove an optional format folder so compile falls back to Default."""
    if fmt not in OPTIONAL_FORMATS:
        raise ValueError("Only HTML, EPUB, or Print front matter can be removed")
    settings = settings or get_settings()
    ensure_front_matter_formats(project_slug, settings=settings)
    root = resolve_project(project_slug, settings)
    dest = root / format_relpath(fmt)
    if not dest.is_dir():
        raise FileNotFoundError(f"{FORMAT_TITLES[fmt]} front matter not found")
    shutil.rmtree(dest)


def _rewrite_role_bodies_from_stock(folder: Path) -> None:
    meta = _read_json(folder / "_folder.json")
    for sid in meta.get("order") or []:
        json_path = folder / f"{sid}.json"
        html_path = folder / f"{sid}.html"
        if not json_path.is_file() or not html_path.is_file():
            continue
        sm = _read_json(json_path)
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


def _recopy_roles_from_default(src: Path, dest: Path) -> None:
    src_meta = _read_json(src / "_folder.json")
    dest_meta = _read_json(dest / "_folder.json")
    src_by_role: dict[str, tuple[str, dict[str, Any]]] = {}
    from app.compile.placeholders import strip_scene_header

    for sid in src_meta.get("order") or []:
        json_path = src / f"{sid}.json"
        html_path = src / f"{sid}.html"
        if not json_path.is_file() or not html_path.is_file():
            continue
        sm = _read_json(json_path)
        role = sm.get("epub_role")
        if role not in EPUB_ROLE_KEYS:
            continue
        src_by_role[str(role)] = (
            strip_scene_header(html_path.read_text(encoding="utf-8")),
            sm,
        )
    for sid in dest_meta.get("order") or []:
        json_path = dest / f"{sid}.json"
        html_path = dest / f"{sid}.html"
        if not json_path.is_file() or not html_path.is_file():
            continue
        sm = _read_json(json_path)
        role = sm.get("epub_role")
        if role not in src_by_role:
            continue
        body, src_meta_scene = src_by_role[str(role)]
        title = str(
            sm.get("title")
            or src_meta_scene.get("title")
            or dict(EPUB_FRONT_ROLES).get(str(role), role)
        )
        if body and not body.endswith("\n"):
            body += "\n"
        atomic_write_text(html_path, scene_header(sid, title) + body)
        sm["updated_at"] = _now_iso()
        atomic_write_text(
            json_path, json.dumps(sm, indent=2, ensure_ascii=False) + "\n"
        )


def reset_front_matter_templates(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> None:
    """Restore Default role bodies from stock, then recopy into format overrides."""
    settings = settings or get_settings()
    ensure_front_matter_formats(project_slug, settings=settings)
    root = resolve_project(project_slug, settings)
    default_dir = root / format_relpath(DEFAULT_FORMAT)
    _rewrite_role_bodies_from_stock(default_dir)
    for fmt in OPTIONAL_FORMATS:
        folder = root / format_relpath(fmt)
        if folder.is_dir() and (folder / "_folder.json").is_file():
            _ensure_role_scenes(folder, fmt)
            _recopy_roles_from_default(default_dir, folder)


def reset_epub_role_scenes(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> None:
    """Compatibility wrapper for reset."""
    reset_front_matter_templates(project_slug, settings=settings)


def load_format_role_bodies(
    project_slug: str,
    fmt: str,
    *,
    settings: Settings | None = None,
) -> dict[str, str] | None:
    """Return role bodies for ``fmt``, or None if an optional folder is absent."""
    from app.compile.placeholders import strip_scene_header

    settings = settings or get_settings()
    ensure_front_matter_formats(project_slug, settings=settings)
    if fmt not in FORMAT_KEYS:
        raise ValueError(f"Unknown front matter format: {fmt}")
    root = resolve_project(project_slug, settings)
    folder = root / format_relpath(fmt)
    if fmt != DEFAULT_FORMAT and not (
        folder.is_dir() and (folder / "_folder.json").is_file()
    ):
        return None
    meta = _read_json(folder / "_folder.json")
    out: dict[str, str] = {}
    for sid in meta.get("order") or []:
        json_path = folder / f"{sid}.json"
        html_path = folder / f"{sid}.html"
        if not json_path.is_file() or not html_path.is_file():
            continue
        sm = _read_json(json_path)
        role = sm.get("epub_role")
        if role not in EPUB_ROLE_KEYS:
            continue
        raw = html_path.read_text(encoding="utf-8")
        out[str(role)] = strip_scene_header(raw).strip()
    return out


def resolve_role_bodies(
    project_slug: str,
    fmt: str,
    *,
    settings: Settings | None = None,
) -> dict[str, str]:
    """Use the format folder when present, otherwise Default."""
    if fmt != DEFAULT_FORMAT:
        override = load_format_role_bodies(project_slug, fmt, settings=settings)
        if override is not None:
            return override
    bodies = load_format_role_bodies(project_slug, DEFAULT_FORMAT, settings=settings)
    return bodies or {}


def load_epub_role_bodies(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> dict[str, str]:
    """Return resolved EPUB role bodies (EPUB folder, otherwise Default)."""
    return resolve_role_bodies(project_slug, "epub", settings=settings)


def is_epub_role_scene_meta(meta: dict[str, Any] | None) -> bool:
    if not meta:
        return False
    role = meta.get("epub_role")
    return isinstance(role, str) and role in EPUB_ROLE_KEYS
