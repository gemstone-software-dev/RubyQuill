"""On-disk compile jobs + thread offload."""

from __future__ import annotations

import json
import logging
import shutil
import threading
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.compile.hub import publish_threadsafe
from app.compile.ir import build_compile_ir
from app.compile.profiles.book import compile_html_to_zip
from app.compile.profiles.docx import compile_docx
from app.compile.profiles.epub import compile_epub
from app.compile.profiles.pdf import compile_pdf
from app.compile.seed import ensure_export_layout
from app.config import Settings, get_settings
from app.fs.atomic import atomic_write_text, read_text_retry
from app.fs.backup_restore import download_basename
from app.fs.paths import resolve_project
from app.fs.project import ProjectService
from app.uuid7 import uuid7_str

logger = logging.getLogger(__name__)

_active_lock = threading.Lock()
_active_jobs: dict[str, str] = {}  # slug -> job_id
_threads: dict[str, threading.Thread] = {}

SUPPORTED_TARGETS = frozenset({"html", "epub", "pdf", "docx"})
COMPILE_JOB_KEEP = 3
_RESERVED_EXPORT_DIRS = frozenset({"jobs", "asset_optimize"})
_LIVE_STATUSES = frozenset({"queued", "running"})
_FINISHED_STATUSES = frozenset({"done", "error"})


class CompileBusyError(RuntimeError):
    def __init__(self, job_id: str) -> None:
        super().__init__(f"Compile already running: {job_id}")
        self.job_id = job_id


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _jobs_dir(root: Path) -> Path:
    path = root / "_exports" / "jobs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _job_path(root: Path, job_id: str) -> Path:
    return _jobs_dir(root) / f"{job_id}.json"


def _write_job(root: Path, job: dict[str, Any]) -> None:
    path = _job_path(root, job["id"])
    atomic_write_text(
        path, json.dumps(job, indent=2, ensure_ascii=False) + "\n"
    )


