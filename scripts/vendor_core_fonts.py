#!/usr/bin/env python3
"""Download full OFL core font masters and emit WOFF2 + fonts.css faces.

Usage (from repo root, with fonttools installed):

  python scripts/vendor_core_fonts.py

Raw TTF downloads are cached under frontend/.cache/core-fonts/ (gitignored).
The WOFF2 masters are committed for the editor, HTML/EPUB, and print compile.
Noto Emoji / Noto Color Emoji blocks in fonts.css are left unchanged.
"""

from __future__ import annotations

import re
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CORE_ROOT = REPO / "frontend" / "public" / "fonts" / "core"
SRC_ROOT = REPO / "frontend" / ".cache" / "core-fonts"
FONTS_CSS = CORE_ROOT / "fonts.css"
GOOGLE_FONTS = "https://github.com/google/fonts/raw/main/ofl"

# Variable families: one roman + one italic master. Pin wdth when present.
VARIABLE_FAMILIES: list[dict[str, str]] = [
    {
        "family": "Source Serif 4",
        "dir": "SourceSerif4",
        "roman": f"{GOOGLE_FONTS}/sourceserif4/SourceSerif4%5Bopsz%2Cwght%5D.ttf",
        "italic": f"{GOOGLE_FONTS}/sourceserif4/SourceSerif4-Italic%5Bopsz%2Cwght%5D.ttf",
    },
    {
        "family": "Libre Baskerville",
        "dir": "LibreBaskerville",
        "roman": f"{GOOGLE_FONTS}/librebaskerville/LibreBaskerville%5Bwght%5D.ttf",
        "italic": f"{GOOGLE_FONTS}/librebaskerville/LibreBaskerville-Italic%5Bwght%5D.ttf",
    },
    {
        "family": "EB Garamond",
        "dir": "EBGaramond",
        "roman": f"{GOOGLE_FONTS}/ebgaramond/EBGaramond%5Bwght%5D.ttf",
        "italic": f"{GOOGLE_FONTS}/ebgaramond/EBGaramond-Italic%5Bwght%5D.ttf",
    },
    {
        "family": "Crimson Pro",
        "dir": "CrimsonPro",
        "roman": f"{GOOGLE_FONTS}/crimsonpro/CrimsonPro%5Bwght%5D.ttf",
        "italic": f"{GOOGLE_FONTS}/crimsonpro/CrimsonPro-Italic%5Bwght%5D.ttf",
    },
    {
        "family": "Literata",
        "dir": "Literata",
        "roman": f"{GOOGLE_FONTS}/literata/Literata%5Bopsz%2Cwght%5D.ttf",
        "italic": f"{GOOGLE_FONTS}/literata/Literata-Italic%5Bopsz%2Cwght%5D.ttf",
    },
    {
        "family": "Source Sans 3",
        "dir": "SourceSans3",
        "roman": f"{GOOGLE_FONTS}/sourcesans3/SourceSans3%5Bwght%5D.ttf",
        "italic": f"{GOOGLE_FONTS}/sourcesans3/SourceSans3-Italic%5Bwght%5D.ttf",
    },
    {
        "family": "IBM Plex Sans",
        "dir": "IBMPlexSans",
        "roman": f"{GOOGLE_FONTS}/ibmplexsans/IBMPlexSans%5Bwdth%2Cwght%5D.ttf",
        "italic": f"{GOOGLE_FONTS}/ibmplexsans/IBMPlexSans-Italic%5Bwdth%2Cwght%5D.ttf",
        "pin_wdth": "100",
    },
    {
        "family": "Open Sans",
        "dir": "OpenSans",
        "roman": f"{GOOGLE_FONTS}/opensans/OpenSans%5Bwdth%2Cwght%5D.ttf",
        "italic": f"{GOOGLE_FONTS}/opensans/OpenSans-Italic%5Bwdth%2Cwght%5D.ttf",
        "pin_wdth": "100",
    },
    {
        "family": "Atkinson Hyperlegible Next",
        "dir": "AtkinsonHyperlegibleNext",
        "roman": f"{GOOGLE_FONTS}/atkinsonhyperlegiblenext/AtkinsonHyperlegibleNext%5Bwght%5D.ttf",
        "italic": f"{GOOGLE_FONTS}/atkinsonhyperlegiblenext/AtkinsonHyperlegibleNext-Italic%5Bwght%5D.ttf",
    },
    {
        "family": "Source Code Pro",
        "dir": "SourceCodePro",
        "roman": f"{GOOGLE_FONTS}/sourcecodepro/SourceCodePro%5Bwght%5D.ttf",
        "italic": f"{GOOGLE_FONTS}/sourcecodepro/SourceCodePro-Italic%5Bwght%5D.ttf",
    },
    {
        "family": "Atkinson Hyperlegible Mono",
        "dir": "AtkinsonHyperlegibleMono",
        "roman": f"{GOOGLE_FONTS}/atkinsonhyperlegiblemono/AtkinsonHyperlegibleMono%5Bwght%5D.ttf",
        "italic": f"{GOOGLE_FONTS}/atkinsonhyperlegiblemono/AtkinsonHyperlegibleMono-Italic%5Bwght%5D.ttf",
    },
]

