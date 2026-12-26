"""Instance master WOFF2 faces into Typst-ready TTF files."""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

from fontTools.merge import Merger
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

from app.compile.css_export import collect_used_font_families
from app.compile.emoji_export import resolve_colrv1_master
from app.compile.font_cache import get_or_build_cached
from app.compile.fonts_export import (
    _family_dir_name,
    resolve_core_fonts_root,
)
from app.compile.print_settings import normalize_print
from app.fs.fonts import DEFAULT_EMOJI_FONT_COLOR, DEFAULT_EMOJI_FONT_MONO

_SLICE_RE = re.compile(r"^\d{3}-(?:normal|italic)-\d+\.woff2$", re.I)
_STATIC_RE = re.compile(r"^(\d{3})-(normal|italic)\.woff2$", re.I)


class PrintFontError(RuntimeError):
    """Raised when a print TTF cannot be built."""


def _safe_family_dir(family: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", family).strip("_") or "Font"


def _axis_location(font: TTFont, weight: int) -> dict[str, float]:
    location: dict[str, float] = {}
    if "fvar" not in font:
        return location
    for axis in font["fvar"].axes:
        tag = axis.axisTag
        if tag == "wght":
            value = float(weight)
            location[tag] = min(max(value, float(axis.minValue)), float(axis.maxValue))
        elif tag == "wdth":
            pinned = 100.0
            location[tag] = min(max(pinned, float(axis.minValue)), float(axis.maxValue))
        else:
            location[tag] = float(axis.defaultValue)
    return location


def _decompress_woff2_to_ttf_uncached(src: Path, dest: Path, *, weight: int = 400) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    font = TTFont(str(src))
    font.flavor = None
    if "fvar" in font:
        location = _axis_location(font, weight)
        if location:
            font = instantiateVariableFont(
                font, location, inplace=False, updateFontNames=True
            )
    _prefer_typographic_family(font)
    font.save(str(dest))
    font.close()
    return dest


def decompress_woff2_to_ttf(
    src: Path, dest: Path, *, weight: int = 400, style: str = "normal"
) -> Path:
    """Decompress / instance a master into ``dest``, reusing the app font cache."""
    return get_or_build_cached(
        kind="instance",
        sources=[src],
        dest=dest,
        suffix="ttf",
        extra={"weight": int(weight), "style": str(style)},
        builder=lambda out: _decompress_woff2_to_ttf_uncached(src, out, weight=weight),
    )


def _name_unicode(font: TTFont, name_id: int) -> str | None:
    name = font["name"]
    preferred: str | None = None
    fallback: str | None = None
    for rec in name.names:
        if rec.nameID != name_id:
            continue
        try:
            value = rec.toUnicode()
        except Exception:
            continue
        if rec.platformID == 3:
            preferred = value
            break
        if fallback is None:
            fallback = value
    return preferred or fallback


def _prefer_typographic_family(font: TTFont) -> None:
    """Keep Typst / smcp lookup on the CSS family, not a named VF instance."""
    family = _name_unicode(font, 16) or _name_unicode(font, 1)
    if not family:
        return
    name = font["name"]
    for rec in list(name.names):
        if rec.nameID == 1:
            name.setName(family, 1, rec.platformID, rec.platEncID, rec.langID)


def _ttf_family_name(path: Path) -> str:
    font = TTFont(str(path))
    try:
        return (
            _name_unicode(font, 16)
            or _name_unicode(font, 1)
            or path.stem
        )
    finally:
        font.close()


def _ttf_is_italic(path: Path) -> bool:
    font = TTFont(str(path))
    try:
        return bool(font["OS/2"].fsSelection & 1)
    finally:
        font.close()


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


def _write_face_uncached(
    slices: list[Path],
    dest: Path,
    work: Path,
    *,
    weight: int = 400,
) -> Path:
    ttf_slices: list[Path] = []
    work.mkdir(parents=True, exist_ok=True)
    for i, src in enumerate(slices):
        ttf = work / f"{dest.stem}-{i}.ttf"
        decompress_woff2_to_ttf(src, ttf, weight=weight)
        ttf_slices.append(ttf)
    try:
        return merge_ttf_files(ttf_slices, dest)
    except Exception:
        best = max(
            ttf_slices,
            key=lambda p: len(TTFont(str(p)).getBestCmap() or {}),
        )
        dest.write_bytes(best.read_bytes())
        return dest


def _write_face(
    slices: list[Path],
    dest: Path,
    work: Path,
    *,
    weight: int = 400,
) -> Path:
    return get_or_build_cached(
        kind="merge",
        sources=slices,
        dest=dest,
        suffix="ttf",
        extra={"weight": int(weight), "style": "normal"},
        builder=lambda out: _write_face_uncached(slices, out, work, weight=weight),
    )


def _subset_colrv1_to_ttf_uncached(
    *,
    master_ttf_or_woff2: Path,
    text: str,
    dest_ttf: Path,
) -> Path:
    from fontTools.subset import Options, Subsetter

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


def subset_colrv1_to_ttf(
    *,
    master_ttf_or_woff2: Path,
    text: str,
    dest_ttf: Path,
) -> Path:
    """Subset a COLRv1 master to ``text`` and write a Typst-ready TTF."""
    if not master_ttf_or_woff2.is_file():
        raise PrintFontError(f"Color emoji master missing: {master_ttf_or_woff2}")
    if not text:
        raise PrintFontError("Color emoji subset text is empty")

    return get_or_build_cached(
        kind="subset",
        sources=[master_ttf_or_woff2],
        dest=dest_ttf,
        suffix="ttf",
        extra={"text": text, "flavor": "ttf"},
        builder=lambda out: _subset_colrv1_to_ttf_uncached(
            master_ttf_or_woff2=master_ttf_or_woff2,
            text=text,
            dest_ttf=out,
        ),
    )


def collect_print_faces(
    custom_styles: dict[str, Any] | None,
) -> dict[str, set[tuple[int, str]]]:
    """Return family -> {(weight, style)} needed for print."""
    faces: dict[str, set[tuple[int, str]]] = defaultdict(set)
    families = collect_used_font_families(custom_styles)
    if not families:
        families.add("Source Serif 4")
    for family in families:
        faces[family].update(
            {
                (400, "normal"),
                (600, "normal"),
                (700, "normal"),
                (400, "italic"),
                (600, "italic"),
                (700, "italic"),
            }
        )
    if not custom_styles:
        return faces
    for bucket in ("paragraph", "character"):
        for style in (custom_styles.get(bucket) or {}).values():
            if not isinstance(style, dict):
                continue
            attrs = style.get("attrs") or {}
            if not isinstance(attrs, dict):
                continue
            family = attrs.get("font_family")
            if not isinstance(family, str) or not family.strip():
                family = "Source Serif 4"
            family = family.strip()
            weight = attrs.get("font_weight")
            italic = attrs.get("italic") is True
            face_style = "italic" if italic else "normal"
            if isinstance(weight, int) and weight > 0:
                faces[family].add((weight, face_style))
            elif italic:
                faces[family].add((400, "italic"))
    return faces


def _core_family_dir(core_root: Path | None, family: str) -> Path | None:
    if core_root is None:
        return None
    path = core_root / _family_dir_name(family)
    return path if path.is_dir() else None


def _project_family_dir(project_root: Path, entry: dict[str, Any]) -> Path | None:
    files = entry.get("files") or []
    for rel in files:
        src = project_root / str(rel)
        if src.is_file():
            return src.parent
    return None


def _classify_woff2(family_dir: Path) -> dict[str, Any]:
    files = sorted(p for p in family_dir.glob("*.woff2") if p.is_file())
    roman = family_dir / "roman.woff2"
    italic = family_dir / "italic.woff2"
    if roman.is_file() or italic.is_file():
        return {
            "kind": "masters",
            "normal": roman if roman.is_file() else None,
            "italic": italic if italic.is_file() else None,
        }
    static: dict[tuple[int, str], Path] = {}
    slices: list[Path] = []
    legacy: list[tuple[int, Path]] = []
    for path in files:
        static_m = _STATIC_RE.match(path.name)
        if static_m:
            static[(int(static_m.group(1)), static_m.group(2).lower())] = path
            continue
        if _SLICE_RE.match(path.name):
            slices.append(path)
            continue
        weight = 400
        m = re.search(r"(\d{3})", path.stem)
        if m:
            weight = int(m.group(1))
        style = "italic" if "italic" in path.name.lower() else "normal"
        if style == "italic":
            static[(weight, "italic")] = path
        else:
            legacy.append((weight, path))
    if static:
        return {"kind": "static", "faces": static}
    if slices:
        return {"kind": "slices", "files": slices}
    if legacy:
        faces = {(weight, "normal"): path for weight, path in legacy}
        return {"kind": "static", "faces": faces}
    return {"kind": "empty"}


def _closest_static(
    faces: dict[tuple[int, str], Path], weight: int, style: str
) -> Path | None:
    same = [(w, path) for (w, st), path in faces.items() if st == style]
    if not same and style == "italic":
        same = [(w, path) for (w, st), path in faces.items() if st == "normal"]
    if not same:
        return None
    same.sort(key=lambda item: (abs(item[0] - weight), item[0]))
    return same[0][1]


def _prepare_family_faces(
    *,
    family: str,
    family_dir: Path,
    needed: set[tuple[int, str]],
    dest_dir: Path,
    work: Path,
) -> list[Path]:
    classified = _classify_woff2(family_dir)
    written: list[Path] = []
    out_dir = dest_dir / _safe_family_dir(family)
    kind = classified.get("kind")
    if kind == "masters":
        for weight, style in sorted(needed):
            src = classified.get(style) or classified.get("normal")
            if src is None:
                continue
            dest = out_dir / f"{weight}-{style}.ttf"
            written.append(
                decompress_woff2_to_ttf(src, dest, weight=weight, style=style)
            )
        return written
    if kind == "static":
        faces: dict[tuple[int, str], Path] = classified["faces"]
        for weight, style in sorted(needed):
            src = faces.get((weight, style)) or _closest_static(faces, weight, style)
            if src is None:
                continue
            dest = out_dir / f"{weight}-{style}.ttf"
            written.append(
                decompress_woff2_to_ttf(src, dest, weight=weight, style=style)
            )
        return written
    if kind == "slices":
        dest = out_dir / "400-normal.ttf"
        written.append(
            _write_face(
                classified["files"],
                dest,
                work / _safe_family_dir(family),
                weight=400,
            )
        )
        return written
    return written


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
    """Write instanced TTF faces for used families into ``dest_dir``.

    Mono interiors keep Noto Emoji only. Color interiors also subset
    Noto Color Emoji to the clusters used in the manuscript.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    work = dest_dir / "_slices"
    work.mkdir(parents=True, exist_ok=True)

    interior = normalize_print({"interior": interior})["interior"]
    faces = collect_print_faces(custom_styles)
    families = set(faces)
    if not families:
        families.add("Source Serif 4")
        faces["Source Serif 4"].update(
            {(400, "normal"), (700, "normal"), (400, "italic"), (700, "italic")}
        )
    mono = (emoji_font_mono or DEFAULT_EMOJI_FONT_MONO).strip() or DEFAULT_EMOJI_FONT_MONO
    families.add(mono)
    faces[mono].add((400, "normal"))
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

    written: list[Path] = []
    for family in sorted(families):
        key = family.lower()
        proj = project_by_family.get(key)
        family_dir = (
            _project_family_dir(project_root, proj)
            if proj
            else _core_family_dir(core_root, family)
        )
        if family_dir is None:
            continue
        written.extend(
            _prepare_family_faces(
                family=family,
                family_dir=family_dir,
                needed=faces.get(family) or {(400, "normal")},
                dest_dir=dest_dir,
                work=work,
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


def faces_with_smcp(font_files: Iterable[Path]) -> set[tuple[str, str]]:
    """(family, style) pairs whose prepared print faces include OpenType small caps."""
    found: set[tuple[str, str]] = set()
    for path in font_files:
        if path.is_file() and font_has_layout_feature(path, "smcp"):
            style = "italic" if _ttf_is_italic(path) else "normal"
            found.add((_ttf_family_name(path), style))
    return found


def families_with_smcp(font_files: Iterable[Path]) -> set[str]:
    """Family names whose prepared print faces include OpenType small caps."""
    return {family for family, _style in faces_with_smcp(font_files)}
