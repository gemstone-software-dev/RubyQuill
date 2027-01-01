"""Build profile-agnostic compile IR from binder + matter."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote

from app.compile.chapter_heading import normalize_chapter_heading_format
from app.compile.config_override import apply_config_override
from app.compile.isbns import (
    first_isbn,
    isbn_display_lines,
    resolve_isbn_rows,
)
from app.compile.footnotes import normalize_marker_style, rewrite_footnote_markers
from app.compile.drop_caps import resolve_drop_caps
from app.compile.figures import apply_figure_caption_numbers
from app.compile.openings import mark_openings
from app.compile.placeholders import (
    build_glossary_html,
    escape_plain,
    imprint_logo_html,
    normalize_var_spans_to_tokens,
    plain_text_to_role_paragraphs,
    strip_comments,
    strip_scene_header,
)
from app.config import Settings, get_settings
from app.fs.lore import list_cards
from app.fs.paths import resolve_project
from app.fs.project import ProjectService
from app.fs.tree import (
    BreakNode,
    FolderNode,
    SceneNode,
    load_manuscript_tree,
    load_matter_folder,
)

_STOCK_MAJOR_ORNAMENT = (
    Path(__file__).resolve().parent / "ornaments" / "major_scene_break.svg"
)
_STOCK_MAJOR_ORNAMENT_KEY = "__stock__/ornaments/major_scene_break.svg"
_STOCK_MAJOR_ORNAMENT_ZIP = "images/rq-major-break.svg"

PageKind = Literal["chapter", "back", "front", "section"]

_IMG_SRC_RE = re.compile(
    r'(<img\b[^>]*\bsrc=")([^"]+)(")',
    re.I,
)
_API_IMAGE_RE = re.compile(
    r"^/api/projects/[^/]+/assets/images/(.+)$",
    re.I,
)


def _strip_src_query(src: str) -> str:
    """Drop display cache-bust ``?`` / ``#`` so compile maps the stored filename."""
    return (src or "").split("?", 1)[0].split("#", 1)[0]

_GENERIC_CHAPTER_RE = re.compile(
    r"^chapter\s+\d+\s*$",
    re.I,
)
_CHAPTER_NUM_PREFIX_RE = re.compile(
    r"^chapter\s+\d+\s*:\s*",
    re.I,
)


@dataclass
class TocEntry:
    kind: Literal["section", "chapter", "back"]
    title: str
    href: str | None = None
    section_id: str | None = None


@dataclass
class CompilePage:
    kind: PageKind
    id: str
    title: str
    slug: str
    filename: str
    heading_html: str
    body_html: str
    section_id: str | None = None
    section_title: str | None = None
    number_label: str | None = None
    header_image_zip: str | None = None
    subtitle: str | None = None
    epigraph_quote: str | None = None
    epigraph_attribution: str | None = None


@dataclass
class BookMeta:
    title: str  # book title (export); falls back to project title
    subtitle: str  # optional book subtitle for title pages
    project_title: str
    author: str
    content_note: str
    dedication: str
    copyright: str  # holder only
    imprint_name: str
    isbn: str
    isbns: list[dict[str, str]]
    edition: str
    printer_line: str
    imprint_logo_src: str | None
    cover_image_src: str | None
    project_slug: str
    year: str
    manuscript_legal_name: str = ""
    manuscript_address: str = ""
    manuscript_phone: str = ""
    manuscript_email: str = ""
    manuscript_pronouns: str = ""
    manuscript_affiliations: str = ""


@dataclass
class CompileIR:
    meta: BookMeta
    pages: list[CompilePage] = field(default_factory=list)
    front_pages: list[CompilePage] = field(default_factory=list)
    front_matter_html: str = ""
    # EPUB role → TipTap/HTML body (placeholders expanded by the EPUB writer).
    epub_front_templates: dict[str, str] = field(default_factory=dict)
    html_front_templates: dict[str, str] = field(default_factory=dict)
    print_front_templates: dict[str, str] = field(default_factory=dict)
    toc_entries: list[TocEntry] = field(default_factory=list)
    # True → nested <ol> (name-only chapter labels). False → nested unmarked <ul>.
    toc_ordered: bool = False
    image_map: dict[str, str] = field(default_factory=dict)  # project rel -> zip rel
    major_break_ornament_zip: str = _STOCK_MAJOR_ORNAMENT_ZIP
    warnings: list[str] = field(default_factory=list)
    glossary_values: dict[str, str] = field(default_factory=dict)
    # Cross-reference targets among included pages. Scene ids are live ids.
    xref_chapters: dict[str, dict[str, str]] = field(default_factory=dict)
    xref_scenes: dict[str, dict[str, str]] = field(default_factory=dict)
    xref_anchors: dict[str, str] = field(default_factory=dict)


