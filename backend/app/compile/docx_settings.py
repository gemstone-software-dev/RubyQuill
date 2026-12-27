"""Normalize DOCX compile mode, manuscript font, and scene-break import style."""

from __future__ import annotations

from typing import Any

DOCX_MODES = frozenset({"manuscript", "book_import"})
DOCX_MANUSCRIPT_FONTS = frozenset({"times", "courier"})
DOCX_SCENE_BREAKS = frozenset({"vellum", "atticus"})

DEFAULT_DOCX_MODE = "manuscript"
DEFAULT_DOCX_MANUSCRIPT_FONT = "times"
DEFAULT_DOCX_SCENE_BREAK = "vellum"
DEFAULT_DOCX_EMBED_FONTS = False

_FONT_FACES = {
    "times": "Times New Roman",
    "courier": "Courier New",
}


def _norm_choice(
    raw: Any,
    *,
    allowed: frozenset[str],
    default: str,
    field: str,
    strict: bool,
) -> str:
    if raw is None or raw == "":
        return default
    value = str(raw).strip().lower()
    if value in allowed:
        return value
    if strict:
        raise ValueError(f"{field} must be one of: {', '.join(sorted(allowed))}")
    return default


def normalize_docx_mode(raw: Any, *, strict: bool = False) -> str:
    return _norm_choice(
        raw,
        allowed=DOCX_MODES,
        default=DEFAULT_DOCX_MODE,
        field="docx_mode",
        strict=strict,
    )


def normalize_docx_manuscript_font(raw: Any, *, strict: bool = False) -> str:
    return _norm_choice(
        raw,
        allowed=DOCX_MANUSCRIPT_FONTS,
        default=DEFAULT_DOCX_MANUSCRIPT_FONT,
        field="docx_manuscript_font",
        strict=strict,
    )


def normalize_docx_scene_break(raw: Any, *, strict: bool = False) -> str:
    return _norm_choice(
        raw,
        allowed=DOCX_SCENE_BREAKS,
        default=DEFAULT_DOCX_SCENE_BREAK,
        field="docx_scene_break",
        strict=strict,
    )


def manuscript_body_face(font_id: str) -> str:
    return _FONT_FACES.get(font_id, _FONT_FACES[DEFAULT_DOCX_MANUSCRIPT_FONT])


def normalize_docx_embed_fonts(raw: Any, *, strict: bool = False) -> bool:
    if isinstance(raw, bool):
        return raw
    if raw is None or raw == "":
        return DEFAULT_DOCX_EMBED_FONTS
    if strict:
        raise ValueError("docx_embed_fonts must be a boolean")
    return DEFAULT_DOCX_EMBED_FONTS


def docx_settings_from_config(config: dict[str, Any] | None) -> dict[str, Any]:
    cfg = config or {}
    return {
        "docx_mode": normalize_docx_mode(cfg.get("docx_mode")),
        "docx_manuscript_font": normalize_docx_manuscript_font(
            cfg.get("docx_manuscript_font")
        ),
        "docx_scene_break": normalize_docx_scene_break(cfg.get("docx_scene_break")),
        "docx_embed_fonts": normalize_docx_embed_fonts(cfg.get("docx_embed_fonts")),
    }
