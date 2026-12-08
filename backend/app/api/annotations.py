"""Annotation REST endpoints (``<scene_id>.annotations/<id>.json`` beside scenes)."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.fs import annotations as ann_fs
from app.fs.paths import normalize_api_slug

router = APIRouter(prefix="/api/projects/{slug}", tags=["annotations"])


class CreateAnnotationBody(BaseModel):
    body: str = Field(min_length=1)
    from_pos: int = Field(alias="from", ge=0)
    to_pos: int = Field(alias="to", ge=0)
    quote: str = ""
    prefix: str = ""
    suffix: str = ""

    model_config = {"populate_by_name": True}


class AnchorPatch(BaseModel):
    from_pos: Optional[int] = Field(default=None, alias="from")
    to_pos: Optional[int] = Field(default=None, alias="to")
    quote: Optional[str] = None
    prefix: Optional[str] = None
    suffix: Optional[str] = None

    model_config = {"populate_by_name": True}


class PatchAnnotationBody(BaseModel):
    body: Optional[str] = None
    resolved: Optional[bool] = None
    anchor: Optional[AnchorPatch] = None


def _slug_param(raw: str) -> str:
    try:
        return normalize_api_slug(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/scenes/{scene_id}/annotations")
def list_scene_annotations(slug: str, scene_id: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        items = ann_fs.list_for_scene(project_slug, scene_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"annotations": items}


@router.post("/scenes/{scene_id}/annotations")
def create_scene_annotation(
    slug: str, scene_id: str, body: CreateAnnotationBody
) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    if body.to_pos < body.from_pos:
        raise HTTPException(status_code=400, detail="to must be >= from")
    try:
        ann = ann_fs.create_annotation(
            project_slug,
            scene_id,
            body=body.body,
            from_pos=body.from_pos,
            to_pos=body.to_pos,
            quote=body.quote,
            prefix=body.prefix,
            suffix=body.suffix,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"annotation": ann}


@router.patch("/annotations/{annotation_id}")
def patch_annotation(
    slug: str, annotation_id: str, body: PatchAnnotationBody
) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    patch = body.model_dump(exclude_unset=True, by_alias=False)
    if "anchor" in patch and body.anchor is not None:
        anchor = body.anchor.model_dump(exclude_unset=True, by_alias=False)
        # Map from_pos/to_pos back to from/to for FS layer
        mapped: dict[str, Any] = {}
        if "from_pos" in anchor:
            mapped["from"] = anchor["from_pos"]
        if "to_pos" in anchor:
            mapped["to"] = anchor["to_pos"]
        for key in ("quote", "prefix", "suffix"):
            if key in anchor:
                mapped[key] = anchor[key]
        patch["anchor"] = mapped
    try:
        ann = ann_fs.update_annotation(project_slug, annotation_id, patch)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"annotation": ann}


@router.delete("/annotations/{annotation_id}")
def delete_annotation(slug: str, annotation_id: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        ann_fs.delete_annotation(project_slug, annotation_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True, "id": annotation_id}
