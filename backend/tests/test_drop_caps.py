"""Drop cap settings, markup, and compiled output."""

from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path

import pytest
import typst
from fastapi.testclient import TestClient

from app.compile.drop_caps import (
    DEFAULT_DROP_CAPS,
    SCOPE_KINDS,
    normalize_drop_caps,
    resolve_drop_caps,
    wrap_drop_caps,
)
from app.compile.ir import build_compile_ir
from app.compile.print_settings import page_geometry
from app.compile.profiles.book import render_html_book_zip
from app.compile.profiles.docx import render_docx
from app.compile.profiles.epub import render_epub
from app.compile.profiles.pdf import _typst_preamble, render_print_pdf
from app.compile.typst_html import html_to_typst
from app.config import Settings
from app.fs.atomic import atomic_write_text
from app.fs.project import ProjectService
from app.fs.styles import default_custom_styles
from app.fs.tree import create_node, load_manuscript_tree
from app.main import app

ALL = SCOPE_KINDS["all"]
CAP_FONT = "EB Garamond"


# --- Settings ---------------------------------------------------------------


def test_normalize_fills_defaults_and_repairs_bad_values() -> None:
    assert normalize_drop_caps(None) == DEFAULT_DROP_CAPS
    assert normalize_drop_caps({"scope": "every", "lines": 9, "font_family": 4}) == (
        DEFAULT_DROP_CAPS
    )
    assert normalize_drop_caps({"scope": "major", "lines": 2, "font_family": " Lora "}) == {
        "scope": "major",
        "lines": 2,
        "font_family": "Lora",
    }
    assert normalize_drop_caps({"font_family": 'A"; } b {'})["font_family"] == "A  b"


@pytest.mark.parametrize(
    "raw",
    [None, {"scope": "every"}, {"scope": []}, {"lines": 4}, {"lines": True}, {"font_family": 1}],
)
def test_normalize_strict_rejects_bad_values(raw) -> None:
    with pytest.raises(ValueError):
        normalize_drop_caps(raw, strict=True)


def test_config_api_saves_and_validates(project, settings) -> None:
    client = TestClient(app)
    url = f"/api/projects/{project['slug']}/config"
    assert client.get(url).json()["project"]["drop_caps"] == DEFAULT_DROP_CAPS
    wanted = {"scope": "chapters", "lines": 2, "font_family": CAP_FONT}
    saved = client.patch(url, json={"drop_caps": wanted})
    assert saved.status_code == 200, saved.text
    assert client.get(url).json()["project"]["drop_caps"] == wanted
    assert client.patch(url, json={"drop_caps": {"lines": 7}}).status_code == 400
    assert client.get(url).json()["project"]["drop_caps"] == wanted


# --- Markup -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("scope", "expected"),
    [("none", ""), ("chapters", "A"), ("major", "AC"), ("all", "ABC")],
)
def test_scope_picks_openings(scope: str, expected: str) -> None:
    html = (
        '<p data-rq-opening="chapter">Ash</p><p>Plain</p>'
        '<p data-rq-opening="minor">Bell</p>'
        '<p data-rq-opening="major">Coal</p>'
        '<p data-rq-opening="matter">Dust</p>'
    )
    wrapped = wrap_drop_caps(html, SCOPE_KINDS[scope])
    assert "".join(re.findall(r'rq-drop-cap">(\w)</span>', wrapped)) == expected


CAP = '<span class="rq-drop-cap">'


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("Rain", f"{CAP}R</span>ain"),
        ("“Run", f"{CAP}“R</span>un"),
        ("&quot;Run", f"{CAP}&quot;R</span>un"),
        ("<em>Rain</em> fell", f"<em>{CAP}R</span>ain</em> fell"),
        ("“<em>Run</em>", f"{CAP}“</span><em>{CAP}R</span>un</em>"),
        ("&Eacute;t&eacute;", f"{CAP}&Eacute;</span>t&eacute;"),
        ("E\u0301te", f"{CAP}E\u0301</span>te"),
        ("1912 was dry", None),
        ("— Run", None),
        ("雨が降る", None),
        ("<code>run</code>", None),
        ('<img src="a.png" />Rain', None),
    ],
)
def test_wrap_opening_letter(body: str, expected: str | None) -> None:
    html = f'<p data-rq-opening="chapter">{body}</p>'
    wrapped = f'<p data-rq-opening="chapter">{expected or body}</p>'
    assert wrap_drop_caps(html, ALL) == wrapped


def test_centred_openings_get_no_cap() -> None:
    html = '<p data-rq-opening="chapter" style="text-align: center">Rain</p>'
    assert wrap_drop_caps(html, ALL) == html
    styles = default_custom_styles()
    styles["paragraph"]["normal"]["attrs"]["align"] = "center"
    config = {"drop_caps": {"scope": "all"}, "custom_styles": styles}
    assert not resolve_drop_caps(config, None).kinds


