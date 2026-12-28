"""Unified trash: scene soft-delete/restore, cascade folder delete, empty."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.config import Settings, get_settings
from app.fs.atomic import atomic_write_text
from app.fs.ops_wal import run_ops_tx
from app.fs.paths import resolve_project
from app.fs.tree import (
    create_node,
    ensure_matter_folders,
    find_break_location,
    find_scene_location,
    load_manuscript_tree,
    write_folder_meta,
    _is_break_meta,
    _read_folder,
)

CATEGORY_LABELS = {
    "character": "Characters",
    "location": "Locations",
    "lore": "Lore",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _trash_dir(root: Path) -> Path:
    path = root / "_trash"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _scene_trash_path(root: Path, scene_id: str) -> Path:
    return _trash_dir(root) / f"{scene_id}.scene.json"


def _break_trash_path(root: Path, break_id: str) -> Path:
    return _trash_dir(root) / f"{break_id}.break.json"


def _append_trash_order(root: Path, item_id: str) -> None:
    meta_path = _trash_dir(root) / "_folder.json"
    if meta_path.is_file():
        meta = _read_folder(meta_path)
    else:
        meta = {"id": "trash-root", "type": "trash", "title": "Trash", "order": []}
    order = list(meta.get("order") or [])
    if item_id not in order:
        order.append(item_id)
        meta["order"] = order
        write_folder_meta(_trash_dir(root), meta)


def _remove_trash_order(root: Path, item_id: str) -> None:
    meta_path = _trash_dir(root) / "_folder.json"
    if not meta_path.is_file():
        return
    meta = _read_folder(meta_path)
    meta["order"] = [x for x in (meta.get("order") or []) if x != item_id]
    write_folder_meta(_trash_dir(root), meta)


def soft_delete_scene(
    project_slug: str,
    scene_id: str,
    *,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    settings = settings or get_settings()

    def _work() -> dict[str, Any]:
        return _soft_delete_scene_body(project_slug, scene_id, settings=settings)

    if not _ops:
        return _work()
    return run_ops_tx(
        project_slug,
        "soft_delete_scene",
        {"scene_id": scene_id},
        _work,
        settings=settings,
    )


def _soft_delete_scene_body(
    project_slug: str,
    scene_id: str,
    *,
    settings: Settings,
) -> dict[str, Any]:
    root = resolve_project(project_slug, settings)
    loc = find_scene_location(project_slug, scene_id)
    if not loc:
        # Already trashed — idempotent
        trash_path = _scene_trash_path(root, scene_id)
        if trash_path.is_file():
            with open(trash_path, encoding="utf-8") as fh:
                payload = json.load(fh)
            meta = payload.get("meta") or {}
            return {
                "id": scene_id,
                "trash_type": "scene",
                "title": meta.get("title") or scene_id,
                "original_parent_title": payload.get("original_parent_title"),
                "deleted_at": payload.get("deleted_at"),
                "trashed": True,
            }
        raise FileNotFoundError(f"Scene not found: {scene_id}")

    html_path: Path = loc["html_path"]
    meta_path: Path = loc["meta_path"]
    html = html_path.read_text(encoding="utf-8")
    meta: dict[str, Any] = {}
    if meta_path.is_file():
        with open(meta_path, encoding="utf-8") as fh:
            meta = json.load(fh)

    from app.fs.epub_matter import is_epub_role_scene_meta, is_format_relpath
    from app.fs import annotations as ann_fs

    if is_epub_role_scene_meta(meta) or is_format_relpath(loc.get("parent_relpath")):
        raise ValueError("Cannot delete front matter role templates")

    ancestry = [
        {k: v for k, v in a.items() if k in ("kind", "title", "id")}
        for a in loc["ancestry"]
    ]
    annotations = ann_fs.read_annotations_bundle(
        project_slug, scene_id, settings=settings
    )
    payload = {
        "trash_type": "scene",
        "original_relpath": str(html_path.relative_to(root)).replace("\\", "/"),
        "ancestry": ancestry,
        "original_parent_title": loc["original_parent_title"],
        "parent_relpath": loc["parent_relpath"],
        "region": loc["region"],
        "deleted_at": _now_iso(),
        "html": html,
        "meta": meta,
        "annotations": annotations,
    }
    trash_path = _scene_trash_path(root, scene_id)
    atomic_write_text(
        trash_path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    )

    # Remove from parent order and delete files
    parent = root / loc["parent_relpath"]
    parent_meta = _read_folder(parent / "_folder.json")
    parent_meta["order"] = [
        x for x in parent_meta.get("order", []) if x != scene_id
    ]
    write_folder_meta(parent, parent_meta)
    html_path.unlink(missing_ok=True)
    meta_path.unlink(missing_ok=True)
    ann_fs.remove_annotations_dir(project_slug, scene_id, settings=settings)

    _append_trash_order(root, scene_id)
    return {
        "id": scene_id,
        "trash_type": "scene",
        "title": meta.get("title") or scene_id,
        "original_parent_title": payload["original_parent_title"],
        "deleted_at": payload["deleted_at"],
        "trashed": True,
    }


def soft_delete_break(
    project_slug: str,
    break_id: str,
    *,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    settings = settings or get_settings()

    def _work() -> dict[str, Any]:
        return _soft_delete_break_body(project_slug, break_id, settings=settings)

    if not _ops:
        return _work()
    return run_ops_tx(
        project_slug,
        "soft_delete_break",
        {"break_id": break_id},
        _work,
        settings=settings,
    )


def _soft_delete_break_body(
    project_slug: str,
    break_id: str,
    *,
    settings: Settings,
) -> dict[str, Any]:
    root = resolve_project(project_slug, settings)
    loc = find_break_location(project_slug, break_id, settings=settings)
    if not loc:
        trash_path = _break_trash_path(root, break_id)
        if trash_path.is_file():
            with open(trash_path, encoding="utf-8") as fh:
                payload = json.load(fh)
            meta = payload.get("meta") or {}
            return {
                "id": break_id,
                "trash_type": "break",
                "title": meta.get("title") or break_id,
                "original_parent_title": payload.get("original_parent_title"),
                "deleted_at": payload.get("deleted_at"),
                "trashed": True,
            }
        raise FileNotFoundError(f"Break not found: {break_id}")

    meta_path: Path = loc["meta_path"]
    meta: dict[str, Any] = {}
    if meta_path.is_file():
        with open(meta_path, encoding="utf-8") as fh:
            meta = json.load(fh)

    ancestry = [
        {k: v for k, v in a.items() if k in ("kind", "title", "id")}
        for a in loc["ancestry"]
    ]
    payload = {
        "trash_type": "break",
        "original_relpath": str(meta_path.relative_to(root)).replace("\\", "/"),
        "ancestry": ancestry,
        "original_parent_title": loc["original_parent_title"],
        "parent_relpath": loc["parent_relpath"],
        "region": loc["region"],
        "deleted_at": _now_iso(),
        "meta": meta,
    }
    trash_path = _break_trash_path(root, break_id)
    atomic_write_text(
        trash_path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    )

    parent = root / loc["parent_relpath"]
    parent_meta = _read_folder(parent / "_folder.json")
    parent_meta["order"] = [
        x for x in parent_meta.get("order", []) if x != break_id
    ]
    write_folder_meta(parent, parent_meta)
    meta_path.unlink(missing_ok=True)

    _append_trash_order(root, break_id)
    return {
        "id": break_id,
        "trash_type": "break",
        "title": meta.get("title") or break_id,
        "original_parent_title": payload["original_parent_title"],
        "deleted_at": payload["deleted_at"],
        "trashed": True,
    }


def restore_break(
    project_slug: str,
    break_id: str,
    *,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    settings = settings or get_settings()

    def _work() -> dict[str, Any]:
        return _restore_break_body(project_slug, break_id, settings=settings)

    if not _ops:
        return _work()
    return run_ops_tx(
        project_slug,
        "restore_break",
        {"break_id": break_id},
        _work,
        settings=settings,
    )


def _restore_break_body(
    project_slug: str,
    break_id: str,
    *,
    settings: Settings,
) -> dict[str, Any]:
    root = resolve_project(project_slug, settings)
    trash_path = _break_trash_path(root, break_id)
    if not trash_path.is_file():
        raise FileNotFoundError(f"Trashed break not found: {break_id}")

    with open(trash_path, encoding="utf-8") as fh:
        payload = json.load(fh)

    parent_relpath = _ensure_ancestry_parents(project_slug, payload)
    parent = root / parent_relpath
    meta_path = parent / f"{break_id}.json"
    if meta_path.exists() or (parent / f"{break_id}.html").exists():
        trash_path.unlink(missing_ok=True)
        _remove_trash_order(root, break_id)
        meta = payload.get("meta") or {"id": break_id, "type": "break", "title": "Major Break"}
        return {
            "id": break_id,
            "title": meta.get("title", break_id),
            "parent_relpath": parent_relpath,
            "meta": meta,
        }

    meta = payload.get("meta") or {
        "id": break_id,
        "type": "break",
        "title": "Major Break",
    }
    meta["type"] = "break"
    meta["id"] = break_id
    atomic_write_text(
        meta_path, json.dumps(meta, indent=2, ensure_ascii=False) + "\n"
    )

    parent_meta = _read_folder(parent / "_folder.json")
    order = list(parent_meta.get("order") or [])
    if break_id not in order:
        order.append(break_id)
        parent_meta["order"] = order
        write_folder_meta(parent, parent_meta)

    trash_path.unlink(missing_ok=True)
    _remove_trash_order(root, break_id)
    return {
        "id": break_id,
        "title": meta.get("title", break_id),
        "parent_relpath": parent_relpath,
        "meta": meta,
    }


def _ensure_ancestry_parents(
    project_slug: str,
    payload: dict[str, Any],
) -> str:
    """Ensure parent folders exist for restore; return parent_relpath."""
    region = payload.get("region") or "manuscript"
    ancestry = payload.get("ancestry") or []
    stored_parent = payload.get("parent_relpath")
    root = resolve_project(project_slug)

    if region in ("front_matter", "back_matter"):
        ensure_matter_folders(project_slug)
        rel = (
            "front_matter/default"
            if region == "front_matter"
            else "back_matter/default"
        )
        return rel

    # Manuscript: ancestry [section, chapter]
    if stored_parent:
        candidate = root / stored_parent
        if candidate.is_dir() and (candidate / "_folder.json").is_file():
            return stored_parent

    section_info = next((a for a in ancestry if a.get("kind") == "section"), None)
    chapter_info = next((a for a in ancestry if a.get("kind") == "chapter"), None)
    if not section_info or not chapter_info:
        raise ValueError("Scene trash payload missing manuscript ancestry")

    tree = load_manuscript_tree(project_slug)
    section_id: Optional[str] = section_info.get("id")
    section_title = section_info.get("title") or "Restored Section"
    chapter_title = chapter_info.get("title") or "Restored Chapter"

    # Prefer existing id, else match by title, else create
    section_node = None
    if section_id:
        section_node = next(
            (
                s
                for s in tree.root.children
                if getattr(s, "id", None) == section_id
            ),
            None,
        )
    if section_node is None:
        section_node = next(
            (
                s
                for s in tree.root.children
                if getattr(s, "title", None) == section_title
            ),
            None,
        )
    if section_node is None:
        created = create_node(
            project_slug,
            kind="section",
            parent_relpath="manuscript",
            title=section_title,
            _ops=False,
        )
        section_id = created["node"]["id"]
    else:
        section_id = section_node.id

    section_path = f"manuscript/{section_id}"
    section_dir = root / section_path
    section_meta = _read_folder(section_dir / "_folder.json")

    chapter_id: Optional[str] = chapter_info.get("id")
    chapter_exists = False
    if chapter_id and chapter_id in section_meta.get("order", []):
        if (section_dir / chapter_id).is_dir():
            chapter_exists = True
    if not chapter_exists:
        # Match by title among existing chapters
        for cid in section_meta.get("order", []):
            cdir = section_dir / cid
            if not cdir.is_dir():
                continue
            cmeta = _read_folder(cdir / "_folder.json")
            if cmeta.get("title") == chapter_title:
                chapter_id = cid
                chapter_exists = True
                break
    if not chapter_exists:
        created_ch = create_node(
            project_slug,
            kind="chapter",
            parent_relpath=section_path,
            title=chapter_title,
            _ops=False,
        )
        chapter_id = created_ch["node"]["id"]

    return f"{section_path}/{chapter_id}"


def restore_scene(
    project_slug: str,
    scene_id: str,
    *,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    settings = settings or get_settings()

    def _work() -> dict[str, Any]:
        return _restore_scene_body(project_slug, scene_id, settings=settings)

    if not _ops:
        return _work()
    return run_ops_tx(
        project_slug,
        "restore_scene",
        {"scene_id": scene_id},
        _work,
        settings=settings,
    )


def _restore_scene_body(
    project_slug: str,
    scene_id: str,
    *,
    settings: Settings,
) -> dict[str, Any]:
    root = resolve_project(project_slug, settings)
    trash_path = _scene_trash_path(root, scene_id)
    if not trash_path.is_file():
        raise FileNotFoundError(f"Trashed scene not found: {scene_id}")

    with open(trash_path, encoding="utf-8") as fh:
        payload = json.load(fh)

    parent_relpath = _ensure_ancestry_parents(project_slug, payload)
    parent = root / parent_relpath
    html_path = parent / f"{scene_id}.html"
    meta_path = parent / f"{scene_id}.json"
    if html_path.exists() or meta_path.exists():
        # Idempotent: already restored
        trash_path.unlink(missing_ok=True)
        _remove_trash_order(root, scene_id)
        meta = payload.get("meta") or {"id": scene_id, "title": "Restored Scene"}
        return {
            "id": scene_id,
            "title": meta.get("title", scene_id),
            "parent_relpath": parent_relpath,
            "meta": meta,
        }

    html = payload.get("html") or "<p></p>\n"
    meta = payload.get("meta") or {"id": scene_id, "title": "Restored Scene"}
    atomic_write_text(html_path, html if html.endswith("\n") else html + "\n")
    atomic_write_text(
        meta_path, json.dumps(meta, indent=2, ensure_ascii=False) + "\n"
    )

    from app.fs import annotations as ann_fs

    ann_fs.write_annotations_bundle(
        project_slug,
        scene_id,
        list(payload.get("annotations") or []),
        settings=settings,
    )

    parent_meta = _read_folder(parent / "_folder.json")
    order = list(parent_meta.get("order") or [])
    if scene_id not in order:
        order.append(scene_id)
        parent_meta["order"] = order
        write_folder_meta(parent, parent_meta)

    trash_path.unlink(missing_ok=True)
    _remove_trash_order(root, scene_id)
    return {
        "id": scene_id,
        "title": meta.get("title", scene_id),
        "parent_relpath": parent_relpath,
        "meta": meta,
    }


def soft_delete_chapter(
    project_slug: str,
    section_id: str,
    chapter_id: str,
    *,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    """Trash all scenes in a chapter, then remove the chapter folder."""
    settings = settings or get_settings()

    def _work() -> dict[str, Any]:
        return _soft_delete_chapter_body(
            project_slug, section_id, chapter_id, settings=settings
        )

    if not _ops:
        return _work()
    return run_ops_tx(
        project_slug,
        "soft_delete_chapter",
        {"section_id": section_id, "chapter_id": chapter_id},
        _work,
        settings=settings,
    )


def _soft_delete_chapter_body(
    project_slug: str,
    section_id: str,
    chapter_id: str,
    *,
    settings: Settings,
) -> dict[str, Any]:
    root = resolve_project(project_slug, settings)
    chapter_path = f"manuscript/{section_id}/{chapter_id}"
    chapter_dir = root / chapter_path
    if not chapter_dir.is_dir():
        return {"trashed_scenes": [], "removed_chapter_id": chapter_id}
    meta = _read_folder(chapter_dir / "_folder.json")
    child_ids = list(meta.get("order") or [])
    trashed = []
    for cid in child_ids:
        html_path = chapter_dir / f"{cid}.html"
        meta_path = chapter_dir / f"{cid}.json"
        if html_path.is_file():
            trashed.append(
                soft_delete_scene(
                    project_slug, cid, settings=settings, _ops=False
                )
            )
            continue
        if meta_path.is_file():
            try:
                leaf = json.loads(meta_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                leaf = {}
            if _is_break_meta(leaf):
                trashed.append(
                    soft_delete_break(
                        project_slug, cid, settings=settings, _ops=False
                    )
                )

    section_dir = root / f"manuscript/{section_id}"
    section_meta = _read_folder(section_dir / "_folder.json")
    section_meta["order"] = [
        x for x in section_meta.get("order", []) if x != chapter_id
    ]
    write_folder_meta(section_dir, section_meta)
    shutil.rmtree(chapter_dir)
    return {"trashed_scenes": trashed, "removed_chapter_id": chapter_id}


def soft_delete_section(
    project_slug: str,
    section_id: str,
    *,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    """Trash all descendant scenes, then remove the section (and chapters)."""
    settings = settings or get_settings()

    def _work() -> dict[str, Any]:
        return _soft_delete_section_body(
            project_slug, section_id, settings=settings
        )

    if not _ops:
        return _work()
    return run_ops_tx(
        project_slug,
        "soft_delete_section",
        {"section_id": section_id},
        _work,
        settings=settings,
    )


def _soft_delete_section_body(
    project_slug: str,
    section_id: str,
    *,
    settings: Settings,
) -> dict[str, Any]:
    root = resolve_project(project_slug, settings)
    section_dir = root / f"manuscript/{section_id}"
    if not section_dir.is_dir():
        return {"trashed_scenes": [], "removed_section_id": section_id}
    section_meta = _read_folder(section_dir / "_folder.json")
    chapter_ids = list(section_meta.get("order") or [])
    all_trashed: list[dict[str, Any]] = []
    for chapter_id in chapter_ids:
        result = soft_delete_chapter(
            project_slug,
            section_id,
            chapter_id,
            settings=settings,
            _ops=False,
        )
        all_trashed.extend(result["trashed_scenes"])

    manuscript = root / "manuscript"
    man_meta = _read_folder(manuscript / "_folder.json")
    man_meta["order"] = [x for x in man_meta.get("order", []) if x != section_id]
    write_folder_meta(manuscript, man_meta)
    if section_dir.is_dir():
        shutil.rmtree(section_dir)
    return {"trashed_scenes": all_trashed, "removed_section_id": section_id}


def list_trash(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    trash = _trash_dir(root)
    items: list[dict[str, Any]] = []

    for path in trash.glob("*.scene.json"):
        try:
            with open(path, encoding="utf-8") as fh:
                payload = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        meta = payload.get("meta") or {}
        scene_id = path.name[: -len(".scene.json")]
        items.append(
            {
                "id": scene_id,
                "trash_type": "scene",
                "title": meta.get("title") or scene_id,
                "original_parent_title": payload.get("original_parent_title")
                or "Unknown",
                "deleted_at": payload.get("deleted_at"),
                "ancestry": payload.get("ancestry") or [],
            }
        )

    for path in trash.glob("*.break.json"):
        try:
            with open(path, encoding="utf-8") as fh:
                payload = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        meta = payload.get("meta") or {}
        break_id = path.name[: -len(".break.json")]
        items.append(
            {
                "id": break_id,
                "trash_type": "break",
                "title": meta.get("title") or break_id,
                "original_parent_title": payload.get("original_parent_title")
                or "Unknown",
                "deleted_at": payload.get("deleted_at"),
                "ancestry": payload.get("ancestry") or [],
            }
        )

    for path in trash.glob("*.lore.json"):
        try:
            with open(path, encoding="utf-8") as fh:
                payload = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        card = payload.get("card") or {}
        category = card.get("category") or "character"
        items.append(
            {
                "id": card.get("id") or path.name[: -len(".lore.json")],
                "trash_type": "lore_card",
                "title": card.get("name") or "Untitled",
                "original_parent_title": payload.get("original_parent_title")
                or CATEGORY_LABELS.get(category, "Lore"),
                "deleted_at": payload.get("deleted_at"),
                "category": category,
            }
        )

    for path in trash.glob("*.image.json"):
        try:
            with open(path, encoding="utf-8") as fh:
                payload = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        token = payload.get("id") or path.name[: -len(".image.json")]
        name = payload.get("name") or token
        items.append(
            {
                "id": token,
                "trash_type": "image",
                "title": name,
                "original_parent_title": payload.get("original_parent_title")
                or "Images",
                "deleted_at": payload.get("deleted_at"),
                "name": name,
            }
        )

    for path in trash.glob("*.rights.json"):
        try:
            with open(path, encoding="utf-8") as fh:
                payload = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        token = payload.get("id") or path.name[: -len(".rights.json")]
        name = payload.get("name") or token
        items.append(
            {
                "id": token,
                "trash_type": "rights",
                "title": name,
                "original_parent_title": payload.get("original_parent_title")
                or "Rights & Permissions",
                "deleted_at": payload.get("deleted_at"),
                "name": name,
            }
        )

    items.sort(key=lambda x: x.get("deleted_at") or "", reverse=True)
    return items


def get_trash_item(
    project_slug: str,
    item_id: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Return a trash item for preview. Scenes include ``body_html``.

    Lore/image items raise ``FileNotFoundError`` (preview is scene/break focused).
    """
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    trash = _trash_dir(root)

    scene_path = trash / f"{item_id}.scene.json"
    if scene_path.is_file():
        with open(scene_path, encoding="utf-8") as fh:
            payload = json.load(fh)
        meta = payload.get("meta") or {}
        return {
            "id": item_id,
            "trash_type": "scene",
            "title": meta.get("title") or item_id,
            "deleted_at": payload.get("deleted_at"),
            "original_parent_title": payload.get("original_parent_title") or "Unknown",
            "body_html": payload.get("html") or "",
            "meta": meta,
        }

    break_path = trash / f"{item_id}.break.json"
    if break_path.is_file():
        with open(break_path, encoding="utf-8") as fh:
            payload = json.load(fh)
        meta = payload.get("meta") or {}
        return {
            "id": item_id,
            "trash_type": "break",
            "title": meta.get("title") or item_id,
            "deleted_at": payload.get("deleted_at"),
            "original_parent_title": payload.get("original_parent_title") or "Unknown",
            "meta": meta,
        }

    raise FileNotFoundError(f"Trash item not found: {item_id}")


