"""Session store, exclusive tab locks, rename/delete, restore-as."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.fs.backup_restore import backup_project, restore_project
from app.fs.lock import LockService
from app.fs.paths import PROJECT_CONFIG_NAME
from app.fs.project import ProjectService, create_project_layout
from app.fs.sessions import (
    LEGACY_COOKIE_NAME,
    current_session_cookie_name,
    purge_expired_sessions,
    read_session,
    session_path,
    session_cookie_name,
    write_session,
)
from app.main import app


def _patch_settings(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    def _get() -> Settings:
        return settings

    for mod_name in (
        "app.config",
        "app.fs.paths",
        "app.fs.project",
        "app.fs.sync_detect",
        "app.fs.lock",
        "app.fs.sessions",
        "app.fs.backup_restore",
        "app.fs.tree",
        "app.fs.epub_matter",
        "app.main",
        "app.api.projects",
        "app.api.session_routes",
    ):
        mod = sys.modules.get(mod_name)
        if mod is not None and hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", _get)
    monkeypatch.setattr("app.config.get_settings", _get)


def test_session_ensure_creates_store_and_cookie(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)

    resp = client.post("/api/session")
    assert resp.status_code == 200
    body = resp.json()["session"]
    sid = body["session_id"]
    assert sid
    cookie_name = current_session_cookie_name()
    assert cookie_name in resp.cookies
    assert resp.cookies[cookie_name] == sid
    assert session_path(sid).is_file()
    stored = read_session(sid)
    assert stored is not None
    assert stored["session_id"] == sid

    again = client.get("/api/session")
    assert again.status_code == 200
    assert again.json()["session"]["session_id"] == sid


def test_session_legacy_cookie_migrates_to_instance_cookie(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    sid = "legacy-session-id"
    write_session(
        {
            "session_id": sid,
            "user_id": "local_admin",
            "created_at": "2026-01-01T00:00:00+00:00",
            "last_seen_at": "2026-01-01T00:00:00+00:00",
            "active_tab_id": None,
            "open_project_slug": None,
        }
    )
    client.cookies.set(LEGACY_COOKIE_NAME, sid)

    resp = client.get("/api/session")
    assert resp.status_code == 200
    cookie_name = current_session_cookie_name()
    assert resp.cookies[cookie_name] == sid
    assert resp.cookies.get(LEGACY_COOKIE_NAME) is None


def test_session_patch_tab_and_project(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    created = client.post("/api/session")
    sid = created.json()["session"]["session_id"]

    patched = client.patch(
        "/api/session",
        json={"active_tab_id": "tab-a", "open_project_slug": "My%20Book"},
    )
    assert patched.status_code == 200
    doc = patched.json()["session"]
    assert doc["session_id"] == sid
    assert doc["active_tab_id"] == "tab-a"
    assert doc["open_project_slug"] == "My%20Book"

    cleared = client.patch("/api/session", json={"clear_project": True})
    assert cleared.json()["session"]["open_project_slug"] is None


def test_session_store_gc_by_ttl(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
):
    _patch_settings(settings, monkeypatch)
    from datetime import datetime, timedelta, timezone

    stale_id = "stale-session-id"
    write_session(
        {
            "session_id": stale_id,
            "user_id": "local_admin",
            "created_at": "2020-01-01T00:00:00+00:00",
            "last_seen_at": (
                datetime.now(timezone.utc) - timedelta(weeks=6)
            )
            .replace(microsecond=0)
            .isoformat(),
            "active_tab_id": None,
            "open_project_slug": None,
        }
    )
    assert session_path(stale_id).is_file()
    removed = purge_expired_sessions(ttl_seconds=settings.session_store_ttl_seconds)
    assert removed >= 1
    assert not session_path(stale_id).is_file()


def test_config_duration_put(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    put = client.put(
        "/api/config",
        json={
            "lock_stale": "45m",
            "session_cookie_max_age": "14d",
            "session_store_ttl": "5w",
            "git_auto_commit": "15m",
            "wal_max_flush": "3m",
            "projects_dir": str(settings.projects_dir),
        },
    )
    assert put.status_code == 200
    cfg = put.json()["config"]
    assert cfg["lock_stale"] == "45m"
    assert cfg["lock_stale_seconds"] == 45 * 60
    assert cfg["session_cookie_max_age_seconds"] == 14 * 24 * 3600
    assert cfg["session_store_ttl_seconds"] == 5 * 7 * 24 * 3600
    assert cfg["git_auto_commit_interval_seconds"] == 15 * 60
    assert cfg["wal_max_flush"] == "3m"
    assert cfg["wal_max_flush_seconds"] == 180


def test_config_includes_instance_fields(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    got = client.get("/api/config")
    assert got.status_code == 200
    cfg = got.json()["config"]
    assert isinstance(cfg.get("instance_id"), str)
    assert cfg["session_cookie_name"] == session_cookie_name(cfg["instance_id"])


def test_regenerate_instance_id_rotates_cookie_name(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    created = client.post("/api/session")
    assert created.status_code == 200
    old_cookie = current_session_cookie_name()
    sid = created.json()["session"]["session_id"]
    assert created.cookies[old_cookie] == sid

    regen = client.post("/api/config/instance-id/regenerate")
    assert regen.status_code == 200
    cfg = regen.json()["config"]
    new_cookie = cfg["session_cookie_name"]
    assert new_cookie != old_cookie
    assert regen.cookies[new_cookie] == sid
    assert client.cookies.get(new_cookie) == sid
    assert client.cookies.get(old_cookie) is None


def test_two_tabs_second_readonly_same_tab_resumes(
    project: dict, user_id: str
):
    locks = LockService()
    slug = project["slug"]
    first = locks.open_project(
        user_id, slug, session_id="sess-1", tab_id="tab-1"
    )
    assert first.mode == "read_write"
    assert first.lock.tab_id == "tab-1"

    second = locks.open_project(
        user_id, slug, session_id="sess-1", tab_id="tab-2"
    )
    assert second.mode == "read_only"
    assert second.caller_tab_id == "tab-2"
    assert second.lock.tab_id == "tab-1"

    resume = locks.open_project(
        user_id, slug, session_id="sess-1", tab_id="tab-1"
    )
    assert resume.mode == "read_write"

    forced = locks.force_acquire(
        user_id, slug, session_id="sess-1", tab_id="tab-2"
    )
    assert forced.lock.tab_id == "tab-2"
    assert locks.release(slug, "sess-1", tab_id="tab-2") is True


def test_api_open_exclusive_by_tab(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    created = client.post("/api/projects", json={"title": "Tab Lock Novel"})
    slug = created.json()["project"]["slug"]

    a = client.post(
        f"/api/projects/{slug}/open",
        json={"session_id": "s1", "tab_id": "t1"},
    )
    assert a.status_code == 200
    assert a.json()["mode"] == "read_write"
    assert a.json()["lock"]["tab_id"] == "t1"

    b = client.post(
        f"/api/projects/{slug}/open",
        json={"session_id": "s1", "tab_id": "t2"},
    )
    assert b.status_code == 200
    assert b.json()["mode"] == "read_only"
    assert b.json()["caller_tab_id"] == "t2"


def test_rename_moves_directory(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, user_id: str
):
    _patch_settings(settings, monkeypatch)
    root = create_project_layout(user_id, title="Old Title", settings=settings)
    old_slug = json.loads((root / PROJECT_CONFIG_NAME).read_text(encoding="utf-8"))["slug"]
    svc = ProjectService(settings=settings)
    data = svc.rename(old_slug, "New Title Book")
    assert data["title"] == "New Title Book"
    assert data["slug"] == quote("New Title Book", safe="")
    assert not root.exists()
    from app.fs.paths import project_content_dir

    assert (project_content_dir(data["slug"], settings) / PROJECT_CONFIG_NAME).is_file()


def test_delete_removes_tree(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, user_id: str
):
    _patch_settings(settings, monkeypatch)
    root = create_project_layout(user_id, title="Doomed", settings=settings)
    slug = json.loads((root / PROJECT_CONFIG_NAME).read_text(encoding="utf-8"))["slug"]
    ProjectService(settings=settings).delete(slug, confirm=True)
    assert not root.exists()


def test_restore_as_new_title(
    settings: Settings, user_id: str
):
    root = create_project_layout(user_id, title="Source Novel", settings=settings)
    slug = json.loads((root / PROJECT_CONFIG_NAME).read_text(encoding="utf-8"))["slug"]
    # Simulate a backup from another machine/user so restore-as must reassign owner.
    cfg_path = root / PROJECT_CONFIG_NAME
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["owner"] = "Other Author"
    cfg_path.write_text(
        json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    archive = backup_project(slug, settings=settings)

    result = restore_project(
        archive, new_title="Fresh Copy", settings=settings
    )
    assert result.slug == quote("Fresh Copy", safe="")
    assert result.title == "Fresh Copy"
    assert result.overwritten is False
    assert result.config["owner"] == settings.user_name
    from app.fs.paths import project_content_dir

    assert (project_content_dir(slug, settings) / PROJECT_CONFIG_NAME).is_file()
    restored_cfg = json.loads(
        (project_content_dir(result.slug, settings) / PROJECT_CONFIG_NAME).read_text(
            encoding="utf-8"
        )
    )
    assert restored_cfg["owner"] == settings.user_name


def test_api_rename_delete(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    created = client.post("/api/projects", json={"title": "Rename Me"})
    slug = created.json()["project"]["slug"]

    opened = client.post(
        f"/api/projects/{slug}/open",
        json={"tab_id": "owner-tab"},
    )
    assert opened.status_code == 200

    renamed = client.patch(
        f"/api/projects/{slug}",
        json={"title": "Renamed Work", "tab_id": "owner-tab"},
    )
    assert renamed.status_code == 200
    new_slug = renamed.json()["project"]["slug"]
    assert new_slug != slug
    assert not (settings.projects_dir / slug).exists()

    deleted = client.delete(
        f"/api/projects/{new_slug}?confirm=true&tab_id=owner-tab"
    )
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert not (settings.projects_dir / new_slug).exists()
