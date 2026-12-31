"""Paragraph separation defaults, opening markers, and their output."""

from __future__ import annotations

import json
from copy import deepcopy

import pytest
import typst

from app.compile.css_export import build_book_style_rules
from app.compile.openings import mark_openings
from app.compile.print_settings import apply_large_print_styles, page_geometry
from app.compile.profiles.pdf import _role_plain_page, _typst_preamble
from app.compile.typst_html import html_to_typst
from app.fs.styles import (
    default_custom_styles,
    migrate_custom_styles,
    paragraph_attrs,
    with_paragraph_gap,
)

MINOR = '<hr data-rq-break="minor" />'
MAJOR = '<hr data-rq-break="major" />'


def _styles(*, indent: float = 1.5, after: float = 0) -> dict:
    styles = default_custom_styles()
    styles["paragraph"]["normal"]["attrs"].update(
        first_line_indent_em=indent, space_before_em=0, space_after_em=after
    )
    return styles


def test_new_projects_default_to_indented_without_gap() -> None:
    attrs = default_custom_styles()["paragraph"]["normal"]["attrs"]
    assert attrs["first_line_indent_em"] == 1.5
    assert attrs["space_before_em"] == 0
    assert attrs["space_after_em"] == 0


def test_migration_keeps_existing_paragraph_spacing() -> None:
    existing = _styles(after=0.85)
    before = deepcopy(existing["paragraph"]["normal"]["attrs"])
    assert migrate_custom_styles(existing)["paragraph"]["normal"]["attrs"] == before


def test_custom_style_inherits_only_indent_and_gap() -> None:
    styles = _styles(after=0.4)
    styles["paragraph"]["letter"] = {
        "name": "Letter",
        "based_on": "normal",
        "attrs": {"italic": True, "space_after_em": 1},
        "export": {"css_class": "rq-letter"},
    }
    assert paragraph_attrs(styles, "letter") == {
        "italic": True,
        "first_line_indent_em": 1.5,
        "space_before_em": 0,
        "space_after_em": 1,
    }


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        ("<p>One</p><p>Two</p>", ["chapter"]),
        (f"<p>One</p>{MINOR}<p>Two</p>{MAJOR}<p>Three</p>", ["chapter", "minor", "major"]),
        ('<p>One</p><hr data-rq-break="spacer" /><p>Two</p>', ["chapter"]),
        ('<p>One</p><hr data-rq-break="page" /><p>Two</p>', ["chapter"]),
        ('<span id="rq-scene-1" data-rq-scene="1"></span>\n<p>One</p>', ["chapter"]),
        ("<p></p><p> <br /></p><p>One</p>", ["chapter"]),
        ('<p data-rq-style="normal"><em>One</em></p>', ["chapter"]),
        ("<h2>Head</h2><p>One</p>", []),
        ('<p data-rq-style="letter">Dear</p><p>One</p>', []),
        (f"<h2>Head</h2><p>One</p>{MINOR}<p>Two</p>", ["minor"]),
        ('<p><img src="a.png" /></p><p>One</p>', []),
        ("<ul><li><p>One</p></li></ul><p>Two</p>", []),
    ],
)
def test_mark_openings(html: str, expected: list[str]) -> None:
    marked = mark_openings(html, first="chapter")
    kinds = [part.split('"', 1)[0] for part in marked.split('data-rq-opening="')[1:]]
    assert kinds == expected
    for kind in set(expected):
        marked = marked.replace(f' data-rq-opening="{kind}"', "")
    assert marked == html


def test_mark_openings_marks_the_right_paragraph() -> None:
    marked = mark_openings(f"<p>One</p>\n<p>Two</p>\n{MINOR}\n<p>Three</p>", first="matter")
    assert '<p data-rq-opening="matter">One' in marked
    assert "<p>Two" in marked
    assert '<p data-rq-opening="minor">Three' in marked


def test_css_flush_rule_follows_style_rules() -> None:
    css = build_book_style_rules(_styles())
    flush = css.index("p[data-rq-opening] { text-indent: 0; }")
    assert flush > css.index("p:not([data-rq-style])")
    assert flush > css.index('[data-rq-style="normal"]')


def test_css_keeps_title_page_lines_apart_only_without_a_gap() -> None:
    assert ".rq-dedication p" in build_book_style_rules(_styles())
    assert ".rq-dedication p" not in build_book_style_rules(_styles(after=0.85))


def test_pdf_marks_tight_paragraphs_and_flush_openings() -> None:
    html = '<p data-rq-opening="chapter">One</p><p>Two</p>'
    tight = html_to_typst(html, custom_styles=_styles())
    assert tight.count("spacing: ") == 2
    assert tight.index("first-line-indent: 0em") < tight.index("One")
    # ``all`` keeps the indent after a table, list or spacer.
    assert "(amount: 1.5em, all: true)" in tight[tight.index("One") :]
    assert "spacing: " not in html_to_typst(html, custom_styles=_styles(after=0.85))


@pytest.mark.parametrize(
    "html",
    [
        "<table><tr><td><p>One</p></td></tr></table>",
        "<ul><li><p>One</p></li></ul>",
        "<blockquote><p>One</p></blockquote>",
    ],
)
def test_pdf_nested_paragraphs_start_flush(html: str) -> None:
    assert "all: true" not in html_to_typst(html, custom_styles=_styles())
    after = html_to_typst(f"{html}<p>Two</p>", custom_styles=_styles())
    assert after.count("all: true") == 1


def _baselines(styles: dict) -> list[float]:
    """y of a paragraph's second line, and of the next paragraph's first line."""
    preamble = _typst_preamble(
        geometry=page_geometry(None),
        interior="mono",
        emoji_mono="Noto Emoji",
        emoji_color="Noto Color Emoji",
        body_font="Libertinus Serif",
    )
    body = html_to_typst(
        "<p>AAA<br />BBB</p><p>CCC</p>", custom_styles=styles
    )
    for letter in "ABC":
        body = body.replace(letter * 3, f"{letter}#metadata(0)<m{letter}>")
    fields = ", ".join(f"locate(<m{x}>).position().y.pt()" for x in "ABC")
    source = f"{preamble}\n{body}\n#context [#metadata(({fields})) <out>]\n"
    return json.loads(typst.query(source.encode(), "<out>", field="value", one=True))


def test_pdf_no_gap_paragraphs_keep_line_rhythm() -> None:
    a, b, c = _baselines(_styles())
    assert c - b == pytest.approx(b - a, abs=0.05)
    a, b, c = _baselines(_styles(after=0.85))
    assert c - b > (b - a) + 2


def test_large_print_uses_a_gap_when_normal_has_none() -> None:
    attrs = apply_large_print_styles(_styles())["paragraph"]["normal"]["attrs"]
    assert attrs["first_line_indent_em"] == 0
    assert attrs["space_after_em"] == 0.85
    kept = apply_large_print_styles(_styles(after=0.5))["paragraph"]["normal"]["attrs"]
    assert kept["space_after_em"] == 0.5


def test_title_page_matter_keeps_a_gap() -> None:
    styles = _styles()
    assert with_paragraph_gap(styles)["paragraph"]["normal"]["attrs"]["space_after_em"] == 0.85
    assert styles["paragraph"]["normal"]["attrs"]["space_after_em"] == 0
    page = _role_plain_page(
        "<p>For A</p><p>For B</p>",
        custom_styles=styles,
        interior="mono",
        image_hrefs={},
        ornament_href="",
        smcp_families=None,
        default_font_family=None,
        recto=True,
    )
    assert "#v(0.85em)" in page
    assert "spacing: " not in page
