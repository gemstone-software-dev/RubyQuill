"""Project-level chapter heading format for compile."""

from __future__ import annotations

from typing import Any

CHAPTER_HEADING_FORMATS = frozenset(
    {
        "bare-number",
        "chapter-number",
        "title",
        "chapter-number-title",
    }
)
DEFAULT_CHAPTER_HEADING_FORMAT = "chapter-number-title"

# Legacy per-chapter number_display values, plus the project format ids.
_FORMAT_ALIASES = {
    "bare-number": "bare-number",
    "chapter-number": "chapter-number",
    "number": "chapter-number",
    "title": "title",
    "chapter-number-title": "chapter-number-title",
    "both": "chapter-number-title",
}


def normalize_chapter_heading_format(
    raw: Any, *, strict: bool = False
) -> str:
    """Return a canonical chapter heading format id."""
    key = str(raw or "").strip().lower()
    mapped = _FORMAT_ALIASES.get(key)
    if mapped:
        return mapped
    if strict:
        raise ValueError(
            "chapter_heading_format must be one of: "
            + ", ".join(sorted(CHAPTER_HEADING_FORMATS))
        )
    return DEFAULT_CHAPTER_HEADING_FORMAT
