"""Decompress and merge WOFF2 slices into Typst-ready TTF faces."""

from __future__ import annotations

import re
import shutil
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

from fontTools.merge import Merger
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

from app.compile.css_export import collect_used_font_families
from app.compile.emoji_export import resolve_colrv1_master
from app.compile.fonts_export import (
    _family_dir_name,
    resolve_core_fonts_root,
)
from app.compile.print_settings import normalize_print
from app.fs.fonts import DEFAULT_EMOJI_FONT_COLOR, DEFAULT_EMOJI_FONT_MONO

_FACE_RE = re.compile(
    r"@font-face\s*\{(?P<body>.*?)\}",
    re.I | re.S,
)
_FAMILY_RE = re.compile(r"font-family:\s*'([^']+)'", re.I)
_STYLE_RE = re.compile(r"font-style:\s*([a-z]+)", re.I)
_WEIGHT_RE = re.compile(r"font-weight:\s*(\d+)", re.I)
_SRC_RE = re.compile(r"url\('/fonts/core/([^']+)'\)", re.I)
_PRINT_TTF_ROOT = Path(__file__).resolve().parent / "print_ttf"


class PrintFontError(RuntimeError):
    """Raised when a print TTF cannot be built."""


def _safe_family_dir(family: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", family).strip("_") or "Font"


def decompress_woff2_to_ttf(src: Path, dest: Path, *, weight: int = 400) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    font = TTFont(str(src))
    font.flavor = None
    if "fvar" in font:
        axes = {axis.axisTag for axis in font["fvar"].axes}
        location: dict[str, float] = {}
        if "wght" in axes:
            location["wght"] = float(weight)
        if location:
            font = instantiateVariableFont(font, location, inplace=False)
    font.save(str(dest))
    font.close()
    return dest


def _ttf_family_name(path: Path) -> str:
    font = TTFont(str(path))
    try:
        name = font["name"]
        for rec in name.names:
            if rec.nameID == 1:
                try:
                    return rec.toUnicode()
                except Exception:
                    continue
    finally:
        font.close()
    return path.stem


def merge_ttf_files(sources: list[Path], dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not sources:
        raise PrintFontError("No TTF slices to merge")
    if len(sources) == 1:
        dest.write_bytes(sources[0].read_bytes())
        return dest
    merger = Merger()
    merged = merger.merge([str(p) for p in sources])
    merged.save(str(dest))
    merged.close()
    return dest


def _core_face_groups(core_root: Path) -> dict[tuple[str, int, str], list[Path]]:
    css_path = core_root / "fonts.css"
    groups: dict[tuple[str, int, str], list[Path]] = defaultdict(list)
    if css_path.is_file():
        css = css_path.read_text(encoding="utf-8")
        for match in _FACE_RE.finditer(css):
            body = match.group("body")
            fam_m = _FAMILY_RE.search(body)
            src_m = _SRC_RE.search(body)
            if not fam_m or not src_m:
                continue
            family = fam_m.group(1).strip()
            weight_m = _WEIGHT_RE.search(body)
            style_m = _STYLE_RE.search(body)
            weight = int(weight_m.group(1)) if weight_m else 400
            style = (style_m.group(1) if style_m else "normal").lower()
            rel = src_m.group(1)
            path = core_root / rel
            if path.is_file():
                groups[(family, weight, style)].append(path)
        if groups:
            return groups
    for family_dir in sorted(p for p in core_root.iterdir() if p.is_dir()):
        for woff in sorted(family_dir.glob("*.woff2")):
            weight = 400
            m = re.match(r"^(\d{3})", woff.name)
            if m:
                weight = int(m.group(1))
            style = "italic" if "italic" in woff.name.lower() else "normal"
            groups[(family_dir.name, weight, style)].append(woff)
    return groups


def _project_face_groups(
    project_root: Path, entry: dict[str, Any]
) -> dict[tuple[str, int, str], list[Path]]:
    family = str(entry.get("family") or "").strip()
    groups: dict[tuple[str, int, str], list[Path]] = defaultdict(list)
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
            m = re.search(r"(\d{3})", src.stem)
            if m:
                weight = int(m.group(1))
        groups[(family, weight, "normal")].append(src)
    return groups


def font_has_layout_feature(path: Path, tag: str) -> bool:
    font = TTFont(str(path))
    try:
        table = font["GSUB"].table if "GSUB" in font else None
        features = table.FeatureList if table is not None else None
        if features is None:
            return False
        return any(record.FeatureTag == tag for record in features.FeatureRecord)
    finally:
        font.close()


def _print_master(family: str, weight: int, style: str) -> Path | None:
    """Full static face when the unicode-range WOFF2 slices dropped layout features."""
    family_dir = _PRINT_TTF_ROOT / _family_dir_name(family)
    if not family_dir.is_dir():
        return None
    want_italic = style == "italic"
    for path in sorted(family_dir.glob("*.ttf")):
        font = TTFont(str(path))
        try:
            os2 = font["OS/2"]
            italic = bool(os2.fsSelection & 1)
            if italic == want_italic and int(os2.usWeightClass) == int(weight):
                return path
        finally:
            font.close()
    return None


def _write_face(
    slices: list[Path],
    dest: Path,
    work: Path,
    *,
    weight: int = 400,
) -> Path:
    ttf_slices: list[Path] = []
    for i, src in enumerate(slices):
        ttf = work / f"{dest.stem}-{i}.ttf"
        decompress_woff2_to_ttf(src, ttf, weight=weight)
        ttf_slices.append(ttf)
    try:
        return merge_ttf_files(ttf_slices, dest)
    except Exception:
        # Keep the slice with the largest cmap if a merge fails.
        best = max(
            ttf_slices,
            key=lambda p: len(TTFont(str(p)).getBestCmap() or {}),
        )
        dest.write_bytes(best.read_bytes())
        return dest


def subset_colrv1_to_ttf(
    *,
    master_ttf_or_woff2: Path,
    text: str,
    dest_ttf: Path,
) -> Path:
    """Subset a COLRv1 master to ``text`` and write a Typst-ready TTF."""
    from fontTools.subset import Options, Subsetter

    if not master_ttf_or_woff2.is_file():
        raise PrintFontError(f"Color emoji master missing: {master_ttf_or_woff2}")
    if not text:
        raise PrintFontError("Color emoji subset text is empty")

    options = Options()
    options.layout_features = ["*"]
    options.glyph_names = True
    options.notdef_outline = True
    options.retain_gids = False
    options.ignore_missing_glyphs = True
    options.ignore_missing_unicodes = True

    font = TTFont(str(master_ttf_or_woff2))
    subsetter = Subsetter(options=options)
    subsetter.populate(text=text)
    subsetter.subset(font)
    dest_ttf.parent.mkdir(parents=True, exist_ok=True)
    font.flavor = None
    font.save(str(dest_ttf))
    font.close()
    return dest_ttf


def prepare_print_fonts(
    *,
    project_root: Path,
    dest_dir: Path,
    custom_styles: dict[str, Any] | None,
    project_fonts: list[dict[str, Any]] | None = None,
    emoji_font_mono: str | None = None,
    emoji_font_color: str | None = None,
    interior: str = "mono",
    emoji_clusters: set[str] | None = None,
) -> list[Path]:
    """Write merged TTF faces for used families into ``dest_dir``.

    Mono interiors keep Noto Emoji only. Color interiors also subset
    Noto Color Emoji to the clusters used in the manuscript.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    work = dest_dir / "_slices"
    work.mkdir(parents=True, exist_ok=True)

    interior = normalize_print({"interior": interior})["interior"]
    families = collect_used_font_families(custom_styles)
    if not families:
        families.add("Source Serif 4")
    mono = (emoji_font_mono or DEFAULT_EMOJI_FONT_MONO).strip() or DEFAULT_EMOJI_FONT_MONO
    families.add(mono)
    color_family = (
        emoji_font_color or DEFAULT_EMOJI_FONT_COLOR
    ).strip() or DEFAULT_EMOJI_FONT_COLOR
    families.discard(color_family)
    families.discard("Noto Color Emoji")

    project_by_family = {
        str(f.get("family") or "").strip().lower(): f
        for f in (project_fonts or [])
        if isinstance(f, dict)
    }
    core_root = resolve_core_fonts_root()
    core_groups = _core_face_groups(core_root) if core_root is not None else {}

    written: list[Path] = []
    for family in sorted(families):
        key = family.lower()
        proj = project_by_family.get(key)
        if proj:
            groups = _project_face_groups(project_root, proj)
        else:
            groups = {
                face: paths
                for face, paths in core_groups.items()
                if face[0].lower() == key
            }
            if not groups and core_root is not None:
                dir_name = _family_dir_name(family)
                src_dir = core_root / dir_name
                if src_dir.is_dir():
                    groups = defaultdict(list)
                    for woff in sorted(src_dir.glob("*.woff2")):
                        weight = 400
                        m = re.match(r"^(\d{3})", woff.name)
                        if m:
                            weight = int(m.group(1))
                        style = "italic" if "italic" in woff.name.lower() else "normal"
                        groups[(family, weight, style)].append(woff)
        family_dir = dest_dir / _safe_family_dir(family)
        for (_face_family, weight, style), slices in sorted(groups.items()):
            if not slices:
                continue
            dest = family_dir / f"{weight}-{style}.ttf"
            master = _print_master(family, weight, style)
            if master is not None:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(master, dest)
                written.append(dest)
                continue
            written.append(
                _write_face(
                    slices,
                    dest,
                    work / _safe_family_dir(family),
                    weight=weight,
                )
            )

    clusters = {c for c in (emoji_clusters or set()) if c}
    if interior == "color" and clusters:
        master = resolve_colrv1_master(core_root)
        if master is None:
            raise PrintFontError("Noto Color Emoji master is missing")
        dest = dest_dir / _safe_family_dir(color_family) / "subset.ttf"
        written.append(
            subset_colrv1_to_ttf(
                master_ttf_or_woff2=master,
                text="".join(sorted(clusters)),
                dest_ttf=dest,
            )
        )
    return written


def prepared_font_families(font_files: Iterable[Path]) -> set[str]:
    return {_ttf_family_name(path) for path in font_files if path.is_file()}


def families_with_smcp(font_files: Iterable[Path]) -> set[str]:
    """Family names whose prepared print faces include OpenType small caps."""
    found: set[str] = set()
    for path in font_files:
        if path.is_file() and font_has_layout_feature(path, "smcp"):
            found.add(_ttf_family_name(path))
    return found
