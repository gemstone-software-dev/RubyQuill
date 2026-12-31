"""Hand-rolled EPUB 3 package from CompileIR (no EbookLib)."""

from __future__ import annotations

import html
import re
import shutil
import zipfile
from pathlib import Path
from typing import Any, Callable

from app.compile.config_override import apply_config_override
from app.compile.isbns import isbns_present
from app.compile.css_export import (
    build_book_style_rules,
    collect_custom_color_classes,
    custom_color_css,
)
from app.compile.drop_caps import resolve_drop_caps
from app.compile.emoji_export import (
    collect_emoji_clusters,
    render_emoji_svgs,
    replace_emoji_with_images,
    resolve_colrv1_master,
    resolve_emoji_fonts,
)
from app.compile.fonts_export import copy_fonts_for_export, resolve_core_fonts_root
from app.compile.generator import compile_generator, ensure_html_generator_meta
from app.compile.ir import (
    CompileIR,
    CompilePage,
    TocEntry,
    base_placeholder_values,
    build_compile_ir,
)
from app.compile.placeholders import (
    adapt_role_paragraph_html,
    expand_placeholders,
    normalize_var_spans_to_tokens,
)
from app.compile.semantic_mono import ensure_semantic_mono_html
from app.compile.xrefs import rewrite_xrefs
from app.compile.seed import ensure_export_layout, project_epub_templates_dir
from app.config import Settings, get_settings
from app.fs.fonts import ensure_project_font_licenses, manuscript_font_family_stack
from app.fs.paths import resolve_project
from app.fs.project import ProjectService

ProgressCb = Callable[[int, str], None]

_IMG_SRC_RE = re.compile(r'(<img\b[^>]*\bsrc=")(images/)([^"]+)(")', re.I)
# HTML5 void elements must be self-closed in EPUB XHTML.
# Attribute values may contain "/" (image paths, text/css). The closing slash
# is only the optional one immediately before ">".
_VOID_TAG_RE = re.compile(
    r"<(area|base|br|col|embed|hr|img|input|link|meta|param|source|track|wbr)\b"
    r"((?:[^>\"']|\"[^\"]*\"|'[^']*')*?)"
    r"\s*/?\s*>",
    re.I,
)
_MEDIA_TYPES = {
    ".xhtml": "application/xhtml+xml",
    ".html": "application/xhtml+xml",
    ".css": "text/css",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
    ".webp": "image/webp",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".ttf": "font/ttf",
    ".otf": "font/otf",
    ".txt": "text/plain",
}


def _apply(template: str, values: dict[str, str]) -> str:
    text, _missing = expand_placeholders(template, values, unknown="keep")
    return text


def _rewrite_images_for_xhtml(fragment: str) -> str:
    """XHTML lives under EPUB/xhtml/ so images are at ../images/."""
    return _IMG_SRC_RE.sub(r"\1../images/\3\4", fragment or "")


def _xhtml_void_self_close(fragment: str) -> str:
    """Rewrite HTML void tags to XML self-closing form (``<hr>`` → ``<hr />``)."""

    def _repl(match: re.Match[str]) -> str:
        tag = match.group(1)
        attrs = (match.group(2) or "").rstrip()
        if attrs:
            return f"<{tag}{attrs} />"
        return f"<{tag} />"

    return _VOID_TAG_RE.sub(_repl, fragment or "")


def _subtitle_html(subtitle: str | None) -> str:
    if not subtitle:
        return ""
    return (
        f'<p class="rq-chapter-subtitle">{html.escape(subtitle)}</p>'
    )


def _epigraph_html(quote: str | None, attribution: str | None) -> str:
    if not quote:
        return ""
    parts = [
        '<blockquote class="rq-chapter-epigraph">',
        f"<p>{html.escape(quote)}</p>",
    ]
    if attribution:
        parts.append(
            f'<p class="rq-chapter-epigraph-author">'
            f"{html.escape(attribution)}</p>"
        )
    parts.append("</blockquote>")
    return "\n".join(parts)


