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
