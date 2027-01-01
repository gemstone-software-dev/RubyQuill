"""Print PDF compile: Typst workdir, PDF 1.4, trim, links."""

from __future__ import annotations

import re
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.compile.generator import compile_generator
from app.compile.profiles.pdf import compile_pdf, pdf_page_count, render_print_pdf
from app.compile.print_settings import page_geometry
from app.config import Settings
from app.fs.paths import resolve_project
from app.fs.project import ProjectService
from app.fs.scenes import SceneService
from app.fs.tree import SceneNode, load_manuscript_tree
from app.main import app

_MEDIABOX_RE = re.compile(
    rb"/MediaBox\s*\[\s*([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s*\]"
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


def _first_scene(slug: str) -> SceneNode:
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    chapter = section.children[0]  # type: ignore[union-attr]
    scene = chapter.children[0]  # type: ignore[union-attr]
    assert isinstance(scene, SceneNode)
    return scene


def test_print_pdf_compile_demo(cinder_crown_project, settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    scene = _first_scene(slug)
    scenes = SceneService(settings)
    current = scenes.load("local_admin", slug, scene.id)
    extra = (
        '<p data-rq-style="normal">See the '
        '<a href="https://example.com/guide">style guide</a> and '
        '<a href="https://example.com/safe">'
        '<span class="custom_color_0563c1"><u>Password Safe</u></span>'
        "</a>.</p>"
        '<p data-rq-style="normal">Note'
        '<sup data-rq-fn-ref="pdf1"><a href="#fn-pdf1" role="doc-noteref">[pdf1]</a></sup>'
        ".</p>"
        '<div class="rq-footnotes" data-rq-footnotes="true">'
        '<aside id="fn-pdf1" data-rq-fn-id="pdf1" role="doc-footnote">'
        "<p>A print footnote.</p></aside></div>"
    )
    scenes.checkpoint(
        "local_admin",
        slug,
        scene.id,
        body_html=current.body_html + extra,
        title=scene.title,
    )

    job_id = "pdf-test-job"
    pdf_path = render_print_pdf(slug, job_id=job_id, settings=settings)
    data = pdf_path.read_bytes()
    assert data.startswith(b"%PDF-1.4")
    assert pdf_page_count(pdf_path) >= 1
    generator = compile_generator()
    generator_utf16 = generator.encode("utf-16-be")
    assert generator.encode("utf-8") in data or generator_utf16 in data

    work = resolve_project(slug, settings) / "_exports" / job_id / "print"
    assert (work / "book.typ").is_file()
    fonts = list((work / "fonts").rglob("*.ttf"))
    assert fonts
    assert not list((work / "fonts").rglob("*.woff2"))
    images = list((work / "images").glob("*"))
    assert images
    assert all(path.suffix.lower() in {".png", ".jpg", ".jpeg"} for path in images)
    assert any(path.suffix.lower() == ".png" for path in images)

    source = (work / "book.typ").read_text(encoding="utf-8")
    assert "#set document(" in source
    assert f'description: "{generator}"' in source
    assert "style #box[guide#super[a]]" in source
    assert "https://example.com/guide" in source
    assert "#box[guide#super[a]]" in source
    assert "if not rq-at-page-top()" in source
    assert "line(length: 30%, stroke: 0.5pt)" in source
    assert '#metadata("rq-links-anchor")' in source
    links_at = source.index('rq-links-anchor')
    assert "#line(length: 30%, stroke: 0.5pt)\n#v(0.35em)\n#heading" not in source[links_at:]
    assert "Links" in source
    assert "#strong[URLs]" not in source
    assert r"\<https://example.com/guide\>" not in source
    assert "#show link: set text(fill: black)" in source
    assert "show underline: u => u.body" not in source
    assert "#show heading: set text(hyphenate: false)" in source
    assert (
        '#underline(stroke: (dash: ("dot", 0.18em)))[#link("https://example.com/safe")['
        in source
    )
    assert "#underline[Password" not in source
    assert 'rgb("#0563c1")' not in source
    assert "#fn-" not in source
    assert 'link("#fn-' not in source
    assert "#footnote[" in source
    assert "A print footnote." in source
    assert 'font: "Source Serif 4"' in source

    geom = page_geometry(ProjectService(settings).get(slug).get("print"))
    box = _MEDIABOX_RE.search(data)
    assert box is not None
    width_pt = float(box.group(3)) - float(box.group(1))
    height_pt = float(box.group(4)) - float(box.group(2))
    assert abs(width_pt - float(geom["width"]) * 72) < 1.5
    assert abs(height_pt - float(geom["height"]) * 72) < 1.5


def test_print_pdf_color_images_are_jpeg(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    ProjectService(settings).update(slug, {"print": {"interior": "color"}})
    pdf_path = render_print_pdf(slug, job_id="pdf-color-job", settings=settings)
    assert pdf_path.read_bytes().startswith(b"%PDF-1.4")
    work = resolve_project(slug, settings) / "_exports" / "pdf-color-job" / "print"
    images = [path for path in (work / "images").iterdir() if path.is_file()]
    assert images
    assert all(path.suffix.lower() in {".jpg", ".jpeg"} for path in images)
    fonts = list((work / "fonts").rglob("*.ttf"))
    assert fonts
    assert not list((work / "fonts").rglob("*.woff2"))
    source = (work / "book.typ").read_text(encoding="utf-8")
    assert "cmyk(0%, 0%, 0%, 100%)" in source


def test_print_pdf_bleed_page_box(cinder_crown_project, settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    ProjectService(settings).update(slug, {"print": {"bleed": True}})
    pdf_path = render_print_pdf(slug, job_id="pdf-bleed-job", settings=settings)
    data = pdf_path.read_bytes()
    geom = page_geometry({"trim_id": "trade", "bleed": True})
    box = _MEDIABOX_RE.search(data)
    assert box is not None
    width_pt = float(box.group(3)) - float(box.group(1))
    height_pt = float(box.group(4)) - float(box.group(2))
    assert abs(width_pt - 6.125 * 72) < 1.5
    assert abs(height_pt - 9.25 * 72) < 1.5
    assert abs(float(geom["width"]) - 6.125) < 0.001


def test_compile_pdf_job_api(cinder_crown_project, settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = cinder_crown_project["slug"]
    res = client.post(
        f"/api/projects/{slug}/compile",
        json={"targets": ["pdf"], "profile": "book"},
    )
    assert res.status_code == 202, res.text
    job_id = res.json()["job_id"]
    deadline = time.time() + 120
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
    assert dl.headers["content-type"].startswith("application/pdf")
    assert dl.content.startswith(b"%PDF-1.4")


def _seed_print_footnote(slug: str, settings: Settings) -> None:
    scene = _first_scene(slug)
    scenes = SceneService(settings)
    current = scenes.load("local_admin", slug, scene.id)
    extra = (
        '<p data-rq-style="normal">Note'
        '<sup data-rq-fn-ref="pdf1"><a href="#fn-pdf1" role="doc-noteref">[pdf1]</a></sup>'
        ".</p>"
        '<div class="rq-footnotes" data-rq-footnotes="true">'
        '<aside id="fn-pdf1" data-rq-fn-id="pdf1" role="doc-footnote">'
        "<p>A print footnote.</p></aside></div>"
    )
    scenes.checkpoint(
        "local_admin",
        slug,
        scene.id,
        body_html=current.body_html + extra,
        title=scene.title,
    )


def test_print_pdf_honors_footnote_placement(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    _seed_print_footnote(slug, settings)
    svc = ProjectService(settings)

    svc.update(slug, {"footnote_placement": "bottom-of-page"})
    bottom = render_print_pdf(slug, job_id="pdf-fn-bottom", settings=settings)
    assert bottom.read_bytes().startswith(b"%PDF-1.4")
    bottom_src = (
        resolve_project(slug, settings) / "_exports" / "pdf-fn-bottom" / "print" / "book.typ"
    ).read_text(encoding="utf-8")
    assert "#footnote[" in bottom_src
    assert "A print footnote." in bottom_src

    svc.update(slug, {"footnote_placement": "end-of-chapter"})
    end = render_print_pdf(slug, job_id="pdf-fn-end", settings=settings)
    assert end.read_bytes().startswith(b"%PDF-1.4")
    end_src = (
        resolve_project(slug, settings) / "_exports" / "pdf-fn-end" / "print" / "book.typ"
    ).read_text(encoding="utf-8")
    assert "#footnote[" not in end_src
    assert "A print footnote." in end_src
    assert "#line(length: 30%" in end_src
    assert "#block(breakable: false)" in end_src
    assert "#set par(first-line-indent: 0em)" in end_src
    line_at = end_src.find("#line(length: 30%")
    block_at = end_src.rfind("#block(breakable: false)[", 0, line_at)
    assert block_at != -1
    assert end_src.find("]", block_at) > line_at

    override = render_print_pdf(
        slug,
        job_id="pdf-fn-override",
        settings=settings,
        config_override={"footnote_placement": "bottom-of-page"},
    )
    assert override.read_bytes().startswith(b"%PDF-1.4")
    override_src = (
        resolve_project(slug, settings)
        / "_exports"
        / "pdf-fn-override"
        / "print"
        / "book.typ"
    ).read_text(encoding="utf-8")
    assert "#footnote[" in override_src
    assert svc.get(slug)["footnote_placement"] == "end-of-chapter"


def test_print_footnote_block_marker_and_break_insert() -> None:
    from app.compile.profiles.pdf import _insert_footnote_block_breaks
    from app.compile.typst_html import html_to_typst

    source = html_to_typst(
        '<p>Body text<sup data-rq-fn-ref="pdf1" class="rq-footnote">'
        '<a href="#fn-pdf1">[1]</a></sup>.</p>'
        '<div class="rq-footnotes" data-rq-footnotes="true">'
        '<aside id="fn-pdf1" data-rq-fn-id="pdf1" role="doc-footnote">'
        "<p>A print footnote.</p></aside></div>"
    )
    assert '#metadata("rq-fnblock")' in source
    assert "#footnote[" in source
    repaired = _insert_footnote_block_breaks(
        '#metadata("rq-fnblock")\n#par[Note#footnote[A print footnote.]]\n',
        [0],
    )
    assert repaired.startswith("#pagebreak(weak: true)\n")
    again = _insert_footnote_block_breaks(repaired, [0])
    assert again == repaired


def test_print_page_bottom_footnote_stays_with_reference(
    cinder_crown_project, settings, monkeypatch
) -> None:
    from app.compile.profiles.pdf import _footnote_place_rows

    _patch_settings(settings, monkeypatch)
    settings.keep_print_workdir = True
    slug = cinder_crown_project["slug"]
    _seed_print_footnote(slug, settings)
    ProjectService(settings).update(slug, {"footnote_placement": "bottom-of-page"})
    render_print_pdf(slug, job_id="pdf-fn-place", settings=settings)
    work = resolve_project(slug, settings) / "_exports" / "pdf-fn-place" / "print"
    source = (work / "book.typ").read_text(encoding="utf-8")
    assert "<rq-fn-place>" in source
    rows = _footnote_place_rows(work)
    assert rows
    assert all(row["entry_page"] >= row["ref_page"] for row in rows)


def test_print_url_modes_and_back_matter(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    scene = _first_scene(slug)
    scenes = SceneService(settings)
    current = scenes.load("local_admin", slug, scene.id)
    scenes.checkpoint(
        "local_admin",
        slug,
        scene.id,
        body_html=current.body_html
        + '<p data-rq-style="normal">See the '
        '<a href="https://example.com/guide">style guide</a>.</p>',
        title=scene.title,
    )

    markdown = render_print_pdf(
        slug,
        job_id="pdf-url-markdown",
        settings=settings,
        config_override={"print": {"url_mode": "markdown"}},
    )
    assert markdown.read_bytes().startswith(b"%PDF-1.4")
    markdown_src = _print_source(slug, settings, "pdf-url-markdown")
    assert "style guide" in markdown_src
    assert "Links" not in markdown_src
    assert "#strong[URLs]" not in markdown_src
    assert "https://example.com/guide" in markdown_src

    inline = render_print_pdf(
        slug,
        job_id="pdf-url-inline",
        settings=settings,
        config_override={"print": {"url_mode": "inline"}},
    )
    assert inline.read_bytes().startswith(b"%PDF-1.4")
    inline_src = _print_source(slug, settings, "pdf-url-inline")
    assert "https://example.com/guide" in inline_src
    assert "Links" not in inline_src
    assert "#strong[URLs]" not in inline_src

    back = render_print_pdf(
        slug,
        job_id="pdf-url-back",
        settings=settings,
        config_override={
            "print": {
                "url_mode": "notes",
                "url_marker_style": "roman",
                "url_placement": "back-matter",
            }
        },
    )
    assert back.read_bytes().startswith(b"%PDF-1.4")
    back_src = _print_source(slug, settings, "pdf-url-back")
    assert "#[] <rq-urls>" in back_src
    assert "#rq-open-recto()" in back_src
    assert "#align(center)[#line(length: 30%, stroke: 0.5pt)]" in back_src
    assert "#heading(level: 2" in back_src
    assert "https://example.com/guide" in back_src
    assert "#super[i]" in back_src
    assert "qr-" not in back_src
    assert "width: 20mm" not in back_src
    assert ProjectService(settings).get(slug)["print"]["url_mode"] == "notes"
    assert ProjectService(settings).get(slug)["print"].get("url_qr") is False


def test_print_back_matter_qr_codes(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    scene = _first_scene(slug)
    scenes = SceneService(settings)
    current = scenes.load("local_admin", slug, scene.id)
    scenes.checkpoint(
        "local_admin",
        slug,
        scene.id,
        body_html=current.body_html
        + '<p data-rq-style="normal">See the '
        '<a href="https://example.com/guide">style guide</a> and write '
        '<a href="mailto:editor@example.com">the editor</a>.</p>',
        title=scene.title,
    )
    ProjectService(settings).update(
        slug,
        {"print": {"url_placement": "end-of-chapter", "url_qr": False}},
    )

    qr = render_print_pdf(
        slug,
        job_id="pdf-url-qr",
        settings=settings,
        config_override={
            "print": {
                "url_mode": "notes",
                "url_placement": "back-matter",
                "url_qr": True,
            }
        },
    )
    assert qr.read_bytes().startswith(b"%PDF-1.4")
    qr_src = _print_source(slug, settings, "pdf-url-qr")
    assert "if rq-left-page() [" in qr_src
    assert "columns: (1.2em, 1fr, 20mm)," in qr_src
    assert "columns: (20mm, 1.2em, 1fr)," in qr_src
    assert '#image("images/qr-a.svg", width: 20mm)' in qr_src
    assert '#image("images/qr-b.svg", width: 20mm)' in qr_src
    assert qr_src.count('#image("images/qr-a.svg", width: 20mm)') == 2
    assert qr_src.count('#image("images/qr-b.svg", width: 20mm)') == 2
    assert "https://example.com/guide" in qr_src
    assert "editor@example.com" in qr_src
    work = resolve_project(slug, settings) / "_exports" / "pdf-url-qr" / "print"
    mail_svg = (work / "images" / "qr-b.svg").read_text(encoding="utf-8")
    expected = work / "images" / "expected-mailto.svg"
    from app.compile.print_qr import write_url_qr_svg

    write_url_qr_svg("mailto:editor@example.com", expected)
    assert mail_svg == expected.read_text(encoding="utf-8")
    stored = ProjectService(settings).get(slug)
    assert stored["print"]["url_placement"] == "end-of-chapter"
    assert stored["print"]["url_qr"] is False

    chapter = render_print_pdf(
        slug,
        job_id="pdf-url-qr-chapter",
        settings=settings,
        config_override={
            "print": {
                "url_mode": "notes",
                "url_placement": "end-of-chapter",
                "url_qr": True,
            }
        },
    )
    assert chapter.read_bytes().startswith(b"%PDF-1.4")
    chapter_src = _print_source(slug, settings, "pdf-url-qr-chapter")
    assert "qr-" not in chapter_src
    assert "width: 20mm" not in chapter_src
    chapter_work = (
        resolve_project(slug, settings) / "_exports" / "pdf-url-qr-chapter" / "print"
    )
    assert not list((chapter_work / "images").glob("qr-*.svg"))


def test_print_trim_override_does_not_mutate_project(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    svc = ProjectService(settings)
    before = dict(svc.get(slug).get("print") or {})
    pdf_path = render_print_pdf(
        slug,
        job_id="pdf-trim-override",
        settings=settings,
        config_override={"print": {"trim_id": "pocket"}},
    )
    data = pdf_path.read_bytes()
    geom = page_geometry({"trim_id": "pocket"})
    box = _MEDIABOX_RE.search(data)
    assert box is not None
    width_pt = float(box.group(3)) - float(box.group(1))
    height_pt = float(box.group(4)) - float(box.group(2))
    assert abs(width_pt - float(geom["width"]) * 72) < 1.5
    assert abs(height_pt - float(geom["height"]) * 72) < 1.5
    after = svc.get(slug).get("print") or {}
    assert after.get("trim_id") == before.get("trim_id")


def _print_source(slug: str, settings: Settings, job_id: str) -> str:
    return (
        resolve_project(slug, settings) / "_exports" / job_id / "print" / "book.typ"
    ).read_text(encoding="utf-8")


def test_print_layout_default_source_and_even_pages(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    pdf_path = render_print_pdf(slug, job_id="pdf-layout-default", settings=settings)
    source = _print_source(slug, settings, "pdf-layout-default")
    assert 'rq-front-folios = "none"' in source
    assert 'rq-folio-placement = "bottom-center"' in source
    assert "#let rq-running-headers = true" in source
    assert "#counter(page).update(1)" in source
    before_arabic, after_arabic = source.split("#counter(page).update(1)", 1)
    assert "<rq-section-" in before_arabic
    assert "<rq-chapter-" in after_arabic
    assert after_arabic.index("<rq-chapter-") < after_arabic.index("<rq-section-")
    assert 'hyphenate: true' in source
    assert "#show heading: set text(hyphenate: false)" in source
    assert 'lang: "en"' in source
    assert "#rq-open-recto()" in source
    assert "counter(page).at" in source
    assert "first-line-indent: 0em" in source
    assert "rq-end-page" in source
    assert "calc.odd(rq-end-page.get())" in source
    before_body = source.split('#rq-region.update("body")', 1)[0]
    assert "Contents" in before_body
    assert '#rq-region.update("front")' in before_body
    assert 'rq-region.get() == "body"' in source
    assert pdf_page_count(pdf_path) % 2 == 0
    assert 'numbering: "1"' not in source.split("#set page(", 1)[-1][:400]


def test_print_layout_roman_folios_and_upper_outer(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    pdf_path = render_print_pdf(
        slug,
        job_id="pdf-layout-roman",
        settings=settings,
        config_override={
            "print": {
                "front_matter_folios": "roman",
                "folio_placement": "upper-outer",
            }
        },
    )
    assert pdf_path.read_bytes().startswith(b"%PDF-1.4")
    source = _print_source(slug, settings, "pdf-layout-roman")
    assert 'rq-front-folios = "roman"' in source
    assert 'rq-folio-placement = "upper-outer"' in source
    assert 'numbering("i", n)' in source
    assert 'rq-region.get() == "body"' in source
    assert "#rq-plain-page()" not in source.split("#set page(", 1)[-1]
    contents_at = source.index("Contents")
    before_body = source.split('#rq-region.update("body")', 1)[0]
    assert '#rq-region.update("front")' in before_body
    assert "Contents" in before_body
    assert contents_at < source.index('#rq-region.update("body")')
    stored = ProjectService(settings).get(slug)["print"]
    assert stored["front_matter_folios"] == "none"
    assert stored["folio_placement"] == "bottom-center"

    render_print_pdf(
        slug,
        job_id="pdf-layout-bottom-outer",
        settings=settings,
        config_override={"print": {"folio_placement": "bottom-outer"}},
    )
    outer = _print_source(slug, settings, "pdf-layout-bottom-outer")
    assert 'rq-folio-placement = "bottom-outer"' in outer
    stored = ProjectService(settings).get(slug)["print"]
    assert stored["folio_placement"] == "bottom-center"


def test_print_layout_headers_recto_and_even_pad_can_disable(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    render_print_pdf(
        slug,
        job_id="pdf-layout-plain",
        settings=settings,
        config_override={
            "print": {
                "running_headers": False,
                "chapter_recto": False,
                "even_page_count": False,
            }
        },
    )
    source = _print_source(slug, settings, "pdf-layout-plain")
    assert "#let rq-running-headers = false" in source
    assert "#rq-open-recto()" not in source.split("#rq-region.update(\"body\")", 1)[-1]
    assert "#rq-open-page()" in source
    assert "rq-end-page" not in source


def test_print_copyright_furniture(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    render_print_pdf(
        slug,
        job_id="pdf-copyright-furniture",
        settings=settings,
        config_override={
            "isbn": "978-0-306-40615-7",
            "edition": "First edition",
            "printer_line": "Printed in the United States of America",
        },
    )
    source = _print_source(slug, settings, "pdf-copyright-furniture")
    assert "ISBN 978-0-306-40615-7" in source
    assert "First edition" in source
    assert "Printed in the United States of America" in source
    cfg = ProjectService(settings).get(slug)
    assert cfg.get("isbn") == "978-1-234-56700-2"
    assert cfg.get("isbns") == [
        {"description": "Paperback", "isbn": "978-1-234-56700-2"},
        {"description": "Ebook", "isbn": "978-1-234-56701-9"},
    ]

    render_print_pdf(
        slug,
        job_id="pdf-copyright-multi-isbn",
        settings=settings,
        config_override={
            "isbns": [
                {"description": "Paperback", "isbn": "978-0-306-40615-7"},
                {"description": "Hardcover", "isbn": "978-0-14-044913-6"},
            ]
        },
    )
    multi = _print_source(slug, settings, "pdf-copyright-multi-isbn")
    assert "ISBN 978-0-306-40615-7 (Paperback)" in multi
    assert "ISBN 978-0-14-044913-6 (Hardcover)" in multi
    cfg = ProjectService(settings).get(slug)
    assert cfg.get("isbn") == "978-1-234-56700-2"
    assert cfg.get("isbns")[1]["description"] == "Ebook"


def test_print_type_scale_default_trade_and_pocket(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    render_print_pdf(slug, job_id="pdf-scale-trade", settings=settings)
    trade = _print_source(slug, settings, "pdf-scale-trade")
    assert "size: 10.8pt" in trade
    assert "leading: 0.4em" in trade
    assert "size: 19.8pt" in trade
    stored = ProjectService(settings).get(slug)
    normal = stored["custom_styles"]["paragraph"]["normal"]["attrs"]
    assert normal["font_size_pt"] == 12
    assert normal["line_height"] == 1.75

    render_print_pdf(
        slug,
        job_id="pdf-scale-pocket",
        settings=settings,
        config_override={"print": {"trim_id": "pocket"}},
    )
    pocket = _print_source(slug, settings, "pdf-scale-pocket")
    assert "size: 9.6pt" in pocket
    assert "leading: 0.3em" in pocket
    assert "0.30000000000000004" not in pocket
    assert ProjectService(settings).get(slug)["print"]["trim_id"] == "trade"


def test_print_type_scale_can_disable_and_custom_width(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    render_print_pdf(
        slug,
        job_id="pdf-scale-off",
        settings=settings,
        config_override={"print": {"scale_type_for_trim": False}},
    )
    off = _print_source(slug, settings, "pdf-scale-off")
    assert "size: 12pt" in off
    assert "leading: 0.75em" in off
    assert "size: 22pt" in off
    assert ProjectService(settings).get(slug)["print"]["scale_type_for_trim"] is True

    before_styles = ProjectService(settings).get(slug)["custom_styles"]
    render_print_pdf(
        slug,
        job_id="pdf-large-print",
        settings=settings,
        config_override={"print": {"large_print": True, "trim_id": "compact"}},
    )
    large = _print_source(slug, settings, "pdf-large-print")
    assert 'font: "Atkinson Hyperlegible Next"' in large or "Atkinson Hyperlegible Next" in large
    assert "size: 18pt" in large
    assert "leading: 0.25em" in large
    assert "size: 14pt" in large
    assert 'set text(size: 18pt, weight: "bold")' in large
    assert "header-ascent: 50%" in large
    assert "footer-descent: 50%" in large
    assert "top: 0.75in" in large
    assert "bottom: 0.75in" in large
    assert "show footnote.entry: set text(size: 18pt)" in large
    assert 'lang: "en", hyphenate: false)' in large
    assert "first-line-indent: 0em" in large
    assert "first-line-indent: 1.5em" not in large
    stored = ProjectService(settings).get(slug)
    assert stored["custom_styles"] == before_styles
    assert "large_print" not in stored["print"]
    assert stored["print"]["trim_id"] == "trade"

    render_print_pdf(
        slug,
        job_id="pdf-scale-custom",
        settings=settings,
        config_override={
            "print": {
                "trim_id": "custom",
                "custom_width": 4.3,
                "custom_height": 7.0,
                "custom_unit": "in",
            }
        },
    )
    custom = _print_source(slug, settings, "pdf-scale-custom")
    assert "size: 9.6pt" in custom
    assert "leading: 0.3em" in custom


def test_compile_pdf_drops_print_workdir_by_default(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    result = compile_pdf(slug, "pdf-drop-print", settings=settings)
    artifact = Path(result["artifact_path"])
    assert artifact.is_file()
    assert artifact.read_bytes().startswith(b"%PDF-1.4")
    work = resolve_project(slug, settings) / "_exports" / "pdf-drop-print" / "print"
    assert not work.exists()


def test_compile_pdf_keeps_print_workdir_when_configured(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    settings.keep_print_workdir = True
    slug = cinder_crown_project["slug"]
    result = compile_pdf(slug, "pdf-keep-print", settings=settings)
    artifact = Path(result["artifact_path"])
    assert artifact.is_file()
    work = resolve_project(slug, settings) / "_exports" / "pdf-keep-print" / "print"
    assert (work / "book.typ").is_file()
    assert (work / "book.pdf").is_file()


def test_print_title_page_styles_and_mono(project, settings, monkeypatch) -> None:
    from app.compile.typst_html import html_to_typst
    from app.fs.styles import default_custom_styles

    _patch_settings(settings, monkeypatch)
    settings.keep_print_workdir = True
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    chapter = section.children[0]  # type: ignore[union-attr]
    scene = chapter.children[0]  # type: ignore[union-attr]
    SceneService(settings).checkpoint(
        "local_admin",
        slug,
        scene.id,  # type: ignore[union-attr]
        body_html=(
            '<p>Say <code data-rq-char-style="code">WAIT</code>.</p>'
            '<pre data-rq-style="typewriter"><code>AT THE GATE\n  NOW</code></pre>'
        ),
        title=scene.title,  # type: ignore[union-attr]
    )
    svc = ProjectService(settings)
    svc.update(slug, {"book_subtitle": "A Tide of Ash"})
    result = compile_pdf(slug, "pdf-title-mono", settings=settings)
    work = resolve_project(slug, settings) / "_exports" / "pdf-title-mono" / "print"
    source = (work / "book.typ").read_text(encoding="utf-8")
    assert "A Tide of Ash" in source
    assert 'font: "Courier Prime"' in source
    assert "#raw(block: true," in source
    assert "AT THE GATE" in source
    assert "hyphenate: false" in source
    assert Path(result["artifact_path"]).is_file()

    typ = html_to_typst(
        '<pre data-rq-style="typewriter"><code>A  B\n  C</code></pre>',
        custom_styles=default_custom_styles(),
    )
    assert '#raw(block: true, "A  B\\n  C")' in typ
    assert "hyphenate: false" in typ
    assert "#set text(" in typ
    assert "#raw(block: true," in typ.split("#set text(", 1)[-1]


def test_print_toc_entries_are_ragged(cinder_crown_project, settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    render_print_pdf(slug, job_id="pdf-toc-ragged", settings=settings)
    source = _print_source(slug, settings, "pdf-toc-ragged")
    contents_at = source.index("Contents")
    toc = source[contents_at:]
    assert "#block[" in toc
    assert "#set par(justify: false)" in toc.split("#block[", 1)[1][:80]
    assert "columns: (1fr, auto)" in toc
    assert "repeat([.], gap: 0.25em)" in toc
    before_body = source.split('#rq-region.update("body")', 1)[0]
    assert "Contents" in before_body
    assert "#rq-plain-page()" not in source
    assert 'rq-region.get() == "body"' in source


def test_print_toc_ordered_ordinals_align(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    render_print_pdf(
        slug,
        job_id="pdf-toc-ordinals",
        settings=settings,
        config_override={"chapter_heading_format": "title"},
    )
    source = _print_source(slug, settings, "pdf-toc-ordinals")
    contents_at = source.index("Contents")
    toc = source[contents_at:]
    chapter_count = toc.count("columns: (ord-w, 1fr, auto)")
    assert chapter_count == 4
    assert f"measure([{chapter_count}.]).width" in toc
    assert "align: (right, left + bottom, right + bottom)" in toc
    assert "repeat([.], gap: 0.25em)" in toc
    assert "[#link(" in toc and "[1.]" in toc
    assert "[4.]" in toc
    assert "1. Smoke on the Ridge" not in toc
    assert "Smoke on the Ridge" in toc


def test_print_toc_tracking_auto_color_uses_bands(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    render_print_pdf(
        slug,
        job_id="pdf-toc-bands",
        settings=settings,
        config_override={"print": {"interior": "color"}},
    )
    source = _print_source(slug, settings, "pdf-toc-bands")
    toc = source[source.index("Contents") :]
    assert "cmyk(0%, 0%, 51%, 0%)" in toc
    assert "repeat([.], gap:" not in toc
    assert toc.count("#block(width: 100%, fill: cmyk(0%, 0%, 51%, 0%)") >= 1


def test_print_toc_tracking_overrides_and_none(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    render_print_pdf(
        slug,
        job_id="pdf-toc-leaders-color",
        settings=settings,
        config_override={"print": {"interior": "color", "toc_tracking": "leaders"}},
    )
    leaders = _print_source(slug, settings, "pdf-toc-leaders-color")
    leaders_toc = leaders[leaders.index("Contents") :]
    assert "repeat([.], gap: 0.25em)" in leaders_toc
    assert "cmyk(0%, 0%, 51%, 0%)" not in leaders_toc

    render_print_pdf(
        slug,
        job_id="pdf-toc-bands-mono",
        settings=settings,
        config_override={"print": {"toc_tracking": "bands"}},
    )
    bands = _print_source(slug, settings, "pdf-toc-bands-mono")
    bands_toc = bands[bands.index("Contents") :]
    assert 'rgb("#e6e6e6")' in bands_toc
    assert "repeat([.], gap:" not in bands_toc

    render_print_pdf(
        slug,
        job_id="pdf-toc-none",
        settings=settings,
        config_override={"print": {"toc_tracking": "none"}},
    )
    none = _print_source(slug, settings, "pdf-toc-none")
    none_toc = none[none.index("Contents") :]
    assert "repeat([.], gap:" not in none_toc
    assert 'rgb("#e6e6e6")' not in none_toc
    assert "cmyk(0%, 0%, 51%, 0%)" not in none_toc
    stored = ProjectService(settings).get(slug)["print"]
    assert stored.get("toc_tracking", "auto") == "auto"


def test_print_toc_large_print_uses_wider_leader_gap(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    render_print_pdf(
        slug,
        job_id="pdf-toc-large-print",
        settings=settings,
        config_override={"print": {"large_print": True}},
    )
    source = _print_source(slug, settings, "pdf-toc-large-print")
    toc = source[source.index("Contents") :]
    assert "repeat([.], gap: 0.5em)" in toc
    assert "repeat([.], gap: 0.25em)" not in toc


def test_print_large_print_replaces_italics_with_roman_and_underline(
    cinder_crown_project, settings, monkeypatch
) -> None:
    from app.compile.print_settings import apply_large_print_styles
    from app.compile.typst_html import html_to_typst
    from app.fs.styles import default_custom_styles

    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    before_styles = ProjectService(settings).get(slug)["custom_styles"]

    render_print_pdf(slug, job_id="pdf-italic-regular", settings=settings)
    regular = _print_source(slug, settings, "pdf-italic-regular")
    assert 'style: "italic"' in regular
    assert "#emph[if]" in regular
    assert "#pad(left: 1.5em)[#emph[" in regular
    assert "Oakhaven" in regular
    assert "Where he sleeps, the stone itself turns to glass." in regular

    render_print_pdf(
        slug,
        job_id="pdf-italic-large-print",
        settings=settings,
        config_override={"print": {"large_print": True}},
    )
    large = _print_source(slug, settings, "pdf-italic-large-print")
    assert 'style: "italic"' not in large
    assert "#emph[" not in large
    assert "#underline[if]" in large
    assert "#pad(left: 1.5em)[#emph[" not in large
    assert "#pad(left: 1.5em)[" in large
    assert "Oakhaven" in large
    assert "Where he sleeps, the stone itself turns to glass." in large
    stored = ProjectService(settings).get(slug)
    assert stored["custom_styles"] == before_styles
    assert stored["custom_styles"]["paragraph"]["chapter_subtitle"]["attrs"]["italic"] is True
    assert stored["custom_styles"]["character"]["emphasis"]["attrs"]["italic"] is True

    overlay = apply_large_print_styles(default_custom_styles())
    quote = html_to_typst(
        '<blockquote data-rq-style="block_quote"><p>Quoted line.</p></blockquote>',
        custom_styles=overlay,
        large_print=True,
    )
    assert "#emph[" not in quote
    assert "#pad(left: 1.5em)[" in quote
    emph = html_to_typst(
        "<p>Hold <em>fast</em>.</p>",
        custom_styles=overlay,
        large_print=True,
    )
    assert "#underline[fast]" in emph
    assert "#emph[" not in emph
    regular_emph = html_to_typst(
        "<p>Hold <em>fast</em>.</p>",
        custom_styles=default_custom_styles(),
    )
    assert "#emph[fast]" in regular_emph


def test_print_large_print_honors_url_and_footnote_overrides(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    _seed_print_footnote(slug, settings)
    scene = _first_scene(slug)
    scenes = SceneService(settings)
    current = scenes.load("local_admin", slug, scene.id)
    scenes.checkpoint(
        "local_admin",
        slug,
        scene.id,
        body_html=current.body_html
        + '<p data-rq-style="normal">See the '
        '<a href="https://example.com/guide">style guide</a>.</p>',
        title=scene.title,
    )
    ProjectService(settings).update(
        slug,
        {
            "footnote_placement": "bottom-of-page",
            "print": {"url_placement": "end-of-chapter"},
        },
    )
    render_print_pdf(
        slug,
        job_id="pdf-large-print-placement",
        settings=settings,
        config_override={
            "print": {
                "large_print": True,
                "url_placement": "back-matter",
            },
            "footnote_placement": "end-of-chapter",
        },
    )
    source = _print_source(slug, settings, "pdf-large-print-placement")
    assert "#[] <rq-urls>" in source
    assert "https://example.com/guide" in source
    assert "qr-" not in source
    assert "width: 20mm" not in source
    assert "#footnote[" not in source
    assert "A print footnote." in source
    stored = ProjectService(settings).get(slug)
    assert stored["footnote_placement"] == "bottom-of-page"
    assert stored["print"]["url_placement"] == "end-of-chapter"
    assert stored["print"].get("url_qr") is False

    render_print_pdf(
        slug,
        job_id="pdf-large-print-qr",
        settings=settings,
        config_override={
            "print": {
                "large_print": True,
                "url_placement": "back-matter",
                "url_qr": True,
            },
            "footnote_placement": "end-of-chapter",
        },
    )
    qr_source = _print_source(slug, settings, "pdf-large-print-qr")
    assert '#image("images/qr-a.svg", width: 20mm)' in qr_source
    assert "if rq-left-page() [" in qr_source
    stored = ProjectService(settings).get(slug)
    assert stored["print"].get("url_qr") is False


def test_print_content_note_and_dedication_paragraphs(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    ProjectService(settings).update(
        slug,
        {
            "content_note": "Watch for dragons.\nKeep a torch handy.\n\nNo refunds.",
            "dedication": "For the night shift\nand the day shift.\n\nAnd the editor.",
        },
    )
    render_print_pdf(slug, job_id="pdf-front-paragraphs", settings=settings)
    source = _print_source(slug, settings, "pdf-front-paragraphs")
    assert "Watch for dragons." in source
    assert "Keep a torch handy." in source
    assert "No refunds." in source
    assert "#linebreak()" in source
    assert "For the night shift" in source
    assert "And the editor." in source
