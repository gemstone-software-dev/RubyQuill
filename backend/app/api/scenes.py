"""Scene REST endpoints — load, checkpoint, WAL steps."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.auth import get_current_user
from app.fs.paths import normalize_api_slug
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


def _slug_param(raw: str) -> str:
    try:
        return normalize_api_slug(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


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
