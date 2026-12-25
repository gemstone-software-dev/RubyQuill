"""Front Matter format folders: migration, fallback, overrides, compile."""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.compile.ir import build_compile_ir
from app.compile.profiles.book import render_html_book_zip
from app.compile.profiles.epub import render_epub
from app.compile.profiles.pdf import render_print_pdf
from app.compile.seed import ensure_export_layout, reset_front_matter_templates
from app.config import Settings
from app.fs.epub_matter import (
    EPUB_FRONT_ROLE_BODIES,
    create_format_folder,
    delete_format_folder,
    ensure_front_matter_formats,
    load_format_role_bodies,
    migrate_legacy_epub_folder,
    resolve_role_bodies,
)
from app.fs.project import ProjectService
from app.fs.tree import load_matter_folder
from app.main import app
from app.uuid7 import uuid7_str


def _patch_settings(settings: Settings, monkeypatch) -> None:
    def _get() -> Settings:
        return settings

    for mod_name in list(sys.modules):
        mod = sys.modules.get(mod_name)
        if mod is not None and hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", _get)
    monkeypatch.setattr("app.config.get_settings", _get)


def _role_html_path(root: Path, fmt: str, role: str) -> Path:
    folder = root / "front_matter" / "variations" / fmt
    meta = json.loads((folder / "_folder.json").read_text(encoding="utf-8"))
    for sid in meta.get("order") or []:
        sm = json.loads((folder / f"{sid}.json").read_text(encoding="utf-8"))
        if sm.get("epub_role") == role:
            return folder / f"{sid}.html"
    raise AssertionError(f"{role} missing in {fmt}")


