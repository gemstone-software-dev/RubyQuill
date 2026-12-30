"""Custom path + shared collaboration: paths, link, lock request, bundles."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.fs.gitops import (
    head_sha,
    import_git_bundle,
    publish_git_bundle,
)
from app.fs.lock import LockService
from app.fs.paths import (
    CUSTOM_PATH_POINTER,
    has_custom_path,
    project_content_dir,
    project_local_dir,
    wal_dir,
)
from app.fs.project import ProjectService, create_project_layout, link_existing_project
from app.fs.restore_points import RestorePointService
from app.main import app


def test_custom_path_keeps_wal_local(settings, user_id, tmp_path):
    cloud = tmp_path / "cloud" / "My Novel"
    content = create_project_layout(
        user_id,
        title="Cloud Novel",
        settings=settings,
        custom_path=cloud,
        shared=False,
    )
    slug = "Cloud%20Novel"
    assert content == cloud.resolve()
    assert has_custom_path(slug, settings)
    assert (project_local_dir(slug, settings) / CUSTOM_PATH_POINTER).is_file()
    assert wal_dir(slug, settings).is_dir()
    assert not (cloud / "_wal").exists()
    assert (cloud / "rq.project_config.json").is_file()
    cfg = json.loads((cloud / "rq.project_config.json").read_text(encoding="utf-8"))
    assert cfg["owner"] == user_id
    assert cfg["shared"] is False


def test_default_project_uses_manuscripts_dir(settings, user_id):
    content = create_project_layout(
        user_id, title="Library Novel", settings=settings, shared=True
    )
    slug = "Library%20Novel"
    assert content.parent == settings.manuscripts_dir
    assert has_custom_path(slug, settings)
    assert (project_local_dir(slug, settings) / "_wal").is_dir()
    assert (project_local_dir(slug, settings) / ".git").is_dir()
    assert not (content / "_wal").exists()
    assert not (content / ".git").exists()
    cfg = json.loads((content / "rq.project_config.json").read_text(encoding="utf-8"))
    assert cfg["shared"] is True


def test_link_existing_project(settings, user_id, tmp_path):
    cloud = tmp_path / "drive" / "Linked"
    create_project_layout(
        user_id,
        title="Linked Book",
        settings=settings,
        custom_path=cloud,
    )
    # Simulate second machine: wipe local pointer, re-link
    import shutil

    slug = "Linked%20Book"
    shutil.rmtree(project_local_dir(slug, settings))
    linked = link_existing_project(cloud, settings)
    assert linked["slug"] == slug
    assert linked["custom_path"] is True
    assert has_custom_path(slug, settings)


def test_shared_lock_request_yield(settings, user_id, tmp_path):
    cloud = tmp_path / "sync" / "Shared"
    create_project_layout(
        user_id,
        title="Shared Work",
        settings=settings,
        custom_path=cloud,
        shared=True,
    )
    slug = "Shared%20Work"
    locks = LockService(settings)
    a = locks.open_project(
        user_id, slug, session_id="s1", tab_id="tab-a", machine_name="host-a"
    )
    assert a.mode == "read_write"
    assert a.lock.lock_id

    req = locks.create_request(
        slug,
        requester_user=user_id,
        requester_machine="host-b",
        requester_session_id="s2",
        requester_tab_id="tab-b",
    )
    status = locks.request_status(slug, req.req_id)
    assert status["status"] == "pending"

    rp = RestorePointService(settings).create(user_id, slug, "yield")
    locks.respond(
        slug,
        req_id=req.req_id,
        action="yield",
        holder_tab_id="tab-a",
        yield_git_sha=rp["git_sha"],
    )
    status = locks.request_status(slug, req.req_id)
    assert status["status"] == "yielded"
    assert status["yield_git_sha"] == rp["git_sha"]

    new_lock = locks.complete_yield_acquire(
        slug,
        req_id=req.req_id,
        user_id=user_id,
        session_id="s2",
        tab_id="tab-b",
        machine_name="host-b",
        expected_git_sha=rp["git_sha"],
    )
    assert new_lock.tab_id == "tab-b"
    assert new_lock.lock_id != a.lock.lock_id


def test_bundle_publish_import_roundtrip(settings, user_id, tmp_path):
    cloud = tmp_path / "sync" / "BundleProj"
    create_project_layout(
        user_id,
        title="Bundle Proj",
        settings=settings,
        custom_path=cloud,
        shared=True,
    )
    slug = "Bundle%20Proj"
    RestorePointService(settings).create(user_id, slug, "save")
    meta = publish_git_bundle(
        slug,
        user_name=user_id,
        machine_name="test-host",
        reason="save",
        settings=settings,
    )
    assert meta["git_sha"]
    assert (cloud / "_meta" / "rq-git.bundle").is_file()
    assert (cloud / "_meta" / "rq-git.json").is_file()

    result = import_git_bundle(slug, settings)
    assert result.status in ("noop", "fast_forward")
    assert head_sha(slug, settings) == meta["git_sha"]


def test_shared_toggle_api(settings, user_id, tmp_path, monkeypatch):
    cloud = tmp_path / "sync" / "ApiShared"
    create_project_layout(
        user_id,
        title="Api Shared",
        settings=settings,
        custom_path=cloud,
        shared=False,
    )
    slug = "Api%20Shared"
    client = TestClient(app)
    r = client.patch(
        f"/api/projects/{slug}/config",
        json={"shared": True},
    )
    assert r.status_code == 200
    assert r.json()["project"]["shared"] is True
