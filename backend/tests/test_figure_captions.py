"""Compile-time figure caption numbering."""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from fastapi.testclient import TestClient

from app.compile.figures import number_figure_captions
from app.compile.ir import build_compile_ir
from app.compile.profiles.book import render_html_book_zip
from app.compile.profiles.docx import render_docx
from app.compile.profiles.epub import render_epub
from app.compile.profiles.pdf import render_print_pdf
from app.config import Settings
from app.fs.atomic import atomic_write_text
from app.fs.paths import resolve_project
from app.fs.project import ProjectService
from app.fs.tree import FolderNode, SceneNode, create_node, load_manuscript_tree
from app.main import app
from app.uuid7 import uuid7_str

W_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
_CAPTION = "The worn crest of the old mountain kings"
_FIGURE = (
    '<p><span data-rq-figure="" data-align="center" data-width="90%" '
    f'data-caption="{_CAPTION}" class="rq-figure rq-figure-center">'
    '<img src="images/crest.png" alt="crest">'
    f'<span data-rq-caption="">{_CAPTION}</span>'
    "</span></p>"
)
_UNCAPTIONED = (
    '<p><span data-rq-figure="" data-align="center" class="rq-figure rq-figure-center">'
    '<img src="images/plain.png" alt="plain">'
    '<span data-rq-caption=""></span>'
    "</span></p>"
)
_HEADER = '<img class="rq-chapter-header-image" src="images/header.png" alt="">'
_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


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


def _docx_text(path: Path) -> str:
    with zipfile.ZipFile(path) as zf:
        root = ET.fromstring(zf.read("word/document.xml"))
    return "".join(node.text or "" for node in root.findall(".//w:t", W_NS))


def _zip_text(path: Path, suffix: str) -> str:
    chunks: list[str] = []
    with zipfile.ZipFile(path) as zf:
        for name in zf.namelist():
            if name.endswith(suffix):
                chunks.append(zf.read(name).decode("utf-8"))
    return "\n".join(chunks)


def test_number_figure_captions_updates_attr_and_span() -> None:
    html = _UNCAPTIONED + _FIGURE + _HEADER
    out, nxt = number_figure_captions(html, start=1)
    assert nxt == 2
    assert f'data-caption="Figure 1: {_CAPTION}"' in out
    assert f'<span data-rq-caption="">Figure 1: {_CAPTION}</span>' in out
    assert 'data-caption=""' not in out
    assert _HEADER in out
    assert "Figure 1:" not in _UNCAPTIONED
    assert out.count("Figure 1:") == 2


def test_number_figure_captions_skips_empty_and_keeps_order() -> None:
    second = _FIGURE.replace(_CAPTION, "Second crest")
    html = _FIGURE + _UNCAPTIONED + second
    out, nxt = number_figure_captions(html, start=3)
    assert nxt == 5
    assert "Figure 3: " + _CAPTION in out
    assert "Figure 4: Second crest" in out
    assert "Figure 5:" not in out


