"""Normalize, migrate, format, and checksum-check copyright-page ISBN rows."""

from __future__ import annotations

import re
from typing import Any

_ISBN_PREFIX_RE = re.compile(r"^ISBN(?:-1[03])?:?\s*", re.I)
_NON_ISBN_CHARS_RE = re.compile(r"[\s-]+")


def isbn_number_display(raw: str | None) -> str:
    """Return a single ISBN with an ``ISBN `` prefix when needed."""
    text = str(raw or "").strip()
    if not text:
        return ""
    if text.upper().startswith("ISBN"):
        return text
    return f"ISBN {text}"


def isbn_line(description: str | None, isbn: str | None) -> str:
    """Format one copyright-page ISBN line."""
    number = isbn_number_display(isbn)
    if not number:
        return ""
    label = str(description or "").strip()
    if label:
        return f"{number} ({label})"
    return number


def compact_isbn(raw: str | None) -> str:
    """Return an ISBN with prefix, spaces, and hyphens removed."""
    text = str(raw or "").strip()
    if not text:
        return ""
    text = _ISBN_PREFIX_RE.sub("", text).strip()
    return _NON_ISBN_CHARS_RE.sub("", text).upper()


def isbn10_checksum_ok(compact: str) -> bool:
    """True when ``compact`` is a 10-character ISBN with a valid check digit."""
    if len(compact) != 10:
        return False
    body, check = compact[:9], compact[9]
    if not body.isdigit():
        return False
    if check != "X" and not check.isdigit():
        return False
    total = sum(int(digit) * weight for digit, weight in zip(body, range(10, 1, -1)))
    remainder = (11 - (total % 11)) % 11
    expected = "X" if remainder == 10 else str(remainder)
    return check == expected


def isbn13_checksum_ok(compact: str) -> bool:
    """True when ``compact`` is a 13-digit ISBN with a valid check digit."""
    if len(compact) != 13 or not compact.isdigit():
        return False
    total = sum(
        int(digit) * (1 if index % 2 == 0 else 3)
        for index, digit in enumerate(compact[:12])
    )
    expected = str((10 - (total % 10)) % 10)
    return compact[12] == expected


def isbn_checksum_ok(raw: str | None) -> bool:
    """True when ``raw`` is a checksum-valid ISBN-10 or ISBN-13."""
    compact = compact_isbn(raw)
    if len(compact) == 10:
        return isbn10_checksum_ok(compact)
    if len(compact) == 13:
        return isbn13_checksum_ok(compact)
    return False


def validate_isbn_value(raw: str | None) -> None:
    """Raise ValueError when a filled ISBN fails checksum validation."""
    text = str(raw or "").strip()
    if not text:
        return
    if not isbn_checksum_ok(text):
        raise ValueError(f"Invalid ISBN checksum: {text}")


def validate_isbn_rows(rows: list[dict[str, str]] | None) -> None:
    """Raise ValueError when any filled ISBN row fails checksum validation."""
    for row in rows or []:
        validate_isbn_value(row.get("isbn"))


def normalize_isbn_rows(
    raw: Any,
    *,
    legacy_isbn: Any = None,
    drop_blank: bool = True,
) -> list[dict[str, str]]:
    """Return cleaned ``{description, isbn}`` rows.

    When ``raw`` is not a list, fall back to a legacy ``isbn`` string as one
    blank-description row. Blank ISBN rows are dropped when ``drop_blank``.
    """
    rows: list[dict[str, str]] = []
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            isbn = str(item.get("isbn") or "").strip()
            description = str(item.get("description") or "").strip()
            if drop_blank and not isbn:
                continue
            rows.append({"description": description, "isbn": isbn})
        return rows
    text = str(legacy_isbn or "").strip()
    if text:
        return [{"description": "", "isbn": text}]
    return []


def first_isbn(rows: list[dict[str, str]] | None) -> str:
    """Return the first non-empty ISBN number."""
    for row in rows or []:
        isbn = str(row.get("isbn") or "").strip()
        if isbn:
            return isbn
    return ""


def isbn_display_lines(rows: list[dict[str, str]] | None) -> list[str]:
    """Return formatted copyright lines for rows that have an ISBN."""
    lines: list[str] = []
    for row in rows or []:
        line = isbn_line(row.get("description"), row.get("isbn"))
        if line:
            lines.append(line)
    return lines


def isbns_present(
    rows: list[dict[str, str]] | None = None,
    *,
    legacy_isbn: Any = None,
) -> bool:
    """True when any ISBN number is available."""
    if isbn_display_lines(rows):
        return True
    return bool(str(legacy_isbn or "").strip())


def resolve_isbn_rows(config: dict[str, Any] | None) -> list[dict[str, str]]:
    """Resolve ISBN rows from project or job config."""
    data = config if isinstance(config, dict) else {}
    return normalize_isbn_rows(data.get("isbns"), legacy_isbn=data.get("isbn"))


def sync_isbn_fields(config: dict[str, Any]) -> bool:
    """Migrate ``isbn`` → ``isbns`` and keep ``isbn`` as the first number.

    Returns True when ``config`` changed.
    """
    dirty = False
    had_list = isinstance(config.get("isbns"), list)
    rows = normalize_isbn_rows(
        config.get("isbns") if had_list else None,
        legacy_isbn=None if had_list else config.get("isbn"),
    )
    if config.get("isbns") != rows:
        config["isbns"] = rows
        dirty = True
    first = first_isbn(rows)
    current = config.get("isbn")
    if not isinstance(current, str) or current != first:
        config["isbn"] = first
        dirty = True
    return dirty


def apply_isbn_patch(config: dict[str, Any], patch: dict[str, Any]) -> None:
    """Apply ``isbns`` or legacy ``isbn`` from a PATCH or compile override."""
    if "isbns" in patch and patch["isbns"] is not None:
        rows = normalize_isbn_rows(patch.get("isbns"))
        validate_isbn_rows(rows)
        config["isbns"] = rows
        config["isbn"] = first_isbn(rows)
        return
    if "isbn" in patch and patch["isbn"] is not None:
        config["isbn"] = str(patch.get("isbn") or "").strip()
        validate_isbn_value(config["isbn"])
        config["isbns"] = normalize_isbn_rows(None, legacy_isbn=config["isbn"])
