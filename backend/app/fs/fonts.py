"""Core font catalog + Google Fonts download into assets/fonts/."""

from __future__ import annotations

import json
import re
from io import BytesIO
from pathlib import Path
from typing import Any
import httpx2

from app.config import Settings, get_settings
from app.fs.assets import fonts_dir
from app.fs.atomic import atomic_write_text
from app.fs.font_licenses import (
    LICENSE_UNKNOWN,
    classify_upload,
    license_from_google_tree,
    normalize_license_id,
)
from app.fs.paths import PROJECT_CONFIG_NAME, resolve_project
from app.uuid7 import uuid7_str

CORE_FONTS: list[dict[str, str]] = [
    {"family": "Source Serif 4", "role": "serif"},
    {"family": "Libre Baskerville", "role": "serif"},
    {"family": "EB Garamond", "role": "serif"},
    {"family": "Crimson Pro", "role": "serif"},
    {"family": "Literata", "role": "serif"},
    {"family": "Source Sans 3", "role": "sans"},
    {"family": "IBM Plex Sans", "role": "sans"},
    {"family": "Open Sans", "role": "sans"},
    {"family": "Atkinson Hyperlegible Next", "role": "sans"},
    {"family": "Source Code Pro", "role": "mono"},
    {"family": "IBM Plex Mono", "role": "mono"},
    {"family": "Courier Prime", "role": "mono"},
    {"family": "Atkinson Hyperlegible Mono", "role": "mono"},
]

EMOJI_FONTS: list[dict[str, str]] = [
    {"family": "Noto Emoji", "role": "emoji_mono"},
    {"family": "Noto Color Emoji", "role": "emoji_color"},
]

DEFAULT_EMOJI_FONT_MONO = "Noto Emoji"
DEFAULT_EMOJI_FONT_COLOR = "Noto Color Emoji"
DEFAULT_EMOJI_EXPORT = "auto"
EMOJI_EXPORT_MODES = frozenset({"auto", "color", "mono"})

SYSTEM_COLOR_EMOJI_FALLBACKS = ("Apple Color Emoji", "Segoe UI Emoji")

_FAMILY_SAFE = re.compile(r"[^A-Za-z0-9._ -]+")
_GOOGLE_FONTS_API = "https://api.github.com/repos/google/fonts/contents"
_GOOGLE_FONTS_LICENSES = ("ofl", "apache", "ufl")
_VARIABLE_TTF_RE = re.compile(r"\[.+\]\.ttf$", re.I)

_fontsource_cache: list[dict[str, Any]] | None = None


def list_core_fonts() -> list[dict[str, str]]:
    return list(CORE_FONTS)


def list_emoji_fonts() -> list[dict[str, str]]:
    return list(EMOJI_FONTS)


def manuscript_font_family_stack(
    primary: str,
    emoji_color: str = DEFAULT_EMOJI_FONT_COLOR,
    emoji_mono: str = DEFAULT_EMOJI_FONT_MONO,
) -> str:
    parts = [
        f'"{primary}"',
        f'"{emoji_color}"',
        *[f'"{name}"' for name in SYSTEM_COLOR_EMOJI_FALLBACKS],
        f'"{emoji_mono}"',
        "monospace" if is_mono_family(primary) else "serif",
    ]
    return ", ".join(parts)


def is_mono_family(family: str) -> bool:
    needle = (family or "").strip().lower()
    return any(
        str(item.get("family") or "").strip().lower() == needle
        and item.get("role") == "mono"
        for item in CORE_FONTS
    )


def _family_dirname(family: str) -> str:
    cleaned = _FAMILY_SAFE.sub("", family).strip().replace(" ", "_")
    return cleaned or "Font"


def _load_project_config(slug: str, settings: Settings | None = None) -> dict[str, Any]:
    root = resolve_project(slug, settings)
    with open(root / PROJECT_CONFIG_NAME, encoding="utf-8") as fh:
        return json.load(fh)


def _save_project_config(
    slug: str, data: dict[str, Any], settings: Settings | None = None
) -> None:
    root = resolve_project(slug, settings)
    path = root / PROJECT_CONFIG_NAME
    atomic_write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def list_project_fonts(
    slug: str, settings: Settings | None = None
) -> list[dict[str, Any]]:
    cfg = _load_project_config(slug, settings)
    fonts = cfg.get("project_fonts") or []
    return fonts if isinstance(fonts, list) else []


def reserved_font_families() -> set[str]:
    """Lowercased core + emoji family names that project fonts may not use."""
    names = {str(e["family"]).strip().lower() for e in CORE_FONTS}
    names.update(str(e["family"]).strip().lower() for e in EMOJI_FONTS)
    return names


def assert_family_not_reserved(family: str) -> None:
    key = family.strip().lower()
    if key in reserved_font_families():
        raise ValueError(
            f"Family '{family.strip()}' is a bundled core or emoji font and "
            "cannot be added as a project font."
        )


