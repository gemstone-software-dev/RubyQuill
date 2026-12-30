"""Split layout, migration, bundle sync, and Shared auto-detect."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from app.app_config import save_app_config
from app.config import Settings
from app.fs.gitops import commit_project, head_sha, import_git_bundle
from app.fs.layout_migrate import migrate_library
from app.fs.paths import (
    CUSTOM_PATH_POINTER,
    PROJECT_CONFIG_NAME,
    project_content_dir,
    project_local_dir,
)
from app.fs.project import create_project_layout, link_existing_project
from app.main import app


def _slug(content: Path) -> str:
    return json.loads((content / PROJECT_CONFIG_NAME).read_text(encoding="utf-8"))["slug"]


def test_non_shared_commit_publishes_bundle(settings: Settings, user_id: str):
    content = create_project_layout(user_id, title="Quiet Novel", settings=settings)
    slug = _slug(content)
    bundle = content / "_meta" / "rq-git.bundle"
    assert bundle.is_file()
    first = json.loads((content / "_meta" / "rq-git.json").read_text(encoding="utf-8"))

    (content / "notes.txt").write_text("changed\n", encoding="utf-8")
    result = commit_project(slug, summary="save", author_user_id=user_id, settings=settings)
    assert result.committed
    meta = json.loads((content / "_meta" / "rq-git.json").read_text(encoding="utf-8"))
    assert meta["git_sha"] == result.sha
    assert meta["git_sha"] != first["git_sha"]
    assert (content / "_meta" / "rq-git.inc.bundle").is_file()
    assert meta["incremental"] is True
    assert meta["base_sha"] == first["git_sha"]


def test_second_machine_imports_bundle(settings: Settings, user_id: str, tmp_path: Path):
    content = create_project_layout(user_id, title="Travel Novel", settings=settings)
    slug = _slug(content)
    tip = head_sha(slug, settings)
    copied = tmp_path / "other-copy"
    shutil.copytree(content, copied)

    other = Settings(
        projects_dir=tmp_path / "other-local",
        manuscripts_dir=tmp_path / "other-manuscripts",
        user_name=user_id,
        default_user_id=user_id,
        machine_name="other-host",
    )
    other.projects_dir.mkdir()
    other.manuscripts_dir.mkdir()
    linked = link_existing_project(copied, other)
    assert linked["slug"] == slug
    assert (project_local_dir(slug, other) / ".git").is_dir()
    imported = import_git_bundle(slug, other)
    assert imported.status in ("noop", "fast_forward", "initialized")
    assert head_sha(slug, other) == tip


def test_missing_history_opens_read_only(settings: Settings, user_id: str, monkeypatch):
    content = create_project_layout(user_id, title="No History", settings=settings)
    slug = _slug(content)
    shutil.rmtree(project_local_dir(slug, settings) / ".git")
    (content / "_meta" / "rq-git.bundle").unlink()
    (content / "_meta" / "rq-git.json").unlink(missing_ok=True)

    def _get() -> Settings:
        return settings

    monkeypatch.setattr("app.config.get_settings", _get)
    monkeypatch.setattr("app.api.projects.get_settings", _get, raising=False)
    client = TestClient(app)
    opened = client.post(f"/api/projects/{slug}/open", json={"tab_id": "tab-a"})
    assert opened.status_code == 200
    body = opened.json()
    assert body["history_missing"] is True
    assert body["mode"] == "read_only"

    confirmed = client.post(
        f"/api/projects/{slug}/history/confirm", json={"confirm": True}
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["started"] is True
    assert (project_local_dir(slug, settings) / ".git").is_dir()


def test_shared_auto_enable_from_sync_root(
    settings: Settings, user_id: str, monkeypatch
):
    monkeypatch.setattr(
        "app.fs.sync_detect.path_in_sync_root",
        lambda path, roots=None: True,
    )
    content = create_project_layout(user_id, title="Cloud Auto", settings=settings)
    cfg = json.loads((content / PROJECT_CONFIG_NAME).read_text(encoding="utf-8"))
    assert cfg["shared"] is True
    assert not cfg.get("shared_manual")

    client = TestClient(app)
    slug = cfg["slug"]
    patched = client.patch(f"/api/projects/{slug}/config", json={"shared": False})
    assert patched.status_code == 200
    stored = json.loads((content / PROJECT_CONFIG_NAME).read_text(encoding="utf-8"))
    assert stored["shared"] is False
    assert stored["shared_manual"] is True

    opened = client.post(f"/api/projects/{slug}/open", json={"tab_id": "tab-a"})
    assert opened.status_code == 200
    again = json.loads((content / PROJECT_CONFIG_NAME).read_text(encoding="utf-8"))
    assert again["shared"] is False


def test_migrate_combined_project(
    settings: Settings, user_id: str, tmp_path: Path, monkeypatch
):
    content = create_project_layout(user_id, title="Old Combined", settings=settings)
    slug = _slug(content)
    local = project_local_dir(slug, settings)
    combined = settings.projects_dir / slug
    # Rebuild a combined tree: manuscript + wal + git in the local folder.
    for child in list(content.iterdir()):
        shutil.move(str(child), str(combined / child.name))
    shutil.rmtree(content)
    (combined / CUSTOM_PATH_POINTER).unlink()
    assert (combined / PROJECT_CONFIG_NAME).is_file()
    assert (combined / ".git").is_dir()
    assert (combined / "_wal").is_dir()

    save_app_config(
        {
            "projects_dir": str(settings.projects_dir),
            "layout_version": 1,
        }
    )
    monkeypatch.setattr(
        "app.fs.layout_migrate.default_projects_dir",
        lambda: settings.projects_dir,
    )
    monkeypatch.setattr(
        "app.fs.layout_migrate.default_manuscripts_dir",
        lambda: settings.manuscripts_dir,
    )
    migrated = migrate_library(settings)
    manuscript = migrated.manuscripts_dir / "Old Combined"
    assert (manuscript / PROJECT_CONFIG_NAME).is_file()
    assert not (manuscript / ".git").exists()
    assert not (manuscript / "_wal").exists()
    new_local = migrated.projects_dir / slug
    assert (new_local / CUSTOM_PATH_POINTER).is_file()
    assert (new_local / ".git").is_dir()
    assert (new_local / "_wal").is_dir()
    pointer = json.loads((new_local / CUSTOM_PATH_POINTER).read_text(encoding="utf-8"))
    assert Path(pointer["target_path"]) == manuscript.resolve()
    assert project_content_dir(slug, migrated) == manuscript.resolve()