def _chapter_dom_id(page: CompilePage) -> str:
    if page.kind == "chapter":
        return f"rq-chapter-{page.id}"
    if page.kind == "section":
        return f"rq-section-{page.id}"
    return f"rq-page-{page.id}"


def _header_image_html(zip_rel: str | None) -> str:
    if not zip_rel:
        return ""
    src = zip_rel
    if src.startswith("images/"):
        src = f"../{src}"
    return (
        f'<img class="rq-chapter-header-image" src="{html.escape(src)}" alt="" />'
    )


def _media_type(path: Path) -> str:
    if path.suffix == "" and path.name.upper() == "NOTICE":
        return "text/plain"
    return _MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")


def _expand_ir_bodies(ir: CompileIR) -> dict[str, str]:
    base = base_placeholder_values(ir)
    fm, _ = expand_placeholders(
        normalize_var_spans_to_tokens(ir.front_matter_html),
        {**base, "front_matter": ""},
        unknown="keep",
    )
    ir.front_matter_html = ensure_semantic_mono_html(fm)
    base["front_matter"] = ir.front_matter_html

    for page in ir.front_pages:
        body, _ = expand_placeholders(
            normalize_var_spans_to_tokens(page.body_html),
            base,
            unknown="keep",
        )
        page.body_html = ensure_semantic_mono_html(body)

    for page in ir.pages:
        body, _ = expand_placeholders(
            normalize_var_spans_to_tokens(page.body_html),
            base,
            unknown="keep",
        )
        page.body_html = ensure_semantic_mono_html(body)

    return base_placeholder_values(ir)


def _toc_nav_ol(entries: list[TocEntry], *, ordered: bool) -> str:
    """EPUB nav toc list with hrefs under xhtml/."""
    if not entries:
        return "<ol></ol>"

    groups: list[tuple[str | None, str | None, list[TocEntry]]] = []
    current_section: str | None = None
    current_section_href: str | None = None
    current_chapters: list[TocEntry] = []
    backs: list[TocEntry] = []

    def flush() -> None:
        nonlocal current_chapters
        if current_chapters:
            groups.append((current_section, current_section_href, current_chapters))
            current_chapters = []

    for entry in entries:
        if entry.kind == "section":
            flush()
            current_section = entry.title
            current_section_href = entry.href
            continue
        if entry.kind == "back":
            flush()
            backs.append(entry)
            continue
        current_chapters.append(entry)
    flush()

    parts: list[str] = ["<ol>"]
    for section_title, section_href, chapters in groups:
        if not chapters:
            continue
        if section_title:
            if section_href:
                sec_label = (
                    f'<a href="xhtml/{html.escape(section_href)}">'
                    f"{html.escape(section_title)}</a>"
                )
            else:
                sec_label = f"<span>{html.escape(section_title)}</span>"
            parts.append(f"<li>{sec_label}<ol>")
            for ch in chapters:
                href = f"xhtml/{ch.href}" if ch.href else "#"
                parts.append(
                    f'<li><a href="{html.escape(href)}">{html.escape(ch.title)}</a></li>'
                )
            parts.append("</ol></li>")
        else:
            for ch in chapters:
                href = f"xhtml/{ch.href}" if ch.href else "#"
                parts.append(
                    f'<li><a href="{html.escape(href)}">{html.escape(ch.title)}</a></li>'
                )
    for entry in backs:
        href = f"xhtml/{entry.href}" if entry.href else "#"
        parts.append(
            f'<li><a href="{html.escape(href)}">{html.escape(entry.title)}</a></li>'
        )
    parts.append("</ol>")
    return "\n".join(parts)


