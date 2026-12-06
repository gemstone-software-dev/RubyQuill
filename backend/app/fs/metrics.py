"""Single-pass manuscript metrics (mirrors frontend/src/lib/metrics.ts)."""

from __future__ import annotations

import html as html_lib
import re
from typing import TypedDict

_COMMENT_MARK_RE = re.compile(
    r"<mark\b[^>]*data-rq-comment\b[^>]*>[\s\S]*?</mark>",
    re.IGNORECASE,
)
_FOOTNOTES_DIV_RE = re.compile(
    r"<div\b[^>]*data-rq-footnotes\b[^>]*>[\s\S]*?</div>",
    re.IGNORECASE,
)
_FOOTNOTE_REF_RE = re.compile(
    r"<sup\b[^>]*data-rq-fn-ref\b[^>]*>[\s\S]*?</sup>",
    re.IGNORECASE,
)
_LEGACY_FOOTNOTE_RE = re.compile(
    r"<sup\b[^>]*data-rq-footnote-id\b[^>]*>[\s\S]*?</sup>",
    re.IGNORECASE,
)
_TAG_RE = re.compile(r"<[^>]+>")
_ENTITY_RE = re.compile(r"&(#x?[0-9a-f]+|[a-z]+);", re.IGNORECASE)

_ENTITIES: dict[str, str] = {
    "amp": "&",
    "lt": "<",
    "gt": ">",
    "quot": '"',
    "apos": "'",
    "nbsp": " ",
    "mdash": "—",
    "ndash": "–",
    "hellip": "…",
}


class TextMetrics(TypedDict):
    words: int
    characters: int
    pages: float
    tokens: int


def _unescape_entities(text: str) -> str:
    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        lower = name.lower()
        if lower.startswith("#x"):
            try:
                return chr(int(lower[2:], 16))
            except ValueError:
                return ""
        if lower.startswith("#"):
            try:
                return chr(int(lower[1:], 10))
            except ValueError:
                return ""
        if lower in _ENTITIES:
            return _ENTITIES[lower]
        # Fallback for named entities the browser would know
        try:
            return html_lib.unescape(f"&{name};")
        except Exception:
            return ""

    return _ENTITY_RE.sub(replace, text)


def compute_metrics(html: str) -> TextMetrics:
    text = _COMMENT_MARK_RE.sub(" ", html or "")
    text = _FOOTNOTES_DIV_RE.sub(" ", text)
    text = _FOOTNOTE_REF_RE.sub(" ", text)
    text = _LEGACY_FOOTNOTE_RE.sub(" ", text)
    text = _TAG_RE.sub(" ", text)
    text = _unescape_entities(text)
    text = text.replace("—", " ")
    text = re.sub(r"\s+", " ", text).strip()

    characters = len(text)
    words = 0 if text == "" else len([w for w in text.split(" ") if w])
    pages = 0.0 if characters == 0 else characters / 6 / 250
    tokens = (characters + 3) // 4  # ceil(characters / 4)

    return {
        "words": words,
        "characters": characters,
        "pages": pages,
        "tokens": tokens,
    }