STATIC_FAMILIES: list[dict[str, object]] = [
    {
        "family": "IBM Plex Mono",
        "dir": "IBMPlexMono",
        "faces": [
            ("400-normal.woff2", f"{GOOGLE_FONTS}/ibmplexmono/IBMPlexMono-Regular.ttf", "normal", 400),
            ("400-italic.woff2", f"{GOOGLE_FONTS}/ibmplexmono/IBMPlexMono-Italic.ttf", "italic", 400),
            ("500-normal.woff2", f"{GOOGLE_FONTS}/ibmplexmono/IBMPlexMono-Medium.ttf", "normal", 500),
            ("500-italic.woff2", f"{GOOGLE_FONTS}/ibmplexmono/IBMPlexMono-MediumItalic.ttf", "italic", 500),
        ],
    },
    {
        "family": "Courier Prime",
        "dir": "CourierPrime",
        "faces": [
            ("400-normal.woff2", f"{GOOGLE_FONTS}/courierprime/CourierPrime-Regular.ttf", "normal", 400),
            ("400-italic.woff2", f"{GOOGLE_FONTS}/courierprime/CourierPrime-Italic.ttf", "italic", 400),
            ("700-normal.woff2", f"{GOOGLE_FONTS}/courierprime/CourierPrime-Bold.ttf", "normal", 700),
            ("700-italic.woff2", f"{GOOGLE_FONTS}/courierprime/CourierPrime-BoldItalic.ttf", "italic", 700),
        ],
    },
]

CORE_DIRS = [str(item["dir"]) for item in VARIABLE_FAMILIES] + [
    str(item["dir"]) for item in STATIC_FAMILIES
]


def _ensure_fonttools() -> None:
    try:
        from fontTools.ttLib import TTFont  # noqa: F401
        from fontTools.ttLib.woff2 import compress  # noqa: F401
        from fontTools.varLib.instancer import instantiateVariableFont  # noqa: F401
    except ImportError as exc:
        raise SystemExit(
            "fonttools[woff] is required. "
            "pip install 'fonttools[woff]' in the backend venv."
        ) from exc


