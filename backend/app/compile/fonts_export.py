"""Copy used WOFF2 faces into the HTML export zip and emit @font-face CSS."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Any

from app.compile.css_export import collect_used_font_families
from app.compile.emoji_export import (
    build_emoji_outline_ttf,
    resolve_colrv1_master,
    resolve_emoji_export_mode,
    resolve_emoji_fonts,
    subset_colrv1_to_woff2,
)
from app.fs.fonts import CORE_FONTS

# Directory names under frontend/public/fonts/core
_CORE_DIR_BY_FAMILY: dict[str, str] = {
    "Source Serif 4": "SourceSerif4",
    "Libre Baskerville": "LibreBaskerville",
    "EB Garamond": "EBGaramond",
    "Crimson Pro": "CrimsonPro",
    "Source Sans 3": "SourceSans3",
    "IBM Plex Sans": "IBMPlexSans",
    "Open Sans": "OpenSans",
    "Source Code Pro": "SourceCodePro",
    "IBM Plex Mono": "IBMPlexMono",
    "Noto Emoji": "NotoEmoji",
    "Noto Color Emoji": "NotoColorEmoji",
}


def resolve_core_fonts_root() -> Path | None:
    env = os.environ.get("RUBYQUILL_CORE_FONTS_DIR")
    if env:
        path = Path(env).expanduser()
        if path.is_dir():
            return path
    here = Path(__file__).resolve()
    candidates = [
        here.parents[3] / "frontend" / "public" / "fonts" / "core",  # repo
        here.parents[1] / "static" / "fonts" / "core",  # app/static
        here.parents[2] / "static" / "fonts" / "core",  # backend/static
    ]
    for c in candidates:
        if c.is_dir():
            return c
    return None


def _family_dir_name(family: str) -> str:
    return _CORE_DIR_BY_FAMILY.get(family) or re.sub(r"[^A-Za-z0-9]+", "", family)


def _emoji_face_css(family: str, dir_name: str, file_name: str) -> str:
    url = f"../fonts/{dir_name}/{file_name}"
    return (
        "@font-face {\n"
        f"  font-family: '{family}';\n"
        "  font-style: normal;\n"
        "  font-weight: 400;\n"
        "  font-display: swap;\n"
        f"  src: url('{url}') format('woff2');\n"
        "}"
    )


def copy_fonts_for_export(
    *,
    project_root: Path,
    custom_styles: dict[str, Any] | None,
    project_fonts: list[dict[str, Any]] | None,
    dest_fonts_dir: Path,
    project_config: dict[str, Any] | None = None,
    emoji_clusters: set[str] | None = None,
    compile_target: str = "html",
) -> str:
    """Copy used fonts into dest_fonts_dir; return @font-face CSS with relative urls."""
    families = collect_used_font_families(custom_styles)
    # Always include default Normal face if none set
    if not families:
        families.add("Source Serif 4")
    # Manuscript styles should not list emoji as primary; strip if present
    for entry in CORE_FONTS:
        if entry["family"] in families:
            pass

    dest_fonts_dir.mkdir(parents=True, exist_ok=True)
    css_chunks: list[str] = []
    core_root = resolve_core_fonts_root()
    project_font_by_family = {
        str(f.get("family") or "").strip().lower(): f
        for f in (project_fonts or [])
        if isinstance(f, dict)
    }

    for family in sorted(families):
        key = family.lower()
        proj = project_font_by_family.get(key)
        if proj:
            css_chunks.append(
                _copy_project_font(project_root, proj, dest_fonts_dir, family)
            )
            continue
        if core_root is not None:
            css_chunks.append(_copy_core_font(core_root, family, dest_fonts_dir))

    clusters = emoji_clusters or set()
    if clusters:
        mono_family, color_family, export_mode = resolve_emoji_fonts(project_config)
        mode = resolve_emoji_export_mode(export_mode, target=compile_target)
        if compile_target == "epub":
            # Kindle Previewer does not use WOFF2 for emoji. Embed one TrueType
            # face and let the XHTML wrap clusters in a span that names it.
            outline_css = _embed_epub_emoji_outline(
                core_root=core_root,
                dest_fonts_dir=dest_fonts_dir,
                family=mono_family,
                clusters=clusters,
            )
            if outline_css:
                css_chunks.append(outline_css)
            else:
                css_chunks.append(
                    _embed_mono_emoji_woff2(
                        core_root=core_root,
                        project_root=project_root,
                        project_font_by_family=project_font_by_family,
                        dest_fonts_dir=dest_fonts_dir,
                        mono_family=mono_family,
                        families=families,
                    )
                )
        else:
            css_chunks.append(
                _embed_mono_emoji_woff2(
                    core_root=core_root,
                    project_root=project_root,
                    project_font_by_family=project_font_by_family,
                    dest_fonts_dir=dest_fonts_dir,
                    mono_family=mono_family,
                    families=families,
                )
            )
            if mode == "color":
                css_chunks.append(
                    _embed_color_emoji_subset(
                        core_root=core_root,
                        project_root=project_root,
                        project_font_by_family=project_font_by_family,
                        dest_fonts_dir=dest_fonts_dir,
                        color_family=color_family,
                        clusters=clusters,
                    )
                )

    return "\n".join(c for c in css_chunks if c)


def _css_family(family: str) -> str:
    escaped = family.replace("\\", "\\\\").replace("'", "\\'")
    return f"'{escaped}'"


def _embed_mono_emoji_woff2(
    *,
    core_root: Path | None,
    project_root: Path,
    project_font_by_family: dict[str, dict[str, Any]],
    dest_fonts_dir: Path,
    mono_family: str,
    families: set[str],
) -> str:
    if mono_family.lower() in {f.lower() for f in families}:
        return ""
    if core_root is not None:
        return _copy_core_font(core_root, mono_family, dest_fonts_dir)
    proj = project_font_by_family.get(mono_family.lower())
    if proj:
        return _copy_project_font(project_root, proj, dest_fonts_dir, mono_family)
    return ""


def _embed_epub_emoji_outline(
    *,
    core_root: Path | None,
    dest_fonts_dir: Path,
    family: str,
    clusters: set[str],
) -> str:
    """Subset bundled outline WOFF2s to one TrueType file for the EPUB span."""
    if core_root is None:
        return ""
    src_dir = core_root / "NotoEmoji"
    if not src_dir.is_dir():
        alt = core_root / _family_dir_name(family)
        src_dir = alt if alt.is_dir() else src_dir
    paths = sorted(src_dir.glob("*.woff2"))
    if not paths:
        return ""
    dir_name = _family_dir_name(family)
    dest_dir = dest_fonts_dir / dir_name
    dest_file = dest_dir / "outline.ttf"
    try:
        build_emoji_outline_ttf(
            woff2_paths=paths,
            text="".join(sorted(clusters)),
            dest_ttf=dest_file,
            family=family,
        )
    except Exception:
        return ""
    quoted = _css_family(family)
    url = f"../fonts/{dir_name}/outline.ttf"
    return (
        "@font-face {\n"
        f"  font-family: {quoted};\n"
        "  font-style: normal;\n"
        "  font-weight: 400;\n"
        f"  src: url('{url}') format('truetype');\n"
        "}\n"
        ".rq-emoji {\n"
        f"  font-family: {quoted};\n"
        "  font-style: normal;\n"
        "  font-weight: normal;\n"
        "}"
    )


def _embed_color_emoji_subset(
    *,
    core_root: Path | None,
    project_root: Path,
    project_font_by_family: dict[str, dict[str, Any]],
    dest_fonts_dir: Path,
    color_family: str,
    clusters: set[str],
) -> str:
    dir_name = _family_dir_name(color_family)
    dest_dir = dest_fonts_dir / dir_name
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_file = dest_dir / "subset.woff2"
    text = "".join(sorted(clusters))

    master = resolve_colrv1_master(core_root)
    if master is None:
        # Project-downloaded color face: copy first file as-is (no subset)
        proj = project_font_by_family.get(color_family.lower())
        if proj:
            return _copy_project_font(
                project_root, proj, dest_fonts_dir, color_family
            )
        return ""

    try:
        subset_colrv1_to_woff2(
            master_ttf_or_woff2=master,
            text=text,
            dest_woff2=dest_file,
        )
    except Exception:
        # Fall back to full committed WOFF2 if subset fails
        full = (core_root / "NotoColorEmoji" / "NotoColorEmoji.woff2") if core_root else None
        if full and full.is_file():
            shutil.copy2(full, dest_file)
        else:
            return ""
    return _emoji_face_css(color_family, dir_name, "subset.woff2")


def _copy_project_font(
    project_root: Path,
    entry: dict[str, Any],
    dest_fonts_dir: Path,
    family: str,
) -> str:
    rules: list[str] = []
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", family).strip("_") or "Font"
    family_dest = dest_fonts_dir / safe
    family_dest.mkdir(parents=True, exist_ok=True)
    files = entry.get("files") or []
    weights = entry.get("weights") or []
    for i, rel in enumerate(files):
        src = project_root / str(rel)
        if not src.is_file():
            continue
        weight = 400
        if i < len(weights) and isinstance(weights[i], int):
            weight = weights[i]
        else:
            # Try parse from filename like 400.woff2
            m = re.search(r"(\d{3})", src.stem)
            if m:
                weight = int(m.group(1))
        dest_name = f"{weight}.woff2"
        dest = family_dest / dest_name
        # Avoid collisions
        n = 1
        while dest.exists() and dest.read_bytes() != src.read_bytes():
            dest_name = f"{weight}_{n}.woff2"
            dest = family_dest / dest_name
            n += 1
        if not dest.exists():
            shutil.copy2(src, dest)
        # Paths are relative to css/book.css
        url = f"../fonts/{safe}/{dest_name}"
        rules.append(
            "@font-face {\n"
            f"  font-family: '{family}';\n"
            "  font-style: normal;\n"
            f"  font-weight: {weight};\n"
            "  font-display: swap;\n"
            f"  src: url('{url}') format('woff2');\n"
            "}"
        )
    return "\n".join(rules)


def _copy_core_font(core_root: Path, family: str, dest_fonts_dir: Path) -> str:
    dir_name = _family_dir_name(family)
    src_dir = core_root / dir_name
    if not src_dir.is_dir():
        return ""
    dest_dir = dest_fonts_dir / dir_name
    dest_dir.mkdir(parents=True, exist_ok=True)

    # Prefer rewriting stock fonts.css blocks for this family when present
    fonts_css = core_root / "fonts.css"
    if fonts_css.is_file():
        return _extract_and_rewrite_core_css(
            fonts_css.read_text(encoding="utf-8"),
            family=family,
            dir_name=dir_name,
            src_dir=src_dir,
            dest_dir=dest_dir,
        )

    rules: list[str] = []
    for woff in sorted(src_dir.glob("*.woff2")):
        shutil.copy2(woff, dest_dir / woff.name)
        weight = 400
        m = re.match(r"^(\d{3})", woff.name)
        if m:
            weight = int(m.group(1))
        url = f"../fonts/{dir_name}/{woff.name}"
        rules.append(
            "@font-face {\n"
            f"  font-family: '{family}';\n"
            "  font-style: normal;\n"
            f"  font-weight: {weight};\n"
            "  font-display: swap;\n"
            f"  src: url('{url}') format('woff2');\n"
            "}"
        )
    return "\n".join(rules)


_FACE_RE = re.compile(r"@font-face\s*\{.*?\}", re.S)


def _extract_and_rewrite_core_css(
    css_text: str,
    *,
    family: str,
    dir_name: str,
    src_dir: Path,
    dest_dir: Path,
) -> str:
    copied: set[str] = set()
    out: list[str] = []
    for block in _FACE_RE.findall(css_text):
        if f"font-family: '{family}'" not in block and f'font-family: "{family}"' not in block:
            # also allow without quotes mismatch
            if f"font-family: '{family}'" not in block.replace('"', "'"):
                if family not in block:
                    continue
        # Find url path
        url_m = re.search(
            r"url\(['\"]?(?:/fonts/core/)?([^'\")]+)['\"]?\)",
            block,
        )
        if not url_m:
            continue
        rel = url_m.group(1)
        # rel like SourceSerif4/400-normal-0.woff2
        file_name = Path(rel).name
        src = src_dir / file_name
        if not src.is_file():
            # try full rel under core
            alt = src_dir.parent / rel
            if alt.is_file():
                src = alt
                file_name = alt.name
            else:
                continue
        if file_name not in copied:
            shutil.copy2(src, dest_dir / file_name)
            copied.add(file_name)
        new_url = f"../fonts/{dir_name}/{file_name}"
        new_block = re.sub(
            r"url\(['\"]?[^'\")]+['\"]?\)",
            f"url('{new_url}')",
            block,
            count=1,
        )
        out.append(new_block)
    return "\n\n".join(out)
