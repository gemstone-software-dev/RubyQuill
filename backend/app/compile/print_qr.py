"""Print-path QR codes for back-matter URL notes."""

from __future__ import annotations

import html
import re
from pathlib import Path

from app.compile.print_links import UrlNote

QR_SIZE_MM = 20
_SAFE_MARKER_RE = re.compile(r"^[a-z]+$")


def qr_filename(marker: str) -> str:
    """Return a workdir SVG name for a URL-note marker."""
    cleaned = str(marker or "").strip().lower()
    if not _SAFE_MARKER_RE.fullmatch(cleaned):
        raise ValueError(f"URL note marker is not a QR filename: {marker!r}")
    return f"qr-{cleaned}.svg"


def qr_payload(href: str) -> str:
    """Return the URI encoded in a print QR code."""
    return html.unescape((href or "").strip())


def write_url_qr_svg(href: str, dest: Path) -> Path | None:
    """Write a standard QR SVG for ``href``. Skip empty payloads."""
    payload = qr_payload(href)
    if not payload:
        return None
    import segno

    dest.parent.mkdir(parents=True, exist_ok=True)
    qr = segno.make_qr(payload, error="L")
    qr.save(
        dest,
        kind="svg",
        border=4,
        dark="#000",
        light="#fff",
        omitsize=True,
    )
    return dest


def write_url_qr_svgs(notes: list[UrlNote], dest_dir: Path) -> dict[str, str]:
    """Write one SVG per note. Return ``{marker: images/qr-….svg}``."""
    hrefs: dict[str, str] = {}
    for note in notes:
        name = qr_filename(note.marker)
        written = write_url_qr_svg(note.href, dest_dir / name)
        if written is None:
            continue
        hrefs[note.marker] = f"images/{name}"
    return hrefs
