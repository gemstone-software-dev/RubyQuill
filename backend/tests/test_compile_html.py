"""HTML compile: placeholders, IR/TOC, zip, job API."""

from __future__ import annotations

import json
import sys
import time
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.compile.footnotes import rewrite_footnote_markers
from app.compile.generator import compile_generator
from app.compile.ir import (
    TocEntry,
    build_compile_ir,
    build_toc_html,
    chapter_display_title,
    chapter_slug_source,
    join_scene_bodies,
)
from app.compile.placeholders import (
    adapt_role_paragraph_html,
    expand_placeholders,
    normalize_var_spans_to_tokens,
    plain_text_to_role_paragraphs,
    strip_comments,
    strip_scene_header,
)
from app.compile.profiles.book import render_html_book_zip
from app.config import Settings
from app.demo.cinder_crown import AUTHOR, TITLE
from app.fs.atomic import atomic_write_text
from app.fs.project import ProjectService
from app.fs.tree import FolderNode, create_node, load_manuscript_tree, update_folder_meta
from app.main import app
from app.uuid7 import uuid7_str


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


def test_placeholder_expand_and_strip():
    html = (
        '<!-- rq:scene id="x" title="T" meta="x.json" -->\n'
        '<p>Hello <span data-rq-var="author">author</span> '
        '<mark data-rq-comment="n">world</mark></p>'
    )
    body = strip_scene_header(html)
    body = strip_comments(body)
    body = normalize_var_spans_to_tokens(body)
    out, missing = expand_placeholders(body, {"author": AUTHOR})
    assert "<$author>" not in out
    assert AUTHOR in out
    assert "world" in out
    assert "data-rq-comment" not in out
    assert missing == []


def test_chapter_display_and_toc_style():
    titled, _, has_title = chapter_display_title("Smoke on the Ridge", 1, "both")
    assert has_title
    assert titled == "Chapter 1: Smoke on the Ridge"
    generic, _, has2 = chapter_display_title("Chapter 1", 1, "both")
    assert not has2
    assert generic == "Chapter 1"

    bare, bare_num, bare_has = chapter_display_title(
        "Smoke on the Ridge", 1, "bare-number"
    )
    assert bare == "1"
    assert bare_num == "1"
    assert not bare_has

    numbered, num_label, num_has = chapter_display_title(
        "Smoke on the Ridge", 2, "chapter-number"
    )
    assert numbered == "Chapter 2"
    assert num_label == "Chapter 2"
    assert not num_has

    title_only, title_num, title_has = chapter_display_title(
        "Smoke on the Ridge", 1, "title"
    )
    assert title_only == "Smoke on the Ridge"
    assert title_num is None
    assert title_has

    defaulted, _, _ = chapter_display_title(
        "Smoke on the Ridge", 1, "chapter-number-title"
    )
    assert defaulted == "Chapter 1: Smoke on the Ridge"

    assert chapter_slug_source("Into the Glass Caverns", 4) == "Into the Glass Caverns"
    assert chapter_slug_source("Chapter 1", 1) == ""
    assert chapter_slug_source("Chapter 2: Blood and Starlight", 2) == "Blood and Starlight"

    toc = build_toc_html(
        [TocEntry(kind="chapter", title="Chapter 1", href="c1.html")],
        ordered=False,
    )
    assert "<ul" in toc
    assert "rq-toc-plain" in toc


