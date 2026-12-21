"""Project styles seed, config patch, and image assets."""

from __future__ import annotations

import sys
from urllib.parse import quote

from fastapi.testclient import TestClient

from app.config import Settings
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


def test_new_project_has_builtin_styles(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    res = client.post("/api/projects", json={"title": "Styled Novel"})
    assert res.status_code == 200
    project = res.json()["project"]
    styles = project["custom_styles"]
    assert "normal" in styles["paragraph"]
    assert styles["paragraph"]["normal"]["attrs"]["font_family"] == "Source Serif 4"
    assert styles["paragraph"]["normal"]["attrs"]["first_line_indent_em"] == 1.5
    assert styles["paragraph"]["heading_1"]["attrs"]["first_line_indent_em"] == 0
    # Sparse: Normal must not force font_weight (breaks Bold cascade)
    assert "font_weight" not in styles["paragraph"]["normal"]["attrs"]
    assert "italic" not in styles["paragraph"]["normal"]["attrs"]
    assert styles["character"]["emphasis"]["export"]["html_tag"] == "span"
    assert "odt_style" not in styles["paragraph"]["normal"]["export"]
    assert "odt_style" not in styles["character"]["emphasis"]["export"]
    assert "emphasis" in styles["character"]
    for key, css in (
        ("section_title", "rq-section-title"),
        ("chapter_title", "rq-chapter-title"),
        ("chapter_subtitle", "rq-chapter-subtitle"),
        ("epigraph", "rq-chapter-epigraph"),
        ("epigraph_author", "rq-chapter-epigraph-author"),
    ):
        st = styles["paragraph"][key]
        assert st["builtin"] is True
        assert st["hidden"] is True
        assert st["export"]["css_class"] == css
    assert project["project_fonts"] == []
    assert project["compile_targets"] == ["html", "docx", "epub"]
    assert "odt" not in project["compile_targets"]
    assert project["html_profile"] == "book"


def test_css_export_emits_small_caps() -> None:
    from app.compile.css_export import build_book_style_rules

    css = build_book_style_rules(
        {
            "paragraph": {
                "chapter_title": {
                    "attrs": {"small_caps": True, "font_weight": 600},
                    "export": {"css_class": "rq-chapter-title"},
                }
            },
            "character": {},
        }
    )
    assert "font-variant-caps: small-caps" in css
    assert '"smcp" 1' in css
    assert ".rq-chapter-title" in css


def test_migrate_inserts_hidden_compile_styles() -> None:
    from app.fs.styles import migrate_custom_styles

    legacy = {
        "paragraph": {
            "normal": {
                "name": "Normal",
                "builtin": True,
                "attrs": {"font_family": "Source Serif 4"},
                "export": {
                    "docx_style": "Normal",
                    "css_class": "rq-normal",
                    "html_tag": "p",
                },
            }
        },
        "character": {},
    }
    migrated = migrate_custom_styles(legacy)
    for key in (
        "section_title",
        "chapter_title",
        "chapter_subtitle",
        "epigraph",
        "epigraph_author",
    ):
        assert migrated["paragraph"][key]["hidden"] is True
    # Force hidden even if a partial entry drifted
    drifted = migrate_custom_styles(
        {
            "paragraph": {
                **legacy["paragraph"],
                "chapter_title": {
                    "name": "Chapter Title",
                    "builtin": True,
                    "hidden": False,
                    "attrs": {},
                    "export": {
                        "docx_style": "Chapter Title",
                        "css_class": "rq-chapter-title",
                        "html_tag": "h1",
                    },
                },
            },
            "character": {},
        }
    )
    assert drifted["paragraph"]["chapter_title"]["hidden"] is True


def test_patch_custom_styles(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    created = client.post("/api/projects", json={"title": "Patch Styles"}).json()
    slug = created["project"]["slug"]
    styles = created["project"]["custom_styles"]
    styles["paragraph"]["normal"]["attrs"]["font_size_pt"] = 14
    res = client.patch(f"/api/projects/{slug}/config", json={"custom_styles": styles})
    assert res.status_code == 200
    assert (
        res.json()["project"]["custom_styles"]["paragraph"]["normal"]["attrs"][
            "font_size_pt"
        ]
        == 14
    )


def test_image_upload_list_serve(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    created = client.post("/api/projects", json={"title": "Assets"}).json()
    slug = created["project"]["slug"]
    assert slug == quote("Assets", safe="")
    png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
        b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    up = client.post(
        f"/api/projects/{slug}/assets/images",
        files={"file": ("dot.png", png, "image/png")},
        data={"optimize": "false"},
    )
    assert up.status_code == 200
    path = up.json()["image"]["path"]
    assert path.endswith("dot.png")
    listed = client.get(f"/api/projects/{slug}/assets/images")
    assert listed.status_code == 200
    assert len(listed.json()["images"]) == 1
    served = client.get(f"/api/projects/{slug}/assets/images/dot.png")
    assert served.status_code == 200
    assert served.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_core_fonts_endpoint(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    res = client.get("/api/fonts/core")
    assert res.status_code == 200
    families = {f["family"] for f in res.json()["fonts"]}
    assert "Source Serif 4" in families
    assert "Literata" in families
    assert "Noto Emoji" not in families
    emoji = client.get("/api/fonts/emoji")
    assert emoji.status_code == 200
    emoji_families = {f["family"] for f in emoji.json()["fonts"]}
    assert "Noto Emoji" in emoji_families
    assert "Noto Color Emoji" in emoji_families
