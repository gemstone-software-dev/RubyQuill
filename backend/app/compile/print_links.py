"""Spell out external hyperlink destinations for the print PDF path."""

from __future__ import annotations

import html
import re
from urllib.parse import unquote

_ANCHOR_RE = re.compile(
    r"<a\b(?P<attrs>[^>]*)>(?P<inner>.*?)</a>",
    re.I | re.S,
)
_ATTR_RE = re.compile(
    r"""\b(?P<name>[^\s=<>/]+)(?:\s*=\s*(?P<q>["'])(?P<val>.*?)(?P=q))?""",
    re.I | re.S,
)
_TAG_RE = re.compile(r"<[^>]+>")
_TEL_PARAM_RE = re.compile(r";([^=;]+)(?:=([^;]*))?")
_EXTERNAL_SCHEMES = frozenset({"http", "https", "mailto", "tel", "sms"})
_SKIP_ROLES = frozenset({"doc-noteref", "doc-backlink"})


def _attrs_map(attrs: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for match in _ATTR_RE.finditer(attrs or ""):
        name = match.group("name").lower()
        value = match.group("val")
        found[name] = html.unescape(value) if value is not None else ""
    return found


def _visible_text(inner: str) -> str:
    return html.unescape(_TAG_RE.sub("", inner or "")).strip()


def _scheme(href: str) -> str:
    raw = (href or "").strip()
    if ":" not in raw:
        return ""
    return raw.split(":", 1)[0].lower()


def format_tel_href(href: str) -> str | None:
    """Return a printable phone number from a ``tel:`` or ``sms:`` URI."""
    raw = unquote(html.unescape((href or "").strip()))
    scheme = _scheme(raw)
    if scheme not in {"tel", "sms"}:
        return None
    body = raw.split(":", 1)[1]
    body = body.split("?", 1)[0]
    number, _, param_str = body.partition(";")
    number = number.strip()
    params = (
        {
            key.lower(): unquote(value)
            for key, value in _TEL_PARAM_RE.findall(";" + param_str)
        }
        if param_str
        else {}
    )
    context = params.get("phone-context", "")
    if context.startswith("+") and not number.startswith("+"):
        number = f"{context} {number}".strip()
    ext = params.get("ext")
    if ext:
        number = f"{number} ext. {ext}".strip()
    return number or None


def format_print_destination(href: str) -> str | None:
    """Return the destination text printed after a real hyperlink."""
    raw = unquote(html.unescape((href or "").strip()))
    scheme = _scheme(raw)
    if scheme not in _EXTERNAL_SCHEMES:
        return None
    if scheme in {"http", "https"}:
        return raw
    if scheme == "mailto":
        address = raw.split(":", 1)[1].split("?", 1)[0].strip()
        return address or None
    return format_tel_href(raw)


def _digits_key(text: str) -> str:
    value = unquote(html.unescape(text or "")).strip()
    scheme = _scheme(value)
    if scheme in {"tel", "sms"}:
        value = value.split(":", 1)[1]
    value = value.split("?", 1)[0]
    # Drop printed extension so "+1-555-1234 ext. 12" still matches digits.
    value = re.split(r"\bext\.?\b", value, maxsplit=1, flags=re.I)[0]
    plus = value.lstrip().startswith("+")
    digits = re.sub(r"\D", "", value)
    return ("+" if plus else "") + digits


def destination_already_shown(visible: str, href: str, display: str) -> bool:
    """True when the link text already is the destination."""
    text = (visible or "").strip()
    if not text:
        return False
    scheme = _scheme(unquote(html.unescape((href or "").strip())))
    if scheme in {"tel", "sms"}:
        text_key = _digits_key(text)
        display_key = _digits_key(display)
        href_key = _digits_key(href)
        return bool(text_key) and text_key in {display_key, href_key}
    folded = html.unescape(unquote(text)).strip().lower()
    candidates = {
        html.unescape(unquote(display or "")).strip().lower(),
        html.unescape(unquote(href or "")).strip().lower(),
        html.unescape((href or "").strip()).lower(),
    }
    return folded in {c for c in candidates if c}


def _should_skip(attrs: dict[str, str]) -> bool:
    if "data-rq-xref" in attrs:
        return True
    role = (attrs.get("role") or "").strip().lower()
    if role in _SKIP_ROLES:
        return True
    href = (attrs.get("href") or "").strip()
    if not href or href.startswith("#"):
        return True
    return _scheme(href) not in _EXTERNAL_SCHEMES


def rewrite_print_links(html_text: str) -> str:
    """Append ``<destination>`` after external links unless the text already shows it.

    Footnotes, cross-references, and internal hrefs are left unchanged.
    Call this on print-path copies after xref rewrite; do not mutate shared IR.
    """
    if not html_text or "<a" not in html_text.lower():
        return html_text or ""

    def _repl(match: re.Match[str]) -> str:
        attrs = _attrs_map(match.group("attrs"))
        if _should_skip(attrs):
            return match.group(0)
        href = attrs.get("href") or ""
        display = format_print_destination(href)
        if not display:
            return match.group(0)
        visible = _visible_text(match.group("inner"))
        if destination_already_shown(visible, href, display):
            return match.group(0)
        printed = html.escape(display, quote=False)
        return f"{match.group(0)} &lt;{printed}&gt;"

    return _ANCHOR_RE.sub(_repl, html_text)
