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


_REF_ATTR_RE = re.compile(
    r'\bdata-rq-fn-ref\s*=\s*["\']([^"\']+)["\']',
    re.IGNORECASE,
)
_ASIDE_RE = re.compile(
    r"(<aside\b[^>]*\bdata-rq-fn-id\s*=\s*[\"']([^\"']+)[\"'][^>]*>)"
    r"([\s\S]*?)</aside>",
    re.IGNORECASE,
)
_HREF_FN_RE = re.compile(
    r'(href\s*=\s*["\'])#fn-([^"\']+)(["\'])',
    re.IGNORECASE,
)
_ID_FN_RE = re.compile(
    r'(\bid\s*=\s*["\'])fn-([^"\']+)(["\'])',
    re.IGNORECASE,
)
_FN_ID_ATTR_RE = re.compile(
    r'(\bdata-rq-fn-(?:ref|id)\s*=\s*["\'])([^"\']+)(["\'])',
    re.IGNORECASE,
)
_TAG_RE = re.compile(r"<[^>]+>")


def strip_footnote_container(html: str) -> tuple[str, str]:
    """Return ``(body_without_container, container_inner_or_empty)``."""
    match = _CONTAINER_RE.search(html or "")
    if not match:
        return html or "", ""
    body = (html or "")[: match.start()] + (html or "")[match.end() :]
    return body.rstrip(), match.group(2).strip()


def collect_footnote_ids(html: str) -> set[str]:
    ids: set[str] = set()
    for match in _EXISTING_ID_RE.finditer(html or ""):
        candidate = match.group(1)
        if is_valid_footnote_id(candidate):
            ids.add(candidate)
    return ids


def extract_asides(container_inner: str) -> dict[str, str]:
    """Map footnote id → full ``<aside…>…</aside>`` HTML."""
    out: dict[str, str] = {}
    for match in _ASIDE_RE.finditer(container_inner or ""):
        fn_id = match.group(2)
        out[fn_id] = match.group(0)
    return out


def rename_footnote_ids(html: str, id_map: dict[str, str]) -> str:
    """Rewrite refs, hrefs, aside ids, and data-rq-fn-* for ``id_map``."""
    if not html or not id_map:
        return html

    def map_id(old: str) -> str:
        return id_map.get(old, old)

    def repl_attr(match: re.Match[str]) -> str:
        return f"{match.group(1)}{map_id(match.group(2))}{match.group(3)}"

    out = _FN_ID_ATTR_RE.sub(repl_attr, html)
    out = _HREF_FN_RE.sub(
        lambda m: f"{m.group(1)}#fn-{map_id(m.group(2))}{m.group(3)}", out
    )
    out = _ID_FN_RE.sub(
        lambda m: f"{m.group(1)}fn-{map_id(m.group(2))}{m.group(3)}", out
    )
    return out


def allocate_renames(used: set[str], colliding: set[str]) -> dict[str, str]:
    """Map colliding ids → fresh ids not in ``used`` (mutates ``used``)."""
    mapping: dict[str, str] = {}
    for old in sorted(colliding):
        new_id = next_integer_footnote_id(used)
        used.add(new_id)
        mapping[old] = new_id
    return mapping


def build_footnotes_container(asides: dict[str, str], *, order: list[str] | None = None) -> str:
    if not asides:
        return ""
    keys = order if order is not None else list(asides.keys())
    parts = [asides[k] for k in keys if k in asides]
    for k, aside in asides.items():
        if k not in keys:
            parts.append(aside)
    if not parts:
        return ""
    inner = "\n".join(parts)
    return f'<div class="rq-footnotes" data-rq-footnotes="true">\n{inner}\n</div>'


def refs_in_html(html: str) -> set[str]:
    found: set[str] = set()
    for match in _REF_ATTR_RE.finditer(html or ""):
        found.add(match.group(1))
    return found


def attach_footnotes(body: str, asides: dict[str, str]) -> str:
    """Append footnotes container for asides still referenced in body."""
    needed = {fn_id: aside for fn_id, aside in asides.items() if fn_id in refs_in_html(body)}
    # Keep asides that exist even if only referenced — already filtered.
    # Also drop asides with no remaining refs.
    container = build_footnotes_container(needed, order=list(needed.keys()))
    body = body.rstrip()
    if not container:
        return body
    return f"{body}\n{container}" if body else container


def partition_footnotes_for_split(
    before_html: str,
    after_html: str,
) -> tuple[str, str]:
    """Split bodies already cut; place asides with refs; duplicate if both sides."""
    before_body, before_inner = strip_footnote_container(before_html)
    after_body, after_inner = strip_footnote_container(after_html)
    # Asides may live only on the original (usually before if FE split kept them
    # on one side). Merge all known asides from both halves.
    asides = extract_asides(before_inner)
    asides.update(extract_asides(after_inner))
    before_refs = refs_in_html(before_body)
    after_refs = refs_in_html(after_body)
    before_asides = {
        fn_id: aside
        for fn_id, aside in asides.items()
        if fn_id in before_refs
    }
    after_asides = {
        fn_id: aside
        for fn_id, aside in asides.items()
        if fn_id in after_refs
    }
    return (
        attach_footnotes(before_body, before_asides),
        attach_footnotes(after_body, after_asides),
    )


def combine_footnote_bodies(a_html: str, b_html: str) -> str:
    """Concatenate A+B bodies; rename B footnote ids that clash with A."""
    a_body, a_inner = strip_footnote_container(a_html)
    b_body, b_inner = strip_footnote_container(b_html)
    a_asides = extract_asides(a_inner)
    b_asides = extract_asides(b_inner)
    used = collect_footnote_ids(a_body) | set(a_asides.keys())
    b_ids = collect_footnote_ids(b_body) | set(b_asides.keys())
    colliding = b_ids & used
    id_map = allocate_renames(used, colliding)
    if id_map:
        b_body = rename_footnote_ids(b_body, id_map)
        b_asides = {
            id_map.get(fn_id, fn_id): rename_footnote_ids(aside, id_map)
            for fn_id, aside in b_asides.items()
        }
    merged_asides = {**a_asides, **b_asides}
    combined = (a_body.rstrip() + "\n" + b_body.lstrip()).strip()
    # Keep asides referenced in the combined body
    return attach_footnotes(combined, merged_asides)


def approx_doc_size(html: str) -> int:
    """Rough ProseMirror end offset for annotation remapping (quote reattaches)."""
    body, _ = strip_footnote_container(html or "")
    text = _TAG_RE.sub("", body)
    blocks = len(
        re.findall(
            r"<(?:p|h[1-6]|blockquote|li|hr|div|ul|ol|table|tr|pre)\b",
            body,
            flags=re.I,
        )
    )
    return max(2, blocks * 2 + len(html_lib.unescape(text)))