def slugify(text: str, fallback: str = "page") -> str:
    cleaned = unquote(text or "").strip().lower()
    cleaned = re.sub(r"[^\w\s-]", "", cleaned, flags=re.UNICODE)
    cleaned = re.sub(r"[\s_]+", "-", cleaned).strip("-")
    return cleaned or fallback


def chapter_display_title(
    title: str,
    index: int,
    heading_format: str | None,
) -> tuple[str, str | None, bool]:
    """Return (display_title, number_label, has_real_title).

    has_real_title False when the chapter is effectively a number-only heading.
    ``heading_format`` accepts project ids and legacy ``number`` / ``both``.
    """
    raw = (title or "").strip() or f"Chapter {index}"
    fmt = normalize_chapter_heading_format(heading_format)
    generic = bool(_GENERIC_CHAPTER_RE.match(raw))
    num_label = f"Chapter {index}"
    bare_label = str(index)

    if fmt == "bare-number":
        return bare_label, bare_label, False
    if fmt == "chapter-number":
        return num_label, num_label, False
    if fmt == "title":
        return raw, None, not generic
    # chapter-number-title
    if generic:
        # Title already looks like Chapter N — don't prefix again
        return raw, num_label, False
    return f"{num_label}: {raw}", num_label, True


def _read_scene_body(html_path: Path) -> str:
    raw = html_path.read_text(encoding="utf-8")
    body = strip_scene_header(raw)
    body = strip_comments(body)
    body = normalize_var_spans_to_tokens(body)
    return body.strip()


def _rewrite_images(
    html_text: str,
    *,
    image_map: dict[str, str],
    used_names: set[str],
) -> str:
    def _repl(match: re.Match[str]) -> str:
        prefix, src, suffix = match.group(1), match.group(2), match.group(3)
        src = _strip_src_query(src)
        name: str | None = None
        api = _API_IMAGE_RE.match(src)
        if api:
            name = unquote(_strip_src_query(api.group(1)))
        elif src.startswith("assets/images/"):
            name = src.split("/", 2)[-1]
        elif "/assets/images/" in src:
            name = src.rsplit("/", 1)[-1]
        if not name:
            return match.group(0)
        used_names.add(name)
        zip_rel = f"images/{name}"
        image_map[f"assets/images/{name}"] = zip_rel
        return f"{prefix}{zip_rel}{suffix}"

    return _IMG_SRC_RE.sub(_repl, html_text)


def chapter_slug_source(title: str, index: int) -> str:
    """Title text used for filename slug (no Chapter N: display prefix)."""
    raw = (title or "").strip()
    if not raw or _GENERIC_CHAPTER_RE.match(raw):
        return ""
    stripped = _CHAPTER_NUM_PREFIX_RE.sub("", raw).strip()
    return stripped or raw


# Inserted between binder scenes within a chapter (editor default kind).
_SCENE_BOUNDARY_BREAK = '<hr data-rq-break="minor" />'
_MAJOR_BOUNDARY_BREAK = '<hr data-rq-break="major" />'


def join_scene_bodies(bodies: list[str]) -> str:
    """Concatenate non-empty scene HTML with a minor scene break between each."""
    if not bodies:
        return ""
    if len(bodies) == 1:
        return bodies[0]
    return f"\n{_SCENE_BOUNDARY_BREAK}\n".join(bodies)


def _anchor_slugs(html_text: str) -> list[str]:
    from app.compile.xrefs import find_anchor_slugs

    return find_anchor_slugs(html_text)


