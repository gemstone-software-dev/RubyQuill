"""IR-to-DOCX writer: manuscript submission and formatter Book import."""

from __future__ import annotations

import hashlib
import html
import re
from copy import deepcopy
from pathlib import Path
from typing import Any, Callable

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from app.compile.config_override import apply_config_override
from app.compile.css_export import PRINT_NAMED_FONT_COLORS
from app.compile.docx_settings import (
    docx_settings_from_config,
    manuscript_body_face,
)
from app.compile.emoji_export import collect_emoji_clusters
from app.compile.footnotes import _ASIDE_RE, _EXISTING_MARKER_RE
from app.compile.generator import compile_generator
from app.compile.ir import (
    CompileIR,
    CompilePage,
    base_placeholder_values,
    build_compile_ir,
)
from app.compile.placeholders import (
    expand_placeholders,
    normalize_var_spans_to_tokens,
)
from app.compile.semantic_mono import ensure_semantic_mono_html
from app.compile.typst_html import HtmlNode, parse_html_fragment
from app.compile.xrefs import rewrite_xrefs
from app.config import Settings, get_settings
from app.fs.backup_restore import download_basename
from app.fs.paths import resolve_project
from app.fs.project import ProjectService

ProgressCb = Callable[[int, str], None]

_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['’][A-Za-z0-9]+)?")
_TAG_RE = re.compile(r"<[^>]+>")
_FOOTNOTES_WRAP_RE = re.compile(
    r'<div\b[^>]*\bdata-rq-footnotes=["\']true["\'][^>]*>.*?</div>',
    re.I | re.S,
)
_ALIGN = {
    "left": WD_ALIGN_PARAGRAPH.LEFT,
    "center": WD_ALIGN_PARAGRAPH.CENTER,
    "right": WD_ALIGN_PARAGRAPH.RIGHT,
    "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
}
_MONO_STYLE_IDS = frozenset({"typewriter", "code"})


def word_bookmark(fragment: str) -> str:
    """Word bookmark names: letter start, alphanumerics/underscore, max 40."""
    raw = re.sub(r"[^A-Za-z0-9_]", "_", fragment or "")
    if not raw or not raw[0].isalpha():
        raw = "b_" + raw
    if len(raw) <= 40:
        return raw
    digest = hashlib.sha1((fragment or "").encode("utf-8")).hexdigest()[:8]
    return (raw[:31] + "_" + digest)[:40]


def _plain_text(html_text: str) -> str:
    return html.unescape(_TAG_RE.sub(" ", html_text or ""))


def _flow_text(value: str) -> str:
    """Drop pretty-print whitespace; keep real inline spaces."""
    if not value or not value.strip():
        return ""
    return value.replace("\r\n", "\n").replace("\r", "\n").replace("\n", " ")


def _manuscript_contact_lines(meta: Any) -> list[str]:
    """Shunn contact block: skip blanks; split a multiline address."""
    lines: list[str] = []
    for value in (
        getattr(meta, "manuscript_legal_name", ""),
        getattr(meta, "manuscript_pronouns", ""),
    ):
        text = str(value or "").strip()
        if text:
            lines.append(text)
    for raw in str(getattr(meta, "manuscript_address", "") or "").splitlines():
        text = raw.strip()
        if text:
            lines.append(text)
    for value in (
        getattr(meta, "manuscript_phone", ""),
        getattr(meta, "manuscript_email", ""),
        getattr(meta, "manuscript_affiliations", ""),
    ):
        text = str(value or "").strip()
        if text:
            lines.append(text)
    return lines


def _ol_start(node: HtmlNode) -> int:
    raw = str(node.attrs.get("start") or "1").strip()
    try:
        value = int(raw)
    except ValueError:
        return 1
    return value if value > 0 else 1


def _word_count(ir: CompileIR) -> int:
    chunks = [page.body_html for page in ir.front_pages]
    chunks.extend(page.body_html for page in ir.pages)
    return len(_WORD_RE.findall(_plain_text(" ".join(chunks))))


def _author_surname(author: str) -> str:
    parts = [p for p in (author or "").strip().split() if p]
    return parts[-1] if parts else "Author"


def _set_rfonts(rpr_parent: Any, name: str) -> None:
    rpr = rpr_parent.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), name)


def _name_run_font(run: Any, name: str) -> None:
    if not name:
        return
    run.font.name = name
    _set_rfonts(run._element, name)


def _name_style_font(style: Any, name: str) -> None:
    if not name:
        return
    style.font.name = name
    _set_rfonts(style.element, name)


def _rgb_from_token(token: str) -> RGBColor | None:
    value = (token or "").strip()
    if not value:
        return None
    hex_color = PRINT_NAMED_FONT_COLORS.get(value, value)
    if hex_color.startswith("#"):
        hex_color = hex_color[1:]
    if len(hex_color) != 6:
        return None
    try:
        return RGBColor.from_string(hex_color)
    except ValueError:
        return None


def _classes(attrs: dict[str, str]) -> list[str]:
    return [part for part in (attrs.get("class") or "").split() if part]


def _color_from_classes(attrs: dict[str, str]) -> RGBColor | None:
    for cls in _classes(attrs):
        if cls.startswith("theme_"):
            rgb = _rgb_from_token(cls[len("theme_") :])
            if rgb is not None:
                return rgb
        if cls.startswith("custom_color_"):
            rgb = _rgb_from_token(cls[len("custom_color_") :])
            if rgb is not None:
                return rgb
    return None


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


def _style_record(
    custom_styles: dict[str, Any] | None, kind: str, style_id: str
) -> dict[str, Any] | None:
    bucket = (custom_styles or {}).get(kind) or {}
    if not isinstance(bucket, dict):
        return None
    style = bucket.get(style_id)
    return style if isinstance(style, dict) else None


def _explicit_family(style: dict[str, Any] | None) -> str | None:
    if not style:
        return None
    attrs = style.get("attrs")
    if not isinstance(attrs, dict):
        return None
    fam = attrs.get("font_family")
    if isinstance(fam, str) and fam.strip():
        return fam.strip()
    return None


def _docx_style_name(style: dict[str, Any] | None, fallback: str) -> str:
    if style:
        export = style.get("export")
        if isinstance(export, dict):
            name = export.get("docx_style")
            if isinstance(name, str) and name.strip():
                return name.strip()
        name = style.get("name")
        if isinstance(name, str) and name.strip():
            return name.strip()
    return fallback


def _ensure_style(document: Document, name: str, style_type: Any) -> Any:
    try:
        existing = document.styles[name]
        if existing.type == style_type:
            return existing
        # Word ships a character style named "Book Title"; keep paragraph
        # styles distinct when a built-in of the other kind already exists.
        name = f"{name} Para" if style_type == WD_STYLE_TYPE.PARAGRAPH else f"{name} Char"
        try:
            existing = document.styles[name]
            if existing.type == style_type:
                return existing
        except KeyError:
            pass
    except KeyError:
        pass
    style = document.styles.add_style(name, style_type)
    if style_type == WD_STYLE_TYPE.PARAGRAPH:
        try:
            style.base_style = document.styles["Normal"]
        except (KeyError, ValueError):
            pass
    return style


