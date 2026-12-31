"""Build export stylesheet rules from custom_styles + print color palette."""

from __future__ import annotations

from typing import Any

from app.fs.fonts import (
    DEFAULT_EMOJI_FONT_COLOR,
    DEFAULT_EMOJI_FONT_MONO,
    manuscript_font_family_stack,
)
from app.fs.styles import (
    DEFAULT_PARAGRAPH_GAP_EM,
    has_paragraph_gap,
    paragraph_attrs,
)

PRINT_NAMED_FONT_COLORS: dict[str, str] = {
    "red": "#b42318",
    "green": "#166534",
    "blue": "#1d4ed8",
    "yellow": "#a16207",
    "orange": "#c2410c",
    "purple": "#6d28d9",
    "brown": "#78350f",
    "grey": "#4b5563",
}


_MATTER_LINES = ", ".join(
    [
        "p.rq-content-note",
        ".rq-content-note p",
        "p.rq-dedication",
        ".rq-dedication p",
        "p.rq-copyright",
        "p.rq-isbn",
        "p.rq-edition",
        "p.rq-imprint-name",
        "p.rq-printer-line",
    ]
)


def _style_decls(
    attrs: dict[str, Any],
    *,
    emoji_color: str = DEFAULT_EMOJI_FONT_COLOR,
    emoji_mono: str = DEFAULT_EMOJI_FONT_MONO,
    include_font_colors: bool = True,
) -> list[str]:
    decls: list[str] = []
    if attrs.get("font_family"):
        decls.append(
            "font-family: "
            + manuscript_font_family_stack(
                str(attrs["font_family"]),
                emoji_color=emoji_color,
                emoji_mono=emoji_mono,
            )
        )
    if attrs.get("font_size_pt") is not None:
        decls.append(f"font-size: {attrs['font_size_pt']}pt")
    if attrs.get("font_weight") is not None:
        decls.append(f"font-weight: {attrs['font_weight']}")
    if attrs.get("italic") is True:
        decls.append("font-style: italic")
    if attrs.get("underline") is True:
        decls.append("text-decoration: underline")
    if attrs.get("small_caps") is True:
        decls.append("font-variant-caps: small-caps")
    color = attrs.get("color")
    if include_font_colors and isinstance(color, str) and color:
        if color in PRINT_NAMED_FONT_COLORS:
            decls.append(f"color: {PRINT_NAMED_FONT_COLORS[color]}")
        elif len(color) == 7 and color.startswith("#"):
            decls.append(f"color: {color}")
        elif len(color) == 6 and all(c in "0123456789abcdefABCDEF" for c in color):
            decls.append(f"color: #{color}")
    if attrs.get("line_height") is not None:
        decls.append(f"line-height: {attrs['line_height']}")
    if attrs.get("space_before_em") is not None:
        decls.append(f"margin-top: {attrs['space_before_em']}em")
    if attrs.get("space_after_em") is not None:
        decls.append(f"margin-bottom: {attrs['space_after_em']}em")
    if attrs.get("align"):
        decls.append(f"text-align: {attrs['align']}")
    if attrs.get("indent_em") is not None:
        decls.append(f"margin-left: {attrs['indent_em']}em")
    if attrs.get("first_line_indent_em") is not None:
        decls.append(f"text-indent: {attrs['first_line_indent_em']}em")
    return decls


def _rule(
    selector: str,
    style: dict[str, Any],
    *,
    emoji_color: str = DEFAULT_EMOJI_FONT_COLOR,
    emoji_mono: str = DEFAULT_EMOJI_FONT_MONO,
    include_font_colors: bool = True,
) -> str:
    decls = _style_decls(
        style.get("attrs") or {},
        emoji_color=emoji_color,
        emoji_mono=emoji_mono,
        include_font_colors=include_font_colors,
    )
    if not decls:
        return ""
    body = "; ".join(decls) + ";"
    out = f"{selector} {{ {body} }}"
    if (style.get("attrs") or {}).get("italic") is True:
        out += f"\n{selector} em {{ font-style: normal; }}"
    return out


