"""Story Bible lore CRUD + BFS context tests."""

from __future__ import annotations

from urllib.parse import quote

from fastapi.testclient import TestClient

from app.config import Settings
from app.fs.lore import text_mentions_card
from app.main import app


def _patch_settings(settings: Settings, monkeypatch) -> None:
    import app.api.config_routes as config_api
    import app.api.lore as lore_api
    import app.api.projects as projects_api
    import app.api.scenes as scenes_api
    import app.fs.backup_restore as backup_mod
    import app.fs.gitops as gitops_mod
    import app.fs.lock as lock_mod
    import app.fs.lore as lore_mod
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
        backup_mod,
        wal_mod,
        lore_mod,
        config_api,
        projects_api,
        scenes_api,
        lore_api,
    ):
        if hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", _get)


def test_text_mentions_possessive():
    card = {"name": "Kaelen", "aliases": ["Ash Hunter"]}
    assert text_mentions_card("Kaelen raised the spear.", card)
    assert text_mentions_card("Kaelen's spear flashed.", card)
    assert text_mentions_card("Ash Hunter waited on the ridge.", card)
    assert not text_mentions_card("Kaelenor arrived.", card)


def test_lore_crud_and_bfs(settings: Settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)

    created = client.post("/api/projects", json={"title": "Lore Novel"})
    assert created.status_code == 200
    slug = created.json()["project"]["slug"]
    assert slug == quote("Lore Novel", safe="")

    opened = client.post(f"/api/projects/{slug}/open", json={})
    assert opened.status_code == 200
    tree = opened.json()["tree"]["tree"]
    scene_id = tree["children"][0]["children"][0]["children"][0]["id"]

    enemy = client.post(
        f"/api/projects/{slug}/lore",
        json={
            "category": "character",
            "name": "Vaelith",
            "aliases": ["the wyrm"],
            "glossary_blurb": "Ash-Winged wyrm of Mount Pyre.",
            "description": "<p>Iron-dark scales and molten brass eyes.</p>",
        },
    )
    assert enemy.status_code == 200
    enemy_id = enemy.json()["card"]["id"]

    hero = client.post(
        f"/api/projects/{slug}/lore",
        json={
            "category": "character",
            "name": "Kaelen",
            "aliases": ["Ash Hunter"],
            "glossary_blurb": "Scarred hunter hired to end the Ember Tithe.",
            "description": "<p>Cold-iron spear and tarnished sovereign.</p>",
            "relationships": [
                {"target_id": enemy_id, "relation": "Hunts"}
            ],
        },
    )
    assert hero.status_code == 200
    hero_card = hero.json()["card"]
    hero_id = hero_card["id"]
    assert hero_card["slug"] == "kaelen"
    assert hero_card["token_count"] > 0

    listed = client.get(f"/api/projects/{slug}/lore", params={"category": "character"})
    assert listed.status_code == 200
    assert len(listed.json()["cards"]) == 2

    patched = client.patch(
        f"/api/projects/{slug}/lore/{hero_id}",
        json={"role": "Protagonist", "aliases": ["Kaelen", "Vance"]},
    )
    assert patched.status_code == 200
    assert patched.json()["card"]["role"] == "Protagonist"
    assert "Vance" in patched.json()["card"]["aliases"]

    # Mention Kaelen in scene so BFS depth0 finds hero, depth1 finds enemy
    ck = client.post(
        f"/api/projects/{slug}/scenes/{scene_id}/checkpoint",
        json={
            "body_html": "<p>Kaelen's spear caught the firelight over Oakhaven.</p>",
            "title": "The Burnt Ledger",
            "git_commit": False,
        },
    )
    assert ck.status_code == 200

    ctx = client.get(
        f"/api/projects/{slug}/lore/context",
        params={"scene_id": scene_id},
    )
    assert ctx.status_code == 200
    body = ctx.json()
    assert body["scene_id"] == scene_id
    hit_ids = [h["card"]["id"] for h in body["hits"]]
    assert hero_id in hit_ids
    assert enemy_id in hit_ids
    depths = {h["card"]["id"]: h["depth"] for h in body["hits"]}
    assert depths[hero_id] == 0
    assert depths[enemy_id] == 1

    deleted = client.delete(f"/api/projects/{slug}/lore/{enemy_id}")
    assert deleted.status_code == 200
    assert deleted.json()["card"]["trashed"] is True

    active = client.get(f"/api/projects/{slug}/lore")
    assert len(active.json()["cards"]) == 1

    trash = client.get(f"/api/projects/{slug}/lore", params={"trashed": True})
    assert len(trash.json()["cards"]) == 1

    restored = client.post(f"/api/projects/{slug}/lore/{enemy_id}/restore")
    assert restored.status_code == 200
    assert restored.json()["card"]["id"] == enemy_id
    assert len(client.get(f"/api/projects/{slug}/lore").json()["cards"]) == 2
