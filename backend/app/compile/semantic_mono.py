"""Ensure Code / Typewriter export as Kindle-safe <code> and <pre>."""

from __future__ import annotations

import re

_CODE_SPAN_RE = re.compile(
    r'<span\b([^>]*\bdata-rq-char-style="code"[^>]*)>(.*?)</span>',
    re.I | re.S,
)
_TYPEWRITER_P_RE = re.compile(
    r'<p\b([^>]*\bdata-rq-style="typewriter"[^>]*)>(.*?)</p>',
    re.I | re.S,
)
_BARE_PRE_RE = re.compile(r"<pre(\s[^>]*)?>", re.I)
_BARE_CODE_RE = re.compile(r"<code(\s[^>]*)?>", re.I)


def _ensure_attr(attrs: str, name: str, value: str) -> str:
    if re.search(rf'\b{re.escape(name)}=', attrs or "", flags=re.I):
        return attrs or ""
    spacer = "" if not attrs or attrs.endswith(" ") else " "
    return f"{attrs or ''}{spacer}{name}=\"{value}\""


def ensure_semantic_mono_html(html_text: str) -> str:
    """Rewrite named mono styles to <code>/<pre> and tag bare mono elements."""
    text = html_text or ""

    def _code_span(match: re.Match[str]) -> str:
        attrs = match.group(1) or ""
        inner = match.group(2)
        if "class=" not in attrs.lower():
            attrs = _ensure_attr(attrs, "class", "rq-char-code")
        return f"<code{attrs}>{inner}</code>"

    def _typewriter_p(match: re.Match[str]) -> str:
        attrs = match.group(1) or ""
        inner = match.group(2)
        if "class=" not in attrs.lower():
            attrs = _ensure_attr(attrs, "class", "rq-typewriter")
        return f"<pre{attrs}><code>{inner}</code></pre>"

    text = _CODE_SPAN_RE.sub(_code_span, text)
    text = _TYPEWRITER_P_RE.sub(_typewriter_p, text)

    def _pre(match: re.Match[str]) -> str:
        attrs = match.group(1) or ""
        attrs = _ensure_attr(attrs, "data-rq-style", "typewriter")
        if "rq-typewriter" not in attrs:
            if re.search(r'\bclass="', attrs, flags=re.I):
                attrs = re.sub(
                    r'\bclass="([^"]*)"',
                    lambda m: f'class="{m.group(1)} rq-typewriter"',
                    attrs,
                    count=1,
                    flags=re.I,
                )
            else:
                attrs = _ensure_attr(attrs, "class", "rq-typewriter")
        return f"<pre{attrs}>"

    def _code(match: re.Match[str]) -> str:
        attrs = match.group(1) or ""
        attrs = _ensure_attr(attrs, "data-rq-char-style", "code")
        return f"<code{attrs}>"

    text = _BARE_PRE_RE.sub(_pre, text)
    text = _BARE_CODE_RE.sub(_code, text)
    return text
