"""API smoke tests for slug-based projects + config."""

from __future__ import annotations

from urllib.parse import quote

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app


def test_health():
    client = TestClient(app)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_config_get_put(settings: Settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)

    got = client.get("/api/config")
    assert got.status_code == 200
    assert got.json()["config"]["lock_stale_seconds"] == 1800
    assert "keep_print_workdir" not in got.json()["config"]
    assert "log_level" not in got.json()["config"]
    assert got.json()["config"]["font_cache_max"] == "128m"
    assert got.json()["config"]["font_cache_max_bytes"] == 128 * 1024 * 1024

    put = client.put(
        "/api/config",
        json={"lock_stale": "30m", "projects_dir": str(settings.projects_dir)},
    )
    assert put.status_code == 200
    body = put.json()["config"]
    assert body["projects_dir"] == str(settings.projects_dir)
    assert body["lock_stale_seconds"] == 1800


def test_preferences_and_project_typography_patch(settings: Settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)

    initial = client.get("/api/preferences")
    assert initial.status_code == 200
    assert "preferences" in initial.json()
    assert "typography" in initial.json()["preferences"]

    pref_patch = client.patch(
        "/api/preferences",
        json={
            "typography": {
                "builtin": {"ellipsis": False, "laquo": True},
                "custom": [
                    {"trigger": "<<", "replacement": "«", "enabled": True},
                    {"trigger": "->", "replacement": "→", "enabled": False},
                ],
            }
        },
    )
    assert pref_patch.status_code == 200
    prefs = pref_patch.json()["preferences"]["typography"]
    assert prefs["builtin"]["ellipsis"] is False
    assert len(prefs["custom"]) == 2

    created = client.post("/api/projects", json={"title": "Typography Manuscript"})
    assert created.status_code == 200
    slug = created.json()["project"]["slug"]

    cfg_patch = client.patch(
        f"/api/projects/{slug}/config",
        json={
            "typography": {
                "builtin": {"ellipsis": True},
                "custom": [
                    {"trigger": "--", "replacement": "—", "enabled": True},
                ],
            }
        },
    )
    assert cfg_patch.status_code == 200
    typography = cfg_patch.json()["project"]["typography"]
    assert typography["builtin"]["ellipsis"] is True
    assert typography["custom"][0]["trigger"] == "--"

    cfg_get = client.get(f"/api/projects/{slug}/config")
    assert cfg_get.status_code == 200
    assert cfg_get.json()["project"]["typography"]["builtin"]["ellipsis"] is True


def test_project_open_checkpoint_flow(settings: Settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)

    created = client.post("/api/projects", json={"title": "API Manuscript"})
    assert created.status_code == 200
    project = created.json()["project"]
    slug = project["slug"]
    assert slug == quote("API Manuscript", safe="")

    opened = client.post(f"/api/projects/{slug}/open", json={})
    assert opened.status_code == 200
    body = opened.json()
    assert body["mode"] == "read_write"
    session_id = body["lock"]["session_id"]

    tree = body["tree"]["tree"]
    section = tree["children"][0]
    chapter = section["children"][0]
    scene = chapter["children"][0]
    scene_id = scene["id"]

    hb = client.post(
        f"/api/projects/{slug}/lock/heartbeat",
        json={"session_id": session_id},
    )
    assert hb.status_code == 200

    steps = client.post(
        f"/api/projects/{slug}/scenes/{scene_id}/wal/steps",
        json={"steps": [{"stepType": "replace"}], "parent_checkpoint": None},
    )
    assert steps.status_code == 200

    ck = client.post(
        f"/api/projects/{slug}/scenes/{scene_id}/checkpoint",
        json={
            "body_html": "<p>Hello from the API.</p>",
            "title": "API Scene",
            "git_commit": True,
            "summary": "api test",
        },
    )
    assert ck.status_code == 200
    assert ck.json()["checkpoint_id"]

    loaded = client.get(f"/api/projects/{slug}/scenes/{scene_id}")
    assert loaded.status_code == 200
    assert loaded.json()["title"] == "API Scene"
    assert "Hello from the API" in loaded.json()["body_html"]

    meta = client.patch(
        f"/api/projects/{slug}/scenes/{scene_id}/meta",
        json={
            "status": "revised",
            "pov": "Kaelen",
            "notes": "tighten ending",
            "summary": "Kaelen confronts the council",
        },
    )
    assert meta.status_code == 200
    assert meta.json()["meta"]["status"] == "revised"
    assert meta.json()["meta"]["pov"] == "Kaelen"
    assert meta.json()["meta"]["summary"] == "Kaelen confronts the council"

    section_path = f"manuscript/{section['id']}"
    renamed = client.patch(
        f"/api/projects/{slug}/tree/folder",
        json={"folder_relpath": section_path, "title": "Part Alpha"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["folder"]["title"] == "Part Alpha"

    created_section = client.post(
        f"/api/projects/{slug}/tree/nodes",
        json={
            "kind": "section",
            "parent_relpath": "manuscript",
            "after_id": section["id"],
        },
    )
    assert created_section.status_code == 200
    new_section = created_section.json()["node"]
    assert new_section["type"] == "section"
    assert created_section.json()["parent_order"] == [section["id"], new_section["id"]]

    chapter_path = f"{section_path}/{chapter['id']}"
    created_scene = client.post(
        f"/api/projects/{slug}/tree/nodes",
        json={
            "kind": "scene",
            "parent_relpath": chapter_path,
            "after_id": scene_id,
            "title": "Second Beat",
        },
    )
    assert created_scene.status_code == 200
    new_scene = created_scene.json()["node"]
    assert new_scene["title"] == "Second Beat"
    assert created_scene.json()["parent_order"] == [scene_id, new_scene["id"]]

    created_chapter = client.post(
        f"/api/projects/{slug}/tree/nodes",
        json={"kind": "chapter", "parent_relpath": section_path},
    )
    assert created_chapter.status_code == 200
    assert created_chapter.json()["node"]["type"] == "chapter"
    assert created_chapter.json()["node"]["children"] == []

    bad = client.post(
        f"/api/projects/{slug}/tree/nodes",
        json={"kind": "scene", "parent_relpath": section_path},
    )
    assert bad.status_code == 400

    backed_up = client.get(f"/api/projects/{slug}/backup")
    assert backed_up.status_code == 200
    assert backed_up.headers["content-type"].startswith("application/zip")


def _patch_settings(settings: Settings, monkeypatch) -> None:
    import app.api.config_routes as config_api
    import app.api.projects as projects_api
    import app.api.scenes as scenes_api
    import app.fs.backup_restore as backup_mod
    import app.fs.gitops as gitops_mod
    import app.fs.lock as lock_mod
    import app.fs.paths as paths_mod
    import app.fs.project as project_mod
    import app.fs.scenes as scenes_mod
    import app.fs.wal as wal_mod

    def _get() -> Settings:
        return settings

    for mod in (
        paths_mod,
        project_mod,
        lock_mod,
        scenes_mod,
        gitops_mod,
        wal_mod,
        backup_mod,
        projects_api,
        scenes_api,
        config_api,
    ):
        if hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", _get)

    monkeypatch.setattr("app.config.get_settings", _get)