def scene_boundary_html(scene_id: str) -> str:
    """Invisible compile target for a scene cross-reference."""
    return (
        f'<span id="rq-scene-{scene_id}" data-rq-scene="{scene_id}"></span>'
    )


def join_chapter_segments(
    segments: list[tuple[str, str | None] | tuple[str, str | None, str | None]],
) -> str:
    """Join ordered chapter segments.

    Each segment is ``(\"scene\", html)`` or ``(\"scene\", html, scene_id)``
    or ``(\"break\", None)``. Consecutive scenes get a minor break; a binder
    break between scenes emits a major break instead (no extra minor).
    A scene id prefixes an invisible ``rq-scene-`` anchor.
    """
    parts: list[str] = []
    pending_major = False
    have_content = False
    for seg in segments:
        kind = seg[0]
        html_part = seg[1] if len(seg) > 1 else None
        scene_id = seg[2] if len(seg) > 2 else None
        if kind == "break":
            if have_content:
                pending_major = True
            continue
        if not html_part:
            continue
        if have_content:
            parts.append(
                _MAJOR_BOUNDARY_BREAK if pending_major else _SCENE_BOUNDARY_BREAK
            )
        chunk = html_part
        if scene_id:
            chunk = f"{scene_boundary_html(scene_id)}\n{html_part}"
        parts.append(chunk)
        have_content = True
        pending_major = False
    return "\n".join(parts) if parts else ""


def major_break_ornament_css(ornament_zip_rel: str) -> str:
    """CSS for major binder breaks — ~20px ornament via mask + ink color."""
    # Mask keeps the stock (or custom) art monochrome against chapter text color.
    return (
        ".rq-chapter-body hr[data-rq-break=\"major\"] {\n"
        "  border: none;\n"
        "  height: 20px;\n"
        "  margin: 2rem auto;\n"
        "  max-width: 12rem;\n"
        "  background-color: currentColor;\n"
        f"  -webkit-mask: url(../{ornament_zip_rel}) center / contain no-repeat;\n"
        f"  mask: url(../{ornament_zip_rel}) center / contain no-repeat;\n"
        "}\n"
        ".rq-chapter-body hr[data-rq-break=\"minor\"],\n"
        ".rq-chapter-body hr[data-rq-break=\"spacer\"],\n"
        ".rq-chapter-body hr[data-rq-break=\"none\"] {\n"
        "  border: none;\n"
        "  margin-top: 2rem;\n"
        "  margin-bottom: 2rem;\n"
        "  background: transparent;\n"
        "  height: 0;\n"
        "}\n"
        ".rq-chapter-body hr[data-rq-break=\"page\"] {\n"
        "  break-before: page;\n"
        "  page-break-before: always;\n"
        "  border: none;\n"
        "  border-top: 1px dashed currentColor;\n"
        "  width: 90%;\n"
        "  height: 0;\n"
        "  margin: 1.5rem auto;\n"
        "  background: transparent;\n"
        "}\n"
        "@media print {\n"
        "  .rq-chapter-body hr[data-rq-break=\"page\"] {\n"
        "    border: none;\n"
        "    margin: 0;\n"
        "  }\n"
        "}\n"
    )


def resolve_major_break_ornament(
    config: dict[str, Any],
    *,
    image_map: dict[str, str],
    used_images: set[str],
) -> str:
    """Map custom or stock ornament into ``image_map``; return zip-relative path."""
    raw = config.get("major_break_ornament")
    if isinstance(raw, str) and raw.strip():
        mapped = _map_asset_image(
            raw.strip(), image_map=image_map, used_images=used_images
        )
        if mapped:
            return mapped
    image_map[_STOCK_MAJOR_ORNAMENT_KEY] = _STOCK_MAJOR_ORNAMENT_ZIP
    used_images.add(Path(_STOCK_MAJOR_ORNAMENT_ZIP).name)
    return _STOCK_MAJOR_ORNAMENT_ZIP


