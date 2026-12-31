"""Convert compile HTML fragments into Typst markup."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any

from app.compile.css_export import PRINT_NAMED_FONT_COLORS

_TYPST_ESCAPE_RE = re.compile(r"([\\#$*_`<>@\[\]])")
_LABEL_SAFE_RE = re.compile(r"[^A-Za-z0-9_-]+")
_STYLE_WIDTH_RE = re.compile(r"(?:^|;)\s*width\s*:\s*([^;]+)", re.I)
_DEFAULT_FIGURE_WIDTH = "90%"
_MIN_FIGURE_WIDTH_PCT = 10
_MAX_FIGURE_WIDTH_PCT = 100
_VOID = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}
)
_SKIP = frozenset({"script", "style", "head"})


def escape_typst(text: str) -> str:
    return _TYPST_ESCAPE_RE.sub(r"\\\1", text or "")


def typst_string(text: str) -> str:
    escaped = (
        (text or "")
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\t", "\\t")
    )
    return f'"{escaped}"'


def typst_label(raw: str) -> str:
    cleaned = _LABEL_SAFE_RE.sub("-", (raw or "").strip()).strip("-")
    return cleaned or "rq-label"


def _attrs(ad: list[tuple[str, str | None]]) -> dict[str, str]:
    return {str(k).lower(): (v or "") for k, v in ad}


@dataclass
class HtmlNode:
    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    children: list[HtmlNode | str] = field(default_factory=list)


class _TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = HtmlNode("root")
        self.stack = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = HtmlNode(tag.lower(), _attrs(attrs))
        self.stack[-1].children.append(node)
        if tag.lower() not in _VOID:
            self.stack.append(node)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _VOID:
            return
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() not in _VOID:
            self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        if data:
            self.stack[-1].children.append(data)


def parse_html_fragment(html_text: str) -> HtmlNode:
    builder = _TreeBuilder()
    builder.feed(html_text or "")
    builder.close()
    return builder.root


def _style_attrs(custom_styles: dict[str, Any] | None, style_id: str) -> dict[str, Any]:
    para = (custom_styles or {}).get("paragraph") or {}
    style = para.get(style_id) if isinstance(para, dict) else None
    if isinstance(style, dict) and isinstance(style.get("attrs"), dict):
        return dict(style["attrs"])
    return {}


def _char_attrs(custom_styles: dict[str, Any] | None, style_id: str) -> dict[str, Any]:
    chars = (custom_styles or {}).get("character") or {}
    style = chars.get(style_id) if isinstance(chars, dict) else None
    if isinstance(style, dict) and isinstance(style.get("attrs"), dict):
        return dict(style["attrs"])
    return {}


def _text_args(
    attrs: dict[str, Any], *, interior: str, include_color: bool = True
) -> list[str]:
    args: list[str] = []
    family = attrs.get("font_family")
    if isinstance(family, str) and family.strip():
        args.append(f'font: "{family.strip()}"')
    size = attrs.get("font_size_pt")
    if isinstance(size, (int, float)):
        args.append(f"size: {size}pt")
    weight = attrs.get("font_weight")
    if isinstance(weight, int):
        args.append(f"weight: {weight}")
    if attrs.get("italic") is True:
        args.append('style: "italic"')
    if include_color:
        color = attrs.get("color")
        fill = _color_fill(color, interior=interior)
        if fill:
            args.append(f"fill: {fill}")
    return args


def _color_fill(color: Any, *, interior: str) -> str | None:
    if interior == "mono":
        return None
    if not isinstance(color, str) or not color:
        return None
    hex_color = PRINT_NAMED_FONT_COLORS.get(color, color)
    if hex_color.startswith("#") and len(hex_color) == 7:
        return f'rgb("{hex_color}")'
    if len(hex_color) == 6 and all(c in "0123456789abcdefABCDEF" for c in hex_color):
        return f'rgb("#{hex_color}")'
    return None


def _par_args(attrs: dict[str, Any]) -> list[str]:
    args: list[str] = []
    indent = attrs.get("first_line_indent_em")
    if isinstance(indent, (int, float)):
        args.append(f"first-line-indent: {indent}em")
    leading = attrs.get("line_height")
    if isinstance(leading, (int, float)):
        # Typst leading is extra space; CSS line-height 1.75 ≈ 0.75em leading.
        extra = max(float(leading) - 1.0, 0.0)
        extra_s = f"{round(extra, 4):g}"
        args.append(f"leading: {extra_s}em")
    align = attrs.get("align")
    if align in {"left", "center", "right"}:
        args.append(f'justify: false')
    elif align == "justify":
        args.append("justify: true")
    return args


def _align_wrap(body: str, align: Any) -> str:
    if align == "center":
        return f"#align(center)[{body}]"
    if align == "right":
        return f"#align(right)[{body}]"
    return body


def _figure_align(raw: Any) -> str:
    value = str(raw or "").strip().lower()
    if value in {"left", "center", "right"}:
        return value
    return "center"


def _figure_width(raw: Any) -> str:
    text = str(raw or "").strip()
    if not text:
        return _DEFAULT_FIGURE_WIDTH
    numeric_text = text[:-1].strip() if text.endswith("%") else text
    try:
        numeric = float(numeric_text)
    except ValueError:
        return _DEFAULT_FIGURE_WIDTH
    if numeric != numeric:  # NaN
        return _DEFAULT_FIGURE_WIDTH
    clamped = min(
        _MAX_FIGURE_WIDTH_PCT,
        max(_MIN_FIGURE_WIDTH_PCT, int(round(numeric))),
    )
    return f"{clamped}%"


def _style_width(style: str) -> str:
    match = _STYLE_WIDTH_RE.search(style or "")
    return match.group(1).strip() if match else ""


def _is_print_block(node: HtmlNode) -> bool:
    if node.tag in {"img", "hr", "figure", "pre"}:
        return True
    return node.tag == "span" and "data-rq-figure" in node.attrs


def apply_text_style(
    body: str,
    attrs: dict[str, Any],
    *,
    interior: str,
    smcp_families: set[str] | set[tuple[str, str]] | None = None,
    default_font_family: str | None = None,
    plain: bool = False,
) -> str:
    styled = body
    if attrs.get("small_caps") is True:
        family = attrs.get("font_family") or default_font_family
        family_name = family.strip() if isinstance(family, str) else ""
        style = "italic" if attrs.get("italic") is True else "normal"
        # Typst `#smallcaps` only enables OpenType smcp/c2sc. Faces such as
        # Crimson Pro have no small-cap glyphs, so synthesize them instead.
        has_smcp = False
        if smcp_families is not None:
            has_smcp = (family_name, style) in smcp_families or family_name in smcp_families
        if smcp_families is not None and not has_smcp:
            styled = f"#rq-synth-smallcaps[{styled}]"
        else:
            styled = f"#smallcaps[{styled}]"
    if attrs.get("underline") is True and not plain:
        styled = f"#underline[{styled}]"
    text_args = _text_args(attrs, interior=interior, include_color=not plain)
    if text_args:
        styled = f"#text({', '.join(text_args)})[{styled}]"
    return styled


def resolve_print_footnote_placement(raw: Any) -> str:
    """Print interiors default to page-bottom footnotes."""
    if str(raw or "").strip() == "end-of-chapter":
        return "end-of-chapter"
    return "bottom-of-page"


class TypstHtmlConverter:
    def __init__(
        self,
        *,
        custom_styles: dict[str, Any] | None,
        interior: str = "mono",
        image_hrefs: dict[str, str] | None = None,
        ornament_href: str = "images/rq-major-break.png",
        include_font_colors: bool = True,
        footnote_placement: str = "bottom-of-page",
        smcp_families: set[str] | set[tuple[str, str]] | None = None,
        default_font_family: str | None = None,
        footnote_size_pt: float = 9.0,
        plain_links: bool = False,
    ) -> None:
        self.custom_styles = custom_styles or {}
        self.interior = interior
        self.image_hrefs = image_hrefs or {}
        self.ornament_href = ornament_href
        self.include_font_colors = include_font_colors
        self.footnote_placement = resolve_print_footnote_placement(footnote_placement)
        self.smcp_families = smcp_families
        self.default_font_family = default_font_family
        self.footnote_size_pt = float(footnote_size_pt or 9.0)
        self.plain_links = plain_links
        self._plain_link_depth = 0
        self.footnotes: dict[str, str] = {}
        self.footnote_order: list[str] = []
        self.footnote_labels: dict[str, str] = {}
        self._emitted_page_footnotes: set[str] = set()

    @property
    def _plain_link(self) -> bool:
        return self.plain_links and self._plain_link_depth > 0

    def convert(self, html_text: str) -> str:
        self.footnotes = {}
        self.footnote_order = []
        self.footnote_labels = {}
        self._emitted_page_footnotes = set()
        self._plain_link_depth = 0
        root = parse_html_fragment(html_text)
        self._collect_footnotes(root)
        body = self._emit_children(root).strip()
        notes = self._emit_chapter_notes()
        if notes:
            return f"{body}\n\n{notes}".strip()
        return body

    def _collect_footnotes(self, node: HtmlNode) -> None:
        if node.tag == "aside" and node.attrs.get("data-rq-fn-id"):
            fn_id = node.attrs["data-rq-fn-id"]
            inner = HtmlNode("root", children=list(node.children))
            self.footnotes[fn_id] = self._emit_children(inner, in_note=True).strip()
            return
        for child in node.children:
            if isinstance(child, HtmlNode):
                self._collect_footnotes(child)

    def _emit_chapter_notes(self) -> str:
        if self.footnote_placement != "end-of-chapter" or not self.footnote_order:
            return ""
        lines = [
            "#v(1.2em)",
            "#line(length: 30%, stroke: 0.5pt)",
            "#v(0.55em)",
        ]
        for i, fn_id in enumerate(self.footnote_order, start=1):
            body = self.footnotes.get(fn_id) or ""
            marker = self.footnote_labels.get(fn_id) or str(i)
            label = typst_label(f"fn-{fn_id}")
            lines.append("#block(breakable: false)[")
            lines.append(f"  #[] <{label}>")
            lines.append("  #set par(first-line-indent: 0em)")
            lines.append(
                f"  #text(size: {self.footnote_size_pt:g}pt)[#super[{escape_typst(marker)}] {body}]"
            )
            lines.append("]")
            lines.append("")
        return "\n".join(lines).strip()

    def _emit_children(self, node: HtmlNode, *, in_note: bool = False) -> str:
        parts: list[str] = []
        for child in node.children:
            if isinstance(child, str):
                parts.append(escape_typst(child))
            else:
                parts.append(self._emit_node(child, in_note=in_note))
        return "".join(parts)

    def _emit_node(self, node: HtmlNode, *, in_note: bool = False) -> str:
        tag = node.tag
        if tag in _SKIP:
            return ""
        if tag == "div" and node.attrs.get("data-rq-footnotes"):
            return ""
        if tag == "aside" and node.attrs.get("data-rq-fn-id"):
            return ""
        if tag == "sup" and node.attrs.get("data-rq-fn-ref"):
            return self._emit_footnote_ref(node)
        if tag in {"p", "h1", "h2", "h3"}:
            return self._emit_paragraph(node, in_note=in_note)
        if tag == "pre":
            return self._emit_pre(node)
        if tag == "code":
            return self._emit_code(node, in_note=in_note)
        if tag == "blockquote":
            inner = self._emit_children(node, in_note=in_note).strip()
            attrs = _style_attrs(
                self.custom_styles, node.attrs.get("data-rq-style") or "block_quote"
            )
            body = inner or ""
            return f"\n#pad(left: 1.5em)[#emph[{body}]]\n"
        if tag in {"ul", "ol"}:
            return self._emit_list(node, ordered=(tag == "ol"))
        if tag == "table":
            return self._emit_table(node)
        if tag == "figure" or (
            tag == "span" and "data-rq-figure" in node.attrs
        ):
            return self._emit_figure(node)
        if tag == "img":
            return self._emit_image(node)
        if tag == "hr":
            return self._emit_break(node)
        if tag == "br":
            return "#linebreak()"
        if tag == "a":
            return self._emit_link(node, in_note=in_note)
        if tag in {"em", "i"}:
            return f"#emph[{self._emit_children(node, in_note=in_note)}]"
        if tag in {"strong", "b"}:
            return f"#strong[{self._emit_children(node, in_note=in_note)}]"
        if tag == "u":
            inner = self._emit_children(node, in_note=in_note)
            if self._plain_link:
                return inner
            return f"#underline[{inner}]"
        if tag in {"s", "strike", "del"}:
            return f"#strike[{self._emit_children(node, in_note=in_note)}]"
        if tag == "sup":
            return f"#super[{self._emit_children(node, in_note=in_note)}]"
        if tag == "sub":
            return f"#sub[{self._emit_children(node, in_note=in_note)}]"
        if tag == "span":
            return self._emit_span(node, in_note=in_note)
        if tag in {"dl", "dt", "dd", "li", "thead", "tbody", "tr", "th", "td"}:
            return self._emit_children(node, in_note=in_note)
        if tag == "span" or tag == "div" or tag == "section":
            return self._emit_children(node, in_note=in_note)
        return self._emit_children(node, in_note=in_note)

    def _emit_pre(self, node: HtmlNode) -> str:
        style_id = node.attrs.get("data-rq-style") or "typewriter"
        attrs = dict(_style_attrs(self.custom_styles, style_id))
        family = attrs.get("font_family") or "Courier Prime"
        size = attrs.get("font_size_pt")
        raw = self._raw_text(node).replace("\r\n", "\n").replace("\r", "\n")
        text_args = [f'font: "{str(family).strip()}"', "hyphenate: false"]
        if isinstance(size, (int, float)):
            text_args.append(f"size: {size}pt")
        body = (
            "#block(width: 100%)[\n"
            f"#set text({', '.join(text_args)})\n"
            f"#raw(block: true, {typst_string(raw)})\n"
            "]"
        )
        before = attrs.get("space_before_em")
        after = attrs.get("space_after_em")
        chunks = ["\n"]
        if isinstance(before, (int, float)) and before:
            chunks.append(f"#v({before}em)\n")
        chunks.append(body)
        chunks.append("\n")
        if isinstance(after, (int, float)) and after:
            chunks.append(f"#v({after}em)\n")
        return "".join(chunks)

    def _emit_code(self, node: HtmlNode, *, in_note: bool = False) -> str:
        char_id = node.attrs.get("data-rq-char-style") or "code"
        raw = self._raw_text(node).replace("\r\n", "\n").replace("\r", "\n")
        inner = f"#raw({typst_string(raw)})"
        attrs = dict(_char_attrs(self.custom_styles, char_id))
        if not attrs.get("font_family"):
            attrs["font_family"] = "Courier Prime"
        styled = apply_text_style(
            inner,
            attrs,
            interior=self.interior,
            smcp_families=self.smcp_families,
            default_font_family=self.default_font_family,
            plain=self._plain_link,
        )
        return f"#text(hyphenate: false)[{styled}]"

    def _emit_footnote_ref(self, node: HtmlNode) -> str:
        fn_id = node.attrs.get("data-rq-fn-ref") or ""
        visible = re.sub(r"<[^>]+>", "", self._raw_text(node)).strip()
        visible = visible.strip("[]") or ""
        if fn_id and fn_id not in self.footnote_order:
            self.footnote_order.append(fn_id)
        if fn_id and visible:
            self.footnote_labels[fn_id] = visible
        marker = self.footnote_labels.get(fn_id) or visible or str(
            self.footnote_order.index(fn_id) + 1 if fn_id in self.footnote_order else 1
        )
        if self.footnote_placement != "end-of-chapter":
            if fn_id and fn_id in self._emitted_page_footnotes:
                return f"#super[{escape_typst(marker)}]"
            if fn_id:
                self._emitted_page_footnotes.add(fn_id)
            body = self.footnotes.get(fn_id) or ""
            return f"#footnote[{body}]"
        label = typst_label(f"fn-{fn_id}")
        return f"#super[#link(<{label}>)[{escape_typst(marker)}]]"

    def _mark_footnote_block(self, emitted: str) -> str:
        """Tag a block that starts a page-bottom footnote so compile can repair placement."""
        if self.footnote_placement == "end-of-chapter" or "#footnote[" not in emitted:
            return emitted
        return '#metadata("rq-fnblock")\n' + emitted

    def _raw_text(self, node: HtmlNode) -> str:
        parts: list[str] = []
        for child in node.children:
            if isinstance(child, str):
                parts.append(child)
            else:
                parts.append(self._raw_text(child))
        return "".join(parts)

    def _paragraph_style_id(self, node: HtmlNode) -> str:
        if node.attrs.get("data-rq-style"):
            return node.attrs["data-rq-style"]
        if node.tag == "pre":
            return "typewriter"
        if node.tag == "h1":
            return "heading_1"
        if node.tag == "h2":
            return "heading_2"
        if node.tag == "h3":
            return "heading_3"
        return "normal"

    def _emit_paragraph(self, node: HtmlNode, *, in_note: bool = False) -> str:
        if in_note:
            return self._emit_children(node, in_note=True).strip()
        style_id = self._paragraph_style_id(node)
        attrs = _style_attrs(self.custom_styles, style_id)
        if node.tag not in {"h1", "h2", "h3"} and any(
            isinstance(child, HtmlNode) and _is_print_block(child)
            for child in node.children
        ):
            return self._emit_split_paragraph(node, attrs)
        inner = self._emit_children(node).strip()
        if node.tag in {"h1", "h2", "h3"}:
            level = int(node.tag[1])
            heading = (
                f"#heading(level: {level})"
                f"[{apply_text_style(inner, attrs, interior=self.interior, smcp_families=self.smcp_families, default_font_family=self.default_font_family, plain=self._plain_link)}]"
            )
            chunks = ["\n"]
            before = attrs.get("space_before_em")
            after = attrs.get("space_after_em")
            if isinstance(before, (int, float)) and before:
                chunks.append(f"#v({before}em)\n")
            chunks.append(_align_wrap(heading, attrs.get("align")))
            chunks.append("\n")
            if isinstance(after, (int, float)) and after:
                chunks.append(f"#v({after}em)\n")
            return self._mark_footnote_block("".join(chunks))
        return self._emit_styled_paragraph(inner, attrs)

    def _emit_styled_paragraph(self, inner: str, attrs: dict[str, Any]) -> str:
        par_args = _par_args(attrs)
        body = apply_text_style(
            inner,
            attrs,
            interior=self.interior,
            smcp_families=self.smcp_families,
            default_font_family=self.default_font_family,
            plain=self._plain_link,
        )
        if par_args:
            body = f"#par({', '.join(par_args)})[{body}]"
        left = attrs.get("indent_em")
        if isinstance(left, (int, float)) and left:
            body = f"#pad(left: {left}em)[{body}]"
        before = attrs.get("space_before_em")
        after = attrs.get("space_after_em")
        chunks = ["\n"]
        if isinstance(before, (int, float)) and before:
            chunks.append(f"#v({before}em)\n")
        chunks.append(_align_wrap(body, attrs.get("align")))
        chunks.append("\n")
        if isinstance(after, (int, float)) and after:
            chunks.append(f"#v({after}em)\n")
        return self._mark_footnote_block("".join(chunks))

    def _emit_split_paragraph(self, node: HtmlNode, attrs: dict[str, Any]) -> str:
        """Keep figures, images, and breaks out of paragraph markup.

        Typst drops a block that sits inside ``#par`` or ``#text``.
        """
        pieces: list[tuple[str, str]] = []
        buffer: list[str] = []

        def flush_text() -> None:
            text = "".join(buffer).strip()
            buffer.clear()
            if text:
                pieces.append(("text", text))

        for child in node.children:
            if isinstance(child, HtmlNode) and _is_print_block(child):
                flush_text()
                block = self._emit_node(child).strip()
                if block:
                    pieces.append(("block", block))
            elif isinstance(child, str):
                buffer.append(escape_typst(child))
            else:
                buffer.append(self._emit_node(child))
        flush_text()
        if not pieces:
            return ""

        before = attrs.get("space_before_em")
        after = attrs.get("space_after_em")
        chunks: list[str] = []
        for index, (kind, content) in enumerate(pieces):
            if kind == "text":
                chunks.append(self._emit_styled_paragraph(content, attrs))
                continue
            block_chunks = ["\n"]
            if index == 0 and isinstance(before, (int, float)) and before:
                block_chunks.append(f"#v({before}em)\n")
            block_chunks.append(content)
            block_chunks.append("\n")
            if index == len(pieces) - 1 and isinstance(after, (int, float)) and after:
                block_chunks.append(f"#v({after}em)\n")
            chunks.append("".join(block_chunks))
        return "".join(chunks)

    def _emit_span(self, node: HtmlNode, *, in_note: bool) -> str:
        label = node.attrs.get("id") or ""
        if node.attrs.get("data-rq-scene") or node.attrs.get("data-rq-anchor") or label.startswith("rq-"):
            lab = typst_label(label or f"rq-{node.attrs.get('data-rq-anchor') or 'anchor'}")
            inner = self._emit_children(node, in_note=in_note)
            return f"{inner}#[] <{lab}>"
        char_id = node.attrs.get("data-rq-char-style")
        inner = self._emit_children(node, in_note=in_note)
        if char_id:
            inner = apply_text_style(
                inner,
                _char_attrs(self.custom_styles, char_id),
                interior=self.interior,
                smcp_families=self.smcp_families,
                default_font_family=self.default_font_family,
                plain=self._plain_link,
            )
        classes = (node.attrs.get("class") or "").split()
        if "rq-url-glue" in classes:
            marker = escape_typst(node.attrs.get("data-rq-url-marker") or "")
            return f"#box[{inner}#super[{marker}]]"
        if (
            self.include_font_colors
            and self.interior != "mono"
            and not self._plain_link
        ):
            for cls in classes:
                if cls.startswith("theme_"):
                    fill = _color_fill(cls[6:], interior=self.interior)
                    if fill:
                        inner = f"#text(fill: {fill})[{inner}]"
                elif cls.startswith("custom_color_"):
                    fill = _color_fill(cls[len("custom_color_") :], interior=self.interior)
                    if fill:
                        inner = f"#text(fill: {fill})[{inner}]"
        if "rq-fn-marker" in classes:
            return ""
        return inner

    def _emit_link(self, node: HtmlNode, *, in_note: bool) -> str:
        href = html.unescape(node.attrs.get("href") or "").strip()
        if self.plain_links:
            self._plain_link_depth += 1
        try:
            inner = self._emit_children(node, in_note=in_note)
        finally:
            if self.plain_links:
                self._plain_link_depth -= 1
        if node.attrs.get("data-rq-xref") and not href:
            return inner
        if href.startswith("#"):
            lab = typst_label(href[1:])
            if node.attrs.get("data-rq-xref"):
                return f"#rq-print-xref(<{lab}>)[{inner}]"
            return f"#link(<{lab}>)[{inner}]"
        if href:
            safe = href.replace("\\", "\\\\").replace('"', '\\"')
            linked = f'#link("{safe}")[{inner}]'
            if self.plain_links:
                return f'#underline(stroke: (dash: "dotted"))[{linked}]'
            return linked
        return inner

    def _image_path(self, src: str) -> str:
        src = html.unescape(src or "").strip()
        name = src.rsplit("/", 1)[-1]
        mapped = self.image_hrefs.get(name) or self.image_hrefs.get(src)
        if mapped:
            return mapped
        if src.startswith("images/"):
            return src
        return f"images/{name}" if name else src

    def _emit_image(self, node: HtmlNode) -> str:
        path = self._image_path(node.attrs.get("src") or "")
        if not path:
            return ""
        return f'#image("{path}", width: 90%)'

    def _emit_figure(self, node: HtmlNode) -> str:
        img = None
        caption = node.attrs.get("data-caption") or ""
        stack = [node]
        while stack:
            cur = stack.pop()
            for child in cur.children:
                if isinstance(child, HtmlNode):
                    if child.tag == "img" and img is None:
                        img = child
                    if child.attrs.get("data-rq-caption") is not None and not caption:
                        caption = "".join(
                            c if isinstance(c, str) else "" for c in child.children
                        )
                    stack.append(child)
        path = self._image_path(img.attrs.get("src") or "") if img else ""
        width_raw = node.attrs.get("data-width") or ""
        if not width_raw and img is not None:
            width_raw = _style_width(img.attrs.get("style") or "")
        width = _figure_width(width_raw)
        image = f'image("{path}", width: {width})' if path else "[]"
        align = _figure_align(node.attrs.get("data-align"))
        if caption.strip():
            block = f"#figure({image}, caption: [{escape_typst(caption.strip())}])"
        elif path:
            block = f"#{image}"
        else:
            block = ""
        if not block:
            return ""
        return f"\n#align({align})[{block}]\n"

    def _emit_break(self, node: HtmlNode) -> str:
        kind = (node.attrs.get("data-rq-break") or "spacer").lower()
        if kind == "page":
            return "\n#pagebreak()\n"
        if kind == "major":
            return (
                f'\n#align(center)[#image("{self.ornament_href}", width: 1.4in)]\n'
            )
        return "\n#v(1.5em)\n"

    def _emit_list(self, node: HtmlNode, *, ordered: bool) -> str:
        items: list[str] = []
        for child in node.children:
            if isinstance(child, HtmlNode) and child.tag == "li":
                items.append(self._emit_children(child).strip())
        if not items:
            return ""
        fn = "enum" if ordered else "list"
        body = ",\n".join(f"[{item}]" for item in items)
        return self._mark_footnote_block(f"\n#{fn}(\n{body}\n)\n")

    def _emit_table(self, node: HtmlNode) -> str:
        rows: list[list[str]] = []
        stack = [node]
        # Collect rows in document order
        def walk(n: HtmlNode) -> None:
            if n.tag == "tr":
                cells: list[str] = []
                for child in n.children:
                    if isinstance(child, HtmlNode) and child.tag in {"td", "th"}:
                        cells.append(self._emit_children(child).strip())
                if cells:
                    rows.append(cells)
                return
            for child in n.children:
                if isinstance(child, HtmlNode):
                    walk(child)

        walk(node)
        if not rows:
            return ""
        cols = max(len(r) for r in rows)
        cells: list[str] = []
        for row in rows:
            padded = row + [""] * (cols - len(row))
            cells.extend(f"[{c}]" for c in padded)
        joined = ",\n".join(cells)
        return self._mark_footnote_block(f"\n#table(\ncolumns: {cols},\n{joined}\n)\n")


def html_to_typst(
    html_text: str,
    *,
    custom_styles: dict[str, Any] | None = None,
    interior: str = "mono",
    image_hrefs: dict[str, str] | None = None,
    ornament_href: str = "images/rq-major-break.png",
    include_font_colors: bool = True,
    footnote_placement: str = "bottom-of-page",
    smcp_families: set[str] | set[tuple[str, str]] | None = None,
    default_font_family: str | None = None,
    footnote_size_pt: float = 9.0,
    plain_links: bool = False,
) -> str:
    converter = TypstHtmlConverter(
        custom_styles=custom_styles,
        interior=interior,
        image_hrefs=image_hrefs,
        ornament_href=ornament_href,
        include_font_colors=include_font_colors,
        footnote_placement=footnote_placement,
        smcp_families=smcp_families,
        default_font_family=default_font_family,
        footnote_size_pt=footnote_size_pt,
        plain_links=plain_links,
    )
    return converter.convert(html_text)