def _epub_base_values(ir: CompileIR, base: dict[str, str]) -> dict[str, str]:
    """Rewrite image paths in placeholders for xhtml/ relative layout."""
    values = dict(base)
    if ir.meta.cover_image_src:
        src = ir.meta.cover_image_src
        if src.startswith("images/"):
            src = f"../{src}"
        values["cover_image"] = (
            f'<img class="rq-cover-image" src="{html.escape(src)}" alt="" />'
        )
    if ir.meta.imprint_logo_src:
        src = ir.meta.imprint_logo_src
        if src.startswith("images/"):
            src = f"../{src}"
        values["imprint_logo"] = (
            f'<img class="rq-imprint-logo" src="{html.escape(src)}" '
            f'alt="{html.escape(ir.meta.imprint_name or "Imprint")}" />'
        )
    return values


_EMPTY_COPYRIGHT_LINE_RE = re.compile(
    r'\s*<p class="rq-(?:isbn|edition|printer-line)">\s*</p>'
)
_EMPTY_SUBTITLE_RE = re.compile(r'\s*<p class="rq-book-subtitle">\s*</p>')

# role → (doc title label, epub:type, filename, manifest id)
_EPUB_ROLE_PAGE: dict[str, tuple[str, str, str, str]] = {
    "title": ("Title Page", "titlepage", "title.xhtml", "title-page"),
    "copyright": ("Copyright", "copyright-page", "copyright.xhtml", "copyright"),
    "dedication": ("Dedication", "dedication", "dedication.xhtml", "dedication"),
    "content_note": ("Content Note", "preamble", "content-note.xhtml", "content-note"),
}


def _wrap_epub_role_xhtml(
    *,
    page_label: str,
    epub_type: str,
    body_html: str,
    book_title: str,
) -> str:
    """Shared EPUB XHTML chrome around a binder role-scene body."""
    # book_title comes from placeholder values (already escaped).
    title_text = (
        f"{html.escape(page_label)} — {book_title}"
        if page_label != "Title Page"
        else book_title
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<!DOCTYPE html>\n"
        '<html xmlns="http://www.w3.org/1999/xhtml" '
        'xmlns:epub="http://www.idpf.org/2007/ops" lang="en" xml:lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8" />\n'
        f"  <title>{title_text}</title>\n"
        '  <link rel="stylesheet" type="text/css" href="../css/book.css" />\n'
        "</head>\n"
        '<body class="rq-epub rq-epub-centered">\n'
        f'  <section class="rq-centered-block" epub:type="{html.escape(epub_type)}">\n'
        f"    {body_html}\n"
        "  </section>\n"
        "</body>\n"
        "</html>\n"
    )


def _render_role_front_page(
    role: str,
    body_template: str,
    values: dict[str, str],
) -> str | None:
    meta = _EPUB_ROLE_PAGE.get(role)
    if not meta:
        return None
    page_label, epub_type, _fname, _fid = meta
    expanded = _apply(normalize_var_spans_to_tokens(body_template), values)
    expanded = _rewrite_images_for_xhtml(expanded)
    if role == "copyright":
        expanded = _EMPTY_COPYRIGHT_LINE_RE.sub("", expanded)
    if role == "title":
        expanded = _EMPTY_SUBTITLE_RE.sub("", expanded)
    expanded = adapt_role_paragraph_html(expanded, role)
    expanded = ensure_semantic_mono_html(expanded)
    return _wrap_epub_role_xhtml(
        page_label=page_label,
        epub_type=epub_type,
        body_html=expanded,
        book_title=values.get("title") or "Untitled",
    )