async def search_google_fonts(query: str, limit: int = 25) -> list[dict[str, Any]]:
    """Search Fontsource catalog (Google Fonts metadata mirror)."""
    global _fontsource_cache
    q = (query or "").strip().lower()
    if not q:
        return []
    if _fontsource_cache is None:
        async with httpx2.AsyncClient(timeout=30.0) as client:
            res = await client.get("https://api.fontsource.org/v1/fonts")
            res.raise_for_status()
            _fontsource_cache = res.json()
    hits: list[dict[str, Any]] = []
    for item in _fontsource_cache or []:
        family = str(item.get("family") or "")
        if q not in family.lower() and q not in str(item.get("id") or "").lower():
            continue
        hits.append(
            {
                "id": item.get("id"),
                "family": family,
                "category": item.get("category"),
                "variants": item.get("weights") or item.get("variants") or [],
                "subsets": item.get("subsets") or [],
            }
        )
        if len(hits) >= limit:
            break
    return hits


def _google_dir_candidates(family: str, font_id: str | None) -> list[str]:
    names: list[str] = []
    if font_id:
        names.append(font_id.replace("-", "").lower())
        names.append(font_id.lower())
    compact = re.sub(r"[^a-z0-9]+", "", family.lower())
    if compact:
        names.append(compact)
    out: list[str] = []
    for name in names:
        if name and name not in out:
            out.append(name)
    return out


async def _fontsource_id_for_family(family: str) -> str | None:
    global _fontsource_cache
    if _fontsource_cache is None:
        async with httpx2.AsyncClient(timeout=30.0) as client:
            res = await client.get("https://api.fontsource.org/v1/fonts")
            res.raise_for_status()
            _fontsource_cache = res.json()
    want = family.strip().lower()
    for item in _fontsource_cache or []:
        if str(item.get("family") or "").strip().lower() == want:
            ident = str(item.get("id") or "").strip()
            return ident or None
    return None


def _ttf_to_woff2_bytes(ttf_bytes: bytes) -> tuple[bytes, dict[str, Any]]:
    from io import BytesIO

    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont

    font = TTFont(BytesIO(ttf_bytes))
    if "fvar" in font:
        location: dict[str, float] = {}
        for axis in font["fvar"].axes:
            if axis.axisTag == "wdth":
                location["wdth"] = min(
                    max(100.0, float(axis.minValue)), float(axis.maxValue)
                )
        if location:
            font = instantiateVariableFont(font, location, inplace=False)
    meta: dict[str, Any] = {
        "italic": bool(font["OS/2"].fsSelection & 1),
        "weight": int(font["OS/2"].usWeightClass) or 400,
        "variable": "fvar" in font,
        "weight_css": str(int(font["OS/2"].usWeightClass) or 400),
    }
    if "fvar" in font:
        for axis in font["fvar"].axes:
            if axis.axisTag == "wght":
                lo = int(axis.minValue)
                hi = int(axis.maxValue)
                meta["weight_css"] = f"{lo} {hi}" if lo != hi else str(lo)
                meta["weight_min"] = lo
                meta["weight_max"] = hi
    out = BytesIO()
    font.flavor = "woff2"
    font.save(out)
    font.close()
    return out.getvalue(), meta


async def _list_google_fonts_dir(
    client: httpx2.AsyncClient, dirname: str
) -> tuple[str, list[dict[str, Any]]] | None:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "RubyQuill",
    }
    for license_dir in _GOOGLE_FONTS_LICENSES:
        res = await client.get(
            f"{_GOOGLE_FONTS_API}/{license_dir}/{dirname}",
            headers=headers,
        )
        if res.status_code == 404:
            continue
        res.raise_for_status()
        data = res.json()
        if isinstance(data, list) and data:
            return license_dir, data
    return None


async def _resolve_google_listing(
    client: httpx2.AsyncClient, family: str, font_id: str | None
) -> tuple[str, list[dict[str, Any]]]:
    for dirname in _google_dir_candidates(family, font_id):
        found = await _list_google_fonts_dir(client, dirname)
        if found:
            return found
    raise ValueError(
        f"No google/fonts masters found for family '{family}'. "
        "Check the family name."
    )


def _pick_master_ttfs(entries: list[dict[str, Any]]) -> list[dict[str, str]]:
    ttf = [
        item
        for item in entries
        if str(item.get("name") or "").lower().endswith(".ttf")
        and item.get("download_url")
    ]
    variable = [item for item in ttf if _VARIABLE_TTF_RE.search(str(item["name"]))]
    chosen = variable or ttf
    picked: list[dict[str, str]] = []
    for item in chosen:
        name = str(item["name"])
        italic = "italic" in name.lower()
        picked.append(
            {
                "name": name,
                "url": str(item["download_url"]),
                "style": "italic" if italic else "normal",
            }
        )
    picked.sort(key=lambda item: (item["style"] != "normal", item["name"]))
    return picked


