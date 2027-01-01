"""Print trim catalog and project ``print`` settings."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

TRIM_IDS = (
    "pocket",
    "compact",
    "digest",
    "trade",
    "b_format",
    "a5",
    "royal",
    "custom",
)
INTERIOR_MODES = frozenset({"mono", "color"})
CUSTOM_UNITS = frozenset({"in", "mm"})
FRONT_MATTER_FOLIOS = frozenset({"none", "roman"})
FOLIO_PLACEMENTS = frozenset({"bottom-center", "bottom-outer", "upper-outer"})
URL_MODES = frozenset({"notes", "markdown", "inline"})
URL_MARKER_STYLES = frozenset({"alpha", "roman"})
URL_PLACEMENTS = frozenset({"end-of-chapter", "back-matter"})
TOC_TRACKING_MODES = frozenset({"auto", "leaders", "bands", "none"})

SCREEN_BODY_LINE_HEIGHT = 1.75
DEFAULT_BODY_PT = 12.0
DEFAULT_NOTE_PT = 9.0
NOTE_FLOOR_PT = 8.0
TITLE_PAGE_PT = 22.0
TITLE_AUTHOR_PT = 14.0

LARGE_PRINT_BODY_PT = 18.0
LARGE_PRINT_SUBHEAD_PT = 20.0
LARGE_PRINT_HEADING_PT = 22.0
LARGE_PRINT_LINE_HEIGHT = 1.25
LARGE_PRINT_CHROME_PT = 14.0
LARGE_PRINT_FOLIO_PT = 18.0
LARGE_PRINT_NOTE_PT = 18.0
LARGE_PRINT_MARGIN_Y_IN = 0.75
LARGE_PRINT_SANS = "Atkinson Hyperlegible Next"
LARGE_PRINT_MONO = "Atkinson Hyperlegible Mono"
LARGE_PRINT_HEADING_KEYS = frozenset(
    {"heading_1", "section_title", "chapter_title", "book_title"}
)
LARGE_PRINT_SUBHEAD_KEYS = frozenset(
    {"heading_2", "heading_3", "chapter_subtitle", "book_subtitle"}
)
LARGE_PRINT_MONO_PARAGRAPH_KEYS = frozenset({"typewriter"})
LARGE_PRINT_MONO_CHARACTER_KEYS = frozenset({"code"})
US_LARGE_PRINT_UPGRADES = frozenset({"pocket", "compact", "digest"})
UK_LARGE_PRINT_UPGRADES = frozenset({"b_format", "a5"})
UK_TRIM_IDS = frozenset({"b_format", "a5", "royal"})

# Exact factors from the 12pt / 1.75 screen base. Compile scales current sizes.
TRIM_TYPE_SCALE: dict[str, dict[str, float]] = {
    "pocket": {"factor": 0.80, "line_height": 1.30},
    "compact": {"factor": 0.85, "line_height": 1.35},
    "b_format": {"factor": 0.85, "line_height": 1.35},
    "digest": {"factor": 0.88, "line_height": 1.38},
    "a5": {"factor": 0.88, "line_height": 1.38},
    "trade": {"factor": 0.90, "line_height": 1.40},
    "royal": {"factor": 0.90, "line_height": 1.40},
}

# Paperback dual-upload window used to validate custom sizes.
CUSTOM_MIN_WIDTH_IN = 4.0
CUSTOM_MAX_WIDTH_IN = 8.5
CUSTOM_MIN_HEIGHT_IN = 6.0
CUSTOM_MAX_HEIGHT_IN = 11.69

MM_PER_IN = 25.4
BLEED_IN = 0.125
OUTSIDE_MARGIN_IN = 0.5
DEFAULT_INSIDE_MARGIN_IN = 0.625

# Named sizes: inches are the compile source of truth. UK ids also keep mm.
TRIM_PRESETS: dict[str, dict[str, Any]] = {
    "pocket": {
        "label": '4.25" × 7" — Pocket Paperback',
        "group": "US Standard",
        "width_in": 4.25,
        "height_in": 7.0,
        "width_mm": 108.0,
        "height_mm": 178.0,
    },
    "compact": {
        "label": '5" × 8" — Compact PB / HC (Hardy Boys size)',
        "group": "US Standard",
        "width_in": 5.0,
        "height_in": 8.0,
        "width_mm": 127.0,
        "height_mm": 203.0,
    },
    "digest": {
        "label": '5.5" × 8.5" — Classic Book Club HC / Trade',
        "group": "US Standard",
        "width_in": 5.5,
        "height_in": 8.5,
        "width_mm": 140.0,
        "height_mm": 216.0,
    },
    "trade": {
        "label": '6" × 9" — Modern Trade HC / Large PB',
        "group": "US Standard",
        "width_in": 6.0,
        "height_in": 9.0,
        "width_mm": 152.0,
        "height_mm": 229.0,
    },
    "b_format": {
        "label": '5.06" × 7.81" — B-Format (129 × 198 mm)',
        "group": "UK / International",
        "width_in": 5.06,
        "height_in": 7.81,
        "width_mm": 129.0,
        "height_mm": 198.0,
    },
    "a5": {
        "label": '5.83" × 8.27" — A5 (148 × 210 mm)',
        "group": "UK / International",
        "width_in": 5.83,
        "height_in": 8.27,
        "width_mm": 148.0,
        "height_mm": 210.0,
    },
    "royal": {
        "label": '6.14" × 9.21" — Royal (156 × 234 mm)',
        "group": "UK / International",
        "width_in": 6.14,
        "height_in": 9.21,
        "width_mm": 156.0,
        "height_mm": 234.0,
    },
}

DEFAULT_PRINT: dict[str, Any] = {
    "trim_id": "trade",
    "custom_width": 6.0,
    "custom_height": 9.0,
    "custom_unit": "in",
    "bleed": False,
    "interior": "mono",
    "front_matter_folios": "none",
    "folio_placement": "bottom-center",
    "running_headers": True,
    "chapter_recto": True,
    "even_page_count": True,
    "scale_type_for_trim": True,
    "url_mode": "notes",
    "url_marker_style": "alpha",
    "url_placement": "end-of-chapter",
    "url_qr": False,
    "toc_tracking": "auto",
}


def _as_bool(value: Any, fallback: bool) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return fallback
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "1", "yes", "on"}:
            return True
        if lowered in {"false", "0", "no", "off"}:
            return False
    return fallback


def default_print() -> dict[str, Any]:
    return dict(DEFAULT_PRINT)


def _as_float(value: Any, fallback: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    if number != number:  # NaN
        return fallback
    return number


def custom_size_inches(width: float, height: float, unit: str) -> tuple[float, float]:
    if unit == "mm":
        return width / MM_PER_IN, height / MM_PER_IN
    return width, height


def validate_custom_size(width: float, height: float, unit: str) -> None:
    if unit not in CUSTOM_UNITS:
        raise ValueError("print.custom_unit must be 'in' or 'mm'")
    if width <= 0 or height <= 0:
        raise ValueError("print custom size must be positive")
    width_in, height_in = custom_size_inches(width, height, unit)
    if not (CUSTOM_MIN_WIDTH_IN <= width_in <= CUSTOM_MAX_WIDTH_IN):
        raise ValueError(
            "print custom width must be between 4 and 8.5 inches "
            "(102–216 mm)"
        )
    if not (CUSTOM_MIN_HEIGHT_IN <= height_in <= CUSTOM_MAX_HEIGHT_IN):
        raise ValueError(
            "print custom height must be between 6 and 11.69 inches "
            "(152–297 mm)"
        )


def normalize_print(raw: Any, *, strict: bool = False) -> dict[str, Any]:
    """Return a complete print settings dict.

    ``strict=True`` raises ``ValueError`` on bad PATCH input. Open/migrate
    uses ``strict=False`` and falls back to defaults.
    """
    data = raw if isinstance(raw, dict) else {}
    out = default_print()

    trim_id = str(data.get("trim_id") or out["trim_id"]).strip()
    if trim_id not in TRIM_IDS:
        if strict:
            raise ValueError(f"Unknown print.trim_id: {trim_id}")
        trim_id = out["trim_id"]
    out["trim_id"] = trim_id

    unit = str(data.get("custom_unit") or out["custom_unit"]).strip().lower()
    if unit not in CUSTOM_UNITS:
        if strict:
            raise ValueError("print.custom_unit must be 'in' or 'mm'")
        unit = out["custom_unit"]
    out["custom_unit"] = unit

    out["custom_width"] = _as_float(data.get("custom_width"), out["custom_width"])
    out["custom_height"] = _as_float(
        data.get("custom_height"), out["custom_height"]
    )
    if trim_id == "custom" or strict:
        try:
            validate_custom_size(
                out["custom_width"], out["custom_height"], out["custom_unit"]
            )
        except ValueError:
            if strict and trim_id == "custom":
                raise
            if trim_id == "custom":
                out["custom_width"] = DEFAULT_PRINT["custom_width"]
                out["custom_height"] = DEFAULT_PRINT["custom_height"]
                out["custom_unit"] = DEFAULT_PRINT["custom_unit"]

    interior = str(data.get("interior") or out["interior"]).strip().lower()
    if interior not in INTERIOR_MODES:
        if strict:
            raise ValueError("print.interior must be 'mono' or 'color'")
        interior = out["interior"]
    out["interior"] = interior

    if "bleed" in data:
        out["bleed"] = bool(data.get("bleed"))

    folios = str(data.get("front_matter_folios") or out["front_matter_folios"]).strip().lower()
    if folios not in FRONT_MATTER_FOLIOS:
        if strict:
            raise ValueError("print.front_matter_folios must be 'none' or 'roman'")
        folios = out["front_matter_folios"]
    out["front_matter_folios"] = folios

    placement = str(data.get("folio_placement") or out["folio_placement"]).strip().lower()
    if placement not in FOLIO_PLACEMENTS:
        if strict:
            raise ValueError(
                "print.folio_placement must be 'bottom-center', 'bottom-outer', or 'upper-outer'"
            )
        placement = out["folio_placement"]
    out["folio_placement"] = placement

    for key in (
        "running_headers",
        "chapter_recto",
        "even_page_count",
        "scale_type_for_trim",
        "url_qr",
    ):
        if key in data:
            raw_flag = data.get(key)
            if strict and not isinstance(raw_flag, bool):
                raise ValueError(f"print.{key} must be a boolean")
            out[key] = _as_bool(raw_flag, bool(out[key]))

    url_mode = str(data.get("url_mode") or out["url_mode"]).strip().lower()
    if url_mode not in URL_MODES:
        if strict:
            raise ValueError("print.url_mode must be 'notes', 'markdown', or 'inline'")
        url_mode = out["url_mode"]
    out["url_mode"] = url_mode

    marker = str(data.get("url_marker_style") or out["url_marker_style"]).strip().lower()
    if marker not in URL_MARKER_STYLES:
        if strict:
            raise ValueError("print.url_marker_style must be 'alpha' or 'roman'")
        marker = out["url_marker_style"]
    out["url_marker_style"] = marker

    url_placement = str(data.get("url_placement") or out["url_placement"]).strip().lower()
    if url_placement not in URL_PLACEMENTS:
        if strict:
            raise ValueError(
                "print.url_placement must be 'end-of-chapter' or 'back-matter'"
            )
        url_placement = out["url_placement"]
    out["url_placement"] = url_placement

    toc_tracking = str(data.get("toc_tracking") or out["toc_tracking"]).strip().lower()
    if toc_tracking not in TOC_TRACKING_MODES:
        if strict:
            raise ValueError(
                "print.toc_tracking must be 'auto', 'leaders', 'bands', or 'none'"
            )
        toc_tracking = out["toc_tracking"]
    out["toc_tracking"] = toc_tracking
    return out


def resolve_toc_tracking(print_settings: dict[str, Any] | None) -> str:
    """Resolve Contents tracking for one print job.

    ``auto`` uses leader dots on black-and-white interiors and alternate-row
    bands on color interiors. Explicit ``leaders``, ``bands``, or ``none``
    win over the interior color.
    """
    settings = normalize_print(print_settings)
    mode = str(settings["toc_tracking"])
    if mode != "auto":
        return mode
    return "bands" if settings["interior"] == "color" else "leaders"


def kdp_gutter_inches(page_count: int) -> float:
    """KDP inside gutter by page-count band."""
    count = max(int(page_count or 0), 0)
    if count >= 701:
        return 0.875
    if count >= 501:
        return 0.750
    if count >= 301:
        return 0.625
    if count >= 151:
        return 0.500
    return 0.375


def inside_margin_inches(page_count: int) -> float:
    """Dual-upload inside margin: max(IngramSpark floor, KDP gutter)."""
    return max(DEFAULT_INSIDE_MARGIN_IN, kdp_gutter_inches(page_count))


def page_geometry(
    print_settings: dict[str, Any] | None,
    *,
    page_count: int = 0,
) -> dict[str, float | bool]:
    """Return Typst page size and margins in inches."""
    large_print = print_large_print_enabled(print_settings)
    settings = normalize_print(print_settings)
    trim_w, trim_h = trim_size_inches(settings)
    bleed = bool(settings.get("bleed"))
    extra = BLEED_IN if bleed else 0.0
    inside = inside_margin_inches(page_count)
    outside = OUTSIDE_MARGIN_IN + extra
    margin_y = LARGE_PRINT_MARGIN_Y_IN if large_print else OUTSIDE_MARGIN_IN
    top = margin_y + extra
    bottom = margin_y + extra
    return {
        "trim_width": trim_w,
        "trim_height": trim_h,
        "width": trim_w + extra,
        "height": trim_h + (2 * extra),
        "inside": inside,
        "outside": outside,
        "top": top,
        "bottom": bottom,
        "bleed": bleed,
    }


def trim_size_inches(print_settings: dict[str, Any] | None) -> tuple[float, float]:
    settings = normalize_print(print_settings)
    trim_id = settings["trim_id"]
    if trim_id == "custom":
        return custom_size_inches(
            float(settings["custom_width"]),
            float(settings["custom_height"]),
            str(settings["custom_unit"]),
        )
    preset = TRIM_PRESETS[trim_id]
    return float(preset["width_in"]), float(preset["height_in"])


def nearest_trim_id_for_width(width_in: float) -> str:
    """Return the named trim whose width is closest to ``width_in``."""
    best_id = "trade"
    best_delta: float | None = None
    for trim_id, preset in TRIM_PRESETS.items():
        delta = abs(float(preset["width_in"]) - float(width_in))
        if best_delta is None or delta < best_delta:
            best_id = trim_id
            best_delta = delta
    return best_id


def format_pt(value: float) -> str:
    rounded = round(float(value), 2)
    if abs(rounded - round(rounded)) < 1e-9:
        return str(int(round(rounded)))
    return f"{rounded:.2f}".rstrip("0").rstrip(".")


def scale_pt(size: float, factor: float) -> float:
    return round(float(size) * float(factor), 2)


def print_large_print_enabled(print_settings: dict[str, Any] | None) -> bool:
    """True when a compile job asked for the large-print overlay."""
    if not isinstance(print_settings, dict):
        return False
    return print_settings.get("large_print") is True


def compile_print_settings(raw: Any) -> dict[str, Any]:
    """Normalize print settings for one compile job, keeping ``large_print``."""
    out = normalize_print(raw)
    if print_large_print_enabled(raw if isinstance(raw, dict) else None):
        out["large_print"] = True
        out["scale_type_for_trim"] = False
    return out


def upgrade_trim_for_large_print(print_settings: dict[str, Any] | None) -> dict[str, Any]:
    """Raise a too-small trim for a large-print job. Compile does not apply this.

    The Compile Print dialog upgrades trim so the author can still edit it.
    PDF compile honors the trim on the job.
    """
    settings = normalize_print(print_settings)
    trim_id = str(settings["trim_id"])
    if trim_id == "custom":
        width_in, height_in = trim_size_inches(settings)
        if width_in >= 6.0 and height_in >= 9.0:
            return settings
        nearest = nearest_trim_id_for_width(width_in)
        settings["trim_id"] = "royal" if nearest in UK_TRIM_IDS else "trade"
        return settings
    if trim_id in US_LARGE_PRINT_UPGRADES:
        settings["trim_id"] = "trade"
        return settings
    if trim_id in UK_LARGE_PRINT_UPGRADES:
        settings["trim_id"] = "royal"
        return settings
    return settings


def large_print_trim_note(
    before: dict[str, Any] | None, after: dict[str, Any] | None
) -> str | None:
    """Note shown when the large-print dialog upgrades trim."""
    start = normalize_print(before)
    end = normalize_print(after)
    if (
        start["trim_id"] == end["trim_id"]
        and start["custom_width"] == end["custom_width"]
        and start["custom_height"] == end["custom_height"]
        and start["custom_unit"] == end["custom_unit"]
    ):
        return None
    if end["trim_id"] == "royal":
        return "Trim size has been changed to royal. Adjust if desired."
    return "Trim size has been changed to 6×9. Adjust if desired."


def apply_large_print_styles(
    custom_styles: dict[str, Any] | None,
) -> dict[str, Any]:
    """Deep-copy styles and apply the APH large-print overlay."""
    # ``app.fs`` imports this module for its print defaults.
    from app.fs.styles import with_paragraph_gap

    source = custom_styles if isinstance(custom_styles, dict) else {}
    # The indent goes away below, so a gap has to separate paragraphs.
    out = deepcopy(with_paragraph_gap(source))
    paragraphs = out.setdefault("paragraph", {})
    if not isinstance(paragraphs, dict):
        paragraphs = {}
        out["paragraph"] = paragraphs
    for key, style in list(paragraphs.items()):
        if not isinstance(style, dict):
            continue
        attrs = style.get("attrs")
        if not isinstance(attrs, dict):
            attrs = {}
            style["attrs"] = attrs
        if key in LARGE_PRINT_HEADING_KEYS:
            attrs["font_size_pt"] = LARGE_PRINT_HEADING_PT
        elif key in LARGE_PRINT_SUBHEAD_KEYS:
            attrs["font_size_pt"] = LARGE_PRINT_SUBHEAD_PT
        else:
            attrs["font_size_pt"] = LARGE_PRINT_BODY_PT
        attrs["font_family"] = (
            LARGE_PRINT_MONO
            if key in LARGE_PRINT_MONO_PARAGRAPH_KEYS
            else LARGE_PRINT_SANS
        )
        leading = attrs.get("line_height")
        if key == "normal" or (
            isinstance(leading, (int, float))
            and abs(float(leading) - SCREEN_BODY_LINE_HEIGHT) < 0.001
        ):
            attrs["line_height"] = LARGE_PRINT_LINE_HEIGHT
        attrs["first_line_indent_em"] = 0
        attrs.pop("small_caps", None)
        attrs.pop("italic", None)
    characters = out.setdefault("character", {})
    if not isinstance(characters, dict):
        characters = {}
        out["character"] = characters
    for key, style in list(characters.items()):
        if not isinstance(style, dict):
            continue
        attrs = style.get("attrs")
        if not isinstance(attrs, dict):
            attrs = {}
            style["attrs"] = attrs
        if key in LARGE_PRINT_MONO_CHARACTER_KEYS:
            attrs["font_family"] = LARGE_PRINT_MONO
            attrs["font_size_pt"] = LARGE_PRINT_BODY_PT
        elif attrs.get("font_family"):
            attrs["font_family"] = LARGE_PRINT_SANS
        attrs.pop("small_caps", None)
        if attrs.pop("italic", None) is True and attrs.get("underline") is not True:
            attrs["underline"] = True
    return out


def print_type_scale(print_settings: dict[str, Any] | None) -> dict[str, Any]:
    """Return the trim type-scale transform for a print job."""
    settings = normalize_print(print_settings)
    enabled = bool(settings.get("scale_type_for_trim", True))
    if print_large_print_enabled(print_settings):
        enabled = False
    trim_id = str(settings["trim_id"])
    if trim_id == "custom":
        width_in, _height_in = trim_size_inches(settings)
        trim_id = nearest_trim_id_for_width(width_in)
    spec = TRIM_TYPE_SCALE[trim_id]
    if not enabled:
        return {
            "enabled": False,
            "trim_id": trim_id,
            "factor": 1.0,
            "line_height": None,
        }
    return {
        "enabled": True,
        "trim_id": trim_id,
        "factor": float(spec["factor"]),
        "line_height": float(spec["line_height"]),
    }


def chrome_note_pt(body_pt: float, factor: float, *, enabled: bool) -> float:
    """Scale footnote / folio type, keeping an 8pt floor when possible."""
    if not enabled:
        return DEFAULT_NOTE_PT
    scaled = max(NOTE_FLOOR_PT, scale_pt(DEFAULT_NOTE_PT, factor))
    body = float(body_pt)
    if body <= NOTE_FLOOR_PT:
        return min(scaled, body) if body > 0 else scaled
    if scaled >= body:
        return max(NOTE_FLOOR_PT, round(body - 0.5, 2))
    return scaled


def scale_print_styles(
    custom_styles: dict[str, Any] | None,
    print_settings: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Deep-copy and scale print styles for one PDF job."""
    scale = print_type_scale(print_settings)
    if not scale["enabled"] or not isinstance(custom_styles, dict):
        return custom_styles
    out = deepcopy(custom_styles)
    factor = float(scale["factor"])
    target_leading = float(scale["line_height"])
    for group_name in ("paragraph", "character"):
        group = out.get(group_name)
        if not isinstance(group, dict):
            continue
        for style in group.values():
            if not isinstance(style, dict):
                continue
            attrs = style.get("attrs")
            if not isinstance(attrs, dict):
                continue
            size = attrs.get("font_size_pt")
            if isinstance(size, (int, float)):
                attrs["font_size_pt"] = scale_pt(float(size), factor)
            leading = attrs.get("line_height")
            if (
                isinstance(leading, (int, float))
                and abs(float(leading) - SCREEN_BODY_LINE_HEIGHT) < 0.001
            ):
                attrs["line_height"] = target_leading
    return out


