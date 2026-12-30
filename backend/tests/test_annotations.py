"""Annotation store + legacy mark migration tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app


def _patch_settings(settings: Settings, monkeypatch) -> None:
    import app.api.annotations as ann_api
    import app.api.projects as projects_api
    import app.api.scenes as scenes_api
    import app.fs.annotations as ann_mod
    import app.fs.lock as lock_mod
    import app.fs.paths as paths_mod
    import app.fs.project as project_mod
    import app.fs.scenes as scenes_mod

    def _get() -> Settings:
        return settings

    for mod in (
        paths_mod,
        project_mod,
        lock_mod,
        ann_mod,
        scenes_mod,
        projects_api,
        scenes_api,
        ann_api,
    ):
        if hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", _get)


def test_annotation_crud_and_migrate(settings: Settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)

    created = client.post("/api/projects", json={"title": "Annot Novel"})
    assert created.status_code == 200
    slug = created.json()["project"]["slug"]

    # Find first scene id from binder open / tree — create via project then list
    opened = client.post(f"/api/projects/{slug}/open", json={})
    assert opened.status_code == 200
    tree = opened.json()["tree"]["tree"]
    scene_id = tree["children"][0]["children"][0]["children"][0]["id"]

    # CRUD
    posted = client.post(
        f"/api/projects/{slug}/scenes/{scene_id}/annotations",
        json={
            "body": "Check this beat",
            "from": 10,
            "to": 20,
            "quote": "hello world",
            "prefix": "say ",
            "suffix": " now",
        },
    )
    assert posted.status_code == 200
    ann = posted.json()["annotation"]
    assert ann["body"] == "Check this beat"
    assert ann["review_id"] is None
    assert ann["scene_id"] == scene_id
    assert ann["anchor"]["quote"] == "hello world"
    ann_id = ann["id"]

    # On-disk: beside the scene, not project-root _annotations/
    from pathlib import Path

    from app.fs.paths import resolve_project
    from app.fs.tree import find_scene_paths

    paths = find_scene_paths(slug, scene_id)
    assert paths
    html_path, _meta = paths
    ann_path = html_path.parent / f"{scene_id}.annotations" / f"{ann_id}.json"
    from app.fs.atomic import path_exists, path_is_file

    assert path_is_file(ann_path)
    legacy = resolve_project(slug) / "_annotations" / f"{ann_id}.json"
    assert not path_exists(legacy)

    listed = client.get(f"/api/projects/{slug}/scenes/{scene_id}/annotations")
    assert listed.status_code == 200
    assert len(listed.json()["annotations"]) == 1

    patched = client.patch(
        f"/api/projects/{slug}/annotations/{ann_id}",
        json={"body": "Revised note", "resolved": True},
    )
    assert patched.status_code == 200
    assert patched.json()["annotation"]["body"] == "Revised note"
    assert patched.json()["annotation"]["resolved"] is True

    deleted = client.delete(f"/api/projects/{slug}/annotations/{ann_id}")
    assert deleted.status_code == 200
    listed2 = client.get(f"/api/projects/{slug}/scenes/{scene_id}/annotations")
    assert listed2.json()["annotations"] == []

    # Inject legacy marks into scene HTML then load → migrate
    import re

    raw = Path(html_path).read_text(encoding="utf-8")
    marked = re.sub(
        r"(<p[^>]*>)",
        r'\1<mark data-rq-comment="legacy note">MarkedPhrase</mark> ',
        raw,
        count=1,
    )
    Path(html_path).write_text(marked, encoding="utf-8")

    loaded = client.get(f"/api/projects/{slug}/scenes/{scene_id}")
    assert loaded.status_code == 200
    body = loaded.json()["body_html"]
    assert "data-rq-comment" not in body
    assert "MarkedPhrase" in body

    after = client.get(f"/api/projects/{slug}/scenes/{scene_id}/annotations")
    assert after.status_code == 200
    anns = after.json()["annotations"]
    assert len(anns) == 1
    assert anns[0]["body"] == "legacy note"
    assert anns[0]["anchor"]["quote"] == "MarkedPhrase"

    # Second load must not duplicate
    loaded2 = client.get(f"/api/projects/{slug}/scenes/{scene_id}")
    assert loaded2.status_code == 200
    after2 = client.get(f"/api/projects/{slug}/scenes/{scene_id}/annotations")
    assert len(after2.json()["annotations"]) == 1
