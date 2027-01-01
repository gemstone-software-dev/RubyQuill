"""Print interior PDF via Typst and prepared workdir assets."""

from __future__ import annotations

import html
import re
import shutil
from copy import deepcopy
from pathlib import Path
from typing import Any, Callable

from app.compile.config_override import apply_config_override
from app.compile.isbns import isbn_display_lines, isbns_present
from app.compile.emoji_export import collect_emoji_clusters, resolve_emoji_fonts
from app.compile.generator import compile_generator
from app.compile.ir import (
    CompileIR,
    CompilePage,
    TocEntry,
    _STOCK_MAJOR_ORNAMENT,
    _STOCK_MAJOR_ORNAMENT_KEY,
    base_placeholder_values,
    build_compile_ir,
)
from app.compile.placeholders import (
    adapt_role_paragraph_html,
    expand_placeholders,
    normalize_var_spans_to_tokens,
    split_plain_paragraphs,
)
from app.compile.semantic_mono import ensure_semantic_mono_html
from app.compile.print_fonts import faces_with_smcp, prepare_print_fonts
from app.compile.print_images import prepare_print_image, prepare_stock_ornament
from app.compile.drop_caps import TYPST_DROP_CAP, DropCaps, resolve_drop_caps
from app.compile.print_links import (
    PrintUrlCollector,
    UrlNote,
    html_has_url_notes,
    rewrite_print_links,
)
from app.compile.print_qr import QR_SIZE_MM, write_url_qr_svgs
from app.compile.print_settings import (
    format_pt,
    inside_margin_inches,
    apply_large_print_styles,
    compile_print_settings,
    page_geometry,
    print_type_metrics,
    resolve_toc_tracking,
    scale_print_styles,
)
from app.compile.typst_html import (
    _align_wrap,
    _par_args,
    _style_attrs,
    apply_text_style,
    escape_typst,
    html_to_typst,
    resolve_print_footnote_placement,
    typst_label,
)
from app.compile.xrefs import rewrite_xrefs
from app.config import Settings, get_settings
from app.fs.paths import resolve_project
from app.fs.project import ProjectService
from app.fs.styles import with_paragraph_gap

ProgressCb = Callable[[int, str], None]

_IMG_SRC_RE = re.compile(r'(<img\b[^>]*\bsrc=")([^"]+)(")', re.I)
_PAGE_OBJ_RE = re.compile(rb"/Type\s*/Page(?!\s*s)")


def pdf_page_count(path: Path) -> int:
    data = path.read_bytes()
    count = len(_PAGE_OBJ_RE.findall(data))
    return count or 1


def _chapter_label(page: CompilePage) -> str:
    if page.kind == "chapter":
        return typst_label(f"rq-chapter-{page.id}")
    if page.kind == "section":
        return typst_label(f"rq-section-{page.id}")
    return typst_label(f"rq-page-{page.id}")


def _plain(text: str | None) -> str:
    return escape_typst(html.unescape(text or "").strip())


def _rewrite_prepared_images(html_text: str, image_hrefs: dict[str, str]) -> str:
    def _repl(match: re.Match[str]) -> str:
        prefix, src, suffix = match.group(1), match.group(2), match.group(3)
        name = src.rsplit("/", 1)[-1]
        mapped = image_hrefs.get(name)
        if not mapped:
            return match.group(0)
        return f"{prefix}{mapped}{suffix}"

    return _IMG_SRC_RE.sub(_repl, html_text or "")


def _prepare_workdir_images(
    *,
    root: Path,
    ir: CompileIR,
    dest_dir: Path,
    interior: str,
) -> dict[str, str]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    hrefs: dict[str, str] = {}
    used: set[str] = set()
    for rel, zip_rel in ir.image_map.items():
        if rel == _STOCK_MAJOR_ORNAMENT_KEY:
            src = _STOCK_MAJOR_ORNAMENT
        else:
            src = root / rel
            if not src.is_file():
                src = root / "assets" / "images" / Path(rel).name
        if not src.is_file():
            continue
        orig_name = Path(zip_rel).name
        stem = Path(orig_name).stem
        n = 2
        candidate = stem
        while candidate in used:
            candidate = f"{stem}-{n}"
            n += 1
        used.add(candidate)
        dest = prepare_print_image(src, dest_dir, interior=interior, stem=candidate)
        href = f"images/{dest.name}"
        hrefs[orig_name] = href
        hrefs[zip_rel] = href
        hrefs[dest.name] = href
    ornament = prepare_stock_ornament(dest_dir, interior=interior)
    hrefs["rq-major-break.svg"] = f"images/{ornament.name}"
    hrefs["rq-major-break.png"] = f"images/{ornament.name}"
    hrefs["rq-major-break.jpg"] = f"images/{ornament.name}"
    return hrefs


def _flatten_fonts(font_files: list[Path], dest_dir: Path) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    for i, src in enumerate(font_files):
        if not src.is_file():
            continue
        dest = dest_dir / f"{src.parent.name}-{src.stem}-{i}{src.suffix}"
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)


def _typst_string(text: str) -> str:
    return '"' + (text or "").replace("\\", "\\\\").replace('"', '\\"') + '"'


