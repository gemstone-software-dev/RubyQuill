"""Load and mutate the manuscript binder tree via `_folder.json` files."""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional

from app.config import Settings, get_settings
from app.fs.atomic import atomic_write_text
from app.fs.metrics import compute_metrics
from app.fs.ops_wal import run_ops_tx
from app.fs.paths import resolve_project
from app.uuid7 import uuid7_str

_HEADER_RE = re.compile(
    r'<!--\s*rq:scene\s+id="([^"]+)"\s+title="([^"]*)"\s+meta="([^"]+)"\s*-->',
    re.I,
)


FolderType = Literal[
    "manuscript",
    "section",
    "chapter",
    "trash",
    "front_matter",
    "back_matter",
    "front_matter_epub",
    "front_matter_format",
]
NodeKind = Literal["section", "chapter", "scene", "break"]
MatterKind = Literal["front_matter", "back_matter"]

_DEFAULT_TITLES: dict[NodeKind, str] = {
    "section": "New Section",
    "chapter": "New Chapter",
    "scene": "New Scene",
    "break": "Major Break",
}

_SCENE_PARENT_TYPES = frozenset({"chapter", "front_matter", "back_matter"})
_BREAK_PARENT_TYPES = _SCENE_PARENT_TYPES
_FORMAT_PARENT_TYPES = frozenset({"front_matter_format", "front_matter_epub"})
_MATTER_RELpaths = {
    "front_matter": "front_matter/default",
    "back_matter": "back_matter/default",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class SceneNode:
    id: str
    title: str
    status: str
    path: str
    meta_path: str
    word_count: int = 0
    character_count: int = 0
    epub_role: str | None = None


@dataclass
class BreakNode:
    """Binder major scene break — JSON sidecar only, no HTML body."""

    id: str
    title: str
    meta_path: str


@dataclass
class FolderNode:
    id: str
    type: FolderType
    title: str
    path: str
    meta: dict[str, Any] = field(default_factory=dict)
    children: list[FolderNode | SceneNode | BreakNode] = field(default_factory=list)


@dataclass
class ManuscriptTree:
    project_slug: str
    root: FolderNode

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_slug": self.project_slug,
            "tree": _node_to_dict(self.root),
        }


def load_manuscript_tree(project_slug: str) -> ManuscriptTree:
    root_path = resolve_project(project_slug)
    manuscript = root_path / "manuscript"
    root_meta = _read_folder(manuscript / "_folder.json")
    root = FolderNode(
        id=root_meta.get("id", "manuscript-root"),
        type="manuscript",
        title=root_meta.get("title", "Manuscript"),
        path=str(manuscript),
        meta=root_meta,
        children=_load_sections(manuscript, root_meta.get("order", [])),
    )
    return ManuscriptTree(project_slug=project_slug, root=root)


def write_folder_meta(folder_dir: Path, meta: dict[str, Any]) -> None:
    path = folder_dir / "_folder.json"
    atomic_write_text(path, json.dumps(meta, indent=2, ensure_ascii=False) + "\n")


def reorder_children(folder_dir: Path, order: list[str]) -> dict[str, Any]:
    meta = _read_folder(folder_dir / "_folder.json")
    existing = set(meta.get("order", []))
    if set(order) != existing:
        raise ValueError("order must be a permutation of existing children")
    meta["order"] = order
    write_folder_meta(folder_dir, meta)
    return meta


def update_folder_meta(
    folder_dir: Path,
    *,
    title: str | None = None,
    header_image: str | None | object = ...,
    subtitle: str | None | object = ...,
    epigraph_quote: str | None | object = ...,
    epigraph_attribution: str | None | object = ...,
) -> dict[str, Any]:
    """Update folder fields.

    Pass ``header_image`` / ``subtitle`` / ``epigraph_*`` explicitly (incl. None
    to clear). ``header_image`` is chapter-only.
    """
    meta = _read_folder(folder_dir / "_folder.json")
    folder_type = meta.get("type")
    if title is not None:
        cleaned = title.strip()
        if not cleaned:
            raise ValueError("title must not be empty")
        meta["title"] = cleaned
    if header_image is not ...:
        if folder_type == "section":
            raise ValueError("header_image is not supported on sections")
        meta["header_image"] = header_image
    if subtitle is not ...:
        meta["subtitle"] = subtitle
    if epigraph_quote is not ...:
        meta["epigraph_quote"] = epigraph_quote
    if epigraph_attribution is not ...:
        meta["epigraph_attribution"] = epigraph_attribution
    write_folder_meta(folder_dir, meta)
    return meta


