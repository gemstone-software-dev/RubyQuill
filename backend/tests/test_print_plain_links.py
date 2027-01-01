"""Print heading hyphenation and B&W link styling."""

from __future__ import annotations

from pathlib import Path

import typst

import json
import re
import zlib

from app.compile.print_links import UrlNote
from app.compile.print_settings import page_geometry
from app.compile.profiles.pdf import (
    _centered_page,
    _styled_para,
    _typst_preamble,
    _url_notes_typst,
    pdf_page_count,
)
from app.compile.typst_html import html_to_typst

_LINK_HTML = (
    '<p>See <a href="https://example.com">'
    '<span class="custom_color_0563c1"><u>Password Safe</u></span>'
    "</a> and <u>keep this underline</u>.</p>"
)


def _preamble(*, interior: str) -> str:
    return _typst_preamble(
        geometry=page_geometry(None),
        interior=interior,
        emoji_mono="Noto Emoji",
        emoji_color="Noto Color Emoji",
        body_font="Source Serif 4",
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
    assert "if outer-folio and rq-left-page() { rq-folio-mark(folio) }" in source
    assert "if outer-folio and not rq-left-page() { rq-folio-mark(folio) }" in source
    assert "if rq-left-page() { rq-book-title } else { rq-book-author }" in source


def test_print_bottom_outer_folios_follow_displayed_page_side() -> None:
    source = _typst_preamble(
        geometry=page_geometry(None),
        interior="mono",
        emoji_mono="Noto Emoji",
        emoji_color="Noto Color Emoji",
        body_font="Source Serif 4",
        print_cfg={"folio_placement": "bottom-outer", "running_headers": True},
    )
    assert 'rq-folio-placement = "bottom-outer"' in source
    assert 'rq-folio-placement == "bottom-outer"' in source
    assert "if rq-left-page() { rq-folio-mark(folio) } else { [] }" in source
    assert "if not rq-left-page() { rq-folio-mark(folio) } else { [] }" in source


def test_print_preamble_disables_heading_hyphenation() -> None:
    source = _preamble(interior="mono")
    assert 'hyphenate: true' in source
    assert "#show heading: set text(hyphenate: false)" in source


def _marker_positions(body: str, names: str, extra: str = "") -> dict[str, float]:
    """Compile ``body`` and return x/y points for its ``<name>`` markers."""
    preamble = _typst_preamble(
        geometry=page_geometry(None),
        interior="mono",
        emoji_mono="Noto Emoji",
        emoji_color="Noto Color Emoji",
        body_font="Libertinus Serif",
    )
    fields = ", ".join(
        f"{n}x: locate(<{n}>).position().x.pt(), {n}y: locate(<{n}>).position().y.pt()"
        for n in names
    )
    source = f"{preamble}\n{body}\n#context [#metadata(({fields}, {extra})) <out>]\n"
    return json.loads(
        typst.query(source.encode(), "<out>", field="value", one=True)
    )


def test_wrapped_print_heading_is_not_justified() -> None:
    pos = _marker_positions(
        "#block(width: 190pt)[#align(center)[#heading(level: 1)["
        "#text(size: 20pt)[The#metadata(0)<a> Ultimate#metadata(0)<b> "
        "Contingency#metadata(0)<c> Plan]]]]",
        "abc",
        "natural: measure(text(size: 20pt, weight: \"bold\")[~Ultimate]).width.pt()",
    )
    assert abs(pos["ay"] - pos["by"]) < 0.01
    assert pos["cy"] > pos["by"] + 1
    assert abs((pos["bx"] - pos["ax"]) - pos["natural"]) < 0.5


def test_wrapped_print_heading_does_not_strand_last_word() -> None:
    pos = _marker_positions(
        "#block(width: 245pt)[#heading(level: 2)[#text(size: 16pt)["
        "A Few Practical Bits#metadata(0)<a> from#metadata(0)<b> My Own"
        "#metadata(0)<c> Use#metadata(0)<d>]]]",
        "abcd",
    )
    assert pos["dy"] > pos["ay"] + 1
    assert abs(pos["cy"] - pos["dy"]) < 0.01


def test_centered_print_subtitle_is_balanced() -> None:
    kwargs = {"interior": "mono"}
    assert "#rq-balance[" in _styled_para("Subtitle", {"align": "center"}, **kwargs)
    assert "#rq-balance[" not in _styled_para("Subtitle", {"align": "left"}, **kwargs)


def test_large_print_preamble_drops_hyphenation_and_indent() -> None:
    source = _typst_preamble(
        geometry=page_geometry(None),
        interior="mono",
        emoji_mono="Noto Emoji",
        emoji_color="Noto Color Emoji",
        body_font="Atkinson Hyperlegible Next",
        print_cfg={"large_print": True, "trim_id": "trade"},
    )
    assert 'hyphenate: false' in source
    assert 'hyphenate: true' not in source
    assert "first-line-indent: 0em" in source
    assert "first-line-indent: 1.5em" not in source
    large = _typst_preamble(
        geometry=page_geometry({"large_print": True, "trim_id": "trade"}),
        interior="mono",
        emoji_mono="Noto Emoji",
        emoji_color="Noto Color Emoji",
        body_font="Atkinson Hyperlegible Next",
        print_cfg={"large_print": True, "trim_id": "trade"},
    )
    assert "set text(size: 18pt, weight: \"bold\")" in large
    assert "set text(size: 14pt)" in large
    assert "header-ascent: 50%" in large
    assert "footer-descent: 50%" in large
    assert "top: 0.75in" in large
    assert "bottom: 0.75in" in large


def test_print_preamble_body_colored_links() -> None:
    mono = _preamble(interior="mono")
    color = _preamble(interior="color")
    assert "#show link: set text(fill: black)" in mono
    assert "#show link: set text(fill: cmyk(0%, 0%, 0%, 100%))" in color
    assert "show underline: u => u.body" not in mono
    assert "show underline: u => u.body" not in color


def test_plain_print_links_drop_color_and_underline() -> None:
    source = html_to_typst(
        _LINK_HTML,
        interior="color",
        include_font_colors=True,
        plain_links=True,
    )
    assert (
        '#underline(stroke: (dash: ("dot", 0.18em)))[#link("https://example.com")[Password Safe]]'
        in source
    )
    assert "#underline[Password Safe]" not in source
    assert 'rgb("#0563c1")' not in source
    assert "#underline[keep this underline]" in source


def test_large_print_links_use_tighter_em_dot_gap() -> None:
    source = html_to_typst(
        _LINK_HTML,
        interior="color",
        include_font_colors=True,
        plain_links=True,
        large_print=True,
    )
    assert (
        '#underline(stroke: (dash: ("dot", 0.15em)))[#link("https://example.com")[Password Safe]]'
        in source
    )
    assert '("dot", 0.18em)' not in source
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


_NORMAL_FIGURE_STYLES = {
    "paragraph": {
        "normal": {
            "attrs": {
                "font_family": "Open Sans",
                "font_size_pt": 10.8,
                "line_height": 1.4,
                "space_before_em": 0,
                "space_after_em": 0.85,
                "align": "left",
                "indent_em": 0,
                "first_line_indent_em": 1.5,
            }
        }
    }
}

_FIGURE_HTML = (
    '<p><span data-rq-figure="" data-align="left" data-width="70%" '
    'data-caption="Corey using a password manager" '
    'class="rq-figure rq-figure-left">'
    '<img src="images/figure.png" alt="figure.png" style="width: 70%; height: auto;">'
    '<span data-rq-caption="">Corey using a password manager</span>'
    "</span></p>"
)

# 1x1 PNG
_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_print_figure_paragraph_is_a_block_with_stored_size_and_align() -> None:
    source = html_to_typst(
        _FIGURE_HTML,
        custom_styles=_NORMAL_FIGURE_STYLES,
        image_hrefs={"figure.png": "images/figure.png"},
    )
    assert '#align(left)[#figure(image("images/figure.png", width: 70%), caption: [Corey using a password manager])]' in source
    assert "#par(" not in source
    assert "#text(" not in source
    assert "#v(0.85em)" in source
    figure_at = source.index("#figure(")
    assert "#par(" not in source[:figure_at]
    assert source.index("#align(left)") < figure_at


def test_print_figure_block_embeds_in_typst(tmp_path: Path) -> None:
    images = tmp_path / "images"
    images.mkdir()
    (images / "figure.png").write_bytes(_PNG)
    body = html_to_typst(
        _FIGURE_HTML,
        custom_styles=_NORMAL_FIGURE_STYLES,
        image_hrefs={"figure.png": "images/figure.png"},
    )
    source = tmp_path / "book.typ"
    source.write_text(body, encoding="utf-8")
    pdf, warnings = typst.compile_with_warnings(
        str(source),
        root=str(tmp_path),
    )
    assert isinstance(pdf, (bytes, bytearray))
    assert b"/Subtype/Image" in pdf or b"/Subtype /Image" in pdf
    assert not any(
        "block may not occur inside of a paragraph" in warning.message
        for warning in warnings
    )


def _pdf_rule_count(pdf: bytes) -> int:
    count = 0
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", pdf, re.S):
        try:
            data = zlib.decompress(match.group(1))
        except Exception:
            continue
        count += len(re.findall(rb"0\.5 w 4 M 0 0 m 105\.3 0 l", data))
    return count


def test_chapter_end_links_rule_only_when_links_is_mid_page() -> None:
    preamble = _typst_preamble(
        geometry=page_geometry(None),
        interior="mono",
        emoji_mono="Noto Emoji",
        emoji_color="Noto Color Emoji",
        body_font="Libertinus Serif",
        print_cfg={"running_headers": False, "folio_placement": "bottom-center"},
    )
    notes = _url_notes_typst([UrlNote("a", "https://example.com", "https://example.com")])
    assert "if not rq-at-page-top()" in notes
    assert "rq-left-page()" not in notes
    assert "width: 20mm" not in notes
    top_pdf, top_warnings = typst.compile_with_warnings((preamble + "\n" + notes).encode())
    mid_pdf, mid_warnings = typst.compile_with_warnings(
        (preamble + "\nChapter text here.\n\n" + notes).encode()
    )
    assert _pdf_rule_count(top_pdf) == 0
    assert _pdf_rule_count(mid_pdf) == 1
    assert not any("did not converge" in warning.message for warning in top_warnings)
    assert not any("did not converge" in warning.message for warning in mid_warnings)


def test_color_print_links_keep_body_colors_outside_links() -> None:
    source = html_to_typst(
        _LINK_HTML
        + '<p><span class="theme_red">warning</span> and '
        '<span class="custom_color_0563c1">tint</span>.</p>',
        interior="color",
        include_font_colors=True,
        plain_links=True,
    )
    assert (
        '#underline(stroke: (dash: ("dot", 0.18em)))[#link("https://example.com")[Password Safe]]'
        in source
    )
    assert "#underline[Password Safe]" not in source
    assert 'rgb("#0563c1")' in source
    assert 'rgb("#b42318")' in source
    assert "#underline[keep this underline]" in source
    assert source.index('rgb("#0563c1")') > source.index("Password Safe")


def test_internal_print_links_have_no_dotted_underline() -> None:
    source = html_to_typst(
        '<p>See <a href="#chapter-2">Chapter 2</a> and '
        '<sup data-rq-fn-ref="1"><a href="#fn-1" role="doc-noteref">1</a></sup>.</p>'
        '<div class="rq-footnotes" data-rq-footnotes="true">'
        '<aside id="fn-1" data-rq-fn-id="1" role="doc-footnote">'
        "<p>A note.</p></aside></div>",
        footnote_placement="end-of-chapter",
        plain_links=True,
    )
    assert "#link(<chapter-2>)[Chapter 2]" in source
    assert "#super[#link(<fn-1>)[1]]" in source
    assert 'dash: ("dot"' not in source


_QR_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20">'
    '<rect width="20" height="20" fill="black"/></svg>'
)


