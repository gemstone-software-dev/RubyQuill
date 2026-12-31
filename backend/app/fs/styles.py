"""Default custom_styles seed and migration for rq.project_config.json."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

# Compile chrome styles: editable in Styles panel, never in the toolbar.
HIDDEN_PARA_STYLE_IDS: frozenset[str] = frozenset(
    {
        "section_title",
        "chapter_title",
        "chapter_subtitle",
        "epigraph",
        "epigraph_author",
        "book_title",
        "book_subtitle",
        "book_author",
    }
)


def _para(
    name: str,
    *,
    key: str,
    builtin: bool = True,
    hidden: bool = False,
    font_family: str | None = "Source Serif 4",
    font_size_pt: float | None = 12,
    font_weight: int | None = None,
    italic: bool | None = None,
    underline: bool | None = None,
    small_caps: bool | None = None,
    line_height: float | None = 1.75,
    space_before_em: float | None = 0,
    space_after_em: float | None = 0.85,
    align: str | None = "left",
    indent_em: float | None = 0,
    first_line_indent_em: float | None = 0,
    based_on: str | None = None,
    next_style: str | None = "normal",
    docx_style: str | None = None,
    css_class: str | None = None,
    html_tag: str = "p",
) -> dict[str, Any]:
    """Build a paragraph style. ``None`` attrs are omitted (inherit)."""
    attrs: dict[str, Any] = {}
    if font_family is not None:
        attrs["font_family"] = font_family
    if font_size_pt is not None:
        attrs["font_size_pt"] = font_size_pt
    if font_weight is not None:
        attrs["font_weight"] = font_weight
    if italic is True:
        attrs["italic"] = True
    if underline is True:
        attrs["underline"] = True
    if small_caps is True:
        attrs["small_caps"] = True
    if line_height is not None:
        attrs["line_height"] = line_height
    if space_before_em is not None:
        attrs["space_before_em"] = space_before_em
    if space_after_em is not None:
        attrs["space_after_em"] = space_after_em
    if align is not None:
        attrs["align"] = align
    if indent_em is not None:
        attrs["indent_em"] = indent_em
    if first_line_indent_em is not None:
        attrs["first_line_indent_em"] = first_line_indent_em
    style: dict[str, Any] = {
        "name": name,
        "builtin": builtin,
        "based_on": based_on,
        "next_style": next_style,
        "attrs": attrs,
        "export": {
            "docx_style": docx_style or name,
            "css_class": css_class or f"rq-{key}",
            "html_tag": html_tag,
        },
    }
    if hidden:
        style["hidden"] = True
    return style


def _char(
    name: str,
    *,
    key: str,
    italic: bool | None = None,
    font_weight: int | None = None,
    underline: bool | None = None,
    small_caps: bool | None = None,
    font_family: str | None = None,
    html_tag: str = "span",
    css_class: str | None = None,
    docx_style: str | None = None,
) -> dict[str, Any]:
    """Character style with sparse attrs (only explicit overrides)."""
    attrs: dict[str, Any] = {}
    if font_family is not None:
        attrs["font_family"] = font_family
    if font_weight is not None:
        attrs["font_weight"] = font_weight
    if italic is True:
        attrs["italic"] = True
    if underline is True:
        attrs["underline"] = True
    if small_caps is True:
        attrs["small_caps"] = True
    return {
        "name": name,
        "builtin": True,
        "based_on": None,
        "next_style": None,
        "attrs": attrs,
        "export": {
            "docx_style": docx_style or name,
            "css_class": css_class or f"rq-char-{key}",
            "html_tag": html_tag,
        },
    }


def default_custom_styles() -> dict[str, Any]:
    return {
        "paragraph": {
            # Normal: manuscript base, but no font_weight/italic/underline
            # so TipTap Bold/Italic marks can cascade.
            "normal": _para(
                "Normal",
                key="normal",
                first_line_indent_em=1.5,
                space_after_em=0,
                next_style="normal",
            ),
            "heading_1": _para(
                "Heading 1",
                key="heading_1",
                font_size_pt=22,
                font_weight=600,
                space_before_em=1.2,
                space_after_em=0.6,
                line_height=1.3,
                first_line_indent_em=0,
                next_style="normal",
                html_tag="h1",
                docx_style="Heading 1",
            ),
            "heading_2": _para(
                "Heading 2",
                key="heading_2",
                font_size_pt=18,
                font_weight=600,
                space_before_em=1.0,
                space_after_em=0.5,
                line_height=1.35,
                first_line_indent_em=0,
                next_style="normal",
                html_tag="h2",
                docx_style="Heading 2",
            ),
            "heading_3": _para(
                "Heading 3",
                key="heading_3",
                font_size_pt=14,
                font_weight=600,
                space_before_em=0.85,
                space_after_em=0.4,
                line_height=1.4,
                first_line_indent_em=0,
                next_style="normal",
                html_tag="h3",
                docx_style="Heading 3",
            ),
            "block_quote": _para(
                "Block Quote",
                key="block_quote",
                italic=True,
                indent_em=1.5,
                first_line_indent_em=0,
                space_before_em=0.75,
                space_after_em=0.75,
                next_style="normal",
                html_tag="blockquote",
                docx_style="Quote",
            ),
            "typewriter": _para(
                "Typewriter",
                key="typewriter",
                font_family="Courier Prime",
                font_size_pt=11,
                line_height=1.35,
                space_before_em=0.75,
                space_after_em=0.75,
                first_line_indent_em=0,
                next_style="normal",
                html_tag="pre",
                css_class="rq-typewriter",
                docx_style="Typewriter",
            ),
            # Compile chrome — Style editor only (hidden from toolbar).
            "section_title": _para(
                "Section Title",
                key="section_title",
                hidden=True,
                based_on="normal",
                next_style=None,
                font_size_pt=21,
                font_weight=600,
                line_height=1.3,
                space_before_em=0,
                space_after_em=0,
                align="center",
                first_line_indent_em=0,
                html_tag="h1",
                css_class="rq-section-title",
                docx_style="Section Title",
            ),
            "chapter_title": _para(
                "Chapter Title",
                key="chapter_title",
                hidden=True,
                based_on="normal",
                next_style=None,
                font_size_pt=21,
                font_weight=600,
                line_height=1.3,
                space_before_em=0,
                space_after_em=0,
                align="center",
                first_line_indent_em=0,
                html_tag="h1",
                css_class="rq-chapter-title",
                docx_style="Chapter Title",
            ),
            "chapter_subtitle": _para(
                "Subtitle",
                key="chapter_subtitle",
                hidden=True,
                based_on="normal",
                next_style=None,
                font_size_pt=14,
                font_weight=400,
                italic=True,
                line_height=1.4,
                space_before_em=0.5,
                space_after_em=0,
                align="center",
                first_line_indent_em=0,
                html_tag="p",
                css_class="rq-chapter-subtitle",
                docx_style="Subtitle",
            ),
            "epigraph": _para(
                "Epigraph",
                key="epigraph",
                hidden=True,
                based_on="normal",
                next_style=None,
                font_size_pt=12,
                italic=True,
                line_height=1.5,
                space_before_em=1.25,
                space_after_em=0,
                align="center",
                first_line_indent_em=0,
                html_tag="blockquote",
                css_class="rq-chapter-epigraph",
                docx_style="Epigraph",
            ),
            "epigraph_author": _para(
                "Epigraph Author",
                key="epigraph_author",
                hidden=True,
                based_on="normal",
                next_style=None,
                font_size_pt=11,
                line_height=1.4,
                space_before_em=0.5,
                space_after_em=0,
                align="center",
                first_line_indent_em=0,
                html_tag="footer",
                css_class="rq-chapter-epigraph-author",
                docx_style="Epigraph Author",
            ),
            "book_title": _para(
                "Book Title",
                key="book_title",
                hidden=True,
                based_on="normal",
                next_style=None,
                font_size_pt=22,
                font_weight=600,
                line_height=1.25,
                space_before_em=0,
                space_after_em=0,
                align="center",
                first_line_indent_em=0,
                html_tag="h1",
                css_class="rq-book-title",
                docx_style="Book Title",
            ),
            "book_subtitle": _para(
                "Book Subtitle",
                key="book_subtitle",
                hidden=True,
                based_on="normal",
                next_style=None,
                font_size_pt=14,
                italic=True,
                line_height=1.4,
                space_before_em=0.5,
                space_after_em=0,
                align="center",
                first_line_indent_em=0,
                html_tag="p",
                css_class="rq-book-subtitle",
                docx_style="Book Subtitle",
            ),
            "book_author": _para(
                "Book Author",
                key="book_author",
                hidden=True,
                based_on="normal",
                next_style=None,
                font_size_pt=14,
                line_height=1.4,
                space_before_em=0.75,
                space_after_em=0,
                align="center",
                first_line_indent_em=0,
                html_tag="p",
                css_class="rq-book-author",
                docx_style="Book Author",
            ),
        },
        "character": {
            "emphasis": _char("Emphasis", key="emphasis", italic=True),
            "strong_emphasis": _char(
                "Strong Emphasis", key="strong_emphasis", font_weight=700
            ),
            "code": _char(
                "Code",
                key="code",
                font_family="Courier Prime",
                html_tag="code",
                css_class="rq-char-code",
                docx_style="Code",
            ),
        },
    }


# Paragraph separation: indent and gap follow ``based_on`` in every output.
SEPARATION_ATTRS: tuple[str, ...] = (
    "first_line_indent_em",
    "space_before_em",
    "space_after_em",
)
DEFAULT_PARAGRAPH_GAP_EM = 0.85


def resolve_style_attrs(
    custom_styles: dict[str, Any] | None,
    kind: str,
    style_id: str,
) -> dict[str, Any]:
    """Walk ``based_on`` and merge sparse attrs, child winning."""
    bucket = (custom_styles or {}).get(kind) or {}
    if not isinstance(bucket, dict):
        return {}
    chain: list[dict[str, Any]] = []
    seen: set[str] = set()
    current = style_id
    while current and current not in seen:
        seen.add(current)
        style = bucket.get(current)
        if not isinstance(style, dict):
            break
        chain.append(style)
        based = style.get("based_on")
        current = based if isinstance(based, str) else ""
    merged: dict[str, Any] = {}
    for style in reversed(chain):
        attrs = style.get("attrs")
        if isinstance(attrs, dict):
            merged.update(attrs)
    return merged


def paragraph_attrs(
    custom_styles: dict[str, Any] | None, style_id: str
) -> dict[str, Any]:
    """A paragraph style's own attrs plus the indent and gap it inherits."""
    bucket = (custom_styles or {}).get("paragraph") or {}
    style = bucket.get(style_id) if isinstance(bucket, dict) else None
    own = style.get("attrs") if isinstance(style, dict) else None
    attrs = dict(own) if isinstance(own, dict) else {}
    resolved = resolve_style_attrs(custom_styles, "paragraph", style_id)
    for key in SEPARATION_ATTRS:
        if attrs.get(key) is None and resolved.get(key) is not None:
            attrs[key] = resolved[key]
    return attrs


