"""Resolve chapter, scene, and anchor cross-references at compile time."""

from __future__ import annotations

import html
import re
from typing import Any

from app.compile.ir import CompileIR
from app.config import Settings, get_settings
from app.fs import lineage as lineage_fs

_ANCHOR_RE = re.compile(r'\bdata-rq-anchor="([A-Za-z0-9_-]+)"')
_XREF_RE = re.compile(
    r'<a\b(?P<attrs>[^>]*\bdata-rq-xref="(?P<kind>chapter|scene|anchor)"[^>]*)>'
    r'(?P<inner>.*?)</a>',
    re.I | re.S,
)
_ATTR_RE_TMPL = r'\b{name}="([^"]*)"'


def find_anchor_slugs(html_text: str) -> list[str]:
    return _ANCHOR_RE.findall(html_text or "")


def list_project_anchors(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> list[dict[str, str]]:
    """Named anchors in manuscript and front/back matter scenes."""
    from pathlib import Path

    from app.fs.tree import (
        FolderNode,
        SceneNode,
        load_manuscript_tree,
        load_matter_folder,
    )

    del settings
    found: list[dict[str, str]] = []
    seen: set[str] = set()

    def take(scene: SceneNode) -> None:
        path = Path(scene.path)
        if not path.is_file():
            return
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            return
        for slug in find_anchor_slugs(text):
            if slug in seen:
                continue
            seen.add(slug)
            found.append(
                {
                    "slug": slug,
                    "scene_id": scene.id,
                    "scene_title": scene.title or "Scene",
                }
            )

    tree = load_manuscript_tree(project_slug)
    for section in tree.root.children:
        if not isinstance(section, FolderNode) or section.type != "section":
            continue
        for chapter in section.children:
            if not isinstance(chapter, FolderNode) or chapter.type != "chapter":
                continue
            for child in chapter.children:
                if isinstance(child, SceneNode):
                    take(child)
    for kind in ("front_matter", "back_matter"):
        folder = load_matter_folder(project_slug, kind)  # type: ignore[arg-type]
        for child in folder.children:
            if isinstance(child, SceneNode):
                take(child)
    return found


def _attr(attrs: str, name: str) -> str | None:
    match = re.search(_ATTR_RE_TMPL.format(name=re.escape(name)), attrs)
    return match.group(1) if match else None


def _upsert_attr(attrs: str, name: str, value: str) -> str:
    escaped = html.escape(value, quote=True)
    pattern = re.compile(rf'\b{re.escape(name)}="[^"]*"')
    if pattern.search(attrs):
        return pattern.sub(f'{name}="{escaped}"', attrs, count=1)
    return f'{attrs} {name}="{escaped}"'


def _drop_attr(attrs: str, name: str) -> str:
    return re.sub(rf'\s*\b{re.escape(name)}="[^"]*"', "", attrs)


def _file_href(filename: str, fragment: str, *, mode: str, placement: str) -> str:
    if mode in {"print", "docx"}:
        return f"#{fragment}" if fragment else "#"
    if mode == "html" and placement == "front":
        name = "index.html"
    elif mode == "epub":
        name = filename[:-5] + ".xhtml" if filename.endswith(".html") else filename
    else:
        name = filename
    return f"{name}#{fragment}" if fragment else name


def _chapter_href(info: dict[str, Any], *, mode: str) -> str:
    filename = str(info.get("filename") or "")
    fragment = str(info.get("fragment") or "")
    return _file_href(filename, fragment, mode=mode, placement="chapter")


def _scene_href(info: dict[str, Any], *, mode: str) -> str:
    return _file_href(
        str(info.get("filename") or ""),
        str(info.get("fragment") or ""),
        mode=mode,
        placement=str(info.get("placement") or "chapter"),
    )


def _label_for(kind: str, info: dict[str, Any], fmt: str) -> str:
    if kind == "chapter":
        key = {
            "number": "label_number",
            "title": "label_title",
            "both": "label_both",
        }.get(fmt, "label_both")
        return str(info.get(key) or info.get("label_both") or "Chapter")
    if kind == "anchor":
        return str(info.get("slug") or "anchor")
    return str(info.get("title") or "Scene")


def _lookup(
    ir: CompileIR,
    *,
    kind: str,
    target: str,
    settings: Settings,
) -> tuple[dict[str, Any] | None, str | None]:
    """Return (target info, warning) ."""
    if kind == "chapter":
        info = ir.xref_chapters.get(target)
        if not info:
            return None, f"Missing cross-reference: chapter {target}"
        return info, None
    if kind == "anchor":
        scene_id = ir.xref_anchors.get(target)
        if not scene_id:
            return None, f"Missing cross-reference: anchor {target}"
        scene = ir.xref_scenes.get(scene_id)
        if not scene:
            return None, f"Missing cross-reference: anchor {target}"
        return {**scene, "slug": target, "fragment": f"rq-{target}"}, None
    resolved = lineage_fs.resolved_scene_id(
        ir.meta.project_slug, target, settings=settings
    )
    scene = ir.xref_scenes.get(resolved)
    if not scene:
        return None, f"Missing cross-reference: scene {target}"
    return scene, None


def collect_xref_warnings(
    ir: CompileIR,
    *,
    settings: Settings | None = None,
) -> list[str]:
    settings = settings or get_settings()
    warnings: list[str] = []
    blobs = [ir.front_matter_html, *[page.body_html for page in ir.front_pages], *[page.body_html for page in ir.pages]]
    seen: set[str] = set()
    for blob in blobs:
        for match in _XREF_RE.finditer(blob or ""):
            kind = match.group("kind").lower()
            target = _attr(match.group("attrs"), "data-rq-target") or ""
            key = f"{kind}:{target}"
            if key in seen:
                continue
            seen.add(key)
            _info, warning = _lookup(ir, kind=kind, target=target, settings=settings)
            if warning:
                warnings.append(warning)
    return warnings


def rewrite_xrefs(
    html_text: str,
    ir: CompileIR,
    *,
    mode: str,
    settings: Settings | None = None,
) -> str:
    """Fill href and label on cross-reference anchors. Broken refs keep their text."""
    settings = settings or get_settings()
    if not html_text or "data-rq-xref" not in html_text:
        return html_text

    def _repl(match: re.Match[str]) -> str:
        attrs = match.group("attrs")
        kind = match.group("kind").lower()
        inner = match.group("inner")
        target = _attr(attrs, "data-rq-target") or ""
        fmt = (_attr(attrs, "data-rq-format") or "").lower()
        info, _warning = _lookup(ir, kind=kind, target=target, settings=settings)
        if info is None:
            attrs = _drop_attr(attrs, "href")
            if "rq-xref-broken" not in attrs:
                attrs = _upsert_attr(attrs, "class", _broken_class(attrs))
            label = re.sub(r"<[^>]+>", "", inner).strip() or "missing reference"
            return f"<a{attrs}>{html.escape(label)}</a>"
        if kind == "chapter":
            href = _chapter_href(info, mode=mode)
        else:
            href = _scene_href(info, mode=mode)
        if not fmt:
            fmt = "label" if kind == "anchor" else ("title" if kind == "scene" else "both")
        if mode == "print" and kind != "chapter":
            label = str(
                info.get("section_label")
                or info.get("title")
                or _label_for(kind, info, fmt)
            )
        elif mode == "docx" and kind == "anchor":
            label = str(
                info.get("section_label")
                or info.get("title")
                or _label_for(kind, info, fmt)
            )
        else:
            label = _label_for(kind, info, fmt)
        attrs = _upsert_attr(attrs, "href", href)
        return f"<a{attrs}>{html.escape(label)}</a>"

    return _XREF_RE.sub(_repl, html_text)


def _broken_class(attrs: str) -> str:
    current = _attr(attrs, "class") or ""
    parts = [part for part in current.split() if part]
    if "rq-xref-broken" not in parts:
        parts.append("rq-xref-broken")
    return " ".join(parts)
