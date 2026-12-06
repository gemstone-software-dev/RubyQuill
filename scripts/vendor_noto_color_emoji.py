#!/usr/bin/env python3
"""Download OFL Noto-COLRv1.ttf and emit editor WOFF2 + fonts.css @font-face.

Usage (from repo root, with fonttools installed):

  python scripts/vendor_noto_color_emoji.py

Raw TTF is cached under frontend/public/fonts/core/NotoColorEmoji/ (gitignored).
The WOFF2 is committed for the editor / HTML subset master.
"""

from __future__ import annotations

import re
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT_DIR = REPO / "frontend" / "public" / "fonts" / "core" / "NotoColorEmoji"
FONTS_CSS = REPO / "frontend" / "public" / "fonts" / "core" / "fonts.css"
TTF_NAME = "Noto-COLRv1.ttf"
WOFF2_NAME = "NotoColorEmoji.woff2"
FAMILY = "Noto Color Emoji"

# Upstream moved COLRv1 builds under 2D/fonts/
DOWNLOAD_URL = (
    "https://raw.githubusercontent.com/googlefonts/noto-emoji/"
    f"main/2D/fonts/{TTF_NAME}"
)

FACE_BLOCK = f"""
@font-face {{
  font-family: '{FAMILY}';
  font-style: normal;
  font-weight: 400;
  font-display: swap;
  src: url('/fonts/core/NotoColorEmoji/{WOFF2_NAME}') format('woff2');
}}
""".strip()


def _ensure_fonttools() -> None:
    try:
        from fontTools.ttLib import TTFont  # noqa: F401
        from fontTools.ttLib.woff2 import compress  # noqa: F401
    except ImportError as exc:
        raise SystemExit(
            "fonttools[woff] is required. "
            "pip install 'fonttools[woff]' in the backend venv."
        ) from exc


def download_ttf(dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 1_000_000:
        print(f"Using cached {dest}")
        return dest
    print(f"Downloading {DOWNLOAD_URL}")
    with urllib.request.urlopen(DOWNLOAD_URL, timeout=120) as resp:
        data = resp.read()
    if len(data) < 1_000_000:
        raise SystemExit(f"Download too small ({len(data)} bytes); aborting.")
    dest.write_bytes(data)
    print(f"Wrote {dest} ({len(data)} bytes)")
    return dest


def compress_woff2(ttf: Path, woff2: Path) -> None:
    from fontTools.ttLib import TTFont

    print(f"Compressing {ttf.name} → {woff2.name}")
    font = TTFont(ttf)
    # Confirm COLRv1 before shipping
    if "COLR" not in font:
        raise SystemExit(f"{ttf} has no COLR table")
    if font["COLR"].version != 1:
        raise SystemExit(f"{ttf} COLR version is {font['COLR'].version}, want 1")
    font.flavor = "woff2"
    woff2.parent.mkdir(parents=True, exist_ok=True)
    font.save(woff2)
    print(f"Wrote {woff2} ({woff2.stat().st_size} bytes)")


def patch_fonts_css() -> None:
    text = FONTS_CSS.read_text(encoding="utf-8")
    marker = f"font-family: '{FAMILY}'"
    if marker in text:
        # Replace existing Noto Color Emoji face blocks with the single master
        pattern = re.compile(
            r"@font-face\s*\{[^{}]*?font-family:\s*'"
            + re.escape(FAMILY)
            + r"'[^{}]*?\}",
            re.S,
        )
        text = pattern.sub("", text).rstrip() + "\n\n" + FACE_BLOCK + "\n"
    else:
        text = text.rstrip() + "\n\n" + FACE_BLOCK + "\n"
    FONTS_CSS.write_text(text, encoding="utf-8")
    print(f"Updated {FONTS_CSS}")


def main() -> int:
    _ensure_fonttools()
    ttf = download_ttf(OUT_DIR / TTF_NAME)
    compress_woff2(ttf, OUT_DIR / WOFF2_NAME)
    patch_fonts_css()
    return 0


if __name__ == "__main__":
    sys.exit(main())