def has_paragraph_gap(attrs: dict[str, Any]) -> bool:
    """True when the style puts space before or after its paragraphs."""
    return any(
        isinstance(attrs.get(key), (int, float)) and attrs[key] > 0
        for key in ("space_before_em", "space_after_em")
    )


def with_paragraph_gap(
    custom_styles: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Styles whose Normal separates paragraphs with a gap instead of an indent.

    Returns the input unchanged when Normal already has a gap.
    """
    normal = paragraph_attrs(custom_styles, "normal")
    if "space_after_em" not in normal or has_paragraph_gap(normal):
        return custom_styles
    out = deepcopy(custom_styles or {})
    attrs = out["paragraph"]["normal"]["attrs"]
    attrs["first_line_indent_em"] = 0
    attrs["space_after_em"] = DEFAULT_PARAGRAPH_GAP_EM
    return out


def migrate_custom_styles(existing: Any) -> dict[str, Any]:
    """Merge missing built-in styles into an existing custom_styles object."""
    defaults = default_custom_styles()
    if not isinstance(existing, dict) or not existing:
        return defaults

    out = deepcopy(existing)
    for kind in ("paragraph", "character"):
        bucket = out.setdefault(kind, {})
        if not isinstance(bucket, dict):
            out[kind] = deepcopy(defaults[kind])
            continue
        for key, style in defaults[kind].items():
            if key not in bucket or not isinstance(bucket[key], dict):
                bucket[key] = deepcopy(style)
            else:
                # Ensure builtin flag and export map exist; do not rewrite user attrs
                if "builtin" not in bucket[key]:
                    bucket[key]["builtin"] = style["builtin"]
                if "export" not in bucket[key]:
                    bucket[key]["export"] = deepcopy(style["export"])
                if "attrs" not in bucket[key]:
                    bucket[key]["attrs"] = deepcopy(style["attrs"])
                if "name" not in bucket[key]:
                    bucket[key]["name"] = style["name"]
                # Compile chrome styles must stay hidden from the toolbar
                if style.get("hidden") is True:
                    bucket[key]["hidden"] = True
        # Drop legacy ODT export keys (ODT is no longer a compile target)
        for style in bucket.values():
            if isinstance(style, dict):
                export = style.get("export")
                if isinstance(export, dict):
                    export.pop("odt_style", None)
    return out