def _typst_preamble(
    *,
    geometry: dict[str, float | bool],
    interior: str,
    emoji_mono: str,
    emoji_color: str,
    body_font: str,
    extra_fonts: list[str] | None = None,
    footnote_marker_style: str = "ordinal",
    print_cfg: dict[str, Any] | None = None,
    book_title: str = "",
    book_author: str = "",
    type_metrics: dict[str, float] | None = None,
) -> str:
    fill = 'cmyk(0%, 0%, 0%, 100%)' if interior == "color" else "black"
    fonts: list[str] = []
    for name in [body_font, *(extra_fonts or []), emoji_mono]:
        cleaned = str(name or "").strip()
        if cleaned and cleaned not in fonts:
            fonts.append(cleaned)
    if interior == "color" and emoji_color not in fonts:
        fonts.append(emoji_color)
    font_list = ", ".join(f'"{name}"' for name in fonts)
    numbering = "*" if footnote_marker_style == "symbol" else "1"
    cfg = print_cfg or {}
    front_folios = str(cfg.get("front_matter_folios") or "none")
    folio_placement = str(cfg.get("folio_placement") or "bottom-center")
    running_headers = bool(cfg.get("running_headers", True))
    title_lit = _typst_string(book_title)
    author_lit = _typst_string(book_author)
    headers_lit = "true" if running_headers else "false"
    metrics = type_metrics or print_type_metrics(None, cfg)
    chrome_pt = format_pt(metrics["chrome_pt"])
    folio_pt = format_pt(metrics.get("folio_pt", metrics["chrome_pt"]))
    note_pt = format_pt(metrics.get("note_pt", metrics["chrome_pt"]))
    body_pt = format_pt(metrics["body_pt"])
    leading_em = format_pt(metrics["leading_em"])
    large_print = bool(cfg.get("large_print"))
    hyphenate = "false" if large_print else "true"
    body_indent = "0em" if large_print else "1.5em"
    folio_weight = ', weight: "bold"' if large_print else ""
    header_ascent = "  header-ascent: 50%," if large_print else None
    footer_descent = "  footer-descent: 50%," if large_print else None
    generator_lit = _typst_string(compile_generator())
    return "\n".join(
        [
            "#set document(",
            f"  title: {title_lit},",
            f"  author: {author_lit},",
            f"  description: {generator_lit},",
            ")",
            f'#let rq-front-folios = "{front_folios}"',
            f'#let rq-folio-placement = "{folio_placement}"',
            f"#let rq-running-headers = {headers_lit}",
            f"#let rq-book-title = {title_lit}",
            f"#let rq-book-author = {author_lit}",
            '#let rq-region = state("rq-region", "plain")',
            "#let rq-page-has(mark) = query(mark).any(it => it.location().page() == here().page())",
            f"#let rq-page-top = {geometry['top']}in",
            f"#let rq-page-bottom = {geometry['bottom']}in",
            f"#let rq-page-height = {geometry['height']}in",
            f"#let rq-text-width = {float(geometry['width']) - float(geometry['inside']) - float(geometry['outside'])}in",
            "#let rq-at-page-top() = here().position().y <= rq-page-top + 3pt",
            "#let rq-links-room(y) = rq-page-height - rq-page-bottom - y",
            "#let rq-plain-page() = [#metadata(\"plain\") <rq-plain>]",
            "#let rq-opener-page() = [#metadata(\"opener\") <rq-opener>]",
            "#let rq-blank-page() = [#metadata(\"blank\") <rq-blank>]",
            "#let rq-suppress-chrome() = {",
            "  rq-page-has(<rq-plain>) or rq-page-has(<rq-blank>) or rq-page-has(<rq-opener>)",
            "}",
            "#let rq-folio-text() = {",
            "  let region = rq-region.get()",
            "  let n = counter(page).get().first()",
            '  if region == "body" {',
            '    numbering("1", n)',
            '  } else if region == "front" and rq-front-folios == "roman" {',
            '    numbering("i", n)',
            "  } else {",
            "    none",
            "  }",
            "}",
            "#let rq-folio-mark(folio) = {",
            f"  set text(size: {folio_pt}pt{folio_weight})",
            "  folio",
            "}",
            "#let rq-print-xref(lab, body) = context {",
            "  let found = query(lab)",
            "  let folio = if found.len() > 0 {",
            "    let loc = found.first().location()",
            "    let n = counter(page).at(loc).first()",
            "    let region = rq-region.at(loc)",
            '    if region == "front" and rq-front-folios == "roman" {',
            '      numbering("i", n)',
            "    } else {",
            '      numbering("1", n)',
            "    }",
            '  } else { "?" }',
            "  [#body, page #folio]",
            "}",
            "#let rq-left-page() = calc.even(counter(page).get().first())",
            "#let rq-header-text() = {",
            "  if rq-left-page() { rq-book-title } else { rq-book-author }",
            "}",
            "#let rq-open-recto() = {",
            "  pagebreak(weak: true)",
            "  context {",
            "    if calc.even(here().page()) {",
            "      rq-blank-page()",
            "    }",
            "  }",
            "  pagebreak(weak: true, to: \"odd\")",
            "}",
            "#let rq-open-page() = pagebreak(weak: true)",
            "#set page(",
            f"  width: {geometry['width']}in,",
            f"  height: {geometry['height']}in,",
            "  margin: (",
            f"    inside: {geometry['inside']}in,",
            f"    outside: {geometry['outside']}in,",
            f"    top: {geometry['top']}in,",
            f"    bottom: {geometry['bottom']}in,",
            "  ),",
            "  binding: left,",
            *(
                [header_ascent, footer_descent]
                if header_ascent and footer_descent
                else []
            ),
            "  header: context {",
            "    if rq-suppress-chrome() {",
            "      none",
            "    } else {",
            "      let folio = rq-folio-text()",
            '      let outer-folio = rq-folio-placement == "upper-outer" and folio != none',
            "      let show-head = rq-running-headers and rq-region.get() == \"body\"",
            "      if not outer-folio and not show-head {",
            "        none",
            "      } else {",
            f"        set text(size: {chrome_pt}pt)",
            "        grid(",
            "          columns: (1fr, auto, 1fr),",
            "          align: (left, center, right),",
            "          if outer-folio and rq-left-page() { rq-folio-mark(folio) } else { [] },",
            "          if show-head { rq-header-text() } else { [] },",
            "          if outer-folio and not rq-left-page() { rq-folio-mark(folio) } else { [] },",
            "        )",
            "      }",
            "    }",
            "  },",
            "  footer: context {",
            "    if rq-suppress-chrome() {",
            "      none",
            '    } else if rq-folio-placement == "bottom-center" {',
            "      let folio = rq-folio-text()",
            "      if folio == none { none } else {",
            "        align(center, rq-folio-mark(folio))",
            "      }",
            '    } else if rq-folio-placement == "bottom-outer" {',
            "      let folio = rq-folio-text()",
            "      if folio == none { none } else {",
            "        grid(",
            "          columns: (1fr, auto, 1fr),",
            "          align: (left, center, right),",
            "          if rq-left-page() { rq-folio-mark(folio) } else { [] },",
            "          [],",
            "          if not rq-left-page() { rq-folio-mark(folio) } else { [] },",
            "        )",
            "      }",
            "    } else {",
            "      none",
            "    }",
            "  },",
            ")",
            f'#set text(font: ({font_list}), size: {body_pt}pt, fill: {fill}, lang: "en", hyphenate: {hyphenate})',
            f"#show link: set text(fill: {fill})",
            "#let rq-url-text(url) = {",
            "  set text(hyphenate: false)",
            "  url.clusters().map(c => {",
            '    if "/#?&=_-".contains(c) { c + sym.zws } else { c }',
            "  }).join()",
            "}",
            f"#set par(justify: true, leading: {leading_em}em, first-line-indent: {body_indent})",
            "#show heading: set par(first-line-indent: 0em)",
            "#show heading: set block(sticky: true)",
            "#show heading: set text(hyphenate: false)",
            # Typst has no balanced wrapping. Find the narrowest width that keeps
            # the same height, so the lines of a wrapped title come out even.
            "#let rq-balance(body) = layout(size => {",
            '  set par(justify: false, linebreaks: "optimized")',
            "  set text(hyphenate: false)",
            '  show regex("\\w+(-\\w+)+"): box',
            "  context {",
            "    if measure(body).width <= size.width { return body }",
            "    let height-at(w) = measure(body, width: w).height",
            "    let target = height-at(size.width)",
            "    let lo = size.width * 0.4",
            "    let hi = size.width",
            "    for _ in range(9) {",
            "      let mid = (lo + hi) / 2",
            "      if height-at(mid) > target { lo = mid } else { hi = mid }",
            "    }",
            "    box(width: hi, body)",
            "  }",
            "})",
            "#show heading: it => block(width: 100%, rq-balance(it.body))",
            "#let rq-synth-smallcaps(body) = {",
            '  show regex("\\p{Ll}+"): it => text(size: 0.75em)[#upper(it)]',
            "  body",
            "}",
            "#set figure(numbering: none)",
            f'#set footnote(numbering: "{numbering}")',
            f"#show footnote.entry: set text(size: {note_pt}pt)",
            "#show footnote.entry: set par(first-line-indent: 0em, justify: false)",
            "#show footnote.entry: it => context {",
            "  [#metadata((",
            "    entry_page: here().page(),",
            "    ref_page: it.note.location().page(),",
            "  )) <rq-fn-place>]",
            "  it",
            "}",
            TYPST_DROP_CAP,
            "",
        ]
    )