def test_legacy_epub_folder_migrates_to_default(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    root = Path(ProjectService(settings).get(slug)["path"])
    default_dir = root / "front_matter" / "variations" / "default"
    legacy = root / "front_matter" / "epub"
    default_dir.rename(legacy)
    meta_path = legacy / "_folder.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["type"] = "front_matter_epub"
    meta["title"] = "EPUB"
    meta["id"] = "front-matter-epub"
    meta.pop("format", None)
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    meta = json.loads((legacy / "_folder.json").read_text(encoding="utf-8"))
    title_path = None
    for sid in meta.get("order") or []:
        sm = json.loads((legacy / f"{sid}.json").read_text(encoding="utf-8"))
        if sm.get("epub_role") == "title":
            title_path = legacy / f"{sid}.html"
            break
    assert title_path is not None
    title_path.write_text(
        title_path.read_text(encoding="utf-8") + "<p>Migrated title mark</p>\n",
        encoding="utf-8",
    )

    assert migrate_legacy_epub_folder(root) is True
    ensure_front_matter_formats(slug, settings=settings)
    assert not legacy.exists()
    bodies = load_format_role_bodies(slug, "default", settings=settings)
    assert bodies is not None
    assert "Migrated title mark" in bodies["title"]
    front = load_matter_folder(slug, "front_matter")
    default = next(c for c in front.children if getattr(c, "title", None) == "Default")
    assert default.type == "front_matter_format"  # type: ignore[union-attr]


def test_optional_format_folder_overrides_default(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    root = Path(ProjectService(settings).get(slug)["path"])
    created = create_format_folder(slug, "print", settings=settings)
    assert created["path"] == "front_matter/variations/print"
    print_title = _role_html_path(root, "print", "title")
    print_title.write_text(
        print_title.read_text(encoding="utf-8") + "<p>Print only title</p>\n",
        encoding="utf-8",
    )
    default_bodies = resolve_role_bodies(slug, "html", settings=settings)
    print_bodies = resolve_role_bodies(slug, "print", settings=settings)
    assert "Print only title" not in default_bodies["title"]
    assert "Print only title" in print_bodies["title"]

    front = load_matter_folder(slug, "front_matter")
    titles = [getattr(c, "title", None) for c in front.children]
    assert "Default" in titles
    assert "Print" in titles

    delete_format_folder(slug, "print", settings=settings)
    assert resolve_role_bodies(slug, "print", settings=settings)["title"] == resolve_role_bodies(
        slug, "default", settings=settings
    )["title"]


def test_html_index_uses_default_role_bodies(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    root = Path(ProjectService(settings).get(slug)["path"])
    ensure_export_layout(root)
    title_path = _role_html_path(root, "default", "title")
    title_path.write_text(
        title_path.read_text(encoding="utf-8") + "<p>HTML index chrome mark</p>\n",
        encoding="utf-8",
    )
    job_id = uuid7_str()
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    zip_path = render_html_book_zip(slug, job_id=job_id, settings=settings)
    with zipfile.ZipFile(zip_path) as zf:
        index = zf.read("index.html").decode("utf-8")
    assert "HTML index chrome mark" in index
    assert 'class="rq-book-title"' in index
    assert "<$title_page>" not in index


def test_html_folder_overrides_index_only(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    root = Path(ProjectService(settings).get(slug)["path"])
    ensure_export_layout(root)
    create_format_folder(slug, "html", settings=settings)
    html_title = _role_html_path(root, "html", "title")
    html_title.write_text(
        html_title.read_text(encoding="utf-8") + "<p>Web title override</p>\n",
        encoding="utf-8",
    )
    ir = build_compile_ir(slug, settings=settings)
    assert "Web title override" in ir.html_front_templates["title"]
    assert "Web title override" not in ir.epub_front_templates["title"]
    assert "Web title override" not in ir.print_front_templates["title"]

    job_id = uuid7_str()
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    zip_path = render_html_book_zip(slug, job_id=job_id, settings=settings)
    with zipfile.ZipFile(zip_path) as zf:
        index = zf.read("index.html").decode("utf-8")
    assert "Web title override" in index


def test_print_uses_default_then_print_override(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    settings.keep_print_workdir = True
    slug = project["slug"]
    svc = ProjectService(settings)
    svc.update(slug, {"book_subtitle": "A Tide of Ash", "copyright": "Ada Lovelace"})
    root = Path(svc.get(slug)["path"])
    title_path = _role_html_path(root, "default", "title")
    title_path.write_text(
        title_path.read_text(encoding="utf-8") + "<p>Default print chrome</p>\n",
        encoding="utf-8",
    )
    job_default = "pdf-front-default"
    render_print_pdf(slug, job_id=job_default, settings=settings)
    default_src = (
        root / "_exports" / job_default / "print" / "book.typ"
    ).read_text(encoding="utf-8")
    assert "A Tide of Ash" in default_src
    assert "Default print chrome" in default_src
    assert "heading_1" not in default_src.split("A Tide of Ash", 1)[0][-200:]

    create_format_folder(slug, "print", settings=settings)
    print_title = _role_html_path(root, "print", "title")
    print_title.write_text(
        print_title.read_text(encoding="utf-8").replace(
            "Default print chrome", "Print folder chrome"
        ),
        encoding="utf-8",
    )
    job_print = "pdf-front-print"
    render_print_pdf(slug, job_id=job_print, settings=settings)
    print_src = (root / "_exports" / job_print / "print" / "book.typ").read_text(
        encoding="utf-8"
    )
    assert "Print folder chrome" in print_src
    assert "Default print chrome" not in print_src


def test_epub_uses_default_role_bodies(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    root = Path(ProjectService(settings).get(slug)["path"])
    title_path = _role_html_path(root, "default", "title")
    title_path.write_text(
        title_path.read_text(encoding="utf-8") + "<p>EPUB default chrome</p>\n",
        encoding="utf-8",
    )
    job_id = uuid7_str()
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    epub_path = render_epub(slug, job_id=job_id, settings=settings)
    with zipfile.ZipFile(epub_path) as zf:
        title = zf.read("EPUB/xhtml/title.xhtml").decode("utf-8")
    assert "EPUB default chrome" in title


def test_reset_recopies_overrides_from_default(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    root = Path(ProjectService(settings).get(slug)["path"])
    create_format_folder(slug, "epub", settings=settings)
    default_title = _role_html_path(root, "default", "title")
    epub_title = _role_html_path(root, "epub", "title")
    default_title.write_text("<!-- customized default -->\n", encoding="utf-8")
    epub_title.write_text("<!-- customized epub -->\n", encoding="utf-8")
    reset_front_matter_templates(slug, settings=settings)
    restored_default = load_format_role_bodies(slug, "default", settings=settings)
    restored_epub = load_format_role_bodies(slug, "epub", settings=settings)
    assert restored_default is not None and restored_epub is not None
    assert "rq-book-title" in restored_default["title"]
    assert restored_epub["title"] == restored_default["title"]


def test_format_folder_api(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = project["slug"]
    created = client.post(f"/api/projects/{slug}/front-matter/formats/html")
    assert created.status_code == 200, created.text
    titles = [
        child["title"]
        for child in created.json()["tree"]["front_matter"]["children"]
        if child.get("type") == "front_matter_format"
    ]
    assert titles == ["Default", "HTML"]
    removed = client.delete(f"/api/projects/{slug}/front-matter/formats/html")
    assert removed.status_code == 200, removed.text
    reset = client.post(f"/api/projects/{slug}/compile/reset-front-matter")
    assert reset.status_code == 200, reset.text
    alias = client.post(f"/api/projects/{slug}/compile/reset-epub-front-matter")
    assert alias.status_code == 200, alias.text


def test_old_stock_note_and_dedication_rewrite_on_open(
    project, settings, monkeypatch
):
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    root = Path(ProjectService(settings).get(slug)["path"])
    note_path = _role_html_path(root, "default", "content_note")
    dedic_path = _role_html_path(root, "default", "dedication")
    note_path.write_text(
        note_path.read_text(encoding="utf-8").split("-->", 1)[0]
        + "-->\n"
        + '<p class="rq-content-note" data-rq-epub-role="content_note"><$content_note></p>\n',
        encoding="utf-8",
    )
    dedic_path.write_text(
        dedic_path.read_text(encoding="utf-8").split("-->", 1)[0]
        + "-->\n"
        + '<p class="rq-dedication" data-rq-epub-role="dedication"><$dedication></p>\n',
        encoding="utf-8",
    )
    ensure_front_matter_formats(slug, settings=settings)
    bodies = load_format_role_bodies(slug, "default", settings=settings)
    assert bodies is not None
    assert bodies["content_note"] == EPUB_FRONT_ROLE_BODIES["content_note"].strip()
    assert bodies["dedication"] == EPUB_FRONT_ROLE_BODIES["dedication"].strip()
