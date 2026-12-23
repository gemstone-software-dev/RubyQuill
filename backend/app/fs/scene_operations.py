"""Combine / split scenes (new UUIDv7 results; inputs parked in lineage)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.auth import get_current_user
from app.config import Settings, get_settings
from app.fs import annotations as ann_fs
from app.fs import footnotes as fn_fs
from app.fs import lineage as lineage_fs
from app.fs.atomic import atomic_write_text
from app.fs.ops_wal import run_ops_tx
from app.fs.paths import resolve_project
from app.fs.scenes import SceneService
from app.fs.tree import (
    _read_folder,
    create_node,
    find_scene_location,
)
from app.uuid7 import uuid7_str


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parent_order(project_slug: str, parent_relpath: str, *, settings: Settings) -> list[str]:
    root = resolve_project(project_slug, settings)
    meta = _read_folder(root / parent_relpath / "_folder.json")
    return list(meta.get("order") or [])


def _assert_adjacent_scenes(
    order: list[str],
    scene_a_id: str,
    scene_b_id: str,
    parent_dir: Path,
) -> None:
    try:
        ia = order.index(scene_a_id)
        ib = order.index(scene_b_id)
    except ValueError as exc:
        raise ValueError("Both scenes must be listed in the parent order") from exc
    if ib != ia + 1:
        raise ValueError(
            "Scenes must be adjacent in binder order with no node between them"
        )
    # Confirm both are scenes (have HTML), not breaks
    if not (parent_dir / f"{scene_a_id}.html").is_file():
        raise ValueError(f"Not a scene: {scene_a_id}")
    if not (parent_dir / f"{scene_b_id}.html").is_file():
        raise ValueError(f"Not a scene: {scene_b_id}")


def _merge_sidecar(a_meta: dict[str, Any], b_meta: dict[str, Any]) -> dict[str, Any]:
    def pick(key: str) -> Any:
        a_val = a_meta.get(key)
        if a_val not in (None, ""):
            return a_val
        return b_meta.get(key)

    def join_text(key: str) -> str:
        a_val = str(a_meta.get(key) or "").strip()
        b_val = str(b_meta.get(key) or "").strip()
        if a_val and b_val:
            return f"{a_val}\n\n{b_val}"
        return a_val or b_val

    return {
        "status": pick("status") or "draft",
        "pov": pick("pov"),
        "setting": pick("setting"),
        "notes": join_text("notes"),
        "summary": join_text("summary"),
    }


def _write_meta_fields(
    project_slug: str,
    scene_id: str,
    fields: dict[str, Any],
    *,
    settings: Settings,
) -> None:
    from app.fs.tree import find_scene_paths

    found = find_scene_paths(project_slug, scene_id)
    if not found:
        raise FileNotFoundError(f"Scene not found: {scene_id}")
    _html, meta_path = found
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    for key, value in fields.items():
        meta[key] = value
    meta["updated_at"] = _now_iso()
    if "created_at" not in meta:
        meta["created_at"] = meta["updated_at"]
    atomic_write_text(
        meta_path, json.dumps(meta, indent=2, ensure_ascii=False) + "\n"
    )
    del settings


def _copy_annotations(
    project_slug: str,
    source_scene_id: str,
    dest_scene_id: str,
    *,
    pos_offset: int = 0,
    settings: Settings,
) -> None:
    """Copy annotations from source to dest with optional PM position offset."""
    source = ann_fs.list_for_scene(
        project_slug, source_scene_id, settings=settings
    )
    for ann in source:
        anchor = dict(ann.get("anchor") or {})
        a_from = int(anchor.get("from") or 0) + pos_offset
        a_to = int(anchor.get("to") or 0) + pos_offset
        if a_to <= a_from:
            a_to = a_from + 1
        ann_fs.create_annotation(
            project_slug,
            dest_scene_id,
            body=str(ann.get("body") or "note"),
            from_pos=a_from,
            to_pos=a_to,
            quote=str(anchor.get("quote") or ""),
            prefix=str(anchor.get("prefix") or ""),
            suffix=str(anchor.get("suffix") or ""),
            review_id=ann.get("review_id"),
            settings=settings,
        )


def combine_scenes(
    project_slug: str,
    scene_a_id: str,
    scene_b_id: str,
    *,
    new_id: str | None = None,
    lineage_id: str | None = None,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    """Combine adjacent scenes A then B into a new scene; park A and B."""
    settings = settings or get_settings()
    user_id = get_current_user()["id"]
    allocated = new_id or uuid7_str()
    allocated_lineage = lineage_id or uuid7_str()

    def _work() -> dict[str, Any]:
        return _combine_scenes_body(
            project_slug,
            scene_a_id,
            scene_b_id,
            new_id=allocated,
            lineage_id=allocated_lineage,
            user_id=user_id,
            settings=settings,
        )

    if not _ops:
        return _work()
    return run_ops_tx(
        project_slug,
        "combine_scenes",
        {
            "scene_a_id": scene_a_id,
            "scene_b_id": scene_b_id,
            "new_id": allocated,
            "lineage_id": allocated_lineage,
        },
        _work,
        user_id=user_id,
        settings=settings,
    )


def _finish_lineage(
    project_slug: str,
    *,
    op: str,
    parent_relpath: str,
    order_index: int,
    input_ids: list[str],
    output_ids: list[str],
    cut_pos: int | None,
    lineage_id: str,
    settings: Settings,
    undoable: bool = True,
) -> None:
    """Park inputs when their bytes are still available. Legacy trash has none."""
    try:
        lineage_fs.record_operation(
            project_slug,
            op=op,
            parent_relpath=parent_relpath,
            order_index=order_index,
            input_ids=input_ids,
            output_ids=output_ids,
            cut_pos=cut_pos,
            op_id=lineage_id,
            undoable=undoable,
            settings=settings,
        )
    except FileNotFoundError:
        return


def _combine_scenes_body(
    project_slug: str,
    scene_a_id: str,
    scene_b_id: str,
    *,
    new_id: str,
    lineage_id: str,
    user_id: str,
    settings: Settings,
) -> dict[str, Any]:
    if scene_a_id == scene_b_id:
        raise ValueError("Cannot combine a scene with itself")

    loc_a = find_scene_location(project_slug, scene_a_id)
    loc_b = find_scene_location(project_slug, scene_b_id)
    from app.fs.epub_matter import is_format_relpath

    if is_format_relpath((loc_a or {}).get("parent_relpath")) or is_format_relpath(
        (loc_b or {}).get("parent_relpath")
    ):
        raise ValueError("Front matter role scenes cannot be combined")
    if not loc_a or not loc_b:
        # Idempotent: already combined?
        from app.fs.tree import find_scene_paths

        if find_scene_paths(project_slug, new_id) and not loc_a and not loc_b:
            parent = ""
            _finish_lineage(
                project_slug,
                op="combine",
                parent_relpath=parent,
                order_index=0,
                input_ids=[scene_a_id, scene_b_id],
                output_ids=[new_id],
                cut_pos=None,
                lineage_id=lineage_id,
                settings=settings,
            )
            return {
                "created": [{"id": new_id, "title": "Combined"}],
                "trashed": [scene_a_id, scene_b_id],
                "parked": [scene_a_id, scene_b_id],
                "lineage_id": lineage_id,
                "parent_relpath": parent,
                "parent_order": [],
            }
        if find_scene_paths(project_slug, new_id):
            parent = loc_a["parent_relpath"] if loc_a else loc_b["parent_relpath"]  # type: ignore[index]
            order = _parent_order(project_slug, parent, settings=settings)
            first = scene_a_id if loc_a else scene_b_id
            _finish_lineage(
                project_slug,
                op="combine",
                parent_relpath=parent,
                order_index=order.index(first) if first in order else 0,
                input_ids=[scene_a_id, scene_b_id],
                output_ids=[new_id],
                cut_pos=None,
                lineage_id=lineage_id,
                settings=settings,
            )
            return {
                "created": [{"id": new_id, "title": "Combined"}],
                "trashed": [scene_a_id, scene_b_id],
                "parked": [scene_a_id, scene_b_id],
                "lineage_id": lineage_id,
                "parent_relpath": parent,
                "parent_order": _parent_order(project_slug, parent, settings=settings),
            }
        raise FileNotFoundError("One or both scenes not found")

    parent_relpath = loc_a["parent_relpath"]
    if loc_b["parent_relpath"] != parent_relpath:
        raise ValueError("Scenes must share the same parent folder")

    root = resolve_project(project_slug, settings)
    parent_dir = root / parent_relpath
    order = _parent_order(project_slug, parent_relpath, settings=settings)
    _assert_adjacent_scenes(order, scene_a_id, scene_b_id, parent_dir)

    svc = SceneService(settings)
    doc_a = svc.load(user_id, project_slug, scene_a_id)
    doc_b = svc.load(user_id, project_slug, scene_b_id)

    combined_html = fn_fs.combine_footnote_bodies(doc_a.body_html, doc_b.body_html)
    title = doc_a.title or doc_a.meta.get("title") or "Combined Scene"
    merged_fields = _merge_sidecar(doc_a.meta, doc_b.meta)

    # Create C after A (before B in current order)
    created = create_node(
        project_slug,
        kind="scene",
        parent_relpath=parent_relpath,
        after_id=scene_a_id,
        title=title,
        new_id=new_id,
        settings=settings,
        _ops=False,
    )
    svc.checkpoint(
        user_id,
        project_slug,
        new_id,
        body_html=combined_html,
        title=title,
        summary="combine scenes",
    )
    _write_meta_fields(
        project_slug, new_id, merged_fields, settings=settings
    )

    a_size = fn_fs.approx_doc_size(doc_a.body_html)
    _copy_annotations(
        project_slug, scene_a_id, new_id, pos_offset=0, settings=settings
    )
    _copy_annotations(
        project_slug,
        scene_b_id,
        new_id,
        pos_offset=a_size,
        settings=settings,
    )

    order_before = _parent_order(project_slug, parent_relpath, settings=settings)
    order_index = (
        order_before.index(scene_a_id) if scene_a_id in order_before else 0
    )
    lineage_fs.record_operation(
        project_slug,
        op="combine",
        parent_relpath=parent_relpath,
        order_index=order_index,
        input_ids=[scene_a_id, scene_b_id],
        output_ids=[new_id],
        op_id=lineage_id,
        settings=settings,
    )

    parent_order = _parent_order(project_slug, parent_relpath, settings=settings)
    return {
        "created": [{"id": new_id, "title": title}],
        "trashed": [scene_a_id, scene_b_id],
        "parked": [scene_a_id, scene_b_id],
        "lineage_id": lineage_id,
        "parent_relpath": parent_relpath,
        "parent_order": parent_order,
        "node": created.get("node"),
    }


def split_scene(
    project_slug: str,
    scene_id: str,
    *,
    before_html: str,
    after_html: str,
    cut_pos: int,
    new_b_id: str | None = None,
    new_c_id: str | None = None,
    lineage_id: str | None = None,
    major_break: bool = False,
    break_id: str | None = None,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    """Split scene at caret into B (before) + C (after); park the original."""
    settings = settings or get_settings()
    user_id = get_current_user()["id"]
    id_b = new_b_id or uuid7_str()
    id_c = new_c_id or uuid7_str()
    allocated_lineage = lineage_id or uuid7_str()
    allocated_break = (break_id or uuid7_str()) if major_break else None

    def _work() -> dict[str, Any]:
        return _split_scene_body(
            project_slug,
            scene_id,
            before_html=before_html,
            after_html=after_html,
            cut_pos=cut_pos,
            new_b_id=id_b,
            new_c_id=id_c,
            lineage_id=allocated_lineage,
            user_id=user_id,
            settings=settings,
            major_break=major_break,
            break_id=allocated_break,
        )

    if not _ops:
        return _work()
    tx_args: dict[str, Any] = {
        "scene_id": scene_id,
        "new_b_id": id_b,
        "new_c_id": id_c,
        "cut_pos": cut_pos,
        "lineage_id": allocated_lineage,
        "major_break": bool(major_break),
    }
    if allocated_break:
        tx_args["break_id"] = allocated_break
    return run_ops_tx(
        project_slug,
        "split_scene",
        tx_args,
        _work,
        user_id=user_id,
        settings=settings,
    )


def _split_scene_body(
    project_slug: str,
    scene_id: str,
    *,
    before_html: str,
    after_html: str,
    cut_pos: int,
    new_b_id: str,
    new_c_id: str,
    lineage_id: str,
    user_id: str,
    settings: Settings,
    major_break: bool = False,
    break_id: str | None = None,
) -> dict[str, Any]:
    before_html = (before_html or "").strip()
    after_html = (after_html or "").strip()
    if not before_html or not after_html:
        raise ValueError("Both halves of the split must be non-empty")
    if cut_pos < 1:
        raise ValueError("cut_pos must be a positive ProseMirror position")

    loc = find_scene_location(project_slug, scene_id)
    from app.fs.epub_matter import is_format_relpath

    if loc and is_format_relpath(loc.get("parent_relpath")):
        raise ValueError("Front matter role scenes cannot be split")
    if not loc:
        from app.fs.tree import find_scene_paths

        if find_scene_paths(project_slug, new_b_id) and find_scene_paths(
            project_slug, new_c_id
        ):
            _finish_lineage(
                project_slug,
                op="split",
                parent_relpath="",
                order_index=0,
                input_ids=[scene_id],
                output_ids=[new_b_id, new_c_id],
                cut_pos=cut_pos,
                lineage_id=lineage_id,
                settings=settings,
            )
            return {
                "created": [
                    {"id": new_b_id, "title": ""},
                    {"id": new_c_id, "title": ""},
                ],
                "trashed": [scene_id],
                "parked": [scene_id],
                "lineage_id": lineage_id,
                "parent_relpath": "",
                "parent_order": [],
            }
        raise FileNotFoundError(f"Scene not found: {scene_id}")

    parent_relpath = loc["parent_relpath"]
    svc = SceneService(settings)
    doc = svc.load(user_id, project_slug, scene_id)
    title_a = doc.title or doc.meta.get("title") or "Scene"
    title_b = title_a
    title_c = f"{title_a} (cont)"

    # Prefer asides from the original scene when partitioning
    full_body = doc.body_html
    _body_only, full_inner = fn_fs.strip_footnote_container(full_body)
    before_no_fn, _ = fn_fs.strip_footnote_container(before_html)
    after_no_fn, _ = fn_fs.strip_footnote_container(after_html)
    # Re-attach using original asides so duplicates work even if FE dropped container
    asides = fn_fs.extract_asides(full_inner)
    before_refs = fn_fs.refs_in_html(before_no_fn)
    after_refs = fn_fs.refs_in_html(after_no_fn)
    before_final = fn_fs.attach_footnotes(
        before_no_fn,
        {k: v for k, v in asides.items() if k in before_refs},
    )
    after_final = fn_fs.attach_footnotes(
        after_no_fn,
        {k: v for k, v in asides.items() if k in after_refs},
    )

    create_node(
        project_slug,
        kind="scene",
        parent_relpath=parent_relpath,
        after_id=scene_id,
        title=title_b,
        new_id=new_b_id,
        settings=settings,
        _ops=False,
    )
    create_node(
        project_slug,
        kind="scene",
        parent_relpath=parent_relpath,
        after_id=new_b_id,
        title=title_c,
        new_id=new_c_id,
        settings=settings,
        _ops=False,
    )

    svc.checkpoint(
        user_id,
        project_slug,
        new_b_id,
        body_html=before_final,
        title=title_b,
        summary="split scene (before)",
    )
    svc.checkpoint(
        user_id,
        project_slug,
        new_c_id,
        body_html=after_final,
        title=title_c,
        summary="split scene (after)",
    )

    # Duplicate sidecar fields onto both
    fields = {
        "status": doc.meta.get("status") or "draft",
        "pov": doc.meta.get("pov"),
        "setting": doc.meta.get("setting"),
        "notes": doc.meta.get("notes") or "",
        "summary": doc.meta.get("summary") or "",
    }
    _write_meta_fields(project_slug, new_b_id, fields, settings=settings)
    _write_meta_fields(project_slug, new_c_id, fields, settings=settings)

    # Annotations: left / right / spanning duplicate
    for ann in ann_fs.list_for_scene(project_slug, scene_id, settings=settings):
        anchor = dict(ann.get("anchor") or {})
        a_from = int(anchor.get("from") or 0)
        a_to = int(anchor.get("to") or 0)
        spans = a_from < cut_pos < a_to
        wholly_before = a_to <= cut_pos
        wholly_after = a_from >= cut_pos

        def _write(dest: str, f: int, t: int) -> None:
            if t <= f:
                t = f + 1
            ann_fs.create_annotation(
                project_slug,
                dest,
                body=str(ann.get("body") or "note"),
                from_pos=f,
                to_pos=t,
                quote=str(anchor.get("quote") or ""),
                prefix=str(anchor.get("prefix") or ""),
                suffix=str(anchor.get("suffix") or ""),
                review_id=ann.get("review_id"),
                settings=settings,
            )

        if wholly_before:
            _write(new_b_id, a_from, a_to)
        elif wholly_after:
            _write(new_c_id, a_from - cut_pos, a_to - cut_pos)
        elif spans:
            _write(new_b_id, a_from, cut_pos)
            _write(new_c_id, 0, max(a_to - cut_pos, 1))

    break_ids: list[str] = []
    output_order = [new_b_id, new_c_id]
    if major_break:
        br = create_node(
            project_slug,
            kind="break",
            parent_relpath=parent_relpath,
            after_id=new_b_id,
            title="Major Break",
            new_id=break_id,
            settings=settings,
            _ops=False,
        )
        allocated_break = str(br["node"]["id"])
        break_ids.append(allocated_break)
        output_order = [new_b_id, allocated_break, new_c_id]

    order_before = _parent_order(project_slug, parent_relpath, settings=settings)
    order_index = order_before.index(scene_id) if scene_id in order_before else 0
    lineage_fs.record_operation(
        project_slug,
        op="split",
        parent_relpath=parent_relpath,
        order_index=order_index,
        input_ids=[scene_id],
        output_ids=[new_b_id, new_c_id],
        cut_pos=cut_pos,
        op_id=lineage_id,
        break_ids=break_ids,
        output_order=output_order,
        settings=settings,
    )

    parent_order = _parent_order(project_slug, parent_relpath, settings=settings)
    result: dict[str, Any] = {
        "created": [
            {"id": new_b_id, "title": title_b},
            {"id": new_c_id, "title": title_c},
        ],
        "trashed": [scene_id],
        "parked": [scene_id],
        "lineage_id": lineage_id,
        "parent_relpath": parent_relpath,
        "parent_order": parent_order,
    }
    if break_ids:
        result["breaks"] = break_ids
    return result


def _plain_text(html: str) -> str:
    import html as html_lib
    import re

    return html_lib.unescape(re.sub(r"<[^>]+>", "", html or ""))


def _assign_annotations_to_slices(
    annotations: list[dict[str, Any]],
    slices: list[str],
) -> list[list[dict[str, Any]]]:
    """Place each annotation onto slices whose text contains its quote."""
    assigned: list[list[dict[str, Any]]] = [[] for _ in slices]
    plains = [_plain_text(html) for html in slices]
    for ann in annotations:
        anchor = dict(ann.get("anchor") or {})
        quote = str(anchor.get("quote") or "")
        hits = [i for i, text in enumerate(plains) if quote and quote in text]
        if not hits and quote:
            # Spanning quote: keep a copy on every slice that shares a fragment.
            hits = [
                i
                for i, text in enumerate(plains)
                if text and (text in quote or quote[:12] in text)
            ]
        if not hits:
            hits = [0]
        for i in hits:
            copy = dict(ann)
            copy_anchor = dict(anchor)
            copy_anchor["from"] = 1
            copy_anchor["to"] = max(2, min(len(plains[i]) + 1, 2 + len(quote)))
            copy["anchor"] = copy_anchor
            assigned[i].append(copy)
    return assigned


def split_scene_into_slices(
    project_slug: str,
    scene_id: str,
    slices: list[dict[str, Any]],
    *,
    lineage_id: str | None = None,
    undoable: bool = True,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    """Split one scene into N HTML slices; park the original in lineage.

    Each slice is ``{html, title?, break_after?}``. ``break_after="major"``
    inserts a binder major-break leaf after that output scene.
    """
    settings = settings or get_settings()
    user_id = get_current_user()["id"]
    allocated_lineage = lineage_id or uuid7_str()
    cleaned = [s for s in slices if str(s.get("html") or "").strip()]
    if len(cleaned) < 2:
        raise ValueError("Split needs at least two non-empty slices")

    def _work() -> dict[str, Any]:
        loc = find_scene_location(project_slug, scene_id)
        if not loc:
            raise FileNotFoundError(f"Scene not found: {scene_id}")
        parent_relpath = loc["parent_relpath"]
        svc = SceneService(settings)
        doc = svc.load(user_id, project_slug, scene_id)
        title_a = doc.title or doc.meta.get("title") or "Scene"
        full_body = doc.body_html
        _body_only, full_inner = fn_fs.strip_footnote_container(full_body)
        asides = fn_fs.extract_asides(full_inner)
        source_anns = ann_fs.list_for_scene(
            project_slug, scene_id, settings=settings
        )
        bodies = []
        for item in cleaned:
            raw = str(item.get("html") or "")
            body, inner = fn_fs.strip_footnote_container(raw)
            asides.update(fn_fs.extract_asides(inner))
            bodies.append(body)
        assigned = _assign_annotations_to_slices(source_anns, bodies)

        created: list[dict[str, str]] = []
        output_ids: list[str] = []
        break_ids: list[str] = []
        after_id = scene_id
        fields = {
            "status": doc.meta.get("status") or "draft",
            "pov": doc.meta.get("pov"),
            "setting": doc.meta.get("setting"),
            "notes": doc.meta.get("notes") or "",
            "summary": doc.meta.get("summary") or "",
        }
        for index, item in enumerate(cleaned):
            new_id = uuid7_str()
            if index == 0:
                title = str(item.get("title") or title_a)
            else:
                title = str(
                    item.get("title")
                    or (f"{title_a} (cont)" if index == 1 else f"{title_a} (cont {index + 1})")
                )
            create_node(
                project_slug,
                kind="scene",
                parent_relpath=parent_relpath,
                after_id=after_id,
                title=title,
                new_id=new_id,
                settings=settings,
                _ops=False,
            )
            refs = fn_fs.refs_in_html(bodies[index])
            html = fn_fs.attach_footnotes(
                bodies[index],
                {k: v for k, v in asides.items() if k in refs},
            )
            svc.checkpoint(
                user_id,
                project_slug,
                new_id,
                body_html=html,
                title=title,
                summary="split scene slice",
            )
            _write_meta_fields(project_slug, new_id, fields, settings=settings)
            for ann in assigned[index]:
                anchor = dict(ann.get("anchor") or {})
                ann_fs.create_annotation(
                    project_slug,
                    new_id,
                    body=str(ann.get("body") or "note"),
                    from_pos=int(anchor.get("from") or 1),
                    to_pos=int(anchor.get("to") or 2),
                    quote=str(anchor.get("quote") or ""),
                    prefix=str(anchor.get("prefix") or ""),
                    suffix=str(anchor.get("suffix") or ""),
                    review_id=ann.get("review_id"),
                    settings=settings,
                )
            created.append({"id": new_id, "title": title})
            output_ids.append(new_id)
            after_id = new_id
            if item.get("break_after") == "major" and index < len(cleaned) - 1:
                br = create_node(
                    project_slug,
                    kind="break",
                    parent_relpath=parent_relpath,
                    after_id=after_id,
                    title="Major Break",
                    settings=settings,
                    _ops=False,
                )
                break_ids.append(br["node"]["id"])
                after_id = br["node"]["id"]

        order_before = _parent_order(project_slug, parent_relpath, settings=settings)
        order_index = (
            order_before.index(scene_id) if scene_id in order_before else 0
        )
        live_order = _parent_order(project_slug, parent_relpath, settings=settings)
        output_order = list(output_ids)
        if output_ids:
            try:
                start = live_order.index(output_ids[0])
                end = live_order.index(output_ids[-1])
                output_order = live_order[start : end + 1]
            except ValueError:
                output_order = list(output_ids)
        lineage_fs.record_operation(
            project_slug,
            op="split",
            parent_relpath=parent_relpath,
            order_index=order_index,
            input_ids=[scene_id],
            output_ids=output_ids,
            op_id=allocated_lineage,
            undoable=undoable,
            break_ids=break_ids,
            output_order=output_order,
            settings=settings,
        )
        return {
            "created": created,
            "breaks": break_ids,
            "parked": [scene_id],
            "lineage_id": allocated_lineage,
            "parent_relpath": parent_relpath,
            "parent_order": _parent_order(
                project_slug, parent_relpath, settings=settings
            ),
        }

    if not _ops:
        return _work()
    return run_ops_tx(
        project_slug,
        "split_scene_slices",
        {"scene_id": scene_id, "lineage_id": allocated_lineage},
        _work,
        user_id=user_id,
        settings=settings,
    )
