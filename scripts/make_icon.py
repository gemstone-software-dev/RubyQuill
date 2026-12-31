#!/usr/bin/env python3
"""Rasterize the RubyQuill logo SVG into a multi-size Windows .ico."""

from __future__ import annotations

import argparse
import io
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[1]
DEFAULT_SVG = REPO / "frontend" / "public" / "logo" / "RubyQuill_logo.svg"
DEFAULT_ICO = REPO / "build" / "RubyQuill.ico"
SIZES = (16, 24, 32, 48, 64, 128, 256)


def _png_for_size(svg: Path, size: int) -> Image.Image:
    import resvg_py

    try:
        png = resvg_py.svg_to_bytes(
            svg_path=str(svg), width=size, height=size
        )
    except TypeError:
        png = resvg_py.svg_to_bytes(svg_path=str(svg), width=size)
    image = Image.open(io.BytesIO(png))
    image.load()
    if image.size != (size, size):
        image = image.resize((size, size), Image.Resampling.LANCZOS)
    return image.convert("RGBA")


def write_icon(svg: Path, dest: Path) -> Path:
    if not svg.is_file():
        raise FileNotFoundError(f"Logo SVG not found: {svg}")
    frames = [_png_for_size(svg, size) for size in SIZES]
    dest.parent.mkdir(parents=True, exist_ok=True)
    frames[-1].save(
        dest,
        format="ICO",
        sizes=[(size, size) for size in SIZES],
        append_images=frames[:-1],
    )
    return dest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--svg", type=Path, default=DEFAULT_SVG)
    parser.add_argument("--out", type=Path, default=DEFAULT_ICO)
    args = parser.parse_args(argv)
    path = write_icon(args.svg, args.out)
    print(f"Wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
