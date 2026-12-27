"""EPUB compile: package shape, include filter, job API, optional EPUBCheck."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.compile.generator import compile_generator
from app.compile.ir import build_compile_ir
from app.compile.profiles.epub import _xhtml_void_self_close, render_epub
from app.compile.seed import (
    ensure_export_layout,
    project_epub_templates_dir,
    reset_epub_front_matter_templates,
)
from app.config import Settings
from app.demo.cinder_crown import AUTHOR, DEDICATION, TITLE
from app.fs.epub_matter import EPUB_FRONT_ROLE_BODIES, load_epub_role_bodies
from app.fs.project import ProjectService
from app.fs.tree import FolderNode, SceneNode, load_manuscript_tree, load_matter_folder
from app.main import app
from app.uuid7 import uuid7_str

# Minimal 1x1 PNG
_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
    b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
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


def _parse_xml(text: str) -> ET.Element:
    """Parse EPUB XML/XHTML. ElementTree rejects an encoding declaration on a str."""
    payload = text.lstrip("\ufeff")
    if payload.startswith("<?xml"):
        payload = payload.split("?>", 1)[1].lstrip()
    return ET.fromstring(payload)


def _wait_job(client: TestClient, slug: str, job_id: str, timeout: float = 60):
    deadline = time.time() + timeout
    job = None
    while time.time() < deadline:
        st = client.get(f"/api/projects/{slug}/compile/{job_id}")
        assert st.status_code == 200
        job = st.json()["job"]
        if job["status"] in ("done", "error"):
            break
        time.sleep(0.1)
    assert job is not None
    return job


def test_epub_seed_and_reset(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    root = Path(ProjectService(settings).get(slug)["path"])
    ensure_export_layout(root)
    epub_dir = project_epub_templates_dir(root)
    assert (epub_dir / "page.html").is_file()
    assert (epub_dir / "front_matter" / "cover.html").is_file()
    assert not (epub_dir / "front_matter" / "title.html").is_file()

    bodies = load_epub_role_bodies(slug, settings=settings)
    assert "dedication" in bodies
    dedic_path = root / "front_matter" / "variations" / "default"
    meta = (dedic_path / "_folder.json").read_text(encoding="utf-8")
    assert "front_matter_format" in meta or "front-matter-format-default" in meta
    # Customize dedication role scene, then reset
    for sid_file in dedic_path.glob("*.json"):
        import json

        sm = json.loads(sid_file.read_text(encoding="utf-8"))
        if sm.get("epub_role") == "dedication":
            html = dedic_path / f"{sid_file.stem}.html"
            html.write_text("<!-- customized dedication -->\n", encoding="utf-8")
            break
    else:
        raise AssertionError("dedication role scene missing")

    reset_epub_front_matter_templates(slug, settings=settings)
    restored = load_epub_role_bodies(slug, settings=settings)
    assert "rq-dedication" in restored["dedication"]
    assert "<$dedication>" in restored["dedication"]
    assert restored["dedication"].strip() == EPUB_FRONT_ROLE_BODIES["dedication"].strip()


def test_include_ids_filters_scenes(cinder_crown_project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    assert isinstance(section, FolderNode)
    chapter = section.children[0]
    assert isinstance(chapter, FolderNode)
    scene = chapter.children[0]
    assert isinstance(scene, SceneNode)

    ir = build_compile_ir(slug, settings=settings, include_ids=set())
    assert ir.pages == []
    # EPUB role templates are always present on IR (not binder include-driven)
    assert "title" in ir.epub_front_templates
    assert "<$title>" in ir.epub_front_templates["title"] or "rq-book-title" in ir.epub_front_templates["title"]

    ir2 = build_compile_ir(slug, settings=settings, include_ids={scene.id})
    assert len([p for p in ir2.pages if p.kind == "chapter"]) == 1


def test_html_ir_excludes_epub_role_scenes(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    from app.fs.tree import create_node

    created = create_node(
        slug,
        kind="scene",
        parent_relpath="front_matter/default",
        title="Preface",
    )
    sid = created["node"]["id"]
    root = Path(ProjectService(settings).get(slug)["path"])
    (root / "front_matter" / "default" / f"{sid}.html").write_text(
        f'<!-- rq:scene id="{sid}" title="Preface" meta="{sid}.json" -->\n'
        "<p>Freeform front.</p>\n",
        encoding="utf-8",
    )
    ir = build_compile_ir(slug, settings=settings)
    assert "Freeform front" in ir.front_matter_html
    assert "rq-book-title" not in ir.front_matter_html
    assert all(p.id != sid or p.kind == "front" for p in ir.front_pages)
    # Role bodies only on epub_front_templates
    assert "title" in ir.epub_front_templates
    front = load_matter_folder(slug, "front_matter")
    default = next(
        c for c in front.children if getattr(c, "type", None) == "front_matter_format"
    )
    role_ids = {c.id for c in default.children}  # type: ignore[union-attr]
    assert all(p.id not in role_ids for p in ir.front_pages)


def test_xhtml_void_self_close_allows_slash_in_attributes():
    """Image paths contain '/' so a void tag must still be matched through '>'."""
    raw = (
        '<p><span data-rq-figure="">'
        '<img src="../images/dot.png" alt="dot.png">'
        "</span></p>"
        '<img class="already" src="../images/dot.png" alt="say /> hi" />'
        "<br><hr class=\"scene\">"
        '<link rel="stylesheet" type="text/css" href="../css/book.css" />'
    )
    out = _xhtml_void_self_close(raw)
    assert '<img src="../images/dot.png" alt="dot.png" />' in out
    assert '<img class="already" src="../images/dot.png" alt="say /> hi" />' in out
    assert "<br />" in out
    assert '<hr class="scene" />' in out
    assert '<link rel="stylesheet" type="text/css" href="../css/book.css" />' in out
    assert "//>" not in out
    assert out.count("<img") == 2
    _parse_xml(f"<div>{out}</div>")


def test_epub_figure_img_is_self_closed(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    svc = ProjectService(settings)
    root = Path(svc.get(slug)["path"])
    images = root / "assets" / "images"
    images.mkdir(parents=True, exist_ok=True)
    (images / "dot.png").write_bytes(_PNG)

    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    assert isinstance(section, FolderNode)
    chapter = section.children[0]
    assert isinstance(chapter, FolderNode)
    scene = chapter.children[0]
    assert isinstance(scene, SceneNode)
    html_path = root / "manuscript" / section.id / chapter.id / f"{scene.id}.html"
    html_path.write_text(
        f'<!-- rq:scene id="{scene.id}" title="Scene" meta="{scene.id}.json" -->\n'
        '<p><span data-rq-figure="" data-align="left" class="rq-figure rq-figure-left">'
        '<img src="assets/images/dot.png" alt="dot.png"></span></p>\n',
        encoding="utf-8",
    )

    job_id = uuid7_str()
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    epub_path = render_epub(slug, job_id=job_id, settings=settings)
    with zipfile.ZipFile(epub_path) as zf:
        documents = {
            name: zf.read(name).decode("utf-8")
            for name in zf.namelist()
            if name.endswith((".xhtml", ".opf", ".xml"))
        }
    chapter_name = next(name for name in documents if "/xhtml/chapter-" in name)
    body = documents[chapter_name]

    assert '<img src="../images/dot.png" alt="dot.png" />' in body
    assert '<meta charset="utf-8" />' in body
    assert '<link rel="stylesheet" type="text/css" href="../css/book.css" />' in body
    with zipfile.ZipFile(epub_path) as zf:
        css = zf.read("EPUB/css/book.css").decode("utf-8")
    assert "width: 90%;" in css
    assert "max-width: 100%;" in css
    assert "max-width: 180px;" not in css
    assert "//>" not in body
    assert documents
    for name, text in sorted(documents.items()):
        try:
            _parse_xml(text)
        except ET.ParseError as exc:
            raise AssertionError(f"{name} is not well-formed XML: {exc}") from exc


def test_epub_package_contents(cinder_crown_project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    svc = ProjectService(settings)
    cfg = svc.get(slug)
    root = Path(cfg["path"])
    cover = root / "assets" / "images" / "cover.png"
    cover.write_bytes(_PNG)
    svc.update(
        slug,
        {
            "cover_image": "assets/images/cover.png",
            "dedication": DEDICATION,
            "content_note": "Content advisory for Mount Pyre.",
        },
    )

    tree = load_manuscript_tree(slug)
    chapter = tree.root.children[0].children[0]  # type: ignore[index]
    assert isinstance(chapter, FolderNode)
    assert chapter.title == "Smoke on the Ridge"

    job_id = uuid7_str()
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    epub_path = render_epub(slug, job_id=job_id, settings=settings)
    assert epub_path.is_file()

    with zipfile.ZipFile(epub_path) as zf:
        names = zf.namelist()
        assert names[0] == "mimetype"
        assert zf.getinfo("mimetype").compress_type == zipfile.ZIP_STORED
        assert zf.read("mimetype") == b"application/epub+zip"
        assert "META-INF/container.xml" in names
        assert "EPUB/package.opf" in names
        assert "EPUB/nav.xhtml" in names
        assert "EPUB/xhtml/cover.xhtml" in names
        assert "EPUB/xhtml/title.xhtml" in names
        assert "EPUB/xhtml/copyright.xhtml" in names
        assert "EPUB/xhtml/dedication.xhtml" in names
        assert "EPUB/xhtml/content-note.xhtml" in names
        assert "EPUB/css/book.css" in names
        assert "EPUB/fonts/SourceSerif4/roman.woff2" in names
        assert "EPUB/fonts/SourceSerif4/italic.woff2" in names
        assert "EPUB/fonts/SourceSerif4/400-normal-0.woff2" not in names
        assert any(n.startswith("EPUB/xhtml/chapter-") for n in names)
        dedic = zf.read("EPUB/xhtml/dedication.xhtml").decode("utf-8")
        assert "trying the editor" in dedic
        assert "rq-epub-centered" in dedic
        opf = zf.read("EPUB/package.opf").decode("utf-8")
        generator = compile_generator()
        assert "cover-image" in opf
        assert 'properties="nav"' in opf or "properties='nav'" in opf
        assert TITLE in opf or AUTHOR in opf
        assert f'<meta name="generator" content="{generator}"/>' in opf
        nav = zf.read("EPUB/nav.xhtml").decode("utf-8")
        assert f'<meta name="generator" content="{generator}" />' in nav
        chapter_xhtml = next(
            n for n in names if n.startswith("EPUB/xhtml/chapter-01")
        )
        body = zf.read(chapter_xhtml).decode("utf-8")
        assert f'<meta name="generator" content="{generator}" />' in body
        assert "Kaelen" in body or "Rusty Anvil" in body
        # Demo footnotes (multi-ref + second note) survive EPUB packaging
        assert body.count('data-rq-fn-ref="1"') >= 2
        assert 'data-rq-fn-ref="2"' in body
        assert 'role="doc-noteref"' in body
        assert 'id="fn-1"' in body and 'id="fn-2"' in body
        assert 'id="fnref-1"' in body
        assert "[1]" in body and "[2]" in body


def test_compile_epub_job_api(cinder_crown_project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = cinder_crown_project["slug"]
    svc = ProjectService(settings)
    root = Path(svc.get(slug)["path"])
    (root / "assets" / "images" / "cover.png").write_bytes(_PNG)
    svc.update(
        slug,
        {
            "dedication": DEDICATION,
            "copyright": AUTHOR,
            "cover_image": "assets/images/cover.png",
        },
    )

    res = client.post(
        f"/api/projects/{slug}/compile",
        json={
            "targets": ["epub"],
            "profile": "book",
            "overrides": {"book_title": TITLE},
        },
    )
    assert res.status_code == 202, res.text
    job_id = res.json()["job_id"]
    job = _wait_job(client, slug, job_id)
    assert job["status"] == "done", job
    assert str(job.get("artifact_name") or "").endswith(".epub")

    dl = client.get(f"/api/projects/{slug}/compile/{job_id}/download")
    assert dl.status_code == 200
    assert dl.content[:2] == b"PK"
    out = Path(os.environ.get("RQ_EPUB_FIXTURE_OUT", ""))
    if out.parent.is_dir() and out.name:
        out.write_bytes(dl.content)


def test_compile_html_and_epub_wrapper(cinder_crown_project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = cinder_crown_project["slug"]
    res = client.post(
        f"/api/projects/{slug}/compile",
        json={"targets": ["html", "epub"], "profile": "book"},
    )
    assert res.status_code == 202, res.text
    job = _wait_job(client, slug, res.json()["job_id"])
    assert job["status"] == "done", job
    assert str(job.get("artifact_name") or "").endswith("-compile.zip")
    dl = client.get(f"/api/projects/{slug}/compile/{job['id']}/download")
    assert dl.status_code == 200
    tmp = Path(settings.projects_dir) / "_bundle_check.zip"
    tmp.write_bytes(dl.content)
    with zipfile.ZipFile(tmp) as zf:
        names = zf.namelist()
        assert any(n.endswith("-html.zip") for n in names)
        assert any(n.endswith(".epub") for n in names)


def test_reset_epub_front_matter_api(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = project["slug"]
    res = client.post(f"/api/projects/{slug}/compile/reset-epub-front-matter")
    assert res.status_code == 200, res.text
    assert res.json()["ok"] is True


def test_epubcheck_fixture_if_available(cinder_crown_project, settings, monkeypatch, tmp_path):
    """Run EPUBCheck when RQ_EPUBCHECK_JAR is set (CI)."""
    jar = os.environ.get("RQ_EPUBCHECK_JAR", "").strip()
    if not jar or not Path(jar).is_file():
        return
    if not shutil.which("java"):
        return

    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    svc = ProjectService(settings)
    root = Path(svc.get(slug)["path"])
    (root / "assets" / "images" / "cover.png").write_bytes(_PNG)
    svc.update(
        slug,
        {
            "book_title": TITLE,
            "author": AUTHOR,
            "dedication": DEDICATION,
            "content_note": "Note",
            "copyright": AUTHOR,
            "imprint_name": "RQ",
            "cover_image": "assets/images/cover.png",
        },
    )
    job_id = uuid7_str()
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    epub_path = render_epub(slug, job_id=job_id, settings=settings)
    result = subprocess.run(
        ["java", "-jar", jar, str(epub_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + "\n" + result.stderr


def test_epub_copyright_furniture(cinder_crown_project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    svc = ProjectService(settings)
    root = Path(svc.get(slug)["path"])
    svc.update(
        slug,
        {
            "copyright": AUTHOR,
            "isbn": "978-0-306-40615-7",
            "edition": "First edition",
            "printer_line": "Printed in the United States of America",
        },
    )
    job_id = uuid7_str()
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    epub_path = render_epub(slug, job_id=job_id, settings=settings)
    with zipfile.ZipFile(epub_path) as zf:
        copyright_page = zf.read("EPUB/xhtml/copyright.xhtml").decode("utf-8")
    assert "ISBN 978-0-306-40615-7" in copyright_page
    assert "First edition" in copyright_page
    assert "Printed in the United States of America" in copyright_page

    svc.update(
        slug,
        {
            "isbns": [
                {"description": "Paperback", "isbn": "978-0-306-40615-7"},
                {"description": "Hardcover", "isbn": "978-0-14-044913-6"},
            ]
        },
    )
    job_id = uuid7_str()
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    epub_path = render_epub(slug, job_id=job_id, settings=settings)
    with zipfile.ZipFile(epub_path) as zf:
        copyright_page = zf.read("EPUB/xhtml/copyright.xhtml").decode("utf-8")
    assert "ISBN 978-0-306-40615-7 (Paperback)" in copyright_page
    assert "ISBN 978-0-14-044913-6 (Hardcover)" in copyright_page


def test_epub_title_page_subtitle(cinder_crown_project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    svc = ProjectService(settings)
    root = Path(svc.get(slug)["path"])

    job_empty = uuid7_str()
    (root / "_exports" / job_empty).mkdir(parents=True, exist_ok=True)
    empty_epub = render_epub(slug, job_id=job_empty, settings=settings)
    with zipfile.ZipFile(empty_epub) as zf:
        title = zf.read("EPUB/xhtml/title.xhtml").decode("utf-8")
    assert "rq-book-title" in title
    assert "A Short Fantasy" in title
    assert "rq-book-subtitle" in title

    svc.update(slug, {"book_subtitle": "A Tide of Ash"})
    job_sub = uuid7_str()
    (root / "_exports" / job_sub).mkdir(parents=True, exist_ok=True)
    sub_epub = render_epub(slug, job_id=job_sub, settings=settings)
    with zipfile.ZipFile(sub_epub) as zf:
        title_sub = zf.read("EPUB/xhtml/title.xhtml").decode("utf-8")
        css = zf.read("EPUB/css/book.css").decode("utf-8")
    assert "A Tide of Ash" in title_sub
    assert "rq-book-subtitle" in title_sub
    assert "h1.rq-book-title" in css


def test_epub_compile_ignores_large_print_override(
    cinder_crown_project, settings, monkeypatch
):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    svc = ProjectService(settings)
    before = svc.get(slug)["custom_styles"]
    job_id = uuid7_str()
    epub_path = render_epub(
        slug,
        job_id=job_id,
        settings=settings,
        config_override={"print": {"large_print": True}},
    )
    with zipfile.ZipFile(epub_path) as zf:
        css = zf.read("EPUB/css/book.css").decode("utf-8")
    assert "Atkinson Hyperlegible Next" not in css
    assert "Source Serif 4" in css
    after = svc.get(slug)
    assert after["custom_styles"] == before
    assert "large_print" not in after["print"]


def _write_default_role_body(root: Path, role: str, body: str) -> None:
    folder = root / "front_matter" / "variations" / "default"
    meta = json.loads((folder / "_folder.json").read_text(encoding="utf-8"))
    for sid in meta.get("order") or []:
        sm = json.loads((folder / f"{sid}.json").read_text(encoding="utf-8"))
        if sm.get("epub_role") == role:
            html_path = folder / f"{sid}.html"
            raw = html_path.read_text(encoding="utf-8")
            header, _, _rest = raw.partition("-->")
            html_path.write_text(f"{header}-->\n{body}", encoding="utf-8")
            return
    raise AssertionError(f"{role} role scene missing")


def test_epub_content_note_and_dedication_paragraphs(
    cinder_crown_project, settings, monkeypatch
):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    svc = ProjectService(settings)
    root = Path(svc.get(slug)["path"])
    svc.update(
        slug,
        {
            "content_note": "Watch for dragons.\nKeep a torch handy.\n\nNo refunds.",
            "dedication": "For the night shift\nand the day shift.\n\nAnd the editor.",
        },
    )
    job_id = uuid7_str()
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    epub_path = render_epub(slug, job_id=job_id, settings=settings)
    with zipfile.ZipFile(epub_path) as zf:
        note = zf.read("EPUB/xhtml/content-note.xhtml").decode("utf-8")
        dedic = zf.read("EPUB/xhtml/dedication.xhtml").decode("utf-8")
        _parse_xml(note)
        _parse_xml(dedic)
    assert "Watch for dragons.<br />Keep a torch handy." in note
    assert "No refunds." in note
    assert note.count('class="rq-content-note"') >= 2
    assert "For the night shift<br />and the day shift." in dedic
    assert "And the editor." in dedic
    assert dedic.count('class="rq-dedication"') >= 2


def test_epub_old_stock_content_note_unwraps(
    cinder_crown_project, settings, monkeypatch
):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    svc = ProjectService(settings)
    root = Path(svc.get(slug)["path"])
    svc.update(slug, {"content_note": "First warning.\n\nSecond warning."})
    _write_default_role_body(
        root,
        "content_note",
        '<p class="rq-content-note" data-rq-epub-role="content_note"><$content_note></p>\n',
    )
    job_id = uuid7_str()
    (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
    epub_path = render_epub(slug, job_id=job_id, settings=settings)
    with zipfile.ZipFile(epub_path) as zf:
        note = zf.read("EPUB/xhtml/content-note.xhtml").decode("utf-8")
        _parse_xml(note)
    assert "First warning." in note
    assert "Second warning." in note
    assert note.count("<p ") >= 2
