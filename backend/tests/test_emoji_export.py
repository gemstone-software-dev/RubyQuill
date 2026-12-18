"""Emoji cluster scan, config defaults, and COLRv1 subset embed."""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.compile.emoji_export import (
    collect_emoji_clusters,
    resolve_emoji_export_mode,
    wrap_emoji_spans,
)
from app.compile.profiles.epub import render_epub
from app.compile.fonts_export import resolve_core_fonts_root
from app.compile.profiles.book import render_html_book_zip
from app.config import Settings
from app.fs.atomic import atomic_write_text
from app.fs.project import ProjectService
from app.fs.tree import FolderNode, SceneNode, load_manuscript_tree
from app.main import app
from app.uuid7 import uuid7_str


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


def test_collect_emoji_clusters_from_html():
    chunks = [
        "<p>Hello 😀 world</p>",
        "<p>Flags: 🇨🇦 and family 👨‍👩‍👧‍👦</p>",
        "<p>No emoji here</p>",
    ]
    found = collect_emoji_clusters(chunks)
    assert "😀" in found
    assert "🇨🇦" in found
    assert "👨‍👩‍👧‍👦" in found


def test_wrap_emoji_spans_names_only_that_face():
    raw = (
        "<title>😀 in the title</title>"
        '<p>Hi 😀 <img src="x" alt="👋"></p>'
        "<p>Family 👨‍👩‍👧‍👦</p>"
    )
    out = wrap_emoji_spans(raw, family="Noto Emoji")
    assert out.startswith("<title>😀 in the title</title>")
    assert 'alt="👋"' in out
    assert out.count('class="rq-emoji"') == 2
    assert "👨‍👩‍👧‍👦" in out
    span = out.split('class="rq-emoji"', 1)[1].split(">", 1)[0]
    assert "font-family: &quot;Noto Emoji&quot;" in span
    assert "," not in span


def test_resolve_emoji_export_auto_html_is_color():
    assert resolve_emoji_export_mode("auto", target="html") == "color"
    assert resolve_emoji_export_mode("mono", target="html") == "mono"
    assert resolve_emoji_export_mode("color", target="html") == "color"


def test_new_project_emoji_defaults(project, settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    assert project["emoji_font_mono"] == "Noto Emoji"
    assert project["emoji_font_color"] == "Noto Color Emoji"
    assert project["emoji_export"] == "auto"

    client = TestClient(app)
    slug = project["slug"]
    res = client.patch(
        f"/api/projects/{slug}/config",
        json={"emoji_export": "mono", "emoji_font_color": "Noto Color Emoji"},
    )
    assert res.status_code == 200
    body = res.json()["project"]
    assert body["emoji_export"] == "mono"


def test_html_export_subsets_color_emoji(project, settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    core = resolve_core_fonts_root()
    assert core is not None
    master = core / "NotoColorEmoji" / "NotoColorEmoji.woff2"
    assert master.is_file(), "Run scripts/vendor_noto_color_emoji.py first"

    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    chapter = tree.root.children[0].children[0]  # type: ignore[index]
    assert isinstance(chapter, FolderNode)
    scene = chapter.children[0]
    assert isinstance(scene, SceneNode)
    atomic_write_text(
        Path(scene.path),
        f'<!-- rq:scene id="{scene.id}" title="{scene.title}" meta="{scene.id}.json" -->\n'
        f"<p>Smile 😀 and wave 👋</p>\n",
    )

    job_id = uuid7_str()
    root = Path(ProjectService(settings).get(slug)["path"])
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    zip_path = render_html_book_zip(slug, job_id=job_id, settings=settings)
    assert zip_path.is_file()
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        assert any("NotoColorEmoji/subset.woff2" in n for n in names)
        assert any("NotoEmoji/" in n for n in names)
        css = zf.read(
            next(n for n in names if n.endswith("book.css"))
        ).decode("utf-8")
        assert "Noto Color Emoji" in css
        assert "Noto Emoji" in css
        subset_info = zf.getinfo(
            next(n for n in names if n.endswith("NotoColorEmoji/subset.woff2"))
        )
        assert subset_info.file_size < master.stat().st_size


def _parse_xml(text: str) -> None:
    payload = text.lstrip("\ufeff")
    if payload.startswith("<?xml"):
        payload = payload.split("?>", 1)[1].lstrip()
    ET.fromstring(payload)


def test_epub_emoji_uses_truetype_span(project, settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    core = resolve_core_fonts_root()
    assert core is not None
    assert (core / "NotoEmoji").is_dir()

    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    chapter = tree.root.children[0].children[0]  # type: ignore[index]
    assert isinstance(chapter, FolderNode)
    scene = chapter.children[0]
    assert isinstance(scene, SceneNode)
    atomic_write_text(
        Path(scene.path),
        f'<!-- rq:scene id="{scene.id}" title="{scene.title}" meta="{scene.id}.json" -->\n'
        "<p>Smile 😀 and wave.</p>\n",
    )

    job_id = uuid7_str()
    root = Path(ProjectService(settings).get(slug)["path"])
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    epub_path = render_epub(slug, job_id=job_id, settings=settings)
    with zipfile.ZipFile(epub_path, "r") as zf:
        names = zf.namelist()
        assert any(n.endswith("NotoEmoji/outline.ttf") for n in names)
        assert not any("NotoEmoji/" in n and n.endswith(".woff2") for n in names)
        css = zf.read(next(n for n in names if n.endswith("book.css"))).decode("utf-8")
        assert "format('truetype')" in css
        assert ".rq-emoji" in css
        chapter_name = next(n for n in names if "/xhtml/chapter-" in n)
        body = zf.read(chapter_name).decode("utf-8")
        documents = [
            zf.read(n).decode("utf-8")
            for n in names
            if n.endswith((".xhtml", ".opf", ".xml"))
        ]
    assert 'class="rq-emoji"' in body
    assert "font-family: &quot;Noto Emoji&quot;" in body
    assert ">😀</span>" in body
    for text in documents:
        _parse_xml(text)


def test_html_export_skips_emoji_fonts_when_unused(
    project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    job_id = uuid7_str()
    root = Path(ProjectService(settings).get(slug)["path"])
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    zip_path = render_html_book_zip(slug, job_id=job_id, settings=settings)
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        assert not any("NotoColorEmoji/" in n for n in names)
        assert not any("NotoEmoji/" in n for n in names)
