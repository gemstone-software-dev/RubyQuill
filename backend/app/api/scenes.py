"""Scene REST endpoints — load, checkpoint, WAL steps, combine/split."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.auth import get_current_user
from app.fs.paths import normalize_api_slug
from app.fs import lineage as lineage_fs
from app.fs.lineage import LineageStale
from app.fs.scene_operations import combine_scenes, split_scene
from app.fs.scenes import SceneService

router = APIRouter(prefix="/api/projects/{slug}/scenes", tags=["scenes"])


class CheckpointBody(BaseModel):
    body_html: str
    title: Optional[str] = None
    git_commit: bool = False
    summary: str = "manual checkpoint"


class StepsBody(BaseModel):
    steps: list[dict[str, Any]] = Field(default_factory=list)
    parent_checkpoint: Optional[str] = None


class MetaBody(BaseModel):
    title: Optional[str] = None
    status: Optional[str] = None
    pov: Optional[str] = None
    setting: Optional[str] = None
    notes: Optional[str] = None
    summary: Optional[str] = None


class CombineBody(BaseModel):
    scene_a_id: str
    scene_b_id: str


class SplitBody(BaseModel):
    scene_id: str
    before_html: str
    after_html: str
    cut_pos: int = Field(ge=1)
    major_break: bool = False


def _slug_param(raw: str) -> str:
    try:
        return normalize_api_slug(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/combine")
def combine_scene_pair(slug: str, body: CombineBody) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        return combine_scenes(
            project_slug, body.scene_a_id, body.scene_b_id
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/split")
def split_scene_at_caret(slug: str, body: SplitBody) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        return split_scene(
            project_slug,
            body.scene_id,
            before_html=body.before_html,
            after_html=body.after_html,
            cut_pos=body.cut_pos,
            major_break=body.major_break,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/lineage/undo-state")
def lineage_undo_state(slug: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    return lineage_fs.undo_state(project_slug)


@router.post("/lineage/undo")
def lineage_undo(slug: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        return lineage_fs.undo_lineage(project_slug)
    except LineageStale as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/lineage/redo")
def lineage_redo(slug: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        return lineage_fs.redo_lineage(project_slug)
    except LineageStale as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/xrefs/anchors")
def list_xref_anchors(slug: str) -> dict[str, Any]:
    from app.compile.xrefs import list_project_anchors

    project_slug = _slug_param(slug)
    return {"anchors": list_project_anchors(project_slug)}


@router.get("/{scene_id}")
def get_scene(slug: str, scene_id: str) -> dict[str, Any]:
    user = get_current_user()
    project_slug = _slug_param(slug)
    try:
        doc = SceneService().load(user["id"], project_slug, scene_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "id": doc.id,
        "title": doc.title,
        "html": doc.html,
        "body_html": doc.body_html,
        "meta": doc.meta,
        "html_path": doc.html_path,
        "meta_path": doc.meta_path,
        "last_checkpoint_id": doc.last_checkpoint_id,
        "recovery_steps": doc.recovery_steps,
    }


@router.post("/{scene_id}/checkpoint")
def checkpoint_scene(
    slug: str,
    scene_id: str,
    body: CheckpointBody,
) -> dict[str, Any]:
    user = get_current_user()
    project_slug = _slug_param(slug)
    try:
        result = SceneService().checkpoint(
            user["id"],
            project_slug,
            scene_id,
            body_html=body.body_html,
            title=body.title,
            git_commit=body.git_commit,
            summary=body.summary,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return result


@router.post("/{scene_id}/wal/steps")
def append_wal_steps(
    slug: str,
    scene_id: str,
    body: StepsBody,
) -> dict[str, Any]:
    user = get_current_user()
    project_slug = _slug_param(slug)
    try:
        entry = SceneService().append_steps(
            user["id"],
            project_slug,
            scene_id,
            steps=body.steps,
            parent_checkpoint=body.parent_checkpoint,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"entry": entry}


@router.patch("/{scene_id}/meta")
def patch_scene_meta(
    slug: str,
    scene_id: str,
    body: MetaBody,
) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    patch = body.model_dump(exclude_unset=True)
    if not patch:
        raise HTTPException(status_code=400, detail="No metadata fields provided")
    try:
        meta = SceneService().update_meta(project_slug, scene_id, patch)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"meta": meta}
