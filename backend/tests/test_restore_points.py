"""Restore Points + scene-at-SHA tests."""

from __future__ import annotations

import json
from pathlib import Path

from app.fs.gitops import head_sha
from app.fs.restore_points import RestorePointService
from app.fs.scenes import SceneService
from app.fs.tree import load_manuscript_tree


def _opening_scene(project: dict) -> tuple[str, str]:
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    scene = tree.root.children[0].children[0].children[0]  # type: ignore[index]
    return slug, scene.id  # type: ignore[union-attr]


def test_create_restore_point_clean_reuses_head(project: dict, user_id: str, settings):
    slug = project["slug"]
    before = head_sha(slug, settings)
    assert before

    svc = RestorePointService(settings)
    point = svc.create(user_id, slug, "close")
    assert point["reason"] == "close"
    assert point["created_by"] == user_id
    assert point["created_at"].endswith("Z")
    assert point["git_sha"] == before
    assert "+" not in point["created_at"]

    listed = svc.list_points(slug)
    assert len(listed) == 1
    assert listed[0]["id"] == point["id"]


def test_create_restore_point_dirty_commits_new_sha(
    project: dict, user_id: str, settings
):
    slug, scene_id = _opening_scene(project)
    before = head_sha(slug, settings)

    svc = RestorePointService(settings)
    body = (
        "<p>Ash drifted over the ridge.</p>"
        "<p>Kaelen raised the cold-iron spear.</p>"
    )
    point = svc.create(
        user_id,
        slug,
        "save",
        scene_id=scene_id,
        body_html=body,
        title="The Burnt Ledger",
    )
    assert point["git_sha"] != before
    assert point["reason"] == "save"

    doc = SceneService(settings).load(user_id, slug, scene_id)
    assert "Ash drifted" in doc.body_html


def test_scene_at_restore_point_and_restore(
    project: dict, user_id: str, settings
):
    slug, scene_id = _opening_scene(project)
    svc = RestorePointService(settings)

    first_body = "<p>Rain hissed against the shuttered windows of the Rusty Anvil.</p>"
    rp1 = svc.create(
        user_id,
        slug,
        "save",
        scene_id=scene_id,
        body_html=first_body,
        title="The Burnt Ledger",
    )

    second_body = (
        "<p>Rain hissed against the shuttered windows of the Rusty Anvil—"
        "revised for the council ledger.</p>"
    )
    rp2 = svc.create(
        user_id,
        slug,
        "save",
        scene_id=scene_id,
        body_html=second_body,
        title="The Burnt Ledger",
    )
    assert rp2["id"] != rp1["id"]

    snap = svc.scene_at_point(slug, rp1["id"], scene_id)
    assert "Rusty Anvil." in snap["body_html"]
    assert "revised" not in snap["body_html"]

    restored = svc.restore_scene(user_id, slug, rp1["id"], scene_id)
    assert restored["restore_point"]["reason"] == "restore"
    assert "Rusty Anvil." in restored["body_html"]

    live = SceneService(settings).load(user_id, slug, scene_id)
    assert "Rusty Anvil." in live.body_html
    assert "revised" not in live.body_html

    from app.fs.paths import project_content_dir

    index_path = project_content_dir(slug, settings) / "_meta" / "restore_points.json"
    data = json.loads(Path(index_path).read_text(encoding="utf-8"))
    reasons = [p["reason"] for p in data["points"]]
    assert reasons.count("save") == 2
    assert "restore" in reasons


def test_restore_points_api(project: dict, settings, monkeypatch):
    import sys

    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import app

    def _get() -> Settings:
        return settings

    for mod_name in list(sys.modules):
        if not mod_name.startswith("app."):
            continue
        mod = sys.modules.get(mod_name)
        if mod is not None and hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", _get)
    monkeypatch.setattr("app.config.get_settings", _get)

    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    scene = tree.root.children[0].children[0].children[0]  # type: ignore[index]
    scene_id = scene.id  # type: ignore[union-attr]

    client = TestClient(app)
    r = client.post(
        f"/api/projects/{slug}/restore-points",
        json={
            "reason": "compare",
            "scene_id": scene_id,
            "body_html": "<p>Compare tip on Mount Pyre.</p>",
            "title": "The Burnt Ledger",
        },
    )
    assert r.status_code == 200, r.text
    tip = r.json()["restore_point"]
    assert tip["reason"] == "compare"

    r2 = client.get(f"/api/projects/{slug}/restore-points")
    assert r2.status_code == 200
    points = r2.json()["restore_points"]
    assert points[0]["id"] == tip["id"]

    r3 = client.get(
        f"/api/projects/{slug}/restore-points/{tip['id']}/scenes/{scene_id}"
    )
    assert r3.status_code == 200
    assert "Compare tip on Mount Pyre." in r3.json()["body_html"]