def get_job(
    project_slug: str,
    job_id: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    root = resolve_project(project_slug, settings)
    path = _job_path(root, job_id)
    try:
        return json.loads(read_text_retry(path))
    except FileNotFoundError as exc:
        # #region agent log
        try:
            import json as _json, time as _time, os as _os
            _cause = exc.__cause__ or exc
            _payload = {"sessionId": "e3e12c", "runId": "pre-fix", "hypothesisId": "A,B,C,D", "location": "jobs.py:get_job", "message": "get_job FileNotFoundError", "data": {"job_id": job_id, "slug": project_slug, "path_exists": path.exists(), "root_exists": root.exists(), "cause_type": type(_cause).__name__, "cause": str(_cause), "winerror": getattr(_cause, "winerror", None), "jobs_dir": [p.name for p in path.parent.glob("*.json")] if path.parent.is_dir() else []}, "timestamp": int(_time.time() * 1000)}
            with open(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-e3e12c.log", "a", encoding="utf-8") as _fh:
                _fh.write(_json.dumps(_payload) + "\n")
        except Exception:
            pass
        # #endregion
        raise FileNotFoundError(f"Compile job not found: {job_id}") from exc


def _update_job(root: Path, job: dict[str, Any], **patch: Any) -> dict[str, Any]:
    job.update(patch)
    job["updated_at"] = _now_iso()
    _write_job(root, job)
    return job


def compile_job_is_live(project_slug: str, job_id: str) -> bool:
    """True when this slug's worker thread still owns ``job_id``."""
    with _active_lock:
        return _active_jobs.get(project_slug) == job_id


def _live_compile_job_id(project_slug: str) -> str | None:
    with _active_lock:
        return _active_jobs.get(project_slug)


def _job_sort_key(job: dict[str, Any]) -> tuple[str, str]:
    return (str(job.get("created_at") or ""), str(job.get("id") or ""))


def _delete_compile_job(root: Path, job_id: str) -> None:
    job_dir = root / "_exports" / job_id
    if job_dir.is_dir():
        shutil.rmtree(job_dir, ignore_errors=True)
    (_jobs_dir(root) / f"{job_id}.json").unlink(missing_ok=True)


def prune_compile_jobs(
    project_slug: str,
    *,
    settings: Settings | None = None,
    keep: int = COMPILE_JOB_KEEP,
) -> int:
    """Keep the newest finished compile jobs; drop leftovers. Returns delete count."""
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    ensure_export_layout(root)
    exports = root / "_exports"
    live_id = _live_compile_job_id(project_slug)
    keep_n = max(0, int(keep))

    finished: list[dict[str, Any]] = []
    jobs_dir = _jobs_dir(root)
    for path in jobs_dir.glob("*.json"):
        try:
            job = json.loads(read_text_retry(path))
        except (OSError, json.JSONDecodeError):
            logger.warning("skipping unreadable compile job %s", path)
            continue
        if not isinstance(job, dict):
            continue
        job_id = str(job.get("id") or path.stem)
        job["id"] = job_id
        status = str(job.get("status") or "")
        if job_id == live_id:
            continue
        if status in _LIVE_STATUSES:
            _update_job(
                root,
                job,
                status="error",
                message="Compile interrupted",
                error="Compile interrupted",
            )
            status = "error"
        if status in _FINISHED_STATUSES or status not in _LIVE_STATUSES:
            finished.append(job)

    finished.sort(key=_job_sort_key)
    keep_ids = {str(job["id"]) for job in finished[-keep_n:]} if keep_n else set()
    if live_id:
        keep_ids.add(live_id)

    removed = 0
    for job in finished:
        job_id = str(job["id"])
        if job_id in keep_ids:
            continue
        # #region agent log
        try:
            import json as _json, time as _time
            _payload = {"sessionId": "e3e12c", "runId": "pre-fix", "hypothesisId": "C", "location": "jobs.py:prune_compile_jobs", "message": "pruning compile job", "data": {"job_id": job_id, "live_id": live_id, "keep_ids": sorted(keep_ids), "status": job.get("status"), "slug": project_slug}, "timestamp": int(_time.time() * 1000)}
            with open(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-e3e12c.log", "a", encoding="utf-8") as _fh:
                _fh.write(_json.dumps(_payload) + "\n")
        except Exception:
            pass
        # #endregion
        _delete_compile_job(root, job_id)
        removed += 1

    if exports.is_dir():
        for child in exports.iterdir():
            if not child.is_dir() or child.name in _RESERVED_EXPORT_DIRS:
                continue
            if child.name in keep_ids or child.name == live_id:
                continue
            json_path = jobs_dir / f"{child.name}.json"
            if json_path.is_file():
                continue
            shutil.rmtree(child, ignore_errors=True)
            removed += 1
    return removed


def _normalize_targets(targets: list[str] | None) -> list[str]:
    raw = [t.lower().strip() for t in (targets or ["html"]) if t and t.strip()]
    cleaned: list[str] = []
    for t in raw:
        if t not in cleaned:
            cleaned.append(t)
    if not cleaned:
        cleaned = ["html"]
    return cleaned


def run_compile_job(
    project_slug: str,
    job_id: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    ensure_export_layout(root)
    try:
        job = get_job(project_slug, job_id, settings=settings)
    except FileNotFoundError as exc:
        # #region agent log
        try:
            import json as _json, time as _time
            _payload = {"sessionId": "e3e12c", "runId": "pre-fix", "hypothesisId": "D", "location": "jobs.py:run_compile_job", "message": "worker get_job missing", "data": {"job_id": job_id, "slug": project_slug, "error": str(exc)}, "timestamp": int(_time.time() * 1000)}
            with open(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-e3e12c.log", "a", encoding="utf-8") as _fh:
                _fh.write(_json.dumps(_payload) + "\n")
        except Exception:
            pass
        # #endregion
        raise
    targets = _normalize_targets(job.get("targets"))
    include_raw = job.get("include_ids")
    include_ids: set[str] | None = None
    if isinstance(include_raw, list):
        include_ids = {str(x) for x in include_raw}
    overrides = job.get("overrides") if isinstance(job.get("overrides"), dict) else None

    def progress(percent: int, message: str) -> None:
        _update_job(
            root,
            job,
            status="running",
            percent=percent,
            message=message,
        )
        publish_threadsafe(
            project_slug,
            {
                "type": "compile_progress",
                "job_id": job_id,
                "status": "running",
                "percent": percent,
                "message": message,
            },
        )

    try:
        _update_job(root, job, status="running", percent=1, message="Starting")
        publish_threadsafe(
            project_slug,
            {
                "type": "compile_progress",
                "job_id": job_id,
                "status": "running",
                "percent": 1,
                "message": "Starting",
            },
        )

        progress(5, "Building manuscript IR")
        ir = build_compile_ir(
            project_slug,
            settings=settings,
            include_ids=include_ids,
            config_override=overrides,
        )

        members: list[dict[str, Any]] = []
        n = len(targets)
        for i, target in enumerate(targets):
            base_pct = 10 + int(80 * i / max(n, 1))

            def target_progress(pct: int, msg: str, *, _base=base_pct, _i=i) -> None:
                scaled = _base + int((pct / 100) * (80 / max(n, 1)))
                progress(min(95, scaled), f"{targets[_i]}: {msg}")

            if target == "html":
                result = compile_html_to_zip(
                    project_slug,
                    job_id,
                    settings=settings,
                    progress=target_progress,
                    include_ids=include_ids,
                    config_override=overrides,
                    ir=ir,
                )
            elif target == "epub":
                result = compile_epub(
                    project_slug,
                    job_id,
                    settings=settings,
                    progress=target_progress,
                    include_ids=include_ids,
                    config_override=overrides,
                    ir=ir,
                )
            elif target == "pdf":
                result = compile_pdf(
                    project_slug,
                    job_id,
                    settings=settings,
                    progress=target_progress,
                    include_ids=include_ids,
                    config_override=overrides,
                    ir=ir,
                )
            elif target == "docx":
                result = compile_docx(
                    project_slug,
                    job_id,
                    settings=settings,
                    progress=target_progress,
                    include_ids=include_ids,
                    config_override=overrides,
                    ir=ir,
                )
            else:
                raise ValueError(f"Unsupported compile target: {target}")
            members.append(
                {
                    "target": target,
                    "artifact_name": result.get("artifact_name"),
                    "artifact_path": result.get("artifact_path"),
                    "size": result.get("size"),
                }
            )

        if len(members) == 1:
            artifact_path = members[0]["artifact_path"]
            artifact_name = members[0]["artifact_name"]
        else:
            try:
                cfg = ProjectService(settings).get(project_slug)
            except FileNotFoundError:
                cfg = {}
            book_title = str(cfg.get("book_title") or "").strip()
            title = book_title or str(cfg.get("title") or "") or project_slug
            artifact_name = (
                f"{download_basename(title, fallback=project_slug)}-compile.zip"
            )
            wrapper = root / "_exports" / job_id / f"{job_id}-bundle.zip"
            if wrapper.exists():
                wrapper.unlink()
            with zipfile.ZipFile(wrapper, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for m in members:
                    src = Path(m["artifact_path"])
                    if src.is_file():
                        zf.write(src, m["artifact_name"] or src.name)
            artifact_path = str(wrapper)

        _update_job(
            root,
            job,
            status="done",
            percent=100,
            message="Done",
            artifact_name=artifact_name,
            artifact_path=artifact_path,
            artifacts=members,
            warnings=list(ir.warnings),
            error=None,
        )
        publish_threadsafe(
            project_slug,
            {
                "type": "compile_progress",
                "job_id": job_id,
                "status": "done",
                "percent": 100,
                "message": "Done",
                "artifact_name": artifact_name,
                "warnings": list(ir.warnings),
            },
        )
        return job
    except Exception as exc:
        _update_job(
            root,
            job,
            status="error",
            message=str(exc),
            error=str(exc),
        )
        publish_threadsafe(
            project_slug,
            {
                "type": "compile_progress",
                "job_id": job_id,
                "status": "error",
                "percent": job.get("percent") or 0,
                "message": str(exc),
                "error": str(exc),
            },
        )
        raise
    finally:
        with _active_lock:
            if _active_jobs.get(project_slug) == job_id:
                _active_jobs.pop(project_slug, None)
            _threads.pop(job_id, None)
        try:
            prune_compile_jobs(project_slug, settings=settings)
        except Exception:
            logger.exception("compile job prune failed for %s", project_slug)


# Back-compat alias
run_html_compile_job = run_compile_job


def _compile_thread(project_slug: str, job_id: str, *, settings: Settings) -> None:
    """Thread target: log failures, since nothing is left to catch them."""
    try:
        run_compile_job(project_slug, job_id, settings=settings)
    except Exception:
        logger.exception("compile job %s failed for %s", job_id, project_slug)


def start_compile(
    project_slug: str,
    *,
    targets: list[str] | None = None,
    profile: str = "book",
    include_ids: list[str] | None = None,
    overrides: dict[str, Any] | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    ensure_export_layout(root)

    cleaned_targets = _normalize_targets(targets)
    unsupported = [t for t in cleaned_targets if t not in SUPPORTED_TARGETS]
    if unsupported:
        raise ValueError(
            f"Unsupported compile targets: {unsupported}. "
            f"Supported: {sorted(SUPPORTED_TARGETS)}"
        )

    with _active_lock:
        existing = _active_jobs.get(project_slug)
        if existing:
            raise CompileBusyError(existing)
        job_id = uuid7_str()
        job = {
            "id": job_id,
            "project_slug": project_slug,
            "targets": cleaned_targets,
            "profile": profile or "book",
            "include_ids": include_ids,
            "overrides": overrides or {},
            "status": "queued",
            "percent": 0,
            "message": "Queued",
            "artifact_name": None,
            "artifact_path": None,
            "artifacts": None,
            "warnings": [],
            "error": None,
            "created_at": _now_iso(),
            "updated_at": _now_iso(),
        }
        _write_job(root, job)
        _active_jobs[project_slug] = job_id

        thread = threading.Thread(
            target=_compile_thread,
            args=(project_slug, job_id),
            kwargs={"settings": settings},
            name=f"compile-{job_id}",
            daemon=True,
        )
        _threads[job_id] = thread
        thread.start()

    return job


def start_html_compile(
    project_slug: str,
    *,
    profile: str = "book",
    settings: Settings | None = None,
) -> dict[str, Any]:
    return start_compile(
        project_slug, targets=["html"], profile=profile, settings=settings
    )


def artifact_path_for_job(
    project_slug: str,
    job_id: str,
    *,
    settings: Settings | None = None,
) -> Path:
    job = get_job(project_slug, job_id, settings=settings)
    raw = job.get("artifact_path")
    if not raw:
        raise FileNotFoundError("Compile artifact not ready")
    path = Path(raw)
    root = resolve_project(project_slug, settings).resolve()
    resolved = path.resolve()
    if not str(resolved).startswith(str(root)):
        raise ValueError("Invalid artifact path")
    if not resolved.is_file():
        raise FileNotFoundError("Compile artifact missing")
    return resolved