def test_css_floats_the_cap_and_clears_other_blocks() -> None:
    config = {"custom_styles": default_custom_styles()}
    assert resolve_drop_caps(config, None).css() == ""
    config["drop_caps"] = {"scope": "chapters", "lines": 2, "font_family": CAP_FONT}
    css = resolve_drop_caps(config, None).css()
    assert ".rq-drop-cap {" in css and "float: left" in css
    assert f'font-family: "{CAP_FONT}"' in css
    clear_rule = next(line for line in css.splitlines() if "clear: both" in line)
    for selector in ("hr", "h2", "ul", "blockquote", ".rq-figure", "p[data-rq-opening]"):
        assert f".rq-chapter-body {selector}" in clear_rule

    def size(lines: int) -> float:
        config["drop_caps"] = {"scope": "chapters", "lines": lines}
        found = re.search(r"font-size: ([\d.]+)em", resolve_drop_caps(config, None).css())
        assert found
        return float(found.group(1))

    assert size(3) > size(2) > 1


def test_missing_font_and_letter_fall_back_with_a_warning() -> None:
    config = {
        "custom_styles": default_custom_styles(),
        "drop_caps": {"scope": "all", "font_family": "No Such Font"},
    }
    caps = resolve_drop_caps(config, None)
    assert caps.font is None
    assert "No Such Font" in caps.warnings([])[0]

    config["drop_caps"]["font_family"] = CAP_FONT
    caps = resolve_drop_caps(config, None)
    latin = '<p data-rq-opening="chapter">Rain</p>'
    georgian = '<p data-rq-opening="chapter">წვიმა</p>'
    assert caps.warnings([latin]) == []
    assert "has no წ" in caps.warnings([latin, georgian])[0]
    assert "rq-drop-cap-body" in caps.wrap(georgian)
    assert "rq-drop-cap-body" not in caps.wrap(latin)


# --- Print layout -----------------------------------------------------------


def _layout(html: str, *, gap: float = 0, lines: int = 3) -> dict[str, tuple[float, float]]:
    """Page position in points of each ``@x`` mark in ``html``."""
    styles = default_custom_styles()
    styles["paragraph"]["normal"]["attrs"].update(
        first_line_indent_em=0 if gap else 1.5, space_before_em=0, space_after_em=gap
    )
    body = html_to_typst(
        wrap_drop_caps(html, ALL), custom_styles=styles, drop_cap_lines=lines
    )
    marks = sorted(set(re.findall(r"@([a-z])", html)))
    for mark in marks:
        # Text beside a cap is emitted as strings, and the rest as markup.
        body, count = re.subn(
            rf'(#")?\\?@{mark}', rf"#metadata(0)<m{mark}>\1", body
        )
        assert count == 1
    preamble = _typst_preamble(
        geometry=page_geometry(None),
        interior="mono",
        emoji_mono="Noto Emoji",
        emoji_color="Noto Color Emoji",
        body_font="Libertinus Serif",
    )
    points = ", ".join(
        f"{mark}: {{ let p = locate(<m{mark}>).position(); (p.x.pt(), p.y.pt()) }}"
        for mark in marks
    )
    source = f"{preamble}\n{body}\n#context [#metadata(({points},)) <out>]\n"
    found = json.loads(typst.query(source.encode(), "<out>", field="value", one=True))
    return {mark: tuple(found[mark]) for mark in marks}


LONG = "words that run on and on across the page " * 12


def test_pdf_text_wraps_beside_the_cap_then_returns_to_the_margin() -> None:
    at = _layout(f'<p data-rq-opening="chapter">R@aain {LONG}</p><p>@bNext</p>')
    margin = _layout('<p data-rq-opening="chapter">1@aain</p><p>@bNext</p>')
    assert at["a"][0] > margin["a"][0] + 10
    assert at["b"][0] == pytest.approx(margin["b"][0], abs=0.05)


def test_pdf_short_opening_shares_the_cap_with_the_next_paragraph() -> None:
    html = '<p data-rq-opening="chapter">R@aain.</p><p>@bNext.</p><p>@cLast.</p>'
    at = _layout(html)
    # Same line rhythm, with the usual indent measured from the cap.
    assert at["b"][1] - at["a"][1] == pytest.approx(at["c"][1] - at["b"][1], abs=0.05)
    assert at["b"][0] == pytest.approx(at["c"][0], abs=0.05)
    assert at["b"][0] > at["a"][0]