def _copyright_present(ir: CompileIR) -> bool:
    return bool(
        (ir.meta.copyright or "").strip()
        or (ir.meta.imprint_name or "").strip()
        or ir.meta.imprint_logo_src
        or isbns_present(ir.meta.isbns, legacy_isbn=ir.meta.isbn)
        or (ir.meta.edition or "").strip()
        or (ir.meta.printer_line or "").strip()
    )


_EMPTY_SUBTITLE_RE = re.compile(r'\s*<p class="rq-book-subtitle">\s*</p>')
_EMPTY_COPYRIGHT_LINE_RE = re.compile(
    r'\s*<p class="rq-(?:isbn|edition|printer-line)">\s*</p>'
)
_BOOK_TITLE_H1_RE = re.compile(
    r'<h1([^>]*class="[^"]*\brq-book-title\b[^"]*"[^>]*)>(.*?)</h1>',
    re.I | re.S,
)
_BOOK_LINE_P_RE = re.compile(
    r'<p([^>]*class="[^"]*\b(rq-book-subtitle|rq-book-author)\b[^"]*"[^>]*)>',
    re.I,
)
_TAG_RE = re.compile(r"<[^>]+>")


def _visible_html_text(html_text: str) -> str:
    return html.unescape(_TAG_RE.sub("", html_text or "")).strip()


def _chrome_style_html(html_text: str) -> str:
    """Map title-page chrome tags onto Book Title / Subtitle / Author styles."""

    def _h1(match: re.Match[str]) -> str:
        attrs = match.group(1)
        if "data-rq-style=" not in attrs:
            attrs = f'{attrs} data-rq-style="book_title"'
        return f"<p{attrs}>{match.group(2)}</p>"

    def _line(match: re.Match[str]) -> str:
        attrs = match.group(1)
        cls = match.group(2)
        style = "book_subtitle" if cls == "rq-book-subtitle" else "book_author"
        if "data-rq-style=" not in attrs:
            attrs = f'{attrs} data-rq-style="{style}"'
        return f"<p{attrs}>"

    rewritten = _BOOK_TITLE_H1_RE.sub(_h1, html_text or "")
    return _BOOK_LINE_P_RE.sub(_line, rewritten)


def _expand_print_role_html(ir: CompileIR, role: str) -> str:
    body = (ir.print_front_templates or {}).get(role) or ""
    if not body.strip():
        return ""
    values = base_placeholder_values(ir)
    expanded, _ = expand_placeholders(
        normalize_var_spans_to_tokens(body),
        values,
        unknown="keep",
    )
    if role == "title":
        expanded = _EMPTY_SUBTITLE_RE.sub("", expanded)
    if role == "copyright":
        expanded = _EMPTY_COPYRIGHT_LINE_RE.sub("", expanded)
    expanded = adapt_role_paragraph_html(expanded, role)
    return ensure_semantic_mono_html(expanded)


def _role_plain_page(
    html_body: str,
    *,
    custom_styles: dict[str, Any] | None,
    interior: str,
    image_hrefs: dict[str, str],
    ornament_href: str,
    smcp_families: set[str] | set[tuple[str, str]] | None,
    default_font_family: str | None,
    recto: bool,
    large_print: bool = False,
) -> str:
    converted = _convert_body(
        _chrome_style_html(html_body),
        # Centered matter keeps a gap even when body paragraphs have none.
        custom_styles=with_paragraph_gap(custom_styles),
        interior=interior,
        image_hrefs=image_hrefs,
        ornament_href=ornament_href,
        smcp_families=smcp_families,
        default_font_family=default_font_family,
        large_print=large_print,
    )
    opener = "#rq-open-recto()\n" if recto else ""
    return (
        f"{opener}"
        '#rq-region.update("front")\n'
        f"#align(center + horizon)[\n#set par(justify: false)\n{converted}\n]\n"
        "#pagebreak()\n\n"
    )


def _title_page(
    ir: CompileIR,
    *,
    custom_styles: dict[str, Any] | None = None,
    interior: str = "mono",
    smcp_families: set[str] | set[tuple[str, str]] | None = None,
    default_font_family: str | None = None,
) -> str:
    title = _plain(ir.meta.title)
    subtitle = (ir.meta.subtitle or "").strip()
    author = _plain(ir.meta.author)
    parts = [
        '#rq-region.update("front")',
        "#align(center + horizon)[",
        _styled_title_line(
            title,
            _style_attrs(custom_styles, "book_title"),
            interior=interior,
            smcp_families=smcp_families,
            default_font_family=default_font_family,
        ),
    ]
    if subtitle:
        parts.append(
            _styled_title_line(
                _plain(subtitle),
                _style_attrs(custom_styles, "book_subtitle"),
                interior=interior,
                smcp_families=smcp_families,
                default_font_family=default_font_family,
            )
        )
    parts.append(
        _styled_title_line(
            author,
            _style_attrs(custom_styles, "book_author"),
            interior=interior,
            smcp_families=smcp_families,
            default_font_family=default_font_family,
        )
    )
    parts.extend(["]", "#pagebreak()", ""])
    return "\n".join(parts)


def _styled_title_line(
    text: str,
    attrs: dict[str, Any],
    *,
    interior: str,
    smcp_families: set[str] | set[tuple[str, str]] | None = None,
    default_font_family: str | None = None,
) -> str:
    """Title-page line: style attrs without Typst heading semantics."""
    body = apply_text_style(
        text,
        attrs,
        interior=interior,
        smcp_families=smcp_families,
        default_font_family=default_font_family,
    )
    chunks: list[str] = []
    before = attrs.get("space_before_em")
    after = attrs.get("space_after_em")
    if isinstance(before, (int, float)) and before:
        chunks.append(f"#v({before}em)")
    chunks.append(_align_wrap(body, attrs.get("align") or "center"))
    if isinstance(after, (int, float)) and after:
        chunks.append(f"#v({after}em)")
    return "\n".join(chunks)


def _copyright_page(ir: CompileIR, image_hrefs: dict[str, str]) -> str:
    holder = (ir.meta.copyright or "").strip()
    imprint = (ir.meta.imprint_name or "").strip()
    isbn_lines = isbn_display_lines(ir.meta.isbns)
    edition = (ir.meta.edition or "").strip()
    printer_line = (ir.meta.printer_line or "").strip()
    logo = ir.meta.imprint_logo_src
    if not _copyright_present(ir):
        return ""
    parts = [
        '#rq-region.update("front")',
        "#align(center + horizon)[",
    ]
    if holder:
        parts.append(f"  © {_plain(ir.meta.year)} {_plain(holder)}")
        parts.append("  #v(0.8em)")
    if isbn_lines:
        for line in isbn_lines:
            parts.append(f"  {_plain(line)}")
            parts.append("  #v(0.4em)")
    if edition:
        parts.append(f"  {_plain(edition)}")
        parts.append("  #v(0.8em)")
    if logo:
        mapped = image_hrefs.get(Path(logo).name) or image_hrefs.get(logo)
        if mapped:
            parts.append(f'  #image("{mapped}", width: 1.6in)')
            parts.append("  #v(0.6em)")
    if imprint:
        parts.append(f"  {_plain(imprint)}")
        parts.append("  #v(0.6em)")
    if printer_line:
        parts.append(f"  {_plain(printer_line)}")
    parts.append("]")
    parts.append("#pagebreak()")
    parts.append("")
    return "\n".join(parts)