def _expand_ir(ir: CompileIR) -> None:
    base = base_placeholder_values(ir)
    fm, _ = expand_placeholders(
        normalize_var_spans_to_tokens(ir.front_matter_html),
        {**base, "front_matter": ""},
        unknown="keep",
    )
    ir.front_matter_html = ensure_semantic_mono_html(fm)
    for page in [*ir.front_pages, *ir.pages]:
        body, _ = expand_placeholders(
            normalize_var_spans_to_tokens(page.body_html),
            base,
            unknown="keep",
        )
        page.body_html = ensure_semantic_mono_html(body)


def _extract_footnotes(body_html: str) -> tuple[str, dict[str, str]]:
    notes: dict[str, str] = {}
    for match in _ASIDE_RE.finditer(body_html or ""):
        inner = match.group("inner") or ""
        inner = _EXISTING_MARKER_RE.sub("", inner)
        notes[match.group("id")] = inner
    cleaned = _ASIDE_RE.sub("", body_html or "")
    cleaned = _FOOTNOTES_WRAP_RE.sub("", cleaned)
    return cleaned, notes


def _image_fs_path(root: Path, ir: CompileIR, src: str) -> Path | None:
    src = html.unescape(src or "").strip()
    if not src:
        return None
    src = src.split("?", 1)[0].split("#", 1)[0]
    name = src.rsplit("/", 1)[-1]
    for rel, zip_rel in ir.image_map.items():
        if zip_rel == src or Path(zip_rel).name == name:
            if rel.startswith("__stock__"):
                continue
            path = root / rel
            if path.is_file():
                return path
            alt = root / "assets" / "images" / Path(rel).name
            if alt.is_file():
                return alt
    candidate = root / "assets" / "images" / name
    return candidate if candidate.is_file() else None


def _figure_width_inches(width_raw: str, content_inches: float) -> float:
    raw = (width_raw or "90%").strip()
    if raw.endswith("%"):
        try:
            pct = float(raw[:-1])
        except ValueError:
            pct = 90.0
        pct = min(100.0, max(10.0, pct))
        return content_inches * (pct / 100.0)
    try:
        return float(raw)
    except ValueError:
        return content_inches * 0.9


class _RunFmt:
    __slots__ = (
        "bold",
        "italic",
        "underline",
        "strike",
        "small_caps",
        "superscript",
        "subscript",
        "family",
        "size_pt",
        "color",
        "char_style",
    )

    def __init__(self) -> None:
        self.bold = False
        self.italic = False
        self.underline = False
        self.strike = False
        self.small_caps = False
        self.superscript = False
        self.subscript = False
        self.family: str | None = None
        self.size_pt: float | None = None
        self.color: RGBColor | None = None
        self.char_style: str | None = None

    def copy(self) -> "_RunFmt":
        out = _RunFmt()
        for name in self.__slots__:
            setattr(out, name, getattr(self, name))
        return out


