"""Replace project images in place (same stored filename)."""

from __future__ import annotations

import io
import sys
import time
from urllib.parse import quote

from fastapi.testclient import TestClient
from PIL import Image

from app.compile.ir import _rewrite_images
from app.config import Settings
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


def _jpeg_bytes(im: Image.Image, quality: int = 90) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def _wait_job(client: TestClient, slug: str, job_id: str, timeout: float = 10.0):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        res = client.get(f"/api/projects/{slug}/assets/images/jobs/{job_id}")
        assert res.status_code == 200
        last = res.json()["job"]
        if last["status"] in {"done", "error"}:
            return last
        time.sleep(0.05)
    raise AssertionError(f"job did not finish: {last}")


def _create(client: TestClient, title: str) -> str:
    slug = client.post("/api/projects", json={"title": title}).json()["project"]["slug"]
    assert slug == quote(title, safe="")
    return slug


def test_replace_keeps_name_and_updates_bytes(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = _create(client, "Replace Keep")
    first = _png_bytes(Image.new("RGB", (8, 8), (1, 2, 3)))
    second = _png_bytes(Image.new("RGB", (12, 12), (9, 8, 7)))
    up = client.post(
        f"/api/projects/{slug}/assets/images",
        files={"file": ("crest.png", first, "image/png")},
        data={"optimize": "false"},
    )
    assert up.status_code == 200
    replaced = client.put(
        f"/api/projects/{slug}/assets/images/crest.png",
        files={"file": ("crest-v2.png", second, "image/png")},
        data={"optimize": "false"},
    )
    assert replaced.status_code == 200
    item = replaced.json()["image"]
    assert item["name"] == "crest.png"
    assert item["path"] == "assets/images/crest.png"
    assert item["size"] == len(second)
    assert "mtime" in item
    served = client.get(f"/api/projects/{slug}/assets/images/crest.png")
    assert served.content == second
    listed = client.get(f"/api/projects/{slug}/assets/images").json()["images"]
    assert [row["name"] for row in listed] == ["crest.png"]


def test_post_still_uniquifies_on_collision(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = _create(client, "Replace Unique")
    png = _png_bytes(Image.new("RGB", (4, 4), (1, 1, 1)))
    client.post(
        f"/api/projects/{slug}/assets/images",
        files={"file": ("dup.png", png, "image/png")},
        data={"optimize": "false"},
    )
    again = client.post(
        f"/api/projects/{slug}/assets/images",
        files={"file": ("dup.png", png, "image/png")},
        data={"optimize": "false"},
    )
    assert again.status_code == 200
    assert again.json()["image"]["name"] == "dup_1.png"


def test_replace_missing_is_404(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = _create(client, "Replace Missing")
    png = _png_bytes(Image.new("RGB", (4, 4), (2, 2, 2)))
    res = client.put(
        f"/api/projects/{slug}/assets/images/nope.png",
        files={"file": ("nope.png", png, "image/png")},
        data={"optimize": "false"},
    )
    assert res.status_code == 404


def test_replace_empty_is_400(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = _create(client, "Replace Empty")
    png = _png_bytes(Image.new("RGB", (4, 4), (3, 3, 3)))
    client.post(
        f"/api/projects/{slug}/assets/images",
        files={"file": ("keep.png", png, "image/png")},
        data={"optimize": "false"},
    )
    res = client.put(
        f"/api/projects/{slug}/assets/images/keep.png",
        files={"file": ("keep.png", b"", "image/png")},
        data={"optimize": "false"},
    )
    assert res.status_code == 400


def test_replace_jpg_jpeg_compatible(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = _create(client, "Replace Jpeg")
    first = _jpeg_bytes(Image.new("RGB", (8, 8), (10, 20, 30)))
    second = _jpeg_bytes(Image.new("RGB", (10, 10), (40, 50, 60)))
    client.post(
        f"/api/projects/{slug}/assets/images",
        files={"file": ("photo.jpg", first, "image/jpeg")},
        data={"optimize": "false"},
    )
    res = client.put(
        f"/api/projects/{slug}/assets/images/photo.jpg",
        files={"file": ("photo.jpeg", second, "image/jpeg")},
        data={"optimize": "false"},
    )
    assert res.status_code == 200
    assert res.json()["image"]["name"] == "photo.jpg"
    served = client.get(f"/api/projects/{slug}/assets/images/photo.jpg")
    assert served.content == second


def test_replace_suffix_mismatch_is_400(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = _create(client, "Replace Mismatch")
    png = _png_bytes(Image.new("RGB", (4, 4), (4, 4, 4)))
    jpg = _jpeg_bytes(Image.new("RGB", (4, 4), (5, 5, 5)))
    client.post(
        f"/api/projects/{slug}/assets/images",
        files={"file": ("crest.png", png, "image/png")},
        data={"optimize": "false"},
    )
    res = client.put(
        f"/api/projects/{slug}/assets/images/crest.png",
        files={"file": ("crest.jpg", jpg, "image/jpeg")},
        data={"optimize": "false"},
    )
    assert res.status_code == 400
    served = client.get(f"/api/projects/{slug}/assets/images/crest.png")
    assert served.content == png


def test_optimize_replace_keeps_stored_name(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = _create(client, "Replace Opt")
    first = _png_bytes(Image.new("RGB", (16, 16), (255, 0, 0)))
    client.post(
        f"/api/projects/{slug}/assets/images",
        files={"file": ("flat.png", first, "image/png")},
        data={"optimize": "false"},
    )
    im = Image.new("RGB", (80, 80), (0, 0, 255))
    second = _png_bytes(im)
    res = client.put(
        f"/api/projects/{slug}/assets/images/flat.png",
        files={"file": ("flat-v2.png", second, "image/png")},
        data={"optimize": "true"},
    )
    assert res.status_code == 202
    job = _wait_job(client, slug, res.json()["job_id"])
    assert job["status"] == "done"
    assert job["image"]["name"] == "flat.png"
    listed = client.get(f"/api/projects/{slug}/assets/images").json()["images"]
    assert [row["name"] for row in listed] == ["flat.png"]


def test_compile_strips_image_cache_bust_query() -> None:
    image_map: dict[str, str] = {}
    used: set[str] = set()
    html = '<img src="/api/projects/demo/assets/images/crest.png?v=123.4" alt="">'
    out = _rewrite_images(html, image_map=image_map, used_names=used)
    assert 'src="images/crest.png"' in out
    assert "crest.png" in used
    assert image_map["assets/images/crest.png"] == "images/crest.png"
