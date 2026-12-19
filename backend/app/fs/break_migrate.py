"""Promote legacy in-scene minor/major breaks to binder scenes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.config import Settings, get_settings
from app.fs.atomic import atomic_write_text
from app.fs.break_html import rewrite_none_to_spacer, split_on_structural_breaks
from app.fs.paths import PROJECT_CONFIG_NAME, resolve_project
from app.fs.restore_points import RestorePointService
from app.fs.scene_operations import split_scene_into_slices
from app.fs.scenes import SceneService
from app.fs.tree import (
    FolderNode,
    SceneNode,
    ensure_matter_folders,
    load_manuscript_tree,
    load_matter_folder,
)

FLAG = "scene_breaks_as_scenes"


def _read_config(root: Path) -> dict[str, Any]:
    with open(root / PROJECT_CONFIG_NAME, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("Invalid project config")
    return data


def _write_config(root: Path, data: dict[str, Any]) -> None:
    atomic_write_text(
        root / PROJECT_CONFIG_NAME,
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
    )


def _iter_scene_ids(project_slug: str) -> list[str]:
    ids: list[str] = []
    tree = load_manuscript_tree(project_slug)
    for section in tree.root.children:
        if not isinstance(section, FolderNode):
            continue
        for chapter in section.children:
            if not isinstance(chapter, FolderNode):
                continue
            for child in chapter.children:
                if isinstance(child, SceneNode) and not child.epub_role:
                    ids.append(child.id)
    ensure_matter_folders(project_slug)
    for kind in ("front_matter", "back_matter"):
        folder = load_matter_folder(project_slug, kind)  # type: ignore[arg-type]
        for child in folder.children:
            if isinstance(child, SceneNode) and not child.epub_role:
                ids.append(child.id)
            elif isinstance(child, FolderNode):
                for nested in child.children:
                    if isinstance(nested, SceneNode) and not nested.epub_role:
                        ids.append(nested.id)
    return ids


def migrate_scene_breaks(
    project_slug: str,
    *,
    user_id: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """One-time promotion of in-scene minor/major pills. Idempotent via flag."""
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    config = _read_config(root)
    if config.get(FLAG) is True:
        return {"migrated": False, "scenes": []}

    RestorePointService(settings).create(user_id, project_slug, "save")

    svc = SceneService(settings)
    changed: list[str] = []
    # Snapshot ids first; splits replace live ids as we go.
    for scene_id in list(_iter_scene_ids(project_slug)):
        try:
            doc = svc.load(user_id, project_slug, scene_id)
        except FileNotFoundError:
            continue
        body = doc.body_html or ""
        slices = split_on_structural_breaks(body)
        rewritten = rewrite_none_to_spacer(body)
        if len(slices) >= 2:
            split_scene_into_slices(
                project_slug,
                scene_id,
                slices,
                undoable=False,
                settings=settings,
            )
            changed.append(scene_id)
            continue
        next_body = rewritten
        if slices:
            next_body = slices[0]["html"]
        if next_body != body:
            svc.checkpoint(
                user_id,
                project_slug,
                scene_id,
                body_html=next_body or "<p></p>",
                title=doc.title,
                summary="migrate scene break markers",
            )
            changed.append(scene_id)

    config = _read_config(root)
    config[FLAG] = True
    _write_config(root, config)
    return {"migrated": True, "scenes": changed}