class DocxWriter:
    def __init__(
        self,
        *,
        root: Path,
        ir: CompileIR,
        config: dict[str, Any],
        settings: Settings,
    ) -> None:
        self.root = root
        self.ir = ir
        self.config = config
        self.settings = settings
        self.docx = docx_settings_from_config(config)
        self.mode = self.docx["docx_mode"]
        self.manuscript_font = self.docx["docx_manuscript_font"]
        self.scene_break = self.docx["docx_scene_break"]
        self.include_colors = bool(config.get("export_font_colors"))
        self.custom_styles = (
            config.get("custom_styles")
            if isinstance(config.get("custom_styles"), dict)
            else {}
        )
        self.document = Document()
        self.warnings: list[str] = list(ir.warnings)
        self._first_paragraph = True
        self._bookmark_ids = 1
        self._notes: dict[str, str] = {}
        self._fn_marks: dict[str, tuple[str, int]] = {}
        self._next_fn_number = 1
        self._page_key = ""
        self._content_inches = 6.5
        self._saw_image = False
        self._part_index = 0
        self._para_style_names: dict[str, str] = {}
        self._configure_document()

    def _body_face(self) -> str:
        if self.mode == "manuscript":
            return manuscript_body_face(self.manuscript_font)
        attrs = resolve_style_attrs(self.custom_styles, "paragraph", "normal")
        fam = attrs.get("font_family")
        if isinstance(fam, str) and fam.strip():
            return fam.strip()
        return "Times New Roman"

    def _mono_face(self, style_id: str = "typewriter") -> str:
        if self.mode == "manuscript":
            return "Courier New"
        style = _style_record(self.custom_styles, "paragraph", style_id)
        if style_id == "code":
            style = _style_record(self.custom_styles, "character", "code") or style
        explicit = _explicit_family(style)
        if explicit:
            return explicit
        attrs = resolve_style_attrs(
            self.custom_styles,
            "character" if style_id == "code" else "paragraph",
            style_id,
        )
        fam = attrs.get("font_family")
        if isinstance(fam, str) and fam.strip():
            return fam.strip()
        return "Courier New"

    def _named_family_for_para(self, style_id: str) -> str | None:
        style = _style_record(self.custom_styles, "paragraph", style_id)
        explicit = _explicit_family(style)
        user_style = bool(style) and not style.get("builtin")
        if self.mode == "manuscript":
            if user_style and explicit:
                return explicit
            if style_id in _MONO_STYLE_IDS:
                return "Courier New"
            return self._body_face()
        if explicit:
            return explicit
        attrs = resolve_style_attrs(self.custom_styles, "paragraph", style_id)
        fam = attrs.get("font_family")
        if isinstance(fam, str) and fam.strip():
            return fam.strip()
        return None

    def _word_para_style(self, style_id: str) -> str:
        if self.mode == "book_import" and style_id in {
            "chapter_title",
            "section_title",
        }:
            return "Heading 1"
        style = _style_record(self.custom_styles, "paragraph", style_id)
        if style_id in self._para_style_names:
            return self._para_style_names[style_id]
        fallback = {
            "normal": "Normal",
            "heading_1": "Heading 1",
            "heading_2": "Heading 2",
            "heading_3": "Heading 3",
            "block_quote": "Quote",
            "typewriter": "Typewriter",
            "chapter_title": "Chapter Title",
            "section_title": "Section Title",
            "chapter_subtitle": "Subtitle",
            "epigraph": "Epigraph",
            "epigraph_author": "Epigraph Author",
            "book_title": "Book Title",
            "book_subtitle": "Book Subtitle",
            "book_author": "Book Author",
        }.get(style_id, style.get("name") if style else "Normal")
        return _docx_style_name(style, str(fallback or "Normal"))

    def _configure_document(self) -> None:
        core = self.document.core_properties
        core.title = self.ir.meta.title or ""
        core.author = self.ir.meta.author or ""
        self.document.extended_properties.application = compile_generator()
        section = self.document.sections[0]
        section.page_width = Inches(8.5)
        section.page_height = Inches(11)
        section.left_margin = Inches(1)
        section.right_margin = Inches(1)
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        self._content_inches = 6.5
        self._install_styles()
        if self.mode == "manuscript":
            section.different_first_page_header_footer = True
            self._write_running_header(section.header)
        else:
            section.header.is_linked_to_previous = False

    def _apply_para_style_format(self, word_style: Any, style_id: str) -> None:
        attrs = resolve_style_attrs(self.custom_styles, "paragraph", style_id)
        face = self._named_family_for_para(style_id)
        if face:
            _name_style_font(word_style, face)
        size = attrs.get("font_size_pt")
        if self.mode == "manuscript" and style_id in {
            "normal",
            "heading_1",
            "heading_2",
            "heading_3",
            "block_quote",
            "chapter_title",
            "section_title",
            "chapter_subtitle",
            "epigraph",
            "epigraph_author",
            "book_title",
            "book_subtitle",
            "book_author",
        }:
            word_style.font.size = Pt(12)
        elif isinstance(size, (int, float)):
            word_style.font.size = Pt(float(size))
        if attrs.get("font_weight") and int(attrs["font_weight"]) >= 600:
            word_style.font.bold = True
        if attrs.get("italic") is True:
            word_style.font.italic = True
        if attrs.get("underline") is True:
            word_style.font.underline = True
        if self.include_colors:
            rgb = _rgb_from_token(str(attrs.get("color") or ""))
            if rgb is not None:
                word_style.font.color.rgb = rgb
        pf = word_style.paragraph_format
        if self.mode == "manuscript":
            pf.line_spacing_rule = WD_LINE_SPACING.DOUBLE
            pf.space_before = Pt(0)
            pf.space_after = Pt(0)
            pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
            if style_id == "normal":
                pf.first_line_indent = Inches(0.5)
            else:
                pf.first_line_indent = Inches(0)
        else:
            pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
            align = str(attrs.get("align") or "")
            if align in _ALIGN:
                pf.alignment = _ALIGN[align]

    def _install_styles(self) -> None:
        para_ids = [
            "normal",
            "heading_1",
            "heading_2",
            "heading_3",
            "block_quote",
            "typewriter",
            "section_title",
            "chapter_title",
            "chapter_subtitle",
            "epigraph",
            "epigraph_author",
            "book_title",
            "book_subtitle",
            "book_author",
        ]
        bucket = (self.custom_styles.get("paragraph") or {}) if self.custom_styles else {}
        if isinstance(bucket, dict):
            for style_id, style in bucket.items():
                if style_id not in para_ids and isinstance(style, dict):
                    para_ids.append(style_id)
        for style_id in para_ids:
            name = self._word_para_style(style_id)
            word_style = _ensure_style(
                self.document, name, WD_STYLE_TYPE.PARAGRAPH
            )
            self._para_style_names[style_id] = word_style.name
            mapped_id = style_id
            if self.mode == "book_import" and style_id in {
                "chapter_title",
                "section_title",
            }:
                mapped_id = "heading_1"
            self._apply_para_style_format(word_style, mapped_id)
            if style_id in _MONO_STYLE_IDS or name in {"Typewriter", "Code"}:
                _name_style_font(word_style, self._mono_face(style_id))

        char_bucket = (
            (self.custom_styles.get("character") or {}) if self.custom_styles else {}
        )
        if isinstance(char_bucket, dict):
            for style_id, style in char_bucket.items():
                if not isinstance(style, dict):
                    continue
                name = _docx_style_name(style, str(style.get("name") or style_id))
                word_style = _ensure_style(
                    self.document, name, WD_STYLE_TYPE.CHARACTER
                )
                attrs = resolve_style_attrs(self.custom_styles, "character", style_id)
                explicit = _explicit_family(style)
                if style_id == "code" or name == "Code":
                    _name_style_font(word_style, self._mono_face("code"))
                elif explicit:
                    _name_style_font(word_style, explicit)
                elif self.mode == "manuscript":
                    _name_style_font(word_style, self._body_face())
                if attrs.get("italic") is True:
                    word_style.font.italic = True
                if attrs.get("font_weight") and int(attrs["font_weight"]) >= 600:
                    word_style.font.bold = True
                if attrs.get("underline") is True:
                    word_style.font.underline = True
                if attrs.get("small_caps") is True:
                    word_style.font.small_caps = True

        if self.mode == "book_import":
            vellum = _ensure_style(
                self.document, "Vellum Monospace", WD_STYLE_TYPE.CHARACTER
            )
            _name_style_font(vellum, "Courier New")

        footnote_text = _ensure_style(
            self.document, "Footnote Text", WD_STYLE_TYPE.PARAGRAPH
        )
        _name_style_font(footnote_text, self._body_face())
        footnote_text.font.size = Pt(10 if self.mode == "book_import" else 12)
        footnote_text.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
        footnote_text.paragraph_format.space_before = Pt(0)
        footnote_text.paragraph_format.space_after = Pt(0)
        footnote_text.paragraph_format.first_line_indent = Inches(0)
        footnote_ref = _ensure_style(
            self.document, "Footnote Reference", WD_STYLE_TYPE.CHARACTER
        )
        footnote_ref.font.superscript = True
        _name_style_font(footnote_ref, self._body_face())

        normal = self.document.styles["Normal"]
        _name_style_font(normal, self._body_face())
        if self.mode == "manuscript":
            normal.font.size = Pt(12)
            normal.paragraph_format.line_spacing_rule = WD_LINE_SPACING.DOUBLE
            normal.paragraph_format.space_after = Pt(0)
            normal.paragraph_format.space_before = Pt(0)
            normal.paragraph_format.first_line_indent = Inches(0.5)
            normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT

    def _write_running_header(self, header: Any) -> None:
        paragraph = header.paragraphs[0] if header.paragraphs else header.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        surname = _author_surname(self.ir.meta.author)
        short = (self.ir.meta.title or "Untitled").strip() or "Untitled"
        run = paragraph.add_run(f"{surname} / {short} / ")
        _name_run_font(run, self._body_face())
        run.font.size = Pt(12)
        self._add_page_field(paragraph)

    def _add_page_field(self, paragraph: Any) -> None:
        run = paragraph.add_run()
        _name_run_font(run, self._body_face())
        fld_begin = OxmlElement("w:fldChar")
        fld_begin.set(qn("w:fldCharType"), "begin")
        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = " PAGE "
        fld_end = OxmlElement("w:fldChar")
        fld_end.set(qn("w:fldCharType"), "end")
        run._r.append(fld_begin)
        run._r.append(instr)
        run._r.append(fld_end)

    def _add_pageref_field(self, paragraph: Any, bookmark: str) -> None:
        run = paragraph.add_run()
        _name_run_font(run, self._body_face())
        if self.mode == "manuscript":
            run.font.size = Pt(12)
        fld_begin = OxmlElement("w:fldChar")
        fld_begin.set(qn("w:fldCharType"), "begin")
        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = f" PAGEREF {bookmark} \\h "
        fld_sep = OxmlElement("w:fldChar")
        fld_sep.set(qn("w:fldCharType"), "separate")
        cached = OxmlElement("w:t")
        cached.text = "?"
        fld_end = OxmlElement("w:fldChar")
        fld_end.set(qn("w:fldCharType"), "end")
        run._r.append(fld_begin)
        run._r.append(instr)
        run._r.append(fld_sep)
        result = paragraph.add_run()
        _name_run_font(result, self._body_face())
        if self.mode == "manuscript":
            result.font.size = Pt(12)
        result._r.append(cached)
        end_run = paragraph.add_run()
        end_run._r.append(fld_end)

    def _style_footnote_run(self, run: Any) -> None:
        _name_run_font(run, self._body_face())
        try:
            run.style = "Footnote Reference"
        except (KeyError, ValueError):
            run.font.superscript = True

    def _bookmark_run(self, run: Any, name: str) -> None:
        start = OxmlElement("w:bookmarkStart")
        start.set(qn("w:id"), str(self._bookmark_ids))
        start.set(qn("w:name"), name)
        end = OxmlElement("w:bookmarkEnd")
        end.set(qn("w:id"), str(self._bookmark_ids))
        self._bookmark_ids += 1
        run._r.addprevious(start)
        run._r.addnext(end)

    def _add_noteref_field(self, paragraph: Any, bookmark: str, number: int) -> None:
        run = paragraph.add_run()
        self._style_footnote_run(run)
        fld_begin = OxmlElement("w:fldChar")
        fld_begin.set(qn("w:fldCharType"), "begin")
        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = f" NOTEREF {bookmark} \\h \\f "
        fld_sep = OxmlElement("w:fldChar")
        fld_sep.set(qn("w:fldCharType"), "separate")
        cached = OxmlElement("w:t")
        cached.text = str(number)
        fld_end = OxmlElement("w:fldChar")
        fld_end.set(qn("w:fldCharType"), "end")
        run._r.append(fld_begin)
        run._r.append(instr)
        run._r.append(fld_sep)
        result = paragraph.add_run()
        self._style_footnote_run(result)
        result._r.append(cached)
        end_run = paragraph.add_run()
        self._style_footnote_run(end_run)
        end_run._r.append(fld_end)

    def _paragraph(self, style: str | None = None) -> Any:
        if self._first_paragraph:
            self._first_paragraph = False
            if self.document.paragraphs:
                paragraph = self.document.paragraphs[0]
                if style:
                    try:
                        paragraph.style = style
                    except (KeyError, ValueError):
                        paragraph.style = "Normal"
                return paragraph
        try:
            return self.document.add_paragraph(style=style) if style else self.document.add_paragraph()
        except (KeyError, ValueError):
            return self.document.add_paragraph()

    def _apply_run_fmt(self, run: Any, fmt: _RunFmt) -> None:
        if fmt.char_style:
            try:
                run.style = fmt.char_style
            except (KeyError, ValueError):
                pass
        if fmt.bold:
            run.bold = True
        if fmt.italic:
            run.italic = True
        if fmt.underline:
            run.underline = True
        if fmt.strike:
            run.font.strike = True
        if fmt.small_caps:
            run.font.small_caps = True
        if fmt.superscript:
            run.font.superscript = True
        if fmt.subscript:
            run.font.subscript = True
        if fmt.size_pt:
            run.font.size = Pt(fmt.size_pt)
        if fmt.color is not None and self.include_colors:
            run.font.color.rgb = fmt.color
        family = fmt.family or (
            self._body_face() if self.mode == "manuscript" else None
        )
        if family:
            _name_run_font(run, family)

    def _add_text(self, paragraph: Any, text: str, fmt: _RunFmt) -> Any | None:
        if text is None or text == "":
            return None
        run = paragraph.add_run(text)
        self._apply_run_fmt(run, fmt)
        return run

    def add_bookmark(self, paragraph: Any, fragment: str) -> None:
        name = word_bookmark(fragment)
        start = OxmlElement("w:bookmarkStart")
        start.set(qn("w:id"), str(self._bookmark_ids))
        start.set(qn("w:name"), name)
        end = OxmlElement("w:bookmarkEnd")
        end.set(qn("w:id"), str(self._bookmark_ids))
        self._bookmark_ids += 1
        paragraph._p.insert(0, start)
        paragraph._p.append(end)

    def _page_break(self) -> None:
        paragraph = self._paragraph("Normal")
        paragraph.paragraph_format.first_line_indent = Inches(0)
        run = paragraph.add_run()
        run.add_break(WD_BREAK.PAGE)

    def _scene_break_paragraph(self) -> None:
        paragraph = self._paragraph("Normal")
        paragraph.paragraph_format.first_line_indent = Inches(0)
        if self.mode == "manuscript":
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            text = "#"
        else:
            paragraph.alignment = (
                WD_ALIGN_PARAGRAPH.LEFT
                if self.scene_break == "atticus"
                else WD_ALIGN_PARAGRAPH.CENTER
            )
            text = "***"
        fmt = _RunFmt()
        fmt.family = self._body_face()
        self._add_text(paragraph, text, fmt)

    def _emit_plain_paragraph(
        self,
        text: str,
        *,
        style: str = "Normal",
        align: str | None = None,
        no_indent: bool = False,
    ) -> Any:
        paragraph = self._paragraph(style)
        if align and align in _ALIGN:
            paragraph.alignment = _ALIGN[align]
        if no_indent or self.mode == "book_import":
            if no_indent:
                paragraph.paragraph_format.first_line_indent = Inches(0)
        fmt = _RunFmt()
        fmt.family = self._body_face()
        if self.mode == "manuscript":
            fmt.size_pt = 12
        self._add_text(paragraph, text, fmt)
        return paragraph

    def write(self) -> Document:
        if self.mode == "manuscript":
            self._write_manuscript_title()
        self._write_dedication()
        for page in self.ir.front_pages:
            self._write_matter_page(page, first_after_title=False)
        for page in self.ir.pages:
            if page.kind == "section":
                self._write_section(page)
            elif page.kind == "chapter":
                self._write_chapter(page)
            else:
                self._write_matter_page(page, first_after_title=False)
        html_chunks = [p.body_html for p in self.ir.front_pages] + [
            p.body_html for p in self.ir.pages
        ]
        if collect_emoji_clusters(html_chunks):
            self.warnings.append(
                "DOCX compile leaves color emoji as Unicode; emoji fonts are not embedded"
            )
        if self.mode == "book_import" and self._saw_image:
            self.warnings.append(
                "Atticus often prefers images added after import"
            )
        return self.document

    def _emit_contact_paragraph(self, text: str) -> Any:
        paragraph = self._emit_plain_paragraph(
            text, align="left", no_indent=True
        )
        paragraph.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
        paragraph.paragraph_format.space_before = Pt(0)
        paragraph.paragraph_format.space_after = Pt(0)
        return paragraph

    def _write_manuscript_title(self) -> None:
        meta = self.ir.meta
        contact_lines = _manuscript_contact_lines(meta)
        for line in contact_lines:
            self._emit_contact_paragraph(line)
        title = self._emit_plain_paragraph(
            meta.title or "Untitled",
            style=self._word_para_style("book_title"),
            align="center",
            no_indent=True,
        )
        if contact_lines:
            title.paragraph_format.space_before = Pt(72)
        if meta.subtitle:
            subtitle = self._emit_plain_paragraph(
                meta.subtitle,
                style=self._word_para_style("book_subtitle"),
                align="center",
                no_indent=True,
            )
            subtitle.paragraph_format.space_before = Pt(12)
        if meta.author:
            author = self._emit_plain_paragraph(
                meta.author,
                style=self._word_para_style("book_author"),
                align="center",
                no_indent=True,
            )
            author.paragraph_format.space_before = Pt(12)
        count = _word_count(self.ir)
        words = self._emit_plain_paragraph(
            f"Word count: {count}",
            align="center",
            no_indent=True,
        )
        words.paragraph_format.space_before = Pt(12)
        self._page_break()

    def _write_dedication(self) -> None:
        text = (self.ir.meta.dedication or "").strip()
        if not text:
            return
        heading = "Dedication"
        if self.mode == "book_import":
            self._emit_heading(heading, bookmark=None, page_break=True)
        else:
            self._emit_plain_paragraph(
                heading, align="center", no_indent=True
            )
        for block in re.split(r"\n\s*\n", text):
            line = " ".join(part.strip() for part in block.splitlines() if part.strip())
            if line:
                self._emit_plain_paragraph(line, align="center", no_indent=True)
        if self.mode == "manuscript":
            self._page_break()

    def _emit_heading(
        self,
        text: str,
        *,
        bookmark: str | None,
        page_break: bool,
        style_id: str = "chapter_title",
    ) -> Any:
        if page_break:
            self._page_break()
        style = (
            "Heading 1"
            if self.mode == "book_import"
            else self._word_para_style(style_id)
        )
        paragraph = self._paragraph(style)
        paragraph.paragraph_format.first_line_indent = Inches(0)
        if self.mode == "manuscript":
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        fmt = _RunFmt()
        fmt.family = self._named_family_for_para(style_id) or self._body_face()
        if self.mode == "manuscript":
            fmt.size_pt = 12
        self._add_text(paragraph, html.unescape(text or ""), fmt)
        if bookmark:
            self.add_bookmark(paragraph, bookmark)
        return paragraph

    def _write_section(self, page: CompilePage) -> None:
        self._part_index += 1
        title = html.unescape(page.heading_html or page.title or "").strip()
        if self.mode == "manuscript":
            heading = title or f"Part {self._part_index}"
            self._emit_heading(
                heading, bookmark=None, page_break=True, style_id="section_title"
            )
        else:
            if re.match(r"(?i)^part\b", title):
                heading = title
            elif title:
                heading = f"Part {self._part_index}: {title}"
            else:
                heading = f"Part {self._part_index}"
            self._emit_heading(heading, bookmark=None, page_break=True)
        self._write_chapter_chrome(page)

    def _write_chapter(self, page: CompilePage) -> None:
        self._emit_heading(
            page.heading_html or page.title or "Chapter",
            bookmark=f"rq-chapter-{page.id}",
            page_break=True,
        )
        self._write_chapter_chrome(page)
        if page.header_image_zip:
            self._emit_image_src(page.header_image_zip, align="center", width="70%")
        self._write_body(page)

    def _write_matter_page(self, page: CompilePage, *, first_after_title: bool) -> None:
        del first_after_title
        title = html.unescape(page.heading_html or page.title or "").strip()
        bookmark = f"rq-scene-{page.id}"
        if self.mode == "book_import":
            self._emit_heading(title or "Matter", bookmark=bookmark, page_break=True)
        else:
            if title:
                paragraph = self._emit_plain_paragraph(
                    title, align="center", no_indent=True
                )
                self.add_bookmark(paragraph, bookmark)
            else:
                paragraph = self._paragraph("Normal")
                self.add_bookmark(paragraph, bookmark)
        self._write_body(page)

    def _write_chapter_chrome(self, page: CompilePage) -> None:
        if page.subtitle:
            paragraph = self._paragraph(self._word_para_style("chapter_subtitle"))
            paragraph.paragraph_format.first_line_indent = Inches(0)
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            fmt = _RunFmt()
            fmt.italic = True
            fmt.family = self._body_face()
            self._add_text(paragraph, page.subtitle, fmt)
        if page.epigraph_quote:
            paragraph = self._paragraph(self._word_para_style("epigraph"))
            paragraph.paragraph_format.first_line_indent = Inches(0)
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            fmt = _RunFmt()
            fmt.italic = True
            fmt.family = self._body_face()
            self._add_text(paragraph, page.epigraph_quote, fmt)
        if page.epigraph_attribution:
            paragraph = self._paragraph(self._word_para_style("epigraph_author"))
            paragraph.paragraph_format.first_line_indent = Inches(0)
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            fmt = _RunFmt()
            fmt.family = self._body_face()
            self._add_text(paragraph, page.epigraph_attribution, fmt)

    def _write_body(self, page: CompilePage) -> None:
        self._page_key = page.id
        body, notes = _extract_footnotes(page.body_html)
        body = rewrite_xrefs(body, self.ir, mode="docx", settings=self.settings)
        self._notes = {
            fn_id: rewrite_xrefs(inner, self.ir, mode="docx", settings=self.settings)
            for fn_id, inner in notes.items()
        }
        self._fn_marks = {}
        root = parse_html_fragment(body)
        self._emit_blocks(root)

    def _emit_blocks(self, node: HtmlNode) -> None:
        for child in node.children:
            if isinstance(child, str):
                text = child.strip()
                if text:
                    self._emit_plain_paragraph(text)
                continue
            self._emit_block(child)

    def _emit_block(self, node: HtmlNode) -> None:
        tag = node.tag
        if tag in {"script", "style"}:
            return
        if tag == "div" and node.attrs.get("data-rq-footnotes"):
            return
        if tag == "aside" and node.attrs.get("data-rq-fn-id"):
            return
        if tag in {"p", "h1", "h2", "h3"}:
            if self._paragraph_has_block(node):
                self._emit_mixed_paragraph(node)
            else:
                self._emit_paragraph(node)
            return
        if tag == "pre":
            self._emit_pre(node)
            return
        if tag == "blockquote":
            self._emit_blockquote(node)
            return
        if tag in {"ul", "ol"}:
            self._emit_list(node, ordered=(tag == "ol"), level=1)
            return
        if tag == "table":
            self._emit_table(node)
            return
        if tag == "figure" or (tag == "span" and "data-rq-figure" in node.attrs):
            self._emit_figure(node)
            return
        if tag == "img":
            self._emit_image_node(node)
            return
        if tag == "hr":
            self._emit_break(node)
            return
        if tag in {"div", "section", "article", "span"}:
            self._emit_blocks(node)
            return
        self._emit_blocks(node)

    def _paragraph_has_block(self, node: HtmlNode) -> bool:
        for child in node.children:
            if isinstance(child, HtmlNode) and (
                child.tag in {"figure", "ul", "ol", "table", "pre", "blockquote", "img"}
                or (child.tag == "span" and "data-rq-figure" in child.attrs)
            ):
                return True
        return False

    def _emit_mixed_paragraph(self, node: HtmlNode) -> None:
        inline: list[HtmlNode | str] = []

        def flush() -> None:
            if not inline:
                return
            fake = HtmlNode(node.tag, dict(node.attrs), list(inline))
            self._emit_paragraph(fake)
            inline.clear()

        for child in node.children:
            if isinstance(child, HtmlNode) and (
                child.tag in {"figure", "ul", "ol", "table", "pre", "blockquote", "img"}
                or (child.tag == "span" and "data-rq-figure" in child.attrs)
            ):
                flush()
                self._emit_block(child)
            else:
                inline.append(child)
        flush()

    def _style_id_for_paragraph(self, node: HtmlNode) -> str:
        named = node.attrs.get("data-rq-style")
        if named:
            return named
        if node.tag == "h1":
            return "heading_1"
        if node.tag == "h2":
            return "heading_2"
        if node.tag == "h3":
            return "heading_3"
        if node.tag == "pre":
            return "typewriter"
        return "normal"

    def _emit_paragraph(self, node: HtmlNode) -> None:
        style_id = self._style_id_for_paragraph(node)
        word_style = self._word_para_style(style_id)
        paragraph = self._paragraph(word_style)
        if style_id != "normal":
            paragraph.paragraph_format.first_line_indent = Inches(0)
        fmt = _RunFmt()
        fmt.family = self._named_family_for_para(style_id) or (
            self._body_face() if self.mode == "manuscript" else None
        )
        if style_id in _MONO_STYLE_IDS:
            fmt.family = self._mono_face(style_id)
            if self.mode == "book_import":
                fmt.char_style = "Vellum Monospace"
        attrs = resolve_style_attrs(self.custom_styles, "paragraph", style_id)
        if attrs.get("italic") is True:
            fmt.italic = True
        if attrs.get("font_weight") and int(attrs["font_weight"]) >= 600:
            fmt.bold = True
        if self.include_colors:
            fmt.color = _rgb_from_token(str(attrs.get("color") or ""))
        self._emit_inlines(paragraph, node, fmt)
        ident = node.attrs.get("id") or ""
        if ident:
            self.add_bookmark(paragraph, ident)
        anchor = node.attrs.get("data-rq-anchor")
        if anchor:
            self.add_bookmark(paragraph, f"rq-{anchor}")

    def _emit_pre(self, node: HtmlNode) -> None:
        style_id = node.attrs.get("data-rq-style") or "typewriter"
        paragraph = self._paragraph(self._word_para_style(style_id))
        paragraph.paragraph_format.first_line_indent = Inches(0)
        fmt = _RunFmt()
        fmt.family = self._mono_face(style_id)
        if self.mode == "book_import":
            fmt.char_style = "Vellum Monospace"
        text = self._raw_text(node).replace("\r\n", "\n").replace("\r", "\n")
        lines = text.split("\n")
        for i, line in enumerate(lines):
            if i:
                run = paragraph.add_run()
                run.add_break()
            self._add_text(paragraph, line, fmt)

    def _emit_blockquote(self, node: HtmlNode) -> None:
        emitted = False
        for child in node.children:
            if isinstance(child, HtmlNode) and child.tag == "p":
                child.attrs.setdefault("data-rq-style", "block_quote")
                self._emit_paragraph(child)
                emitted = True
            elif isinstance(child, str) and child.strip():
                fake = HtmlNode("p", {"data-rq-style": "block_quote"}, [child])
                self._emit_paragraph(fake)
                emitted = True
            elif isinstance(child, HtmlNode):
                self._emit_block(child)
                emitted = True
        if not emitted:
            self._emit_plain_paragraph("", style=self._word_para_style("block_quote"))

    def _style_num_id(self, style_name: str) -> int | None:
        try:
            style = self.document.styles[style_name]
        except KeyError:
            return None
        p_pr = style._element.pPr
        if p_pr is None or p_pr.numPr is None or p_pr.numPr.numId is None:
            return None
        return int(p_pr.numPr.numId.val)

    def _restart_numbering(self, style_name: str, start: int) -> int | None:
        """Give this ordered list its own Word numbering sequence."""
        base = self._style_num_id(style_name)
        if base is None:
            return None
        try:
            numbering = (
                self.document.part.numbering_part.numbering_definitions._numbering
            )
            source = numbering.num_having_numId(base)
            created = numbering.add_num(source.abstractNumId.val)
            override = created.add_lvlOverride(0)
            override.get_or_add_startOverride().val = start
            return int(created.numId)
        except Exception:
            return None

    def _apply_list_numbering(self, paragraph: Any, num_id: int) -> None:
        num_pr = paragraph._p.get_or_add_pPr().get_or_add_numPr()
        num_pr.get_or_add_ilvl().val = 0
        num_pr.get_or_add_numId().val = num_id

    def _emit_list(self, node: HtmlNode, *, ordered: bool, level: int) -> None:
        style = "List Number" if ordered else "List Bullet"
        if level > 1:
            style = f"{style} {min(level, 3)}"
        num_id = self._restart_numbering(style, _ol_start(node)) if ordered else None
        for child in node.children:
            if not isinstance(child, HtmlNode) or child.tag != "li":
                continue
            paragraph = self._paragraph(style)
            paragraph.paragraph_format.first_line_indent = Inches(0)
            if num_id is not None:
                self._apply_list_numbering(paragraph, num_id)
            fmt = _RunFmt()
            fmt.family = self._body_face() if self.mode == "manuscript" else None
            nested: list[HtmlNode] = []
            for item in child.children:
                if isinstance(item, HtmlNode) and item.tag in {"ul", "ol"}:
                    nested.append(item)
                elif isinstance(item, HtmlNode) and item.tag == "p":
                    self._emit_inlines(paragraph, item, fmt)
                elif isinstance(item, HtmlNode):
                    self._emit_inline_node(paragraph, item, fmt)
                elif isinstance(item, str):
                    self._add_text(paragraph, _flow_text(item), fmt)
            for nest in nested:
                self._emit_list(nest, ordered=(nest.tag == "ol"), level=level + 1)

    def _table_rows(self, node: HtmlNode) -> list[list[HtmlNode]]:
        rows: list[list[HtmlNode]] = []

        def walk(n: HtmlNode) -> None:
            if n.tag == "tr":
                cells = [
                    child
                    for child in n.children
                    if isinstance(child, HtmlNode) and child.tag in {"td", "th"}
                ]
                if cells:
                    rows.append(cells)
                return
            for child in n.children:
                if isinstance(child, HtmlNode):
                    walk(child)

        walk(node)
        return rows

    def _emit_table(self, node: HtmlNode) -> None:
        rows = self._table_rows(node)
        if not rows:
            return
        cols = max(len(row) for row in rows)
        table = self.document.add_table(rows=len(rows), cols=cols)
        table.style = "Table Grid"
        for r_idx, row in enumerate(rows):
            for c_idx in range(cols):
                cell = table.rows[r_idx].cells[c_idx]
                cell.text = ""
                paragraph = cell.paragraphs[0]
                paragraph.paragraph_format.first_line_indent = Inches(0)
                if c_idx >= len(row):
                    continue
                fmt = _RunFmt()
                fmt.family = self._body_face() if self.mode == "manuscript" else None
                if row[c_idx].tag == "th":
                    fmt.bold = True
                self._emit_cell(paragraph, row[c_idx], fmt)

    def _emit_cell(self, paragraph: Any, cell: HtmlNode, fmt: _RunFmt) -> None:
        first = True
        for child in cell.children:
            if isinstance(child, HtmlNode) and child.tag == "p":
                target = paragraph if first else cell_add_paragraph(paragraph)
                first = False
                self._emit_inlines(target, child, fmt)
            elif isinstance(child, HtmlNode):
                self._emit_inline_node(paragraph, child, fmt)
            elif isinstance(child, str):
                self._add_text(paragraph, child, fmt)

    def _emit_figure(self, node: HtmlNode) -> None:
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
        align = (node.attrs.get("data-align") or "center").lower()
        width = node.attrs.get("data-width") or "90%"
        if img is not None:
            self._emit_image_src(
                img.attrs.get("src") or "",
                align=align,
                width=width,
                alt=img.attrs.get("alt") or "",
            )
        if caption.strip():
            paragraph = self._emit_plain_paragraph(
                caption.strip(), align=align if align in _ALIGN else "center", no_indent=True
            )
            for run in paragraph.runs:
                run.italic = True

    def _emit_image_node(self, node: HtmlNode) -> None:
        self._emit_image_src(
            node.attrs.get("src") or "",
            align="center",
            width="90%",
            alt=node.attrs.get("alt") or "",
        )

    def _emit_image_src(
        self,
        src: str,
        *,
        align: str,
        width: str,
        alt: str = "",
    ) -> None:
        path = _image_fs_path(self.root, self.ir, src)
        paragraph = self._paragraph("Normal")
        paragraph.paragraph_format.first_line_indent = Inches(0)
        if align in _ALIGN:
            paragraph.alignment = _ALIGN[align]
        if path is None:
            if alt:
                self._add_text(paragraph, alt, _RunFmt())
            return
        self._saw_image = True
        inches = _figure_width_inches(width, self._content_inches)
        run = paragraph.add_run()
        try:
            run.add_picture(str(path), width=Inches(inches))
        except Exception:
            self.warnings.append(f"DOCX skipped image: {path.name}")
            if alt:
                self._add_text(paragraph, alt, _RunFmt())

    def _emit_break(self, node: HtmlNode) -> None:
        kind = (node.attrs.get("data-rq-break") or "spacer").lower()
        if kind == "page":
            self._page_break()
            return
        if kind in {"minor", "major"}:
            self._scene_break_paragraph()
            return

    def _emit_inlines(self, paragraph: Any, node: HtmlNode, fmt: _RunFmt) -> None:
        for child in node.children:
            if isinstance(child, str):
                self._add_text(paragraph, _flow_text(child), fmt)
            else:
                self._emit_inline_node(paragraph, child, fmt)

    def _emit_inline_node(self, paragraph: Any, node: HtmlNode, fmt: _RunFmt) -> None:
        tag = node.tag
        if tag in {"script", "style"}:
            return
        if tag == "br":
            run = paragraph.add_run()
            run.add_break()
            return
        if tag == "sup" and node.attrs.get("data-rq-fn-ref"):
            self._emit_footnote_ref(paragraph, node.attrs["data-rq-fn-ref"])
            return
        if tag == "span" and (
            node.attrs.get("id", "").startswith("rq-")
            or node.attrs.get("data-rq-scene")
        ):
            ident = node.attrs.get("id") or f"rq-scene-{node.attrs.get('data-rq-scene')}"
            self.add_bookmark(paragraph, ident)
            self._emit_inlines(paragraph, node, fmt)
            return
        if tag == "span" and node.attrs.get("data-rq-anchor"):
            self.add_bookmark(paragraph, f"rq-{node.attrs['data-rq-anchor']}")
            self._emit_inlines(paragraph, node, fmt)
            return
        if tag in {"span", "code"} and (
            node.attrs.get("data-rq-char-style") or tag == "code"
        ):
            char_id = node.attrs.get("data-rq-char-style") or "code"
            next_fmt = self._fmt_for_char(fmt, char_id, node)
            self._emit_inlines(paragraph, node, next_fmt)
            return
        next_fmt = fmt.copy()
        color = _color_from_classes(node.attrs)
        if color is not None:
            next_fmt.color = color
        if tag in {"em", "i"}:
            next_fmt.italic = True
            self._emit_inlines(paragraph, node, next_fmt)
            return
        if tag in {"strong", "b"}:
            next_fmt.bold = True
            self._emit_inlines(paragraph, node, next_fmt)
            return
        if tag == "u":
            next_fmt.underline = True
            self._emit_inlines(paragraph, node, next_fmt)
            return
        if tag in {"s", "strike", "del"}:
            next_fmt.strike = True
            self._emit_inlines(paragraph, node, next_fmt)
            return
        if tag == "sup":
            next_fmt.superscript = True
            self._emit_inlines(paragraph, node, next_fmt)
            return
        if tag == "sub":
            next_fmt.subscript = True
            self._emit_inlines(paragraph, node, next_fmt)
            return
        if tag == "a":
            self._emit_link(paragraph, node, next_fmt)
            return
        if tag == "img":
            self._emit_image_node(node)
            return
        if tag == "span" and "data-rq-figure" in node.attrs:
            self._emit_figure(node)
            return
        self._emit_inlines(paragraph, node, next_fmt)

    def _fmt_for_char(self, base: _RunFmt, char_id: str, node: HtmlNode) -> _RunFmt:
        fmt = base.copy()
        style = _style_record(self.custom_styles, "character", char_id)
        attrs = resolve_style_attrs(self.custom_styles, "character", char_id)
        if attrs.get("italic") is True or char_id == "emphasis":
            fmt.italic = True
        if (attrs.get("font_weight") and int(attrs["font_weight"]) >= 600) or char_id == "strong_emphasis":
            fmt.bold = True
        if attrs.get("underline") is True:
            fmt.underline = True
        if attrs.get("small_caps") is True:
            fmt.small_caps = True
        explicit = _explicit_family(style)
        if char_id == "code" or node.tag == "code":
            fmt.family = self._mono_face("code")
            if self.mode == "book_import":
                fmt.char_style = "Vellum Monospace"
        elif self.mode == "manuscript" and explicit and style and not style.get("builtin"):
            fmt.family = explicit
        elif explicit and self.mode == "book_import":
            fmt.family = explicit
        if style:
            name = _docx_style_name(style, str(style.get("name") or char_id))
            if self.mode != "book_import" or char_id not in {"emphasis", "strong_emphasis"}:
                if name not in {"Emphasis", "Strong"} or self.mode != "book_import":
                    fmt.char_style = name
        if self.include_colors:
            rgb = _rgb_from_token(str(attrs.get("color") or ""))
            if rgb is not None:
                fmt.color = rgb
        color = _color_from_classes(node.attrs)
        if color is not None:
            fmt.color = color
        return fmt

    def _emit_link(self, paragraph: Any, node: HtmlNode, fmt: _RunFmt) -> None:
        href = html.unescape(node.attrs.get("href") or "").strip()
        label = "".join(self._collect_text(node)).strip() or href
        if not href:
            self._emit_inlines(paragraph, node, fmt)
            return
        try:
            if href.startswith("#"):
                bookmark = word_bookmark(href[1:])
                hyperlink = paragraph.add_hyperlink(label, fragment=bookmark)
            else:
                bookmark = ""
                hyperlink = paragraph.add_hyperlink(label, address=href)
            for run in hyperlink.runs:
                self._apply_run_fmt(run, fmt)
            if bookmark and self.mode == "manuscript":
                comma = paragraph.add_run(", page ")
                self._apply_run_fmt(comma, fmt)
                self._add_pageref_field(paragraph, bookmark)
        except Exception:
            self._add_text(paragraph, label, fmt)

    def _emit_footnote_ref(self, paragraph: Any, fn_id: str) -> None:
        key = f"{self._page_key}:{fn_id}"
        mark = self._fn_marks.get(key)
        if mark is not None:
            bookmark, number = mark
            self._add_noteref_field(paragraph, bookmark, number)
            return
        inner = self._notes.get(fn_id) or ""
        footnote = self.document.footnotes.add_footnote("")
        self._fill_footnote(footnote, inner)
        number = self._next_fn_number
        self._next_fn_number += 1
        bookmark = word_bookmark(f"fnref_{self._page_key}_{fn_id}")
        self._fn_marks[key] = (bookmark, number)
        run = paragraph.add_run()
        self._style_footnote_run(run)
        run.add_footnote_reference(footnote)
        self._bookmark_run(run, bookmark)

    def _prepare_footnote(self, footnote: Any) -> None:
        paragraph = footnote.paragraphs[0]
        try:
            paragraph.style = "Footnote Text"
        except (KeyError, ValueError):
            pass
        paragraph.paragraph_format.first_line_indent = Inches(0)
        spacer = paragraph.add_run(" ")
        _name_run_font(spacer, self._body_face())

    def _fill_footnote(self, footnote: Any, inner_html: str) -> None:
        self._prepare_footnote(footnote)
        root = parse_html_fragment(inner_html)
        first = True
        for child in root.children:
            paragraph = footnote.paragraphs[0] if first else footnote.add_paragraph()
            first = False
            try:
                paragraph.style = "Footnote Text"
            except (KeyError, ValueError):
                pass
            fmt = _RunFmt()
            fmt.family = self._body_face() if self.mode == "manuscript" else None
            if isinstance(child, str):
                self._add_text(paragraph, _flow_text(child), fmt)
            elif child.tag == "p":
                self._emit_inlines(paragraph, child, fmt)
            else:
                self._emit_inline_node(paragraph, child, fmt)
        if first:
            footnote.paragraphs[0].add_run("")

    def _collect_text(self, node: HtmlNode) -> list[str]:
        out: list[str] = []
        for child in node.children:
            if isinstance(child, str):
                out.append(child)
            else:
                out.extend(self._collect_text(child))
        return out

    def _raw_text(self, node: HtmlNode) -> str:
        return "".join(self._collect_text(node))


