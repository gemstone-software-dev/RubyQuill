"""Render CompileIR through the project book template pack into a zip."""

from __future__ import annotations

import html
import re
import shutil
import zipfile
from pathlib import Path
from typing import Any, Callable

from app.compile.config_override import apply_config_override
from app.compile.css_export import (
    build_book_style_rules,
    collect_custom_color_classes,
    custom_color_css,
)
from app.compile.drop_caps import resolve_drop_caps
from app.compile.emoji_export import collect_emoji_clusters, resolve_emoji_fonts
from app.compile.fonts_export import copy_fonts_for_export
from app.compile.generator import ensure_html_generator_meta
from app.compile.ir import CompileIR, CompilePage, base_placeholder_values, build_compile_ir
from app.compile.xrefs import rewrite_xrefs
from app.compile.placeholders import (
    adapt_role_paragraph_html,
    expand_placeholders,
    normalize_var_spans_to_tokens,
)
from app.compile.semantic_mono import ensure_semantic_mono_html
from app.compile.seed import ensure_export_layout, project_book_templates_dir
from app.config import Settings, get_settings
from app.fs.fonts import ensure_project_font_licenses, manuscript_font_family_stack
from app.fs.paths import resolve_project
from app.fs.project import ProjectService


ProgressCb = Callable[[int, str], None]


def _chapter_dom_id(page: CompilePage) -> str:
    if page.kind == "chapter":
        return f"rq-chapter-{page.id}"
    if page.kind == "section":
        return f"rq-section-{page.id}"
    return f"rq-page-{page.id}"


def _nav_link(href: str | None, label: str, *, rel: str) -> str:
    if not href:
        return f'<span class="rq-nav-{rel} rq-nav-disabled">{html.escape(label)}</span>'
    return (
        f'<a class="rq-nav-{rel}" href="{html.escape(href)}" rel="{rel}">'
        f"{html.escape(label)}</a>"
    )


def _header_image_html(zip_rel: str | None) -> str:
    if not zip_rel:
        return ""
    return (
        f'<img class="rq-chapter-header-image" src="{html.escape(zip_rel)}" alt="" />'
    )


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


def _apply(template: str, values: dict[str, str]) -> str:
    text, _missing = expand_placeholders(template, values, unknown="keep")
    return text


_EMPTY_COPYRIGHT_LINE_RE = re.compile(
    r'\s*<p class="rq-(?:isbn|edition|printer-line)">\s*</p>'
)
_EMPTY_SUBTITLE_RE = re.compile(r'\s*<p class="rq-book-subtitle">\s*</p>')


_EMPTY_CONTENT_NOTE_SECTION_RE = re.compile(
    r'\s*<section class="rq-content-note" data-rq-if="content_note">\s*'
    r'(?:<p(?:\s[^>]*)?>\s*</p>)?\s*</section>',
    re.I,
)
_TAG_RE = re.compile(r"<[^>]+>")


def _visible_text(html_text: str) -> str:
    return html.unescape(_TAG_RE.sub("", html_text or "")).strip()


def _expand_role_html(
    body: str, values: dict[str, str], *, role: str | None = None
) -> str:
    expanded = _apply(normalize_var_spans_to_tokens(body or ""), values)
    expanded = _EMPTY_SUBTITLE_RE.sub("", expanded)
    expanded = _EMPTY_COPYRIGHT_LINE_RE.sub("", expanded)
    if role:
        expanded = adapt_role_paragraph_html(expanded, role)
    return ensure_semantic_mono_html(expanded)


def _hide_empty_sections(html_text: str) -> str:
    """Drop content-note section when placeholder expanded to empty-ish."""
    # If content note paragraph is empty, remove the section wrapper content note
    text = html_text.replace(
        '<section class="rq-content-note" data-rq-if="content_note">\n      <p></p>\n    </section>',
        "",
    )
    text = _EMPTY_CONTENT_NOTE_SECTION_RE.sub("", text)
    text = _EMPTY_SUBTITLE_RE.sub("", text)
    return _EMPTY_COPYRIGHT_LINE_RE.sub("", text)


