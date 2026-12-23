"""ISBN row normalize, migrate, and display formatting."""

from __future__ import annotations

import json
from pathlib import Path

from app.compile.isbns import (
    isbn_display_lines,
    isbn_line,
    normalize_isbn_rows,
    sync_isbn_fields,
)
from app.config import Settings
from app.fs.paths import PROJECT_CONFIG_NAME
from app.fs.project import ProjectService


def test_isbn_line_formatting() -> None:
    assert isbn_line("", "978-1-234-56789-0") == "ISBN 978-1-234-56789-0"
    assert isbn_line("Paperback", "978-1-234-56789-0") == (
        "ISBN 978-1-234-56789-0 (Paperback)"
    )
    assert isbn_line("Ebook", "ISBN 978-1-234-56789-2") == (
        "ISBN 978-1-234-56789-2 (Ebook)"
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
    data = {"isbn": "978-1-234-56789-0"}
    assert sync_isbn_fields(data) is True
    assert data["isbns"] == [
        {"description": "", "isbn": "978-1-234-56789-0"}
    ]
    assert data["isbn"] == "978-1-234-56789-0"
    assert sync_isbn_fields(data) is False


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
