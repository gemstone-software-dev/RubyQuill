"""Rights & permissions folder: storage, notes, trash, backup, compile exclusion."""

from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.compile.profiles.book import render_html_book_zip
from app.compile.profiles.epub import render_epub
from app.config import Settings
from app.fs import rights as rights_fs
from app.fs import trash as trash_fs
from app.fs.backup_restore import backup_project
from app.fs.project import ProjectService
from app.main import app
from app.uuid7 import uuid7_str

_PDF = b"%PDF-1.4\n% fake license\n%%EOF\n"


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


def _new_project(client: TestClient, title: str) -> str:
    return client.post("/api/projects", json={"title": title}).json()["project"][
        "slug"
    ]


def _upload(client: TestClient, slug: str, name: str, data: bytes = _PDF, note=None):
    form = {"note": note} if note is not None else {}
    return client.post(
        f"/api/projects/{slug}/rights",
        files={"file": (name, data, "application/octet-stream")},
        data=form,
    )


def test_new_project_seeds_rights_dir(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = _new_project(client, "Rights Seed")
    assert (__import__("app.fs.paths", fromlist=["project_content_dir"]).project_content_dir(slug, settings) / "rights").is_dir()
    assert client.get(f"/api/projects/{slug}/rights").json() == {"files": []}


def test_upload_list_download_and_collision(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = _new_project(client, "Rights Upload")

    up = _upload(client, slug, "Cover Art License.pdf", note="Cover, J. Doe")
    assert up.status_code == 200
    item = up.json()["file"]
    assert item["name"] == "Cover_Art_License.pdf"
    assert item["path"] == "rights/Cover_Art_License.pdf"
    assert item["note"] == "Cover, J. Doe"

    again = _upload(client, slug, "Cover Art License.pdf")
    assert again.status_code == 200
    assert again.json()["file"]["name"] == "Cover_Art_License_1.pdf"
    assert again.json()["file"]["note"] == ""

    listed = client.get(f"/api/projects/{slug}/rights").json()["files"]
    assert [f["name"] for f in listed] == [
        "Cover_Art_License.pdf",
        "Cover_Art_License_1.pdf",
    ]

    inline = client.get(f"/api/projects/{slug}/rights/Cover_Art_License.pdf")
    assert inline.status_code == 200
    assert inline.content == _PDF
    assert inline.headers["content-type"].startswith("application/pdf")
    assert inline.headers["content-disposition"].startswith("inline")

    forced = client.get(
        f"/api/projects/{slug}/rights/Cover_Art_License.pdf?download=1"
    )
    assert forced.headers["content-disposition"].startswith("attachment")

    eml = _upload(client, slug, "thread.eml", b"From: a@example.com\n\nYes.\n")
    assert eml.status_code == 200
    served = client.get(f"/api/projects/{slug}/rights/thread.eml")
    assert served.headers["content-disposition"].startswith("attachment")
    assert served.headers["content-type"] == "application/octet-stream"


def test_rejects_bad_type_empty_and_oversize(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = _new_project(client, "Rights Reject")

    assert _upload(client, slug, "logo.svg", b"<svg/>").status_code == 400
    assert _upload(client, slug, "empty.pdf", b"").status_code == 400

    monkeypatch.setattr(rights_fs, "MAX_RIGHTS_BYTES", 8)
    big = _upload(client, slug, "big.pdf", b"x" * 9)
    assert big.status_code == 413
    assert client.get(f"/api/projects/{slug}/rights").json()["files"] == []


def test_html_upload_is_stored_as_zip(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = _new_project(client, "Rights Html")
    page = b"<html><body>License grant</body></html>\n"

    up = _upload(client, slug, "Font License.html", page, note="Desktop license page")
    assert up.status_code == 200
    item = up.json()["file"]
    assert item["name"] == "Font_License.zip"
    assert item["wrapped_from"] == "Font_License.html"
    assert item["note"] == "Desktop license page"

    again = _upload(client, slug, "Font License.htm", page)
    assert again.status_code == 200
    assert again.json()["file"]["name"] == "Font_License_1.zip"
    assert again.json()["file"]["wrapped_from"] == "Font_License.htm"

    xhtml = _upload(client, slug, "grant.xhtml", page)
    assert xhtml.status_code == 200
    assert xhtml.json()["file"]["name"] == "grant.zip"

    listed = client.get(f"/api/projects/{slug}/rights").json()["files"]
    assert [f["name"] for f in listed] == [
        "Font_License.zip",
        "Font_License_1.zip",
        "grant.zip",
    ]
    assert all("wrapped_from" not in f for f in listed)

    served = client.get(f"/api/projects/{slug}/rights/Font_License.zip")
    assert served.status_code == 200
    assert served.headers["content-disposition"].startswith("attachment")
    with zipfile.ZipFile(io.BytesIO(served.content)) as zf:
        assert zf.namelist() == ["Font_License.html"]
        assert zf.read("Font_License.html") == page

    root = __import__("app.fs.paths", fromlist=["project_content_dir"]).project_content_dir(slug, settings)
    assert not (root / "rights" / "Font_License.html").exists()
    (root / "rights" / "dropped.html").write_bytes(page)
    names = [f["name"] for f in client.get(f"/api/projects/{slug}/rights").json()["files"]]
    assert "dropped.html" not in names
    assert client.get(f"/api/projects/{slug}/rights/dropped.html").status_code == 404


def test_path_traversal_and_hidden_files(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = _new_project(client, "Rights Traverse")
    _upload(client, slug, "a.pdf", note="hello")

    for bad in ("..", "../rubyquill.json", "_notes.json"):
        try:
            rights_fs.resolve_rights_file(slug, bad, settings=settings)
        except (ValueError, FileNotFoundError):
            pass
        else:
            raise AssertionError(f"resolved {bad!r}")
    escaped = client.get(f"/api/projects/{slug}/rights/..%2Frubyquill.json")
    assert escaped.status_code in (400, 404)
    assert client.get(f"/api/projects/{slug}/rights/_notes.json").status_code == 404

    root = __import__("app.fs.paths", fromlist=["project_content_dir"]).project_content_dir(slug, settings)
    (root / "rights" / ".DS_Store").write_bytes(b"x")
    (root / "rights" / "dropped-in.pdf").write_bytes(_PDF)
    names = [f["name"] for f in client.get(f"/api/projects/{slug}/rights").json()["files"]]
    assert names == ["a.pdf", "dropped-in.pdf"]
    assert (root / "rights" / "_notes.json").is_file()


def test_note_set_clear_and_survives_trash(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = _new_project(client, "Rights Notes")
    root = __import__("app.fs.paths", fromlist=["project_content_dir"]).project_content_dir(slug, settings)
    _upload(client, slug, "font-eula.pdf")

    set_ = client.put(
        f"/api/projects/{slug}/rights/font-eula.pdf/note",
        json={"note": "  Commercial license, print + ebook  "},
    )
    assert set_.status_code == 200
    assert set_.json()["file"]["note"] == "Commercial license, print + ebook"

    cleared = client.put(
        f"/api/projects/{slug}/rights/font-eula.pdf/note", json={"note": ""}
    )
    assert cleared.json()["file"]["note"] == ""
    assert not (root / "rights" / "_notes.json").exists()

    client.put(
        f"/api/projects/{slug}/rights/font-eula.pdf/note", json={"note": "Keep me"}
    )
    deleted = client.delete(f"/api/projects/{slug}/rights/font-eula.pdf")
    assert deleted.status_code == 200
    item = deleted.json()["item"]
    assert item["trash_type"] == "rights"
    token = item["id"]
    assert client.get(f"/api/projects/{slug}/rights").json()["files"] == []
    assert (root / "_trash" / f"{token}.rights.json").is_file()
    assert (root / "_trash" / "rights" / f"{token}__font-eula.pdf").is_file()

    trash = client.get(f"/api/projects/{slug}/trash").json()["items"]
    hit = next(i for i in trash if i["id"] == token)
    assert hit["original_parent_title"] == "Rights & Permissions"

    restored = client.post(f"/api/projects/{slug}/trash/{token}/restore")
    assert restored.status_code == 200
    assert restored.json()["type"] == "rights"
    assert restored.json()["item"]["note"] == "Keep me"
    files = client.get(f"/api/projects/{slug}/rights").json()["files"]
    assert files[0]["name"] == "font-eula.pdf"
    assert files[0]["note"] == "Keep me"
    assert not any(i["id"] == token for i in trash_fs.list_trash(slug))

    client.delete(f"/api/projects/{slug}/rights/font-eula.pdf")
    emptied = client.delete(f"/api/projects/{slug}/trash?confirm=true")
    assert emptied.status_code == 200
    assert trash_fs.list_trash(slug) == []
    assert not (root / "_trash" / "rights").exists()


def test_restore_name_collision_keeps_both(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = _new_project(client, "Rights Collide")
    _upload(client, slug, "release.pdf", note="old")
    token = rights_fs.soft_delete_rights_file(slug, "release.pdf", settings=settings)[
        "id"
    ]
    rights_fs.save_rights_file(slug, "release.pdf", _PDF, settings=settings)
    restored = rights_fs.restore_rights_file(slug, token, settings=settings)
    assert restored["name"] == "release_1.pdf"
    assert restored["note"] == "old"
    names = {f["name"] for f in rights_fs.list_rights(slug, settings=settings)}
    assert names == {"release.pdf", "release_1.pdf"}


def test_backup_includes_rights(settings: Settings, monkeypatch) -> None:
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    slug = _new_project(client, "Rights Backup")
    _upload(client, slug, "permission.pdf", note="Epigraph permission")
    archive = backup_project(slug, settings=settings)
    with zipfile.ZipFile(archive) as zf:
        names = set(zf.namelist())
    assert any(n.endswith("rights/permission.pdf") for n in names)
    assert any(n.endswith("rights/_notes.json") for n in names)


def test_compile_never_includes_rights(
    cinder_crown_project, settings: Settings, monkeypatch
) -> None:
    _patch_settings(settings, monkeypatch)
    slug = cinder_crown_project["slug"]
    root = Path(ProjectService(settings).get(slug)["path"])
    rights_fs.save_rights_file(
        slug,
        "secret-license.pdf",
        _PDF,
        note="secret-note-text",
        settings=settings,
    )

    for render in (render_html_book_zip, render_epub):
        job_id = uuid7_str()
        (root / "_exports" / job_id).mkdir(parents=True, exist_ok=True)
        out = render(slug, job_id=job_id, settings=settings)
        with zipfile.ZipFile(out) as zf:
            for name in zf.namelist():
                assert "secret-license" not in name
                assert not name.startswith("rights/")
                body = zf.read(name)
                assert b"secret-license" not in body
                assert b"secret-note-text" not in body