def build_toc_html(entries: list[TocEntry], *, ordered: bool) -> str:
    """Build TOC as one unmarked outer ``<ul>``.

    - Multi-section: each section is an ``<li>`` with a ``span.rq-toc-section-name``
      plus a nested chapter list.
    - Single section: one chapters ``<li>`` with no section label.
    - Nested list is ``<ol start>`` only when ``ordered`` (name-only labels);
      otherwise unmarked ``<ul>``.
    - Back-matter items are top-level ``<li>`` siblings (not a nested list).
    """
    if not entries:
        return '<p class="rq-toc-empty">No chapters yet.</p>'

    # Group: sequence of (section_title|None, section_href|None, chapters[]) then backs
    groups: list[tuple[str | None, str | None, list[TocEntry]]] = []
    current_section: str | None = None
    current_section_href: str | None = None
    current_chapters: list[TocEntry] = []
    backs: list[TocEntry] = []
    saw_section = False

    def flush_chapters() -> None:
        nonlocal current_chapters
        if current_chapters:
            groups.append((current_section, current_section_href, current_chapters))
            current_chapters = []

    for entry in entries:
        if entry.kind == "section":
            flush_chapters()
            current_section = entry.title
            current_section_href = entry.href
            saw_section = True
            continue
        if entry.kind == "back":
            flush_chapters()
            backs.append(entry)
            continue
        current_chapters.append(entry)
    flush_chapters()

    # If we never emitted section markers (single-section book), one unlabeled group
    if not saw_section and not groups and any(e.kind == "chapter" for e in entries):
        # Shouldn't happen if chapters were collected; safety no-op
        pass

    parts: list[str] = ['<ul class="rq-toc-root">']
    chapter_count = 0

    def nested_open(start_at: int) -> str:
        if ordered:
            if start_at > 1:
                return f'<ol start="{start_at}">'
            return "<ol>"
        return '<ul class="rq-toc-plain">'

    def nested_close() -> str:
        return "</ol>" if ordered else "</ul>"

    for section_title, section_href, chapters in groups:
        if not chapters:
            continue
        start_at = chapter_count + 1
        inner = [nested_open(start_at)]
        for ch in chapters:
            chapter_count += 1
            href = ch.href or "#"
            inner.append(
                f'<li><a href="{escape_plain(href)}">{escape_plain(ch.title)}</a></li>'
            )
        inner.append(nested_close())
        nested = "\n".join(inner)
        if section_title:
            if section_href:
                name_html = (
                    f'<a class="rq-toc-section-name" href="{escape_plain(section_href)}">'
                    f"{escape_plain(section_title)}</a>"
                )
            else:
                name_html = (
                    f'<span class="rq-toc-section-name">{escape_plain(section_title)}</span>'
                )
            parts.append(f"<li>{name_html}<br />\n{nested}\n</li>")
        else:
            parts.append(f'<li class="rq-toc-chapters">\n{nested}\n</li>')

    for entry in backs:
        href = entry.href or "#"
        parts.append(
            f'<li><a href="{escape_plain(href)}">{escape_plain(entry.title)}</a></li>'
        )

    parts.append("</ul>")
    return "\n".join(parts)


def _map_asset_image(
    cfg_path: str | None,
    *,
    image_map: dict[str, str],
    used_images: set[str],
) -> str | None:
    if not isinstance(cfg_path, str) or not cfg_path.strip():
        return None
    rel = _strip_src_query(cfg_path.strip().lstrip("/"))
    if not rel.startswith("assets/images/"):
        name = Path(rel).name
        rel = f"assets/images/{name}"
    name = Path(_strip_src_query(rel)).name
    zip_rel = f"images/{name}"
    image_map[rel] = zip_rel
    used_images.add(name)
    return zip_rel


def _id_included(include_ids: set[str] | None, node_id: str) -> bool:
    return include_ids is None or node_id in include_ids


def _folder_meta_str(meta: dict[str, Any], key: str) -> str | None:
    raw = meta.get(key)
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    return cleaned or None


