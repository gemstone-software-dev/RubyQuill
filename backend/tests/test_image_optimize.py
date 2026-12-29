"""Image upload optimize jobs (Pillow)."""

from __future__ import annotations

import io
import struct
import sys
import time
import zlib
from urllib.parse import quote

from fastapi.testclient import TestClient
from PIL import Image, ImageCms

from app.config import Settings
from app.fs.image_optimize import _reencode_png, optimize_image_bytes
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


def _open(data: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(data))
    im.load()
    return im


def _png16_rgb(size: int = 8) -> bytes:
    """16-bit RGB PNG, which Pillow can read but not write."""

    def chunk(tag: bytes, body: bytes) -> bytes:
        crc = struct.pack(">I", zlib.crc32(tag + body))
        return struct.pack(">I", len(body)) + tag + body + crc

    row = b"\0" + bytes((i * 7) % 256 for i in range(size * 6))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 16, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(row * size))
        + chunk(b"IEND", b"")
    )


def test_lossless_png_shrinks_and_keeps_metadata() -> None:
    # Same many-color gradient as the palette-reject test, stored uncompressed.
    im = Image.new("RGB", (320, 240))
    im.putdata(
        [
            ((x * 3 + y) % 256, (y * 5 + x // 2) % 256, (x + y * 2) % 256)
            for y in range(240)
            for x in range(320)
        ]
    )
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation
    buf = io.BytesIO()
    im.save(
        buf,
        format="PNG",
        compress_level=0,
        icc_profile=icc,
        dpi=(300, 300),
        exif=exif,
    )
    data = buf.getvalue()

    out, name, strategy = optimize_image_bytes(data, "soft.png")

    assert (name, strategy) == ("soft.png", "lossless_png")
    assert len(out) < len(data)
    result = _open(out)
    assert result.mode == "RGB"
    assert result.tobytes() == im.tobytes()
    assert result.info["icc_profile"] == icc
    assert [round(v) for v in result.info["dpi"]] == [300, 300]
    assert result.getexif()[0x0112] == 6


def test_lossless_png_skips_16_bit() -> None:
    data = _png16_rgb()
    im = _open(data)
    assert im.mode == "RGB"  # already reduced to 8 bits per channel
    assert _reencode_png(im, data) is None


def test_lossless_png_skips_animated() -> None:
    frames = [Image.new("RGB", (8, 8), c) for c in ((255, 0, 0), (0, 0, 255))]
    buf = io.BytesIO()
    frames[0].save(buf, format="PNG", save_all=True, append_images=frames[1:])
    data = buf.getvalue()
    im = _open(data)
    assert im.is_animated
    assert _reencode_png(im, data) is None


def test_lossless_png_skips_mislabeled_file() -> None:
    data = _jpeg_bytes(Image.new("RGB", (8, 8), (10, 20, 30)))
    assert _reencode_png(_open(data), data) is None