def _print_title_page(
    ir: CompileIR,
    *,
    custom_styles: dict[str, Any] | None,
    interior: str,
    image_hrefs: dict[str, str],
    ornament_href: str,
    smcp_families: set[str] | set[tuple[str, str]] | None,
    default_font_family: str | None,
    large_print: bool = False,
) -> str:
    role_html = _expand_print_role_html(ir, "title")
    if _visible_html_text(role_html):
        return _role_plain_page(
            role_html,
            custom_styles=custom_styles,
            interior=interior,
            image_hrefs=image_hrefs,
            ornament_href=ornament_href,
            smcp_families=smcp_families,
            default_font_family=default_font_family,
            recto=False,
            large_print=large_print,
        )
    return _title_page(
        ir,
        custom_styles=custom_styles,
        interior=interior,
        smcp_families=smcp_families,
        default_font_family=default_font_family,
    )


def _print_copyright_page(
    ir: CompileIR,
    image_hrefs: dict[str, str],
    *,
    custom_styles: dict[str, Any] | None,
    interior: str,
    ornament_href: str,
    smcp_families: set[str] | set[tuple[str, str]] | None,
    default_font_family: str | None,
    large_print: bool = False,
) -> str:
    if not _copyright_present(ir):
        return ""
    role_html = _expand_print_role_html(ir, "copyright")
    if _visible_html_text(role_html):
        return _role_plain_page(
            role_html,
            custom_styles=custom_styles,
            interior=interior,
            image_hrefs=image_hrefs,
            ornament_href=ornament_href,
            smcp_families=smcp_families,
            default_font_family=default_font_family,
            recto=False,
            large_print=large_print,
        )
    return _copyright_page(ir, image_hrefs)


def _print_centered_role_page(
    ir: CompileIR,
    role: str,
    fallback_text: str | None,
    *,
    custom_styles: dict[str, Any] | None,
    interior: str,
    image_hrefs: dict[str, str],
    ornament_href: str,
    smcp_families: set[str] | set[tuple[str, str]] | None,
    default_font_family: str | None,
    large_print: bool = False,
) -> str:
    if not (fallback_text or "").strip():
        return ""
    role_html = _expand_print_role_html(ir, role)
    if _visible_html_text(role_html):
        return _role_plain_page(
            role_html,
            custom_styles=custom_styles,
            interior=interior,
            image_hrefs=image_hrefs,
            ornament_href=ornament_href,
            smcp_families=smcp_families,
            default_font_family=default_font_family,
            recto=True,
            large_print=large_print,
        )
    return _centered_page(fallback_text)


def _centered_page(text: str) -> str:
    paragraphs = split_plain_paragraphs(text)
    if not paragraphs:
        return ""
    blocks: list[str] = []
    for index, paragraph in enumerate(paragraphs):
        body = _plain(paragraph).replace("\n", " \\\n")
        if index:
            blocks.append("#v(0.85em)")
        blocks.append(f"#par(justify: false)[{body}]")
    joined = "\n".join(blocks)
    return (
        "#rq-open-recto()\n"
        '#rq-region.update("front")\n'
        f"#align(center + horizon)[\n#set par(justify: false)\n{joined}\n]\n"
        "#pagebreak()\n\n"
    )


def _open_recto(chapter_recto: bool) -> str:
    return "#rq-open-recto()" if chapter_recto else "#rq-open-page()"


def _styled_heading(
    text: str,
    attrs: dict[str, Any],
    *,
    interior: str,
    level: int = 1,
    smcp_families: set[str] | set[tuple[str, str]] | None = None,
    default_font_family: str | None = None,
) -> str:
    heading = (
        f"#heading(level: {level})"
        f"[{apply_text_style(text, attrs, interior=interior, smcp_families=smcp_families, default_font_family=default_font_family)}]"
    )
    chunks: list[str] = []
    before = attrs.get("space_before_em")
    after = attrs.get("space_after_em")
    if isinstance(before, (int, float)) and before:
        chunks.append(f"#v({before}em)")
    chunks.append(_align_wrap(heading, attrs.get("align")))
    if isinstance(after, (int, float)) and after:
        chunks.append(f"#v({after}em)")
    return "\n".join(chunks)


def _styled_para(
    text: str,
    attrs: dict[str, Any],
    *,
    interior: str,
    smcp_families: set[str] | set[tuple[str, str]] | None = None,
    default_font_family: str | None = None,
) -> str:
    body = apply_text_style(
        text,
        attrs,
        interior=interior,
        smcp_families=smcp_families,
        default_font_family=default_font_family,
    )
    par_args = _par_args(attrs)
    if par_args:
        body = f"#par({', '.join(par_args)})[{body}]"
    if attrs.get("align") == "center":
        body = f"#rq-balance[{body}]"
    chunks: list[str] = []
    before = attrs.get("space_before_em")
    after = attrs.get("space_after_em")
    if isinstance(before, (int, float)) and before:
        chunks.append(f"#v({before}em)")
    chunks.append(_align_wrap(body, attrs.get("align")))
    if isinstance(after, (int, float)) and after:
        chunks.append(f"#v({after}em)")
    return "\n".join(chunks)


def _heading_fonts(custom_styles: dict[str, Any] | None) -> list[str]:
    fonts: list[str] = []
    for style_id in (
        "heading_1",
        "heading_2",
        "heading_3",
        "section_title",
        "chapter_title",
        "chapter_subtitle",
        "epigraph",
        "epigraph_author",
        "book_title",
        "book_subtitle",
        "book_author",
        "typewriter",
    ):
        family = _style_attrs(custom_styles, style_id).get("font_family")
        if isinstance(family, str) and family.strip() and family.strip() not in fonts:
            fonts.append(family.strip())
    chars = (custom_styles or {}).get("character") or {}
    code = chars.get("code") if isinstance(chars, dict) else None
    code_family = (code.get("attrs") or {}).get("font_family") if isinstance(code, dict) else None
    if isinstance(code_family, str) and code_family.strip() and code_family.strip() not in fonts:
        fonts.append(code_family.strip())
    return fonts


def _links_heading(
    attrs: dict[str, Any],
    *,
    interior: str,
    level: int,
    size: str | None = None,
    smcp_families: set[str] | set[tuple[str, str]] | None = None,
    default_font_family: str | None = None,
) -> str:
    styled_attrs = dict(attrs)
    if size is not None:
        styled_attrs.pop("font_size_pt", None)
    body = apply_text_style(
        "Links",
        styled_attrs,
        interior=interior,
        smcp_families=smcp_families,
        default_font_family=default_font_family,
    )
    if size is not None:
        body = f"#text(size: {size})[{body}]"
    return (
        f"#heading(level: {level}, outlined: false)[{body}]"
    )


def _qr_url_note_grid(
    *,
    marker: str,
    dest: str,
    qr_href: str,
    verso: bool,
) -> str:
    marker_cell = f"[#text(size: 0.9em)[#super[{marker}]]],"
    dest_cell = f"[#text(size: 0.9em)[#rq-url-text({dest})]],"
    qr_cell = f'[#image("{qr_href}", width: {QR_SIZE_MM}mm)],'
    if verso:
        columns = f"({QR_SIZE_MM}mm, 1.2em, 1fr)"
        align = "(left + top, right + top, left + top)"
        cells = [qr_cell, marker_cell, dest_cell]
    else:
        columns = f"(1.2em, 1fr, {QR_SIZE_MM}mm)"
        align = "(right + top, left + top, right + top)"
        cells = [marker_cell, dest_cell, qr_cell]
    return "\n".join(
        [
            "#grid(",
            f"  columns: {columns},",
            "  column-gutter: 0.45em,",
            f"  align: {align},",
            *[f"  {cell}" for cell in cells],
            ")",
        ]
    )


