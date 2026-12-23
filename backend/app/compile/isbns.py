"""Normalize, migrate, and format copyright-page ISBN rows."""

from __future__ import annotations

from typing import Any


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
        config["isbns"] = normalize_isbn_rows(patch.get("isbns"))
        config["isbn"] = first_isbn(config["isbns"])
        return
    if "isbn" in patch and patch["isbn"] is not None:
        config["isbn"] = str(patch.get("isbn") or "").strip()
        config["isbns"] = normalize_isbn_rows(None, legacy_isbn=config["isbn"])
