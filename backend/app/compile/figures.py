"""Number inserted-figure captions at compile time.

The manuscript stores the author's caption. When ``figure_caption_numbers``
is on, compile prefixes ``Figure n: `` on captioned figures in reading order
so HTML, EPUB, DOCX, and print all show the same label.
"""

from __future__ import annotations

import html
from html.parser import HTMLParser
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.compile.ir import CompileIR

_VOID = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "source",
        "wbr",
    }
)


def figure_caption_label(number: int, caption: str) -> str:
    return f"Figure {number}: {caption.strip()}"


def _attr_map(attrs: list[tuple[str, str | None]]) -> dict[str, str]:
    return {key.lower(): value or "" for key, value in attrs}


def _start_tag_end(text: str, start: int) -> int:
    """Return the index just after the ``>`` that closes the tag at ``start``."""
    i = start
    quote: str | None = None
    while i < len(text):
        char = text[i]
        if quote:
            if char == quote:
                quote = None
        elif char in {'"', "'"}:
            quote = char
        elif char == ">":
            return i + 1
        i += 1
    return len(text)


def _set_data_caption(start_tag: str, caption: str) -> str:
    escaped = html.escape(caption, quote=True)
    lower = start_tag.lower()
    key = "data-caption="
    at = lower.find(key)
    if at < 0:
        insert_at = start_tag.rfind(">")
        if insert_at < 0:
            return start_tag
        slash = start_tag.rfind("/", 0, insert_at)
        pad = " " if slash == insert_at - 1 else ""
        return (
            start_tag[:insert_at]
            + f'{pad} data-caption="{escaped}"'
            + start_tag[insert_at:]
        )
    value_at = at + len(key)
    if value_at >= len(start_tag):
        return start_tag
    quote = start_tag[value_at]
    if quote in {'"', "'"}:
        end = start_tag.find(quote, value_at + 1)
        if end < 0:
            return start_tag
        return start_tag[: value_at + 1] + escaped + start_tag[end:]
    end = value_at
    while end < len(start_tag) and start_tag[end] not in " \t\r\n>":
        end += 1
    return start_tag[:value_at] + f'"{escaped}"' + start_tag[end:]


class _FigureHit:
    def __init__(self, start: int, start_tag_end: int) -> None:
        self.start = start
        self.start_tag_end = start_tag_end
        self.caption_attr = ""
        self.caption_inner_start: int | None = None
        self.caption_inner_end: int | None = None
        self.caption_span_text = ""
        self.depth = 1


class _FigureScanner(HTMLParser):
    def __init__(self, text: str) -> None:
        super().__init__(convert_charrefs=True)
        self.text = text
        self.hits: list[_FigureHit] = []
        self._stack: list[_FigureHit] = []
        self._caption_depth = 0
        self._line_starts = [0]
        for index, char in enumerate(text):
            if char == "\n":
                self._line_starts.append(index + 1)
        self.feed(text)
        self.close()

    def _offset(self) -> int:
        line, column = self.getpos()
        return self._line_starts[line - 1] + column

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = _attr_map(attrs)
        offset = self._offset()
        if tag == "span" and "data-rq-figure" in values:
            hit = _FigureHit(offset, _start_tag_end(self.text, offset))
            hit.caption_attr = values.get("data-caption") or ""
            self._stack.append(hit)
            return
        if self._stack and tag not in _VOID:
            self._stack[-1].depth += 1
            if tag == "span" and "data-rq-caption" in values:
                hit = self._stack[-1]
                if hit.caption_inner_start is None:
                    hit.caption_inner_start = _start_tag_end(self.text, offset)
                    self._caption_depth = 1
                elif self._caption_depth:
                    self._caption_depth += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in _VOID or not self._stack:
            return
        hit = self._stack[-1]
        if self._caption_depth and tag == "span":
            self._caption_depth -= 1
            if self._caption_depth == 0 and hit.caption_inner_end is None:
                hit.caption_inner_end = self._offset()
        if tag == "span":
            hit.depth -= 1
            if hit.depth <= 0:
                self.hits.append(hit)
                self._stack.pop()
                self._caption_depth = 0
                return
        elif hit.depth:
            hit.depth -= 1

    def handle_data(self, data: str) -> None:
        if self._stack and self._caption_depth:
            self._stack[-1].caption_span_text += data


def _caption_for(hit: _FigureHit) -> str:
    attr = (hit.caption_attr or "").strip()
    if attr:
        return attr
    return (hit.caption_span_text or "").strip()


def number_figure_captions(html_text: str, *, start: int = 1) -> tuple[str, int]:
    """Prefix captioned figures in ``html_text``. Return rewritten HTML and next number."""
    text = html_text or ""
    if "data-rq-figure" not in text:
        return text, start
    hits = _FigureScanner(text).hits
    replacements: list[tuple[int, int, str]] = []
    number = start
    for hit in hits:
        caption = _caption_for(hit)
        if not caption:
            continue
        labeled = figure_caption_label(number, caption)
        number += 1
        start_tag = text[hit.start : hit.start_tag_end]
        replacements.append(
            (hit.start, hit.start_tag_end, _set_data_caption(start_tag, labeled))
        )
        if (
            hit.caption_inner_start is not None
            and hit.caption_inner_end is not None
            and hit.caption_inner_start <= hit.caption_inner_end
        ):
            replacements.append(
                (
                    hit.caption_inner_start,
                    hit.caption_inner_end,
                    html.escape(labeled, quote=False),
                )
            )
    if not replacements:
        return text, start
    replacements.sort(key=lambda item: item[0], reverse=True)
    out = text
    for begin, end, value in replacements:
        out = out[:begin] + value + out[end:]
    return out, number


def apply_figure_caption_numbers(ir: CompileIR, *, enabled: bool) -> None:
    """Number captioned figures on binder front matter, chapters, and back matter."""
    if not enabled:
        return
    number = 1
    for page in ir.front_pages:
        page.body_html, number = number_figure_captions(page.body_html, start=number)
    if ir.front_pages:
        ir.front_matter_html = "\n".join(page.body_html for page in ir.front_pages)
    for page in ir.pages:
        page.body_html, number = number_figure_captions(page.body_html, start=number)