def render_epub(
    project_slug: str,
    *,
    job_id: str,
    settings: Settings | None = None,
    progress: ProgressCb | None = None,
    include_ids: set[str] | None = None,
    config_override: dict[str, Any] | None = None,
    ir: CompileIR | None = None,
) -> Path:
    """Build EPUB under ``_exports/<job_id>/<job_id>.epub``."""
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    ensure_export_layout(root)
    config = dict(ProjectService(settings).get(project_slug))
    apply_config_override(config, config_override)
    try:
        config["project_fonts"] = ensure_project_font_licenses(
            project_slug, settings=settings
        )
    except Exception:
        pass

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

    report(20, "Expanding placeholders")
    base = _expand_ir_bodies(ir)
    values = _epub_base_values(ir, base)

    tpl_dir = project_epub_templates_dir(root)
    page_tpl = (tpl_dir / "page.html").read_text(encoding="utf-8")
    base_css = (tpl_dir / "styles.css").read_text(encoding="utf-8")
    fm_dir = tpl_dir / "front_matter"

    work = root / "_exports" / job_id / "epub_build"
    if work.exists():
        shutil.rmtree(work)
    epub_root = work / "EPUB"
    xhtml_dir = epub_root / "xhtml"
    css_dir = epub_root / "css"
    fonts_dir = epub_root / "fonts"
    images_dir = epub_root / "images"
    for d in (xhtml_dir, css_dir, fonts_dir, images_dir, work / "META-INF"):
        d.mkdir(parents=True, exist_ok=True)

    from app.compile.ir import (
        _STOCK_MAJOR_ORNAMENT,
        _STOCK_MAJOR_ORNAMENT_KEY,
        major_break_ornament_css,
    )

    report(35, "Copying assets and fonts")
    for rel, zip_rel in ir.image_map.items():
        if rel == _STOCK_MAJOR_ORNAMENT_KEY:
            src = _STOCK_MAJOR_ORNAMENT
        else:
            src = root / rel
            if not src.is_file():
                src = root / "assets" / "images" / Path(rel).name
        if src.is_file():
            # zip_rel is images/name
            dest = epub_root / zip_rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)

    html_chunks = (
        [ir.front_matter_html]
        + list(ir.epub_front_templates.values())
        + [p.body_html for p in ir.front_pages]
        + [p.body_html for p in ir.pages]
        + [ir.meta.dedication, ir.meta.content_note]
    )
    emoji_clusters = collect_emoji_clusters(html_chunks)
    emoji_mono, emoji_color, _mode = resolve_emoji_fonts(config)
    emoji_svgs: dict[str, str] = {}
    master = resolve_colrv1_master(resolve_core_fonts_root())
    if emoji_clusters and master is not None:
        rendered = render_emoji_svgs(
            master=master,
            clusters=emoji_clusters,
            dest_dir=images_dir / "emoji",
        )
        emoji_svgs = {
            cluster: f"../images/emoji/{name}" for cluster, name in rendered.items()
        }
    # Mono WOFF2 stays only when a cluster could not become an SVG.
    svg_complete = bool(emoji_clusters) and set(emoji_svgs) == emoji_clusters

    drop_caps = resolve_drop_caps(config, root)
    font_css = copy_fonts_for_export(
        project_root=root,
        custom_styles=drop_caps.font_styles(
            config.get("custom_styles")
            if isinstance(config.get("custom_styles"), dict)
            else None
        ),
        project_fonts=config.get("project_fonts")
        if isinstance(config.get("project_fonts"), list)
        else None,
        dest_fonts_dir=fonts_dir,
        project_config=config if isinstance(config, dict) else None,
        emoji_clusters=emoji_clusters,
        compile_target="epub",
        skip_emoji_fonts=svg_complete,
    )
    # Font CSS from HTML export uses url('../fonts/...') which matches EPUB/css/
    body_stack = manuscript_font_family_stack(
        "Source Serif 4",
        emoji_color=emoji_color,
        emoji_mono=emoji_mono,
    )
    patched_base = base_css.replace(
        'font-family: "Source Serif 4", "Noto Emoji", Georgia, serif;',
        f"font-family: {body_stack};",
    )
    include_colors = bool(config.get("export_font_colors"))
    color_css = (
        custom_color_css(collect_custom_color_classes(html_chunks))
        if include_colors
        else ""
    )
    style_rules = build_book_style_rules(
        config.get("custom_styles")
        if isinstance(config.get("custom_styles"), dict)
        else None,
        emoji_color=emoji_color,
        emoji_mono=emoji_mono,
        include_font_colors=include_colors,
    )
    break_css = major_break_ornament_css(ir.major_break_ornament_zip)
    (css_dir / "book.css").write_text(
        "\n\n".join(
            p
            for p in (
                patched_base,
                font_css,
                style_rules,
                drop_caps.css(),
                color_css,
                break_css,
            )
            if p
        )
        + "\n",
        encoding="utf-8",
    )

    report(50, "Rendering EPUB pages")
    manifest: list[tuple[str, str, str]] = []  # id, href, media-type
    spine: list[str] = []
    landmarks: list[tuple[str, str, str]] = []  # epub:type, href, label

    def _prepare_xhtml(content: str) -> str:
        if emoji_svgs:
            content = replace_emoji_with_images(content, emoji_svgs)
        content = ensure_html_generator_meta(content)
        return _xhtml_void_self_close(content)

    def add_xhtml(file_id: str, filename: str, content: str, *, linear: bool = True) -> None:
        path = xhtml_dir / filename
        path.write_text(_prepare_xhtml(content), encoding="utf-8")
        href = f"xhtml/{filename}"
        manifest.append((file_id, href, "application/xhtml+xml"))
        if linear:
            spine.append(file_id)

    # Cover (image-only; XHTML still generated from stock/export cover template)
    if ir.meta.cover_image_src:
        cover_path = fm_dir / "cover.html"
        if not cover_path.is_file():
            from app.compile.seed import stock_epub_dir

            cover_path = stock_epub_dir() / "front_matter" / "cover.html"
        cover_tpl = cover_path.read_text(encoding="utf-8")
        add_xhtml("cover", "cover.xhtml", _apply(cover_tpl, values))
        landmarks.append(("cover", "xhtml/cover.xhtml", "Cover"))
        # Cover image in manifest with properties
        cover_name = Path(ir.meta.cover_image_src).name
        cover_href = f"images/{cover_name}"
        manifest.append(("cover-image", cover_href, _media_type(Path(cover_name))))

    # Title / copyright / dedication / content note from binder EPUB role scenes
    templates = ir.epub_front_templates

    def _add_role(role: str, *, required: bool = True) -> None:
        meta = _EPUB_ROLE_PAGE[role]
        page_label, epub_type, fname, file_id = meta
        body = templates.get(role) or ""
        if not body.strip() and not required:
            return
        rendered = _render_role_front_page(role, body, values)
        if not rendered:
            return
        add_xhtml(file_id, fname, rendered)
        landmarks.append((epub_type, f"xhtml/{fname}", page_label))

    _add_role("title", required=True)

    # Copyright (omit if no holder and no imprint)
    if (
        (ir.meta.copyright or "").strip()
        or (ir.meta.imprint_name or "").strip()
        or ir.meta.imprint_logo_src
        or isbns_present(ir.meta.isbns, legacy_isbn=ir.meta.isbn)
        or (ir.meta.edition or "").strip()
        or (ir.meta.printer_line or "").strip()
    ):
        _add_role("copyright", required=True)

    # Dedication / content note: omit when Export fields empty
    if (ir.meta.dedication or "").strip():
        _add_role("dedication", required=True)
    if (ir.meta.content_note or "").strip():
        _add_role("content_note", required=True)

    # Binder front matter
    for i, page in enumerate(ir.front_pages):
        fname = page.filename.replace(".html", ".xhtml")
        page_values = {
            **values,
            "content": _rewrite_images_for_xhtml(
                rewrite_xrefs(page.body_html, ir, mode="epub", settings=settings)
            ),
            "chapter_dom_id": _chapter_dom_id(page),
            "chapter_title": page.heading_html,
            "chapter_title_class": "rq-chapter-title",
            "chapter_header_image": "",
            "chapter_subtitle": "",
            "chapter_epigraph": "",
        }
        rendered = _apply(page_tpl, page_values)
        # Soften epub:type for front matter scenes
        rendered = rendered.replace(
            'epub:type="bodymatter chapter"',
            'epub:type="frontmatter"',
        )
        add_xhtml(f"front-{i}", fname, rendered)

    # nav.xhtml (toc + landmarks) — after front matter pages so we know chapter hrefs
    # Chapters / back matter next, but nav references them — build chapter files first then nav? 
    # Standard: nav can be anywhere in spine; often after front matter.
    chapter_files: list[tuple[str, str, str]] = []  # id, fname, content
    for i, page in enumerate(ir.pages):
        fname = page.filename.replace(".html", ".xhtml")
        content = rewrite_xrefs(page.body_html, ir, mode="epub", settings=settings)
        if page.kind == "chapter":
            content = drop_caps.wrap(content)
        # Update toc hrefs to .xhtml
        page_values = {
            **values,
            "content": _rewrite_images_for_xhtml(content),
            "chapter_dom_id": _chapter_dom_id(page),
            "chapter_title": page.heading_html,
            "chapter_title_class": (
                "rq-section-title"
                if page.kind == "section"
                else "rq-chapter-title"
            ),
            "chapter_header_image": _header_image_html(page.header_image_zip),
            "chapter_subtitle": _subtitle_html(page.subtitle),
            "chapter_epigraph": _epigraph_html(
                page.epigraph_quote, page.epigraph_attribution
            ),
        }
        rendered = _apply(page_tpl, page_values)
        if page.kind == "section":
            rendered = rendered.replace(
                'epub:type="bodymatter chapter"',
                'epub:type="bodymatter part"',
            )
        elif page.kind == "back":
            rendered = rendered.replace(
                'epub:type="bodymatter chapter"',
                'epub:type="backmatter"',
            )
        file_id = f"page-{i}"
        chapter_files.append((file_id, fname, rendered))

    # Fix TOC entry hrefs to .xhtml for nav
    toc_entries = []
    for entry in ir.toc_entries:
        href = entry.href
        if href and href.endswith(".html"):
            href = href[:-5] + ".xhtml"
        toc_entries.append(
            TocEntry(
                kind=entry.kind,
                title=entry.title,
                href=href,
                section_id=entry.section_id,
            )
        )

    toc_ol = _toc_nav_ol(toc_entries, ordered=ir.toc_ordered)
    landmark_lis = []
    for epub_type, href, label in landmarks:
        landmark_lis.append(
            f'<li><a epub:type="{html.escape(epub_type)}" href="{html.escape(href)}">'
            f"{html.escape(label)}</a></li>"
        )
    # Bodymatter landmark → first chapter if any
    if chapter_files:
        first_fname = chapter_files[0][1]
        landmark_lis.append(
            f'<li><a epub:type="bodymatter" href="xhtml/{html.escape(first_fname)}">'
            f"Start of Content</a></li>"
        )

    nav_xhtml = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="en" xml:lang="en">
