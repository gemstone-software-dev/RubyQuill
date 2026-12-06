"""Story Bible / lore card REST endpoints."""

from __future__ import annotations

from typing import Any, Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.fs import lore as lore_fs
from app.fs.paths import normalize_api_slug

router = APIRouter(prefix="/api/projects/{slug}/lore", tags=["lore"])

LoreCategory = Literal["character", "location", "lore"]


class RelationshipBody(BaseModel):
    target_id: str
    relation: str = "related to"


class CreateLoreBody(BaseModel):
    category: LoreCategory = "character"
    name: str = Field(min_length=1)
    aliases: list[str] = Field(default_factory=list)
    role: str = ""
    include_in_glossary: bool = True
    glossary_blurb: str = ""
    attributes: dict[str, str] = Field(default_factory=dict)
    relationships: list[RelationshipBody] = Field(default_factory=list)
    description: str = ""
    backstory: str = ""
    slug: Optional[str] = None


class PatchLoreBody(BaseModel):
    category: Optional[LoreCategory] = None
    name: Optional[str] = None
    aliases: Optional[list[str]] = None
    role: Optional[str] = None
    include_in_glossary: Optional[bool] = None
    glossary_blurb: Optional[str] = None
    attributes: Optional[dict[str, str]] = None
    relationships: Optional[list[RelationshipBody]] = None
    description: Optional[str] = None
    backstory: Optional[str] = None
    slug: Optional[str] = None


def _slug_param(raw: str) -> str:
    try:
        return normalize_api_slug(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _card_payload(body: CreateLoreBody | PatchLoreBody) -> dict[str, Any]:
    data = body.model_dump(exclude_unset=True)
    if "relationships" in data and data["relationships"] is not None:
        data["relationships"] = [
            r if isinstance(r, dict) else r.model_dump()
            for r in data["relationships"]
        ]
    return data


@router.get("")
def list_lore(
    slug: str,
    category: Optional[LoreCategory] = Query(default=None),
    trashed: bool = Query(default=False),
) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        if trashed:
            cards = lore_fs.list_trashed_cards(project_slug)
        else:
            cards = lore_fs.list_cards(project_slug, category=category)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"cards": cards}


@router.get("/context")
def lore_context(slug: str, scene_id: str = Query(...)) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        return lore_fs.lore_bfs_context(project_slug, scene_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("")
def create_lore(slug: str, body: CreateLoreBody) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        card = lore_fs.create_card(project_slug, _card_payload(body))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"card": card}


@router.get("/{card_id}")
def get_lore(slug: str, card_id: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        card = lore_fs.get_card(project_slug, card_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"card": card}


@router.patch("/{card_id}")
def patch_lore(slug: str, card_id: str, body: PatchLoreBody) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        card = lore_fs.update_card(project_slug, card_id, _card_payload(body))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"card": card}


@router.delete("/{card_id}")
def delete_lore(slug: str, card_id: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        card = lore_fs.soft_delete_card(project_slug, card_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"card": card}


@router.post("/{card_id}/restore")
def restore_lore(slug: str, card_id: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        card = lore_fs.restore_card(project_slug, card_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"card": card}