def test_toc_nested_ol_name_only_and_back_siblings():
    toc = build_toc_html(
        [
            TocEntry(kind="section", title="Part I: The Ember Tithe"),
            TocEntry(
                kind="chapter",
                title="Smoke on the Ridge",
                href="chapter-01-smoke-on-the-ridge.html",
            ),
            TocEntry(
                kind="chapter",
                title="The Ashen March",
                href="chapter-02-the-ashen-march.html",
            ),
            TocEntry(
                kind="chapter",
                title="Crossing the Scorched Ford",
                href="chapter-03-crossing-the-scorched-ford.html",
            ),
            TocEntry(kind="section", title="Part II: The Cinder Crown"),
            TocEntry(
                kind="chapter",
                title="Into the Glass Caverns",
                href="chapter-04-into-the-glass-caverns.html",
            ),
            TocEntry(
                kind="chapter",
                title="Blood and Starlight",
                href="chapter-05-blood-and-starlight.html",
            ),
            TocEntry(kind="back", title="Author's Note", href="back-authors-note.html"),
        ],
        ordered=True,
    )
    assert 'class="rq-toc-root"' in toc
    assert 'class="rq-toc-section-name"' in toc
    assert "Part I: The Ember Tithe" in toc
    assert '<ol start="4">' in toc
    assert "Author" in toc
    # Back matter is a top-level li, not under a Back Matter heading/list
    assert "Back Matter" not in toc
    assert toc.strip().startswith("<ul")
    assert toc.count("<ol") == 2


def test_toc_explicit_chapter_labels_use_ul():
    toc = build_toc_html(
        [
            TocEntry(kind="section", title="Part I: The Ember Tithe"),
            TocEntry(
                kind="chapter",
                title="Chapter 1: Smoke on the Ridge",
                href="chapter-01-smoke-on-the-ridge.html",
            ),
            TocEntry(kind="back", title="Notes", href="back-notes.html"),
        ],
        ordered=False,
    )
    assert "<ol" not in toc
    assert 'class="rq-toc-plain"' in toc
    assert "Notes" in toc


def test_page_break_css_forces_new_page():
    from app.compile.ir import major_break_ornament_css

    css = major_break_ornament_css("ornaments/major_scene_break.svg")
    assert 'hr[data-rq-break="page"]' in css
    assert "page-break-before: always" in css
    assert "break-before: page" in css


def test_join_scene_bodies_inserts_minor_break():
    assert join_scene_bodies([]) == ""
    assert join_scene_bodies(["<p>A</p>"]) == "<p>A</p>"
    joined = join_scene_bodies(["<p>A</p>", "<p>B</p>", "<p>C</p>"])
    assert joined.count('data-rq-break="minor"') == 2
    assert joined.startswith("<p>A</p>")
    assert joined.endswith("<p>C</p>")
    assert "<p>A</p>\n<hr data-rq-break=\"minor\" />\n<p>B</p>" in joined


def test_join_chapter_segments_major_between_scenes():
    from app.compile.ir import join_chapter_segments

    assert join_chapter_segments([]) == ""
    assert join_chapter_segments([("scene", "<p>A</p>")]) == "<p>A</p>"
    minor = join_chapter_segments(
        [("scene", "<p>A</p>"), ("scene", "<p>B</p>")]
    )
    assert 'data-rq-break="minor"' in minor
    major = join_chapter_segments(
        [
            ("scene", "<p>A</p>"),
            ("break", None),
            ("scene", "<p>B</p>"),
        ]
    )
    assert 'data-rq-break="major"' in major
    assert 'data-rq-break="minor"' not in major
    # Leading/trailing breaks without content are dropped
    assert (
        join_chapter_segments([("break", None), ("scene", "<p>A</p>"), ("break", None)])
        == "<p>A</p>"
    )


def test_rewrite_footnote_markers_ordinal():
    html = (
        '<p>See this<sup data-rq-fn-ref="n1" class="rq-footnote">'
        '<a href="#fn-n1" role="doc-noteref">[n1]</a></sup>.</p>'
        '<div class="rq-footnotes" data-rq-footnotes="true">'
        '<aside data-rq-fn-id="n1" id="fn-n1" role="doc-footnote" '
        'class="rq-footnote-aside"><p>Cold-iron drinks the heat.</p></aside>'
        "</div>"
    )
    out = rewrite_footnote_markers(html, "ordinal")
    assert ">[1]</a>" in out or ">[1]<" in out
    assert "[n1]" not in out
    assert 'class="rq-fn-marker"' in out
    assert "> [1]<" in out.replace("</a>", "") or "[1]" in out
    assert 'id="fnref-n1"' in out


