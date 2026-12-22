"""Print-path display of external hyperlink destinations."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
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
_ROMAN = (
    (1000, "m"),
    (900, "cm"),
    (500, "d"),
    (400, "cd"),
    (100, "c"),
    (90, "xc"),
    (50, "l"),
    (40, "xl"),
    (10, "x"),
    (9, "ix"),
    (5, "v"),
    (4, "iv"),
    (1, "i"),
)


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
    """Return the destination text printed for a real hyperlink."""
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


def alpha_marker(index: int) -> str:
    """1-based spreadsheet-style marker: a … z, aa, ab."""
    n = max(int(index), 1)
    chars: list[str] = []
    while n:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(ord("a") + rem))
    return "".join(reversed(chars))


def roman_marker(index: int) -> str:
    """1-based lowercase roman marker."""
    n = max(int(index), 1)
    parts: list[str] = []
    for value, glyph in _ROMAN:
        while n >= value:
            parts.append(glyph)
            n -= value
    return "".join(parts)


def url_marker_label(style: str, index: int) -> str:
    if str(style or "").strip().lower() == "roman":
        return roman_marker(index)
    return alpha_marker(index)


@dataclass
class UrlNote:
    marker: str
    destination: str
    href: str


@dataclass
class PrintUrlCollector:
    """Assign stable URL-note markers within one collection scope."""

    marker_style: str = "alpha"
    notes: list[UrlNote] = field(default_factory=list)
    _by_destination: dict[str, UrlNote] = field(default_factory=dict)

    def marker_for(self, destination: str, href: str) -> str:
        key = (destination or "").strip()
        existing = self._by_destination.get(key)
        if existing is not None:
            return existing.marker
        marker = url_marker_label(self.marker_style, len(self.notes) + 1)
        note = UrlNote(marker=marker, destination=key, href=href)
        self.notes.append(note)
        self._by_destination[key] = note
        return marker


def html_has_url_notes(html_text: str) -> bool:
    """True when notes mode would emit at least one URL marker."""
    if not html_text or "<a" not in html_text.lower():
        return False
    for match in _ANCHOR_RE.finditer(html_text):
        attrs = _attrs_map(match.group("attrs"))
        if _should_skip(attrs):
            continue
        href = attrs.get("href") or ""
        display = format_print_destination(href)
        if not display:
            continue
        visible = _visible_text(match.group("inner"))
        if destination_already_shown(visible, href, display):
            continue
        return True
    return False


def _last_text_span(inner: str) -> tuple[int, int] | None:
    """Return the last non-empty text node, ignoring tag names."""
    index = 0
    last: tuple[int, int] | None = None
    while index < len(inner):
        if inner[index] == "<":
            end = inner.find(">", index)
            if end < 0:
                break
            index = end + 1
            continue
        start = index
        while index < len(inner) and inner[index] != "<":
            index += 1
        if inner[start:index].strip():
            last = (start, index)
    return last


def _attach_url_marker(inner: str, marker: str) -> str:
    """Wrap the last word so the note marker cannot break away from it."""
    safe = html.escape(marker, quote=True)
    span = _last_text_span(inner)
    if span is None:
        return (
            f'{inner}<span class="rq-url-glue" data-rq-url-marker="{safe}"></span>'
        )
    start, end = span
    text = inner[start:end]
    core = text.rstrip()
    trail = text[len(core) :]
    split = re.search(r"\S+$", core)
    if split is None:
        prefix, word = "", core
    else:
        prefix, word = core[: split.start()], split.group()
    glued = (
        f'{prefix}<span class="rq-url-glue" data-rq-url-marker="{safe}">'
        f"{word}</span>{trail}"
    )
    return inner[:start] + glued + inner[end:]


def rewrite_print_links(
    html_text: str,
    *,
    mode: str = "notes",
    collector: PrintUrlCollector | None = None,
) -> str:
    """Rewrite external links for print: notes, markdown text, or inline URL.

    Footnotes, cross-references, and internal hrefs are left unchanged.
    Call this on print-path copies after xref rewrite; do not mutate shared IR.
    """
    if not html_text or "<a" not in html_text.lower():
        return html_text or ""

    cleaned_mode = str(mode or "notes").strip().lower()
    if cleaned_mode not in {"notes", "markdown", "inline"}:
        cleaned_mode = "notes"
    notes = collector if collector is not None else PrintUrlCollector()

    def _repl(match: re.Match[str]) -> str:
        attrs = _attrs_map(match.group("attrs"))
        if _should_skip(attrs):
            return match.group(0)
        href = attrs.get("href") or ""
        display = format_print_destination(href)
        if not display:
            return match.group(0)
        visible = _visible_text(match.group("inner"))
        already = destination_already_shown(visible, href, display)
        if cleaned_mode == "markdown" or already:
            return match.group(0)
        if cleaned_mode == "inline":
            printed = html.escape(display, quote=False)
            return f"<a{match.group('attrs')}>{printed}</a>"
        marker = notes.marker_for(display, href)
        return (
            f"<a{match.group('attrs')}>"
            f"{_attach_url_marker(match.group('inner'), marker)}</a>"
        )

    return _ANCHOR_RE.sub(_repl, html_text)
