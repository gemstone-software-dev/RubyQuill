"""Global font catalog endpoints (core + Google search)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.fs import fonts as fonts_fs

router = APIRouter(prefix="/api/fonts", tags=["fonts"])


@router.get("/core")
def core_fonts() -> dict[str, Any]:
    return {"fonts": fonts_fs.list_core_fonts()}


@router.get("/emoji")
def emoji_fonts() -> dict[str, Any]:
    return {"fonts": fonts_fs.list_emoji_fonts()}


@router.get("/google/search")
async def google_search(
    q: str = Query("", min_length=0),
    limit: int = Query(25, ge=1, le=100),
) -> dict[str, Any]:
    try:
        hits = await fonts_fs.search_google_fonts(q, limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"results": hits}
