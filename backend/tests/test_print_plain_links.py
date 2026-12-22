"""Print heading hyphenation and B&W link styling."""

from __future__ import annotations

from app.compile.print_settings import page_geometry
from app.compile.profiles.pdf import _centered_page, _typst_preamble
from app.compile.typst_html import html_to_typst

_LINK_HTML = (
    '<p>See <a href="https://example.com">'
    '<span class="custom_color_0563c1"><u>Password Safe</u></span>'
    "</a> and <u>keep this underline</u>.</p>"
)


def _preamble(*, interior: str, export_font_colors: bool) -> str:
    return _typst_preamble(
        geometry=page_geometry(None),
        interior=interior,
        emoji_mono="Noto Emoji",
        emoji_color="Noto Color Emoji",
        body_font="Source Serif 4",
        export_font_colors=export_font_colors,
    )


def test_print_recto_open_breaks_to_an_odd_page() -> None:
    source = _typst_preamble(
        geometry=page_geometry(None),
        interior="mono",
        emoji_mono="Noto Emoji",
        emoji_color="Noto Color Emoji",
        body_font="Source Serif 4",
    )
    assert 'pagebreak(weak: true, to: "odd")' in source
    assert "rq-blank-page()" in source
    assert _centered_page("A dedication.").startswith("#rq-open-recto()")
    assert _centered_page("") == ""


def test_print_outer_folios_follow_displayed_page_side() -> None:
    source = _typst_preamble(
        geometry=page_geometry(None),
        interior="mono",
        emoji_mono="Noto Emoji",
        emoji_color="Noto Color Emoji",
        body_font="Source Serif 4",
        print_cfg={"folio_placement": "upper-outer", "running_headers": True},
    )
    assert "#let rq-left-page() = calc.even(counter(page).get().first())" in source
    assert "if outer-folio and rq-left-page() { folio }" in source
    assert "if outer-folio and not rq-left-page() { folio }" in source
    assert "if rq-left-page() { rq-book-title } else { rq-book-author }" in source


def test_print_preamble_disables_heading_hyphenation() -> None:
    source = _preamble(interior="mono", export_font_colors=False)
    assert 'hyphenate: true' in source
    assert "#show heading: set text(hyphenate: false)" in source


def test_print_preamble_plain_links_when_font_colors_off() -> None:
    source = _preamble(interior="color", export_font_colors=False)
    assert "#show link: set text(fill: black)" in source
    assert "show underline: u => u.body" in source


def test_print_preamble_keeps_link_fill_when_font_colors_on() -> None:
    source = _preamble(interior="color", export_font_colors=True)
    assert "#show link: set text(fill: cmyk(0%, 0%, 0%, 100%))" in source
    assert "show underline: u => u.body" not in source


def test_plain_print_links_drop_color_and_underline() -> None:
    source = html_to_typst(
        _LINK_HTML,
        interior="color",
        include_font_colors=True,
        plain_links=True,
    )
    assert '#link("https://example.com")[Password Safe]' in source
    assert "#underline[Password Safe]" not in source
    assert 'rgb("#0563c1")' not in source
    assert "#underline[keep this underline]" in source


def test_end_of_chapter_notes_are_flush_and_unbreakable() -> None:
    source = html_to_typst(
        '<p>Note<sup data-rq-fn-ref="1"><a href="#fn-1" role="doc-noteref">1</a></sup>.</p>'
        '<div class="rq-footnotes" data-rq-footnotes="true">'
        '<aside id="fn-1" data-rq-fn-id="1" role="doc-footnote">'
        "<p>A chapter-end note.</p></aside></div>",
        footnote_placement="end-of-chapter",
        footnote_size_pt=9,
    )
    assert "#block(breakable: false)" in source
    assert "#set par(first-line-indent: 0em)" in source
    assert "#super[1] A chapter-end note." in source
    assert "#footnote[" not in source


def test_colored_print_links_keep_color_and_underline() -> None:
    source = html_to_typst(
        _LINK_HTML,
        interior="color",
        include_font_colors=True,
        plain_links=False,
    )
    assert "#underline[Password Safe]" in source
    assert 'rgb("#0563c1")' in source
    assert "#underline[keep this underline]" in source
