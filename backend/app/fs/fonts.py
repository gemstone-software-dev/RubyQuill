"""Core font catalog + Google Fonts download into assets/fonts/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from app.config import Settings, get_settings
from app.fs.assets import fonts_dir
from app.fs.atomic import atomic_write_text
from app.fs.paths import PROJECT_CONFIG_NAME, resolve_project
from app.uuid7 import uuid7_str

CORE_FONTS: list[dict[str, str]] = [
    {"family": "Source Serif 4", "role": "serif"},
    {"family": "Libre Baskerville", "role": "serif"},
    {"family": "EB Garamond", "role": "serif"},
    {"family": "Crimson Pro", "role": "serif"},
    {"family": "Source Sans 3", "role": "sans"},
    {"family": "IBM Plex Sans", "role": "sans"},
    {"family": "Open Sans", "role": "sans"},
    {"family": "Source Code Pro", "role": "mono"},
    {"family": "IBM Plex Mono", "role": "mono"},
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

_CSS_URL_RE = re.compile(
    r"url\((https://fonts\.gstatic\.com/[^)]+\.woff2)\)", re.I
)
_FAMILY_SAFE = re.compile(r"[^A-Za-z0-9._ -]+")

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
        "serif",
    ]
    return ", ".join(parts)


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


async def search_google_fonts(query: str, limit: int = 25) -> list[dict[str, Any]]:
    """Search Fontsource catalog (Google Fonts metadata mirror)."""
    global _fontsource_cache
    q = (query or "").strip().lower()
    if not q:
        return []
    if _fontsource_cache is None:
        async with httpx.AsyncClient(timeout=30.0) as client:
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


async def download_google_font(
    slug: str,
    family: str,
    weights: list[int] | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Download WOFF2 files via Google Fonts CSS2 API into assets/fonts/."""
    settings = settings or get_settings()
    weights = weights or [400, 700]
    weights = sorted({int(w) for w in weights if int(w) > 0})
    if not weights:
        weights = [400]

    # CSS2 family param: spaces -> +
    family_param = family.strip().replace(" ", "+")
    weight_part = ";".join(str(w) for w in weights)
    css_url = (
        f"https://fonts.googleapis.com/css2?"
        f"family={family_param}:wght@{weight_part}&display=swap"
    )
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    }
    async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
        css_res = await client.get(css_url, headers=headers)
        css_res.raise_for_status()
        css_text = css_res.text
        urls = _CSS_URL_RE.findall(css_text)
        if not urls:
            raise ValueError(
                f"No WOFF2 files found for family '{family}'. "
                "Check the family name and weights."
            )

        dir_name = _family_dirname(family)
        target = fonts_dir(slug, settings) / dir_name
        target.mkdir(parents=True, exist_ok=True)

        files: list[str] = []
        # Pair urls with weights when possible by order in CSS
        for idx, url in enumerate(urls):
            weight = weights[min(idx, len(weights) - 1)]
            filename = f"{weight}.woff2"
            dest = target / filename
            # If multiple faces same weight, disambiguate
            if dest.exists() and idx > 0:
                filename = f"{weight}_{idx}.woff2"
                dest = target / filename
            bin_res = await client.get(url, headers=headers)
            bin_res.raise_for_status()
            dest.write_bytes(bin_res.content)
            files.append(f"assets/fonts/{dir_name}/{filename}")

    entry = {
        "id": uuid7_str(),
        "family": family.strip(),
        "source": "google",
        "weights": weights,
        "files": files,
    }

    cfg = _load_project_config(slug, settings)
    project_fonts = list(cfg.get("project_fonts") or [])
    # Replace existing same family
    project_fonts = [
        f for f in project_fonts if str(f.get("family", "")).lower() != family.strip().lower()
    ]
    project_fonts.append(entry)
    cfg["project_fonts"] = project_fonts
    _save_project_config(slug, cfg, settings)
    return entry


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
    for rel in match.get("files") or []:
        path = (root / rel).resolve()
        fonts_root = fonts_dir(slug, settings).resolve()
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