def _url_note_grid(note: UrlNote, *, qr_href: str | None = None) -> str:
    marker = escape_typst(note.marker)
    dest = _typst_string(note.destination)
    if qr_href:
        recto = _qr_url_note_grid(
            marker=marker, dest=dest, qr_href=qr_href, verso=False
        )
        verso = _qr_url_note_grid(
            marker=marker, dest=dest, qr_href=qr_href, verso=True
        )
        indented_recto = "\n".join(f"    {line}" for line in recto.splitlines())
        indented_verso = "\n".join(f"    {line}" for line in verso.splitlines())
        return "\n".join(
            [
                "#block(breakable: false)[",
                "#context {",
                "  if rq-left-page() [",
                indented_verso,
                "  ] else [",
                indented_recto,
                "  ]",
                "}",
                "]",
            ]
        )
    return "\n".join(
        [
            "#grid(",
            "  columns: (1.2em, 1fr),",
            "  column-gutter: 0.35em,",
            "  align: (right + top, left + top),",
            f"  [#text(size: 0.9em)[#super[{marker}]]],",
            f"  [#text(size: 0.9em)[#rq-url-text({dest})]],",
            ")",
        ]
    )


def _url_notes_typst(
    notes: list[UrlNote],
    *,
    custom_styles: dict[str, Any] | None = None,
    interior: str = "mono",
    smcp_families: set[str] | set[tuple[str, str]] | None = None,
    default_font_family: str | None = None,
    heading: bool = True,
    qr_hrefs: dict[str, str] | None = None,
) -> str:
    if not notes:
        return ""
    lines: list[str] = []
    if heading:
        heading_typst = _links_heading(
            _style_attrs(custom_styles, "heading_3"),
            interior=interior,
            level=3,
            size="0.9em",
            smcp_families=smcp_families,
            default_font_family=default_font_family,
        )
        first_dest = _typst_string(notes[0].destination)
        lines.extend(
            [
                '#block(sticky: false, above: 0pt, below: 0pt)[#metadata("rq-links-anchor")]',
                "#context {",
                '  let loc = query(metadata.where(value: "rq-links-anchor").before(here())).last().location()',
                "  let y = loc.position().y",
                "  let head = block(breakable: false, sticky: true)[",
                "    #v(0.9em)",
                "    #line(length: 30%, stroke: 0.5pt)",
                "    #v(0.35em)",
                f"    {heading_typst}",
                "    #v(0.35em)",
                "  ]",
                f"  let dest = text(size: 0.9em)[#rq-url-text({first_dest})]",
                "  let col = rq-text-width - measure(box(width: 1.55em)).width",
                "  let need = measure(head).height + measure(dest, width: col).height + 16pt",
                "  let room = rq-links-room(y)",
                "  if y > rq-page-top + 3pt and room < need {",
                "    pagebreak()",
                "  }",
                "}",
                "#block(breakable: false, sticky: true)[",
                "  #context {",
                "    if not rq-at-page-top() {",
                "      v(0.9em)",
                "      line(length: 30%, stroke: 0.5pt)",
                "      v(0.35em)",
                "    }",
                "  }",
                "  " + heading_typst,
                "  #v(0.35em)",
                "]",
            ]
        )
    for note in notes:
        qr_href = (qr_hrefs or {}).get(note.marker)
        lines.append(_url_note_grid(note, qr_href=qr_href))
        lines.append("")
    return "\n".join(lines).strip()


def _toc_leader_markup(*, large_print: bool) -> str:
    gap = "0.5em" if large_print else "0.25em"
    return f"#h(0.35em)#box(width: 1fr, repeat([.], gap: {gap}))"


def _toc_band_fill(interior: str) -> str:
    if interior == "color":
        return "cmyk(0%, 0%, 51%, 0%)"
    return 'rgb("#e6e6e6")'


def _toc_title_cell(title_markup: str, *, leaders: bool, large_print: bool) -> str:
    if leaders:
        return f"{title_markup}{_toc_leader_markup(large_print=large_print)}"
    return title_markup


def _toc_typst(
    ir: CompileIR,
    *,
    custom_styles: dict[str, Any] | None,
    interior: str,
    smcp_families: set[str] | set[tuple[str, str]] | None = None,
    default_font_family: str | None = None,
    extra_entries: list[TocEntry] | None = None,
    toc_tracking: str = "leaders",
    large_print: bool = False,
) -> str:
    entries = [*ir.toc_entries, *(extra_entries or [])]
    if not entries:
        return ""
    chapter_count = sum(1 for entry in entries if entry.kind == "chapter")
    ordered = bool(ir.toc_ordered and chapter_count)
    leaders = toc_tracking == "leaders"
    bands = toc_tracking == "bands"
    band_fill = _toc_band_fill(interior) if bands else ""
    lines = [
        _styled_heading(
            "Contents",
            _style_attrs(custom_styles, "heading_1"),
            interior=interior,
            smcp_families=smcp_families,
            default_font_family=default_font_family,
        ),
        "",
        "#block[",
        "#set par(justify: false)",
        "",
    ]
    if ordered:
        lines.extend(
            [
                "#context [",
                f"  #let ord-w = measure([{chapter_count}.]).width",
                "",
            ]
        )
    chapter_n = 0
    linked_n = 0
    for entry in entries:
        title = _plain(entry.title)
        if entry.kind == "section":
            lines.append(f"#v(0.6em)\n#strong[{title}]\n")
            continue
        href = entry.href or ""
        fragment = ""
        if entry.kind == "chapter":
            chapter_n += 1
            # href is chapter filename; labels were emitted on pages.
            fragment = ""
        label = None
        if href == "urls.html":
            label = "rq-urls"
        # Match page labels from filename via toc href stored as html filename.
        for page in [*ir.front_pages, *ir.pages]:
            if label:
                break
            if page.filename == href or page.title == entry.title:
                if entry.kind == "back" and page.kind != "back":
                    continue
                if entry.kind == "chapter" and page.kind != "chapter":
                    continue
                label = _chapter_label(page)
                break
        ordered_chapter = ordered and entry.kind == "chapter"
        ordinal = f"{chapter_n}." if ordered_chapter else ""
        if href == "urls.html":
            title_markup = apply_text_style(
                title,
                _style_attrs(custom_styles, "heading_2"),
                interior=interior,
                smcp_families=smcp_families,
                default_font_family=default_font_family,
            )
        else:
            title_markup = title
        row: list[str] = []
        if label:
            title_cell = _toc_title_cell(
                f"#link(<{label}>)[{title_markup}]",
                leaders=leaders,
                large_print=large_print,
            )
            if ordered_chapter:
                row.append("#grid(")
                row.append("  columns: (ord-w, 1fr, auto),")
                row.append("  column-gutter: 0.6em,")
                if leaders:
                    row.append("  align: (right, left + bottom, right + bottom),")
                else:
                    row.append("  align: (right, left, auto),")
                row.append(f"  [#link(<{label}>)[{ordinal}]],")
                row.append(f"  [{title_cell}],")
            else:
                row.append("#grid(")
                row.append("  columns: (1fr, auto),")
                row.append("  column-gutter: 0.6em,")
                if leaders:
                    row.append("  align: (left + bottom, right + bottom),")
                row.append(f"  [{title_cell}],")
            row.append("  context {")
            row.append(f"    let found = query(<{label}>)")
            row.append("    if found.len() > 0 {")
            row.append(
                '      numbering("1", counter(page).at(found.first().location()).first())'
            )
            row.append("    }")
            row.append("  },")
            row.append(")")
            if bands and linked_n % 2 == 1:
                lines.append(
                    f"#block(width: 100%, fill: {band_fill}, inset: (x: 0.25em, y: 0.12em))["
                )
                lines.extend(row)
                lines.append("]")
            else:
                lines.extend(row)
            linked_n += 1
        elif ordered_chapter:
            lines.append("#grid(")
            lines.append("  columns: (ord-w, 1fr),")
            lines.append("  column-gutter: 0.6em,")
            lines.append("  align: (right, left),")
            lines.append(f"  [{ordinal}],")
            lines.append(f"  [{title_markup}],")
            lines.append(")")
        else:
            lines.append(f"{title}\\")
    if ordered:
        lines.append("]")
    lines.append("]")
    lines.append("")
    return "\n".join(lines)


