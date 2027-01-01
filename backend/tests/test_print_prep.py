"""Print settings, ICC conversion, and Typst font prep."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient
from fontTools.ttLib import TTFont
from PIL import Image

from app.compile.fonts_export import copy_fonts_for_export, resolve_core_fonts_root
from app.compile.print_fonts import (
    faces_with_smcp,
    font_has_layout_feature,
    prepare_print_fonts,
    prepared_font_families,
)
from app.compile.typst_html import apply_text_style
from app.compile.print_images import (
    flatten_alpha_on_white,
    max_cmyk_tac_percent,
    open_crpc1_profile,
    prepare_print_image,
    prepare_stock_ornament,
)
from app.compile.config_override import apply_config_override
from app.compile.print_settings import (
    apply_large_print_styles,
    default_print,
    large_print_trim_note,
    nearest_trim_id_for_width,
    normalize_print,
    page_geometry,
    resolve_toc_tracking,
    print_type_metrics,
    print_type_scale,
    scale_print_styles,
    trim_size_inches,
    upgrade_trim_for_large_print,
)
from app.fs.styles import default_custom_styles
from app.config import Settings
from app.fs.project import ProjectService
from app.main import app


def _patch_settings(settings: Settings, monkeypatch) -> None:
    def _get() -> Settings:
        return settings

    for mod_name in list(sys.modules):
        if not mod_name.startswith("app."):
            continue
        mod = sys.modules.get(mod_name)
        if mod is not None and hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", _get)
    monkeypatch.setattr("app.config.get_settings", _get)


def test_crpc1_profile_opens() -> None:
    profile = open_crpc1_profile()
    assert profile is not None


def test_print_settings_round_trip(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    created = client.post("/api/projects", json={"title": "Print Novel"})
    assert created.status_code == 200
    project = created.json()["project"]
    assert project["print"] == default_print()
    assert trim_size_inches(project["print"]) == (6.0, 9.0)

    slug = project["slug"]
    patched = client.patch(
        f"/api/projects/{slug}/config",
        json={
            "print": {
                "trim_id": "custom",
                "custom_width": 148,
                "custom_height": 210,
                "custom_unit": "mm",
                "bleed": True,
                "interior": "color",
            }
        },
    )
    assert patched.status_code == 200
    saved = patched.json()["project"]["print"]
    assert saved["trim_id"] == "custom"
    assert saved["custom_unit"] == "mm"
    assert saved["bleed"] is True
    assert saved["interior"] == "color"
    width, height = trim_size_inches(saved)
    assert abs(width - 148 / 25.4) < 0.001
    assert abs(height - 210 / 25.4) < 0.001

    bad = client.patch(
        f"/api/projects/{slug}/config",
        json={
            "print": {
                "trim_id": "custom",
                "custom_width": 1,
                "custom_height": 1,
                "custom_unit": "in",
            }
        },
    )
    assert bad.status_code == 400


def test_print_layout_defaults_and_normalize() -> None:
    defaults = default_print()
    assert defaults["front_matter_folios"] == "none"
    assert defaults["folio_placement"] == "bottom-center"
    assert defaults["running_headers"] is True
    assert defaults["chapter_recto"] is True
    assert defaults["even_page_count"] is True
    assert defaults["scale_type_for_trim"] is True
    assert defaults["url_mode"] == "notes"
    assert defaults["url_marker_style"] == "alpha"
    assert defaults["url_placement"] == "end-of-chapter"
    assert defaults["url_qr"] is False
    assert defaults["toc_tracking"] == "auto"

    filled = normalize_print({"trim_id": "trade"})
    assert filled["front_matter_folios"] == "none"
    assert filled["running_headers"] is True
    assert filled["scale_type_for_trim"] is True
    assert filled["url_mode"] == "notes"
    assert filled["url_marker_style"] == "alpha"
    assert filled["url_placement"] == "end-of-chapter"
    assert filled["url_qr"] is False
    assert filled["toc_tracking"] == "auto"
    assert resolve_toc_tracking({"interior": "mono"}) == "leaders"
    assert resolve_toc_tracking({"interior": "color"}) == "bands"
    assert resolve_toc_tracking({"interior": "color", "toc_tracking": "leaders"}) == "leaders"
    assert resolve_toc_tracking({"toc_tracking": "none"}) == "none"

    bottom_outer = normalize_print({"folio_placement": "bottom-outer"}, strict=True)
    assert bottom_outer["folio_placement"] == "bottom-outer"

    roman = normalize_print(
        {
            "front_matter_folios": "roman",
            "folio_placement": "upper-outer",
            "running_headers": False,
            "chapter_recto": False,
            "even_page_count": False,
            "scale_type_for_trim": False,
        },
        strict=True,
    )
    assert roman["front_matter_folios"] == "roman"
    assert roman["folio_placement"] == "upper-outer"
    assert roman["running_headers"] is False
    assert roman["chapter_recto"] is False
    assert roman["even_page_count"] is False
    assert roman["scale_type_for_trim"] is False

    try:
        normalize_print({"scale_type_for_trim": "yes"}, strict=True)
        raise AssertionError("expected ValueError")
    except ValueError as exc:
        assert "scale_type_for_trim" in str(exc)

    try:
        normalize_print({"front_matter_folios": "arabic"}, strict=True)
        raise AssertionError("expected ValueError")
    except ValueError as exc:
        assert "front_matter_folios" in str(exc)

    try:
        normalize_print({"folio_placement": "top-center"}, strict=True)
        raise AssertionError("expected ValueError")
    except ValueError as exc:
        assert "folio_placement" in str(exc)

    try:
        normalize_print({"url_mode": "footnote"}, strict=True)
        raise AssertionError("expected ValueError")
    except ValueError as exc:
        assert "url_mode" in str(exc)

    on = normalize_print({"url_qr": True}, strict=True)
    assert on["url_qr"] is True

    try:
        normalize_print({"url_qr": "yes"}, strict=True)
        raise AssertionError("expected ValueError")
    except ValueError as exc:
        assert "url_qr" in str(exc)

    leaders = normalize_print({"toc_tracking": "leaders"}, strict=True)
    assert leaders["toc_tracking"] == "leaders"

    try:
        normalize_print({"toc_tracking": "dots"}, strict=True)
        raise AssertionError("expected ValueError")
    except ValueError as exc:
        assert "toc_tracking" in str(exc)


def test_print_layout_override_does_not_mutate_project(
    settings: Settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    created = client.post("/api/projects", json={"title": "Layout Novel"})
    slug = created.json()["project"]["slug"]
    svc = ProjectService(settings)
    before = dict(svc.get(slug))
    merged = apply_config_override(
        dict(before),
        {
            "isbn": "978-0-306-40615-7",
            "edition": "First edition",
            "printer_line": "Printed in the United States of America",
            "print": {
                "front_matter_folios": "roman",
                "folio_placement": "upper-outer",
                "running_headers": False,
                "scale_type_for_trim": False,
            },
        },
    )
    assert merged["isbn"] == "978-0-306-40615-7"
    assert merged["isbns"] == [
        {"description": "", "isbn": "978-0-306-40615-7"}
    ]
    assert merged["print"]["front_matter_folios"] == "roman"
    assert merged["print"]["folio_placement"] == "upper-outer"
    assert merged["print"]["running_headers"] is False
    assert merged["print"]["scale_type_for_trim"] is False
    assert merged["print"]["trim_id"] == before["print"]["trim_id"]
    after = svc.get(slug)
    assert after.get("isbn") in ("", None)
    assert after.get("isbns") in ([], None)

    multi = apply_config_override(
        dict(before),
        {
            "isbns": [
                {"description": "Paperback", "isbn": "978-0-306-40615-7"},
                {"description": "Hardcover", "isbn": "978-0-14-044913-6"},
            ]
        },
    )
    assert multi["isbn"] == "978-0-306-40615-7"
    assert multi["isbns"][1]["description"] == "Hardcover"
    after_multi = svc.get(slug)
    assert after_multi.get("isbn") in ("", None)
    assert after["print"]["front_matter_folios"] == "none"
    assert after["print"]["folio_placement"] == "bottom-center"
    assert after["print"]["running_headers"] is True
    assert after["print"]["scale_type_for_trim"] is True


def test_print_type_scale_table_and_custom_width() -> None:
    trade = print_type_scale({"trim_id": "trade"})
    assert trade["enabled"] is True
    assert trade["factor"] == 0.90
    assert trade["line_height"] == 1.40

    pocket = print_type_scale({"trim_id": "pocket"})
    assert pocket["factor"] == 0.80
    assert pocket["line_height"] == 1.30

    custom = print_type_scale(
        {
            "trim_id": "custom",
            "custom_width": 4.3,
            "custom_height": 7.0,
            "custom_unit": "in",
        }
    )
    assert custom["trim_id"] == "pocket"
    assert nearest_trim_id_for_width(5.8) == "a5"

    off = print_type_scale({"scale_type_for_trim": False, "trim_id": "pocket"})
    assert off["enabled"] is False
    assert off["factor"] == 1.0


def test_scale_print_styles_does_not_mutate_source() -> None:
    styles = {
        "paragraph": {
            "normal": {"attrs": {"font_size_pt": 12, "line_height": 1.75}},
            "heading_1": {"attrs": {"font_size_pt": 22, "line_height": 1.3}},
        },
        "character": {},
    }
    scaled = scale_print_styles(styles, {"trim_id": "trade"})
    assert scaled is not styles
    assert scaled["paragraph"]["normal"]["attrs"]["font_size_pt"] == 10.8
    assert scaled["paragraph"]["normal"]["attrs"]["line_height"] == 1.40
    assert scaled["paragraph"]["heading_1"]["attrs"]["font_size_pt"] == 19.8
    assert scaled["paragraph"]["heading_1"]["attrs"]["line_height"] == 1.3
    assert styles["paragraph"]["normal"]["attrs"]["font_size_pt"] == 12
    assert styles["paragraph"]["normal"]["attrs"]["line_height"] == 1.75

    custom = scale_print_styles(
        {"paragraph": {"normal": {"attrs": {"font_size_pt": 10.5, "line_height": 1.75}}}},
        {"trim_id": "pocket"},
    )
    assert custom["paragraph"]["normal"]["attrs"]["font_size_pt"] == 8.4


def test_large_print_overlay_sizes_faces_and_metrics() -> None:
    styles = default_custom_styles()
    styles["paragraph"]["chapter_title"]["attrs"]["small_caps"] = True
    styles["character"]["emphasis"]["attrs"]["small_caps"] = True
    overlay = apply_large_print_styles(styles)
    assert overlay is not styles
    para = overlay["paragraph"]
    assert para["normal"]["attrs"]["font_size_pt"] == 18
    assert para["normal"]["attrs"]["font_family"] == "Atkinson Hyperlegible Next"
    assert para["normal"]["attrs"]["line_height"] == 1.25
    assert para["heading_1"]["attrs"]["font_size_pt"] == 22
    assert para["heading_2"]["attrs"]["font_size_pt"] == 20
    assert para["heading_3"]["attrs"]["font_size_pt"] == 20
    assert para["chapter_title"]["attrs"]["font_size_pt"] == 22
    assert para["book_title"]["attrs"]["font_size_pt"] == 22
    assert para["book_subtitle"]["attrs"]["font_size_pt"] == 20
    assert para["typewriter"]["attrs"]["font_family"] == "Atkinson Hyperlegible Mono"
    assert para["typewriter"]["attrs"]["font_size_pt"] == 18
    assert overlay["character"]["code"]["attrs"]["font_family"] == (
        "Atkinson Hyperlegible Mono"
    )
    assert overlay["character"]["code"]["attrs"]["font_size_pt"] == 18
    assert para["normal"]["attrs"]["first_line_indent_em"] == 0
    assert para["block_quote"]["attrs"]["first_line_indent_em"] == 0
    assert "small_caps" not in para["chapter_title"]["attrs"]
    assert "small_caps" not in overlay["character"]["emphasis"]["attrs"]
    assert styles["paragraph"]["normal"]["attrs"]["font_size_pt"] == 12
    assert styles["paragraph"]["normal"]["attrs"]["font_family"] == "Source Serif 4"
    assert styles["paragraph"]["normal"]["attrs"]["first_line_indent_em"] == 1.5
    assert styles["paragraph"]["chapter_title"]["attrs"]["small_caps"] is True
    assert styles["character"]["emphasis"]["attrs"]["small_caps"] is True


def test_large_print_overlay_replaces_italics() -> None:
    styles = default_custom_styles()
    styles["paragraph"]["aside_note"] = {
        "name": "Aside Note",
        "attrs": {"italic": True, "font_size_pt": 12},
    }
    styles["character"]["citation"] = {
        "name": "Citation",
        "attrs": {"italic": True, "underline": True},
    }
    overlay = apply_large_print_styles(styles)
    para = overlay["paragraph"]
    assert "italic" not in para["chapter_subtitle"]["attrs"]
    assert "italic" not in para["book_subtitle"]["attrs"]
    assert "italic" not in para["epigraph"]["attrs"]
    assert "italic" not in para["block_quote"]["attrs"]
    assert "italic" not in para["aside_note"]["attrs"]
    assert para["block_quote"]["attrs"]["indent_em"] == 1.5
    emphasis = overlay["character"]["emphasis"]["attrs"]
    assert "italic" not in emphasis
    assert emphasis["underline"] is True
    citation = overlay["character"]["citation"]["attrs"]
    assert "italic" not in citation
    assert citation["underline"] is True
    assert overlay["character"]["strong_emphasis"]["attrs"]["font_weight"] == 700
    assert para["chapter_title"]["attrs"]["font_weight"] == 600
    assert para["heading_1"]["attrs"]["font_weight"] == 600
    assert styles["paragraph"]["chapter_subtitle"]["attrs"]["italic"] is True
    assert styles["paragraph"]["book_subtitle"]["attrs"]["italic"] is True
    assert styles["paragraph"]["epigraph"]["attrs"]["italic"] is True
    assert styles["paragraph"]["block_quote"]["attrs"]["italic"] is True
    assert styles["paragraph"]["aside_note"]["attrs"]["italic"] is True
    assert styles["character"]["emphasis"]["attrs"]["italic"] is True
    assert "underline" not in styles["character"]["emphasis"]["attrs"]
    assert styles["character"]["citation"]["attrs"]["italic"] is True

    job = {"trim_id": "trade", "large_print": True, "scale_type_for_trim": True}
    assert print_type_scale(job)["enabled"] is False
    scaled = scale_print_styles(overlay, job)
    assert scaled["paragraph"]["normal"]["attrs"]["font_size_pt"] == 18
    metrics = print_type_metrics(overlay, job)
    assert metrics["body_pt"] == 18
    assert metrics["line_height"] == 1.25
    assert metrics["chrome_pt"] == 14
    assert metrics["folio_pt"] == 18
    assert metrics["note_pt"] == 18
    assert metrics["leading_em"] == 0.25
    geom = page_geometry(job)
    assert geom["top"] == 0.75
    assert geom["bottom"] == 0.75
    assert geom["outside"] == 0.5
    regular = page_geometry({"trim_id": "trade"})
    assert regular["top"] == 0.5
    assert regular["bottom"] == 0.5


def test_large_print_is_compile_only(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    created = client.post("/api/projects", json={"title": "Large Print Novel"})
    slug = created.json()["project"]["slug"]
    patched = client.patch(
        f"/api/projects/{slug}/config",
        json={"print": {"trim_id": "compact", "large_print": True}},
    )
    assert patched.status_code == 200, patched.text
    stored = ProjectService(settings).get(slug)["print"]
    assert stored["trim_id"] == "compact"
    assert "large_print" not in stored

    before = dict(ProjectService(settings).get(slug))
    merged = apply_config_override(
        dict(before),
        {"print": {"large_print": True, "trim_id": "compact"}},
    )
    assert merged["print"]["large_print"] is True
    assert merged["print"]["scale_type_for_trim"] is False
    assert merged["print"]["trim_id"] == "compact"
    after = ProjectService(settings).get(slug)
    assert "large_print" not in after["print"]
    assert after["custom_styles"]["paragraph"]["normal"]["attrs"]["font_size_pt"] == 12

    for trim_id, expected in (
        ("pocket", "trade"),
        ("compact", "trade"),
        ("digest", "trade"),
        ("trade", "trade"),
        ("b_format", "royal"),
        ("a5", "royal"),
        ("royal", "royal"),
    ):
        upgraded = upgrade_trim_for_large_print({"trim_id": trim_id})
        assert upgraded["trim_id"] == expected
    custom_ok = upgrade_trim_for_large_print(
        {
            "trim_id": "custom",
            "custom_width": 6.0,
            "custom_height": 9.0,
            "custom_unit": "in",
        }
    )
    assert custom_ok["trim_id"] == "custom"
    custom_us = upgrade_trim_for_large_print(
        {
            "trim_id": "custom",
            "custom_width": 5.5,
            "custom_height": 8.5,
            "custom_unit": "in",
        }
    )
    assert custom_us["trim_id"] == "trade"
    custom_uk = upgrade_trim_for_large_print(
        {
            "trim_id": "custom",
            "custom_width": 129,
            "custom_height": 198,
            "custom_unit": "mm",
        }
    )
    assert custom_uk["trim_id"] == "royal"
    assert (
        large_print_trim_note({"trim_id": "compact"}, custom_us)
        == "Trim size has been changed to 6×9. Adjust if desired."
    )
    assert (
        large_print_trim_note({"trim_id": "a5"}, {"trim_id": "royal"})
        == "Trim size has been changed to royal. Adjust if desired."
    )
    assert large_print_trim_note({"trim_id": "trade"}, {"trim_id": "trade"}) is None

    bad = client.post(
        f"/api/projects/{slug}/compile",
        json={
            "targets": ["pdf"],
            "overrides": {"print": {"large_print": "yes"}},
        },
    )
    assert bad.status_code == 400


def test_alpha_flattens_to_white() -> None:
    image = Image.new("RGBA", (4, 4), (0, 0, 0, 0))
    image.putpixel((1, 1), (200, 0, 0, 255))
    flat = flatten_alpha_on_white(image)
    assert flat.mode == "RGB"
    assert flat.getpixel((0, 0)) == (255, 255, 255)
    assert flat.getpixel((1, 1)) == (200, 0, 0)


def test_color_print_image_is_cmyk_under_240_tac(tmp_path: Path) -> None:
    src = tmp_path / "red.png"
    image = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    for x in range(8):
        for y in range(8):
            image.putpixel((x, y), (180, 20, 20, 200 if x > 1 else 0))
    image.save(src)
    master = src.read_bytes()
    dest = prepare_print_image(src, tmp_path / "out", interior="color")
    assert dest.suffix == ".jpg"
    converted = Image.open(dest)
    assert converted.mode == "CMYK"
    assert max_cmyk_tac_percent(converted) <= 240.01
    assert src.read_bytes() == master


def test_mono_print_image_is_grey_png(tmp_path: Path) -> None:
    src = tmp_path / "swatch.png"
    Image.new("RGB", (6, 6), (40, 80, 120)).save(src)
    dest = prepare_print_image(src, tmp_path / "mono", interior="mono")
    assert dest.suffix == ".png"
    converted = Image.open(dest)
    assert converted.mode == "L"


def test_stock_ornament_rasterizes(tmp_path: Path) -> None:
    dest = prepare_stock_ornament(tmp_path, interior="mono")
    image = Image.open(dest)
    assert image.mode == "L"
    assert image.size[0] > 0


def test_master_woff2_instances_to_print_ttf(tmp_path: Path) -> None:
    files = prepare_print_fonts(
        project_root=tmp_path,
        dest_dir=tmp_path / "fonts",
        custom_styles={
            "paragraph": {
                "normal": {"attrs": {"font_family": "Source Serif 4"}}
            }
        },
    )
    serif = [path for path in files if "Source" in path.parent.name]
    assert serif
    regular = next(path for path in serif if path.name == "400-normal.ttf")
    cmap = TTFont(str(regular)).getBestCmap() or {}
    assert ord("A") in cmap
    assert 0x2014 in cmap
    families = prepared_font_families([regular])
    assert "Source Serif 4" in families
    assert font_has_layout_feature(regular, "smcp")
    semibold = next(path for path in serif if path.name == "600-normal.ttf")
    assert font_has_layout_feature(semibold, "smcp")
    italic = next(path for path in serif if path.name == "400-italic.ttf")
    italic_font = TTFont(str(italic))
    try:
        assert bool(italic_font["OS/2"].fsSelection & 1)
        assert ord("A") in (italic_font.getBestCmap() or {})
    finally:
        italic_font.close()
    # Default / mono interiors do not ship the color emoji face.
    assert not any("Color" in path.as_posix() for path in files)


def test_print_fonts_include_open_sans_italic(tmp_path: Path) -> None:
    files = prepare_print_fonts(
        project_root=tmp_path,
        dest_dir=tmp_path / "fonts",
        custom_styles={
            "paragraph": {
                "chapter_subtitle": {
                    "attrs": {"font_family": "Open Sans", "italic": True}
                }
            }
        },
    )
    italic = next(
        path
        for path in files
        if path.parent.name == "Open_Sans" and path.name == "400-italic.ttf"
    )
    font = TTFont(str(italic))
    try:
        assert bool(font["OS/2"].fsSelection & 1)
        assert ord("A") in (font.getBestCmap() or {})
        names = {
            rec.toUnicode()
            for rec in font["name"].names
            if rec.nameID == 1 and rec.platformID == 3
        }
        assert "Open Sans" in names
    finally:
        font.close()


def test_small_caps_synthesis_when_font_lacks_smcp(tmp_path: Path) -> None:
    files = prepare_print_fonts(
        project_root=tmp_path,
        dest_dir=tmp_path / "fonts",
        custom_styles={
            "paragraph": {
                "chapter_title": {"attrs": {"font_family": "Crimson Pro"}},
                "heading_2": {"attrs": {"font_family": "Source Serif 4"}},
            }
        },
    )
    smcp = faces_with_smcp(files)
    assert ("Source Serif 4", "normal") in smcp
    assert ("Source Serif 4", "italic") not in smcp
    assert ("Crimson Pro", "normal") not in smcp
    crimson = apply_text_style(
        "Title",
        {"font_family": "Crimson Pro", "small_caps": True, "font_weight": 600},
        interior="mono",
        smcp_families=smcp,
    )
    serif = apply_text_style(
        "Title",
        {"font_family": "Source Serif 4", "small_caps": True, "font_weight": 600},
        interior="mono",
        smcp_families=smcp,
    )
    serif_italic = apply_text_style(
        "Title",
        {
            "font_family": "Source Serif 4",
            "small_caps": True,
            "font_weight": 600,
            "italic": True,
        },
        interior="mono",
        smcp_families=smcp,
    )
    assert "#rq-synth-smallcaps[" in crimson
    assert "#smallcaps[" in serif
    assert "#rq-synth-smallcaps[" in serif_italic


def test_eb_garamond_and_source_sans_keep_smcp(tmp_path: Path) -> None:
    files = prepare_print_fonts(
        project_root=tmp_path,
        dest_dir=tmp_path / "fonts",
        custom_styles={
            "paragraph": {
                "normal": {"attrs": {"font_family": "EB Garamond"}},
                "heading_2": {"attrs": {"font_family": "Source Sans 3"}},
            }
        },
    )
    smcp = faces_with_smcp(files)
    assert ("EB Garamond", "normal") in smcp
    assert ("EB Garamond", "italic") in smcp
    assert ("Source Sans 3", "normal") in smcp
    sans = next(
        path
        for path in files
        if path.parent.name == "Source_Sans_3" and path.name == "400-normal.ttf"
    )
    assert "Source Sans 3" in prepared_font_families([sans])
    garamond = next(
        path
        for path in files
        if path.parent.name == "EB_Garamond" and path.name == "400-normal.ttf"
    )
    assert font_has_layout_feature(garamond, "smcp")


def test_literata_keeps_smcp_on_roman_and_italic(tmp_path: Path) -> None:
    files = prepare_print_fonts(
        project_root=tmp_path,
        dest_dir=tmp_path / "fonts",
        custom_styles={
            "paragraph": {
                "normal": {"attrs": {"font_family": "Literata"}},
            }
        },
    )
    smcp = faces_with_smcp(files)
    assert ("Literata", "normal") in smcp
    assert ("Literata", "italic") in smcp
    roman = next(
        path
        for path in files
        if path.parent.name == "Literata" and path.name == "400-normal.ttf"
    )
    italic = next(
        path
        for path in files
        if path.parent.name == "Literata" and path.name == "400-italic.ttf"
    )
    assert "Literata" in prepared_font_families([roman, italic])
    assert font_has_layout_feature(roman, "smcp")
    assert font_has_layout_feature(italic, "smcp")


def test_color_interior_subsets_noto_color_emoji(tmp_path: Path) -> None:
    files = prepare_print_fonts(
        project_root=tmp_path,
        dest_dir=tmp_path / "fonts",
        custom_styles={
            "paragraph": {
                "normal": {"attrs": {"font_family": "Source Serif 4"}}
            }
        },
        interior="color",
        emoji_clusters={"😀"},
    )
    color = [path for path in files if path.name == "subset.ttf"]
    assert color
    cmap = TTFont(str(color[0])).getBestCmap() or {}
    assert 0x1F600 in cmap
    families = prepared_font_families(color)
    assert "Noto Color Emoji" in families
    font = TTFont(str(color[0]))
    try:
        assert "COLR" in font
    finally:
        font.close()
    assert any("Noto_Emoji" in path.as_posix() or "NotoEmoji" in path.as_posix() for path in files)


def test_color_interior_without_emoji_skips_color_face(tmp_path: Path) -> None:
    files = prepare_print_fonts(
        project_root=tmp_path,
        dest_dir=tmp_path / "fonts",
        custom_styles={
            "paragraph": {
                "normal": {"attrs": {"font_family": "Source Serif 4"}}
            }
        },
        interior="color",
    )
    assert not any("Color" in path.as_posix() for path in files)


def test_legacy_project_font_slices_still_prepare(tmp_path: Path) -> None:
    core = resolve_core_fonts_root()
    assert core is not None
    family_dir = tmp_path / "assets" / "fonts" / "Literata"
    family_dir.mkdir(parents=True)
    src = core / "IBMPlexMono" / "400-normal.woff2"
    (family_dir / "400.woff2").write_bytes(src.read_bytes())
    entry = {
        "family": "Literata",
        "weights": [400],
        "files": ["assets/fonts/Literata/400.woff2"],
    }
    files = prepare_print_fonts(
        project_root=tmp_path,
        dest_dir=tmp_path / "print-fonts",
        custom_styles={
            "paragraph": {"normal": {"attrs": {"font_family": "Literata"}}}
        },
        project_fonts=[entry],
    )
    literata = [path for path in files if path.parent.name == "Literata"]
    assert literata
    assert any(path.name.endswith(".ttf") for path in literata)

    css = copy_fonts_for_export(
        project_root=tmp_path,
        custom_styles={
            "paragraph": {"normal": {"attrs": {"font_family": "Literata"}}}
        },
        project_fonts=[entry],
        dest_fonts_dir=tmp_path / "export-fonts",
    )
    assert "Literata/400.woff2" in css
    assert "font-weight: 400;" in css
    assert (tmp_path / "export-fonts" / "Literata" / "400.woff2").is_file()


def test_project_master_fonts_export_italic_and_weight_range(tmp_path: Path) -> None:
    core = resolve_core_fonts_root()
    assert core is not None
    family_dir = tmp_path / "assets" / "fonts" / "Literata"
    family_dir.mkdir(parents=True)
    (family_dir / "roman.woff2").write_bytes(
        (core / "SourceSerif4" / "roman.woff2").read_bytes()
    )
    (family_dir / "italic.woff2").write_bytes(
        (core / "SourceSerif4" / "italic.woff2").read_bytes()
    )
    entry = {
        "family": "Literata",
        "weights": [400, 700],
        "variable": True,
        "files": [
            "assets/fonts/Literata/roman.woff2",
            "assets/fonts/Literata/italic.woff2",
        ],
        "faces": [
            {
                "file": "assets/fonts/Literata/roman.woff2",
                "style": "normal",
                "weight": "200 900",
                "variable": True,
            },
            {
                "file": "assets/fonts/Literata/italic.woff2",
                "style": "italic",
                "weight": "200 900",
                "variable": True,
            },
        ],
    }
    css = copy_fonts_for_export(
        project_root=tmp_path,
        custom_styles={
            "paragraph": {"normal": {"attrs": {"font_family": "Literata"}}}
        },
        project_fonts=[entry],
        dest_fonts_dir=tmp_path / "export-fonts",
    )
    assert "Literata/roman.woff2" in css
    assert "Literata/italic.woff2" in css
    assert "font-style: italic;" in css
    assert "font-weight: 200 900;" in css