<head>
  <meta charset="utf-8" />
  <title>Contents — {html.escape(ir.meta.title)}</title>
  <link rel="stylesheet" type="text/css" href="css/book.css" />
</head>
<body class="rq-epub">
  <nav epub:type="toc" id="toc" role="doc-toc">
    <h1>Contents</h1>
    {toc_ol}
  </nav>
  <nav epub:type="landmarks" id="landmarks" hidden="">
    <ol>
      {"".join(landmark_lis)}
    </ol>
  </nav>
</body>
</html>
"""
    (epub_root / "nav.xhtml").write_text(_prepare_xhtml(nav_xhtml), encoding="utf-8")
    manifest.append(("nav", "nav.xhtml", "application/xhtml+xml"))
    spine.append("nav")

    for file_id, fname, content in chapter_files:
        add_xhtml(file_id, fname, content)

    # CSS + fonts + remaining images to manifest
    # IDs must include path dirs: families can share names like roman.woff2.
    manifest.append(("css-book", "css/book.css", "text/css"))
    for font_path in sorted(fonts_dir.rglob("*")):
        if font_path.is_file():
            rel = font_path.relative_to(epub_root).as_posix()
            fid = "font-" + re.sub(r"[^a-zA-Z0-9_-]", "-", rel)
            manifest.append((fid, rel, _media_type(font_path)))
    for img_path in sorted(images_dir.rglob("*")):
        if not img_path.is_file():
            continue
        rel = img_path.relative_to(epub_root).as_posix()
        if any(m[1] == rel for m in manifest):
            continue
        fid = "img-" + re.sub(r"[^a-zA-Z0-9_-]", "-", rel)
        manifest.append((fid, rel, _media_type(img_path)))

    # Dedupe spine (nav may have been added twice via broken logic) — rebuild cleanly
    # The add_xhtml for chapters already appended; nav was appended once. Good.

    book_id = f"urn:uuid:{ProjectService(settings).ensure_epub_id(project_slug)}"
    # package.opf
    manifest_xml = []
    for mid, href, mt in manifest:
        props = ""
        if mid == "nav":
            props = ' properties="nav"'
        elif mid == "cover-image":
            props = ' properties="cover-image"'
        manifest_xml.append(
            f'    <item id="{html.escape(mid)}" href="{html.escape(href)}" '
            f'media-type="{html.escape(mt)}"{props}/>'
        )
    # Unique spine ids in order, keep first occurrence
    seen_spine: set[str] = set()
    spine_clean: list[str] = []
    for sid in spine:
        if sid not in seen_spine:
            seen_spine.add(sid)
            spine_clean.append(sid)
    # Ensure nav sits before first chapter page-*
    if "nav" in spine_clean:
        spine_clean = [s for s in spine_clean if s != "nav"]
        insert_at = 0
        for i, sid in enumerate(spine_clean):
            if sid.startswith("page-"):
                insert_at = i
                break
            insert_at = i + 1
        spine_clean.insert(insert_at, "nav")

    spine_xml = [
        f'    <itemref idref="{html.escape(sid)}"/>' for sid in spine_clean
    ]
    meta_cover = (
        '    <meta name="cover" content="cover-image"/>\n' if ir.meta.cover_image_src else ""
    )
    from datetime import datetime, timezone

    modified = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    opf = f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="book-id" xml:lang="en">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="book-id">{html.escape(book_id)}</dc:identifier>
    <dc:title>{html.escape(ir.meta.title)}</dc:title>
    <dc:language>en</dc:language>
    <dc:creator>{html.escape(ir.meta.author or "Unknown")}</dc:creator>
{meta_cover}    <meta name="generator" content="{html.escape(compile_generator(), quote=True)}"/>
    <meta property="dcterms:modified">{modified}</meta>
  </metadata>
  <manifest>
{chr(10).join(manifest_xml)}
  </manifest>
  <spine>
{chr(10).join(spine_xml)}
  </spine>
</package>
"""
    (epub_root / "package.opf").write_text(opf, encoding="utf-8")

    (work / "META-INF" / "container.xml").write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="EPUB/package.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