def test_folder_meta_epigraph_subtitle_section_opener_and_default_header(
    cinder_crown_project, settings, monkeypatch
):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    svc = ProjectService(settings)
    cfg = svc.get(slug)
    root = Path(cfg["path"])

    assets = root / "assets" / "images"
    assets.mkdir(parents=True, exist_ok=True)
    header_path = assets / "default-header.png"
    header_path.write_bytes(
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
        b"\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00"
        b"\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18"
        b"\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    svc.update(slug, {"default_chapter_header_image": "assets/images/default-header.png"})

    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    assert isinstance(section, FolderNode)
    chapter = section.children[0]
    assert isinstance(chapter, FolderNode)

    update_folder_meta(
        Path(section.path),
        subtitle="The Ember Tithe begins",
        epigraph_quote="Ash remembers fire.",
        epigraph_attribution="— Valley proverb",
    )
    update_folder_meta(
        Path(chapter.path),
        subtitle="A Watcher's Vigil",
        epigraph_quote="Do not mistake the great wyrm for a hound.",
        epigraph_attribution="— Annals",
        header_image=None,
    )

    ir = build_compile_ir(slug, settings=settings)
    section_pages = [p for p in ir.pages if p.kind == "section"]
    assert len(section_pages) >= 2
    opener = next(p for p in section_pages if "Ember" in p.title)
    assert opener.subtitle == "The Ember Tithe begins"
    assert opener.epigraph_quote == "Ash remembers fire."
    assert opener.epigraph_attribution == "— Valley proverb"
    assert opener.body_html == ""
    sec_toc = next(e for e in ir.toc_entries if e.kind == "section" and "Ember" in e.title)
    assert sec_toc.href == opener.filename

    ch_page = next(p for p in ir.pages if p.kind == "chapter" and "Smoke" in p.title)
    assert ch_page.subtitle == "A Watcher's Vigil"
    assert ch_page.epigraph_quote and "great wyrm" in ch_page.epigraph_quote
    assert ch_page.epigraph_attribution == "— Annals"
    assert ch_page.header_image_zip == "images/default-header.png"

    job_id = uuid7_str()
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    zip_path = render_html_book_zip(slug, job_id=job_id, settings=settings)
    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
        assert opener.filename in names
        assert "images/default-header.png" in names
        opener_html = zf.read(opener.filename).decode("utf-8")
        assert "Ash remembers fire." in opener_html
        assert "Valley proverb" in opener_html
        assert "The Ember Tithe begins" in opener_html
        assert 'class="rq-section-title"' in opener_html
        assert "rq-chapter-epigraph-author" in opener_html
        chapter_html = zf.read(ch_page.filename).decode("utf-8")
        assert "Watcher" in chapter_html and "Vigil" in chapter_html
        assert 'class="rq-chapter-title"' in chapter_html
        assert "rq-chapter-subtitle" in chapter_html
        assert "great wyrm" in chapter_html
        assert "rq-chapter-epigraph" in chapter_html
        assert "rq-chapter-epigraph-author" in chapter_html
        assert "rq-chapter-header-image" in chapter_html
        assert "default-header.png" in chapter_html
        css = zf.read("css/book.css").decode("utf-8")
        assert ".rq-section-title" in css
        assert ".rq-chapter-title" in css
        assert ".rq-chapter-epigraph-author" in css
        assert ".rq-figure img" in css
        assert "width: 90%;" in css
        assert "max-width: 100%;" in css
        assert "max-width: 180px;" not in css
        assert "fonts/SourceSerif4/roman.woff2" in names
        assert "fonts/SourceSerif4/italic.woff2" in names
        assert "fonts/SourceSerif4/400-normal-0.woff2" not in names
        assert "font-weight: 200 900;" in css
        assert "SourceSerif4/roman.woff2" in css
        index = zf.read("index.html").decode("utf-8")
        assert f'href="{opener.filename}"' in index


def test_ir_front_inline_back_pages(cinder_crown_project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    svc = ProjectService(settings)
    cfg = svc.get(slug)
    root = Path(cfg["path"])

    fm = create_node(
        slug,
        kind="scene",
        parent_relpath="front_matter/default",
        title="Dedication",
        settings=settings,
    )
    fm_id = fm["node"]["id"]
    atomic_write_text(
        root / "front_matter" / "default" / f"{fm_id}.html",
        f'<!-- rq:scene id="{fm_id}" title="Dedication" meta="{fm_id}.json" -->\n'
        f"<p>For the valley that paid the Ember Tithe.</p>\n",
    )

    bm = create_node(
        slug,
        kind="scene",
        parent_relpath="back_matter/default",
        title="About the Author",
        settings=settings,
    )
    bm_id = bm["node"]["id"]
    atomic_write_text(
        root / "back_matter" / "default" / f"{bm_id}.html",
        f'<!-- rq:scene id="{bm_id}" title="About the Author" meta="{bm_id}.json" -->\n'
        f"<p>Demo Author writes short tales of Oakhaven.</p>\n",
    )

    ir = build_compile_ir(slug, settings=settings)
    assert "Ember Tithe" in ir.front_matter_html
    assert any(p.kind == "chapter" for p in ir.pages)
    assert any(p.kind == "back" and "About" in p.title for p in ir.pages)
    # Two manuscript sections → section TOC entries present
    assert any(e.kind == "section" for e in ir.toc_entries)
    assert any("Ember Tithe" in e.title for e in ir.toc_entries if e.kind == "section")
    assert any("Cinder Crown" in e.title for e in ir.toc_entries if e.kind == "section")


def test_compile_zip_contents(cinder_crown_project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    svc = ProjectService(settings)
    # Keep demo metadata; add Gemstone imprint for branding assert
    svc.update(
        slug,
        {
            "imprint_name": "Gemstone",
            "content_note": "Contains dragons",
        },
    )
    cfg = svc.get(slug)
    root = Path(cfg["path"])
    assert (root / "export" / "templates" / "book" / "index.html").is_file()

    tree = load_manuscript_tree(slug)
    chapter = tree.root.children[0].children[0]  # type: ignore[index]
    assert isinstance(chapter, FolderNode)
    assert chapter.title == "Smoke on the Ridge"

    job_id = uuid7_str()
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    zip_path = render_html_book_zip(slug, job_id=job_id, settings=settings)
    assert zip_path.is_file()
    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
        assert "index.html" in names
        assert "css/book.css" in names
        assert "chapter-01-smoke-on-the-ridge.html" in names
        assert "chapter-03-into-the-glass-caverns.html" in names
        assert "chapter-04-blood-and-starlight.html" in names
        index = zf.read("index.html").decode("utf-8")
        generator = compile_generator()
        assert f'<meta name="generator" content="{generator}" />' in index
        assert TITLE in index
        assert AUTHOR in index
        assert "Contains dragons" in index
        assert "© " in index and AUTHOR in index
        assert "Gemstone" in index
        assert 'class="rq-toc-root"' in index or "rq-toc" in index
        assert "Part I: The Ember Tithe" in index
        chapter_html = zf.read("chapter-01-smoke-on-the-ridge.html").decode("utf-8")
        assert f'<meta name="generator" content="{generator}" />' in chapter_html
        # Seeded demo: two footnotes + multi-ref to note 1 → ordinal labels
        assert chapter_html.count('data-rq-fn-ref="1"') >= 2
        assert 'data-rq-fn-ref="2"' in chapter_html
        assert chapter_html.count("role=\"doc-noteref\"") >= 3
        assert "[1]" in chapter_html
        assert "[2]" in chapter_html
        assert 'id="fnref-1"' in chapter_html
        assert 'id="fn-1"' in chapter_html
        assert 'id="fn-2"' in chapter_html
        assert "rq-fn-marker" in chapter_html
        assert "border levies" in chapter_html or "livestock and iron" in chapter_html
        assert "merchants’ guild" in chapter_html or "merchants' guild" in chapter_html
        assert "Rusty Anvil" in chapter_html or "Ember Tithe" in chapter_html
        assert "<table>" in chapter_html
        ford = zf.read("chapter-02-the-ashen-march.html").decode("utf-8")
        assert "data-rq-list-style" in ford or "rime-salts" in ford
        assert "blockquote" in ford or "great wyrm" in ford


def test_config_migration_drops_odt(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    cfg = ProjectService(settings).get(slug)
    root = Path(cfg["path"])
    pj = root / "rq.project_config.json"
    data = json.loads(pj.read_text(encoding="utf-8"))
    data["compile_targets"] = ["docx", "odt", "html"]
    # Remove new fields to force migrate
    data.pop("html_profile", None)
    data.pop("content_note", None)
    pj.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    migrated = ProjectService(settings).get(slug)
    assert "odt" not in migrated["compile_targets"]
    assert migrated["html_profile"] == "book"
    assert "content_note" in migrated
    assert (root / "export" / "templates" / "book" / "index.html").is_file()


def test_compile_job_api(cinder_crown_project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = cinder_crown_project["slug"]

    res = client.post(
        f"/api/projects/{slug}/compile",
        json={"targets": ["html"], "profile": "book"},
    )
    assert res.status_code == 202, res.text
    job_id = res.json()["job_id"]

    deadline = time.time() + 60
    job = None
    while time.time() < deadline:
        st = client.get(f"/api/projects/{slug}/compile/{job_id}")
        assert st.status_code == 200
        job = st.json()["job"]
        if job["status"] in ("done", "error"):
            break
        time.sleep(0.1)
    assert job is not None
    assert job["status"] == "done", job

    dl = client.get(f"/api/projects/{slug}/compile/{job_id}/download")
    assert dl.status_code == 200
    assert dl.headers["content-type"].startswith("application/zip")
    assert dl.content[:2] == b"PK"


def test_compile_xrefs_hrefs_and_missing_warning(project: dict, settings: Settings):
    from app.compile.xrefs import rewrite_xrefs
    from app.fs.paths import resolve_project
    from app.fs.scenes import SceneService

    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    chapter = section.children[0]  # type: ignore[union-attr]
    scene = chapter.children[0]  # type: ignore[union-attr]
    chapter_dir = (
        resolve_project(slug, settings)
        / "manuscript"
        / section.id  # type: ignore[union-attr]
        / chapter.id  # type: ignore[union-attr]
    )
    update_folder_meta(chapter_dir, title="Smoke on the Ridge")
    body = (
        f'<p>See <a data-rq-xref="chapter" data-rq-target="{chapter.id}" '  # type: ignore[union-attr]
        f'data-rq-format="both">old</a> '
        f'<a data-rq-xref="scene" data-rq-target="{scene.id}" '  # type: ignore[union-attr]
        f'data-rq-format="title">scene</a> '
        f'<a data-rq-xref="anchor" data-rq-target="wal" data-rq-format="label">wal</a> '
        f'<a data-rq-xref="scene" data-rq-target="missing-scene" '
        f'data-rq-format="title">gone</a> '
        f'<span data-rq-anchor="wal" id="rq-wal"></span></p>'
    )
    SceneService(settings).checkpoint(
        "local_admin",
        slug,
        scene.id,  # type: ignore[union-attr]
        body_html=body,
        title=scene.title,  # type: ignore[union-attr]
    )
    ir = build_compile_ir(slug, settings=settings)
    chapter_page = next(page for page in ir.pages if page.kind == "chapter")
    assert f'id="rq-scene-{scene.id}"' in chapter_page.body_html  # type: ignore[union-attr]
    rewritten = rewrite_xrefs(chapter_page.body_html, ir, mode="html", settings=settings)
    assert f'{chapter_page.filename}#rq-chapter-{chapter.id}' in rewritten  # type: ignore[union-attr]
    assert f'#rq-scene-{scene.id}' in rewritten  # type: ignore[union-attr]
    assert "#rq-wal" in rewritten
    assert "Chapter 1: Smoke on the Ridge" in rewritten
    assert "rq-xref-broken" in rewritten
    assert "gone" in rewritten
    assert any("missing-scene" in warning for warning in ir.warnings)
    epub_rewritten = rewrite_xrefs(
        chapter_page.body_html, ir, mode="epub", settings=settings
    )
    assert chapter_page.filename.replace(".html", ".xhtml") in epub_rewritten


def test_new_project_compile_defaults(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    cfg = ProjectService(settings).get(project["slug"])
    assert cfg["footnote_placement"] == "bottom-of-page"
    assert cfg["chapter_heading_format"] == "chapter-number-title"
    assert cfg["figure_caption_numbers"] is False


def test_chapter_heading_override_does_not_mutate_project(
    cinder_crown_project, settings, monkeypatch
):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    svc = ProjectService(settings)
    svc.update(slug, {"chapter_heading_format": "chapter-number-title"})

    ir = build_compile_ir(
        slug,
        settings=settings,
        config_override={"chapter_heading_format": "bare-number"},
    )
    chapter = next(page for page in ir.pages if page.kind == "chapter")
    assert chapter.heading_html == "1"
    toc = next(entry for entry in ir.toc_entries if entry.kind == "chapter")
    assert toc.title == "1"
    assert svc.get(slug)["chapter_heading_format"] == "chapter-number-title"

    titled = build_compile_ir(
        slug,
        settings=settings,
        config_override={"chapter_heading_format": "title"},
    )
    titled_chapter = next(page for page in titled.pages if page.kind == "chapter")
    assert titled_chapter.heading_html == "Smoke on the Ridge"
    assert svc.get(slug)["chapter_heading_format"] == "chapter-number-title"


def test_html_copyright_furniture(cinder_crown_project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    svc = ProjectService(settings)
    svc.update(
        slug,
        {
            "isbn": "978-0-306-40615-7",
            "edition": "First edition",
            "printer_line": "Printed in the United States of America",
        },
    )
    root = Path(svc.get(slug)["path"])
    job_id = uuid7_str()
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    zip_path = render_html_book_zip(slug, job_id=job_id, settings=settings)
    with zipfile.ZipFile(zip_path) as zf:
        index = zf.read("index.html").decode("utf-8")
    assert "ISBN 978-0-306-40615-7" in index
    assert "First edition" in index
    assert "Printed in the United States of America" in index
    assert 'class="rq-isbn"' in index

    svc.update(
        slug,
        {
            "isbns": [
                {"description": "Paperback", "isbn": "978-0-306-40615-7"},
                {"description": "Hardcover", "isbn": "978-0-14-044913-6"},
            ]
        },
    )
    job_id = uuid7_str()
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    zip_path = render_html_book_zip(slug, job_id=job_id, settings=settings)
    with zipfile.ZipFile(zip_path) as zf:
        index = zf.read("index.html").decode("utf-8")
    assert (
        "ISBN 978-0-306-40615-7 (Paperback)<br />"
        "ISBN 978-0-14-044913-6 (Hardcover)"
    ) in index


def test_html_title_page_subtitle_and_mono(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    from app.fs.scenes import SceneService

    slug = project["slug"]
    svc = ProjectService(settings)
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    chapter = section.children[0]  # type: ignore[union-attr]
    scene = chapter.children[0]  # type: ignore[union-attr]
    SceneService(settings).checkpoint(
        "local_admin",
        slug,
        scene.id,  # type: ignore[union-attr]
        body_html=(
            '<p>Say <span data-rq-char-style="code">WAIT</span>.</p>'
            '<p data-rq-style="typewriter">AT THE GATE</p>'
        ),
        title=scene.title,  # type: ignore[union-attr]
    )
    root = Path(svc.get(slug)["path"])

    job_empty = uuid7_str()
    (root / "_exports" / job_empty).mkdir(parents=True, exist_ok=True)
    zip_empty = render_html_book_zip(slug, job_id=job_empty, settings=settings)
    with zipfile.ZipFile(zip_empty) as zf:
        index = zf.read("index.html").decode("utf-8")
        css = zf.read("css/book.css").decode("utf-8")
        chapter_name = next(n for n in zf.namelist() if n.startswith("chapter-"))
        chapter_html = zf.read(chapter_name).decode("utf-8")
    assert 'class="rq-book-title"' in index
    assert "rq-book-subtitle" not in index
    assert "h1.rq-book-title" in css
    assert "monospace" in css
    assert "<code" in chapter_html and "WAIT" in chapter_html
    assert "<pre" in chapter_html and "AT THE GATE" in chapter_html

    svc.update(slug, {"book_subtitle": "A Tide of Ash"})
    job_sub = uuid7_str()
    (root / "_exports" / job_sub).mkdir(parents=True, exist_ok=True)
    zip_sub = render_html_book_zip(slug, job_id=job_sub, settings=settings)
    with zipfile.ZipFile(zip_sub) as zf:
        index_sub = zf.read("index.html").decode("utf-8")
    assert "A Tide of Ash" in index_sub
    assert 'class="rq-book-subtitle"' in index_sub


def test_html_compile_ignores_large_print_override(
    cinder_crown_project, settings, monkeypatch
):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    svc = ProjectService(settings)
    before = svc.get(slug)["custom_styles"]
    job_id = uuid7_str()
    zip_path = render_html_book_zip(
        slug,
        job_id=job_id,
        settings=settings,
        config_override={"print": {"large_print": True}},
    )
    with zipfile.ZipFile(zip_path) as zf:
        css = zf.read("css/book.css").decode("utf-8")
    assert "Atkinson Hyperlegible Next" not in css
    assert "Source Serif 4" in css
    after = svc.get(slug)
    assert after["custom_styles"] == before
    assert "large_print" not in after["print"]


def _write_default_role_body(root: Path, role: str, body: str) -> None:
    folder = root / "front_matter" / "variations" / "default"
    meta = json.loads((folder / "_folder.json").read_text(encoding="utf-8"))
    for sid in meta.get("order") or []:
        sm = json.loads((folder / f"{sid}.json").read_text(encoding="utf-8"))
        if sm.get("epub_role") == role:
            html_path = folder / f"{sid}.html"
            raw = html_path.read_text(encoding="utf-8")
            header, _, _rest = raw.partition("-->")
            html_path.write_text(f"{header}-->\n{body}", encoding="utf-8")
            return
    raise AssertionError(f"{role} role scene missing")


def test_plain_front_matter_paragraphs_and_breaks() -> None:
    html = plain_text_to_role_paragraphs(
        "First line\nstill first\n\nSecond paragraph",
        css_class="rq-content-note",
        role="content_note",
    )
    assert html.count("<p ") == 2
    assert "First line<br />still first" in html
    assert "Second paragraph" in html
    wrapped = (
        '<p class="rq-content-note" data-rq-epub-role="content_note">'
        f"{html}</p>"
    )
    unwrapped = adapt_role_paragraph_html(wrapped, "content_note")
    assert unwrapped.count("<p ") == 2
    nested = adapt_role_paragraph_html(
        f'<p class="custom">Note: {html}</p>',
        "content_note",
    )
    assert nested.startswith('<p class="custom">Note: ')
    assert "<br /><br />" in nested
    assert nested.count("<p ") == 1


def test_html_content_note_keeps_paragraphs(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    svc = ProjectService(settings)
    root = Path(svc.get(slug)["path"])
    svc.update(
        slug,
        {"content_note": "Watch for dragons.\nKeep a torch handy.\n\nNo refunds."},
    )
    job_id = uuid7_str()
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    zip_path = render_html_book_zip(slug, job_id=job_id, settings=settings)
    with zipfile.ZipFile(zip_path) as zf:
        index = zf.read("index.html").decode("utf-8")
    assert "Watch for dragons.<br />Keep a torch handy." in index
    assert "No refunds." in index
    assert index.count('class="rq-content-note"') >= 2


def test_html_old_stock_content_note_unwraps(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    svc = ProjectService(settings)
    root = Path(svc.get(slug)["path"])
    svc.update(slug, {"content_note": "First warning.\n\nSecond warning."})
    _write_default_role_body(
        root,
        "content_note",
        '<p class="rq-content-note" data-rq-epub-role="content_note"> <$content_note> </p>\n',
    )
    job_id = uuid7_str()
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    zip_path = render_html_book_zip(slug, job_id=job_id, settings=settings)
    with zipfile.ZipFile(zip_path) as zf:
        index = zf.read("index.html").decode("utf-8")
    assert "First warning." in index
    assert "Second warning." in index
    assert "<p class=\"rq-content-note\"" in index
    assert index.count("rq-content-note") >= 2
