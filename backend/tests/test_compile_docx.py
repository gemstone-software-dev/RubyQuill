"""DOCX compile: manuscript and book-import modes, job API, overrides."""

from __future__ import annotations

import sys
import time
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from fastapi.testclient import TestClient

from app.compile.profiles.docx import render_docx
from app.config import Settings
from app.demo.cinder_crown import AUTHOR, TITLE
from app.fs.project import ProjectService
from app.fs.tree import FolderNode, SceneNode, load_manuscript_tree
from app.main import app

W_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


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


def _unzip_docx(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as zf:
        return {name: zf.read(name) for name in zf.namelist()}


def _xml(parts: dict[str, bytes], name: str) -> ET.Element:
    return ET.fromstring(parts[name])


def _texts(root: ET.Element) -> str:
    return "".join(node.text or "" for node in root.findall(".//w:t", W_NS))


def _style_vals(root: ET.Element) -> set[str]:
    found: set[str] = set()
    for node in root.findall(".//w:pStyle", W_NS):
        val = node.get(f"{{{W_NS['w']}}}val")
        if val:
            found.add(val)
    return found


def _first_scene_path(slug: str, settings: Settings) -> Path:
    tree = load_manuscript_tree(slug)
    for section in tree.root.children:
        if not isinstance(section, FolderNode):
            continue
        for chapter in section.children:
            if not isinstance(chapter, FolderNode):
                continue
            for child in chapter.children:
                if isinstance(child, SceneNode):
                    return Path(child.path)
    raise AssertionError("no scene in fixture")


def _add_user_style(slug: str, settings: Settings) -> None:
    svc = ProjectService(settings)
    cfg = svc.get(slug)
    styles = cfg["custom_styles"]
    styles["paragraph"]["ledger_note"] = {
        "name": "Ledger Note",
        "builtin": False,
        "based_on": "normal",
        "next_style": "normal",
        "attrs": {"italic": True, "font_family": "Courier Prime"},
        "export": {
            "docx_style": "Ledger Note",
            "css_class": "rq-ledger-note",
            "html_tag": "p",
        },
    }
    svc.update(slug, {"custom_styles": styles})
    scene = _first_scene_path(slug, settings)
    original = scene.read_text(encoding="utf-8")
    scene.write_text(
        original
        + '<p data-rq-style="ledger_note">A ledger note in Courier Prime.</p>\n',
        encoding="utf-8",
    )


def test_docx_manuscript_fixture(cinder_crown_project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    _add_user_style(slug, settings)
    ProjectService(settings).update(
        slug, {"docx_mode": "manuscript", "docx_manuscript_font": "times"}
    )
    path = render_docx(slug, job_id="docx-ms", settings=settings)
    parts = _unzip_docx(path)
    assert "word/document.xml" in parts
    assert "word/styles.xml" in parts
    assert not any(name.startswith("word/fonts") for name in parts)
    document = _xml(parts, "word/document.xml")
    styles = parts["word/styles.xml"].decode("utf-8")
    text = _texts(document)
    assert TITLE in text
    assert AUTHOR in text
    assert "Word count:" in text
    assert "#" in text
    assert "***" not in text
    styles_used = _style_vals(document)
    assert "Heading1" in styles_used or "ChapterTitle" in styles_used
    assert "LedgerNote" in styles_used or "Ledger Note" in styles
    assert "Times New Roman" in styles
    assert "Courier New" in styles
    assert "w:footnoteReference" in parts["word/document.xml"].decode("utf-8")
    sect = document.find(".//w:sectPr", W_NS)
    assert sect is not None
    pg_sz = sect.find("w:pgSz", W_NS)
    assert pg_sz is not None
    assert pg_sz.get(f"{{{W_NS['w']}}}w") == "12240"
    assert pg_sz.get(f"{{{W_NS['w']}}}h") == "15840"
    styles_root = _xml(parts, "word/styles.xml")
    spacing_vals = {
        node.get(f"{{{W_NS['w']}}}line")
        for node in styles_root.findall(".//w:spacing", W_NS)
    }
    assert "480" in spacing_vals


def test_docx_book_import_fixture(cinder_crown_project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    _add_user_style(slug, settings)
    ProjectService(settings).update(
        slug,
        {
            "docx_mode": "book_import",
            "docx_scene_break": "vellum",
        },
    )
    path = render_docx(slug, job_id="docx-import", settings=settings)
    parts = _unzip_docx(path)
    assert not any(name.startswith("word/fonts") for name in parts)
    document = _xml(parts, "word/document.xml")
    text = _texts(document)
    styles_used = _style_vals(document)
    assert "Heading1" in styles_used
    assert "Part I" in text or "Part 1" in text
    assert "Part 1: Part I" not in text
    assert "***" in text
    footnotes = parts.get("word/footnotes.xml", b"").decode("utf-8")
    assert "footnote" in footnotes
    assert "Word count:" not in text
    assert "w:footnoteReference" in parts["word/document.xml"].decode("utf-8")
    styles = parts["word/styles.xml"].decode("utf-8")
    assert "Ledger Note" in styles or "LedgerNote" in styles
    assert "Vellum Monospace" in styles
    # Page break before chapters: at least one explicit page break.
    breaks = document.findall(".//w:br", W_NS)
    assert any(
        br.get(f"{{{W_NS['w']}}}type") == "page" for br in breaks
    )


def test_docx_job_api_and_download(cinder_crown_project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = cinder_crown_project["slug"]
    res = client.post(
        f"/api/projects/{slug}/compile",
        json={
            "targets": ["docx"],
            "profile": "book",
            "overrides": {"docx_mode": "manuscript"},
        },
    )
    assert res.status_code == 202, res.text
    job_id = res.json()["job_id"]
    job = _wait_job(client, slug, job_id)
    assert job["status"] == "done", job
    assert str(job.get("artifact_name") or "").endswith(".docx")
    dl = client.get(f"/api/projects/{slug}/compile/{job_id}/download")
    assert dl.status_code == 200
    assert (
        dl.headers["content-type"]
        == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert dl.content[:2] == b"PK"


def test_docx_override_rejects_unknown_values(
    cinder_crown_project, settings, monkeypatch
):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = cinder_crown_project["slug"]
    for payload in (
        {"docx_mode": "paperback"},
        {"docx_manuscript_font": "garamond"},
        {"docx_scene_break": "word"},
    ):
        res = client.post(
            f"/api/projects/{slug}/compile",
            json={"targets": ["docx"], "overrides": payload},
        )
        assert res.status_code == 400, res.text


def test_docx_project_defaults_migrate(project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = project["slug"]
    cfg = ProjectService(settings).get(slug)
    assert cfg["docx_mode"] == "manuscript"
    assert cfg["docx_manuscript_font"] == "times"
    assert cfg["docx_scene_break"] == "vellum"
    root = Path(cfg["path"])
    pj = root / "rq.project_config.json"
    data = __import__("json").loads(pj.read_text(encoding="utf-8"))
    data.pop("docx_mode", None)
    data.pop("docx_manuscript_font", None)
    data.pop("docx_scene_break", None)
    pj.write_text(__import__("json").dumps(data, indent=2) + "\n", encoding="utf-8")
    migrated = ProjectService(settings).get(slug)
    assert migrated["docx_mode"] == "manuscript"
    assert migrated["docx_manuscript_font"] == "times"
    assert migrated["docx_scene_break"] == "vellum"
