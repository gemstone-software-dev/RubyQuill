"""Print PDF compile: Typst workdir, PDF 1.4, trim, links."""

from __future__ import annotations

import re
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.compile.profiles.pdf import pdf_page_count, render_print_pdf
from app.compile.print_settings import page_geometry
from app.config import Settings
from app.fs.paths import resolve_project
from app.fs.project import ProjectService
from app.fs.scenes import SceneService
from app.fs.tree import SceneNode, load_manuscript_tree
from app.main import app

_MEDIABOX_RE = re.compile(
    rb"/MediaBox\s*\[\s*([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s*\]"
)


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


def _first_scene(slug: str) -> SceneNode:
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    chapter = section.children[0]  # type: ignore[union-attr]
    scene = chapter.children[0]  # type: ignore[union-attr]
    assert isinstance(scene, SceneNode)
    return scene


def test_print_pdf_compile_demo(cinder_crown_project, settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    scene = _first_scene(slug)
    scenes = SceneService(settings)
    current = scenes.load("local_admin", slug, scene.id)
    extra = (
        '<p data-rq-style="normal">See the '
        '<a href="https://example.com/guide">style guide</a>.</p>'
        '<p data-rq-style="normal">Note'
        '<sup data-rq-fn-ref="pdf1"><a href="#fn-pdf1" role="doc-noteref">[pdf1]</a></sup>'
        ".</p>"
        '<div class="rq-footnotes" data-rq-footnotes="true">'
        '<aside id="fn-pdf1" data-rq-fn-id="pdf1" role="doc-footnote">'
        "<p>A print footnote.</p></aside></div>"
    )
    scenes.checkpoint(
        "local_admin",
        slug,
        scene.id,
        body_html=current.body_html + extra,
        title=scene.title,
    )

    job_id = "pdf-test-job"
    pdf_path = render_print_pdf(slug, job_id=job_id, settings=settings)
    data = pdf_path.read_bytes()
    assert data.startswith(b"%PDF-1.4")
    assert pdf_page_count(pdf_path) >= 1

    work = resolve_project(slug, settings) / "_exports" / job_id / "print"
    assert (work / "book.typ").is_file()
    fonts = list((work / "fonts").rglob("*.ttf"))
    assert fonts
    assert not list((work / "fonts").rglob("*.woff2"))
    images = list((work / "images").glob("*"))
    assert images
    assert all(path.suffix.lower() in {".png", ".jpg", ".jpeg"} for path in images)
    assert any(path.suffix.lower() == ".png" for path in images)

    source = (work / "book.typ").read_text(encoding="utf-8")
    assert "style guide" in source
    assert "https://example.com/guide" in source
    assert r"\<https://example.com/guide\>" in source or "<https://example.com/guide>" in source
    assert "#fn-" not in source
    assert 'link("#fn-' not in source
    assert "#footnote[" in source
    assert "A print footnote." in source
    assert 'font: "Source Serif 4"' in source

    geom = page_geometry(ProjectService(settings).get(slug).get("print"))
    box = _MEDIABOX_RE.search(data)
    assert box is not None
    width_pt = float(box.group(3)) - float(box.group(1))
    height_pt = float(box.group(4)) - float(box.group(2))
    assert abs(width_pt - float(geom["width"]) * 72) < 1.5
    assert abs(height_pt - float(geom["height"]) * 72) < 1.5


def test_print_pdf_color_images_are_jpeg(
    cinder_crown_project, settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    ProjectService(settings).update(slug, {"print": {"interior": "color"}})
    pdf_path = render_print_pdf(slug, job_id="pdf-color-job", settings=settings)
    assert pdf_path.read_bytes().startswith(b"%PDF-1.4")
    work = resolve_project(slug, settings) / "_exports" / "pdf-color-job" / "print"
    images = [path for path in (work / "images").iterdir() if path.is_file()]
    assert images
    assert all(path.suffix.lower() in {".jpg", ".jpeg"} for path in images)
    fonts = list((work / "fonts").rglob("*.ttf"))
    assert fonts
    assert not list((work / "fonts").rglob("*.woff2"))
    source = (work / "book.typ").read_text(encoding="utf-8")
    assert "cmyk(0%, 0%, 0%, 100%)" in source


def test_print_pdf_bleed_page_box(cinder_crown_project, settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    ProjectService(settings).update(slug, {"print": {"bleed": True}})
    pdf_path = render_print_pdf(slug, job_id="pdf-bleed-job", settings=settings)
    data = pdf_path.read_bytes()
    geom = page_geometry({"trim_id": "trade", "bleed": True})
    box = _MEDIABOX_RE.search(data)
    assert box is not None
    width_pt = float(box.group(3)) - float(box.group(1))
    height_pt = float(box.group(4)) - float(box.group(2))
    assert abs(width_pt - 6.125 * 72) < 1.5
    assert abs(height_pt - 9.25 * 72) < 1.5
    assert abs(float(geom["width"]) - 6.125) < 0.001


def test_compile_pdf_job_api(cinder_crown_project, settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = cinder_crown_project["slug"]
    res = client.post(
        f"/api/projects/{slug}/compile",
        json={"targets": ["pdf"], "profile": "book"},
    )
    assert res.status_code == 202, res.text
    job_id = res.json()["job_id"]
    deadline = time.time() + 120
    job = None
    while time.time() < deadline:
        st = client.get(f"/api/projects/{slug}/compile/{job_id}")
        assert st.status_code == 200
        job = st.json()["job"]
        if job["status"] in ("done", "error"):
            break
        time.sleep(0.1)
    assert job is not None
    assert job["status"] == "done", job
    dl = client.get(f"/api/projects/{slug}/compile/{job_id}/download")
    assert dl.status_code == 200
    assert dl.headers["content-type"].startswith("application/pdf")
    assert dl.content.startswith(b"%PDF-1.4")