def render_html_book_zip(
    project_slug: str,
    *,
    job_id: str,
    settings: Settings | None = None,
    progress: ProgressCb | None = None,
    include_ids: set[str] | None = None,
    config_override: dict[str, Any] | None = None,
    ir: CompileIR | None = None,
) -> Path:
    """Build IR, render book profile, write zip under _exports/<job_id>/."""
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

    # Expand placeholders inside front matter / page bodies with glossary etc.
    base = base_placeholder_values(ir)
    # Front matter may itself contain placeholders
    fm, _ = expand_placeholders(
        normalize_var_spans_to_tokens(ir.front_matter_html),
        {**base, "front_matter": ""},
        unknown="keep",
    )
    ir.front_matter_html = ensure_semantic_mono_html(fm)
    base["front_matter"] = ir.front_matter_html

    for page in ir.pages:
        body, _ = expand_placeholders(
            normalize_var_spans_to_tokens(page.body_html),
            base,
            unknown="keep",
        )
        page.body_html = ensure_semantic_mono_html(body)

    # Refresh TOC/front in base after expansions
    base = base_placeholder_values(ir)
    base["front_matter"] = rewrite_xrefs(
        ir.front_matter_html, ir, mode="html", settings=settings
    )

    report(25, "Preparing template pack")
    tpl_dir = project_book_templates_dir(root)
    index_tpl = (tpl_dir / "index.html").read_text(encoding="utf-8")
    page_tpl = (tpl_dir / "page.html").read_text(encoding="utf-8")
    base_css = (tpl_dir / "styles.css").read_text(encoding="utf-8")

    work = root / "_exports" / job_id / "site"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True, exist_ok=True)
    (work / "css").mkdir(parents=True, exist_ok=True)
    (work / "images").mkdir(parents=True, exist_ok=True)
    (work / "fonts").mkdir(parents=True, exist_ok=True)

    report(40, "Copying assets and fonts")
    from app.compile.ir import (
        _STOCK_MAJOR_ORNAMENT,
        _STOCK_MAJOR_ORNAMENT_KEY,
        major_break_ornament_css,
    )

    for rel, zip_rel in ir.image_map.items():
        if rel == _STOCK_MAJOR_ORNAMENT_KEY:
            src = _STOCK_MAJOR_ORNAMENT
        else:
            src = root / rel
            if not src.is_file():
                src = root / "assets" / "images" / Path(rel).name
        if src.is_file():
            dest = work / zip_rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)

    html_chunks = (
        [ir.front_matter_html]
        + list(ir.html_front_templates.values())
        + [p.body_html for p in ir.pages]
    )
    emoji_clusters = collect_emoji_clusters(html_chunks)
    emoji_mono, emoji_color, _emoji_mode = resolve_emoji_fonts(config)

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
        dest_fonts_dir=work / "fonts",
        project_config=config if isinstance(config, dict) else None,
        emoji_clusters=emoji_clusters,
        compile_target="html",
    )

    # Inject emoji stack into the base body rule when the template still uses a short stack.
    body_stack = manuscript_font_family_stack(
        "Source Serif 4",
        emoji_color=emoji_color,
        emoji_mono=emoji_mono,
    )
    patched_base = base_css.replace(
        'font-family: "Source Serif 4", Georgia, serif;',
        f"font-family: {body_stack};",
    )

    color_css = custom_color_css(collect_custom_color_classes(html_chunks))
    style_rules = build_book_style_rules(
        config.get("custom_styles")
        if isinstance(config.get("custom_styles"), dict)
        else None,
        emoji_color=emoji_color,
        emoji_mono=emoji_mono,
    )
    break_css = major_break_ornament_css(ir.major_break_ornament_zip)
    (work / "css" / "book.css").write_text(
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

    report(55, "Rendering index")
    if "<$title_page>" in index_tpl:
        title_html = _expand_role_html(
            ir.html_front_templates.get("title") or "", base, role="title"
        )
        note_html = _expand_role_html(
            ir.html_front_templates.get("content_note") or "",
            base,
            role="content_note",
        )
        copyright_html = _expand_role_html(
            ir.html_front_templates.get("copyright") or "", base, role="copyright"
        )
        if not _visible_text(note_html):
            note_html = ""
        base["title_page"] = title_html
        base["content_note_page"] = note_html
        base["copyright_page"] = copyright_html
    index_html = _apply(index_tpl, base)
    index_html = _hide_empty_sections(index_html)
    index_html = ensure_html_generator_meta(index_html)
    (work / "index.html").write_text(index_html, encoding="utf-8")

    report(65, "Rendering chapters")
    pages = ir.pages
    for i, page in enumerate(pages):
        prev_p: CompilePage | None = pages[i - 1] if i > 0 else None
        next_p: CompilePage | None = pages[i + 1] if i + 1 < len(pages) else None
        content = rewrite_xrefs(page.body_html, ir, mode="html", settings=settings)
        page_values = {
            **base,
            "content": (
                drop_caps.wrap(content) if page.kind == "chapter" else content
            ),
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
            "nav_prev": _nav_link(
                prev_p.filename if prev_p else None,
                f"← {prev_p.title}" if prev_p else "←",
                rel="prev",
            ),
            "nav_next": _nav_link(
                next_p.filename if next_p else None,
                f"{next_p.title} →" if next_p else "→",
                rel="next",
            ),
        }
        rendered = ensure_html_generator_meta(_apply(page_tpl, page_values))
        (work / page.filename).write_text(rendered, encoding="utf-8")

    report(85, "Writing zip")
    # On-disk name stays job-scoped (safe path). Download name uses the title.
    zip_path = root / "_exports" / job_id / f"{job_id}-html.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(work.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(work).as_posix())

    report(100, "Done")
    # Keep site/ for debugging optional — remove to save space
    shutil.rmtree(work, ignore_errors=True)
    return zip_path


def compile_html_to_zip(
    project_slug: str,
    job_id: str,
    settings: Settings | None = None,
    progress: ProgressCb | None = None,
    include_ids: set[str] | None = None,
    config_override: dict[str, Any] | None = None,
    ir: CompileIR | None = None,
) -> dict[str, Any]:
    from app.fs.backup_restore import download_basename
    from app.fs.project import ProjectService

    zip_path = render_html_book_zip(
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
    artifact_name = f"{download_basename(title, fallback=project_slug)}-html.zip"
    return {
        "artifact_path": str(zip_path),
        "artifact_name": artifact_name,
        "size": zip_path.stat().st_size if zip_path.is_file() else 0,
    }
