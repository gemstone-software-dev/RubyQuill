"""Rewrite footnote markers for HTML export from project marker style."""

from __future__ import annotations

import html
import re
from typing import Literal

FootnoteMarkerStyle = Literal["ordinal", "symbol", "id"]

_SYMBOLS = ("*", "†", "‡", "§", "‖", "¶")

_REF_RE = re.compile(
    r'<sup\b([^>]*\bdata-rq-fn-ref=["\'](?P<id>[^"\']+)["\'][^>]*)>'
    r'(?P<inner>.*?)</sup>',
    re.I | re.S,
)
_ASIDE_RE = re.compile(
    r'<aside\b([^>]*\bdata-rq-fn-id=["\'](?P<id>[^"\']+)["\'][^>]*)>'
    r'(?P<inner>.*?)</aside>',
    re.I | re.S,
)
_EXISTING_MARKER_RE = re.compile(
    r'^\s*<span\b[^>]*\bclass=["\'][^"\']*\brq-fn-marker\b[^"\']*["\'][^>]*>.*?</span>\s*',
    re.I | re.S,
)


def _symbol_for_ordinal(ordinal: int) -> str:
    if ordinal < 1:
        return _SYMBOLS[0]
    zero = ordinal - 1
    base = _SYMBOLS[zero % len(_SYMBOLS)]
    reps = zero // len(_SYMBOLS) + 1
    return base * reps


def marker_label(style: FootnoteMarkerStyle, fn_id: str, ordered_ids: list[str]) -> str:
    if style == "id":
        return fn_id
    try:
        ord_n = ordered_ids.index(fn_id) + 1
    except ValueError:
        ord_n = len(ordered_ids) + 1
    if style == "symbol":
        return _symbol_for_ordinal(ord_n)
    return str(ord_n)


def collect_footnote_order(html_text: str) -> list[str]:
    """First-appearance order of footnote ids from refs (then any aside-only ids)."""
    ordered: list[str] = []
    seen: set[str] = set()
    for m in _REF_RE.finditer(html_text or ""):
        fn_id = m.group("id")
        if fn_id not in seen:
            seen.add(fn_id)
            ordered.append(fn_id)
    for m in _ASIDE_RE.finditer(html_text or ""):
        fn_id = m.group("id")
        if fn_id not in seen:
            seen.add(fn_id)
            ordered.append(fn_id)
    return ordered


def rewrite_footnote_markers(
    html_text: str,
    style: FootnoteMarkerStyle = "ordinal",
) -> str:
    """Replace visible ref labels and prepend matching markers on asides.

    Anchors keep id-based hrefs (`#fn-<id>`); only visible text changes.
    """
    if not html_text:
        return html_text
    if style not in ("ordinal", "symbol", "id"):
        style = "ordinal"

    ordered = collect_footnote_order(html_text)
    if not ordered:
        return html_text

    def _ref_repl(match: re.Match[str]) -> str:
        attrs = match.group(1)
        fn_id = match.group("id")
        label = marker_label(style, fn_id, ordered)
        safe = html.escape(label)
        # Prefer rewriting inner <a>…</a> text; fall back to whole inner
        inner = match.group("inner")
        a_match = re.match(
            r'(<a\b[^>]*>)(.*?)(</a>)',
            inner,
            re.I | re.S,
        )
        if a_match:
            new_inner = f"{a_match.group(1)}[{safe}]{a_match.group(3)}"
        else:
            new_inner = f"[{safe}]"
        return f"<sup{attrs}>{new_inner}</sup>"

    out = _REF_RE.sub(_ref_repl, html_text)

    def _aside_repl(match: re.Match[str]) -> str:
        attrs = match.group(1)
        fn_id = match.group("id")
        inner = match.group("inner")
        label = marker_label(style, fn_id, ordered)
        safe = html.escape(label)
        # Strip any previous compile marker
        cleaned = _EXISTING_MARKER_RE.sub("", inner, count=1)
        marker = (
            f'<span class="rq-fn-marker" aria-hidden="true">'
            f'<a href="#fnref-{html.escape(fn_id)}" role="doc-backlink">[{safe}]</a>'
            f"</span> "
        )
        # Ensure ref anchors can target backlink: add id on first ref if missing —
        # we add id="fnref-…" on the first <sup> for this id below in a second pass.
        return f"<aside{attrs}>{marker}{cleaned}</aside>"

    out = _ASIDE_RE.sub(_aside_repl, out)

    # Tag first ref of each id with id="fnref-<id>" for backlinks
    seen_ref: set[str] = set()

    def _ref_id_repl(match: re.Match[str]) -> str:
        attrs = match.group(1)
        fn_id = match.group("id")
        inner = match.group("inner")
        if fn_id in seen_ref:
            return match.group(0)
        seen_ref.add(fn_id)
        if re.search(r'\bid\s*=', attrs, re.I):
            return match.group(0)
        return f'<sup{attrs} id="fnref-{html.escape(fn_id)}">{inner}</sup>'

    out = _REF_RE.sub(_ref_id_repl, out)
    return out


def normalize_marker_style(raw: object) -> FootnoteMarkerStyle:
    if raw in ("ordinal", "symbol", "id"):
        return raw  # type: ignore[return-value]
    return "ordinal"
