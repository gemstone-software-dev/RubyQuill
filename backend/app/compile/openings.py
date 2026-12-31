"""Mark the paragraphs that open a chapter or a scene.

Every output reads the same ``data-rq-opening`` attribute, so flush-left
openings and drop caps agree on which paragraphs qualify.
"""

from __future__ import annotations

from html.parser import HTMLParser

OPENING_ATTR = "data-rq-opening"

_VOID = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}
)
_SCENE_BREAKS = frozenset({"minor", "major"})


class _OpeningScanner(HTMLParser):
    """Find the offset of each opening ``<p`` among the top-level blocks."""

    def __init__(self, text: str, first: str) -> None:
        super().__init__(convert_charrefs=True)
        self.hits: list[tuple[int, str]] = []
        self._next_kind: str | None = first
        self._depth = 0
        self._candidate: int | None = None
        self._skip_depth: int | None = None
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
        values = {key.lower(): value or "" for key, value in attrs}
        if self._depth == 0:
            self._start_block(tag, values)
        elif self._candidate is not None and (
            tag in {"img", "figure", "hr"} or "data-rq-figure" in values
        ):
            # The paragraph leads with an image, not text.
            self._candidate = None
            self._next_kind = None
        if tag not in _VOID:
            self._depth += 1

    def _start_block(self, tag: str, attrs: dict[str, str]) -> None:
        if tag == "hr" and attrs.get("data-rq-break") in _SCENE_BREAKS:
            self._next_kind = attrs["data-rq-break"]
            return
        if self._next_kind is None or "data-rq-scene" in attrs:
            return
        if tag == "p" and attrs.get("data-rq-style", "normal") in {"", "normal"}:
            self._candidate = self._offset()
            return
        self._next_kind = None

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in _VOID:
            return
        self._depth = max(0, self._depth - 1)
        if self._depth == 0:
            # An empty paragraph is not an opening; keep looking.
            self._candidate = None

    def handle_data(self, data: str) -> None:
        if not data.strip():
            return
        if self._depth == 0:
            self._next_kind = None
        elif self._candidate is not None and self._next_kind is not None:
            self.hits.append((self._candidate, self._next_kind))
            self._candidate = None
            self._next_kind = None


def mark_openings(html_text: str, *, first: str) -> str:
    """Add ``data-rq-opening`` to the first text paragraph and those after breaks.

    ``first`` names the opening of the whole fragment (``chapter`` or
    ``matter``). Scene breaks use their own kind. A fragment or scene that
    leads with any other block is left alone.
    """
    text = html_text or ""
    if "<p" not in text:
        return text
    out: list[str] = []
    cursor = 0
    for offset, kind in _OpeningScanner(text, first).hits:
        end = offset + len("<p")
        out.append(text[cursor:end])
        out.append(f' {OPENING_ATTR}="{kind}"')
        cursor = end
    out.append(text[cursor:])
    return "".join(out)
