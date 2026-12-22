"""Print-path hyperlink destination display."""

from __future__ import annotations

from app.compile.print_links import (
    PrintUrlCollector,
    alpha_marker,
    rewrite_print_links,
    roman_marker,
)


def test_notes_mode_adds_alpha_marker() -> None:
    src = '<p>See the <a href="https://example.com/guide">style guide</a>.</p>'
    collector = PrintUrlCollector()
    out = rewrite_print_links(src, mode="notes", collector=collector)
    assert (
        '<a href="https://example.com/guide">style '
        '<span class="rq-url-glue" data-rq-url-marker="a">guide</span></a>'
    ) in out
    assert collector.notes[0].destination == "https://example.com/guide"
    assert "&lt;https://example.com/guide&gt;" not in out


def test_notes_reuse_marker_for_same_destination() -> None:
    src = (
        '<p><a href="https://example.com/guide">guide</a> and '
        '<a href="https://example.com/guide">again</a>.</p>'
    )
    collector = PrintUrlCollector()
    out = rewrite_print_links(src, mode="notes", collector=collector)
    assert out.count('data-rq-url-marker="a"') == 2
    assert len(collector.notes) == 1


def test_roman_markers() -> None:
    src = (
        '<p><a href="https://example.com/a">one</a> '
        '<a href="https://example.com/b">two</a></p>'
    )
    collector = PrintUrlCollector(marker_style="roman")
    out = rewrite_print_links(src, mode="notes", collector=collector)
    assert 'data-rq-url-marker="i"' in out
    assert 'data-rq-url-marker="ii"' in out
    assert roman_marker(4) == "iv"
    assert alpha_marker(27) == "aa"


def test_markdown_keeps_link_text_only() -> None:
    src = '<p>See the <a href="https://example.com/guide">style guide</a>.</p>'
    assert rewrite_print_links(src, mode="markdown") == src


def test_inline_replaces_text_with_destination() -> None:
    src = '<p>See the <a href="https://example.com/guide">style guide</a>.</p>'
    out = rewrite_print_links(src, mode="inline")
    assert '<a href="https://example.com/guide">https://example.com/guide</a>' in out
    mailto = '<p>Write <a href="mailto:editor@example.com">the editor</a>.</p>'
    assert "editor@example.com" in rewrite_print_links(mailto, mode="inline")


def test_url_text_is_not_marked() -> None:
    src = '<p><a href="https://example.com/guide">https://example.com/guide</a></p>'
    collector = PrintUrlCollector()
    assert rewrite_print_links(src, mode="notes", collector=collector) == src
    assert collector.notes == []


def test_mailto_and_tel_notes() -> None:
    collector = PrintUrlCollector()
    mail = '<p>Write <a href="mailto:editor@example.com">the editor</a>.</p>'
    out = rewrite_print_links(mail, mode="notes", collector=collector)
    assert 'data-rq-url-marker="a"' in out
    assert collector.notes[0].destination == "editor@example.com"

    labeled = '<p><a href="tel:+1-555-123-4567">Call the office</a></p>'
    collector = PrintUrlCollector()
    rewrite_print_links(labeled, mode="notes", collector=collector)
    assert collector.notes[0].destination == "+1-555-123-4567"

    ext = '<p><a href="tel:555-1234;ext=12">Front desk</a></p>'
    collector = PrintUrlCollector()
    rewrite_print_links(ext, mode="notes", collector=collector)
    assert collector.notes[0].destination == "555-1234 ext. 12"


def test_digit_equivalent_phone_text_is_not_marked() -> None:
    src = '<p><a href="tel:+15551234567">+1 (555) 123-4567</a></p>'
    collector = PrintUrlCollector()
    assert rewrite_print_links(src, mode="notes", collector=collector) == src
    assert collector.notes == []


def test_footnotes_and_xrefs_are_untouched() -> None:
    footnote = (
        '<p>Note<sup data-rq-fn-ref="1">'
        '<a href="#fn-1" role="doc-noteref">[1]</a></sup></p>'
        '<aside><span class="rq-fn-marker">'
        '<a href="#fnref-1" role="doc-backlink">[1]</a>'
        "</span> Body</aside>"
    )
    assert rewrite_print_links(footnote) == footnote

    xref = (
        '<p>See <a data-rq-xref="chapter" data-rq-target="abc" '
        'href="chapter-01.html#rq-chapter-abc">Chapter 3</a>.</p>'
    )
    assert rewrite_print_links(xref) == xref


def test_inline_markup_compares_visible_text() -> None:
    labeled = (
        '<p><a href="https://example.com/guide"><em>style guide</em></a></p>'
    )
    collector = PrintUrlCollector()
    out = rewrite_print_links(labeled, mode="notes", collector=collector)
    assert (
        '<em>style <span class="rq-url-glue" data-rq-url-marker="a">guide</span></em>'
    ) in out

    already = (
        '<p><a href="https://example.com/guide">'
        "<em>https://example.com/guide</em></a></p>"
    )
    assert rewrite_print_links(already, mode="notes") == already


def test_unsupported_and_relative_hrefs_are_skipped() -> None:
    js = '<p><a href="javascript:alert(1)">click</a></p>'
    rel = '<p><a href="chapter-01.html#rq-scene-1">that scene</a></p>'
    assert rewrite_print_links(js) == js
    assert rewrite_print_links(rel) == rel
