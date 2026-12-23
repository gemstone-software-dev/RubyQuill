"""ISBN row normalize, migrate, checksum, and EPUB identifier persistence."""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.compile.isbns import (
    isbn_checksum_ok,
    isbn_display_lines,
    isbn_line,
    normalize_isbn_rows,
    sync_isbn_fields,
)
from app.compile.profiles.epub import render_epub
from app.config import Settings
from app.fs.paths import PROJECT_CONFIG_NAME
from app.fs.project import ProjectService
from app.main import app
from app.uuid7 import uuid7_str

VALID_ISBN13 = "978-0-306-40615-7"
VALID_ISBN13_B = "978-0-14-044913-6"
VALID_ISBN10 = "0-306-40615-2"
VALID_ISBN10_X = "0-8044-2957-X"
INVALID_ISBN13 = "978-1-234-56789-0"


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


def test_isbn_line_formatting() -> None:
    assert isbn_line("", VALID_ISBN13) == f"ISBN {VALID_ISBN13}"
    assert isbn_line("Paperback", VALID_ISBN13) == (
        f"ISBN {VALID_ISBN13} (Paperback)"
    )
    assert isbn_line("Ebook", f"ISBN {VALID_ISBN13_B}") == (
        f"ISBN {VALID_ISBN13_B} (Ebook)"
    )
    assert isbn_line("Paperback", "") == ""


def test_normalize_isbn_rows_drops_blank_and_legacy() -> None:
    rows = normalize_isbn_rows(
        [
            {"description": "Paperback", "isbn": "978-1"},
            {"description": "Skip", "isbn": "  "},
            {"isbn": "978-2"},
        ]
    )
    assert rows == [
        {"description": "Paperback", "isbn": "978-1"},
        {"description": "", "isbn": "978-2"},
    ]
    assert normalize_isbn_rows(None, legacy_isbn="978-legacy") == [
        {"description": "", "isbn": "978-legacy"}
    ]
    assert isbn_display_lines(rows) == [
        "ISBN 978-1 (Paperback)",
        "ISBN 978-2",
    ]


def test_sync_isbn_fields_migrates_legacy_string() -> None:
    data = {"isbn": VALID_ISBN13}
    assert sync_isbn_fields(data) is True
    assert data["isbns"] == [{"description": "", "isbn": VALID_ISBN13}]
    assert data["isbn"] == VALID_ISBN13
    assert sync_isbn_fields(data) is False


def test_isbn_checksums() -> None:
    assert isbn_checksum_ok(VALID_ISBN13) is True
    assert isbn_checksum_ok(f"ISBN {VALID_ISBN13}") is True
    assert isbn_checksum_ok(VALID_ISBN10) is True
    assert isbn_checksum_ok(VALID_ISBN10_X) is True
    assert isbn_checksum_ok("080442957X") is True
    assert isbn_checksum_ok(INVALID_ISBN13) is False
    assert isbn_checksum_ok("978-0-306-40615-8") is False
    assert isbn_checksum_ok("0-306-40615-3") is False
    assert isbn_checksum_ok("978-1") is False


def test_project_open_migrates_legacy_isbn(
    project, settings: Settings
) -> None:
    slug = project["slug"]
    svc = ProjectService(settings)
    root = Path(svc.get(slug)["path"])
    cfg_path = root / PROJECT_CONFIG_NAME
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    raw["isbn"] = "978-0-111-22222-3"
    raw.pop("isbns", None)
    cfg_path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    opened = svc.get(slug)
    assert opened["isbns"] == [
        {"description": "", "isbn": "978-0-111-22222-3"}
    ]
    assert opened["isbn"] == "978-0-111-22222-3"
    stored = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert stored["isbns"] == opened["isbns"]


def test_patch_rejects_invalid_isbn_and_ignores_epub_id(
    project, settings: Settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = project["slug"]
    bad = client.patch(
        f"/api/projects/{slug}/config",
        json={"isbns": [{"description": "Paperback", "isbn": INVALID_ISBN13}]},
    )
    assert bad.status_code == 400
    assert "Invalid ISBN checksum" in bad.json()["detail"]

    good = client.patch(
        f"/api/projects/{slug}/config",
        json={"isbns": [{"description": "Paperback", "isbn": VALID_ISBN13}]},
    )
    assert good.status_code == 200
    before = good.json()["project"].get("epub_id")
    ignored = client.patch(
        f"/api/projects/{slug}/config",
        json={"epub_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"},
    )
    assert ignored.status_code == 200
    assert ignored.json()["project"].get("epub_id") == before


def test_compile_rejects_invalid_isbn(
    project, settings: Settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = project["slug"]
    root = Path(ProjectService(settings).get(slug)["path"])
    cfg_path = root / PROJECT_CONFIG_NAME
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    raw["isbn"] = INVALID_ISBN13
    raw["isbns"] = [{"description": "", "isbn": INVALID_ISBN13}]
    cfg_path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")

    stored = client.post(
        f"/api/projects/{slug}/compile",
        json={"targets": ["html"]},
    )
    assert stored.status_code == 400
    assert "Invalid ISBN checksum" in stored.json()["detail"]

    override = client.post(
        f"/api/projects/{slug}/compile",
        json={
            "targets": ["html"],
            "overrides": {
                "isbns": [{"description": "Ebook", "isbn": INVALID_ISBN13}]
            },
        },
    )
    assert override.status_code == 400
    assert "Invalid ISBN checksum" in override.json()["detail"]


def test_epub_identifier_is_stable(
    project, settings: Settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    svc = ProjectService(settings)
    assert svc.get(slug).get("epub_id") in (None, "")
    root = Path(svc.get(slug)["path"])

    job_a = uuid7_str()
    (root / "_exports" / job_a).mkdir(parents=True, exist_ok=True)
    first = render_epub(slug, job_id=job_a, settings=settings)
    stored = svc.get(slug)["epub_id"]
    assert stored
    with zipfile.ZipFile(first) as zf:
        opf_a = zf.read("EPUB/package.opf").decode("utf-8")
    assert f"urn:uuid:{stored}" in opf_a

    job_b = uuid7_str()
    (root / "_exports" / job_b).mkdir(parents=True, exist_ok=True)
    second = render_epub(
        slug,
        job_id=job_b,
        settings=settings,
        config_override={"book_title": "Override Title"},
    )
    assert svc.get(slug)["epub_id"] == stored
    with zipfile.ZipFile(second) as zf:
        opf_b = zf.read("EPUB/package.opf").decode("utf-8")
    assert f"urn:uuid:{stored}" in opf_b