def _page_heading(
    page: CompilePage,
    image_hrefs: dict[str, str],
    *,
    custom_styles: dict[str, Any] | None,
    interior: str,
    smcp_families: set[str] | set[tuple[str, str]] | None = None,
    default_font_family: str | None = None,
) -> str:
    parts = [
        "#v(2.2em)",
        "#rq-opener-page()",
        f"#[] <{_chapter_label(page)}>",
    ]
    if page.header_image_zip:
        mapped = image_hrefs.get(Path(page.header_image_zip).name) or image_hrefs.get(
            page.header_image_zip
        )
        if mapped:
            parts.append(f'#align(center)[#image("{mapped}", width: 70%)]')
    title = _plain(html.unescape(page.heading_html or page.title))
    title_style = "section_title" if page.kind == "section" else "chapter_title"
    parts.append(
        _styled_heading(
            title,
            _style_attrs(custom_styles, title_style),
            interior=interior,
            smcp_families=smcp_families,
            default_font_family=default_font_family,
        )
    )
    if page.subtitle:
        parts.append(
            _styled_para(
                _plain(page.subtitle),
                _style_attrs(custom_styles, "chapter_subtitle"),
                interior=interior,
                smcp_families=smcp_families,
                default_font_family=default_font_family,
            )
        )
    if page.epigraph_quote:
        parts.append(
            _styled_para(
                _plain(page.epigraph_quote),
                _style_attrs(custom_styles, "epigraph"),
                interior=interior,
                smcp_families=smcp_families,
                default_font_family=default_font_family,
            )
        )
        if page.epigraph_attribution:
            parts.append(
                _styled_para(
                    _plain(page.epigraph_attribution),
                    _style_attrs(custom_styles, "epigraph_author"),
                    interior=interior,
                    smcp_families=smcp_families,
                    default_font_family=default_font_family,
                )
            )
    return "\n".join(parts) + "\n"


def _convert_body(
    html_text: str,
    *,
    custom_styles: dict[str, Any] | None,
    interior: str,
    image_hrefs: dict[str, str],
    ornament_href: str,
    footnote_placement: str = "bottom-of-page",
    smcp_families: set[str] | set[tuple[str, str]] | None = None,
    default_font_family: str | None = None,
    footnote_size_pt: float = 9.0,
    url_mode: str = "notes",
    url_collector: PrintUrlCollector | None = None,
    append_url_notes: bool = False,
    drop_caps: DropCaps | None = None,
    large_print: bool = False,
) -> str:
    rewritten = _rewrite_prepared_images(html_text, image_hrefs)
    rewritten = rewrite_print_links(
        rewritten, mode=url_mode, collector=url_collector
    )
    caps = drop_caps if drop_caps is not None and drop_caps.kinds else None
    if caps:
        rewritten = caps.wrap(rewritten)
    converted = html_to_typst(
        rewritten,
        custom_styles=custom_styles,
        interior=interior,
        image_hrefs=image_hrefs,
        ornament_href=ornament_href,
        include_font_colors=(interior == "color"),
        footnote_placement=footnote_placement,
        smcp_families=smcp_families,
        default_font_family=default_font_family,
        footnote_size_pt=footnote_size_pt,
        plain_links=True,
        drop_cap_lines=caps.lines if caps else 0,
        drop_cap_font=caps.font if caps else None,
        large_print=large_print,
    )
    if append_url_notes and url_collector is not None:
        notes = _url_notes_typst(
            url_collector.notes,
            custom_styles=custom_styles,
            interior=interior,
            smcp_families=smcp_families,
            default_font_family=default_font_family,
        )
        if notes:
            converted = f"{converted}\n\n{notes}".strip()
    return converted


