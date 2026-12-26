"""Image and font asset REST endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app.fs import assets as assets_fs
from app.fs import fonts as fonts_fs
from app.fs import image_optimize as image_optimize_fs
from app.fs.paths import normalize_api_slug

router = APIRouter(prefix="/api/projects", tags=["assets"])


def _slug_param(raw: str) -> str:
    try:
        return normalize_api_slug(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class GoogleFontBody(BaseModel):
    family: str = Field(min_length=1)
    weights: list[int] = Field(default_factory=lambda: [400, 700])


@router.get("/{slug}/assets/images")
def list_images(slug: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        items = assets_fs.list_images(project_slug)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"images": items}


@router.post("/{slug}/assets/images")
async def upload_image(
    slug: str,
    file: UploadFile = File(...),
    optimize: str | None = Form(default=None),
) -> Any:
    project_slug = _slug_param(slug)
    raw = await file.read()
    do_optimize = image_optimize_fs.parse_optimize_flag(optimize)
    try:
        if not do_optimize:
            item = assets_fs.save_image(
                project_slug, file.filename or "image.png", raw
            )
            return {"image": item}
        job = image_optimize_fs.start_optimize(
            project_slug, file.filename or "image.png", raw
        )
        return JSONResponse(
            status_code=202,
            content={"job_id": job["id"], "job": job},
        )
    except image_optimize_fs.AssetOptimizeBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/{slug}/assets/images/{name}")
async def replace_image(
    slug: str,
    name: str,
    file: UploadFile = File(...),
    optimize: str | None = Form(default=None),
) -> Any:
    """Overwrite an existing image, keeping its stored filename."""
    project_slug = _slug_param(slug)
    raw = await file.read()
    do_optimize = image_optimize_fs.parse_optimize_flag(optimize)
    incoming = file.filename or name
    try:
        assets_fs.resolve_image_file(project_slug, name)
        if not do_optimize:
            item = assets_fs.replace_image(
                project_slug,
                name,
                raw,
                incoming_filename=incoming,
            )
            return {"image": item}
        job = image_optimize_fs.start_optimize(
            project_slug,
            incoming,
            raw,
            replace_name=name,
        )
        return JSONResponse(
            status_code=202,
            content={"job_id": job["id"], "job": job},
        )
    except image_optimize_fs.AssetOptimizeBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{slug}/assets/images/jobs/{job_id}")
def image_optimize_job_status(slug: str, job_id: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        job = image_optimize_fs.get_job(project_slug, job_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"job": job}


@router.get("/{slug}/assets/images/{name}")
def serve_image(slug: str, name: str) -> FileResponse:
    project_slug = _slug_param(slug)
    try:
        path = assets_fs.resolve_image_file(project_slug, name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return FileResponse(path)


@router.delete("/{slug}/assets/images/{name}")
def delete_image(slug: str, name: str) -> dict[str, Any]:
    """Soft-delete an image into project trash."""
    project_slug = _slug_param(slug)
    try:
        item = assets_fs.soft_delete_image(project_slug, name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"item": item}


@router.get("/{slug}/assets/fonts/{path:path}")
def serve_font(slug: str, path: str) -> FileResponse:
    project_slug = _slug_param(slug)
    parts = [p for p in path.split("/") if p and p not in {".", ".."}]
    try:
        file_path = assets_fs.resolve_font_file(project_slug, parts)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return FileResponse(file_path, media_type="font/woff2")


@router.get("/{slug}/fonts")
def list_fonts(slug: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        project_fonts = fonts_fs.ensure_project_font_licenses(project_slug)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "core": fonts_fs.list_core_fonts(),
        "emoji": fonts_fs.list_emoji_fonts(),
        "project_fonts": project_fonts,
    }


@router.post("/{slug}/fonts/google")
async def add_google_font(slug: str, body: GoogleFontBody) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        entry = await fonts_fs.download_google_font(
            project_slug, body.family, body.weights
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # network / remote errors
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"font": entry, "project_fonts": fonts_fs.list_project_fonts(project_slug)}


@router.post("/{slug}/fonts/upload")
async def upload_font(
    slug: str,
    family: str = Form(...),
    license_ack: str = Form(...),
    files: list[UploadFile] = File(...),
    license_file: UploadFile | None = File(default=None),
) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    ack = str(license_ack).strip().lower() in {"1", "true", "yes", "on"}
    font_blobs: list[tuple[str, bytes]] = []
    for upload in files:
        raw = await upload.read()
        font_blobs.append((upload.filename or "font.ttf", raw))
    license_text: str | None = None
    if license_file is not None:
        lic_raw = await license_file.read()
        if lic_raw:
            license_text = lic_raw.decode("utf-8", errors="replace")
    try:
        entry = fonts_fs.upload_project_font(
            project_slug,
            family=family,
            font_files=font_blobs,
            license_ack=ack,
            license_text=license_text,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"font": entry, "project_fonts": fonts_fs.list_project_fonts(project_slug)}


@router.delete("/{slug}/fonts/{font_id}")
def delete_font(slug: str, font_id: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        ok = fonts_fs.delete_project_font(project_slug, font_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if not ok:
        raise HTTPException(status_code=404, detail="Font not found")
    return {"deleted": True, "project_fonts": fonts_fs.list_project_fonts(project_slug)}