def empty_trash(
    project_slug: str,
    *,
    confirm: bool = False,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    if not confirm:
        raise ValueError("Empty trash requires confirm=true")
    settings = settings or get_settings()

    def _work() -> dict[str, Any]:
        from app.fs import assets as assets_fs
        from app.fs import rights as rights_fs

        root = resolve_project(project_slug, settings)
        trash = _trash_dir(root)
        removed = 0
        for path in trash.iterdir():
            if path.name == "_folder.json":
                continue
            if path.is_file():
                path.unlink()
                removed += 1
        removed += assets_fs.purge_trashed_image_binaries(root)
        removed += rights_fs.purge_trashed_rights_binaries(root)
        write_folder_meta(
            trash,
            {"id": "trash-root", "type": "trash", "title": "Trash", "order": []},
        )
        return {"removed": removed}

    if not _ops:
        return _work()
    return run_ops_tx(
        project_slug, "empty_trash", {}, _work, settings=settings
    )


def enhance_lore_soft_delete_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Ensure lore trash payloads expose original_parent_title for binder grouping."""
    card = payload.get("card") or {}
    category = card.get("category") or "character"
    if "original_parent_title" not in payload:
        payload["original_parent_title"] = CATEGORY_LABELS.get(category, "Lore")
    return payload
