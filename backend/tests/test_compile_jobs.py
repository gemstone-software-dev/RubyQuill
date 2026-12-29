"""Compile job retention and leftover cleanup."""

from __future__ import annotations

import json
import logging
import sys
import threading
from pathlib import Path

from fastapi.testclient import TestClient

from app.compile.jobs import (
    COMPILE_JOB_KEEP,
    _active_jobs,
    _active_lock,
    get_job,
    prune_compile_jobs,
    start_compile,
)
from app.config import Settings
from app.fs.paths import resolve_project
from app.main import app


def _patch_settings(settings: Settings, monkeypatch) -> None:
    def _get() -> Settings:
        return settings

    for mod_name in list(sys.modules):
        if not mod_name.startswith("app."):
            continue
        mod = sys.modules.get(mod_name)
        if mod is not None and hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", _get)
    monkeypatch.setattr("app.config.get_settings", _get)


def _seed_job(
    root: Path,
    job_id: str,
    *,
    status: str,
    created_at: str,
    with_dir: bool = True,
) -> None:
    jobs = root / "_exports" / "jobs"
    jobs.mkdir(parents=True, exist_ok=True)
    payload = {
        "id": job_id,
        "status": status,
        "created_at": created_at,
        "updated_at": created_at,
    }
    (jobs / f"{job_id}.json").write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )
    if with_dir:
        job_dir = root / "_exports" / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        (job_dir / "artifact.bin").write_bytes(b"artifact")


def test_prune_keeps_newest_finished_jobs(project, settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    root = resolve_project(slug, settings)
    ids = [f"job-{i}" for i in range(5)]
    for i, job_id in enumerate(ids):
        _seed_job(
            root,
            job_id,
            status="done" if i % 2 == 0 else "error",
            created_at=f"2026-12-20T0{i}:00:00+00:00",
        )

    removed = prune_compile_jobs(slug, settings=settings)
    assert removed == 2
    kept = ids[-COMPILE_JOB_KEEP:]
    dropped = ids[:-COMPILE_JOB_KEEP]
    for job_id in kept:
        assert (root / "_exports" / "jobs" / f"{job_id}.json").is_file()
        assert (root / "_exports" / job_id).is_dir()
    for job_id in dropped:
        assert not (root / "_exports" / "jobs" / f"{job_id}.json").exists()
        assert not (root / "_exports" / job_id).exists()
    assert (root / "_exports" / "jobs").is_dir()


def test_prune_protects_live_job_and_marks_stale(
    project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    root = resolve_project(slug, settings)
    _seed_job(
        root,
        "live-job",
        status="running",
        created_at="2026-12-20T01:00:00+00:00",
    )
    _seed_job(
        root,
        "stale-job",
        status="running",
        created_at="2026-12-20T00:00:00+00:00",
    )
    for i in range(3):
        _seed_job(
            root,
            f"done-{i}",
            status="done",
            created_at=f"2026-12-20T1{i}:00:00+00:00",
        )

    with _active_lock:
        _active_jobs[slug] = "live-job"
    try:
        prune_compile_jobs(slug, settings=settings)
    finally:
        with _active_lock:
            _active_jobs.pop(slug, None)

    live = json.loads(
        (root / "_exports" / "jobs" / "live-job.json").read_text(encoding="utf-8")
    )
    assert live["status"] == "running"
    assert (root / "_exports" / "live-job").is_dir()
    assert not (root / "_exports" / "jobs" / "stale-job.json").exists()
    assert not (root / "_exports" / "stale-job").exists()
    for i in range(3):
        assert (root / "_exports" / "jobs" / f"done-{i}.json").is_file()


def test_prune_deletes_orphan_dirs_and_keeps_reserved(
    project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    root = resolve_project(slug, settings)
    _seed_job(
        root,
        "kept-job",
        status="done",
        created_at="2026-12-20T12:00:00+00:00",
    )
    orphan = root / "_exports" / "italic-verify-subtitle"
    orphan.mkdir(parents=True, exist_ok=True)
    (orphan / "leftover.pdf").write_bytes(b"%PDF")
    optimize = root / "_exports" / "asset_optimize" / "jobs"
    optimize.mkdir(parents=True, exist_ok=True)
    (optimize / "opt.json").write_text("{}\n", encoding="utf-8")

    prune_compile_jobs(slug, settings=settings)

    assert not orphan.exists()
    assert (root / "_exports" / "jobs" / "kept-job.json").is_file()
    assert (optimize / "opt.json").is_file()


def test_failed_compile_is_logged_once(
    project, settings, monkeypatch, caplog
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]

    def _boom(*_args, **_kwargs):
        raise RuntimeError("no manuscript today")

    monkeypatch.setattr("app.compile.jobs.build_compile_ir", _boom)
    # A finished job drops itself from _threads, so catch the thread at start.
    started: list[threading.Thread] = []
    real_start = threading.Thread.start

    def _start(thread: threading.Thread) -> None:
        started.append(thread)
        real_start(thread)

    monkeypatch.setattr(threading.Thread, "start", _start)
    job_id = start_compile(slug, targets=["html"], settings=settings)["id"]
    for thread in started:
        thread.join(timeout=30)
        assert not thread.is_alive()

    errors = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert len(errors) == 1
    assert errors[0].name == "app.compile.jobs"
    assert job_id in errors[0].getMessage()
    assert slug in errors[0].getMessage()
    assert "no manuscript today" in str(errors[0].exc_info[1])

    job = get_job(slug, job_id, settings=settings)
    assert job["status"] == "error"
    assert job["error"] == "no manuscript today"


def test_open_project_prunes_old_compile_jobs(
    project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    root = resolve_project(slug, settings)
    for i in range(4):
        _seed_job(
            root,
            f"open-{i}",
            status="done",
            created_at=f"2026-12-20T0{i}:00:00+00:00",
        )

    client = TestClient(app)
    opened = client.post(f"/api/projects/{slug}/open", json={})
    assert opened.status_code == 200, opened.text
    assert not (root / "_exports" / "jobs" / "open-0.json").exists()
    assert not (root / "_exports" / "open-0").exists()
    for i in range(1, 4):
        assert (root / "_exports" / "jobs" / f"open-{i}.json").is_file()