def build_book_style_rules(
    custom_styles: dict[str, Any] | None,
    *,
    emoji_color: str = DEFAULT_EMOJI_FONT_COLOR,
    emoji_mono: str = DEFAULT_EMOJI_FONT_MONO,
    include_font_colors: bool = True,
) -> str:
    if not custom_styles:
        custom_styles = {}
    rules: list[str] = []
    para = custom_styles.get("paragraph") or {}
    for style_id, style in para.items():
        if not isinstance(style, dict):
            continue
        css_class = (style.get("export") or {}).get("css_class") or f"rq-{style_id}"
        style = {**style, "attrs": paragraph_attrs(custom_styles, style_id)}
        rules.append(
            _rule(
                f'[data-rq-style="{style_id}"]',
                style,
                emoji_color=emoji_color,
                emoji_mono=emoji_mono,
                include_font_colors=include_font_colors,
            )
        )
        rules.append(
            _rule(
                f".{css_class}",
                style,
                emoji_color=emoji_color,
                emoji_mono=emoji_mono,
                include_font_colors=include_font_colors,
            )
        )
        if style_id == "heading_1":
            rules.append(
                _rule(
                    "h1:not([data-rq-style])",
                    style,
                    emoji_color=emoji_color,
                    emoji_mono=emoji_mono,
                    include_font_colors=include_font_colors,
                )
            )
        elif style_id == "heading_2":
            rules.append(
                _rule(
                    "h2:not([data-rq-style])",
                    style,
                    emoji_color=emoji_color,
                    emoji_mono=emoji_mono,
                    include_font_colors=include_font_colors,
                )
            )
        elif style_id == "heading_3":
            rules.append(
                _rule(
                    "h3:not([data-rq-style])",
                    style,
                    emoji_color=emoji_color,
                    emoji_mono=emoji_mono,
                    include_font_colors=include_font_colors,
                )
            )
        elif style_id == "block_quote":
            rules.append(
                _rule(
                    "blockquote:not([data-rq-style])",
                    style,
                    emoji_color=emoji_color,
                    emoji_mono=emoji_mono,
                    include_font_colors=include_font_colors,
                )
            )
        elif style_id == "normal":
            rules.append(
                _rule(
                    "p:not([data-rq-style])",
                    style,
                    emoji_color=emoji_color,
                    emoji_mono=emoji_mono,
                    include_font_colors=include_font_colors,
                )
            )
        elif style_id == "typewriter":
            rules.append(
                _rule(
                    "pre:not([data-rq-style])",
                    style,
                    emoji_color=emoji_color,
                    emoji_mono=emoji_mono,
                    include_font_colors=include_font_colors,
                )
            )
            rules.append(
                'pre, pre[data-rq-style="typewriter"], .rq-typewriter { white-space: pre-wrap; }'
            )
            rules.append("pre code { font: inherit; white-space: inherit; }")
        elif style_id == "book_title":
            # Beat Heading 1's h1:not([data-rq-style]) on the title page.
            rules.append(
                _rule(
                    "h1.rq-book-title",
                    style,
                    emoji_color=emoji_color,
                    emoji_mono=emoji_mono,
                    include_font_colors=include_font_colors,
                )
            )
    char = custom_styles.get("character") or {}
    for style_id, style in char.items():
        if not isinstance(style, dict):
            continue
        rules.append(
            _rule(
                f'[data-rq-char-style="{style_id}"]',
                style,
                emoji_color=emoji_color,
                emoji_mono=emoji_mono,
                include_font_colors=include_font_colors,
            )
        )
        css_class = (style.get("export") or {}).get("css_class") or f"rq-char-{style_id}"
        rules.append(
            _rule(
                f".{css_class}",
                style,
                emoji_color=emoji_color,
                emoji_mono=emoji_mono,
                include_font_colors=include_font_colors,
            )
        )
        if style_id == "code":
            rules.append(
                _rule(
                    "code",
                    style,
                    emoji_color=emoji_color,
                    emoji_mono=emoji_mono,
                    include_font_colors=include_font_colors,
                )
            )

    if include_font_colors:
        for name, hex_color in PRINT_NAMED_FONT_COLORS.items():
            rules.append(f".theme_{name} {{ color: {hex_color}; }}")

    # List-item paragraphs should not inherit manuscript first-line indent.
    rules.append(
        "li > p[data-rq-style], li > p:not([data-rq-style]) { text-indent: 0; }"
    )
    normal = paragraph_attrs(custom_styles, "normal")
    if "space_after_em" in normal and not has_paragraph_gap(normal):
        # Title-page matter is centered lines, not running text: keep it spaced.
        rules.append(
            f"{_MATTER_LINES} {{ margin-bottom: {DEFAULT_PARAGRAPH_GAP_EM}em; "
            "text-indent: 0; }"
        )
    # Chapter and scene openings are flush left.
    rules.append("p[data-rq-opening] { text-indent: 0; }")

    return "\n".join(r for r in rules if r)


def collect_used_font_families(custom_styles: dict[str, Any] | None) -> set[str]:
    families: set[str] = set()
    if not custom_styles:
        return families
    for bucket in ("paragraph", "character"):
        for style in (custom_styles.get(bucket) or {}).values():
            if not isinstance(style, dict):
                continue
            fam = (style.get("attrs") or {}).get("font_family")
            if isinstance(fam, str) and fam.strip():
                families.add(fam.strip())
    return families


def collect_custom_color_classes(html_chunks: list[str]) -> set[str]:
    import re

    found: set[str] = set()
    pattern = re.compile(r"custom_color_([0-9a-f]{6})", re.I)
    for chunk in html_chunks:
        for m in pattern.finditer(chunk or ""):
            found.add(m.group(1).lower())
    return found


def custom_color_css(hexes: set[str]) -> str:
    rules = []
    for h in sorted(hexes):
        rules.append(f".custom_color_{h} {{ color: #{h}; }}")
    return "\n".join(rules)