def test_pdf_short_opening_keeps_the_gap_beside_the_cap() -> None:
    html = '<p data-rq-opening="chapter">R@aain.</p><p>@bNext.</p>'
    tight, spaced = _layout(html), _layout(html, gap=0.85)
    assert spaced["b"][1] - spaced["a"][1] > tight["b"][1] - tight["a"][1] + 5


@pytest.mark.parametrize("lines", [2, 3])
def test_pdf_other_blocks_start_below_the_cap(lines: int) -> None:
    html = '<p data-rq-opening="chapter">R@aain.</p><ul><li><p>@bItem</p></li></ul>'
    at = _layout(html, lines=lines)
    pitch = _layout('<p data-rq-opening="chapter">1@a<br />@bx</p>')
    line = pitch["b"][1] - pitch["a"][1]
    assert at["b"][1] - at["a"][1] > (lines - 0.5) * line


# --- Compiled books ---------------------------------------------------------


@pytest.fixture
def book(project, settings: Settings, monkeypatch) -> tuple[str, Path]:
    """A one-chapter book with drop caps on, plus a back matter page."""
    for name in list(sys.modules):
        module = sys.modules.get(name)
        if name.startswith("app.") and hasattr(module, "get_settings"):
            monkeypatch.setattr(module, "get_settings", lambda: settings)
    slug = project["slug"]
    service = ProjectService(settings)
    root = Path(service.get(slug)["path"])
    chapter = load_manuscript_tree(slug).root.children[0].children[0]
    scene = chapter.children[0]
    scene_path = next((root / "manuscript").rglob(f"{scene.id}.html"))
    atomic_write_text(
        scene_path,
        f'<!-- rq:scene id="{scene.id}" title="One" meta="{scene.id}.json" -->\n'
        "<p>Rain fell on the ridge.</p><p>Nobody spoke.</p>\n",
    )
    page = create_node(
        slug,
        kind="scene",
        parent_relpath="back_matter/default",
        title="About",
        settings=settings,
    )["node"]["id"]
    atomic_write_text(
        root / "back_matter" / "default" / f"{page}.html",
        f'<!-- rq:scene id="{page}" title="About" meta="{page}.json" -->\n'
        "<p>Written in winter.</p>\n",
    )
    service.update(
        slug, {"drop_caps": {"scope": "all", "lines": 3, "font_family": CAP_FONT}}
    )
    return slug, root


@pytest.mark.parametrize("render", [render_html_book_zip, render_epub])
def test_html_and_epub_output(book, settings, render) -> None:
    slug, root = book
    (root / "_exports" / "caps").mkdir(parents=True)
    path = render(slug, job_id="caps", settings=settings)
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        css = "".join(
            zf.read(name).decode("utf-8") for name in names if name.endswith(".css")
        )
        pages = [
            zf.read(name).decode("utf-8")
            for name in names
            if name.endswith((".html", ".xhtml"))
        ]
    assert sum(page.count("rq-drop-cap") for page in pages) == 1
    assert any('<span class="rq-drop-cap">R</span>ain fell' in page for page in pages)
    assert ".rq-drop-cap {" in css
    # Used nowhere else in the book, so only the drop cap can have bundled it.
    assert any("EBGaramond" in name and name.endswith(".woff2") for name in names)


def test_pdf_output(book, settings) -> None:
    slug, root = book
    settings.keep_print_workdir = True
    render_print_pdf(slug, job_id="caps", settings=settings)
    source = (root / "_exports/caps/print/book.typ").read_text(encoding="utf-8")
    assert source.count("#rq-drop-cap(") == 1
    assert f'#text(font: ("{CAP_FONT}"' in source

    render_print_pdf(
        slug,
        job_id="large",
        settings=settings,
        config_override={"print": {"large_print": True}},
    )
    source = (root / "_exports/large/print/book.typ").read_text(encoding="utf-8")
    assert "#rq-drop-cap(" not in source


@pytest.mark.parametrize("mode", ["manuscript", "book_import"])
def test_docx_has_no_drop_caps(book, settings, mode: str) -> None:
    slug, root = book
    (root / "_exports" / "caps").mkdir(parents=True)
    path = render_docx(
        slug, job_id="caps", settings=settings, config_override={"docx_mode": mode}
    )
    with zipfile.ZipFile(path) as zf:
        document = zf.read("word/document.xml").decode("utf-8")
    assert "framePr" not in document
    assert "Rain fell on the ridge." in document


def test_compile_reports_an_unavailable_cap_font(book, settings) -> None:
    slug, _ = book
    assert not any("Drop cap" in w for w in build_compile_ir(slug, settings=settings).warnings)
    ProjectService(settings).update(
        slug, {"drop_caps": {"scope": "chapters", "font_family": "No Such Font"}}
    )
    warnings = build_compile_ir(slug, settings=settings).warnings
    assert any("No Such Font" in warning for warning in warnings)