def update_folder_title(folder_dir: Path, title: str) -> dict[str, Any]:
    meta = _read_folder(folder_dir / "_folder.json")
    cleaned = title.strip()
    if not cleaned:
        raise ValueError("title must not be empty")
    meta["title"] = cleaned
    write_folder_meta(folder_dir, meta)
    return meta


def _insert_after(order: list[str], new_id: str, after_id: str | None) -> list[str]:
    if after_id is None:
        return [*order, new_id]
    if after_id not in order:
        raise ValueError(f"after_id not in parent order: {after_id}")
    idx = order.index(after_id) + 1
    return [*order[:idx], new_id, *order[idx:]]


def create_node(
    project_slug: str,
    *,
    kind: NodeKind,
    parent_relpath: str,
    after_id: str | None = None,
    title: str | None = None,
    new_id: str | None = None,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    """Create a section, chapter, scene, or break under ``parent_relpath``.

    Inserts the new id into the parent's ``order`` immediately after ``after_id``,
    or appends when ``after_id`` is None. Returns ``{node, parent_order}``.
    """
    settings = settings or get_settings()
    allocated_id = new_id or uuid7_str()
    cleaned_title = (title or _DEFAULT_TITLES[kind]).strip()
    if not cleaned_title:
        raise ValueError("title must not be empty")

    def _work() -> dict[str, Any]:
        return _create_node_body(
            project_slug,
            kind=kind,
            parent_relpath=parent_relpath,
            after_id=after_id,
            title=cleaned_title,
            new_id=allocated_id,
            settings=settings,
        )

    if not _ops:
        return _work()
    return run_ops_tx(
        project_slug,
        "create_node",
        {
            "kind": kind,
            "parent_relpath": parent_relpath,
            "after_id": after_id,
            "new_id": allocated_id,
            "title": cleaned_title,
        },
        _work,
        settings=settings,
    )


def _create_node_body(
    project_slug: str,
    *,
    kind: NodeKind,
    parent_relpath: str,
    after_id: str | None,
    title: str,
    new_id: str,
    settings: Settings,
) -> dict[str, Any]:
    root = resolve_project(project_slug, settings).resolve()
    parent = (root / parent_relpath).resolve()
    if not str(parent).startswith(str(root)):
        raise ValueError("Invalid folder path")
    if not parent.is_dir():
        raise FileNotFoundError(f"Parent folder not found: {parent_relpath}")

    parent_meta_path = parent / "_folder.json"
    parent_meta = _read_folder(parent_meta_path)
    parent_type = parent_meta.get("type")
    if kind == "section":
        if parent_type != "manuscript":
            raise ValueError(
                f"Cannot create section under {parent_type!r}; expected 'manuscript'"
            )
    elif kind == "chapter":
        if parent_type != "section":
            raise ValueError(
                f"Cannot create chapter under {parent_type!r}; expected 'section'"
            )
    elif kind == "break":
        if parent_type in _FORMAT_PARENT_TYPES:
            raise ValueError(
                "Cannot create breaks under front matter format folders; role templates are fixed"
            )
        if parent_type not in _BREAK_PARENT_TYPES:
            raise ValueError(
                f"Cannot create break under {parent_type!r}; "
                "expected chapter, front_matter, or back_matter"
            )
    elif parent_type in _FORMAT_PARENT_TYPES:
        raise ValueError(
            "Cannot create scenes under front matter format folders; role templates are fixed"
        )
    elif parent_type not in _SCENE_PARENT_TYPES:
        raise ValueError(
            f"Cannot create scene under {parent_type!r}; "
            "expected chapter, front_matter, or back_matter"
        )

    cleaned_title = title
    order = list(parent_meta.get("order", []))
    if new_id in order:
        # Idempotent resume: already linked
        if kind == "scene":
            html_path = parent / f"{new_id}.html"
            meta_path = parent / f"{new_id}.json"
            word_count = 0
            character_count = 0
            if meta_path.is_file():
                existing = json.loads(meta_path.read_text(encoding="utf-8"))
                word_count = int(existing.get("word_count") or 0)
                character_count = int(existing.get("character_count") or 0)
            return {
                "node": {
                    "id": new_id,
                    "type": "scene",
                    "title": cleaned_title,
                    "status": "draft",
                    "path": str(html_path),
                    "meta_path": str(meta_path),
                    "word_count": word_count,
                    "character_count": character_count,
                },
                "parent_order": order,
            }
        if kind == "break":
            meta_path = parent / f"{new_id}.json"
            existing_title = cleaned_title
            if meta_path.is_file():
                existing = json.loads(meta_path.read_text(encoding="utf-8"))
                existing_title = str(existing.get("title") or cleaned_title)
            return {
                "node": {
                    "id": new_id,
                    "type": "break",
                    "title": existing_title,
                    "meta_path": str(meta_path),
                },
                "parent_order": order,
            }
        node_dir = parent / new_id
        meta = _read_folder(node_dir / "_folder.json") if node_dir.is_dir() else {}
        return {
            "node": {
                "id": new_id,
                "type": kind,
                "title": meta.get("title", cleaned_title),
                "path": str(node_dir),
                "meta": meta,
                "children": [],
            },
            "parent_order": order,
        }
    new_order = _insert_after(order, new_id, after_id)

    if kind == "section":
        section_dir = parent / new_id
        section_dir.mkdir(parents=False, exist_ok=True)
        meta = {
            "id": new_id,
            "type": "section",
            "title": cleaned_title,
            "subtitle": None,
            "epigraph_quote": None,
            "epigraph_attribution": None,
            "order": [],
        }
        if not (section_dir / "_folder.json").is_file():
            write_folder_meta(section_dir, meta)
        else:
            meta = _read_folder(section_dir / "_folder.json")
        node = {
            "id": new_id,
            "type": "section",
            "title": meta.get("title", cleaned_title),
            "path": str(section_dir),
            "meta": meta,
            "children": [],
        }
    elif kind == "chapter":
        chapter_dir = parent / new_id
        chapter_dir.mkdir(parents=False, exist_ok=True)
        meta = {
            "id": new_id,
            "type": "chapter",
            "title": cleaned_title,
            "subtitle": None,
            "number_display": "both",
            "header_image": None,
            "epigraph_quote": None,
            "epigraph_attribution": None,
            "drop_cap": None,
            "order": [],
        }
        if not (chapter_dir / "_folder.json").is_file():
            write_folder_meta(chapter_dir, meta)
        else:
            meta = _read_folder(chapter_dir / "_folder.json")
        node = {
            "id": new_id,
            "type": "chapter",
            "title": meta.get("title", cleaned_title),
            "path": str(chapter_dir),
            "meta": meta,
            "children": [],
        }
    elif kind == "break":
        meta_path = parent / f"{new_id}.json"
        break_meta = {
            "id": new_id,
            "type": "break",
            "title": cleaned_title,
            "created_at": _now_iso(),
            "updated_at": _now_iso(),
        }
        if not meta_path.is_file():
            atomic_write_text(
                meta_path, json.dumps(break_meta, indent=2, ensure_ascii=False) + "\n"
            )
        else:
            existing = json.loads(meta_path.read_text(encoding="utf-8"))
            break_meta = {
                **break_meta,
                **existing,
                "type": "break",
                "title": existing.get("title") or cleaned_title,
            }
        node = {
            "id": new_id,
            "type": "break",
            "title": break_meta.get("title", cleaned_title),
            "meta_path": str(meta_path),
        }
    else:
        meta_name = f"{new_id}.json"
        html_path = parent / f"{new_id}.html"
        meta_path = parent / meta_name
        scene_html = (
            f'<!-- rq:scene id="{new_id}" title="{cleaned_title}" meta="{meta_name}" -->\n'
            f"<p></p>\n"
        )
        if not html_path.is_file():
            atomic_write_text(html_path, scene_html)
        scene_meta = {
            "id": new_id,
            "title": cleaned_title,
            "status": "draft",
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
        if not meta_path.is_file():
            atomic_write_text(
                meta_path, json.dumps(scene_meta, indent=2, ensure_ascii=False) + "\n"
            )
        node = {
            "id": new_id,
            "type": "scene",
            "title": cleaned_title,
            "status": "draft",
            "path": str(html_path),
            "meta_path": str(meta_path),
            "word_count": 0,
            "character_count": 0,
        }

    parent_meta["order"] = new_order
    write_folder_meta(parent, parent_meta)
    return {"node": node, "parent_order": new_order}


def move_node(
    project_slug: str,
    *,
    kind: NodeKind,
    node_id: str,
    from_parent_relpath: str,
    to_parent_relpath: str,
    after_id: str | None = None,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    """Move a node between parents (or reorder within the same parent via after_id)."""
    settings = settings or get_settings()

    def _work() -> dict[str, Any]:
        return _move_node_body(
            project_slug,
            kind=kind,
            node_id=node_id,
            from_parent_relpath=from_parent_relpath,
            to_parent_relpath=to_parent_relpath,
            after_id=after_id,
            settings=settings,
        )

    if not _ops:
        return _work()
    return run_ops_tx(
        project_slug,
        "move_node",
        {
            "kind": kind,
            "id": node_id,
            "from_parent_relpath": from_parent_relpath,
            "to_parent_relpath": to_parent_relpath,
            "after_id": after_id,
        },
        _work,
        settings=settings,
    )


def _move_node_body(
    project_slug: str,
    *,
    kind: NodeKind,
    node_id: str,
    from_parent_relpath: str,
    to_parent_relpath: str,
    after_id: str | None,
    settings: Settings,
) -> dict[str, Any]:
    root = resolve_project(project_slug, settings).resolve()
    from_parent = (root / from_parent_relpath).resolve()
    to_parent = (root / to_parent_relpath).resolve()
    for folder, label in ((from_parent, from_parent_relpath), (to_parent, to_parent_relpath)):
        if not str(folder).startswith(str(root)):
            raise ValueError(f"Invalid folder path: {label}")
        if not folder.is_dir():
            raise FileNotFoundError(f"Parent folder not found: {label}")

    from_meta = _read_folder(from_parent / "_folder.json")
    to_meta = _read_folder(to_parent / "_folder.json")
    from_type = from_meta.get("type")
    to_type = to_meta.get("type")

    if kind == "section":
        if from_type != "manuscript" or to_type != "manuscript":
            raise ValueError("Sections can only move under manuscript")
    elif kind == "chapter":
        if from_type != "section" or to_type != "section":
            raise ValueError("Chapters can only move under sections")
    elif kind == "scene":
        if from_type in _FORMAT_PARENT_TYPES or to_type in _FORMAT_PARENT_TYPES:
            raise ValueError("Front matter role scenes cannot be moved")
        if from_type not in _SCENE_PARENT_TYPES or to_type not in _SCENE_PARENT_TYPES:
            raise ValueError("Scenes can only move under chapter or matter folders")
    elif kind == "break":
        if from_type in _FORMAT_PARENT_TYPES or to_type in _FORMAT_PARENT_TYPES:
            raise ValueError("Front matter format folders cannot host breaks")
        if from_type not in _BREAK_PARENT_TYPES or to_type not in _BREAK_PARENT_TYPES:
            raise ValueError("Breaks can only move under chapter or matter folders")
    else:
        raise ValueError(f"Unknown kind: {kind}")

    from_order = list(from_meta.get("order", []))
    if node_id not in from_order:
        raise ValueError(f"{kind} {node_id} not in source parent order")

    same_parent = from_parent == to_parent
    if same_parent:
        without = [x for x in from_order if x != node_id]
        new_order = _insert_after(without, node_id, after_id)
        from_meta["order"] = new_order
        write_folder_meta(from_parent, from_meta)
        return {
            "kind": kind,
            "id": node_id,
            "from_parent_order": new_order,
            "to_parent_order": new_order,
            "from_parent_relpath": from_parent_relpath,
            "to_parent_relpath": to_parent_relpath,
        }

    # Cross-parent: relocate files then update orders
    if kind == "scene":
        src_html = from_parent / f"{node_id}.html"
        src_meta = from_parent / f"{node_id}.json"
        if not src_html.is_file():
            raise FileNotFoundError(f"Scene not found: {node_id}")
        if src_meta.is_file():
            from app.fs.epub_matter import is_epub_role_scene_meta

            try:
                scene_meta = json.loads(src_meta.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                scene_meta = {}
            if is_epub_role_scene_meta(scene_meta):
                raise ValueError("Front matter role scenes cannot be moved")
        dest_html = to_parent / f"{node_id}.html"
        dest_meta = to_parent / f"{node_id}.json"
        src_ann = from_parent / f"{node_id}.annotations"
        dest_ann = to_parent / f"{node_id}.annotations"
        if dest_html.exists() or dest_meta.exists():
            raise FileExistsError(f"Scene already exists in destination: {node_id}")
        if dest_ann.exists():
            raise FileExistsError(
                f"Scene annotations already exist in destination: {node_id}"
            )
        shutil.move(str(src_html), str(dest_html))
        if src_meta.is_file():
            shutil.move(str(src_meta), str(dest_meta))
        if src_ann.is_dir():
            shutil.move(str(src_ann), str(dest_ann))
    elif kind == "break":
        src_meta = from_parent / f"{node_id}.json"
        if not src_meta.is_file():
            raise FileNotFoundError(f"Break not found: {node_id}")
        dest_meta = to_parent / f"{node_id}.json"
        if dest_meta.exists() or (to_parent / f"{node_id}.html").exists():
            raise FileExistsError(f"Break already exists in destination: {node_id}")
        shutil.move(str(src_meta), str(dest_meta))
    else:
        src_dir = from_parent / node_id
        dest_dir = to_parent / node_id
        if not src_dir.is_dir():
            raise FileNotFoundError(f"{kind} folder not found: {node_id}")
        if dest_dir.exists():
            raise FileExistsError(f"{kind} already exists in destination: {node_id}")
        shutil.move(str(src_dir), str(dest_dir))

    from_order = [x for x in from_order if x != node_id]
    from_meta["order"] = from_order
    write_folder_meta(from_parent, from_meta)

    to_order = list(to_meta.get("order", []))
    if node_id in to_order:
        raise ValueError(f"{node_id} already listed in destination order")
    to_order = _insert_after(to_order, node_id, after_id)
    to_meta["order"] = to_order
    write_folder_meta(to_parent, to_meta)

    return {
        "kind": kind,
        "id": node_id,
        "from_parent_order": from_order,
        "to_parent_order": to_order,
        "from_parent_relpath": from_parent_relpath,
        "to_parent_relpath": to_parent_relpath,
    }


def ensure_matter_folders(project_slug: str) -> None:
    """Ensure front/back matter default folders have `_folder.json` (migrate older projects)."""
    root = resolve_project(project_slug)
    specs = (
        (
            root / "front_matter" / "default",
            {
                "id": "front-matter-default",
                "type": "front_matter",
                "title": "Front Matter",
                "order": [],
            },
        ),
        (
            root / "back_matter" / "default",
            {
                "id": "back-matter-default",
                "type": "back_matter",
                "title": "Back Matter",
                "order": [],
            },
        ),
    )
    for folder, default_meta in specs:
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "_folder.json"
        if not meta_path.is_file():
            # Pick up any orphaned scene files into order
            order = sorted(
                p.stem for p in folder.glob("*.html") if (folder / f"{p.stem}.json").is_file()
            )
            meta = {**default_meta, "order": order}
            write_folder_meta(folder, meta)
    from app.fs.epub_matter import ensure_front_matter_formats

    ensure_front_matter_formats(project_slug)


def load_matter_folder(project_slug: str, kind: MatterKind) -> FolderNode:
    ensure_matter_folders(project_slug)
    root = resolve_project(project_slug)
    rel = _MATTER_RELpaths[kind]
    folder = root / rel
    meta = _read_folder(folder / "_folder.json")
    children: list[FolderNode | SceneNode | BreakNode] = list(
        _load_chapter_children(folder, meta.get("order", []))
    )
    if kind == "front_matter":
        from app.fs.epub_matter import (
            FORMAT_FOLDER_TYPE,
            FORMAT_TITLES,
            format_folder_id,
            format_relpath,
            list_present_formats,
        )

        for fmt in list_present_formats(project_slug):
            fmt_dir = root / format_relpath(fmt)
            fmt_meta = _read_folder(fmt_dir / "_folder.json")
            children.append(
                FolderNode(
                    id=fmt_meta.get("id", format_folder_id(fmt)),
                    type=FORMAT_FOLDER_TYPE,  # type: ignore[arg-type]
                    title=fmt_meta.get("title", FORMAT_TITLES[fmt]),
                    path=str(fmt_dir),
                    meta=fmt_meta,
                    children=_load_chapter_children(
                        fmt_dir, fmt_meta.get("order", [])
                    ),
                )
            )
    return FolderNode(
        id=meta.get("id", f"{kind}-default"),
        type=kind,  # type: ignore[arg-type]
        title=meta.get("title", "Front Matter" if kind == "front_matter" else "Back Matter"),
        path=str(folder),
        meta=meta,
        children=children,
    )


def _load_sections(manuscript: Path, order: list[str]) -> list[FolderNode]:
    nodes: list[FolderNode] = []
    for section_id in order:
        section_dir = manuscript / section_id
        if not section_dir.is_dir():
            continue
        meta = _read_folder(section_dir / "_folder.json")
        nodes.append(
            FolderNode(
                id=section_id,
                type="section",
                title=meta.get("title", section_id),
                path=str(section_dir),
                meta=meta,
                children=_load_chapters(section_dir, meta.get("order", [])),
            )
        )
    return nodes


def _load_chapters(section_dir: Path, order: list[str]) -> list[FolderNode]:
    nodes: list[FolderNode] = []
    for chapter_id in order:
        chapter_dir = section_dir / chapter_id
        if not chapter_dir.is_dir():
            continue
        meta = _read_folder(chapter_dir / "_folder.json")
        nodes.append(
            FolderNode(
                id=chapter_id,
                type="chapter",
                title=meta.get("title", chapter_id),
                path=str(chapter_dir),
                meta=meta,
                children=_load_chapter_children(chapter_dir, meta.get("order", [])),
            )
        )
    return nodes


def _is_break_meta(meta: dict[str, Any]) -> bool:
    return meta.get("type") == "break"


def _load_chapter_children(
    chapter_dir: Path, order: list[str]
) -> list[SceneNode | BreakNode]:
    """Load ordered chapter/matter children: scenes (HTML) and major breaks (JSON)."""
    nodes: list[SceneNode | BreakNode] = []
    for child_id in order:
        html_path = chapter_dir / f"{child_id}.html"
        meta_path = chapter_dir / f"{child_id}.json"
        meta: dict[str, Any] = {}
        if meta_path.is_file():
            with open(meta_path, encoding="utf-8") as fh:
                meta = json.load(fh)

        if html_path.is_file():
            title = meta.get("title", child_id) if meta else child_id
            status = meta.get("status", "draft") if meta else "draft"
            epub_role: str | None = None
            role = meta.get("epub_role") if meta else None
            if isinstance(role, str) and role.strip():
                epub_role = role.strip()
            word_count, character_count = _resolve_scene_counts(
                html_path, meta_path, meta
            )
            nodes.append(
                SceneNode(
                    id=child_id,
                    title=title,
                    status=status,
                    path=str(html_path),
                    meta_path=str(meta_path),
                    word_count=word_count,
                    character_count=character_count,
                    epub_role=epub_role,
                )
            )
            continue

        if meta_path.is_file() and _is_break_meta(meta):
            nodes.append(
                BreakNode(
                    id=child_id,
                    title=str(meta.get("title") or "Major Break"),
                    meta_path=str(meta_path),
                )
            )
    return nodes


def _load_scenes(chapter_dir: Path, order: list[str]) -> list[SceneNode]:
    """Backward-compatible scene-only loader."""
    return [n for n in _load_chapter_children(chapter_dir, order) if isinstance(n, SceneNode)]


def _scene_body_html(raw: str) -> str:
    match = _HEADER_RE.search(raw)
    if match:
        return raw[match.end() :].lstrip("\n")
    return raw


def _resolve_scene_counts(
    html_path: Path,
    meta_path: Path,
    meta: dict[str, Any],
) -> tuple[int, int]:
    """Return word/character counts, lazily backfilling sidecar when missing."""
    has_words = "word_count" in meta
    has_chars = "character_count" in meta
    if has_words and has_chars:
        return int(meta.get("word_count") or 0), int(meta.get("character_count") or 0)

    raw = html_path.read_text(encoding="utf-8") if html_path.is_file() else ""
    metrics = compute_metrics(_scene_body_html(raw))
    word_count = metrics["words"]
    character_count = metrics["characters"]
    token_count = metrics["tokens"]

    # Persist only when counts were missing so subsequent opens stay cheap.
    if meta_path.is_file():
        meta = dict(meta)
        meta["word_count"] = word_count
        meta["character_count"] = character_count
        if "token_count" not in meta or not has_words:
            meta["token_count"] = token_count
        atomic_write_text(
            meta_path,
            json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
        )
    return word_count, character_count


def _read_folder(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing folder metadata: {path}")
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if "order" not in data:
        data["order"] = []
    return data


def _node_to_dict(node: FolderNode | SceneNode | BreakNode) -> dict[str, Any]:
    if isinstance(node, SceneNode):
        out: dict[str, Any] = {
            "id": node.id,
            "type": "scene",
            "title": node.title,
            "status": node.status,
            "path": node.path,
            "meta_path": node.meta_path,
            "word_count": node.word_count,
            "character_count": node.character_count,
        }
        if node.epub_role:
            out["epub_role"] = node.epub_role
        return out
    if isinstance(node, BreakNode):
        return {
            "id": node.id,
            "type": "break",
            "title": node.title,
            "meta_path": node.meta_path,
        }
    return {
        "id": node.id,
        "type": node.type,
        "title": node.title,
        "path": node.path,
        "meta": node.meta,
        "children": [_node_to_dict(c) for c in node.children],
    }


def update_break_title(
    project_slug: str,
    break_id: str,
    title: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Rename a binder major break (JSON sidecar only)."""
    settings = settings or get_settings()
    cleaned = title.strip()
    if not cleaned:
        raise ValueError("title must not be empty")
    loc = find_break_location(project_slug, break_id, settings=settings)
    if not loc:
        raise FileNotFoundError(f"Break not found: {break_id}")
    meta_path: Path = loc["meta_path"]
    meta: dict[str, Any] = {}
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["id"] = break_id
    meta["type"] = "break"
    meta["title"] = cleaned
    meta["updated_at"] = _now_iso()
    if "created_at" not in meta:
        meta["created_at"] = meta["updated_at"]
    atomic_write_text(
        meta_path, json.dumps(meta, indent=2, ensure_ascii=False) + "\n"
    )
    return meta


def find_scene_paths(project_slug: str, scene_id: str) -> Optional[tuple[Path, Path]]:
    """Locate a scene's .html and .json paths in manuscript or matter folders."""
    loc = find_scene_location(project_slug, scene_id)
    if not loc:
        return None
    return loc["html_path"], loc["meta_path"]


def find_scene_location(project_slug: str, scene_id: str) -> Optional[dict[str, Any]]:
    """Return scene paths plus ancestry metadata for trash/move operations."""
    root = resolve_project(project_slug)
    tree = load_manuscript_tree(project_slug)
    for section in tree.root.children:
        if not isinstance(section, FolderNode) or section.type != "section":
            continue
        for chapter in section.children:
            if not isinstance(chapter, FolderNode) or chapter.type != "chapter":
                continue
            for scene in chapter.children:
                if not isinstance(scene, SceneNode) or scene.id != scene_id:
                    continue
                return {
                    "html_path": Path(scene.path),
                    "meta_path": Path(scene.meta_path),
                    "parent_relpath": f"manuscript/{section.id}/{chapter.id}",
                    "ancestry": [
                        {"kind": "section", "title": section.title, "id": section.id},
                        {"kind": "chapter", "title": chapter.title, "id": chapter.id},
                    ],
                    "original_parent_title": chapter.title,
                    "region": "manuscript",
                }

    ensure_matter_folders(project_slug)
    from app.fs.epub_matter import FORMAT_TITLES, format_relpath, list_present_formats

    matter_dirs: list[tuple[str, str, str]] = [
        ("front_matter", "front_matter/default", "Front Matter"),
        ("back_matter", "back_matter/default", "Back Matter"),
    ]
    for fmt in list_present_formats(project_slug):
        matter_dirs.append(("front_matter", format_relpath(fmt), FORMAT_TITLES[fmt]))
    for region, rel, default_title in matter_dirs:
        folder = root / rel
        if not (folder / "_folder.json").is_file():
            continue
        meta = _read_folder(folder / "_folder.json")
        title = meta.get("title", default_title)
        for sid in meta.get("order", []):
            if sid != scene_id:
                continue
            html_path = folder / f"{sid}.html"
            meta_path = folder / f"{sid}.json"
            if not html_path.is_file():
                continue
            ancestry: list[dict[str, Any]] = [{"kind": region, "title": title}]
            if rel.startswith("front_matter/variations/"):
                ancestry = [
                    {"kind": "front_matter", "title": "Front Matter"},
                    {"kind": "front_matter_format", "title": title},
                ]
            return {
                "html_path": html_path,
                "meta_path": meta_path,
                "parent_relpath": rel,
                "ancestry": ancestry,
                "original_parent_title": title,
                "region": region,
            }
    return None


def find_break_location(
    project_slug: str,
    break_id: str,
    *,
    settings: Settings | None = None,
) -> Optional[dict[str, Any]]:
    """Return break JSON path plus ancestry for trash/rename operations."""
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    tree = load_manuscript_tree(project_slug)
    for section in tree.root.children:
        if not isinstance(section, FolderNode) or section.type != "section":
            continue
        for chapter in section.children:
            if not isinstance(chapter, FolderNode) or chapter.type != "chapter":
                continue
            for child in chapter.children:
                if not isinstance(child, BreakNode) or child.id != break_id:
                    continue
                return {
                    "meta_path": Path(child.meta_path),
                    "parent_relpath": f"manuscript/{section.id}/{chapter.id}",
                    "ancestry": [
                        {"kind": "section", "title": section.title, "id": section.id},
                        {"kind": "chapter", "title": chapter.title, "id": chapter.id},
                    ],
                    "original_parent_title": chapter.title,
                    "region": "manuscript",
                }

    ensure_matter_folders(project_slug)
    matter_dirs: list[tuple[str, str, str]] = [
        ("front_matter", "front_matter/default", "Front Matter"),
        ("back_matter", "back_matter/default", "Back Matter"),
    ]
    for region, rel, default_title in matter_dirs:
        folder = root / rel
        if not (folder / "_folder.json").is_file():
            continue
        meta = _read_folder(folder / "_folder.json")
        title = meta.get("title", default_title)
        for sid in meta.get("order", []):
            if sid != break_id:
                continue
            meta_path = folder / f"{sid}.json"
            if not meta_path.is_file():
                continue
            try:
                leaf = json.loads(meta_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            if not _is_break_meta(leaf):
                continue
            return {
                "meta_path": meta_path,
                "parent_relpath": rel,
                "ancestry": [{"kind": region, "title": title}],
                "original_parent_title": title,
                "region": region,
            }
    return None


def resolve_folder_relpath(project_slug: str, relpath: str) -> Path:
    root = resolve_project(project_slug).resolve()
    folder = (root / relpath).resolve()
    if not str(folder).startswith(str(root)):
        raise ValueError("Invalid folder path")
    return folder