def _write_project_font_entry(
    slug: str,
    entry: dict[str, Any],
    settings: Settings | None = None,
) -> dict[str, Any]:
    family = str(entry.get("family") or "").strip()
    cfg = _load_project_config(slug, settings)
    project_fonts = list(cfg.get("project_fonts") or [])
    project_fonts = [
        f
        for f in project_fonts
        if str(f.get("family", "")).lower() != family.lower()
    ]
    project_fonts.append(entry)
    cfg["project_fonts"] = project_fonts
    _save_project_config(slug, cfg, settings)
    return entry


async def download_google_font(
    slug: str,
    family: str,
    weights: list[int] | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Download full google/fonts masters into assets/fonts/ as WOFF2."""
    settings = settings or get_settings()
    family = family.strip()
    assert_family_not_reserved(family)
    font_id = await _fontsource_id_for_family(family)
    headers = {"User-Agent": "RubyQuill"}

    async with httpx2.AsyncClient(timeout=60.0, follow_redirects=True) as client:
        license_dir, listing = await _resolve_google_listing(client, family, font_id)
        masters = _pick_master_ttfs(listing)
        if not masters:
            raise ValueError(f"No TTF masters found for family '{family}'.")

        dir_name = _family_dirname(family)
        target = fonts_dir(slug, settings) / dir_name
        if target.exists():
            for old in target.glob("*"):
                if old.is_file():
                    old.unlink()
        target.mkdir(parents=True, exist_ok=True)

        files: list[str] = []
        faces: list[dict[str, Any]] = []
        weight_values: set[int] = set()
        variable = False
        for item in masters:
            bin_res = await client.get(item["url"], headers=headers)
            bin_res.raise_for_status()
            woff2, meta = _ttf_to_woff2_bytes(bin_res.content)
            style = "italic" if meta["italic"] or item["style"] == "italic" else "normal"
            if meta["variable"]:
                filename = "italic.woff2" if style == "italic" else "roman.woff2"
                variable = True
            else:
                filename = f"{int(meta['weight'])}-{style}.woff2"
                weight_values.add(int(meta["weight"]))
            dest = target / filename
            dest.write_bytes(woff2)
            rel = f"assets/fonts/{dir_name}/{filename}"
            files.append(rel)
            faces.append(
                {
                    "file": rel,
                    "style": style,
                    "weight": meta["weight_css"],
                    "variable": bool(meta["variable"]),
                }
            )

    if weights:
        weight_values.update(int(w) for w in weights if int(w) > 0)
    if not weight_values:
        weight_values.update({400, 700})

    entry = {
        "id": uuid7_str(),
        "family": family,
        "source": "google",
        "license": license_from_google_tree(license_dir),
        "weights": sorted(weight_values),
        "files": files,
        "faces": faces,
        "variable": variable,
    }
    return _write_project_font_entry(slug, entry, settings)


def _list_google_fonts_dir_sync(
    client: httpx2.Client, dirname: str
) -> tuple[str, list[dict[str, Any]]] | None:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "RubyQuill",
    }
    for license_dir in _GOOGLE_FONTS_LICENSES:
        res = client.get(
            f"{_GOOGLE_FONTS_API}/{license_dir}/{dirname}",
            headers=headers,
        )
        if res.status_code == 404:
            continue
        res.raise_for_status()
        data = res.json()
        if isinstance(data, list) and data:
            return license_dir, data
    return None


def ensure_project_font_licenses(
    slug: str, settings: Settings | None = None
) -> list[dict[str, Any]]:
    """Backfill missing ``license`` ids for google-sourced project fonts."""
    settings = settings or get_settings()
    cfg = _load_project_config(slug, settings)
    fonts = list(cfg.get("project_fonts") or [])
    if not isinstance(fonts, list):
        return []
    if not fonts:
        return []
    changed = False
    with httpx2.Client(timeout=60.0, follow_redirects=True) as client:
        for entry in fonts:
            if not isinstance(entry, dict):
                continue
            if str(entry.get("source") or "") != "google":
                continue
            raw = entry.get("license")
            if raw and normalize_license_id(raw) != LICENSE_UNKNOWN:
                continue
            family = str(entry.get("family") or "").strip()
            if not family:
                continue
            try:
                # Best-effort: use compact family name dirs without Fontsource
                found: tuple[str, list[dict[str, Any]]] | None = None
                for dirname in _google_dir_candidates(family, None):
                    found = _list_google_fonts_dir_sync(client, dirname)
                    if found:
                        break
                if found:
                    entry["license"] = license_from_google_tree(found[0])
                else:
                    entry["license"] = LICENSE_UNKNOWN
                changed = True
            except Exception:
                entry["license"] = LICENSE_UNKNOWN
                changed = True
    if changed:
        cfg["project_fonts"] = fonts
        _save_project_config(slug, cfg, settings)
    return fonts


def delete_project_font(
    slug: str, font_id: str, settings: Settings | None = None
) -> bool:
    settings = settings or get_settings()
    cfg = _load_project_config(slug, settings)
    fonts = list(cfg.get("project_fonts") or [])
    match = next((f for f in fonts if f.get("id") == font_id), None)
    if not match:
        return False
    root = resolve_project(slug, settings)
    fonts_root = fonts_dir(slug, settings).resolve()
    for rel in match.get("files") or []:
        path = (root / rel).resolve()
        if str(path).startswith(str(fonts_root)) and path.is_file():
            path.unlink()
    # Remove empty family dir
    for rel in match.get("files") or []:
        parent = (root / rel).parent
        if parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()
    cfg["project_fonts"] = [f for f in fonts if f.get("id") != font_id]
    _save_project_config(slug, cfg, settings)
    return True


_UPLOAD_FONT_EXTS = frozenset({".ttf", ".otf", ".woff", ".woff2"})


def _font_bytes_to_ttfish(raw: bytes, filename: str) -> bytes:
    """Return SFNT bytes suitable for ``_ttf_to_woff2_bytes``."""
    suffix = Path(filename).suffix.lower()
    if suffix in {".ttf", ".otf", ""}:
        return raw
    from fontTools.ttLib import TTFont

    font = TTFont(BytesIO(raw))
    out = BytesIO()
    # Drop webfont flavor so save emits SFNT
    font.flavor = None
    font.save(out)
    font.close()
    return out.getvalue()


def upload_project_font(
    slug: str,
    *,
    family: str,
    font_files: list[tuple[str, bytes]],
    license_ack: bool,
    license_text: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Import uploaded font binaries as WOFF2 project masters."""
    settings = settings or get_settings()
    family = family.strip()
    if not family:
        raise ValueError("Family name is required")
    if not license_ack:
        raise ValueError(
            "You must acknowledge that you have the rights to embed and "
            "distribute this font before uploading."
        )
    assert_family_not_reserved(family)
    if not font_files:
        raise ValueError("At least one font file is required")

    decoded: list[tuple[str, bytes]] = []
    blobs_for_classify: list[bytes] = []
    for name, raw in font_files:
        suffix = Path(name).suffix.lower()
        if suffix not in _UPLOAD_FONT_EXTS:
            raise ValueError(
                f"Unsupported font type '{suffix or name}'. "
                "Use ttf, otf, woff, or woff2."
            )
        if not raw:
            raise ValueError(f"Font file '{name}' is empty")
        sfnt = _font_bytes_to_ttfish(raw, name)
        decoded.append((name, sfnt))
        blobs_for_classify.append(sfnt)

    license_id = classify_upload(
        license_text=license_text, font_blobs=blobs_for_classify
    )

    dir_name = _family_dirname(family)
    target = fonts_dir(slug, settings) / dir_name
    if target.exists():
        for old in target.glob("*"):
            if old.is_file():
                old.unlink()
    target.mkdir(parents=True, exist_ok=True)

    files: list[str] = []
    faces: list[dict[str, Any]] = []
    weight_values: set[int] = set()
    variable = False
    has_upright = False
    for name, sfnt in decoded:
        woff2, meta = _ttf_to_woff2_bytes(sfnt)
        style = "italic" if meta["italic"] else "normal"
        if style == "normal":
            has_upright = True
        if meta["variable"]:
            filename = "italic.woff2" if style == "italic" else "roman.woff2"
            variable = True
        else:
            filename = f"{int(meta['weight'])}-{style}.woff2"
            weight_values.add(int(meta["weight"]))
        dest = target / filename
        # Avoid clobbering when two static faces share weight+style
        if dest.exists():
            stem = dest.stem
            n = 1
            while dest.exists():
                dest = target / f"{stem}_{n}.woff2"
                n += 1
            filename = dest.name
        dest.write_bytes(woff2)
        rel = f"assets/fonts/{dir_name}/{filename}"
        files.append(rel)
        faces.append(
            {
                "file": rel,
                "style": style,
                "weight": meta["weight_css"],
                "variable": bool(meta["variable"]),
            }
        )

    if not has_upright:
        raise ValueError("Upload must include at least one upright (roman) face")

    if not weight_values:
        weight_values.update({400, 700})

    entry = {
        "id": uuid7_str(),
        "family": family,
        "source": "upload",
        "license": license_id,
        "license_ack": True,
        "weights": sorted(weight_values),
        "files": files,
        "faces": faces,
        "variable": variable,
    }
    return _write_project_font_entry(slug, entry, settings)
