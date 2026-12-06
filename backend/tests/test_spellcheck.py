"""Spellcheck + project dictionary tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app


def _patch_settings(settings: Settings, monkeypatch) -> None:
    import app.api.lore as lore_api
    import app.api.projects as projects_api
    import app.api.spellcheck as spell_api
    import app.fs.lock as lock_mod
    import app.fs.lore as lore_mod
    import app.fs.paths as paths_mod
    import app.fs.project as project_mod
    import app.fs.spellcheck as spell_mod

    def _get() -> Settings:
        return settings

    for mod in (
        paths_mod,
        project_mod,
        lock_mod,
        lore_mod,
        spell_mod,
        projects_api,
        lore_api,
        spell_api,
    ):
        if hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", _get)


def test_spellcheck_and_dictionary(settings: Settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)

    created = client.post("/api/projects", json={"title": "Spell Novel"})
    assert created.status_code == 200
    slug = created.json()["project"]["slug"]

    # Known misspelling
    checked = client.post(
        f"/api/projects/{slug}/spellcheck",
        json={"words": ["helo", "the"]},
    )
    assert checked.status_code == 200
    miss = {m["word"]: m["suggestions"] for m in checked.json()["misspelled"]}
    assert "helo" in miss
    assert "the" not in miss

    # Lore alias should be accepted
    card = client.post(
        f"/api/projects/{slug}/lore",
        json={"category": "character", "name": "Kaelen", "aliases": ["Vance"]},
    )
    assert card.status_code == 200

    lore_check = client.post(
        f"/api/projects/{slug}/spellcheck",
        json={"words": ["Kaelen", "Vance"]},
    )
    assert lore_check.status_code == 200
    assert lore_check.json()["misspelled"] == []

    added = client.post(
        f"/api/projects/{slug}/spellcheck/dictionary",
        json={"word": "Oakhaven"},
    )
    assert added.status_code == 200
    assert added.json()["word"] == "Oakhaven"

    custom = client.post(
        f"/api/projects/{slug}/spellcheck",
        json={"words": ["Oakhaven"]},
    )
    assert custom.status_code == 200
    assert custom.json()["misspelled"] == []
