"""Project REST endpoints (slug-addressed)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Literal, Optional
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from app.auth import get_current_user
from app.fs.atomic import path_unlink
from app.fs.gitops import auto_commit, history_is_missing, import_git_bundle, init_project_repo
from app.fs.restore_points import RestorePointService, VALID_REASONS
from app.fs.backup_restore import (
    RestoreConflictError,
    RestoreValidationError,
    backup_download_filename,
    backup_project,
    restore_project,
)
from app.fs.cloud_backup import run_cloud_backup
from app.fs.lock import LockService
from app.fs.paths import normalize_api_slug, resolve_project
from app.fs.project import ProjectService, link_existing_project
from app.fs.tree import (
    create_node,
    ensure_matter_folders,
    load_manuscript_tree,
    load_matter_folder,
    move_node,
    reorder_children,
    update_break_title,
    update_folder_meta,
    update_folder_title,
    _node_to_dict,
)
from app.fs import trash as trash_fs
from app.fs.ops_wal import recover_ops
from app.compile.jobs import prune_compile_jobs

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _unlink_when_released(path: Path) -> None:
    """Delete a temp download after FileResponse closes it (Windows keeps a lock)."""
    import time

    for _ in range(8):
        try:
            path_unlink(path, missing_ok=True)
            return
        except PermissionError:
            time.sleep(0.05)
    try:
        path_unlink(path, missing_ok=True)
    except PermissionError:
        logger.debug("Backup zip still locked: %s", path)


class CreateProjectBody(BaseModel):
    title: str = Field(default="Untitled Manuscript", min_length=1)
    custom_path: Optional[str] = None
    shared: bool = False


class LinkProjectBody(BaseModel):
    path: str = Field(min_length=1)


class FolderForTitleBody(BaseModel):
    parent: str = Field(min_length=1)
    title: str = Field(min_length=1)


class OpenProjectBody(BaseModel):
    session_id: Optional[str] = None
    tab_id: Optional[str] = None


class ConfirmHistoryBody(BaseModel):
    confirm: bool = False


class ForceLockBody(BaseModel):
    session_id: Optional[str] = None
    tab_id: Optional[str] = None
    confirmed: bool = True


class HeartbeatBody(BaseModel):
    session_id: str
    tab_id: Optional[str] = None
    active: bool = True


class ReleaseLockBody(BaseModel):
    session_id: str
    tab_id: Optional[str] = None


class LockRequestBody(BaseModel):
    session_id: str
    tab_id: str


class LockRespondBody(BaseModel):
    req_id: str
    action: Literal["yield", "deny"]
    tab_id: str
    scene_id: Optional[str] = None
    body_html: Optional[str] = None
    title: Optional[str] = None


class LockCompleteBody(BaseModel):
    req_id: str
    session_id: str
    tab_id: str
    expected_git_sha: Optional[str] = None


class RenameProjectBody(BaseModel):
    title: str = Field(min_length=1)
    tab_id: Optional[str] = None


class DeleteProjectBody(BaseModel):
    confirm: bool = False
    tab_id: Optional[str] = None


class CloudBackupBody(BaseModel):
    tab_id: str = Field(min_length=1)
    force: bool = False
    lock_id: Optional[str] = None


class ReorderBody(BaseModel):
    folder_relpath: str
    order: list[str]


class FolderMetaBody(BaseModel):
    folder_relpath: str
    title: Optional[str] = Field(default=None, min_length=1)
    header_image: Optional[str] = None
    clear_header_image: bool = False
    subtitle: Optional[str] = None
    clear_subtitle: bool = False
    epigraph_quote: Optional[str] = None
    clear_epigraph_quote: bool = False
    epigraph_attribution: Optional[str] = None
    clear_epigraph_attribution: bool = False


class CreateNodeBody(BaseModel):
    kind: Literal["section", "chapter", "scene", "break"]
    parent_relpath: str
    after_id: Optional[str] = None
    title: Optional[str] = Field(default=None, min_length=1)


class MoveNodeBody(BaseModel):
    kind: Literal["section", "chapter", "scene", "break"]
    id: str
    from_parent_relpath: str
    to_parent_relpath: str
    after_id: Optional[str] = None


class DeleteNodeBody(BaseModel):
    kind: Literal["section", "chapter", "scene", "break"]
    id: str
    parent_relpath: Optional[str] = None
    section_id: Optional[str] = None


class BreakMetaBody(BaseModel):
    title: str = Field(min_length=1)


class ProjectConfigPatch(BaseModel):
    custom_styles: Optional[dict[str, Any]] = None
    project_fonts: Optional[list[dict[str, Any]]] = None
    footnote_placement: Optional[str] = None
    footnote_marker_style: Optional[Literal["ordinal", "symbol", "id"]] = None
    chapter_heading_format: Optional[
        Literal["bare-number", "chapter-number", "title", "chapter-number-title"]
    ] = None
    drop_caps: Optional[dict[str, Any]] = None
    compile_targets: Optional[list[str]] = None
    export_font_colors: Optional[bool] = None
    figure_caption_numbers: Optional[bool] = None
    docx_mode: Optional[Literal["manuscript", "book_import"]] = None
    docx_manuscript_font: Optional[Literal["times", "courier"]] = None
    docx_scene_break: Optional[Literal["vellum", "atticus"]] = None
    docx_embed_fonts: Optional[bool] = None
    manuscript_legal_name: Optional[str] = None
    manuscript_address: Optional[str] = None
    manuscript_phone: Optional[str] = None
    manuscript_email: Optional[str] = None
    manuscript_pronouns: Optional[str] = None
    manuscript_affiliations: Optional[str] = None
    html_profile: Optional[Literal["book", "blog"]] = None
    emoji_font_mono: Optional[str] = None
    emoji_font_color: Optional[str] = None
    emoji_export: Optional[Literal["auto", "color", "mono"]] = None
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
    major_break_ornament: Optional[str] = None
    default_chapter_header_image: Optional[str] = None
    lore_bfs: Optional[dict[str, Any]] = None
    author: Optional[str] = None
    shared: Optional[bool] = None
    title: Optional[str] = Field(default=None, min_length=1)
    typography: Optional[dict[str, Any]] = None
    print: Optional[dict[str, Any]] = None


class CommitBody(BaseModel):
    summary: str = "manual checkpoint"


class CreateRestorePointBody(BaseModel):
    reason: Literal["save", "close", "compare", "restore", "yield"]
    scene_id: Optional[str] = None
    body_html: Optional[str] = None
    title: Optional[str] = None
    label: Optional[str] = None


def _slug_param(raw: str) -> str:
    try:
        return normalize_api_slug(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _binder_tree_payload(project_slug: str) -> dict[str, Any]:
    ensure_matter_folders(project_slug)
    tree = load_manuscript_tree(project_slug)
    front = load_matter_folder(project_slug, "front_matter")
    back = load_matter_folder(project_slug, "back_matter")
    payload = tree.to_dict()
    payload["front_matter"] = _node_to_dict(front)
    payload["back_matter"] = _node_to_dict(back)
    return payload


@router.get("")
def list_projects() -> dict[str, Any]:
    user = get_current_user()
    projects = ProjectService().list_projects(user["id"])
    return {"user_id": user["id"], "projects": projects}


@router.post("")
def create_project(body: CreateProjectBody) -> dict[str, Any]:
    user = get_current_user()
    try:
        project = ProjectService().create(
            user["id"],
            body.title,
            custom_path=body.custom_path,
            shared=body.shared,
        )
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"project": project}


@router.post("/folder-for-title")
def folder_for_title(body: FolderForTitleBody) -> dict[str, str]:
    """Unused project folder under a parent the user picked."""
    from app.fs.paths import allocate_unused_dir

    parent = Path(body.parent).expanduser()
    try:
        parent = parent.resolve()
    except OSError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not parent.is_dir():
        raise HTTPException(status_code=400, detail=f"Folder not found: {parent}")
    return {"path": str(allocate_unused_dir(parent, body.title))}


@router.post("/link")
def link_project(body: LinkProjectBody) -> dict[str, Any]:
    try:
        project = link_existing_project(body.path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"project": project}


@router.post("/restore")
async def restore_backup(
    file: UploadFile = File(...),
    confirm_overwrite: bool = Form(False),
    new_title: Optional[str] = Form(None),
) -> dict[str, Any]:
    import tempfile

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file")
    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp_fh:
        tmp = Path(tmp_fh.name)
        tmp_fh.write(raw)
    try:
        result = restore_project(
            tmp,
            confirm_overwrite=confirm_overwrite,
            new_title=new_title,
        )
    except RestoreConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "warning": exc.warning,
                "path": exc.path,
                "title": exc.title,
                "slug": exc.slug,
                "confirm_overwrite_required": True,
            },
        ) from exc
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RestoreValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        tmp.unlink(missing_ok=True)
    return {
        "slug": result.slug,
        "title": result.title,
        "path": result.path,
        "overwritten": result.overwritten,
        "project": result.config,
    }


@router.get("/{slug}")
def get_project(slug: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        project = ProjectService().get(project_slug)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"project": project}


@router.get("/{slug}/config")
def get_project_config(slug: str) -> dict[str, Any]:
    return get_project(slug)


@router.patch("/{slug}/config")
def patch_project_config(slug: str, body: ProjectConfigPatch) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    patch = body.model_dump(exclude_unset=True)
    try:
        project = ProjectService().update(project_slug, patch)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"project": project}


@router.get("/{slug}/backup")
def backup_project_zip(slug: str) -> FileResponse:
    project_slug = _slug_param(slug)
    try:
        project = ProjectService().get(project_slug)
        path = backup_project(project_slug)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    filename = backup_download_filename(
        str(project.get("title") or ""),
        fallback=project_slug,
    )
    return FileResponse(
        path,
        media_type="application/zip",
        filename=filename,
        background=BackgroundTask(_unlink_when_released, path),
    )


@router.post("/{slug}/cloud-backup")
def cloud_backup_project(slug: str, body: CloudBackupBody) -> dict[str, Any]:
    """Upload a RubyQuill-backup zip to configured S3-compatible storage.

    Lock-holder only. Soft-fails with status=error rather than hard 5xx for
    remote/network problems so the editor can keep working.
    """
    project_slug = _slug_param(slug)
    try:
        resolve_project(project_slug)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    locks = LockService()
    lock = locks.read(project_slug)
    if lock is None or lock.tab_id != body.tab_id:
        raise HTTPException(
            status_code=403,
            detail="Only the lock holder can run cloud backup",
        )
    if locks.is_shared(project_slug):
        fence = locks.check_fence(project_slug, body.lock_id or lock.lock_id)
        if not fence.ok:
            raise HTTPException(
                status_code=409,
                detail=fence.message or "Lock fence check failed",
            )

    result = run_cloud_backup(project_slug, force=body.force)
    return result.to_dict()


@router.post("/{slug}/open")
def open_project(slug: str, body: OpenProjectBody) -> dict[str, Any]:
    user = get_current_user()
    project_slug = _slug_param(slug)
    try:
        resolve_project(project_slug)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    # Finish any structural ops interrupted by a crash before serving the tree.
    recover_ops(project_slug, user_id=user["id"])
    try:
        prune_compile_jobs(project_slug)
    except Exception:
        logger.exception("compile job prune failed for %s", project_slug)
    from app.fs.sync_detect import maybe_enable_shared

    maybe_enable_shared(project_slug)
    imported = import_git_bundle(project_slug)
    bundle_import = {
        "status": imported.status,
        "local_sha": imported.local_sha,
        "imported_sha": imported.imported_sha,
        "conflict_branch": imported.conflict_branch,
    }
    git_conflict = None
    if imported.status == "diverged":
        git_conflict = {
            "local_sha": imported.local_sha,
            "imported_sha": imported.imported_sha,
            "conflict_branch": imported.conflict_branch,
        }
    if history_is_missing(project_slug):
        project = ProjectService().get(project_slug)
        role_user = get_current_user(project_owner=str(project.get("owner") or ""))
        return {
            "mode": "read_only",
            "owned_by_caller": False,
            "message": (
                "Revision history is not on this computer yet. "
                "Wait for the folder to finish syncing, or confirm a new history."
            ),
            "lock": {
                "user_id": "",
                "session_id": "",
                "tab_id": "",
                "acquired_at": "",
                "heartbeat_at": "",
                "lock_id": "",
                "machine_name": "",
            },
            "caller_session_id": body.session_id or "",
            "caller_tab_id": body.tab_id or "",
            "shared": bool(project.get("shared")),
            "custom_path": bool(project.get("custom_path")),
            "role": role_user["role"],
            "bundle_import": bundle_import,
            "git_conflict": None,
            "history_missing": True,
            "tree": _binder_tree_payload(project_slug),
            "chapter_edit": None,
        }
    result = LockService().open_project(
        user["id"],
        project_slug,
        session_id=body.session_id,
        tab_id=body.tab_id,
        machine_name=user.get("machine", ""),
    )
    if result.mode == "read_write":
        from app.fs.break_migrate import migrate_scene_breaks

        migrate_scene_breaks(project_slug, user_id=user["id"])
    project = ProjectService().get(project_slug)
    role_user = get_current_user(project_owner=str(project.get("owner") or ""))
    return {
        "mode": result.mode,
        "owned_by_caller": result.owned_by_caller,
        "message": result.message,
        "lock": result.lock.to_dict(),
        "caller_session_id": result.caller_session_id,
        "caller_tab_id": result.caller_tab_id,
        "shared": bool(project.get("shared")),
        "custom_path": bool(project.get("custom_path")),
        "role": role_user["role"],
        "bundle_import": bundle_import,
        "git_conflict": git_conflict,
        "history_missing": False,
        "tree": _binder_tree_payload(project_slug),
        "chapter_edit": _active_chapter_edit(project_slug),
    }


@router.post("/{slug}/history/confirm")
def confirm_project_history(slug: str, body: ConfirmHistoryBody) -> dict[str, Any]:
    """Start a new local history when the manuscript has no repo and no bundle."""
    user = get_current_user()
    project_slug = _slug_param(slug)
    if not body.confirm:
        raise HTTPException(status_code=400, detail="confirm=true required")
    try:
        resolve_project(project_slug)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if not history_is_missing(project_slug):
        return {"started": False, "slug": project_slug}
    init_project_repo(project_slug, author_user_id=user["id"])
    return {"started": True, "slug": project_slug}


def _active_chapter_edit(project_slug: str) -> dict[str, Any] | None:
    from app.fs.chapter_edit import resume_chapter_edit

    try:
        return resume_chapter_edit(project_slug)
    except (OSError, ValueError, FileNotFoundError):
        return None


class ChapterEditCommitBody(BaseModel):
    body_html: str
    annotations: list[dict[str, Any]] = Field(default_factory=list)


class ChapterEditCheckpointBody(BaseModel):
    body_html: str


@router.post("/{slug}/chapters/{chapter_id}/edit/enter")
def chapter_edit_enter(slug: str, chapter_id: str) -> dict[str, Any]:
    from app.fs.chapter_edit import enter_chapter_edit

    project_slug = _slug_param(slug)
    try:
        return enter_chapter_edit(project_slug, chapter_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{slug}/chapters/{chapter_id}/edit/checkpoint")
def chapter_edit_checkpoint(
    slug: str, chapter_id: str, body: ChapterEditCheckpointBody
) -> dict[str, Any]:
    from app.fs.chapter_edit import checkpoint_chapter_edit

    project_slug = _slug_param(slug)
    try:
        return checkpoint_chapter_edit(
            project_slug, chapter_id, body_html=body.body_html
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{slug}/chapters/{chapter_id}/edit/commit")
def chapter_edit_commit(
    slug: str, chapter_id: str, body: ChapterEditCommitBody
) -> dict[str, Any]:
    from app.fs.chapter_edit import commit_chapter_edit

    project_slug = _slug_param(slug)
    try:
        result = commit_chapter_edit(
            project_slug,
            chapter_id,
            body_html=body.body_html,
            annotations=body.annotations,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    result["tree"] = _binder_tree_payload(project_slug)
    return result


@router.post("/{slug}/chapters/{chapter_id}/edit/discard")
def chapter_edit_discard(slug: str, chapter_id: str) -> dict[str, Any]:
    from app.fs.chapter_edit import discard_chapter_edit

    project_slug = _slug_param(slug)
    try:
        return discard_chapter_edit(project_slug, chapter_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/{slug}")
def rename_project(slug: str, body: RenameProjectBody) -> dict[str, Any]:
    user = get_current_user()
    project_slug = _slug_param(slug)
    try:
        project = ProjectService().rename(
            project_slug,
            body.title,
            tab_id=body.tab_id,
            user_id=user["id"],
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"project": project}


@router.delete("/{slug}")
def delete_project(
    slug: str,
    confirm: bool = False,
    tab_id: Optional[str] = None,
) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        ProjectService().delete(project_slug, tab_id=tab_id, confirm=confirm)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"deleted": True, "slug": project_slug}


@router.post("/{slug}/lock/force")
def force_lock(slug: str, body: ForceLockBody) -> dict[str, Any]:
    user = get_current_user()
    project_slug = _slug_param(slug)
    try:
        result = LockService().force_acquire(
            user["id"],
            project_slug,
            session_id=body.session_id,
            tab_id=body.tab_id,
            machine_name=user.get("machine", ""),
            confirmed=body.confirmed,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    imported = import_git_bundle(project_slug)
    return {
        "lock": result.lock.to_dict(),
        "previous": result.previous.to_dict() if result.previous else None,
        "bundle_import": {
            "status": imported.status,
            "local_sha": imported.local_sha,
            "imported_sha": imported.imported_sha,
            "conflict_branch": imported.conflict_branch,
        },
    }


@router.post("/{slug}/lock/heartbeat")
def heartbeat(slug: str, body: HeartbeatBody) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        lock = LockService().heartbeat(
            project_slug,
            body.session_id,
            tab_id=body.tab_id,
            active=body.active,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return {"lock": lock.to_dict()}


@router.post("/{slug}/lock/release")
def release_lock(slug: str, body: ReleaseLockBody) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    ok = LockService().release(
        project_slug, body.session_id, tab_id=body.tab_id
    )
    if not ok:
        raise HTTPException(status_code=403, detail="Tab does not hold the lock")
    return {"released": True}


@router.post("/{slug}/lock/request")
def lock_request(slug: str, body: LockRequestBody) -> dict[str, Any]:
    user = get_current_user()
    project_slug = _slug_param(slug)
    try:
        req = LockService().create_request(
            project_slug,
            requester_user=user["id"],
            requester_machine=user.get("machine", ""),
            requester_session_id=body.session_id,
            requester_tab_id=body.tab_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"request": req.to_dict()}


@router.get("/{slug}/lock/request/{req_id}")
def lock_request_status(slug: str, req_id: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    return LockService().request_status(project_slug, req_id)


@router.post("/{slug}/lock/respond")
def lock_respond(slug: str, body: LockRespondBody) -> dict[str, Any]:
    user = get_current_user()
    project_slug = _slug_param(slug)
    locks = LockService()
    yield_git_sha = None
    try:
        if body.action == "yield":
            # Flush restore point + bundle before marking yield
            rp = RestorePointService().create(
                user["id"],
                project_slug,
                "yield",
                scene_id=body.scene_id,
                body_html=body.body_html,
                title=body.title,
            )
            yield_git_sha = rp.get("git_sha")
            lock = locks.respond(
                project_slug,
                req_id=body.req_id,
                action="yield",
                holder_tab_id=body.tab_id,
                yield_git_sha=yield_git_sha,
            )
            return {
                "lock": lock.to_dict(),
                "restore_point": rp,
                "mode": "read_only",
            }
        lock = locks.respond(
            project_slug,
            req_id=body.req_id,
            action="deny",
            holder_tab_id=body.tab_id,
        )
        return {"lock": lock.to_dict(), "mode": "read_write"}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{slug}/lock/complete")
def lock_complete(slug: str, body: LockCompleteBody) -> dict[str, Any]:
    """Requester finishes acquisition after a yield (fetch bundle first)."""
    user = get_current_user()
    project_slug = _slug_param(slug)
    imported = import_git_bundle(project_slug)
    if body.expected_git_sha and imported.imported_sha:
        if imported.status == "diverged":
            return {
                "acquired": False,
                "git_conflict": {
                    "local_sha": imported.local_sha,
                    "imported_sha": imported.imported_sha,
                    "conflict_branch": imported.conflict_branch,
                },
            }
        if (
            imported.status not in ("noop", "fast_forward", "initialized")
            or (
                body.expected_git_sha
                and imported.local_sha != body.expected_git_sha
                and imported.imported_sha != body.expected_git_sha
            )
        ):
            # Still waiting for sync / objects
            if imported.status == "missing":
                raise HTTPException(
                    status_code=409,
                    detail="Git bundle not synced yet",
                )
    try:
        lock = LockService().complete_yield_acquire(
            project_slug,
            req_id=body.req_id,
            user_id=user["id"],
            session_id=body.session_id,
            tab_id=body.tab_id,
            machine_name=user.get("machine", ""),
            expected_git_sha=body.expected_git_sha,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {
        "acquired": True,
        "lock": lock.to_dict(),
        "mode": "read_write",
        "tree": _binder_tree_payload(project_slug),
    }


@router.get("/{slug}/tree")
def get_tree(slug: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        return _binder_tree_payload(project_slug)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/{slug}/tree/reorder")
def reorder(slug: str, body: ReorderBody) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    root = resolve_project(project_slug)
    folder = (root / body.folder_relpath).resolve()
    if not str(folder).startswith(str(root.resolve())):
        raise HTTPException(status_code=400, detail="Invalid folder path")
    try:
        meta = reorder_children(folder, body.order)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"folder": meta}


@router.post("/{slug}/front-matter/formats/{fmt}")
def create_front_matter_format(slug: str, fmt: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    from app.fs.epub_matter import create_format_folder

    try:
        created = create_format_folder(project_slug, fmt)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {**created, "tree": _binder_tree_payload(project_slug)}


@router.delete("/{slug}/front-matter/formats/{fmt}")
def delete_front_matter_format(slug: str, fmt: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    from app.fs.epub_matter import delete_format_folder

    try:
        delete_format_folder(project_slug, fmt)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "tree": _binder_tree_payload(project_slug)}


@router.post("/{slug}/tree/nodes")
def create_tree_node(slug: str, body: CreateNodeBody) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        ensure_matter_folders(project_slug)
        result = create_node(
            project_slug,
            kind=body.kind,
            parent_relpath=body.parent_relpath,
            after_id=body.after_id,
            title=body.title,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result


@router.post("/{slug}/tree/move")
def move_tree_node(slug: str, body: MoveNodeBody) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        result = move_node(
            project_slug,
            kind=body.kind,
            node_id=body.id,
            from_parent_relpath=body.from_parent_relpath,
            to_parent_relpath=body.to_parent_relpath,
            after_id=body.after_id,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, FileExistsError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result


@router.post("/{slug}/tree/delete")
def delete_tree_node(slug: str, body: DeleteNodeBody) -> dict[str, Any]:
    """Soft-delete scene(s)/break(s) to trash; cascade for section/chapter."""
    project_slug = _slug_param(slug)
    try:
        if body.kind == "scene":
            item = trash_fs.soft_delete_scene(project_slug, body.id)
            return {"trashed": [item]}
        if body.kind == "break":
            item = trash_fs.soft_delete_break(project_slug, body.id)
            return {"trashed": [item]}
        if body.kind == "chapter":
            if not body.section_id:
                raise HTTPException(
                    status_code=400, detail="section_id required for chapter delete"
                )
            return trash_fs.soft_delete_chapter(
                project_slug, body.section_id, body.id
            )
        if body.kind == "section":
            return trash_fs.soft_delete_section(project_slug, body.id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    raise HTTPException(status_code=400, detail="Unknown kind")


@router.patch("/{slug}/tree/breaks/{break_id}")
def patch_break_meta(slug: str, break_id: str, body: BreakMetaBody) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        meta = update_break_title(project_slug, break_id, body.title)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"meta": meta}


@router.get("/{slug}/trash")
def list_trash(slug: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        items = trash_fs.list_trash(project_slug)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"items": items}


@router.get("/{slug}/trash/{item_id}")
def get_trash_item(slug: str, item_id: str) -> dict[str, Any]:
    """Preview a trashed scene (body_html) or break. Lore/image → 404."""
    project_slug = _slug_param(slug)
    try:
        return trash_fs.get_trash_item(project_slug, item_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/{slug}/trash")
def empty_trash(slug: str, confirm: bool = False) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        result = trash_fs.empty_trash(project_slug, confirm=confirm)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return result


@router.post("/{slug}/trash/{item_id}/restore")
def restore_trash_item(slug: str, item_id: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    root = resolve_project(project_slug)
    scene_trash = root / "_trash" / f"{item_id}.scene.json"
    break_trash = root / "_trash" / f"{item_id}.break.json"
    lore_trash = root / "_trash" / f"{item_id}.lore.json"
    image_trash = root / "_trash" / f"{item_id}.image.json"
    rights_trash = root / "_trash" / f"{item_id}.rights.json"
    try:
        if scene_trash.is_file():
            return {"type": "scene", "item": trash_fs.restore_scene(project_slug, item_id)}
        if break_trash.is_file():
            return {"type": "break", "item": trash_fs.restore_break(project_slug, item_id)}
        if lore_trash.is_file():
            from app.fs import lore as lore_fs

            card = lore_fs.restore_card(project_slug, item_id)
            return {"type": "lore_card", "item": card}
        if image_trash.is_file():
            from app.fs import assets as assets_fs

            item = assets_fs.restore_image(project_slug, item_id)
            return {"type": "image", "item": item}
        if rights_trash.is_file():
            from app.fs import rights as rights_fs

            item = rights_fs.restore_rights_file(project_slug, item_id)
            return {"type": "rights", "item": item}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    raise HTTPException(status_code=404, detail="Trash item not found")


@router.patch("/{slug}/tree/folder")
def patch_folder(slug: str, body: FolderMetaBody) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    root = resolve_project(project_slug)
    folder = (root / body.folder_relpath).resolve()
    if not str(folder).startswith(str(root.resolve())):
        raise HTTPException(status_code=400, detail="Invalid folder path")
    if not folder.is_dir():
        raise HTTPException(status_code=404, detail="Folder not found")

    kwargs: dict[str, Any] = {}
    if body.title is not None:
        kwargs["title"] = body.title
    if body.clear_header_image:
        kwargs["header_image"] = None
    elif body.header_image is not None:
        kwargs["header_image"] = body.header_image
    if body.clear_subtitle:
        kwargs["subtitle"] = None
    elif body.subtitle is not None:
        kwargs["subtitle"] = body.subtitle
    if body.clear_epigraph_quote:
        kwargs["epigraph_quote"] = None
    elif body.epigraph_quote is not None:
        kwargs["epigraph_quote"] = body.epigraph_quote
    if body.clear_epigraph_attribution:
        kwargs["epigraph_attribution"] = None
    elif body.epigraph_attribution is not None:
        kwargs["epigraph_attribution"] = body.epigraph_attribution

    if not kwargs:
        raise HTTPException(status_code=400, detail="No folder fields to update")
    try:
        meta = update_folder_meta(folder, **kwargs)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"folder": meta}


@router.post("/{slug}/git/commit")
def git_commit(slug: str, body: CommitBody) -> dict[str, Any]:
    user = get_current_user()
    project_slug = _slug_param(slug)
    try:
        result = auto_commit(user["id"], project_slug, summary=body.summary)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "committed": result.committed,
        "message": result.message,
        "sha": result.sha,
    }


@router.get("/{slug}/restore-points")
def list_restore_points(slug: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        points = RestorePointService().list_points(project_slug)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"restore_points": points}


@router.post("/{slug}/restore-points")
def create_restore_point(slug: str, body: CreateRestorePointBody) -> dict[str, Any]:
    user = get_current_user()
    project_slug = _slug_param(slug)
    if body.reason not in VALID_REASONS:
        raise HTTPException(status_code=400, detail="Invalid reason")
    try:
        point = RestorePointService().create(
            user["id"],
            project_slug,
            body.reason,
            scene_id=body.scene_id,
            body_html=body.body_html,
            title=body.title,
            label=body.label,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"restore_point": point}


@router.get("/{slug}/restore-points/{rp_id}/scenes/{scene_id}")
def get_scene_at_restore_point(slug: str, rp_id: str, scene_id: str) -> dict[str, Any]:
    project_slug = _slug_param(slug)
    try:
        return RestorePointService().scene_at_point(project_slug, rp_id, scene_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{slug}/restore-points/{rp_id}/scenes/{scene_id}/restore")
def restore_scene_from_point(slug: str, rp_id: str, scene_id: str) -> dict[str, Any]:
    user = get_current_user()
    project_slug = _slug_param(slug)
    try:
        return RestorePointService().restore_scene(
            user["id"], project_slug, rp_id, scene_id
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