def print_type_metrics(
    custom_styles: dict[str, Any] | None,
    print_settings: dict[str, Any] | None,
) -> dict[str, float]:
    """Body, leading, chrome, note, and title sizes for Typst preamble."""
    scale = print_type_scale(print_settings)
    enabled = bool(scale["enabled"])
    factor = float(scale["factor"])
    if print_large_print_enabled(print_settings):
        return {
            "body_pt": LARGE_PRINT_BODY_PT,
            "line_height": LARGE_PRINT_LINE_HEIGHT,
            "leading_em": LARGE_PRINT_LINE_HEIGHT - 1.0,
            "chrome_pt": LARGE_PRINT_CHROME_PT,
            "folio_pt": LARGE_PRINT_FOLIO_PT,
            "note_pt": LARGE_PRINT_NOTE_PT,
            "title_pt": LARGE_PRINT_HEADING_PT,
            "author_pt": LARGE_PRINT_BODY_PT,
            "factor": 1.0,
        }
    if not enabled:
        return {
            "body_pt": DEFAULT_BODY_PT,
            "line_height": SCREEN_BODY_LINE_HEIGHT,
            "leading_em": SCREEN_BODY_LINE_HEIGHT - 1.0,
            "chrome_pt": DEFAULT_NOTE_PT,
            "folio_pt": DEFAULT_NOTE_PT,
            "note_pt": DEFAULT_NOTE_PT,
            "title_pt": TITLE_PAGE_PT,
            "author_pt": TITLE_AUTHOR_PT,
            "factor": 1.0,
        }
    normal = ((custom_styles or {}).get("paragraph") or {}).get("normal") or {}
    attrs = normal.get("attrs") if isinstance(normal, dict) else None
    body_pt = scale_pt(DEFAULT_BODY_PT, factor)
    line_height = float(scale["line_height"])
    if isinstance(attrs, dict):
        size = attrs.get("font_size_pt")
        if isinstance(size, (int, float)):
            body_pt = float(size)
        leading = attrs.get("line_height")
        if isinstance(leading, (int, float)):
            line_height = float(leading)
    chrome_pt = chrome_note_pt(body_pt, factor, enabled=True)
    return {
        "body_pt": body_pt,
        "line_height": line_height,
        "leading_em": max(line_height - 1.0, 0.0),
        "chrome_pt": chrome_pt,
        "folio_pt": chrome_pt,
        "note_pt": chrome_pt,
        "title_pt": scale_pt(TITLE_PAGE_PT, factor),
        "author_pt": scale_pt(TITLE_AUTHOR_PT, factor),
        "factor": factor,
    }
