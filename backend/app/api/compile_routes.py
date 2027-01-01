"""Compile / export job endpoints."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app.compile.config_override import (
    validate_compile_isbn_config,
    validate_compile_overrides,
)
from app.compile.jobs import (
    CompileBusyError,
    SUPPORTED_TARGETS,
    artifact_path_for_job,
    get_job,
    start_compile,
)
from app.compile.seed import ensure_export_layout, reset_front_matter_templates
from app.fs.paths import normalize_api_slug, resolve_project
from app.fs.project import ProjectService

router = APIRouter(prefix="/api/projects/{slug}/compile", tags=["compile"])


class CompileOverrides(BaseModel):
    book_title: Optional[str] = None
    book_subtitle: Optional[str] = None
    content_note: Optional[str] = None
    dedication: Optional[str] = None
    copyright: Optional[str] = None
    imprint_name: Optional[str] = None
    isbn: Optional[str] = None
    isbns: Optional[list[dict[str, Any]]] = None
    edition: Optional[str] = None
    printer_line: Optional[str] = None
    imprint_logo: Optional[str] = None
    cover_image: Optional[str] = None
    html_profile: Optional[str] = None
    export_font_colors: Optional[bool] = None
    major_break_ornament: Optional[str] = None
    default_chapter_header_image: Optional[str] = None
    print: Optional[dict[str, Any]] = None
    footnote_placement: Optional[str] = None
    footnote_marker_style: Optional[str] = None
    emoji_export: Optional[str] = None
    emoji_font_mono: Optional[str] = None
    emoji_font_color: Optional[str] = None
    chapter_heading_format: Optional[str] = None
    docx_mode: Optional[str] = None
    docx_manuscript_font: Optional[str] = None
    docx_scene_break: Optional[str] = None
    docx_embed_fonts: Optional[Any] = None
    manuscript_legal_name: Optional[str] = None
    manuscript_address: Optional[str] = None
    manuscript_phone: Optional[str] = None
    manuscript_email: Optional[str] = None
    manuscript_pronouns: Optional[str] = None
    manuscript_affiliations: Optional[str] = None


class CompileStartBody(BaseModel):
    targets: list[str] = Field(default_factory=lambda: ["html"])
    profile: Optional[str] = "book"
    include_ids: Optional[list[str]] = None
    overrides: Optional[CompileOverrides] = None


def _slug_param(raw: str) -> str:
    try:
        return normalize_api_slug(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("")
def start_compile_route(slug: str, body: CompileStartBody) -> JSONResponse:
    project_slug = _slug_param(slug)
    try:
        ProjectService().get(project_slug)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    targets = [t.lower().strip() for t in (body.targets or ["html"])]
    unsupported = [t for t in targets if t not in SUPPORTED_TARGETS]
    if unsupported:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported compile targets: {unsupported}. "
                f"Supported: {sorted(SUPPORTED_TARGETS)}."
            ),
        )

    overrides = body.overrides.model_dump(exclude_unset=True) if body.overrides else None
    try:
        validate_compile_overrides(overrides)
        validate_compile_isbn_config(ProjectService().get(project_slug), overrides)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        job = start_compile(
            project_slug,
            targets=targets,
            profile=body.profile or "book",
            include_ids=body.include_ids,
            overrides=overrides,
        )
    except CompileBusyError as exc:
        raise HTTPException(
            status_code=409,
            detail={"message": str(exc), "job_id": exc.job_id},
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return JSONResponse(
        status_code=202,
        content={"job_id": job["id"], "job": job},
    )


@router.post("/reset-front-matter")
@router.post("/reset-epub-front-matter")
def reset_front_matter(slug: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        ProjectService().get(project_slug)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    root = resolve_project(project_slug)
    ensure_export_layout(root)
    reset_front_matter_templates(project_slug)
    return {
        "ok": True,
        "path": str(root / "front_matter" / "variations" / "default"),
    }


@router.get("/{job_id}")
def compile_job_status(slug: str, job_id: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        job = get_job(project_slug, job_id)
    except FileNotFoundError as exc:
        # #region agent log
        try:
            import json as _json, time as _time
            _payload = {"sessionId": "e3e12c", "runId": "pre-fix", "hypothesisId": "A,B,C,D", "location": "compile_routes.py:compile_job_status", "message": "compile status 404", "data": {"slug": project_slug, "job_id": job_id, "detail": str(exc), "cause": str(exc.__cause__) if exc.__cause__ else None}, "timestamp": int(_time.time() * 1000)}
            with open(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-e3e12c.log", "a", encoding="utf-8") as _fh:
                _fh.write(_json.dumps(_payload) + "\n")
        except Exception:
            pass
        # #endregion
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"job": job}


@router.get("/{job_id}/download")
def compile_job_download(slug: str, job_id: str) -> FileResponse:
    project_slug = _slug_param(slug)
    try:
        job = get_job(project_slug, job_id)
        path = artifact_path_for_job(project_slug, job_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    name = job.get("artifact_name") or path.name
    lower = str(name).lower()
    if lower.endswith(".epub"):
        media = "application/epub+zip"
    elif lower.endswith(".pdf"):
        media = "application/pdf"
    elif lower.endswith(".docx"):
        media = (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
    else:
        media = "application/zip"
    return FileResponse(path, filename=name, media_type=media)
