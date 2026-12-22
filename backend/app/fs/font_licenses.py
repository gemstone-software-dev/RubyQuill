"""Canonical OFL / Apache-2 / UFL ids and classification helpers."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

LICENSE_OFL = "OFL-1.1"
LICENSE_APACHE = "Apache-2.0"
LICENSE_UFL = "UFL-1.0"
LICENSE_UNKNOWN = "unknown"

KNOWN_LICENSES = frozenset({LICENSE_OFL, LICENSE_APACHE, LICENSE_UFL})

GOOGLE_TREE_TO_LICENSE: dict[str, str] = {
    "ofl": LICENSE_OFL,
    "apache": LICENSE_APACHE,
    "ufl": LICENSE_UFL,
}

LICENSE_FILENAMES: dict[str, str] = {
    LICENSE_OFL: "OFL-1.1.txt",
    LICENSE_APACHE: "Apache-2.0.txt",
    LICENSE_UFL: "UFL-1.0.txt",
}


def license_from_google_tree(license_dir: str) -> str:
    return GOOGLE_TREE_TO_LICENSE.get(license_dir.lower(), LICENSE_UNKNOWN)


def classify_license_text(text: str) -> str:
    """Classify license body text as OFL, Apache-2, UFL, or unknown."""
    lower = (text or "").lower()
    if "sil open font license" in lower or (
        "open font license" in lower and "1.1" in lower
    ):
        return LICENSE_OFL
    if "ubuntu font licence" in lower or "ubuntu font license" in lower:
        return LICENSE_UFL
    if "apache license" in lower and "version 2.0" in lower:
        return LICENSE_APACHE
    if "apache license" in lower and "2.0" in lower:
        return LICENSE_APACHE
    return LICENSE_UNKNOWN


def classify_from_name_table(font_bytes: bytes) -> str:
    """Read nameID 13/14 from a font and classify."""
    try:
        from fontTools.ttLib import TTFont

        font = TTFont(BytesIO(font_bytes))
        try:
            parts: list[str] = []
            if "name" not in font:
                return LICENSE_UNKNOWN
            for rec in font["name"].names:
                if rec.nameID in (13, 14):
                    try:
                        parts.append(rec.toUnicode())
                    except Exception:
                        continue
            return classify_license_text("\n".join(parts))
        finally:
            font.close()
    except Exception:
        return LICENSE_UNKNOWN


def classify_upload(
    *,
    license_text: str | None = None,
    font_blobs: list[bytes] | None = None,
) -> str:
    """Prefer uploaded license text, then name-table fields from font blobs."""
    if license_text and license_text.strip():
        found = classify_license_text(license_text)
        if found != LICENSE_UNKNOWN:
            return found
    for blob in font_blobs or []:
        found = classify_from_name_table(blob)
        if found != LICENSE_UNKNOWN:
            return found
    if license_text and license_text.strip():
        return classify_license_text(license_text)
    return LICENSE_UNKNOWN


def canonical_license_path(license_id: str, core_fonts_root: Path) -> Path | None:
    name = LICENSE_FILENAMES.get(license_id)
    if not name:
        return None
    path = core_fonts_root / name
    return path if path.is_file() else None


def normalize_license_id(value: Any) -> str:
    text = str(value or "").strip()
    if text in KNOWN_LICENSES:
        return text
    return LICENSE_UNKNOWN


def collect_font_license_warnings(
    *,
    custom_styles: dict[str, Any] | None,
    project_fonts: list[dict[str, Any]] | None,
) -> list[str]:
    """Warn when used manuscript faces are uploaded or license-unknown."""
    from app.compile.css_export import collect_used_font_families

    families = collect_used_font_families(custom_styles)
    if not families:
        families = {"Source Serif 4"}
    by_family = {
        str(f.get("family") or "").strip().lower(): f
        for f in (project_fonts or [])
        if isinstance(f, dict)
    }
    warnings: list[str] = []
    for family in sorted(families):
        entry = by_family.get(family.lower())
        if not entry:
            continue
        source = str(entry.get("source") or "")
        lic = normalize_license_id(entry.get("license"))
        if source == "upload":
            warnings.append(
                f"Uploaded font '{family}' is used in styles; confirm you have "
                "rights to embed and distribute it for ebook, print, and web."
            )
        elif lic == LICENSE_UNKNOWN:
            warnings.append(
                f"Font '{family}' has an unknown license; confirm redistribution "
                "rights before publishing."
            )
    return warnings