""",
        encoding="utf-8",
    )

    report(85, "Writing EPUB zip")
    epub_path = root / "_exports" / job_id / f"{job_id}.epub"
    if epub_path.exists():
        epub_path.unlink()
    with zipfile.ZipFile(epub_path, "w") as zf:
        # mimetype must be first and stored uncompressed
        zf.writestr(
            "mimetype",
            "application/epub+zip",
            compress_type=zipfile.ZIP_STORED,
        )
        for path in sorted(work.rglob("*")):
            if not path.is_file():
                continue
            arc = path.relative_to(work).as_posix()
            if arc == "mimetype":
                continue
            zf.write(path, arc, compress_type=zipfile.ZIP_DEFLATED)

    report(100, "Done")
    shutil.rmtree(work, ignore_errors=True)
    return epub_path


def compile_epub(
    project_slug: str,
    job_id: str,
    settings: Settings | None = None,
    progress: ProgressCb | None = None,
    include_ids: set[str] | None = None,
    config_override: dict[str, Any] | None = None,
    ir: CompileIR | None = None,
) -> dict[str, Any]:
    from app.fs.backup_restore import download_basename

    epub_path = render_epub(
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
    artifact_name = f"{download_basename(title, fallback=project_slug)}.epub"
    return {
        "artifact_path": str(epub_path),
        "artifact_name": artifact_name,
        "size": epub_path.stat().st_size if epub_path.is_file() else 0,
    }