def test_figure_caption_numbers_default_off_and_migrate(
    project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    cfg = ProjectService(settings).get(slug)
    assert cfg["figure_caption_numbers"] is False
    root = Path(cfg["path"])
    pj = root / "rq.project_config.json"
    data = json.loads(pj.read_text(encoding="utf-8"))
    data.pop("figure_caption_numbers", None)
    pj.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    migrated = ProjectService(settings).get(slug)
    assert migrated["figure_caption_numbers"] is False


def test_figure_caption_numbers_override_rejects_non_bool(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = cinder_crown_project["slug"]
    res = client.post(
        f"/api/projects/{slug}/compile",
        json={"targets": ["html"], "overrides": {"figure_caption_numbers": "yes"}},
    )
    assert res.status_code == 400, res.text


def test_ir_numbers_front_matter_then_chapters(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    svc = ProjectService(settings)
    root = Path(svc.get(slug)["path"])
    fm = create_node(
        slug,
        kind="scene",
        parent_relpath="front_matter/default",
        title="Plate",
        settings=settings,
    )
    fm_id = fm["node"]["id"]
    atomic_write_text(
        root / "front_matter" / "default" / f"{fm_id}.html",
        f'<!-- rq:scene id="{fm_id}" title="Plate" meta="{fm_id}.json" -->\n'
        + _FIGURE.replace("Figure 1: ", "").replace(_CAPTION, "Frontispiece")
        + "\n",
    )

    plain = build_compile_ir(slug, settings=settings)
    chapter = next(
        page
        for page in plain.pages
        if page.kind == "chapter" and _CAPTION in page.body_html
    )
    assert f"Figure 1: {_CAPTION}" not in chapter.body_html
    assert _CAPTION in chapter.body_html
    assert "Figure 1: Frontispiece" not in plain.front_matter_html

    numbered = build_compile_ir(
        slug,
        settings=settings,
        config_override={"figure_caption_numbers": True},
    )
    assert "Figure 1: Frontispiece" in numbered.front_matter_html
    assert 'data-caption="Figure 1: Frontispiece"' in numbered.front_pages[-1].body_html
    numbered_chapter = next(
        page
        for page in numbered.pages
        if page.kind == "chapter" and "mountain kings" in page.body_html
    )
    assert f"Figure 2: {_CAPTION}" in numbered_chapter.body_html
    assert f'data-caption="Figure 2: {_CAPTION}"' in numbered_chapter.body_html
    assert numbered_chapter.header_image_zip is None or "Figure" not in (
        numbered_chapter.header_image_zip or ""
    )


def test_compile_formats_share_figure_caption_numbers(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    settings.keep_print_workdir = True
    slug = cinder_crown_project["slug"]
    root = resolve_project(slug, settings)
    images = root / "assets" / "images"
    images.mkdir(parents=True, exist_ok=True)

    default_html = render_html_book_zip(
        slug, job_id=uuid7_str(), settings=settings
    )
    default_blob = _zip_text(default_html, ".html")
    assert _CAPTION in default_blob
    assert f"Figure 1: {_CAPTION}" not in default_blob

    override = {"figure_caption_numbers": True}
    html_zip = render_html_book_zip(
        slug, job_id=uuid7_str(), settings=settings, config_override=override
    )
    html_blob = _zip_text(html_zip, ".html")
    assert f"Figure 1: {_CAPTION}" in html_blob

    epub_path = render_epub(
        slug, job_id=uuid7_str(), settings=settings, config_override=override
    )
    epub_blob = _zip_text(epub_path, ".xhtml")
    assert f"Figure 1: {_CAPTION}" in epub_blob

    docx_path = render_docx(
        slug, job_id="docx-figures", settings=settings, config_override=override
    )
    assert f"Figure 1: {_CAPTION}" in _docx_text(docx_path)

    pdf_path = render_print_pdf(
        slug, job_id="pdf-figures", settings=settings, config_override=override
    )
    assert pdf_path.is_file()
    source = (
        root / "_exports" / "pdf-figures" / "print" / "book.typ"
    ).read_text(encoding="utf-8")
    assert "#set figure(numbering: none)" in source
    assert f"Figure 1: {_CAPTION}" in source

    default_pdf = render_print_pdf(slug, job_id="pdf-figures-off", settings=settings)
    assert default_pdf.is_file()
    off_source = (
        root / "_exports" / "pdf-figures-off" / "print" / "book.typ"
    ).read_text(encoding="utf-8")
    assert "#set figure(numbering: none)" in off_source
    assert f"caption: [{_CAPTION}]" in off_source
    assert f"Figure 1: {_CAPTION}" not in off_source

    tree = load_manuscript_tree(slug)
    scene_html = ""
    for section in tree.root.children:
        if not isinstance(section, FolderNode):
            continue
        for chapter in section.children:
            if not isinstance(chapter, FolderNode):
                continue
            for child in chapter.children:
                if isinstance(child, SceneNode):
                    text = Path(child.path).read_text(encoding="utf-8")
                    if _CAPTION in text:
                        scene_html = text
    assert scene_html
    assert f"Figure 1: {_CAPTION}" not in scene_html
