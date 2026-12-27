"""DOCX compile: manuscript and book-import modes, job API, overrides."""

from __future__ import annotations

import sys
import time
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from fastapi.testclient import TestClient

from app.compile.generator import compile_generator
from app.compile.profiles.docx import render_docx
from app.config import Settings
from app.demo.cinder_crown import AUTHOR, BOOK_SUBTITLE, MANUSCRIPT_CONTACT, TITLE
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


def _first_scene(slug: str) -> SceneNode:
    tree = load_manuscript_tree(slug)
    for section in tree.root.children:
        if not isinstance(section, FolderNode):
            continue
        for chapter in section.children:
            if not isinstance(chapter, FolderNode):
                continue
            for child in chapter.children:
                if isinstance(child, SceneNode):
                    return child
    raise AssertionError("no scene in fixture")


def _first_scene_path(slug: str, settings: Settings) -> Path:
    return Path(_first_scene(slug).path)


def _hyperlink_labels(document: ET.Element) -> list[str]:
    return [
        "".join(node.text or "" for node in link.findall(".//w:t", W_NS))
        for link in document.findall(".//w:hyperlink", W_NS)
    ]


def _demo_contact_lines() -> list[str]:
    return [
        MANUSCRIPT_CONTACT["manuscript_legal_name"],
        MANUSCRIPT_CONTACT["manuscript_pronouns"],
        *MANUSCRIPT_CONTACT["manuscript_address"].splitlines(),
        MANUSCRIPT_CONTACT["manuscript_phone"],
        MANUSCRIPT_CONTACT["manuscript_email"],
        MANUSCRIPT_CONTACT["manuscript_affiliations"],
    ]


def _authored_footnotes(footnotes: ET.Element) -> list[ET.Element]:
    return [
        node
        for node in footnotes.findall("w:footnote", W_NS)
        if node.get(f"{{{W_NS['w']}}}id") not in {None, "-1", "0"}
    ]


def _child_after(parent: ET.Element, node: ET.Element) -> ET.Element | None:
    children = list(parent)
    try:
        index = children.index(node)
    except ValueError:
        return None
    if index + 1 >= len(children):
        return None
    return children[index + 1]