def _build_typst_source(
    ir: CompileIR,
    *,
    geometry: dict[str, float | bool],
    interior: str,
    custom_styles: dict[str, Any] | None,
    image_hrefs: dict[str, str],
    ornament_href: str,
    emoji_mono: str,
    emoji_color: str,
    settings: Settings,
    footnote_placement: str = "bottom-of-page",
    footnote_marker_style: str = "ordinal",
    smcp_families: set[str] | set[tuple[str, str]] | None = None,
    print_cfg: dict[str, Any] | None = None,
    images_dir: Path | None = None,
    drop_caps: DropCaps | None = None,
) -> str:
    body_font = "Source Serif 4"
    normal = ((custom_styles or {}).get("paragraph") or {}).get("normal") or {}
    attrs = normal.get("attrs") if isinstance(normal, dict) else None
    if isinstance(attrs, dict) and attrs.get("font_family"):
        body_font = str(attrs["font_family"])
    cfg = print_cfg or {}
    chapter_recto = bool(cfg.get("chapter_recto", True))
    even_page_count = bool(cfg.get("even_page_count", True))
    metrics = print_type_metrics(custom_styles, cfg)
    footnote_size_pt = float(metrics.get("note_pt", metrics["chrome_pt"]))
    url_mode = str(cfg.get("url_mode") or "notes")
    url_marker_style = str(cfg.get("url_marker_style") or "alpha")
    url_placement = str(cfg.get("url_placement") or "end-of-chapter")
    url_qr = bool(cfg.get("url_qr"))
    large_print = bool(cfg.get("large_print"))
    book_url_notes = url_mode == "notes" and url_placement == "back-matter"
    chapter_url_notes = url_mode == "notes" and url_placement != "back-matter"
    book_collector = (
        PrintUrlCollector(marker_style=url_marker_style) if book_url_notes else None
    )
    extra_toc: list[TocEntry] = []
    if book_url_notes and any(
        html_has_url_notes(page.body_html)
        for page in [*ir.front_pages, *ir.pages]
    ):
        extra_toc.append(TocEntry(kind="back", title="Links", href="urls.html"))

    chunks = [
        _typst_preamble(
            geometry=geometry,
            interior=interior,
            emoji_mono=emoji_mono,
            emoji_color=emoji_color,
            body_font=body_font,
            extra_fonts=_heading_fonts(custom_styles),
            footnote_marker_style=footnote_marker_style,
            print_cfg=cfg,
            book_title=html.unescape(ir.meta.title or "").strip(),
            book_author=html.unescape(ir.meta.author or "").strip(),
            type_metrics=metrics,
        ),
        _print_title_page(
            ir,
            custom_styles=custom_styles,
            interior=interior,
            image_hrefs=image_hrefs,
            ornament_href=ornament_href,
            smcp_families=smcp_families,
            default_font_family=body_font,
            large_print=large_print,
        ),
        _print_copyright_page(
            ir,
            image_hrefs,
            custom_styles=custom_styles,
            interior=interior,
            ornament_href=ornament_href,
            smcp_families=smcp_families,
            default_font_family=body_font,
            large_print=large_print,
        ),
        _print_centered_role_page(
            ir,
            "dedication",
            ir.meta.dedication,
            custom_styles=custom_styles,
            interior=interior,
            image_hrefs=image_hrefs,
            ornament_href=ornament_href,
            smcp_families=smcp_families,
            default_font_family=body_font,
            large_print=large_print,
        ),
        _print_centered_role_page(
            ir,
            "content_note",
            ir.meta.content_note,
            custom_styles=custom_styles,
            interior=interior,
            image_hrefs=image_hrefs,
            ornament_href=ornament_href,
            smcp_families=smcp_families,
            default_font_family=body_font,
            large_print=large_print,
        ),
        '#rq-region.update("front")',
    ]

    for page in ir.front_pages:
        body = rewrite_xrefs(page.body_html, ir, mode="print", settings=settings)
        chunks.append("#rq-open-page()")
        chunks.append(f"#[] <{_chapter_label(page)}>")
        page_collector = (
            book_collector
            if book_url_notes
            else PrintUrlCollector(marker_style=url_marker_style)
        )
        chunks.append(
            _convert_body(
                body,
                custom_styles=custom_styles,
                interior=interior,
                image_hrefs=image_hrefs,
                ornament_href=ornament_href,
                footnote_placement=footnote_placement,
                smcp_families=smcp_families,
                default_font_family=body_font,
                footnote_size_pt=footnote_size_pt,
                url_mode=url_mode,
                url_collector=page_collector,
                append_url_notes=chapter_url_notes,
                large_print=large_print,
            )
        )

    toc = _toc_typst(
        ir,
        custom_styles=custom_styles,
        interior=interior,
        smcp_families=smcp_families,
        default_font_family=body_font,
        extra_entries=extra_toc,
        toc_tracking=resolve_toc_tracking(cfg),
        large_print=bool(cfg.get("large_print")),
    )
    if toc:
        chunks.append(_open_recto(chapter_recto))
        chunks.append(toc)

    started_body = False
    has_chapter = any(page.kind == "chapter" for page in ir.pages)
    for page in ir.pages:
        if page.kind in {"chapter", "section"}:
            chunks.append(_open_recto(chapter_recto))
        elif page.kind == "back":
            chunks.append("#rq-open-page()")
        if not started_body and (page.kind == "chapter" or not has_chapter):
            chunks.append("#counter(page).update(1)")
            chunks.append('#rq-region.update("body")')
            started_body = True
        chunks.append(
            _page_heading(
                page,
                image_hrefs,
                custom_styles=custom_styles,
                interior=interior,
                smcp_families=smcp_families,
                default_font_family=body_font,
            )
        )
        body = rewrite_xrefs(page.body_html, ir, mode="print", settings=settings)
        page_collector = (
            book_collector
            if book_url_notes
            else PrintUrlCollector(marker_style=url_marker_style)
        )
        converted = _convert_body(
            body,
            custom_styles=custom_styles,
            interior=interior,
            image_hrefs=image_hrefs,
            ornament_href=ornament_href,
            footnote_placement=footnote_placement,
            smcp_families=smcp_families,
            default_font_family=body_font,
            footnote_size_pt=footnote_size_pt,
            url_mode=url_mode,
            url_collector=page_collector,
            append_url_notes=chapter_url_notes,
            drop_caps=drop_caps if page.kind == "chapter" else None,
            large_print=large_print,
        )
        chunks.append(converted)
    if extra_toc and book_collector is not None and book_collector.notes:
        chunks.append("#rq-open-recto()")
        chunks.append("#[] <rq-urls>")
        chunks.append(
            _styled_heading(
                "Links",
                _style_attrs(custom_styles, "heading_2"),
                interior=interior,
                level=2,
                smcp_families=smcp_families,
                default_font_family=body_font,
            )
        )
        chunks.append("#align(center)[#line(length: 30%, stroke: 0.5pt)]")
        chunks.append("#v(0.6em)")
        qr_hrefs: dict[str, str] = {}
        if url_qr and images_dir is not None:
            qr_hrefs = write_url_qr_svgs(book_collector.notes, images_dir)
        chunks.append(
            _url_notes_typst(
                book_collector.notes,
                custom_styles=custom_styles,
                interior=interior,
                smcp_families=smcp_families,
                default_font_family=body_font,
                heading=False,
                qr_hrefs=qr_hrefs,
            )
        )
    if even_page_count:
        # Capture the page number before any pad pagebreak. A pagebreak inside
        # the same context as here().page() can converge on the wrong parity.
        chunks.append('#let rq-end-page = state("rq-end-page", 0)')
        chunks.append("#context { rq-end-page.update(here().page()) }")
        chunks.append("#context {")
        chunks.append("  if calc.odd(rq-end-page.get()) {")
        chunks.append("    pagebreak()")
        chunks.append("    rq-blank-page()")
        chunks.append("  }")
        chunks.append("}")
    return "\n".join(chunks) + "\n"


def _typst_query(workdir: Path, selector: str) -> list[Any]:
    import json

    import typst

    raw = typst.query(
        str(workdir / "book.typ"),
        selector,
        root=str(workdir),
        font_paths=[str(workdir / "fonts")],
        ignore_system_fonts=True,
    )
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8")
    data = json.loads(raw) if isinstance(raw, str) else raw
    return data if isinstance(data, list) else []


def _footnote_place_rows(workdir: Path) -> list[dict[str, int]]:
    rows: list[dict[str, int]] = []
    try:
        items = _typst_query(workdir, "<rq-fn-place>")
    except Exception:
        return rows
    for item in items:
        value = item.get("value") if isinstance(item, dict) else None
        if not isinstance(value, dict):
            continue
        try:
            rows.append(
                {
                    "entry_page": int(value["entry_page"]),
                    "ref_page": int(value["ref_page"]),
                }
            )
        except (KeyError, TypeError, ValueError):
            continue
    return rows


def _mismatched_footnote_indexes(rows: list[dict[str, int]]) -> list[int]:
    return [
        index
        for index, row in enumerate(rows)
        if row["entry_page"] < row["ref_page"]
    ]


def _insert_footnote_block_breaks(source: str, footnote_indexes: list[int]) -> str:
    """Force the block that owns each mismatched footnote onto the next page."""
    if not footnote_indexes:
        return source
    footnote_at = [match.start() for match in re.finditer(r"#footnote\[", source)]
    inserts: list[int] = []
    for index in footnote_indexes:
        if index < 0 or index >= len(footnote_at):
            continue
        marker_at = source.rfind('#metadata("rq-fnblock")', 0, footnote_at[index])
        if marker_at < 0:
            continue
        prefix = source[max(0, marker_at - 24) : marker_at]
        if "pagebreak(weak: true)" in prefix:
            continue
        inserts.append(marker_at)
    for marker_at in sorted(set(inserts), reverse=True):
        source = source[:marker_at] + "#pagebreak(weak: true)\n" + source[marker_at:]
    return source