def test_back_matter_qr_notes_mirror_on_verso(tmp_path: Path) -> None:
    notes = [
        UrlNote("a", "https://example.com/a", "https://example.com/a"),
        UrlNote("b", "https://example.com/b", "https://example.com/b"),
    ]
    source = _url_notes_typst(
        notes,
        heading=False,
        qr_hrefs={"a": "images/qr-a.svg", "b": "images/qr-b.svg"},
    )
    assert "#context {" in source
    assert "if rq-left-page() [" in source
    assert "columns: (1.2em, 1fr, 20mm)," in source
    assert "columns: (20mm, 1.2em, 1fr)," in source
    assert source.index("columns: (20mm, 1.2em, 1fr),") < source.index(
        "columns: (1.2em, 1fr, 20mm),"
    )
    verso = source.split("if rq-left-page() [", 1)[1].split("] else [", 1)[0]
    recto = source.split("] else [", 1)[1]
    assert verso.index('#image("images/qr-a.svg"') < verso.index("#super[a]")
    assert recto.index("#super[a]") < recto.index('#image("images/qr-a.svg"')

    images = tmp_path / "images"
    images.mkdir()
    (images / "qr-a.svg").write_text(_QR_SVG, encoding="utf-8")
    (images / "qr-b.svg").write_text(_QR_SVG, encoding="utf-8")
    overflow_notes = [
        UrlNote(chr(ord("a") + i), f"https://example.com/{i}", f"https://example.com/{i}")
        for i in range(14)
    ]
    overflow_hrefs = {}
    for note in overflow_notes:
        name = f"qr-{note.marker}.svg"
        (images / name).write_text(_QR_SVG, encoding="utf-8")
        overflow_hrefs[note.marker] = f"images/{name}"
    overflow = _url_notes_typst(
        overflow_notes, heading=False, qr_hrefs=overflow_hrefs
    )
    preamble = _typst_preamble(
        geometry=page_geometry(None),
        interior="mono",
        emoji_mono="Noto Emoji",
        emoji_color="Noto Color Emoji",
        body_font="Libertinus Serif",
        print_cfg={"running_headers": False, "folio_placement": "bottom-center"},
    )
    typ_path = tmp_path / "book.typ"
    typ_path.write_text(
        preamble + "\n#rq-open-recto()\n" + overflow,
        encoding="utf-8",
    )
    pdf, warnings = typst.compile_with_warnings(
        str(typ_path),
        root=str(tmp_path),
    )
    pdf_path = tmp_path / "book.pdf"
    pdf_path.write_bytes(pdf)
    assert pdf.startswith(b"%PDF")
    assert pdf_page_count(pdf_path) >= 2
    assert not any("did not converge" in warning.message for warning in warnings)
