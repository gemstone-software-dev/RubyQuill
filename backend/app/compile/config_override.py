"""Apply per-job compile overrides onto a project config dict."""

from __future__ import annotations

from typing import Any

from app.compile.chapter_heading import normalize_chapter_heading_format
from app.compile.docx_settings import (
    normalize_docx_manuscript_font,
    normalize_docx_mode,
    normalize_docx_scene_break,
)
from app.compile.isbns import (
    apply_isbn_patch,
    normalize_isbn_rows,
    resolve_isbn_rows,
    validate_isbn_rows,
    validate_isbn_value,
)
from app.compile.print_settings import compile_print_settings, normalize_print
from app.fs.fonts import EMOJI_EXPORT_MODES

NULLABLE_OVERRIDE_KEYS = frozenset(
    {
        "imprint_logo",
        "cover_image",
        "major_break_ornament",
        "default_chapter_header_image",
    }
)

_FOOTNOTE_PLACEMENTS = frozenset({"bottom-of-page", "end-of-chapter"})
_MARKER_STYLES = frozenset({"ordinal", "symbol", "id"})
_HTML_PROFILES = frozenset({"book", "blog"})


def validate_compile_overrides(overrides: dict[str, Any] | None) -> None:
    """Raise ValueError when a compile override field is invalid."""
    if not overrides:
        return
    if "print" in overrides and overrides["print"] is not None:
        if not isinstance(overrides["print"], dict):
            raise ValueError("print override must be an object")
        normalize_print(overrides["print"], strict=True)
        if "large_print" in overrides["print"] and not isinstance(
            overrides["print"].get("large_print"), bool
        ):
            raise ValueError("print.large_print must be a boolean")
    if "footnote_placement" in overrides and overrides["footnote_placement"] is not None:
        placement = str(overrides["footnote_placement"]).strip()
        if placement not in _FOOTNOTE_PLACEMENTS:
            raise ValueError(
                "footnote_placement must be 'bottom-of-page' or 'end-of-chapter'"
            )
    if (
        "footnote_marker_style" in overrides
        and overrides["footnote_marker_style"] is not None
    ):
        marker = str(overrides["footnote_marker_style"]).strip()
        if marker not in _MARKER_STYLES:
            raise ValueError(
                "footnote_marker_style must be 'ordinal', 'symbol', or 'id'"
            )
    if "html_profile" in overrides and overrides["html_profile"] is not None:
        profile = str(overrides["html_profile"]).strip()
        if profile not in _HTML_PROFILES:
            raise ValueError("html_profile must be 'book' or 'blog'")
    if "emoji_export" in overrides and overrides["emoji_export"] is not None:
        mode = str(overrides["emoji_export"]).strip()
        if mode not in EMOJI_EXPORT_MODES:
            raise ValueError("emoji_export must be 'auto', 'color', or 'mono'")
    if (
        "chapter_heading_format" in overrides
        and overrides["chapter_heading_format"] is not None
    ):
        normalize_chapter_heading_format(
            overrides["chapter_heading_format"], strict=True
        )
    if "export_font_colors" in overrides and overrides["export_font_colors"] is not None:
        if not isinstance(overrides["export_font_colors"], bool):
            raise ValueError("export_font_colors must be a boolean")
    if (
        "figure_caption_numbers" in overrides
        and overrides["figure_caption_numbers"] is not None
    ):
        if not isinstance(overrides["figure_caption_numbers"], bool):
            raise ValueError("figure_caption_numbers must be a boolean")
    if "docx_mode" in overrides and overrides["docx_mode"] is not None:
        normalize_docx_mode(overrides["docx_mode"], strict=True)
    if (
        "docx_manuscript_font" in overrides
        and overrides["docx_manuscript_font"] is not None
    ):
        normalize_docx_manuscript_font(overrides["docx_manuscript_font"], strict=True)
    if "docx_scene_break" in overrides and overrides["docx_scene_break"] is not None:
        normalize_docx_scene_break(overrides["docx_scene_break"], strict=True)
    if "docx_embed_fonts" in overrides and overrides["docx_embed_fonts"] is not None:
        if not isinstance(overrides["docx_embed_fonts"], bool):
            raise ValueError("docx_embed_fonts must be a boolean")
    if "isbns" in overrides and overrides["isbns"] is not None:
        if not isinstance(overrides["isbns"], list):
            raise ValueError("isbns override must be a list")
        validate_isbn_rows(normalize_isbn_rows(overrides["isbns"]))
    elif "isbn" in overrides and overrides["isbn"] is not None:
        validate_isbn_value(overrides.get("isbn"))


def validate_compile_isbn_config(
    config: dict[str, Any],
    overrides: dict[str, Any] | None = None,
) -> None:
    """Raise ValueError when stored or overridden ISBN rows fail checksums."""
    merged = dict(config)
    apply_config_override(merged, overrides)
    validate_isbn_rows(resolve_isbn_rows(merged))


def apply_config_override(
    config: dict[str, Any],
    overrides: dict[str, Any] | None,
) -> dict[str, Any]:
    """Merge job overrides into ``config`` in place and return it."""
    if not overrides:
        return config
    for key, value in overrides.items():
        if key in {"print", "isbn", "isbns"}:
            continue
        if value is not None or key in NULLABLE_OVERRIDE_KEYS:
            config[key] = value
    apply_isbn_patch(config, overrides)
    if "print" in overrides and overrides["print"] is not None:
        merged = dict(normalize_print(config.get("print")))
        if isinstance(overrides["print"], dict):
            merged.update(overrides["print"])
        config["print"] = compile_print_settings(merged)
        if merged.get("large_print") is True:
            config["print"]["large_print"] = True
            config["print"]["scale_type_for_trim"] = False
        else:
            config["print"].pop("large_print", None)
    if "chapter_heading_format" in config:
        config["chapter_heading_format"] = normalize_chapter_heading_format(
            config.get("chapter_heading_format")
        )
    return config
