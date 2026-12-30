"""Image soft-delete / restore / empty trash."""

from __future__ import annotations

import io
import sys
from urllib.parse import quote

from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.fs import assets as assets_fs
from app.fs import trash as trash_fs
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


def _png_bytes(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def test_soft_delete_restore_empty_image(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = client.post("/api/projects", json={"title": "Img Trash"}).json()[
        "project"
    ]["slug"]
    assert slug == quote("Img Trash", safe="")

    payload = _png_bytes(Image.new("RGB", (16, 16), (10, 20, 30)))
    up = client.post(
        f"/api/projects/{slug}/assets/images",
        files={"file": ("hero.png", payload, "image/png")},
        data={"optimize": "false"},
    )
    assert up.status_code == 200
    name = up.json()["image"]["name"]
    assert name == "hero.png"

    listed = client.get(f"/api/projects/{slug}/assets/images")
    assert any(i["name"] == name for i in listed.json()["images"])

    deleted = client.delete(f"/api/projects/{slug}/assets/images/{name}")
    assert deleted.status_code == 200
    item = deleted.json()["item"]
    assert item["trash_type"] == "image"
    assert item["trashed"] is True
    token = item["id"]

    listed = client.get(f"/api/projects/{slug}/assets/images")
    assert not any(i["name"] == name for i in listed.json()["images"])

    trash = client.get(f"/api/projects/{slug}/trash")
    assert any(
        i["id"] == token and i["trash_type"] == "image" for i in trash.json()["items"]
    )

    from app.fs.paths import project_content_dir

    root = project_content_dir(slug, settings)
    assert (root / "_trash" / f"{token}.image.json").is_file()
    assert (root / "_trash" / "assets" / "images" / f"{token}__{name}").is_file()

    restored = client.post(f"/api/projects/{slug}/trash/{token}/restore")
    assert restored.status_code == 200
    assert restored.json()["type"] == "image"
    assert restored.json()["item"]["name"] == name

    listed = client.get(f"/api/projects/{slug}/assets/images")
    assert any(i["name"] == name for i in listed.json()["images"])
    assert trash_fs.list_trash(slug) == [] or not any(
        i["id"] == token for i in trash_fs.list_trash(slug)
    )

    # Delete again and empty trash removes binary + sidecar
    client.delete(f"/api/projects/{slug}/assets/images/{name}")
    emptied = client.delete(f"/api/projects/{slug}/trash?confirm=true")
    assert emptied.status_code == 200
    assert emptied.json()["removed"] >= 1
    assert list(trash_fs.list_trash(slug)) == []
    assert not (root / "_trash" / "assets").exists()


def test_restore_image_name_collision(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = client.post("/api/projects", json={"title": "Img Collide"}).json()[
        "project"
    ]["slug"]

    a = _png_bytes(Image.new("RGB", (8, 8), (1, 2, 3)))
    b = _png_bytes(Image.new("RGB", (8, 8), (4, 5, 6)))
    up = client.post(
        f"/api/projects/{slug}/assets/images",
        files={"file": ("dup.png", a, "image/png")},
        data={"optimize": "false"},
    )
    assert up.status_code == 200
    name = up.json()["image"]["name"]

    trashed = assets_fs.soft_delete_image(slug, name, settings=settings)
    token = trashed["id"]

    # New live file with same name while original is in trash
    assets_fs.save_image(slug, "dup.png", b, settings=settings)

    restored = assets_fs.restore_image(slug, token, settings=settings)
    assert restored["name"] == "dup_1.png"
    names = {i["name"] for i in assets_fs.list_images(slug, settings=settings)}
    assert "dup.png" in names
    assert "dup_1.png" in names
