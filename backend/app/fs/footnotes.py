"""Footnote HTML helpers (legacy migrate + pretty-print)."""

from __future__ import annotations

import html as html_lib
import re
from typing import Iterable

_FOOTNOTE_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_LEGACY_SUP_RE = re.compile(
    r'<sup\b([^>]*\bdata-rq-footnote-id\s*=\s*["\']([^"\']*)["\'][^>]*)>([\s\S]*?)</sup>',
    re.IGNORECASE,
)
_EXISTING_ID_RE = re.compile(
    r'\bdata-rq-fn-(?:ref|id)\s*=\s*["\']([^"\']+)["\']',
    re.IGNORECASE,
)
_CONTENT_ATTR_RE = re.compile(
    r'\bdata-rq-content\s*=\s*["\']([^"\']*)["\']',
    re.IGNORECASE,
)
_CONTAINER_RE = re.compile(
    r'(<div\b[^>]*\bdata-rq-footnotes\b[^>]*>)([\s\S]*?)(</div>)',
    re.IGNORECASE,
)


def is_valid_footnote_id(value: str) -> bool:
    return bool(_FOOTNOTE_ID_RE.match(value))


def next_integer_footnote_id(used: Iterable[str]) -> str:
    taken = set(used)
    n = 1
    while str(n) in taken:
        n += 1
    return str(n)


def _sanitize_id(raw: str, used: set[str]) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", raw)
    cleaned = re.sub(r"-+", "-", cleaned).strip("-")
    if not cleaned or not is_valid_footnote_id(cleaned) or cleaned in used:
        cleaned = next_integer_footnote_id(used)
    used.add(cleaned)
    return cleaned


def migrate_legacy_footnotes_html(html: str) -> str:
    """Rewrite legacy atom footnotes into ref + scene-end asides."""
    if not html or "data-rq-footnote-id" not in html.lower():
        return html

    used: set[str] = set()
    for match in _EXISTING_ID_RE.finditer(html):
        candidate = match.group(1)
        if is_valid_footnote_id(candidate):
            used.add(candidate)

    notes: dict[str, str] = {}
    id_map: dict[str, str] = {}

    def repl(match: re.Match[str]) -> str:
        attrs = match.group(1)
        legacy_id = match.group(2)
        content_m = _CONTENT_ATTR_RE.search(attrs)
        content = html_lib.unescape(content_m.group(1)) if content_m else ""
        fn_id = id_map.get(legacy_id)
        if fn_id is None:
            fn_id = _sanitize_id(legacy_id, used)
            id_map[legacy_id] = fn_id
            notes.setdefault(fn_id, content)
        return (
            f'<sup data-rq-fn-ref="{fn_id}" class="rq-footnote">'
            f'<a href="#fn-{fn_id}" role="doc-noteref">[{fn_id}]</a></sup>'
        )

    body = _LEGACY_SUP_RE.sub(repl, html)
    if not notes:
        return body

    asides = "".join(
        f'<aside id="fn-{fn_id}" data-rq-fn-id="{fn_id}" role="doc-footnote">'
        f"<p>{html_lib.escape(text)}</p></aside>"
        for fn_id, text in notes.items()
    )

    def merge_container(match: re.Match[str]) -> str:
        return f"{match.group(1)}{match.group(2)}{asides}{match.group(3)}"

    if _CONTAINER_RE.search(body):
        return _CONTAINER_RE.sub(merge_container, body, count=1)

    return (
        f'{body}<div class="rq-footnotes" data-rq-footnotes="true">{asides}</div>'
    )


def pretty_footnotes_block(html: str) -> str:
    """Ensure footnotes container and each aside sit on their own lines."""

    def rewrite(match: re.Match[str]) -> str:
        open_tag, inner, close_tag = match.group(1), match.group(2), match.group(3)
        compacted = re.sub(r">\s+<", "><", inner.strip())
        compacted = re.sub(
            r"(?<!^)(<aside\b)", r"\n\1", compacted, flags=re.IGNORECASE
        )
        compacted = re.sub(
            r"(</aside>)(?!$)", r"\1\n", compacted, flags=re.IGNORECASE
        )
        lines = [ln.strip() for ln in compacted.splitlines() if ln.strip()]
        body = "\n".join(lines)
        if body:
            return f"{open_tag}\n{body}\n{close_tag}"
        return f"{open_tag}{close_tag}"

    return _CONTAINER_RE.sub(rewrite, html)