def _assert_repeated_footnote_noteref(
    parts: dict[str, bytes], document: ET.Element
) -> None:
    footnotes = _xml(parts, "word/footnotes.xml")
    authored = _authored_footnotes(footnotes)
    assert len(authored) == 4
    note_texts = [
        "".join(node.text or "" for node in note.findall(".//w:t", W_NS)).strip()
        for note in authored
    ]
    assert all(note_texts)
    refs = document.findall(".//w:footnoteReference", W_NS)
    ref_ids = [ref.get(f"{{{W_NS['w']}}}id") for ref in refs]
    assert ref_ids == ["1", "2", "3", "4"]
    instrs = [
        (node.text or "").strip()
        for node in document.findall(".//w:instrText", W_NS)
        if "NOTEREF" in (node.text or "")
    ]
    assert len(instrs) == 1
    assert instrs[0].startswith("NOTEREF ")
    assert r"\h" in instrs[0]
    assert r"\f" in instrs[0]
    bookmark = instrs[0].split()[1]
    starts = [
        (para, node)
        for para in document.findall(".//w:p", W_NS)
        for node in list(para)
        if node.tag == f"{{{W_NS['w']}}}bookmarkStart"
        and node.get(f"{{{W_NS['w']}}}name") == bookmark
    ]
    assert len(starts) == 1
    para, start = starts[0]
    book_id = start.get(f"{{{W_NS['w']}}}id")
    following = _child_after(para, start)
    assert following is not None
    ref = following.find("./w:footnoteReference", W_NS)
    assert ref is not None
    assert ref.get(f"{{{W_NS['w']}}}id") == "1"
    end = _child_after(para, following)
    assert end is not None
    assert end.tag == f"{{{W_NS['w']}}}bookmarkEnd"
    assert end.get(f"{{{W_NS['w']}}}id") == book_id
    instr_node = next(
        node
        for node in document.findall(".//w:instrText", W_NS)
        if "NOTEREF" in (node.text or "")
    )
    field_para = next(
        para
        for para in document.findall(".//w:p", W_NS)
        if instr_node in list(para.iter())
    )
    field_run = next(
        child for child in list(field_para) if instr_node in list(child)
    )
    cached_run = _child_after(field_para, field_run)
    assert cached_run is not None
    cached_text = "".join(node.text or "" for node in cached_run.findall("./w:t", W_NS))
    assert cached_text == "1"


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
        + '<p data-rq-style="ledger_note">A ledger note in Courier Prime.</p>\n'
        + "<ul>\n<li>\n<p>Pretty list item stays on one line.</p>\n</li>\n</ul>\n"
        + "<ol>\n<li>\n<p>First ordered list item A.</p>\n</li>\n"
        + "<li>\n<p>First ordered list item B.</p>\n</li>\n</ol>\n"
        + "<p>Between ordered lists.</p>\n"
        + "<ol>\n<li>\n<p>Second ordered list starts again.</p>\n</li>\n</ol>\n"
        + '<ol start="4">\n<li>\n<p>Ordered list starts at four.</p>\n</li>\n</ol>\n'
        + '<p>See <a data-rq-xref="anchor" data-rq-target="docx_anchor" '
        + 'data-rq-format="label">docx_anchor</a>.</p>\n'
        + '<p><span data-rq-anchor="docx_anchor" id="rq-docx_anchor"></span>'
        + "Anchor target sentence.</p>\n",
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
    app_xml = parts["docProps/app.xml"].decode("utf-8")
    assert f"<Application>{compile_generator()}</Application>" in app_xml
    assert not any(name.startswith("word/fonts") for name in parts)
    document = _xml(parts, "word/document.xml")
    styles = parts["word/styles.xml"].decode("utf-8")
    text = _texts(document)
    assert TITLE in text
    assert BOOK_SUBTITLE in text
    assert AUTHOR in text
    assert "Word count:" in text
    body_paras = document.findall("./w:body/w:p", W_NS)
    contact = _demo_contact_lines()
    title_paras = [
        "".join(node.text or "" for node in para.findall(".//w:t", W_NS))
        for para in body_paras[: len(contact) + 2]
    ]
    assert title_paras[: len(contact)] == contact
    assert title_paras[len(contact)] == TITLE
    assert title_paras[len(contact) + 1] == BOOK_SUBTITLE
    assert "Courier Place" not in text
    subtitle_before = body_paras[len(contact) + 1].find("./w:pPr/w:spacing", W_NS)
    assert subtitle_before is not None
    assert int(subtitle_before.get(f"{{{W_NS['w']}}}before") or "0") > 0
    assert "Pretty list item stays on one line." in text
    list_paras = []
    for para in body_paras:
        style = para.find("./w:pPr/w:pStyle", W_NS)
        if style is None:
            continue
        if style.get(f"{{{W_NS['w']}}}val") in {"ListBullet", "ListNumber"}:
            list_paras.append(para)
    pretty = [
        para
        for para in list_paras
        if "Pretty list item stays on one line."
        in "".join(node.text or "" for node in para.findall(".//w:t", W_NS))
    ]
    assert pretty
    assert pretty[0].find(".//w:br", W_NS) is None
    numbering = _xml(parts, "word/numbering.xml")
    ordered = {
        "".join(node.text or "" for node in para.findall(".//w:t", W_NS)): para
        for para in list_paras
        if para.find("./w:pPr/w:pStyle", W_NS) is not None
        and para.find("./w:pPr/w:pStyle", W_NS).get(f"{{{W_NS['w']}}}val")
        == "ListNumber"
    }
    first_a = ordered["First ordered list item A."]
    first_b = ordered["First ordered list item B."]
    second = ordered["Second ordered list starts again."]
    started = ordered["Ordered list starts at four."]

    def _num_id(para: ET.Element) -> str:
        node = para.find("./w:pPr/w:numPr/w:numId", W_NS)
        assert node is not None
        return str(node.get(f"{{{W_NS['w']}}}val"))

    def _start_override(num_id: str) -> str:
        for num in numbering.findall("w:num", W_NS):
            if num.get(f"{{{W_NS['w']}}}numId") != num_id:
                continue
            start = num.find("./w:lvlOverride/w:startOverride", W_NS)
            assert start is not None
            return str(start.get(f"{{{W_NS['w']}}}val"))
        raise AssertionError(f"missing numbering {num_id}")

    assert _num_id(first_a) == _num_id(first_b)
    assert _num_id(first_a) != _num_id(second)
    assert _num_id(second) != _num_id(started)
    assert _start_override(_num_id(first_a)) == "1"
    assert _start_override(_num_id(second)) == "1"
    assert _start_override(_num_id(started)) == "4"
    hyperlink_labels = _hyperlink_labels(document)
    assert any(label.startswith("Chapter ") for label in hyperlink_labels)
    assert "docx_anchor" not in hyperlink_labels
    assert _first_scene(slug).title not in hyperlink_labels
    assert ", page " in text
    assert "PAGEREF" in parts["word/document.xml"].decode("utf-8")
    assert "#" in text
    assert "***" not in text
    styles_used = _style_vals(document)
    assert "Heading1" in styles_used or "ChapterTitle" in styles_used
    assert "LedgerNote" in styles_used or "Ledger Note" in styles
    assert "Times New Roman" in styles
    assert "Courier New" in styles
    assert "w:footnoteReference" in parts["word/document.xml"].decode("utf-8")
    footnotes_xml = parts["word/footnotes.xml"].decode("utf-8")
    assert "FootnoteText" in styles
    assert "FootnoteReference" in styles
    assert "superscript" in styles
    assert "w:footnoteRef" in footnotes_xml
    footnotes = _xml(parts, "word/footnotes.xml")
    note = _authored_footnotes(footnotes)[0]
    note_text = "".join(t.text or "" for t in note.findall(".//w:t", W_NS))
    assert note_text.startswith(" ")
    assert note.find(".//w:footnoteRef", W_NS) is not None
    ref_run = document.find(".//w:r[w:footnoteReference]", W_NS)
    assert ref_run is not None
    ref_style = ref_run.find("./w:rPr/w:rStyle", W_NS)
    assert ref_style is not None
    assert ref_style.get(f"{{{W_NS['w']}}}val") == "FootnoteReference"
    _assert_repeated_footnote_noteref(parts, document)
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


