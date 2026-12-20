"""Prepare print-path rasters: flatten alpha, grey PNG or CRPC1 CMYK JPEG."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageCms, features

from app.compile.print_settings import normalize_print

ICC_DIR = Path(__file__).resolve().parent / "icc"
CRPC1_ICC_PATH = ICC_DIR / "CGATS21_CRPC1.icc"
STOCK_ORNAMENT_PATH = (
    Path(__file__).resolve().parent / "ornaments" / "major_scene_break.svg"
)

JPEG_QUALITY = 90
SVG_PRINT_WIDTH_PX = 1200


class PrintImageError(RuntimeError):
    """Raised when a print raster cannot be prepared."""


def crpc1_profile_path() -> Path:
    if not CRPC1_ICC_PATH.is_file():
        raise PrintImageError(f"Print ICC profile missing: {CRPC1_ICC_PATH}")
    return CRPC1_ICC_PATH


def open_crpc1_profile() -> ImageCms.ImageCmsProfile:
    if not features.check("littlecms2"):
        raise PrintImageError(
            "Pillow was built without LittleCMS2; cannot convert print images"
        )
    try:
        return ImageCms.getOpenProfile(str(crpc1_profile_path()))
    except Exception as exc:  # ImageCms.PyCMSError or OSError
        raise PrintImageError(
            f"Cannot open print ICC profile {CRPC1_ICC_PATH.name}: {exc}"
        ) from exc


def _srgb_profile() -> ImageCms.ImageCmsProfile:
    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))


def _rasterize_svg(path: Path) -> Image.Image:
    try:
        import resvg_py
    except ImportError as exc:
        raise PrintImageError(
            "SVG print conversion requires resvg_py"
        ) from exc
    try:
        png = resvg_py.svg_to_bytes(
            svg_path=str(path),
            width=SVG_PRINT_WIDTH_PX,
            background="#ffffff",
        )
    except TypeError:
        png = resvg_py.svg_to_bytes(svg_path=str(path), width=SVG_PRINT_WIDTH_PX)
    except Exception as exc:
        raise PrintImageError(f"Cannot rasterize SVG {path.name}: {exc}") from exc
    image = Image.open(io.BytesIO(png))
    image.load()
    return image


def open_print_source(path: Path) -> Image.Image:
    suffix = path.suffix.lower()
    if suffix == ".svg":
        return _rasterize_svg(path)
    try:
        image = Image.open(path)
        image.load()
    except Exception as exc:
        raise PrintImageError(f"Cannot decode image {path.name}: {exc}") from exc
    if suffix == ".gif":
        image.seek(0)
        image = image.convert("RGBA")
    return image


def flatten_alpha_on_white(image: Image.Image) -> Image.Image:
    if image.mode in ("RGBA", "LA") or (
        image.mode == "P" and "transparency" in image.info
    ):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.split()[-1])
        return background
    if image.mode == "P":
        return image.convert("RGB")
    return image


def _input_rgb_profile(image: Image.Image) -> ImageCms.ImageCmsProfile:
    raw = image.info.get("icc_profile")
    if raw:
        try:
            return ImageCms.ImageCmsProfile(io.BytesIO(raw))
        except Exception:
            pass
    return _srgb_profile()


def to_mono_png(image: Image.Image) -> Image.Image:
    flat = flatten_alpha_on_white(image)
    if flat.mode == "L":
        return flat
    if flat.mode == "CMYK":
        return flat.convert("L")
    return flat.convert("RGB").convert("L")


def to_cmyk_jpeg_image(image: Image.Image) -> Image.Image:
    flat = flatten_alpha_on_white(image)
    dest = open_crpc1_profile()
    src_profile = _input_rgb_profile(flat)
    if flat.mode == "CMYK":
        # Bring existing CMYK through RGB so the CRPC1 separator owns TAC.
        flat = flat.convert("RGB")
        src_profile = _srgb_profile()
    rgb = flat.convert("RGB")
    converted = ImageCms.profileToProfile(
        rgb,
        src_profile,
        dest,
        renderingIntent=ImageCms.Intent.PERCEPTUAL,
        outputMode="CMYK",
    )
    if converted is None:
        raise PrintImageError("CMYK conversion returned no image")
    return converted


def prepare_print_image(
    src: Path,
    dest_dir: Path,
    *,
    interior: str = "mono",
    stem: str | None = None,
) -> Path:
    """Write a print raster into ``dest_dir``. Does not modify ``src``."""
    interior = normalize_print({"interior": interior})["interior"]
    dest_dir.mkdir(parents=True, exist_ok=True)
    image = open_print_source(src)
    name = stem or src.stem
    if interior == "mono":
        out = dest_dir / f"{name}.png"
        to_mono_png(image).save(out, format="PNG")
        return out
    out = dest_dir / f"{name}.jpg"
    to_cmyk_jpeg_image(image).save(
        out, format="JPEG", quality=JPEG_QUALITY, optimize=True
    )
    return out


def prepare_print_images(
    sources: Iterable[Path],
    dest_dir: Path,
    *,
    interior: str = "mono",
) -> dict[str, str]:
    """Convert each source path; return ``{src_name: dest_filename}``."""
    mapping: dict[str, str] = {}
    used: set[str] = set()
    for src in sources:
        stem = src.stem
        n = 2
        candidate = stem
        while candidate in used:
            candidate = f"{stem}-{n}"
            n += 1
        used.add(candidate)
        dest = prepare_print_image(
            src, dest_dir, interior=interior, stem=candidate
        )
        mapping[src.name] = dest.name
    return mapping


def prepare_stock_ornament(dest_dir: Path, *, interior: str = "mono") -> Path:
    return prepare_print_image(
        STOCK_ORNAMENT_PATH,
        dest_dir,
        interior=interior,
        stem="rq-major-break",
    )


def max_cmyk_tac_percent(image: Image.Image) -> float:
    """Return the maximum C+M+Y+K ink total as a percentage (0–400)."""
    if image.mode != "CMYK":
        raise PrintImageError("TAC check requires a CMYK image")
    pixels = image.getdata()
    peak = 0
    for c, m, y, k in pixels:
        peak = max(peak, c + m + y + k)
        if peak >= 255 * 4:
            break
    return peak / 255.0 * 100.0
