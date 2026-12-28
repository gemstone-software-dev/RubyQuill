"""Idempotent recovery for incomplete ops WAL intents."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from app.config import Settings, get_settings
from app.fs.ops_wal import append_abort, append_confirm
from app.fs.paths import resolve_project


def recover_one_intent(
    project_slug: str,
    intent: dict[str, Any],
    *,
    user_id: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    op_id = intent["op_id"]
    op = intent.get("op") or ""
    args = intent.get("args") or {}
    try:
        _recover_dispatch(project_slug, op, args, settings=settings)
        append_confirm(
            project_slug, op_id=op_id, user_id=user_id, settings=settings
        )
        return {"op_id": op_id, "op": op, "status": "confirm"}
    except Exception as exc:
        append_abort(
            project_slug,
            op_id=op_id,
            reason=str(exc),
            user_id=user_id,
            settings=settings,
        )
        return {"op_id": op_id, "op": op, "status": "abort", "reason": str(exc)}


def _recover_dispatch(
    project_slug: str,
    op: str,
    args: dict[str, Any],
    *,
    settings: Settings,
) -> None:
    if op == "create_node":
        _recover_create_node(project_slug, args, settings=settings)
    elif op == "move_node":
        _recover_move_node(project_slug, args, settings=settings)
    elif op == "soft_delete_scene":
        _recover_soft_delete_scene(project_slug, args, settings=settings)
    elif op == "soft_delete_chapter":
        _recover_soft_delete_chapter(project_slug, args, settings=settings)
    elif op == "soft_delete_section":
        _recover_soft_delete_section(project_slug, args, settings=settings)
    elif op == "restore_scene":
        _recover_restore_scene(project_slug, args, settings=settings)
    elif op == "empty_trash":
        _recover_empty_trash(project_slug, settings=settings)
    elif op == "lore_create":
        _recover_lore_create(project_slug, args, settings=settings)
    elif op == "lore_soft_delete":
        _recover_lore_soft_delete(project_slug, args, settings=settings)
    elif op == "lore_restore":
        _recover_lore_restore(project_slug, args, settings=settings)
    elif op == "combine_scenes":
        _recover_combine_scenes(project_slug, args, settings=settings)
    elif op == "split_scene":
        _recover_split_scene(project_slug, args, settings=settings)
    elif op == "split_scene_slices":
        _recover_split_scene_slices(project_slug, args, settings=settings)
    elif op == "chapter_edit_commit":
        _recover_chapter_edit_commit(project_slug, args, settings=settings)
    elif op in ("soft_delete_break", "restore_break"):
        # Break trash ops are idempotent via soft_delete/restore bodies.
        if op == "soft_delete_break":
            from app.fs import trash as trash_fs

            trash_fs.soft_delete_break(
                project_slug, args["break_id"], settings=settings, _ops=False
            )
        else:
            from app.fs import trash as trash_fs

            trash_fs.restore_break(
                project_slug, args["break_id"], settings=settings, _ops=False
            )
    elif op == "soft_delete_image":
        from app.fs import assets as assets_fs

        assets_fs.soft_delete_image(
            project_slug, args["name"], settings=settings, _ops=False
        )
    elif op == "restore_image":
        from app.fs import assets as assets_fs

        assets_fs.restore_image(
            project_slug, args["item_id"], settings=settings, _ops=False
        )
    elif op == "soft_delete_rights":
        from app.fs import rights as rights_fs

        rights_fs.soft_delete_rights_file(
            project_slug, args["name"], settings=settings, _ops=False
        )
    elif op == "restore_rights":
        from app.fs import rights as rights_fs

        rights_fs.restore_rights_file(
            project_slug, args["item_id"], settings=settings, _ops=False
        )
    else:
        raise ValueError(f"Unknown ops WAL op: {op}")


def _recover_combine_scenes(
    project_slug: str, args: dict[str, Any], *, settings: Settings
) -> None:
    from app.fs.scene_operations import combine_scenes
    from app.fs.tree import find_scene_paths

    new_id = args["new_id"]
    scene_a_id = args["scene_a_id"]
    scene_b_id = args["scene_b_id"]
    if find_scene_paths(project_slug, new_id) and not find_scene_paths(
        project_slug, scene_a_id
    ):
        return
    combine_scenes(
        project_slug,
        scene_a_id,
        scene_b_id,
        new_id=new_id,
        lineage_id=args.get("lineage_id"),
        settings=settings,
        _ops=False,
    )


def _recover_split_scene(
    project_slug: str, args: dict[str, Any], *, settings: Settings
) -> None:
    """Split recovery cannot replay HTML from ops args; confirm if already done."""
    from app.fs.tree import find_scene_paths

    new_b_id = args.get("new_b_id")
    new_c_id = args.get("new_c_id")
    scene_id = args.get("scene_id")
    if (
        new_b_id
        and new_c_id
        and find_scene_paths(project_slug, new_b_id)
        and find_scene_paths(project_slug, new_c_id)
        and scene_id
        and not find_scene_paths(project_slug, scene_id)
    ):
        lineage_id = args.get("lineage_id")
        if lineage_id:
            from app.fs.scene_operations import _finish_lineage

            _finish_lineage(
                project_slug,
                op="split",
                parent_relpath="",
                order_index=0,
                input_ids=[str(scene_id)],
                output_ids=[str(new_b_id), str(new_c_id)],
                cut_pos=args.get("cut_pos") if isinstance(args.get("cut_pos"), int) else None,
                lineage_id=str(lineage_id),
                settings=settings,
            )
        return
    raise ValueError("Incomplete split_scene cannot be recovered without HTML halves")


def _recover_split_scene_slices(
    project_slug: str, args: dict[str, Any], *, settings: Settings
) -> None:
    from app.fs.tree import find_scene_paths

    scene_id = args.get("scene_id")
    if scene_id and not find_scene_paths(project_slug, str(scene_id)):
        return
    raise ValueError("Incomplete split_scene_slices cannot be recovered")


def _recover_chapter_edit_commit(
    project_slug: str, args: dict[str, Any], *, settings: Settings
) -> None:
    from app.fs.chapter_edit import active_session_path

    chapter_id = str(args.get("chapter_id") or "")
    if chapter_id and not active_session_path(project_slug, settings=settings).is_file():
        return
    raise ValueError("Incomplete chapter_edit_commit cannot be recovered")


def _recover_create_node(
    project_slug: str, args: dict[str, Any], *, settings: Settings
) -> None:
    from app.fs.tree import create_node, write_folder_meta, _read_folder

    kind = args["kind"]
    parent_relpath = args["parent_relpath"]
    after_id = args.get("after_id")
    new_id = args["new_id"]
    title = args.get("title")
    root = resolve_project(project_slug, settings)
    parent = root / parent_relpath
    if not parent.is_dir():
        raise FileNotFoundError(f"Parent missing for create recover: {parent_relpath}")

    exists = False
    if kind == "scene":
        exists = (parent / f"{new_id}.html").is_file()
    else:
        exists = (parent / new_id).is_dir()

    if not exists:
        create_node(
            project_slug,
            kind=kind,
            parent_relpath=parent_relpath,
            after_id=after_id,
            title=title,
            new_id=new_id,
            _ops=False,
            settings=settings,
        )
        return

    # Ensure listed in parent order
    meta = _read_folder(parent / "_folder.json")
    order = list(meta.get("order") or [])
    if new_id not in order:
        from app.fs.tree import _insert_after

        meta["order"] = _insert_after(order, new_id, after_id)
        write_folder_meta(parent, meta)


def _recover_move_node(
    project_slug: str, args: dict[str, Any], *, settings: Settings
) -> None:
    from app.fs.tree import move_node, write_folder_meta, _read_folder

    kind = args["kind"]
    node_id = args["id"]
    from_rel = args["from_parent_relpath"]
    to_rel = args["to_parent_relpath"]
    after_id = args.get("after_id")
    root = resolve_project(project_slug, settings)
    to_parent = root / to_rel
    from_parent = root / from_rel
    if not to_parent.is_dir():
        raise FileNotFoundError(f"Destination missing: {to_rel}")

    to_meta = _read_folder(to_parent / "_folder.json")
    to_order = list(to_meta.get("order") or [])
    if node_id in to_order:
        if from_parent.is_dir() and (from_parent / "_folder.json").is_file():
            from_meta = _read_folder(from_parent / "_folder.json")
            from_order = [x for x in from_meta.get("order") or [] if x != node_id]
            if from_order != list(from_meta.get("order") or []):
                from_meta["order"] = from_order
                write_folder_meta(from_parent, from_meta)
        return

    move_node(
        project_slug,
        kind=kind,
        node_id=node_id,
        from_parent_relpath=from_rel,
        to_parent_relpath=to_rel,
        after_id=after_id,
        _ops=False,
        settings=settings,
    )


def _recover_soft_delete_scene(
    project_slug: str, args: dict[str, Any], *, settings: Settings
) -> None:
    from app.fs.trash import soft_delete_scene, _scene_trash_path
    from app.fs.tree import find_scene_location

    scene_id = args["scene_id"]
    root = resolve_project(project_slug, settings)
    trash = _scene_trash_path(root, scene_id)
    loc = find_scene_location(project_slug, scene_id)
    if trash.is_file() and loc is None:
        return
    if loc is not None:
        soft_delete_scene(
            project_slug, scene_id, settings=settings, _ops=False
        )
        return
    if not trash.is_file() and loc is None:
        raise FileNotFoundError(
            f"Cannot recover soft_delete_scene {scene_id}: neither live nor trash"
        )


def _recover_soft_delete_chapter(
    project_slug: str, args: dict[str, Any], *, settings: Settings
) -> None:
    from app.fs.trash import soft_delete_chapter

    section_id = args["section_id"]
    chapter_id = args["chapter_id"]
    root = resolve_project(project_slug, settings)
    chapter_dir = root / f"manuscript/{section_id}/{chapter_id}"
    if not chapter_dir.is_dir():
        return
    soft_delete_chapter(
        project_slug,
        section_id,
        chapter_id,
        settings=settings,
        _ops=False,
    )


def _recover_soft_delete_section(
    project_slug: str, args: dict[str, Any], *, settings: Settings
) -> None:
    from app.fs.trash import soft_delete_section

    section_id = args["section_id"]
    root = resolve_project(project_slug, settings)
    section_dir = root / f"manuscript/{section_id}"
    if not section_dir.is_dir():
        return
    soft_delete_section(
        project_slug, section_id, settings=settings, _ops=False
    )


def _recover_restore_scene(
    project_slug: str, args: dict[str, Any], *, settings: Settings
) -> None:
    from app.fs.trash import restore_scene, _scene_trash_path
    from app.fs.tree import find_scene_location

    scene_id = args["scene_id"]
    root = resolve_project(project_slug, settings)
    if find_scene_location(project_slug, scene_id) is not None:
        trash = _scene_trash_path(root, scene_id)
        if trash.is_file():
            trash.unlink(missing_ok=True)
        return
    trash = _scene_trash_path(root, scene_id)
    if trash.is_file():
        restore_scene(project_slug, scene_id, settings=settings, _ops=False)
        return
    raise FileNotFoundError(f"Cannot recover restore_scene {scene_id}")


def _recover_empty_trash(project_slug: str, *, settings: Settings) -> None:
    from app.fs.trash import empty_trash

    empty_trash(project_slug, confirm=True, settings=settings, _ops=False)


def _recover_lore_create(
    project_slug: str, args: dict[str, Any], *, settings: Settings
) -> None:
    from app.fs import lore as lore_fs

    card_id = args["card_id"]
    category = args.get("category") or "character"
    root = resolve_project(project_slug, settings)
    path = lore_fs._card_path(root, category, card_id)  # noqa: SLF001
    if path.is_file():
        return
    # Cannot recreate without name payload — abort if missing
    name = args.get("name")
    if not name:
        raise ValueError("lore_create recovery missing name and card absent")
    lore_fs.create_card(
        project_slug,
        {"id": card_id, "category": category, "name": name},
        settings=settings,
        _ops=False,
    )


def _recover_lore_soft_delete(
    project_slug: str, args: dict[str, Any], *, settings: Settings
) -> None:
    from app.fs import lore as lore_fs

    card_id = args["card_id"]
    root = resolve_project(project_slug, settings)
    trash = lore_fs._trash_path(root, card_id)  # noqa: SLF001
    if trash.is_file():
        return
    try:
        lore_fs.get_card(project_slug, card_id, settings=settings)
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"Cannot recover lore_soft_delete {card_id}"
        ) from exc
    lore_fs.soft_delete_card(
        project_slug, card_id, settings=settings, _ops=False
    )


def _recover_lore_restore(
    project_slug: str, args: dict[str, Any], *, settings: Settings
) -> None:
    from app.fs import lore as lore_fs

    card_id = args["card_id"]
    root = resolve_project(project_slug, settings)
    trash = lore_fs._trash_path(root, card_id)  # noqa: SLF001
    try:
        lore_fs.get_card(project_slug, card_id, settings=settings)
        if trash.is_file():
            trash.unlink(missing_ok=True)
        return
    except FileNotFoundError:
        pass
    if trash.is_file():
        lore_fs.restore_card(
            project_slug, card_id, settings=settings, _ops=False
        )
        return
    raise FileNotFoundError(f"Cannot recover lore_restore {card_id}")
