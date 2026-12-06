"""User preferences API."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter
from pydantic import BaseModel

from app.fs.preferences import load_preferences, patch_preferences

router = APIRouter(prefix="/api/preferences", tags=["preferences"])


class TypographyRule(BaseModel):
    trigger: str
    replacement: str
    enabled: bool = True


class TypographyPatch(BaseModel):
    builtin: Optional[dict[str, bool]] = None
    custom: Optional[list[TypographyRule]] = None


class PreferencesPatch(BaseModel):
    typography: Optional[TypographyPatch] = None


@router.get("")
def get_preferences() -> dict[str, Any]:
    return {"preferences": load_preferences(create_if_missing=True)}


@router.patch("")
def update_preferences(body: PreferencesPatch) -> dict[str, Any]:
    patch = body.model_dump(exclude_unset=True)
    return {"preferences": patch_preferences(patch)}
