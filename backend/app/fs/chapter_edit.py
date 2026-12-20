"""Chapter Edit: stitch a chapter, WAL buffer, and lineage write-back."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

from app.auth import get_current_user
from app.config import Settings, get_settings
from app.fs import annotations as ann_fs
from app.fs import footnotes as fn_fs
from app.fs import lineage as lineage_fs
from app.fs import trash as trash_fs
from app.fs.atomic import atomic_write_text
from app.fs.break_html import rewrite_none_to_spacer
from app.fs.ops_wal import run_ops_tx
from app.fs.paths import resolve_project, wal_dir
from app.fs.restore_points import RestorePointService
from app.fs.scenes import SceneService
from app.fs.tree import (
    BreakNode,
    FolderNode,
    SceneNode,
    _read_folder,
    create_node,
    find_scene_location,
    load_manuscript_tree,
    write_folder_meta,
)
from app.fs.wal import WalService
from app.uuid7 import uuid7_str

_DIVIDER_RE = re.compile(
    r'<div\b([^>]*\brq-scene-divider\b[^>]*)>[\s\S]*?</div>',
    re.IGNORECASE,
)
_ATTR_RE = re.compile(
    r"""\b([a-zA-Z0-9:_-]+)\s*=\s*["']([^"']*)["']""",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def active_session_path(
    project_slug: str, *, settings: Settings | None = None
) -> Path:
    settings = settings or get_settings()
    return wal_dir(project_slug, settings) / "active_chapter_edit.json"


def _chapter_html_path(
    project_slug: str, chapter_id: str, *, settings: Settings
) -> Path:
    return wal_dir(project_slug, settings) / f"chapter_{chapter_id}.html"


def _chapter_wal_path(
    project_slug: str, chapter_id: str, *, settings: Settings
) -> Path:
    return wal_dir(project_slug, settings) / f"chapter_{chapter_id}.ndjson"


def _read_json(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Expected object in {path}")
    return data


def _write_json(path: Path, data: dict[str, Any]) -> None:
    atomic_write_text(
        path, json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    )


def find_chapter(
    project_slug: str, chapter_id: str
) -> tuple[FolderNode, str]:
    tree = load_manuscript_tree(project_slug)
    for section in tree.root.children:
        if not isinstance(section, FolderNode) or section.type != "section":
            continue
        for chapter in section.children:
            if isinstance(chapter, FolderNode) and chapter.id == chapter_id:
                return chapter, f"manuscript/{section.id}/{chapter.id}"
    raise FileNotFoundError(f"Chapter not found: {chapter_id}")


def _divider_html(
    *,
    prev_id: str,
    next_id: str,
    next_title: str,
    break_kind: str,
    major_break_id: str = "",
) -> str:
    hr_kind = "major" if break_kind == "major" else "minor"
    return (
        '<div class="rq-scene-divider"'
        f' data-rq-prev-scene="{escape(prev_id, quote=True)}"'
        f' data-rq-next-scene="{escape(next_id, quote=True)}"'
        f' data-rq-next-title="{escape(next_title, quote=True)}"'
        f' data-rq-break-kind="{escape(break_kind, quote=True)}"'
        f' data-rq-major-break-id="{escape(major_break_id, quote=True)}">'
        f'<hr data-rq-break="{hr_kind}" />'
        "</div>"
    )


def _parse_attrs(raw: str) -> dict[str, str]:
    return {m.group(1): m.group(2) for m in _ATTR_RE.finditer(raw or "")}


def slice_stitched_html(html: str) -> tuple[list[str], list[dict[str, str]]]:
    slices: list[str] = []
    dividers: list[dict[str, str]] = []
    cursor = 0
    for match in _DIVIDER_RE.finditer(html or ""):
        slices.append((html or "")[cursor : match.start()].strip())
        attrs = _parse_attrs(match.group(1))
        dividers.append(
            {
                "prev_scene": attrs.get("data-rq-prev-scene", ""),
                "next_scene": attrs.get("data-rq-next-scene", ""),
                "next_title": attrs.get("data-rq-next-title", ""),
                "break_kind": attrs.get("data-rq-break-kind", "normal") or "normal",
                "major_break_id": attrs.get("data-rq-major-break-id", ""),
            }
        )
        cursor = match.end()
    slices.append((html or "")[cursor:].strip())
    return slices, dividers


def _major_break_for_divider(
    project_slug: str,
    *,
    divider: dict[str, str] | None,
    chapter_dir: Path,
    relpath: str,
    after_id: str | None,
    settings: Settings,
) -> str | None:
    """Reuse a surviving major-break leaf, or create one for a major divider."""
    if not divider or str(divider.get("break_kind") or "") != "major":
        return None
    major_id = str(divider.get("major_break_id") or "")
    if major_id and (chapter_dir / f"{major_id}.json").is_file():
        return major_id
    created = create_node(
        project_slug,
        kind="break",
        parent_relpath=relpath,
        after_id=after_id,
        title="Major Break",
        settings=settings,
        _ops=False,
    )
    return str(created["node"]["id"])


def _scene_ids_in_order(order: list[str], chapter_dir: Path) -> list[str]:
    ids: list[str] = []
    for child_id in order:
        if (chapter_dir / f"{child_id}.html").is_file():
            ids.append(child_id)
    return ids


def _stitch_footnotes(
    bodies: list[str],
) -> tuple[list[str], dict[str, str], dict[str, str]]:
    used: set[str] = set()
    asides: dict[str, str] = {}
    id_map: dict[str, str] = {}
    cleaned: list[str] = []
    for body in bodies:
        text, inner = fn_fs.strip_footnote_container(rewrite_none_to_spacer(body))
        scene_asides = fn_fs.extract_asides(inner)
        scene_ids = fn_fs.collect_footnote_ids(text) | set(scene_asides)
        colliding = scene_ids & used
        rename = fn_fs.allocate_renames(used, colliding)
        if rename:
            text = fn_fs.rename_footnote_ids(text, rename)
            scene_asides = {
                rename.get(fid, fid): fn_fs.rename_footnote_ids(aside, rename)
                for fid, aside in scene_asides.items()
            }
            id_map.update(rename)
        used |= fn_fs.collect_footnote_ids(text) | set(scene_asides)
        asides.update(scene_asides)
        cleaned.append(text)
    return cleaned, asides, id_map


def _project_annotations(
    scene_bodies: list[tuple[str, str]],
    *,
    project_slug: str,
    settings: Settings,
) -> list[dict[str, Any]]:
    """Copy scene annotations and shift ``from``/``to`` into stitched offsets."""
    projected: list[dict[str, Any]] = []
    cursor = 0
    for scene_id, body in scene_bodies:
        plain = _plain(fn_fs.strip_footnote_container(body)[0])
        try:
            anns = ann_fs.list_for_scene(
                project_slug, scene_id, settings=settings
            )
        except FileNotFoundError:
            anns = []
        for ann in anns:
            copy = dict(ann)
            anchor = dict(copy.get("anchor") or {})
            quote = str(anchor.get("quote") or "")
            prefix = str(anchor.get("prefix") or "")
            local = plain.find(quote) if quote else -1
            if local < 0 and quote:
                local = 0
            if local >= 0:
                start = cursor + local
                anchor["from"] = start + 1
                anchor["to"] = start + 1 + max(len(quote), 1)
            else:
                anchor["from"] = int(anchor.get("from") or 1) + cursor
                anchor["to"] = int(anchor.get("to") or 2) + cursor
            if prefix and prefix not in plain:
                anchor["prefix"] = prefix
            copy["anchor"] = anchor
            projected.append(copy)
        cursor += len(plain)
        if plain:
            cursor += 1
    return projected


def active_chapter_scene_ids(
    project_slug: str, *, settings: Settings | None = None
) -> set[str]:
    settings = settings or get_settings()
    path = active_session_path(project_slug, settings=settings)
    if not path.is_file():
        return set()
    try:
        session = _read_json(path)
    except (OSError, ValueError, json.JSONDecodeError):
        return set()
    return {
        str(scene.get("id"))
        for scene in (session.get("scenes") or [])
        if scene.get("id")
    }


def enter_chapter_edit(
    project_slug: str,
    chapter_id: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    existing = resume_chapter_edit(project_slug, settings=settings)
    if existing and existing.get("chapter_id") == chapter_id:
        return existing
    if existing and existing.get("chapter_id") != chapter_id:
        raise ValueError("Another chapter edit session is already active")
    user_id = get_current_user()["id"]
    chapter, relpath = find_chapter(project_slug, chapter_id)
    RestorePointService(settings).create(user_id, project_slug, "save")

    root = resolve_project(project_slug, settings)
    chapter_dir = root / relpath
    meta = _read_folder(chapter_dir / "_folder.json")
    order = list(meta.get("order") or [])
    svc = SceneService(settings)

    parts: list[str] = []
    bodies: list[str] = []
    scene_meta: list[dict[str, Any]] = []
    scene_bodies: list[tuple[str, str]] = []
    pending_major: str | None = None
    first_scene = ""
    last_scene = ""
    prev_scene = ""

    for child in chapter.children:
        if isinstance(child, BreakNode):
            pending_major = child.id
            continue
        if not isinstance(child, SceneNode):
            continue
        doc = svc.load(user_id, project_slug, child.id)
        if not first_scene:
            first_scene = child.id
        if prev_scene:
            kind = "major" if pending_major else "normal"
            parts.append(
                _divider_html(
                    prev_id=prev_scene,
                    next_id=child.id,
                    next_title=child.title or "Scene",
                    break_kind=kind,
                    major_break_id=pending_major or "",
                )
            )
        pending_major = None
        body = doc.body_html or "<p></p>"
        bodies.append(body)
        scene_bodies.append((child.id, body))
        scene_meta.append(
            {
                "id": child.id,
                "title": doc.title,
                "meta": doc.meta,
            }
        )
        prev_scene = child.id
        last_scene = child.id

    if not first_scene:
        raise ValueError("Chapter has no scenes to edit")

    cleaned, asides, id_map = _stitch_footnotes(bodies)
    out_chunks: list[str] = []
    for i, body in enumerate(cleaned):
        if i:
            out_chunks.append(parts[i - 1])
        out_chunks.append(body or "<p></p>")
    stitched = "\n".join(out_chunks)
    stitched = fn_fs.attach_footnotes(stitched, asides)
    annotations = _project_annotations(
        scene_bodies, project_slug=project_slug, settings=settings
    )

    session = {
        "chapter_id": chapter_id,
        "chapter_relpath": relpath,
        "chapter_title": chapter.title,
        "original_order": order,
        "first_scene_id": first_scene,
        "last_scene_id": last_scene,
        "entered_at": _now_iso(),
        "footnote_id_map": id_map,
        "scenes": scene_meta,
    }
    _write_json(active_session_path(project_slug, settings=settings), session)
    atomic_write_text(
        _chapter_html_path(project_slug, chapter_id, settings=settings),
        stitched + "\n",
    )
    wal_path = _chapter_wal_path(project_slug, chapter_id, settings=settings)
    if wal_path.is_file():
        wal_path.unlink()

    recovery = WalService(settings).recovery_payload(
        project_slug, f"chapter_{chapter_id}"
    )
    return {
        "chapter_id": chapter_id,
        "chapter_title": chapter.title,
        "chapter_relpath": relpath,
        "body_html": stitched,
        "original_order": order,
        "first_scene_id": first_scene,
        "last_scene_id": last_scene,
        "scenes": scene_meta,
        "annotations": annotations,
        "footnote_id_map": id_map,
        "recovery_steps": recovery.pending_steps,
        "session": session,
    }


def resume_chapter_edit(
    project_slug: str, *, settings: Settings | None = None
) -> dict[str, Any] | None:
    settings = settings or get_settings()
    path = active_session_path(project_slug, settings=settings)
    if not path.is_file():
        return None
    session = _read_json(path)
    chapter_id = str(session.get("chapter_id") or "")
    if not chapter_id:
        return None
    html_path = _chapter_html_path(project_slug, chapter_id, settings=settings)
    html = html_path.read_text(encoding="utf-8") if html_path.is_file() else "<p></p>"
    recovery = WalService(settings).recovery_payload(
        project_slug, f"chapter_{chapter_id}"
    )
    scene_bodies: list[tuple[str, str]] = []
    user_id = get_current_user()["id"]
    svc = SceneService(settings)
    for scene in session.get("scenes") or []:
        sid = str(scene.get("id") or "")
        if not sid:
            continue
        try:
            doc = svc.load(user_id, project_slug, sid)
            scene_bodies.append((sid, doc.body_html or "<p></p>"))
        except FileNotFoundError:
            continue
    annotations = _project_annotations(
        scene_bodies, project_slug=project_slug, settings=settings
    )
    return {
        "chapter_id": chapter_id,
        "chapter_title": session.get("chapter_title"),
        "chapter_relpath": session.get("chapter_relpath"),
        "body_html": html,
        "original_order": session.get("original_order") or [],
        "first_scene_id": session.get("first_scene_id"),
        "last_scene_id": session.get("last_scene_id"),
        "scenes": session.get("scenes") or [],
        "annotations": annotations,
        "footnote_id_map": session.get("footnote_id_map") or {},
        "recovery_steps": recovery.pending_steps,
        "session": session,
        "resumed": True,
    }


def checkpoint_chapter_edit(
    project_slug: str,
    chapter_id: str,
    *,
    body_html: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    session_path = active_session_path(project_slug, settings=settings)
    if not session_path.is_file():
        raise FileNotFoundError("No active chapter edit session")
    session = _read_json(session_path)
    if session.get("chapter_id") != chapter_id:
        raise ValueError("Chapter edit session is for a different chapter")
    atomic_write_text(
        _chapter_html_path(project_slug, chapter_id, settings=settings),
        (body_html or "<p></p>") + "\n",
    )
    user_id = get_current_user()["id"]
    WalService(settings).append_checkpoint(
        user_id, project_slug, f"chapter_{chapter_id}"
    )
    return {"ok": True, "chapter_id": chapter_id}


def append_chapter_steps(
    project_slug: str,
    chapter_id: str,
    steps: list[dict[str, Any]],
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    user_id = get_current_user()["id"]
    return WalService(settings).append_steps(
        user_id, project_slug, f"chapter_{chapter_id}", steps
    )


def discard_chapter_edit(
    project_slug: str,
    chapter_id: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    _clear_session(project_slug, chapter_id, settings=settings)
    return {"ok": True, "discarded": True}


def _clear_session(
    project_slug: str, chapter_id: str, *, settings: Settings
) -> None:
    wal = wal_dir(project_slug, settings)
    for name in (
        "active_chapter_edit.json",
        f"chapter_{chapter_id}.html",
        f"chapter_{chapter_id}.ndjson",
    ):
        path = wal / name
        path.unlink(missing_ok=True)


def _plain(html: str) -> str:
    import html as html_lib

    return html_lib.unescape(re.sub(r"<[^>]+>", "", html or ""))


def _slice_is_empty(html: str) -> bool:
    body, _ = fn_fs.strip_footnote_container(html or "")
    text = _plain(body).strip()
    return not text and "<img" not in body and "<hr" not in body


def _merge_sidecar(metas: list[dict[str, Any]]) -> dict[str, Any]:
    def pick(key: str) -> Any:
        for meta in metas:
            val = meta.get(key)
            if val not in (None, ""):
                return val
        return None

    def join_text(key: str) -> str:
        parts = [str(m.get(key) or "").strip() for m in metas]
        parts = [p for p in parts if p]
        return "\n\n".join(parts)

    return {
        "status": pick("status") or "draft",
        "pov": pick("pov"),
        "setting": pick("setting"),
        "notes": join_text("notes"),
        "summary": join_text("summary"),
    }


def commit_chapter_edit(
    project_slug: str,
    chapter_id: str,
    *,
    body_html: str,
    annotations: list[dict[str, Any]] | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    user_id = get_current_user()["id"]

    def _work() -> dict[str, Any]:
        return _commit_body(
            project_slug,
            chapter_id,
            body_html=body_html,
            annotations=annotations or [],
            user_id=user_id,
            settings=settings,
        )

    return run_ops_tx(
        project_slug,
        "chapter_edit_commit",
        {"chapter_id": chapter_id},
        _work,
        user_id=user_id,
        settings=settings,
    )


def _commit_body(
    project_slug: str,
    chapter_id: str,
    *,
    body_html: str,
    annotations: list[dict[str, Any]],
    user_id: str,
    settings: Settings,
) -> dict[str, Any]:
    session_path = active_session_path(project_slug, settings=settings)
    if not session_path.is_file():
        raise FileNotFoundError("No active chapter edit session")
    session = _read_json(session_path)
    if session.get("chapter_id") != chapter_id:
        raise ValueError("Chapter edit session is for a different chapter")

    chapter, relpath = find_chapter(project_slug, chapter_id)
    root = resolve_project(project_slug, settings)
    chapter_dir = root / relpath
    original_order = list(session.get("original_order") or [])
    original_scenes = _scene_ids_in_order(original_order, chapter_dir)
    if not original_scenes:
        # Session started with scenes that may already have been rewritten.
        original_scenes = [
            str(s.get("id"))
            for s in (session.get("scenes") or [])
            if s.get("id")
        ]

    html = body_html or ""
    slices, dividers = slice_stitched_html(html)
    if any(_slice_is_empty(s) for s in slices):
        raise ValueError("Chapter Edit cannot write back an empty scene")
    if len(slices) != len(dividers) + 1:
        raise ValueError("Divider slice mismatch")

    first_id = str(session.get("first_scene_id") or original_scenes[0])
    last_id = str(session.get("last_scene_id") or original_scenes[-1])

    classified: list[dict[str, Any]] = []
    for i, slice_html in enumerate(slices):
        top_id = first_id if i == 0 else str(dividers[i - 1].get("next_scene") or "")
        bottom_id = (
            last_id if i == len(slices) - 1 else str(dividers[i].get("prev_scene") or "")
        )
        classified.append(
            {
                "html": slice_html,
                "top_id": top_id,
                "bottom_id": bottom_id,
                "divider_after": dividers[i] if i < len(dividers) else None,
            }
        )

    # Group slices into clusters closed by a surviving original divider or end.
    clusters: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    original_pairs = set(zip(original_scenes, original_scenes[1:]))
    for item in classified:
        current.append(item)
        div = item.get("divider_after")
        surviving = False
        if div:
            prev_id = str(div.get("prev_scene") or "")
            next_id = str(div.get("next_scene") or "")
            surviving = (prev_id, next_id) in original_pairs
        if surviving or div is None:
            clusters.append(current)
            current = []
    if current:
        clusters.append(current)

    svc = SceneService(settings)
    scene_docs = {
        str(s.get("id")): s for s in (session.get("scenes") or []) if s.get("id")
    }
    new_order: list[str] = []
    live_focus = first_id
    structural = False

    def _scene_meta(scene_id: str) -> dict[str, Any]:
        packed = scene_docs.get(scene_id) or {}
        meta = dict(packed.get("meta") or {})
        if packed.get("title") and not meta.get("title"):
            meta["title"] = packed.get("title")
        if not meta and scene_id:
            loc = find_scene_location(project_slug, scene_id)
            if loc and Path(loc["meta_path"]).is_file():
                meta = json.loads(Path(loc["meta_path"]).read_text(encoding="utf-8"))
        return meta

    def _write_scene(scene_id: str, html_body: str, title: str, fields: dict[str, Any]) -> None:
        svc.checkpoint(
            user_id,
            project_slug,
            scene_id,
            body_html=html_body,
            title=title,
            summary="chapter edit write-back",
        )
        from app.fs.scene_operations import _write_meta_fields

        _write_meta_fields(project_slug, scene_id, fields, settings=settings)

    def _attach_slice_footnotes(slice_html: str, all_asides: dict[str, str]) -> str:
        body, inner = fn_fs.strip_footnote_container(slice_html)
        asides = dict(all_asides)
        asides.update(fn_fs.extract_asides(inner))
        return fn_fs.attach_footnotes(body, asides)

    _, chapter_inner = fn_fs.strip_footnote_container(html)
    chapter_asides = fn_fs.extract_asides(chapter_inner)

    def _home_annotations(
        target_id: str,
        assigned: list[dict[str, Any]],
        *,
        preserve_ids: bool,
    ) -> None:
        keep_ids: set[str] = set()
        existing_ids = {
            str(item.get("id"))
            for item in ann_fs.read_annotations_bundle(
                project_slug, target_id, settings=settings
            )
            if item.get("id")
        }
        for ann in assigned:
            anchor = dict(ann.get("anchor") or {})
            quote = str(anchor.get("quote") or "")
            payload = dict(ann)
            payload["scene_id"] = target_id
            payload["anchor"] = {
                "from": int(anchor.get("from") or 1),
                "to": int(anchor.get("to") or 2),
                "quote": quote,
                "prefix": str(anchor.get("prefix") or ""),
                "suffix": str(anchor.get("suffix") or ""),
            }
            ann_id = str(ann.get("id") or "")
            if preserve_ids and ann_id and ann_id in existing_ids:
                dest_dir = ann_fs.annotations_dir_for_scene(
                    project_slug, target_id, settings=settings, create=True
                )
                atomic_write_text(
                    dest_dir / f"{ann_id}.json",
                    json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                )
                keep_ids.add(ann_id)
                continue
            created = ann_fs.create_annotation(
                project_slug,
                target_id,
                body=str(ann.get("body") or "note"),
                from_pos=int(payload["anchor"]["from"]),
                to_pos=int(payload["anchor"]["to"]),
                quote=quote,
                prefix=str(payload["anchor"]["prefix"]),
                suffix=str(payload["anchor"]["suffix"]),
                review_id=ann.get("review_id"),
                settings=settings,
            )
            keep_ids.add(str(created.get("id") or ""))
        if preserve_ids:
            dest_dir = ann_fs.annotations_dir_for_scene(
                project_slug, target_id, settings=settings, create=False
            )
            if dest_dir.is_dir():
                for path in dest_dir.glob("*.json"):
                    if path.stem not in keep_ids:
                        path.unlink(missing_ok=True)

    from app.fs.scene_operations import _assign_annotations_to_slices

    for cluster in clusters:
        tops = [str(c.get("top_id") or "") for c in cluster]
        bottoms = [str(c.get("bottom_id") or "") for c in cluster]
        known = [x for x in tops + bottoms if x]
        span: list[str] = []
        if known:
            indices = [
                original_scenes.index(x) for x in known if x in original_scenes
            ]
            if indices:
                span = original_scenes[min(indices) : max(indices) + 1]
        span_set = set(span)
        cluster_anns = [
            ann
            for ann in annotations
            if not span_set
            or str(ann.get("scene_id") or "") in span_set
            or not ann.get("scene_id")
        ]
        assigned = _assign_annotations_to_slices(
            cluster_anns,
            [str(item.get("html") or "") for item in cluster],
        )
        in_place = (
            len(cluster) == 1
            and cluster[0]["top_id"]
            and cluster[0]["top_id"] == cluster[0]["bottom_id"]
            and cluster[0]["top_id"] in original_scenes
        )
        output_ids: list[str] = []
        if in_place:
            scene_id = str(cluster[0]["top_id"])
            meta = _scene_meta(scene_id)
            title = str(meta.get("title") or scene_docs.get(scene_id, {}).get("title") or "Scene")
            html_body = _attach_slice_footnotes(cluster[0]["html"], chapter_asides)
            _write_scene(
                scene_id,
                html_body,
                title,
                {
                    "status": meta.get("status") or "draft",
                    "pov": meta.get("pov"),
                    "setting": meta.get("setting"),
                    "notes": meta.get("notes") or "",
                    "summary": meta.get("summary") or "",
                },
            )
            _home_annotations(scene_id, assigned[0], preserve_ids=True)
            output_ids = [scene_id]
        else:
            structural = True
            if not span:
                span = [x for x in original_scenes if x]
            metas = [_scene_meta(sid) for sid in span]
            merged = _merge_sidecar(metas) if metas else {
                "status": "draft",
                "pov": None,
                "setting": None,
                "notes": "",
                "summary": "",
            }
            base_title = str(
                (metas[0].get("title") if metas else None)
                or (scene_docs.get(span[0], {}).get("title") if span else None)
                or "Scene"
            )
            created_ids: list[str] = []
            placed: list[str] = []
            internal_breaks: list[str] = []
            after_id = span[0] if span and find_scene_location(project_slug, span[0]) else None
            for index, item in enumerate(cluster):
                new_id = uuid7_str()
                if index == 0:
                    title = base_title
                else:
                    prev_div = cluster[index - 1].get("divider_after") or {}
                    title = str(prev_div.get("next_title") or "").strip() or (
                        f"{base_title} (cont)" if index == 1 else f"{base_title} (cont {index + 1})"
                    )
                create_node(
                    project_slug,
                    kind="scene",
                    parent_relpath=relpath,
                    after_id=after_id,
                    title=title,
                    new_id=new_id,
                    settings=settings,
                    _ops=False,
                )
                html_body = _attach_slice_footnotes(item["html"], chapter_asides)
                _write_scene(new_id, html_body, title, merged if index == 0 else {
                    "status": merged.get("status") or "draft",
                    "pov": merged.get("pov"),
                    "setting": merged.get("setting"),
                    "notes": metas[0].get("notes") if metas else "",
                    "summary": metas[0].get("summary") if metas else "",
                })
                _home_annotations(new_id, assigned[index], preserve_ids=False)
                created_ids.append(new_id)
                placed.append(new_id)
                after_id = new_id
                # Internal dividers sit inside the cluster. A major one must
                # become a binder leaf between the new scenes; the closer
                # after the cluster is handled below.
                if index < len(cluster) - 1:
                    br_id = _major_break_for_divider(
                        project_slug,
                        divider=item.get("divider_after"),
                        chapter_dir=chapter_dir,
                        relpath=relpath,
                        after_id=after_id,
                        settings=settings,
                    )
                    if br_id:
                        placed.append(br_id)
                        internal_breaks.append(br_id)
                        after_id = br_id
            if span:
                order_index = (
                    original_order.index(span[0]) if span[0] in original_order else 0
                )
                lineage_fs.record_operation(
                    project_slug,
                    op="rewrite",
                    parent_relpath=relpath,
                    order_index=order_index,
                    input_ids=span,
                    output_ids=created_ids,
                    break_ids=internal_breaks,
                    output_order=placed,
                    settings=settings,
                )
            output_ids = placed
            if created_ids:
                live_focus = created_ids[0]

        new_order.extend(output_ids)
        last_div = cluster[-1].get("divider_after")
        br_id = _major_break_for_divider(
            project_slug,
            divider=last_div,
            chapter_dir=chapter_dir,
            relpath=relpath,
            after_id=output_ids[-1] if output_ids else None,
            settings=settings,
        )
        if br_id:
            new_order.append(br_id)

    # Soft-delete original major breaks that disappeared.
    surviving_breaks = {x for x in new_order if not (chapter_dir / f"{x}.html").is_file()}
    for child_id in original_order:
        if child_id in original_scenes:
            continue
        if child_id not in surviving_breaks and (chapter_dir / f"{child_id}.json").is_file():
            trash_fs.soft_delete_break(
                project_slug, child_id, settings=settings, _ops=False
            )

    meta = _read_folder(chapter_dir / "_folder.json")
    meta["order"] = new_order
    write_folder_meta(chapter_dir, meta)

    _clear_session(project_slug, chapter_id, settings=settings)
    RestorePointService(settings).create(user_id, project_slug, "save")
    return {
        "ok": True,
        "chapter_id": chapter_id,
        "order": new_order,
        "structural": structural,
        "focus_id": live_focus if live_focus in new_order else (new_order[0] if new_order else None),
    }