def build_compile_ir(
    project_slug: str,
    *,
    settings: Settings | None = None,
    include_ids: set[str] | None = None,
    config_override: dict[str, Any] | None = None,
) -> CompileIR:
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    config = dict(ProjectService(settings).get(project_slug))
    apply_config_override(config, config_override)
    heading_format = normalize_chapter_heading_format(
        config.get("chapter_heading_format")
    )
    tree = load_manuscript_tree(project_slug)
    front = load_matter_folder(project_slug, "front_matter")
    back = load_matter_folder(project_slug, "back_matter")

    image_map: dict[str, str] = {}
    used_images: set[str] = set()
    imprint_zip = _map_asset_image(
        config.get("imprint_logo") if isinstance(config.get("imprint_logo"), str) else None,
        image_map=image_map,
        used_images=used_images,
    )
    cover_zip = _map_asset_image(
        config.get("cover_image") if isinstance(config.get("cover_image"), str) else None,
        image_map=image_map,
        used_images=used_images,
    )
    default_chapter_header_zip = _map_asset_image(
        config.get("default_chapter_header_image")
        if isinstance(config.get("default_chapter_header_image"), str)
        else None,
        image_map=image_map,
        used_images=used_images,
    )
    ornament_zip = resolve_major_break_ornament(
        config, image_map=image_map, used_images=used_images
    )

    project_title = str(config.get("title") or "Untitled")
    book_title = str(config.get("book_title") or "").strip() or project_title
    book_subtitle = str(config.get("book_subtitle") or "").strip()
    year = str(datetime.now(timezone.utc).year)
    isbn_rows = resolve_isbn_rows(config)
    meta = BookMeta(
        title=book_title,
        subtitle=book_subtitle,
        project_title=project_title,
        author=str(config.get("author") or ""),
        manuscript_legal_name=str(config.get("manuscript_legal_name") or ""),
        manuscript_address=str(config.get("manuscript_address") or ""),
        manuscript_phone=str(config.get("manuscript_phone") or ""),
        manuscript_email=str(config.get("manuscript_email") or ""),
        manuscript_pronouns=str(config.get("manuscript_pronouns") or ""),
        manuscript_affiliations=str(config.get("manuscript_affiliations") or ""),
        content_note=str(config.get("content_note") or ""),
        dedication=str(config.get("dedication") or ""),
        copyright=str(config.get("copyright") or ""),
        imprint_name=str(config.get("imprint_name") or ""),
        isbn=first_isbn(isbn_rows),
        isbns=isbn_rows,
        edition=str(config.get("edition") or ""),
        printer_line=str(config.get("printer_line") or ""),
        imprint_logo_src=imprint_zip,
        cover_image_src=cover_zip,
        project_slug=project_slug,
        year=year,
    )

    ir = CompileIR(
        meta=meta,
        image_map=image_map,
        major_break_ornament_zip=ornament_zip,
    )
    marker_style = normalize_marker_style(config.get("footnote_marker_style"))

    # Front matter: per-scene pages + concat fragment for HTML index.
    # Only ``front_matter/default`` scenes; nested format role folders are loaded separately.
    front_parts: list[str] = []
    used_slugs: set[str] = set()

    def unique_filename(prefix: str, title: str, fallback_id: str) -> tuple[str, str]:
        """``prefix-slug.html``, or ``prefix.html`` when title slug is empty."""
        base = slugify(title, fallback="") if (title or "").strip() else ""
        if not base:
            slug = prefix
            n = 2
            while slug in used_slugs:
                slug = f"{prefix}-{n}"
                n += 1
            used_slugs.add(slug)
            return slug, f"{slug}.html"
        slug = base
        n = 2
        while f"{prefix}-{slug}" in used_slugs or slug in used_slugs:
            slug = f"{base}-{n}"
            n += 1
        full = f"{prefix}-{slug}"
        used_slugs.add(full)
        return full, f"{full}.html"

    for child in front.children:
        if isinstance(child, FolderNode):
            continue
        if not isinstance(child, SceneNode):
            continue
        if not _id_included(include_ids, child.id):
            continue
        body = _read_scene_body(Path(child.path))
        body = _rewrite_images(body, image_map=image_map, used_names=used_images)
        body = rewrite_footnote_markers(body, marker_style)
        if not body:
            continue
        for slug_anchor in _anchor_slugs(body):
            ir.xref_anchors.setdefault(slug_anchor, child.id)
        body = f"{scene_boundary_html(child.id)}\n{body}"
        front_parts.append(body)
        slug, filename = unique_filename("front", child.title or child.id, child.id)
        ir.xref_scenes[child.id] = {
            "filename": filename,
            "title": child.title or "Front Matter",
            "fragment": f"rq-scene-{child.id}",
            "placement": "front",
            "section_label": child.title or "Front Matter",
        }
        ir.front_pages.append(
            CompilePage(
                kind="front",
                id=child.id,
                title=child.title or "Front Matter",
                slug=slug,
                filename=filename,
                heading_html=escape_plain(child.title or "Front Matter"),
                body_html=body,
            )
        )
    ir.front_matter_html = "\n".join(front_parts)

    from app.fs.epub_matter import resolve_role_bodies

    def _role_templates(fmt: str) -> dict[str, str]:
        return {
            role: _rewrite_images(body, image_map=image_map, used_names=used_images)
            for role, body in resolve_role_bodies(
                project_slug, fmt, settings=settings
            ).items()
        }

    ir.html_front_templates = _role_templates("html")
    ir.epub_front_templates = _role_templates("epub")
    ir.print_front_templates = _role_templates("print")

    sections = [
        c for c in tree.root.children if isinstance(c, FolderNode) and c.type == "section"
    ]
    # Count included chapters for multi-section TOC (sections with ≥1 included chapter)
    # Manuscript inclusion is driven by scene ids when include_ids is set.
    # Chapter/section ids are UI cascade helpers; if a chapter id is present with
    # no listed scenes, include all of that chapter's scenes.
    def scene_selected(chapter: FolderNode, scene: SceneNode) -> bool:
        if include_ids is None:
            return True
        if scene.id in include_ids:
            return True
        if chapter.id in include_ids:
            return True
        return False

    def selected_scenes_for_chapter(chapter: FolderNode) -> list[SceneNode]:
        scenes = [s for s in chapter.children if isinstance(s, SceneNode)]
        return [s for s in scenes if scene_selected(chapter, s)]

    included_sections: list[FolderNode] = []
    for section in sections:
        chapters = [
            c
            for c in section.children
            if isinstance(c, FolderNode) and c.type == "chapter"
        ]
        if any(selected_scenes_for_chapter(ch) for ch in chapters):
            included_sections.append(section)

    multi_section = len(included_sections) > 1
    chapter_index = 0
    name_only_chapters = 0
    explicit_label_chapters = 0

    for section in sections:
        chapters = [
            c
            for c in section.children
            if isinstance(c, FolderNode) and c.type == "chapter"
        ]
        section_chapter_pages: list[tuple[FolderNode, list[SceneNode]]] = []

        for chapter in chapters:
            selected = selected_scenes_for_chapter(chapter)
            if selected:
                section_chapter_pages.append((chapter, selected))

        if not section_chapter_pages:
            continue

        if multi_section:
            sec_title = (section.title or "").strip() or "Section"
            sec_slug, sec_filename = unique_filename(
                "section", sec_title, section.id
            )
            ir.pages.append(
                CompilePage(
                    kind="section",
                    id=section.id,
                    title=sec_title,
                    slug=sec_slug,
                    filename=sec_filename,
                    heading_html=escape_plain(sec_title),
                    body_html="",
                    section_id=section.id,
                    section_title=sec_title,
                    subtitle=_folder_meta_str(section.meta, "subtitle"),
                    epigraph_quote=_folder_meta_str(section.meta, "epigraph_quote"),
                    epigraph_attribution=_folder_meta_str(
                        section.meta, "epigraph_attribution"
                    ),
                )
            )
            ir.toc_entries.append(
                TocEntry(
                    kind="section",
                    title=sec_title,
                    href=sec_filename,
                    section_id=section.id,
                )
            )

        for chapter, selected_scenes in section_chapter_pages:
            chapter_index += 1
            display, num_label, _has_title = chapter_display_title(
                chapter.title, chapter_index, heading_format
            )
            if heading_format == "title":
                name_only_chapters += 1
                toc_label = (chapter.title or "").strip() or display
            else:
                explicit_label_chapters += 1
                toc_label = display

            selected_ids = {s.id for s in selected_scenes}
            segments: list[tuple[str, str | None, str | None]] = []
            for child in chapter.children:
                if isinstance(child, BreakNode):
                    segments.append(("break", None, None))
                    continue
                if not isinstance(child, SceneNode) or child.id not in selected_ids:
                    continue
                body = _read_scene_body(Path(child.path))
                body = _rewrite_images(
                    body, image_map=image_map, used_names=used_images
                )
                if body:
                    for slug_anchor in _anchor_slugs(body):
                        ir.xref_anchors.setdefault(slug_anchor, child.id)
                    segments.append(("scene", body, child.id))

            body_html = rewrite_footnote_markers(
                mark_openings(join_chapter_segments(segments), first="chapter"),
                marker_style,
            )
            slug_src = chapter_slug_source(chapter.title, chapter_index)
            slug, filename = unique_filename(
                f"chapter-{chapter_index:02d}", slug_src, chapter.id
            )
            raw_title = (chapter.title or "").strip() or f"Chapter {chapter_index}"
            both_label, _both_num, _both_has = chapter_display_title(
                chapter.title, chapter_index, "both"
            )
            title_label, _title_num, title_real = chapter_display_title(
                chapter.title, chapter_index, "title"
            )
            ir.xref_chapters[chapter.id] = {
                "filename": filename,
                "fragment": f"rq-chapter-{chapter.id}",
                "label_number": f"Chapter {chapter_index}",
                "label_title": raw_title if title_real else title_label,
                "label_both": both_label,
                "placement": "chapter",
            }
            for scene in selected_scenes:
                ir.xref_scenes[scene.id] = {
                    "filename": filename,
                    "title": scene.title or "Scene",
                    "fragment": f"rq-scene-{scene.id}",
                    "placement": "chapter",
                    "section_label": both_label,
                }

            header_zip = _map_asset_image(
                _folder_meta_str(chapter.meta, "header_image"),
                image_map=image_map,
                used_images=used_images,
            )
            if header_zip is None:
                header_zip = default_chapter_header_zip

            page = CompilePage(
                kind="chapter",
                id=chapter.id,
                title=display,
                slug=slug,
                filename=filename,
                heading_html=escape_plain(display),
                body_html=body_html,
                section_id=section.id,
                section_title=section.title,
                number_label=num_label,
                header_image_zip=header_zip,
                subtitle=_folder_meta_str(chapter.meta, "subtitle"),
                epigraph_quote=_folder_meta_str(chapter.meta, "epigraph_quote"),
                epigraph_attribution=_folder_meta_str(
                    chapter.meta, "epigraph_attribution"
                ),
            )
            ir.pages.append(page)
            ir.toc_entries.append(
                TocEntry(
                    kind="chapter",
                    title=toc_label,
                    href=filename,
                    section_id=section.id,
                )
            )

    # Back matter: one page per included scene
    for child in back.children:
        if not isinstance(child, SceneNode):
            continue
        if not _id_included(include_ids, child.id):
            continue
        body = _read_scene_body(Path(child.path))
        body = _rewrite_images(body, image_map=image_map, used_names=used_images)
        body = rewrite_footnote_markers(body, marker_style)
        if body:
            for slug_anchor in _anchor_slugs(body):
                ir.xref_anchors.setdefault(slug_anchor, child.id)
            body = mark_openings(body, first="matter")
            body = f"{scene_boundary_html(child.id)}\n{body}"
        slug, filename = unique_filename("back", child.title or child.id, child.id)
        ir.xref_scenes[child.id] = {
            "filename": filename,
            "title": child.title or "Back Matter",
            "fragment": f"rq-scene-{child.id}",
            "placement": "back",
            "section_label": child.title or "Back Matter",
        }
        page = CompilePage(
            kind="back",
            id=child.id,
            title=child.title or "Back Matter",
            slug=slug,
            filename=filename,
            heading_html=escape_plain(child.title or "Back Matter"),
            body_html=body,
        )
        ir.pages.append(page)
        ir.toc_entries.append(
            TocEntry(kind="back", title=page.title, href=filename)
        )

    ir.toc_ordered = name_only_chapters > 0 and explicit_label_chapters == 0

    cards = list_cards(project_slug, settings=settings)
    ir.glossary_values = {
        "glossary.characters": build_glossary_html(cards, "character"),
        "glossary.locations": build_glossary_html(cards, "location"),
        "glossary.lore": build_glossary_html(cards, "lore"),
    }

    cleaned_map: dict[str, str] = {}
    for rel, zip_rel in image_map.items():
        if rel == _STOCK_MAJOR_ORNAMENT_KEY:
            if _STOCK_MAJOR_ORNAMENT.is_file():
                cleaned_map[rel] = zip_rel
            else:
                ir.warnings.append("Missing stock major break ornament")
            continue
        path = root / rel
        if not path.is_file() and rel.startswith("assets/images/"):
            path = root / "assets" / "images" / Path(rel).name
            rel = f"assets/images/{Path(rel).name}"
        if path.is_file():
            cleaned_map[rel] = zip_rel
        else:
            ir.warnings.append(f"Missing image: {rel}")
    ir.image_map = cleaned_map
    # Drop cover/imprint/header refs if image missing
    if meta.cover_image_src and meta.cover_image_src not in cleaned_map.values():
        meta.cover_image_src = None
    if meta.imprint_logo_src and meta.imprint_logo_src not in cleaned_map.values():
        meta.imprint_logo_src = None
    if ir.major_break_ornament_zip not in cleaned_map.values():
        ir.major_break_ornament_zip = _STOCK_MAJOR_ORNAMENT_ZIP
    for page in ir.pages:
        if page.header_image_zip and page.header_image_zip not in cleaned_map.values():
            page.header_image_zip = None
    from app.compile.xrefs import collect_xref_warnings
    from app.fs.font_licenses import collect_font_license_warnings

    ir.warnings.extend(collect_xref_warnings(ir, settings=settings))
    custom_styles = (
        config.get("custom_styles")
        if isinstance(config.get("custom_styles"), dict)
        else None
    )
    project_fonts = (
        config.get("project_fonts")
        if isinstance(config.get("project_fonts"), list)
        else None
    )
    drop_caps = resolve_drop_caps(config, root)
    ir.warnings.extend(
        drop_caps.warnings(
            page.body_html for page in ir.pages if page.kind == "chapter"
        )
    )
    ir.warnings.extend(
        collect_font_license_warnings(
            custom_styles=drop_caps.font_styles(custom_styles),
            project_fonts=project_fonts,
        )
    )
    apply_figure_caption_numbers(
        ir, enabled=bool(config.get("figure_caption_numbers"))
    )
    return ir