def test_docx_manuscript_contact_lines(cinder_crown_project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    ProjectService(settings).update(
        slug,
        {
            "docx_mode": "manuscript",
            "manuscript_legal_name": "Jane Q. Writer",
            "manuscript_pronouns": "she/her",
            "manuscript_address": "12 Courier Place\nPica's Font, NY 12012",
            "manuscript_phone": "212-555-0100",
            "manuscript_email": "jane@example.com",
            "manuscript_affiliations": "",
        },
    )
    path = render_docx(slug, job_id="docx-contact", settings=settings)
    parts = _unzip_docx(path)
    document = _xml(parts, "word/document.xml")
    body_paras = document.findall("./w:body/w:p", W_NS)
    lines = [
        "".join(node.text or "" for node in para.findall(".//w:t", W_NS))
        for para in body_paras
    ]
    assert lines[:6] == [
        "Jane Q. Writer",
        "she/her",
        "12 Courier Place",
        "Pica's Font, NY 12012",
        "212-555-0100",
        "jane@example.com",
    ]
    assert lines[6] == TITLE
    assert "Active member" not in "".join(lines)
    first = body_paras[0]
    jc = first.find("./w:pPr/w:jc", W_NS)
    assert jc is None or jc.get(f"{{{W_NS['w']}}}val") == "left"
    spacing = first.find("./w:pPr/w:spacing", W_NS)
    assert spacing is not None
    assert spacing.get(f"{{{W_NS['w']}}}line") == "240"
    override_path = render_docx(
        slug,
        job_id="docx-contact-override",
        settings=settings,
        config_override={"manuscript_legal_name": "Override Name"},
    )
    override_doc = _xml(_unzip_docx(override_path), "word/document.xml")
    override_first = "".join(
        node.text or ""
        for node in override_doc.findall("./w:body/w:p", W_NS)[0].findall(
            ".//w:t", W_NS
        )
    )
    assert override_first == "Override Name"


def test_docx_book_import_omits_contact_lines(
    cinder_crown_project, settings, monkeypatch
):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    ProjectService(settings).update(
        slug,
        {
            "docx_mode": "book_import",
            "manuscript_legal_name": "Jane Q. Writer",
            "manuscript_email": "jane@example.com",
        },
    )
    path = render_docx(slug, job_id="docx-import-contact", settings=settings)
    text = _texts(_xml(_unzip_docx(path), "word/document.xml"))
    assert "Jane Q. Writer" not in text
    assert "jane@example.com" not in text


def test_docx_footnote_xrefs_resolve(cinder_crown_project, settings, monkeypatch):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    ProjectService(settings).update(slug, {"docx_mode": "manuscript"})
    path = render_docx(slug, job_id="docx-fn-xref", settings=settings)
    parts = _unzip_docx(path)
    footnotes_raw = parts["word/footnotes.xml"].decode("utf-8")
    footnotes = _xml(parts, "word/footnotes.xml")
    labels = _hyperlink_labels(footnotes)
    assert any(label.startswith("Chapter ") for label in labels)
    assert "jaw-scar" not in _texts(footnotes)
    assert footnotes_raw.count("PAGEREF") == 2
    assert "PAGEREF rq_jaw_scar" in footnotes_raw
    document_raw = parts["word/document.xml"].decode("utf-8")
    assert 'w:name="rq_jaw_scar"' in document_raw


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
    assert "Pretty list item stays on one line." in text
    pretty_import = [
        para
        for para in document.findall(".//w:p", W_NS)
        if "Pretty list item stays on one line."
        in "".join(node.text or "" for node in para.findall(".//w:t", W_NS))
    ]
    assert pretty_import
    assert pretty_import[0].find(".//w:br", W_NS) is None
    assert any(label.startswith("Chapter ") for label in _hyperlink_labels(document))
    assert _first_scene(slug).title not in _hyperlink_labels(document)
    assert "PAGEREF" not in parts["word/document.xml"].decode("utf-8")
    assert "w:footnoteReference" in parts["word/document.xml"].decode("utf-8")
    _assert_repeated_footnote_noteref(parts, document)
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
    assert isinstance(job.get("warnings"), list)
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
        {"docx_embed_fonts": "yes"},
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
    assert cfg["docx_embed_fonts"] is False
    assert cfg["manuscript_legal_name"] == ""
    assert cfg["manuscript_address"] == ""
    assert cfg["manuscript_phone"] == ""
    assert cfg["manuscript_email"] == ""
    assert cfg["manuscript_pronouns"] == ""
    assert cfg["manuscript_affiliations"] == ""
    root = Path(cfg["path"])
    pj = root / "rq.project_config.json"
    data = __import__("json").loads(pj.read_text(encoding="utf-8"))
    data.pop("docx_mode", None)
    data.pop("docx_manuscript_font", None)
    data.pop("docx_scene_break", None)
    data.pop("docx_embed_fonts", None)
    data.pop("manuscript_legal_name", None)
    data.pop("manuscript_address", None)
    data.pop("manuscript_phone", None)
    data.pop("manuscript_email", None)
    data.pop("manuscript_pronouns", None)
    data.pop("manuscript_affiliations", None)
    pj.write_text(__import__("json").dumps(data, indent=2) + "\n", encoding="utf-8")
    migrated = ProjectService(settings).get(slug)
    assert migrated["docx_mode"] == "manuscript"
    assert migrated["docx_manuscript_font"] == "times"
    assert migrated["docx_scene_break"] == "vellum"
    assert migrated["docx_embed_fonts"] is False
    assert migrated["manuscript_legal_name"] == ""
    assert migrated["manuscript_address"] == ""
    assert migrated["manuscript_phone"] == ""
    assert migrated["manuscript_email"] == ""
    assert migrated["manuscript_pronouns"] == ""
    assert migrated["manuscript_affiliations"] == ""


def _embedded_families(parts: dict[str, bytes]) -> set[str]:
    table = _xml(parts, "word/fontTable.xml")
    found: set[str] = set()
    for node in table.findall("w:font", W_NS):
        name = node.get(f"{{{W_NS['w']}}}name") or ""
        if node.find("w:embedRegular", W_NS) is not None and name:
            found.add(name)
    return found


def _deobfuscate_first_font(parts: dict[str, bytes]) -> bytes:
    from app.compile.docx_fonts import obfuscate_font

    table = parts["word/fontTable.xml"].decode("utf-8")
    fonts = [name for name in parts if name.startswith("word/fonts/")]
    assert fonts
    key_marker = 'w:fontKey="'
    start = table.find(key_marker)
    assert start >= 0
    start += len(key_marker)
    end = table.find('"', start)
    key = table[start:end]
    blob = parts[sorted(fonts)[0]]
    restored = obfuscate_font(blob, key)
    assert restored[:4] in {b"\x00\x01\x00\x00", b"OTTO", b"true"}
    return restored


def test_docx_manuscript_embed_user_style_font(
    cinder_crown_project, settings, monkeypatch
):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    _add_user_style(slug, settings)
    ProjectService(settings).update(
        slug,
        {
            "docx_mode": "manuscript",
            "docx_manuscript_font": "times",
            "docx_embed_fonts": True,
        },
    )
    path = render_docx(slug, job_id="docx-ms-embed", settings=settings)
    parts = _unzip_docx(path)
    assert any(name.startswith("word/fonts/") for name in parts)
    embedded = _embedded_families(parts)
    assert "Courier Prime" in embedded
    assert "Times New Roman" not in embedded
    assert "Courier New" not in embedded
    settings_xml = parts["word/settings.xml"].decode("utf-8")
    assert "embedTrueTypeFonts" in settings_xml
    _deobfuscate_first_font(parts)


def test_docx_book_import_embed_style_fonts(
    cinder_crown_project, settings, monkeypatch
):
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    _add_user_style(slug, settings)
    ProjectService(settings).update(
        slug,
        {
            "docx_mode": "book_import",
            "docx_embed_fonts": True,
        },
    )
    path = render_docx(slug, job_id="docx-import-embed", settings=settings)
    parts = _unzip_docx(path)
    assert any(name.startswith("word/fonts/") for name in parts)
    embedded = _embedded_families(parts)
    assert "Source Serif 4" in embedded
    _deobfuscate_first_font(parts)
