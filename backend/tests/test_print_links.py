"""Print-path hyperlink destination spelling."""

from __future__ import annotations

from app.compile.print_links import rewrite_print_links


def test_labeled_https_appends_url() -> None:
    src = '<p>See the <a href="https://example.com/guide">style guide</a>.</p>'
    out = rewrite_print_links(src)
    assert (
        '<a href="https://example.com/guide">style guide</a> '
        "&lt;https://example.com/guide&gt;"
    ) in out


def test_url_text_is_not_repeated() -> None:
    src = '<p><a href="https://example.com/guide">https://example.com/guide</a></p>'
    assert rewrite_print_links(src) == src


def test_mailto_prints_address() -> None:
    src = '<p>Write <a href="mailto:editor@example.com">the editor</a>.</p>'
    out = rewrite_print_links(src)
    assert "<a href=\"mailto:editor@example.com\">the editor</a> &lt;editor@example.com&gt;" in out
    already = '<p><a href="mailto:editor@example.com">editor@example.com</a></p>'
    assert rewrite_print_links(already) == already


def test_tel_separators_ext_and_phone_context() -> None:
    labeled = '<p><a href="tel:+1-555-123-4567">Call the office</a></p>'
    assert "&lt;+1-555-123-4567&gt;" in rewrite_print_links(labeled)

    ext = '<p><a href="tel:555-1234;ext=12">Front desk</a></p>'
    assert "&lt;555-1234 ext. 12&gt;" in rewrite_print_links(ext)

    local = '<p><a href="tel:555-0100;phone-context=+1-914">Switchboard</a></p>'
    assert "&lt;+1-914 555-0100&gt;" in rewrite_print_links(local)


def test_digit_equivalent_phone_text_is_not_repeated() -> None:
    src = '<p><a href="tel:+15551234567">+1 (555) 123-4567</a></p>'
    assert rewrite_print_links(src) == src


def test_sms_strips_scheme() -> None:
    src = '<p><a href="sms:+15551234567">Text us</a></p>'
    assert "&lt;+15551234567&gt;" in rewrite_print_links(src)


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
    out = rewrite_print_links(labeled)
    assert "<em>style guide</em></a> &lt;https://example.com/guide&gt;" in out

    already = (
        '<p><a href="https://example.com/guide">'
        "<em>https://example.com/guide</em></a></p>"
    )
    assert rewrite_print_links(already) == already


def test_unsupported_and_relative_hrefs_are_skipped() -> None:
    js = '<p><a href="javascript:alert(1)">click</a></p>'
    rel = '<p><a href="chapter-01.html#rq-scene-1">that scene</a></p>'
    assert rewrite_print_links(js) == js
    assert rewrite_print_links(rel) == rel
