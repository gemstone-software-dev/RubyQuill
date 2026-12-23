"""Combine/split lineage: parked scene payloads and old→new id maps.

Superseded scenes live under ``_lineage/``, not ``_trash/``. The manifest
is the undo/redo stack and the chain cross-references follow.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import Settings, get_settings
from app.fs.atomic import atomic_write_text
from app.fs.paths import resolve_project
from app.fs.tree import (
    _read_folder,
    find_scene_location,
    find_scene_paths,
    write_folder_meta,
)
from app.uuid7 import uuid7_str


class LineageStale(ValueError):
    """Undo or redo would clobber a deliberate edit or a deleted output."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def lineage_dir(root: Path) -> Path:
    path = root / "_lineage"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _manifest_path(root: Path, op_id: str) -> Path:
    return lineage_dir(root) / f"{op_id}.json"


def _payload_path(root: Path, op_id: str, scene_id: str) -> Path:
    directory = lineage_dir(root) / op_id
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"{scene_id}.json"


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


def list_records(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """Manifests in chronological order (UUIDv7). Payloads are not included."""
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    directory = root / "_lineage"
    if not directory.is_dir():
        return []
    records: list[dict[str, Any]] = []
    for path in directory.glob("*.json"):
        try:
            data = _read_json(path)
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        if data.get("version") != 1 or not data.get("id"):
            continue
        records.append(data)
    records.sort(key=lambda rec: str(rec.get("id") or ""))
    return records


def public_record(rec: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": rec.get("id"),
        "op": rec.get("op"),
        "created_at": rec.get("created_at"),
        "parent_relpath": rec.get("parent_relpath"),
        "order_index": rec.get("order_index"),
        "inputs": list(rec.get("inputs") or []),
        "outputs": list(rec.get("outputs") or []),
        "break_ids": list(rec.get("break_ids") or []),
        "output_order": list(rec.get("output_order") or rec.get("outputs") or []),
        "cut_pos": rec.get("cut_pos"),
        "undone": bool(rec.get("undone")),
        "stale": bool(rec.get("stale")),
        "undoable": rec.get("undoable", True) is not False,
    }


def resolve_scene_id(records: list[dict[str, Any]], scene_id: str) -> str:
    """Follow lineage to the successor scene id.

    Active combine/split: inputs map to ``outputs[0]`` (split's before-half).
    Undone ops map outputs back to ``inputs[0]``.
    """
    current = scene_id
    seen = {current}
    for rec in records:
        inputs = [str(x) for x in (rec.get("inputs") or [])]
        outputs = [str(x) for x in (rec.get("outputs") or [])]
        nxt: str | None = None
        if rec.get("undone"):
            if current in outputs and inputs:
                nxt = inputs[0]
        elif current in inputs and outputs:
            nxt = outputs[0]
        if not nxt or nxt == current:
            continue
        if nxt in seen:
            break
        seen.add(nxt)
        current = nxt
    return current


def _parent_dir(root: Path, parent_relpath: str) -> Path:
    parent = (root / parent_relpath).resolve()
    root_resolved = root.resolve()
    if not str(parent).startswith(str(root_resolved)):
        raise ValueError("Invalid lineage parent path")
    return parent


def _capture_scene(
    project_slug: str,
    scene_id: str,
    *,
    settings: Settings,
) -> dict[str, Any]:
    from app.fs import annotations as ann_fs
    from app.fs.epub_matter import is_epub_role_scene_meta, is_format_relpath

    loc = find_scene_location(project_slug, scene_id)
    if not loc:
        raise FileNotFoundError(f"Scene not found: {scene_id}")
    html_path: Path = loc["html_path"]
    meta_path: Path = loc["meta_path"]
    html = html_path.read_text(encoding="utf-8")
    meta: dict[str, Any] = {}
    if meta_path.is_file():
        meta = _read_json(meta_path)
    if is_epub_role_scene_meta(meta) or is_format_relpath(loc.get("parent_relpath")):
        raise ValueError("Cannot park front matter role templates")
    return {
        "scene_id": scene_id,
        "parent_relpath": loc["parent_relpath"],
        "original_parent_title": loc.get("original_parent_title"),
        "region": loc.get("region"),
        "html": html,
        "meta": meta,
        "annotations": ann_fs.read_annotations_bundle(
            project_slug, scene_id, settings=settings
        ),
    }


def _detach_live_scene(
    project_slug: str,
    scene_id: str,
    *,
    settings: Settings,
) -> None:
    from app.fs import annotations as ann_fs

    loc = find_scene_location(project_slug, scene_id)
    if not loc:
        return
    root = resolve_project(project_slug, settings)
    parent = root / loc["parent_relpath"]
    parent_meta = _read_folder(parent / "_folder.json")
    parent_meta["order"] = [
        x for x in (parent_meta.get("order") or []) if x != scene_id
    ]
    write_folder_meta(parent, parent_meta)
    Path(loc["html_path"]).unlink(missing_ok=True)
    Path(loc["meta_path"]).unlink(missing_ok=True)
    ann_fs.remove_annotations_dir(project_slug, scene_id, settings=settings)


def _park_scene(
    project_slug: str,
    op_id: str,
    scene_id: str,
    *,
    settings: Settings,
    overwrite: bool,
) -> None:
    """Write a payload when the scene is live, then detach it from the binder."""
    root = resolve_project(project_slug, settings)
    payload_path = _payload_path(root, op_id, scene_id)
    live = find_scene_location(project_slug, scene_id) is not None
    if live and (overwrite or not payload_path.is_file()):
        _write_json(payload_path, _capture_scene(project_slug, scene_id, settings=settings))
    elif not live and not payload_path.is_file():
        raise FileNotFoundError(f"Scene not found: {scene_id}")
    if live:
        _detach_live_scene(project_slug, scene_id, settings=settings)


def _restore_files(
    project_slug: str,
    op_id: str,
    scene_id: str,
    *,
    settings: Settings,
) -> str:
    from app.fs import annotations as ann_fs

    root = resolve_project(project_slug, settings)
    payload_path = _payload_path(root, op_id, scene_id)
    if not payload_path.is_file():
        raise FileNotFoundError(f"Lineage payload missing: {scene_id}")
    payload = _read_json(payload_path)
    parent_relpath = str(payload.get("parent_relpath") or "")
    parent = _parent_dir(root, parent_relpath)
    if not parent.is_dir():
        raise FileNotFoundError(f"Lineage parent missing: {parent_relpath}")
    html = str(payload.get("html") or "<p></p>\n")
    if not html.endswith("\n"):
        html += "\n"
    meta = payload.get("meta") or {"id": scene_id, "title": "Scene"}
    html_path = parent / f"{scene_id}.html"
    meta_path = parent / f"{scene_id}.json"
    if not html_path.is_file():
        atomic_write_text(html_path, html)
    else:
        html = html_path.read_text(encoding="utf-8")
    if not meta_path.is_file():
        _write_json(meta_path, meta if isinstance(meta, dict) else {"id": scene_id})
    ann_fs.write_annotations_bundle(
        project_slug,
        scene_id,
        list(payload.get("annotations") or []),
        settings=settings,
    )
    return html


def _place_in_order(
    root: Path,
    parent_relpath: str,
    *,
    remove: list[str],
    insert: list[str],
    index: int,
) -> None:
    parent = _parent_dir(root, parent_relpath)
    meta_path = parent / "_folder.json"
    if not meta_path.is_file():
        raise FileNotFoundError(f"Lineage parent missing: {parent_relpath}")
    meta = _read_folder(meta_path)
    remove_set = set(remove)
    insert_set = set(insert)
    order = [
        x
        for x in (meta.get("order") or [])
        if x not in remove_set and x not in insert_set
    ]
    idx = max(0, min(int(index), len(order)))
    for offset, scene_id in enumerate(insert):
        order.insert(idx + offset, scene_id)
    meta["order"] = order
    write_folder_meta(parent, meta)


def _output_order(rec: dict[str, Any]) -> list[str]:
    order = rec.get("output_order")
    if isinstance(order, list) and order:
        return [str(x) for x in order]
    return [str(x) for x in (rec.get("outputs") or [])]


def _break_ids(rec: dict[str, Any]) -> list[str]:
    return [str(x) for x in (rec.get("break_ids") or [])]


def _outputs_ready(project_slug: str, rec: dict[str, Any]) -> bool:
    outputs = list(rec.get("outputs") or [])
    if not outputs:
        return False
    if not all(find_scene_paths(project_slug, sid) for sid in outputs):
        return False
    break_ids = _break_ids(rec)
    if not break_ids:
        return True
    settings = get_settings()
    root = resolve_project(project_slug, settings)
    parent = root / str(rec.get("parent_relpath") or "")
    meta_path = parent / "_folder.json"
    if not meta_path.is_file():
        return False
    order = list(_read_folder(meta_path).get("order") or [])
    return all(
        bid in order and (parent / f"{bid}.json").is_file() for bid in break_ids
    )


def _inputs_match(project_slug: str, rec: dict[str, Any], root: Path) -> bool:
    hashes = rec.get("input_hashes") or {}
    if not isinstance(hashes, dict) or not hashes:
        return False
    parent_relpath = str(rec.get("parent_relpath") or "")
    parent = root / parent_relpath
    if not parent.is_dir():
        return False
    for scene_id in rec.get("inputs") or []:
        expected = hashes.get(scene_id)
        if not expected or not find_scene_paths(project_slug, scene_id):
            return False
        html_path = parent / f"{scene_id}.html"
        if not html_path.is_file():
            return False
        if _hash_text(html_path.read_text(encoding="utf-8")) != expected:
            return False
    return True


def _parent_ok(root: Path, rec: dict[str, Any]) -> bool:
    parent = root / str(rec.get("parent_relpath") or "")
    return (parent / "_folder.json").is_file()


def undo_target(
    project_slug: str,
    records: list[dict[str, Any]],
    *,
    root: Path,
) -> dict[str, Any] | None:
    for rec in reversed(records):
        if rec.get("undone"):
            continue
        if rec.get("undoable") is False:
            continue
        if rec.get("stale") or not _outputs_ready(project_slug, rec):
            return None
        if not _parent_ok(root, rec):
            return None
        return rec
    return None


def redo_target(
    project_slug: str,
    records: list[dict[str, Any]],
    *,
    root: Path,
) -> dict[str, Any] | None:
    """Oldest record in the trailing undone suffix (most recently undone)."""
    suffix: list[dict[str, Any]] = []
    for rec in reversed(records):
        if rec.get("undone") and not rec.get("stale"):
            suffix.append(rec)
            continue
        break
    if not suffix:
        return None
    rec = suffix[-1]
    if not _inputs_match(project_slug, rec, root):
        return None
    return rec


def undo_state(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    records = list_records(project_slug, settings=settings)
    undo_rec = undo_target(project_slug, records, root=root)
    redo_rec = redo_target(project_slug, records, root=root)
    return {
        "can_undo": undo_rec is not None,
        "can_redo": redo_rec is not None,
        "undo_id": undo_rec.get("id") if undo_rec else None,
        "redo_id": redo_rec.get("id") if redo_rec else None,
        "records": [public_record(rec) for rec in records],
    }


def record_operation(
    project_slug: str,
    *,
    op: str,
    parent_relpath: str,
    order_index: int,
    input_ids: list[str],
    output_ids: list[str],
    cut_pos: int | None = None,
    op_id: str | None = None,
    undoable: bool = True,
    break_ids: list[str] | None = None,
    output_order: list[str] | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Park ``input_ids`` and write the manifest. Idempotent for ``op_id``."""
    settings = settings or get_settings()
    if op not in ("combine", "split", "rewrite"):
        raise ValueError(f"Unknown lineage op: {op}")
    if not input_ids or not output_ids:
        raise ValueError("Lineage op needs inputs and outputs")
    root = resolve_project(project_slug, settings)
    allocated = op_id or uuid7_str()
    existing_path = _manifest_path(root, allocated)
    if existing_path.is_file():
        existing = _read_json(existing_path)
        for scene_id in existing.get("inputs") or []:
            _park_scene(
                project_slug,
                allocated,
                str(scene_id),
                settings=settings,
                overwrite=False,
            )
        return public_record(existing)

    for scene_id in input_ids:
        _park_scene(
            project_slug,
            allocated,
            scene_id,
            settings=settings,
            overwrite=False,
        )
    manifest = {
        "version": 1,
        "id": allocated,
        "op": op,
        "created_at": _now_iso(),
        "parent_relpath": parent_relpath,
        "order_index": int(order_index),
        "inputs": list(input_ids),
        "outputs": list(output_ids),
        "break_ids": list(break_ids or []),
        "output_order": list(output_order or output_ids),
        "cut_pos": cut_pos,
        "undone": False,
        "stale": False,
        "undoable": bool(undoable),
        "input_hashes": {},
    }
    _write_json(existing_path, manifest)
    return public_record(manifest)


def undo_lineage(
    project_slug: str,
    *,
    lineage_id: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Restore parked inputs and snapshot live outputs for redo."""
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    records = list_records(project_slug, settings=settings)
    if lineage_id:
        match = next((rec for rec in records if rec.get("id") == lineage_id), None)
        if match is None:
            raise FileNotFoundError(f"Lineage record not found: {lineage_id}")
        if match.get("undone"):
            return {
                "record": public_record(match),
                "restored": list(match.get("inputs") or []),
                "removed": list(match.get("outputs") or []),
                "focus_id": (match.get("inputs") or [None])[0],
            }
        target = match
        if (
            target.get("stale")
            or not _outputs_ready(project_slug, target)
            or not _parent_ok(root, target)
        ):
            target["stale"] = True
            _write_json(_manifest_path(root, str(target["id"])), target)
            raise LineageStale("Lineage undo is stale")
    else:
        target = undo_target(project_slug, records, root=root)
        if target is None:
            # Persist stale when the newest active record is blocked.
            for rec in reversed(records):
                if rec.get("undone") or rec.get("undoable") is False:
                    continue
                if rec.get("stale") or not _outputs_ready(project_slug, rec) or not _parent_ok(
                    root, rec
                ):
                    if not rec.get("stale"):
                        rec["stale"] = True
                        _write_json(_manifest_path(root, str(rec["id"])), rec)
                    raise LineageStale("Lineage undo is stale")
                break
            raise ValueError("Nothing to undo")

    op_id = str(target["id"])
    outputs = [str(x) for x in (target.get("outputs") or [])]
    inputs = [str(x) for x in (target.get("inputs") or [])]
    binder_outputs = _output_order(target)
    for scene_id in outputs:
        _park_scene(
            project_slug, op_id, scene_id, settings=settings, overwrite=True
        )
    hashes: dict[str, str] = {}
    for scene_id in inputs:
        html = _restore_files(project_slug, op_id, scene_id, settings=settings)
        hashes[scene_id] = _hash_text(html)
    _place_in_order(
        root,
        str(target.get("parent_relpath") or ""),
        remove=binder_outputs,
        insert=inputs,
        index=int(target.get("order_index") or 0),
    )
    target["undone"] = True
    target["stale"] = False
    target["input_hashes"] = hashes
    _write_json(_manifest_path(root, op_id), target)
    return {
        "record": public_record(target),
        "restored": inputs,
        "removed": outputs,
        "focus_id": inputs[0] if inputs else None,
    }


def redo_lineage(
    project_slug: str,
    *,
    lineage_id: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Re-park inputs and restore the output snapshot taken at undo time."""
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    records = list_records(project_slug, settings=settings)
    if lineage_id:
        target = next((rec for rec in records if rec.get("id") == lineage_id), None)
        if target is None:
            raise FileNotFoundError(f"Lineage record not found: {lineage_id}")
    else:
        target = redo_target(project_slug, records, root=root)
        if target is None:
            suffix: list[dict[str, Any]] = []
            for rec in reversed(records):
                if rec.get("undone") and not rec.get("stale"):
                    suffix.append(rec)
                    continue
                break
            if suffix and not _inputs_match(project_slug, suffix[-1], root):
                blocked = suffix[-1]
                blocked["stale"] = True
                _write_json(_manifest_path(root, str(blocked["id"])), blocked)
                raise LineageStale("Lineage redo is stale")
            raise ValueError("Nothing to redo")

    if not target.get("undone"):
        return {
            "record": public_record(target),
            "restored": list(target.get("outputs") or []),
            "removed": list(target.get("inputs") or []),
            "focus_id": (target.get("outputs") or [None])[0],
        }
    if target.get("stale") or not _inputs_match(project_slug, target, root):
        target["stale"] = True
        _write_json(_manifest_path(root, str(target["id"])), target)
        raise LineageStale("Lineage redo is stale")

    op_id = str(target["id"])
    outputs = [str(x) for x in (target.get("outputs") or [])]
    inputs = [str(x) for x in (target.get("inputs") or [])]
    for scene_id in inputs:
        _detach_live_scene(project_slug, scene_id, settings=settings)
    for scene_id in outputs:
        _restore_files(project_slug, op_id, scene_id, settings=settings)
    _place_in_order(
        root,
        str(target.get("parent_relpath") or ""),
        remove=inputs,
        insert=_output_order(target),
        index=int(target.get("order_index") or 0),
    )
    target["undone"] = False
    _write_json(_manifest_path(root, op_id), target)
    return {
        "record": public_record(target),
        "restored": outputs,
        "removed": inputs,
        "focus_id": outputs[0] if outputs else None,
    }


def resolved_scene_id(
    project_slug: str,
    scene_id: str,
    *,
    settings: Settings | None = None,
) -> str:
    records = list_records(project_slug, settings=settings)
    return resolve_scene_id(records, scene_id)
