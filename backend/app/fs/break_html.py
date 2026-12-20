"""Parse and rewrite in-scene ``<hr data-rq-break>`` markers."""

from __future__ import annotations

import re
from typing import Any

_HR_RE = re.compile(
    r"<hr\b([^>]*)/?>",
    re.IGNORECASE,
)
_KIND_RE = re.compile(
    r"""\bdata-rq-break\s*=\s*["']([^"']+)["']""",
    re.IGNORECASE,
)
_NONE_RE = re.compile(
    r"""(\bdata-rq-break\s*=\s*["'])none(["'])""",
    re.IGNORECASE,
)


def rewrite_none_to_spacer(html: str) -> str:
    """Rewrite legacy ``none`` break markers to ``spacer``."""
    if not html or "data-rq-break" not in html:
        return html
    return _NONE_RE.sub(r"\1spacer\2", html)


def break_kind(attrs: str) -> str | None:
    match = _KIND_RE.search(attrs or "")
    if not match:
        return None
    kind = match.group(1).strip().lower()
    if kind == "none":
        return "spacer"
    return kind


def iter_breaks(html: str) -> list[tuple[int, int, str]]:
    """Return ``(start, end, kind)`` for each ``hr[data-rq-break]``."""
    found: list[tuple[int, int, str]] = []
    for match in _HR_RE.finditer(html or ""):
        kind = break_kind(match.group(1))
        if kind:
            found.append((match.start(), match.end(), kind))
    return found


def split_on_structural_breaks(html: str) -> list[dict[str, Any]]:
    """Split body HTML on minor/major breaks.

    Spacers and page breaks stay inside slices. Leading, trailing, and doubled
    structural breaks are dropped. Each item is ``{html, break_after}`` where
    ``break_after`` is ``None``, ``"minor"``, or ``"major"``.
    """
    body = html or ""
    markers = [
        (start, end, kind)
        for start, end, kind in iter_breaks(body)
        if kind in ("minor", "major")
    ]
    if not markers:
        cleaned = rewrite_none_to_spacer(body).strip()
        return [{"html": cleaned, "break_after": None}] if cleaned else []

    slices: list[dict[str, Any]] = []
    cursor = 0
    pending_break: str | None = None
    for start, end, kind in markers:
        chunk = rewrite_none_to_spacer(body[cursor:start]).strip()
        if chunk:
            if slices and pending_break:
                slices[-1]["break_after"] = pending_break
            slices.append({"html": chunk, "break_after": None})
            pending_break = kind
        elif slices:
            # Doubled / trailing structural break: keep the stronger kind.
            if kind == "major" or pending_break != "major":
                pending_break = kind if pending_break != "major" else "major"
        cursor = end
    tail = rewrite_none_to_spacer(body[cursor:]).strip()
    if tail:
        if slices and pending_break:
            slices[-1]["break_after"] = pending_break
        slices.append({"html": tail, "break_after": None})
    elif slices and pending_break == "major":
        # Trailing major with no following prose is dropped.
        pass
    return slices
