"""Copy used WOFF2 faces into the HTML export zip and emit @font-face CSS."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Any

from app.compile.css_export import collect_used_font_families
from app.compile.emoji_export import (
    resolve_colrv1_master,
    resolve_emoji_export_mode,
    resolve_emoji_fonts,
    subset_colrv1_to_woff2,
)
from app.fs.font_licenses import (
    KNOWN_LICENSES,
    LICENSE_OFL,
    canonical_license_path,
    normalize_license_id,
)
from app.fs.fonts import CORE_FONTS

# Directory names under frontend/public/fonts/core
_CORE_DIR_BY_FAMILY: dict[str, str] = {
    "Source Serif 4": "SourceSerif4",
    "Libre Baskerville": "LibreBaskerville",
    "EB Garamond": "EBGaramond",
    "Crimson Pro": "CrimsonPro",
    "Literata": "Literata",
    "Source Sans 3": "SourceSans3",
    "IBM Plex Sans": "IBMPlexSans",
    "Open Sans": "OpenSans",
    "Atkinson Hyperlegible Next": "AtkinsonHyperlegibleNext",
    "Source Code Pro": "SourceCodePro",
    "IBM Plex Mono": "IBMPlexMono",
    "Courier Prime": "CourierPrime",
    "Atkinson Hyperlegible Mono": "AtkinsonHyperlegibleMono",
    "Noto Emoji": "NotoEmoji",
    "Noto Color Emoji": "NotoColorEmoji",
}


def resolve_core_fonts_root() -> Path | None:
    env = os.environ.get("RUBYQUILL_CORE_FONTS_DIR")
    if env:
        path = Path(env).expanduser()
        if path.is_dir():
            return path
    from app.bundle import frozen_static_dir

    here = Path(__file__).resolve()
    candidates: list[Path] = []
    frozen_static = frozen_static_dir()
    if frozen_static is not None:
        candidates.append(frozen_static / "fonts" / "core")
    if len(here.parents) > 3:
        candidates.append(
            here.parents[3] / "frontend" / "public" / "fonts" / "core"
        )  # repo
    if len(here.parents) > 1:
        candidates.append(here.parents[1] / "static" / "fonts" / "core")  # app/static
    if len(here.parents) > 2:
        candidates.append(here.parents[2] / "static" / "fonts" / "core")  # backend/static
    for c in candidates:
        if c.is_dir():
            return c
    return None


def _family_dir_name(family: str) -> str:
    return _CORE_DIR_BY_FAMILY.get(family) or re.sub(r"[^A-Za-z0-9]+", "", family)


def _woff2_weight_css(path: Path) -> str:
    try:
        from fontTools.ttLib import TTFont

        font = TTFont(str(path))
        try:
            if "fvar" in font:
                for axis in font["fvar"].axes:
                    if axis.axisTag == "wght":
                        lo = int(axis.minValue)
                        hi = int(axis.maxValue)
                        return f"{lo} {hi}" if lo != hi else str(lo)
            return str(int(font["OS/2"].usWeightClass) or 400)
        finally:
            font.close()
    except Exception:
        m = re.match(r"^(\d{3})", path.name)
        return m.group(1) if m else "400"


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
    skip_emoji_fonts: bool = False,
) -> str:
    """Copy used fonts into dest_fonts_dir; return @font-face CSS with relative urls."""
    families = collect_used_font_families(custom_styles)
    # Always include default Normal face if none set
    if not families:
        families.add("Source Serif 4")

    dest_fonts_dir.mkdir(parents=True, exist_ok=True)
    css_chunks: list[str] = []
    core_root = resolve_core_fonts_root()
    project_font_by_family = {
        str(f.get("family") or "").strip().lower(): f
        for f in (project_fonts or [])
        if isinstance(f, dict)
    }
    needed_licenses: set[str] = set()
    used_core = False

    for family in sorted(families):
        key = family.lower()
        proj = project_font_by_family.get(key)
        if proj:
            lic = normalize_license_id(proj.get("license"))
            if lic in KNOWN_LICENSES:
                needed_licenses.add(lic)
            css_chunks.append(
                _copy_project_font(project_root, proj, dest_fonts_dir, family)
            )
            continue
        if core_root is not None:
            used_core = True
            needed_licenses.add(LICENSE_OFL)
            css_chunks.append(_copy_core_font(core_root, family, dest_fonts_dir))

    clusters = emoji_clusters or set()
    # EPUB embeds color SVGs instead. Skip the face only when every cluster
    # rendered; a partial failure still ships the mono WOFF2 for leftover text.
    if clusters and not skip_emoji_fonts:
        mono_family, color_family, export_mode = resolve_emoji_fonts(project_config)
        mode = resolve_emoji_export_mode(export_mode, target=compile_target)
        if core_root is not None:
            used_core = True
            needed_licenses.add(LICENSE_OFL)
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
        if compile_target != "epub" and mode == "color":
            if core_root is not None:
                used_core = True
                needed_licenses.add(LICENSE_OFL)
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

    if core_root is not None:
        _copy_license_package(
            core_root=core_root,
            dest_fonts_dir=dest_fonts_dir,
            license_ids=needed_licenses,
            include_core_notice=used_core,
        )

    return "\n".join(c for c in css_chunks if c)


def _copy_license_package(
    *,
    core_root: Path,
    dest_fonts_dir: Path,
    license_ids: set[str],
    include_core_notice: bool,
) -> None:
    """Copy each needed canonical license once into the export fonts root."""
    for lic in sorted(license_ids):
        src = canonical_license_path(lic, core_root)
        if src is None:
            continue
        dest = dest_fonts_dir / src.name
        if not dest.exists():
            shutil.copy2(src, dest)
    if include_core_notice:
        notice = core_root / "NOTICE"
        if notice.is_file():
            dest = dest_fonts_dir / "NOTICE"
            if not dest.exists():
                shutil.copy2(notice, dest)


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


def _safe_project_font_path(project_root: Path, rel: str) -> Path | None:
    """Resolve a project font path under assets/fonts/; reject traversal."""
    text = str(rel or "").replace("\\", "/")
    if not text or ".." in text.split("/"):
        return None
    if not text.startswith("assets/fonts/"):
        return None
    fonts_root = (project_root / "assets" / "fonts").resolve()
    src = (project_root / text).resolve()
    try:
        src.relative_to(fonts_root)
    except ValueError:
        return None
    return src if src.is_file() else None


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
    faces = entry.get("faces") if isinstance(entry.get("faces"), list) else None
    for i, rel in enumerate(files):
        src = _safe_project_font_path(project_root, str(rel))
        if src is None:
            continue
        face = faces[i] if faces and i < len(faces) and isinstance(faces[i], dict) else {}
        style = str(face.get("style") or ("italic" if "italic" in src.name.lower() else "normal"))
        weight_css = face.get("weight")
        if weight_css is None:
            if src.name in {"roman.woff2", "italic.woff2"}:
                weight_css = _woff2_weight_css(src)
            elif i < len(weights) and isinstance(weights[i], int):
                weight_css = str(weights[i])
            else:
                m = re.search(r"(\d{3})", src.stem)
                weight_css = m.group(1) if m else _woff2_weight_css(src)
        dest_name = src.name
        dest = family_dest / dest_name
        n = 1
        while dest.exists() and dest.read_bytes() != src.read_bytes():
            dest_name = f"{src.stem}_{n}{src.suffix}"
            dest = family_dest / dest_name
            n += 1
        if not dest.exists():
            shutil.copy2(src, dest)
        url = f"../fonts/{safe}/{dest_name}"
        rules.append(
            "@font-face {\n"
            f"  font-family: '{family}';\n"
            f"  font-style: {style};\n"
            f"  font-weight: {weight_css};\n"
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
        style = "italic" if "italic" in woff.name.lower() else "normal"
        weight = _woff2_weight_css(woff)
        url = f"../fonts/{dir_name}/{woff.name}"
        rules.append(
            "@font-face {\n"
            f"  font-family: '{family}';\n"
            f"  font-style: {style};\n"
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
        # rel like SourceSerif4/roman.woff2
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