def cell_add_paragraph(paragraph: Any) -> Any:
    cell = paragraph._parent
    return cell.add_paragraph()


def render_docx(
    project_slug: str,
    *,
    job_id: str,
    settings: Settings | None = None,
    progress: ProgressCb | None = None,
    include_ids: set[str] | None = None,
    config_override: dict[str, Any] | None = None,
    ir: CompileIR | None = None,
) -> Path:
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    config = dict(ProjectService(settings).get(project_slug))
    apply_config_override(config, config_override)

    def report(pct: int, msg: str) -> None:
        if progress:
            progress(pct, msg)

    report(5, "Building manuscript IR")
    if ir is None:
        ir = build_compile_ir(
            project_slug,
            settings=settings,
            include_ids=include_ids,
            config_override=config_override,
        )
    else:
        ir = deepcopy(ir)

    report(25, "Expanding placeholders")
    _expand_ir(ir)

    report(55, "Writing Word document")
    writer = DocxWriter(root=root, ir=ir, config=config, settings=settings)
    document = writer.write()
    ir.warnings.extend(
        warning for warning in writer.warnings if warning not in ir.warnings
    )

    out_dir = root / "_exports" / job_id
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{job_id}.docx"
    document.save(path)
    if writer.docx.get("docx_embed_fonts"):
        from app.compile.docx_fonts import embed_docx_fonts

        report(85, "Embedding fonts")
        project_fonts = (
            config.get("project_fonts")
            if isinstance(config.get("project_fonts"), list)
            else None
        )
        embed_docx_fonts(
            path,
            mode=writer.mode,
            project_root=root,
            project_fonts=project_fonts,
            warnings=ir.warnings,
        )
    report(100, "Done")
    return path


def compile_docx(
    project_slug: str,
    job_id: str,
    settings: Settings | None = None,
    progress: ProgressCb | None = None,
    include_ids: set[str] | None = None,
    config_override: dict[str, Any] | None = None,
    ir: CompileIR | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    docx_path = render_docx(
        project_slug,
        job_id=job_id,
        settings=settings,
        progress=progress,
        include_ids=include_ids,
        config_override=config_override,
        ir=ir,
    )
    try:
        cfg = ProjectService(settings).get(project_slug)
    except FileNotFoundError:
        cfg = {}
    if config_override:
        apply_config_override(cfg, config_override)
    book_title = str(cfg.get("book_title") or "").strip()
    title = book_title or str(cfg.get("title") or "") or project_slug
    artifact_name = f"{download_basename(title, fallback=project_slug)}.docx"
    return {
        "artifact_path": str(docx_path),
        "artifact_name": artifact_name,
        "size": docx_path.stat().st_size if docx_path.is_file() else 0,
    }
