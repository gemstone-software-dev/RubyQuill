"""GET trash item preview API."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.fs import trash as trash_fs
from app.fs.scenes import SceneService
from app.fs.tree import create_node, load_manuscript_tree
from app.main import app


def _patch_settings(settings: Settings, monkeypatch) -> None:
    import app.api.projects as projects_api
    import app.fs.paths as paths_mod
    import app.fs.project as project_mod
    import app.fs.scenes as scenes_mod
    import app.fs.trash as trash_mod
    import app.fs.tree as tree_mod

    def _get() -> Settings:
        return settings

    for mod in (
        paths_mod,
        project_mod,
        scenes_mod,
        trash_mod,
        tree_mod,
        projects_api,
    ):
        if hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", _get)
    monkeypatch.setattr("app.config.get_settings", _get)


def test_get_trash_scene_and_missing(
    settings: Settings, project: dict, monkeypatch
):
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    chapter = section.children[0]  # type: ignore[union-attr]
    scene_a = chapter.children[0]  # type: ignore[union-attr]
    scene_id = scene_a.id  # type: ignore[union-attr]
    chapter_path = f"manuscript/{section.id}/{chapter.id}"  # type: ignore[union-attr]

    svc = SceneService(settings)
    svc.checkpoint(
        "local_admin",
        slug,
        scene_id,
        body_html="<p>Trashed prose</p>",
        title="Trash Preview Scene",
    )
    trash_fs.soft_delete_scene(slug, scene_id, settings=settings)

    client = TestClient(app)
    got = client.get(f"/api/projects/{slug}/trash/{scene_id}")
    assert got.status_code == 200
    body = got.json()
    assert body["trash_type"] == "scene"
    assert body["id"] == scene_id
    assert "Trashed prose" in body["body_html"]
    assert body.get("deleted_at")

    # Create a break then ensure lore/image style ids 404
    missing = client.get(f"/api/projects/{slug}/trash/not-a-real-id")
    assert missing.status_code == 404

    # chapter_path kept for create_node in sibling test
    assert chapter_path.startswith("manuscript/")


def test_get_trash_break(settings: Settings, project: dict, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    chapter = section.children[0]  # type: ignore[union-attr]
    chapter_path = f"manuscript/{section.id}/{chapter.id}"  # type: ignore[union-attr]
    created = create_node(
        slug,
        kind="break",
        parent_relpath=chapter_path,
        settings=settings,
    )
    break_id = created["node"]["id"]
    trash_fs.soft_delete_break(slug, break_id, settings=settings)

    client = TestClient(app)
    got = client.get(f"/api/projects/{slug}/trash/{break_id}")
    assert got.status_code == 200
    body = got.json()
    assert body["trash_type"] == "break"
    assert body["id"] == break_id
    assert "body_html" not in body
