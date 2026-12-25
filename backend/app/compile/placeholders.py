"""Closed <$name> / data-rq-var placeholder expansion."""

from __future__ import annotations

import html
import re
from typing import Any

# <$author>, <$glossary.characters>, <$nav_prev>, …
_TOKEN_RE = re.compile(r"<\$(?P<name>[A-Za-z][A-Za-z0-9_.]*)>")
_VAR_SPAN_RE = re.compile(
    r'<span\b[^>]*\bdata-rq-var="(?P<name>[A-Za-z][A-Za-z0-9_.]*)"[^>]*>.*?</span>',
    re.I | re.S,
)
_COMMENT_MARK_RE = re.compile(
    r'<mark\b[^>]*\bdata-rq-comment(?:="[^"]*")?[^>]*>.*?</mark>',
    re.I | re.S,
)
_SCENE_HEADER_RE = re.compile(
    r'<!--\s*rq:scene\b.*?-->\s*',
    re.I | re.S,
)


def strip_scene_header(html_text: str) -> str:
    return _SCENE_HEADER_RE.sub("", html_text or "", count=1).lstrip("\n")


def strip_comments(html_text: str) -> str:
    """Remove author comment marks, keeping inner text unwrapped."""

    def _unwrap(match: re.Match[str]) -> str:
        inner = re.sub(r"^<mark\b[^>]*>|</mark>$", "", match.group(0), flags=re.I)
        # Prefer content between tags
        m = re.match(r"<mark\b[^>]*>(.*)</mark>$", match.group(0), re.I | re.S)
        return m.group(1) if m else inner

    return _COMMENT_MARK_RE.sub(_unwrap, html_text or "")


def normalize_var_spans_to_tokens(html_text: str) -> str:
    """Convert editor pills to <$name> tokens before dictionary expand."""

    def _repl(match: re.Match[str]) -> str:
        return f"<${match.group('name')}>"

    return _VAR_SPAN_RE.sub(_repl, html_text or "")


def expand_placeholders(
    text: str,
    values: dict[str, str],
    *,
    unknown: str = "keep",
) -> tuple[str, list[str]]:
    """Replace <$tokens>. unknown: keep | empty | escape.

    Returns (result, list of unknown token names).
    """
    missing: list[str] = []

    def _repl(match: re.Match[str]) -> str:
        name = match.group("name")
        key = name.lower()
        # Allow glossary.characters style keys as stored
        if key in values:
            return values[key]
        # Also try exact
        if name in values:
            return values[name]
        missing.append(name)
        if unknown == "empty":
            return ""
        if unknown == "escape":
            return html.escape(match.group(0))
        return match.group(0)

    # Case-insensitive lookup map
    lowered = {str(k).lower(): v for k, v in values.items()}
    values = lowered

    out = _TOKEN_RE.sub(_repl, text or "")
    return out, missing


def escape_plain(text: str | None) -> str:
    return html.escape((text or "").strip())


_BLANK_LINE_RE = re.compile(r"\n[ \t]*\n+")
_ROLE_PARAGRAPH_META: dict[str, tuple[str, str]] = {
    "content_note": ("rq-content-note", "content_note"),
    "dedication": ("rq-dedication", "dedication"),
}
_P_TAG_RE = re.compile(r"</?p\b[^>]*>", re.I)


def normalize_plain_newlines(text: str | None) -> str:
    return (text or "").replace("\r\n", "\n").replace("\r", "\n")


def split_plain_paragraphs(text: str | None) -> list[str]:
    """Split plain export text on blank lines, keeping single line breaks."""
    raw = normalize_plain_newlines(text).strip()
    if not raw:
        return []
    parts: list[str] = []
    for chunk in _BLANK_LINE_RE.split(raw):
        cleaned = chunk.strip()
        if cleaned:
            parts.append(cleaned)
    return parts


def plain_paragraph_inner_html(paragraph: str) -> str:
    lines = [html.escape(line) for line in paragraph.split("\n")]
    return "<br />".join(lines)


def plain_text_to_role_paragraphs(
    text: str | None,
    *,
    css_class: str,
    role: str,
) -> str:
    """Expand plain front-matter text to one or more role paragraphs."""
    paragraphs = split_plain_paragraphs(text)
    if not paragraphs:
        return ""
    attrs = f' class="{html.escape(css_class)}" data-rq-epub-role="{html.escape(role)}"'
    return "\n".join(
        f"<p{attrs}>{plain_paragraph_inner_html(part)}</p>" for part in paragraphs
    )


def _generated_paragraph_re(css_class: str) -> re.Pattern[str]:
    return re.compile(
        rf'<p\b[^>]*\bclass="[^"]*\b{re.escape(css_class)}\b[^"]*"[^>]*>'
        rf"(.*?)</p>",
        re.I | re.S,
    )


def _p_depth_at(html_text: str, index: int) -> int:
    depth = 0
    for match in _P_TAG_RE.finditer(html_text[:index]):
        token = match.group(0)
        if token.startswith("</"):
            depth = max(0, depth - 1)
        elif not token.endswith("/>"):
            depth += 1
    return depth


def adapt_role_paragraph_html(html_text: str, role: str) -> str:
    """Unwrap stock single-p role bodies, or flatten nested generated paragraphs."""
    meta = _ROLE_PARAGRAPH_META.get(role)
    if not meta:
        return html_text
    css_class, _role_key = meta
    text = html_text or ""
    generated_re = _generated_paragraph_re(css_class)
    wrapper = re.match(
        rf"^\s*<p\b[^>]*>\s*(?P<inner>(?:{generated_re.pattern}\s*)+)\s*</p>\s*$",
        text,
        re.I | re.S,
    )
    if wrapper:
        return wrapper.group("inner").strip() + "\n"

    matches = list(generated_re.finditer(text))
    nested = [m for m in matches if _p_depth_at(text, m.start()) > 0]
    if not nested:
        return text

    pieces: list[str] = []
    cursor = 0
    index = 0
    while index < len(nested):
        start = nested[index]
        end_index = index
        while end_index + 1 < len(nested):
            between = text[nested[end_index].end() : nested[end_index + 1].start()]
            if between.strip():
                break
            end_index += 1
        pieces.append(text[cursor : start.start()])
        inners = [
            nested[i].group(1).strip() for i in range(index, end_index + 1)
        ]
        pieces.append("<br /><br />".join(inners))
        cursor = nested[end_index].end()
        index = end_index + 1
    pieces.append(text[cursor:])
    return "".join(pieces)


def build_glossary_html(cards: list[dict[str, Any]], category: str) -> str:
    items = [
        c
        for c in cards
        if c.get("category") == category and c.get("include_in_glossary")
    ]
    if not items:
        return ""
    parts = ['<dl class="rq-glossary">']
    for card in sorted(items, key=lambda c: str(c.get("name") or "").lower()):
        name = escape_plain(str(card.get("name") or ""))
        blurb = escape_plain(str(card.get("glossary_blurb") or ""))
        parts.append(f"<dt>{name}</dt>")
        if blurb:
            parts.append(f"<dd>{blurb}</dd>")
        else:
            parts.append("<dd></dd>")
    parts.append("</dl>")
    return "\n".join(parts)


def imprint_logo_html(rel_zip_path: str | None, alt: str = "Imprint") -> str:
    if not rel_zip_path:
        return ""
    return (
        f'<img class="rq-imprint-logo" src="{html.escape(rel_zip_path)}" '
        f'alt="{escape_plain(alt)}" />'
    )
