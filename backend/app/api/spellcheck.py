"""Spellcheck REST endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.fs.paths import normalize_api_slug
from app.fs import spellcheck as spell_fs

router = APIRouter(prefix="/api/projects/{slug}/spellcheck", tags=["spellcheck"])


class SpellcheckBody(BaseModel):
    words: list[str] = Field(default_factory=list)


class DictionaryBody(BaseModel):
    word: str = Field(min_length=1)


def _slug_param(raw: str) -> str:
    try:
        return normalize_api_slug(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("")
def spellcheck(slug: str, body: SpellcheckBody) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        return spell_fs.check_words(project_slug, body.words)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — surface dict load errors
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/dictionary")
def add_dictionary_word(slug: str, body: DictionaryBody) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        word = spell_fs.add_project_word(project_slug, body.word)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"word": word}
