"""Image upload optimize jobs (Pillow + pyoxipng)."""

from __future__ import annotations

import io
import sys
import time
from urllib.parse import quote

from fastapi.testclient import TestClient
from PIL import Image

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


def _png_bytes(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def _jpeg_bytes(im: Image.Image, quality: int = 90) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def test_optimize_false_keeps_exact_bytes(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = client.post("/api/projects", json={"title": "Opt Off"}).json()["project"][
        "slug"
    ]
    assert slug == quote("Opt Off", safe="")
    payload = _png_bytes(Image.new("RGB", (8, 8), (12, 34, 56)))
    up = client.post(
        f"/api/projects/{slug}/assets/images",
        files={"file": ("plain.png", payload, "image/png")},
        data={"optimize": "false"},
    )
    assert up.status_code == 200
    assert up.json()["image"]["size"] == len(payload)
    served = client.get(f"/api/projects/{slug}/assets/images/plain.png")
    assert served.content == payload


def test_optimize_flat_png_job(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = client.post("/api/projects", json={"title": "Opt Flat"}).json()["project"][
        "slug"
    ]
    # Large flat regions → palette/lossless should shrink or at least succeed
    im = Image.new("RGB", (200, 200), (255, 0, 0))
    for x in range(0, 200, 40):
        for y in range(200):
            im.putpixel((x, y), (0, 0, 255))
    payload = _png_bytes(im)
    up = client.post(
        f"/api/projects/{slug}/assets/images",
        files={"file": ("flat.png", payload, "image/png")},
        data={"optimize": "true"},
    )
    assert up.status_code == 202
    job_id = up.json()["job_id"]
    job = _wait_job(client, slug, job_id)
    assert job["status"] == "done"
    assert job["image"] is not None
    assert job["bytes_out"] is not None
    assert job["bytes_out"] <= job["bytes_in"]
    assert job["strategy"] in {"lossless_png", "palette_png", "unchanged"}
    listed = client.get(f"/api/projects/{slug}/assets/images")
    assert len(listed.json()["images"]) == 1


def test_optimize_photo_jpeg_stays_jpeg(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = client.post("/api/projects", json={"title": "Opt Photo"}).json()["project"][
        "slug"
    ]
    # Smooth gradient — palette MAE gate should reject conversion
    im = Image.new("RGB", (120, 120))
    for y in range(120):
        for x in range(120):
            im.putpixel((x, y), (x * 2, y * 2, (x + y) % 256))
    payload = _jpeg_bytes(im, quality=92)
    up = client.post(
        f"/api/projects/{slug}/assets/images",
        files={"file": ("photo.jpg", payload, "image/jpeg")},
        data={"optimize": "true"},
    )
    assert up.status_code == 202
    job = _wait_job(client, slug, up.json()["job_id"])
    assert job["status"] == "done"
    assert job["image"]["name"].lower().endswith((".jpg", ".jpeg"))
    assert job["strategy"] in {"unchanged", "lossless_png"}
    # Must not have become palette PNG for a photo-like gradient
    assert job["strategy"] != "palette_png"


def test_optimize_photo_png_rejects_palette(settings: Settings, monkeypatch) -> None:
    """Large soft PNG: palette is much smaller, so MAE gate must reject it."""
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = client.post("/api/projects", json={"title": "Opt Photo PNG"}).json()[
        "project"
    ]["slug"]
    im = Image.new("RGB", (320, 240))
    for y in range(240):
        for x in range(320):
            im.putpixel(
                (x, y),
                (
                    (x * 3 + y) % 256,
                    (y * 5 + x // 2) % 256,
                    (x + y * 2) % 256,
                ),
            )
    payload = _png_bytes(im)
    up = client.post(
        f"/api/projects/{slug}/assets/images",
        files={"file": ("soft.png", payload, "image/png")},
        data={"optimize": "true"},
    )
    assert up.status_code == 202
    job = _wait_job(client, slug, up.json()["job_id"], timeout=20.0)
    assert job["status"] == "done"
    assert job["strategy"] != "palette_png"
    assert job["image"]["name"].lower().endswith(".png")
