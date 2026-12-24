"""Font license classification, Google id recording, BYO upload, export packaging."""

from __future__ import annotations

import json
import sys
from io import BytesIO
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock
import pytest
from fastapi.testclient import TestClient
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

from app.config import Settings
from app.compile.fonts_export import copy_fonts_for_export, resolve_core_fonts_root
from app.fs import fonts as fonts_fs
from app.fs.font_licenses import (
    LICENSE_APACHE,
    LICENSE_OFL,
    LICENSE_UFL,
    LICENSE_UNKNOWN,
    classify_license_text,
    classify_upload,
    collect_font_license_warnings,
    license_from_google_tree,
)
from app.fs.paths import PROJECT_CONFIG_NAME, resolve_project
from app.main import app


def _patch_settings(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    def _get() -> Settings:
        return settings

    for mod_name in list(sys.modules):
        if not mod_name.startswith("app."):
            continue
        mod = sys.modules.get(mod_name)
        if mod is not None and hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", _get)
    monkeypatch.setattr("app.config.get_settings", _get)


def _minimal_ttf_bytes(*, italic: bool = False, ofl: bool = True) -> bytes:
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", "A"])
    fb.setupCharacterMap({ord("A"): "A"})
    pen = TTGlyphPen(None)
    pen.moveTo((0, 0))
    pen.lineTo((500, 0))
    pen.lineTo((500, 700))
    pen.lineTo((0, 700))
    pen.closePath()
    glyph = pen.glyph()
    empty = TTGlyphPen(None).glyph()
    fb.setupGlyf({".notdef": empty, "A": glyph})
    metrics = {".notdef": (500, 0), "A": (500, 0)}
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable(
        {
            "familyName": "TestFace",
            "styleName": "Italic" if italic else "Regular",
            "uniqueFontIdentifier": "TestFace",
            "fullName": "TestFace Italic" if italic else "TestFace",
            "psName": "TestFace-Italic" if italic else "TestFace-Regular",
            "version": "1.0",
        }
    )
    fb.setupOS2(sTypoAscender=800, sTypoDescender=-200, fsSelection=1 if italic else 64)
    fb.setupPost()
    font = fb.font
    if ofl:
        name = font["name"]
        name.setName(
            "Copyright Test Authors",
            0,
            3,
            1,
            0x409,
        )
        name.setName(
            "This Font Software is licensed under the SIL Open Font License, Version 1.1.",
            13,
            3,
            1,
            0x409,
        )
        name.setName("https://scripts.sil.org/OFL", 14, 3, 1, 0x409)
    out = BytesIO()
    font.save(out)
    return out.getvalue()


def test_classify_license_text() -> None:
    assert classify_license_text("SIL Open Font License Version 1.1") == LICENSE_OFL
    assert (
        classify_license_text("Apache License\nVersion 2.0, January 2004")
        == LICENSE_APACHE
    )
    assert classify_license_text("UBUNTU FONT LICENCE Version 1.0") == LICENSE_UFL
    assert classify_license_text("All rights reserved") == LICENSE_UNKNOWN


def test_license_from_google_tree() -> None:
    assert license_from_google_tree("ofl") == LICENSE_OFL
    assert license_from_google_tree("apache") == LICENSE_APACHE
    assert license_from_google_tree("ufl") == LICENSE_UFL


def test_classify_upload_prefers_license_file() -> None:
    ttf = _minimal_ttf_bytes(ofl=True)
    assert (
        classify_upload(
            license_text="Apache License Version 2.0",
            font_blobs=[ttf],
        )
        == LICENSE_APACHE
    )


def test_collect_font_license_warnings_upload() -> None:
    warnings = collect_font_license_warnings(
        custom_styles={
            "paragraph": {
                "normal": {"attrs": {"font_family": "Custom"}}
            }
        },
        project_fonts=[
            {
                "family": "Custom",
                "source": "upload",
                "license": LICENSE_OFL,
            }
        ],
    )
    assert any("Uploaded font" in w for w in warnings)


def test_upload_requires_ack(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    created = client.post("/api/projects", json={"title": "FontAck"}).json()
    slug = created["project"]["slug"]
    ttf = _minimal_ttf_bytes()
    res = client.post(
        f"/api/projects/{slug}/fonts/upload",
        data={"family": "AckFace", "license_ack": "false"},
        files=[("files", ("AckFace.ttf", ttf, "font/ttf"))],
    )
    assert res.status_code == 400


def test_upload_rejects_core_name(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    created = client.post("/api/projects", json={"title": "FontCore"}).json()
    slug = created["project"]["slug"]
    ttf = _minimal_ttf_bytes()
    res = client.post(
        f"/api/projects/{slug}/fonts/upload",
        data={"family": "Source Serif 4", "license_ack": "true"},
        files=[("files", ("SourceSerif4.ttf", ttf, "font/ttf"))],
    )
    assert res.status_code == 400


def test_upload_project_font_sets_license(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    created = client.post("/api/projects", json={"title": "FontUp"}).json()
    slug = created["project"]["slug"]
    ttf = _minimal_ttf_bytes(ofl=True)
    ofl_text = "SIL Open Font License Version 1.1"
    res = client.post(
        f"/api/projects/{slug}/fonts/upload",
        data={"family": "UploadFace", "license_ack": "true"},
        files=[
            ("files", ("UploadFace.ttf", ttf, "font/ttf")),
            ("license_file", ("OFL.txt", ofl_text.encode(), "text/plain")),
        ],
    )
    assert res.status_code == 200, res.text
    entry = res.json()["font"]
    assert entry["source"] == "upload"
    assert entry["license"] == LICENSE_OFL
    assert entry["license_ack"] is True
    assert entry["files"]
    root = resolve_project(slug, settings)
    family_dir = root / "assets" / "fonts" / "UploadFace"
    assert family_dir.is_dir()
    assert list(family_dir.glob("*.woff2"))
    assert not list(family_dir.glob("*.txt"))


def test_google_download_records_license(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    created = client.post("/api/projects", json={"title": "FontGoog"}).json()
    slug = created["project"]["slug"]
    ttf = _minimal_ttf_bytes()

    listing = [
        {
            "name": "Demo[wght].ttf",
            "download_url": "https://example.test/Demo.ttf",
            "type": "file",
        }
    ]

    async def fake_resolve(_client: Any, family: str, _font_id: str | None):
        return "ofl", listing

    class FakeResponse:
        def __init__(self, content: bytes) -> None:
            self.content = content

        def raise_for_status(self) -> None:
            return None

    class FakeAsyncClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> FakeAsyncClient:
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def get(self, url: str, headers: dict | None = None) -> FakeResponse:
            return FakeResponse(ttf)

    async def fake_id(_family: str) -> str | None:
        return "demo"

    monkeypatch.setattr(fonts_fs, "_resolve_google_listing", fake_resolve)
    monkeypatch.setattr(fonts_fs.httpx2, "AsyncClient", FakeAsyncClient)
    monkeypatch.setattr(fonts_fs, "_fontsource_id_for_family", fake_id)

    res = client.post(
        f"/api/projects/{slug}/fonts/google",
        json={"family": "Demo", "weights": [400, 700]},
    )
    assert res.status_code == 200, res.text
    entry = res.json()["font"]
    assert entry["license"] == LICENSE_OFL
    assert entry["source"] == "google"


def test_ensure_backfills_license(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    created = client.post("/api/projects", json={"title": "FontBack"}).json()
    slug = created["project"]["slug"]
    root = resolve_project(slug, settings)
    cfg_path = root / PROJECT_CONFIG_NAME

    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["project_fonts"] = [
        {
            "id": "0195test",
            "family": "LegacyFace",
            "source": "google",
            "weights": [400],
            "files": ["assets/fonts/LegacyFace/roman.woff2"],
            "faces": [],
            "variable": True,
        }
    ]
    cfg_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")

    class FakeClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def __enter__(self) -> FakeClient:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def get(self, url: str, headers: dict | None = None) -> MagicMock:
            mock = MagicMock()
            if "/ofl/" in url:
                mock.status_code = 200
                mock.json.return_value = [{"name": "x.ttf", "download_url": "u"}]
            else:
                mock.status_code = 404
            mock.raise_for_status = MagicMock()
            return mock

    monkeypatch.setattr(fonts_fs.httpx2, "Client", FakeClient)
    fonts = fonts_fs.ensure_project_font_licenses(slug, settings=settings)
    assert fonts[0]["license"] == LICENSE_OFL


def test_export_copies_license_once(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_settings(settings, monkeypatch)
    core = resolve_core_fonts_root()
    assert core is not None
    dest = tmp_path / "fonts"
    css = copy_fonts_for_export(
        project_root=tmp_path,
        custom_styles={
            "paragraph": {
                "normal": {"attrs": {"font_family": "Source Serif 4"}}
            }
        },
        project_fonts=[],
        dest_fonts_dir=dest,
    )
    assert "@font-face" in css
    assert (dest / "OFL-1.1.txt").is_file()
    assert (dest / "NOTICE").is_file()
    assert not (dest / "Apache-2.0.txt").exists()
    # Only one OFL copy at root
    ofl_files = list(dest.rglob("OFL-1.1.txt"))
    assert len(ofl_files) == 1


def test_export_project_apache_license_once(tmp_path: Path) -> None:
    core = resolve_core_fonts_root()
    assert core is not None
    family_dir = tmp_path / "assets" / "fonts" / "ApacheFace"
    family_dir.mkdir(parents=True)
    # Copy a real core woff2 so export has bytes
    src = core / "OpenSans" / "roman.woff2"
    if not src.is_file():
        pytest.skip("core OpenSans missing")
    dest_woff = family_dir / "roman.woff2"
    dest_woff.write_bytes(src.read_bytes())
    dest = tmp_path / "out-fonts"
    copy_fonts_for_export(
        project_root=tmp_path,
        custom_styles={
            "paragraph": {
                "normal": {"attrs": {"font_family": "ApacheFace"}}
            }
        },
        project_fonts=[
            {
                "family": "ApacheFace",
                "source": "google",
                "license": LICENSE_APACHE,
                "files": ["assets/fonts/ApacheFace/roman.woff2"],
                "faces": [
                    {
                        "file": "assets/fonts/ApacheFace/roman.woff2",
                        "style": "normal",
                        "weight": "400",
                        "variable": True,
                    }
                ],
                "weights": [400],
            }
        ],
        dest_fonts_dir=dest,
    )
    assert (dest / "Apache-2.0.txt").is_file()
    assert not (dest / "OFL-1.1.txt").exists()
    assert len(list(dest.rglob("Apache-2.0.txt"))) == 1
