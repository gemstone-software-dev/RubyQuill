"""Rights & permissions file REST endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.fs import rights as rights_fs
from app.fs.paths import normalize_api_slug

router = APIRouter(prefix="/api/projects", tags=["rights"])


def _slug_param(raw: str) -> str:
    try:
        return normalize_api_slug(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class NoteBody(BaseModel):
    note: str = ""


@router.get("/{slug}/rights")
def list_rights(slug: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        items = rights_fs.list_rights(project_slug)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"files": items}


@router.post("/{slug}/rights")
async def upload_rights_file(
    slug: str,
    file: UploadFile = File(...),
    note: str | None = Form(default=None),
) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    raw = await file.read(rights_fs.MAX_RIGHTS_BYTES + 1)
    try:
        item = rights_fs.save_rights_file(
            project_slug, file.filename or "file.pdf", raw, note=note
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        status = 413 if len(raw) > rights_fs.MAX_RIGHTS_BYTES else 400
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    return {"file": item}


@router.get("/{slug}/rights/{name}")
def serve_rights_file(slug: str, name: str, download: bool = False) -> FileResponse:
    project_slug = _slug_param(slug)
    try:
        path = rights_fs.resolve_rights_file(project_slug, name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    inline_type = rights_fs.INLINE_MEDIA_TYPES.get(Path(path.name).suffix.lower())
    if inline_type and not download:
        return FileResponse(
            path,
            media_type=inline_type,
            content_disposition_type="inline",
            filename=path.name,
            headers={"X-Content-Type-Options": "nosniff"},
        )
    return FileResponse(
        path,
        media_type="application/octet-stream",
        filename=path.name,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.put("/{slug}/rights/{name}/note")
def update_rights_note(slug: str, name: str, body: NoteBody) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        item = rights_fs.set_note(project_slug, name, body.note)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"file": item}


@router.delete("/{slug}/rights/{name}")
def delete_rights_file(slug: str, name: str) -> dict[str, Any]:
    """Soft-delete a rights file into project trash."""
    project_slug = _slug_param(slug)
    try:
        item = rights_fs.soft_delete_rights_file(project_slug, name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"item": item}