def base_placeholder_values(ir: CompileIR) -> dict[str, str]:
    meta = ir.meta
    values: dict[str, str] = {
        "title": escape_plain(meta.title),
        "subtitle": escape_plain(meta.subtitle),
        "projecttitle": escape_plain(meta.project_title),
        "author": escape_plain(meta.author),
        "content_note": plain_text_to_role_paragraphs(
            meta.content_note, css_class="rq-content-note", role="content_note"
        ),
        "dedication": plain_text_to_role_paragraphs(
            meta.dedication, css_class="rq-dedication", role="dedication"
        ),
        "copyright": escape_plain(meta.copyright),
        "year": escape_plain(meta.year),
        "imprint": escape_plain(meta.imprint_name),
        "isbn": "<br />".join(
            escape_plain(line) for line in isbn_display_lines(meta.isbns)
        ),
        "edition": escape_plain(meta.edition),
        "printer_line": escape_plain(meta.printer_line),
        "imprint_logo": imprint_logo_html(
            meta.imprint_logo_src, meta.imprint_name or "Imprint"
        ),
        "cover_image": (
            f'<img class="rq-cover-image" src="{escape_plain(meta.cover_image_src)}" alt="" />'
            if meta.cover_image_src
            else ""
        ),
        "front_matter": ir.front_matter_html,
        "toc": build_toc_html(ir.toc_entries, ordered=ir.toc_ordered),
        "nav_home": '<a class="rq-nav-home" href="index.html">Contents</a>',
    }
    values.update(ir.glossary_values)
    return values