def _repair_footnote_placement(workdir: Path, pdf_path: Path) -> Path:
    """Keep each page-bottom footnote on the same page as its reference.

    Typst can leave a footnote on the previous page when orphan prevention
    moves the citing paragraph. Detect that after layout and break before
    the owning block, then compile again.
    """
    source_path = workdir / "book.typ"
    for _ in range(4):
        rows = _footnote_place_rows(workdir)
        mismatched = _mismatched_footnote_indexes(rows)
        if not mismatched:
            return pdf_path
        source = source_path.read_text(encoding="utf-8")
        repaired = _insert_footnote_block_breaks(source, mismatched)
        if repaired == source:
            return pdf_path
        source_path.write_text(repaired, encoding="utf-8")
        pdf_path = _compile_typst(workdir)
    return pdf_path


def _compile_typst(workdir: Path) -> Path:
    import typst

    pdf_path = workdir / "book.pdf"
    typst.compile(
        str(workdir / "book.typ"),
        output=str(pdf_path),
        root=str(workdir),
        font_paths=[str(workdir / "fonts")],
        ignore_system_fonts=True,
        pdf_standards="1.4",
    )
    return pdf_path


def render_print_pdf(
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

    print_cfg = compile_print_settings(config.get("print"))
    interior = str(print_cfg["interior"])
    custom_styles = (
        config.get("custom_styles")
        if isinstance(config.get("custom_styles"), dict)
        else None
    )
    if print_cfg.get("large_print"):
        custom_styles = apply_large_print_styles(custom_styles)
    custom_styles = scale_print_styles(custom_styles, print_cfg)
    drop_caps = (
        DropCaps() if print_cfg.get("large_print") else resolve_drop_caps(config, root)
    )
    stored_footnote_placement = str(config.get("footnote_placement") or "").strip()
    footnote_marker_style = str(config.get("footnote_marker_style") or "ordinal")
    if footnote_marker_style not in {"ordinal", "symbol", "id"}:
        footnote_marker_style = "ordinal"
    footnote_placement = resolve_print_footnote_placement(
        stored_footnote_placement or "bottom-of-page"
    )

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

    work = root / "_exports" / job_id / "print"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True, exist_ok=True)
    fonts_dir = work / "fonts"
    images_dir = work / "images"
    fonts_dir.mkdir(parents=True, exist_ok=True)
    images_dir.mkdir(parents=True, exist_ok=True)

    report(25, "Preparing print images")
    image_hrefs = _prepare_workdir_images(
        root=root, ir=ir, dest_dir=images_dir, interior=interior
    )
    ornament_name = (
        "rq-major-break.png" if interior == "mono" else "rq-major-break.jpg"
    )
    # prepare_stock_ornament uses stem rq-major-break
    ornament_href = image_hrefs.get("rq-major-break.svg") or f"images/{ornament_name}"

    html_chunks = (
        list((ir.print_front_templates or {}).values())
        + [p.body_html for p in ir.front_pages]
        + [p.body_html for p in ir.pages]
    )
    emoji_clusters = collect_emoji_clusters(html_chunks)
    emoji_mono, emoji_color, _mode = resolve_emoji_fonts(config)

    report(40, "Preparing print fonts")
    font_files = prepare_print_fonts(
        project_root=root,
        dest_dir=fonts_dir,
        custom_styles=drop_caps.font_styles(custom_styles),
        project_fonts=config.get("project_fonts")
        if isinstance(config.get("project_fonts"), list)
        else None,
        emoji_font_mono=emoji_mono,
        emoji_font_color=emoji_color,
        interior=interior,
        emoji_clusters=emoji_clusters,
    )
    _flatten_fonts(font_files, fonts_dir)
    smcp_families = faces_with_smcp(font_files)

    report(55, "Writing Typst source")
    geometry = page_geometry(print_cfg, page_count=0)
    source = _build_typst_source(
        ir,
        geometry=geometry,
        interior=interior,
        custom_styles=custom_styles,
        image_hrefs=image_hrefs,
        ornament_href=ornament_href,
        emoji_mono=emoji_mono,
        emoji_color=emoji_color,
        settings=settings,
        footnote_placement=footnote_placement,
        footnote_marker_style=footnote_marker_style,
        smcp_families=smcp_families,
        print_cfg=print_cfg,
        images_dir=images_dir,
        drop_caps=drop_caps,
    )
    (work / "book.typ").write_text(source, encoding="utf-8")

    report(70, "Compiling PDF")
    pdf_path = _compile_typst(work)
    pages = pdf_page_count(pdf_path)
    needed = inside_margin_inches(pages)
    if needed > float(geometry["inside"]) + 0.001:
        report(85, "Adjusting gutter for page count")
        geometry = page_geometry(print_cfg, page_count=pages)
        source = _build_typst_source(
            ir,
            geometry=geometry,
            interior=interior,
            custom_styles=custom_styles,
            image_hrefs=image_hrefs,
            ornament_href=ornament_href,
            emoji_mono=emoji_mono,
            emoji_color=emoji_color,
            settings=settings,
            footnote_placement=footnote_placement,
            footnote_marker_style=footnote_marker_style,
            smcp_families=smcp_families,
            print_cfg=print_cfg,
            images_dir=images_dir,
            drop_caps=drop_caps,
        )
        (work / "book.typ").write_text(source, encoding="utf-8")
        pdf_path = _compile_typst(work)

    if footnote_placement != "end-of-chapter":
        pdf_path = _repair_footnote_placement(work, pdf_path)

    artifact = root / "_exports" / job_id / f"{job_id}-print.pdf"
    shutil.copy2(pdf_path, artifact)
    report(100, "Done")
    return artifact


def compile_pdf(
    project_slug: str,
    job_id: str,
    settings: Settings | None = None,
    progress: ProgressCb | None = None,
    include_ids: set[str] | None = None,
    config_override: dict[str, Any] | None = None,
    ir: CompileIR | None = None,
) -> dict[str, Any]:
    from app.fs.backup_restore import download_basename

    settings = settings or get_settings()
    pdf_path = render_print_pdf(
        project_slug,
        job_id=job_id,
        settings=settings,
        progress=progress,
        include_ids=include_ids,
        config_override=config_override,
        ir=ir,
    )
    if not settings.keep_print_workdir:
        work = pdf_path.parent / "print"
        if work.exists():
            shutil.rmtree(work, ignore_errors=True)
    try:
        cfg = ProjectService(settings).get(project_slug)
    except FileNotFoundError:
        cfg = {}
    if config_override:
        apply_config_override(cfg, config_override)
    book_title = str(cfg.get("book_title") or "").strip()
    title = book_title or str(cfg.get("title") or "") or project_slug
    artifact_name = f"{download_basename(title, fallback=project_slug)}.pdf"
    return {
        "artifact_path": str(pdf_path),
        "artifact_name": artifact_name,
        "size": pdf_path.stat().st_size if pdf_path.is_file() else 0,
    }