def download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 10_000:
        print(f"Using cached {dest.name}")
        return dest
    print(f"Downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "RubyQuill-font-vendor"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
    if len(data) < 10_000:
        raise SystemExit(f"Download too small ({len(data)} bytes): {url}")
    dest.write_bytes(data)
    print(f"Wrote {dest} ({len(data)} bytes)")
    return dest


def _pin_unused_axes(font, pin_wdth: float | None):
    from fontTools.varLib.instancer import instantiateVariableFont

    if "fvar" not in font:
        return font
    location: dict[str, float] = {}
    for axis in font["fvar"].axes:
        if axis.axisTag == "wdth" and pin_wdth is not None:
            location["wdth"] = float(pin_wdth)
    if not location:
        return font
    return instantiateVariableFont(font, location, inplace=False)


def ttf_to_woff2(ttf: Path, woff2: Path, *, pin_wdth: float | None = None) -> None:
    from fontTools.ttLib import TTFont

    print(f"Compressing {ttf.name} → {woff2.name}")
    font = TTFont(str(ttf))
    font = _pin_unused_axes(font, pin_wdth)
    font.flavor = "woff2"
    woff2.parent.mkdir(parents=True, exist_ok=True)
    font.save(str(woff2))
    font.close()
    print(f"Wrote {woff2} ({woff2.stat().st_size} bytes)")


def _weight_css(woff2: Path, fallback: str) -> str:
    from fontTools.ttLib import TTFont

    font = TTFont(str(woff2))
    try:
        if "fvar" in font:
            for axis in font["fvar"].axes:
                if axis.axisTag == "wght":
                    lo = int(axis.minValue)
                    hi = int(axis.maxValue)
                    return f"{lo} {hi}" if lo != hi else str(lo)
        os2 = font["OS/2"]
        return str(int(os2.usWeightClass) or 400)
    finally:
        font.close()
    return fallback


def _face_block(
    *,
    family: str,
    style: str,
    weight: str,
    url: str,
) -> str:
    return (
        "@font-face {\n"
        f"  font-family: '{family}';\n"
        f"  font-style: {style};\n"
        f"  font-weight: {weight};\n"
        "  font-display: swap;\n"
        f"  src: url('{url}') format('woff2');\n"
        "}"
    )


def _emoji_css(existing: str) -> str:
    blocks = re.findall(r"@font-face\s*\{.*?\}", existing, flags=re.S)
    keep = [
        block
        for block in blocks
        if "font-family: 'Noto Emoji'" in block
        or "font-family: 'Noto Color Emoji'" in block
    ]
    return "\n\n".join(keep)


def _clear_old_slices(family_dir: Path) -> None:
    if not family_dir.is_dir():
        return
    for path in family_dir.glob("*.woff2"):
        path.unlink()


def vendor() -> None:
    manuscript_blocks: list[str] = []

    for item in VARIABLE_FAMILIES:
        family = item["family"]
        dir_name = item["dir"]
        pin = float(item["pin_wdth"]) if item.get("pin_wdth") else None
        family_dir = CORE_ROOT / dir_name
        _clear_old_slices(family_dir)
        for style, key, filename in (
            ("normal", "roman", "roman.woff2"),
            ("italic", "italic", "italic.woff2"),
        ):
            ttf = download(item[key], SRC_ROOT / dir_name / Path(item[key]).name)
            woff2 = family_dir / filename
            ttf_to_woff2(ttf, woff2, pin_wdth=pin)
            manuscript_blocks.append(
                _face_block(
                    family=family,
                    style=style,
                    weight=_weight_css(woff2, "400"),
                    url=f"/fonts/core/{dir_name}/{filename}",
                )
            )

    for item in STATIC_FAMILIES:
        family = str(item["family"])
        dir_name = str(item["dir"])
        family_dir = CORE_ROOT / dir_name
        _clear_old_slices(family_dir)
        for filename, url, style, weight in item["faces"]:  # type: ignore[misc]
            ttf = download(str(url), SRC_ROOT / dir_name / Path(str(url)).name)
            woff2 = family_dir / str(filename)
            ttf_to_woff2(ttf, woff2)
            manuscript_blocks.append(
                _face_block(
                    family=family,
                    style=str(style),
                    weight=str(weight),
                    url=f"/fonts/core/{dir_name}/{filename}",
                )
            )

    existing = FONTS_CSS.read_text(encoding="utf-8") if FONTS_CSS.is_file() else ""
    emoji = _emoji_css(existing)
    css = (
        "/* RubyQuill core fonts — OFL, full masters from google/fonts */\n\n"
        + "\n\n".join(manuscript_blocks)
        + ("\n\n" + emoji if emoji else "")
        + "\n"
    )
    FONTS_CSS.write_text(css, encoding="utf-8")
    print(f"Updated {FONTS_CSS}")


def main() -> int:
    _ensure_fonttools()
    vendor()
    return 0


if __name__ == "__main__":
    sys.exit(main())
