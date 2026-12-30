"""Cross-parent move, matter scenes, trash cascade / restore / empty."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.fs.tree import (
    create_node,
    find_scene_paths,
    load_manuscript_tree,
    load_matter_folder,
    move_node,
)
from app.fs import trash as trash_fs
from app.main import app


def test_matter_folder_seeded(project: dict, settings: Settings):
    slug = project["slug"]
    root = __import__("app.fs.paths", fromlist=["project_content_dir"]).project_content_dir(slug, settings)
    assert (root / "front_matter" / "default" / "_folder.json").is_file()
    assert (root / "back_matter" / "default" / "_folder.json").is_file()
    assert (root / "front_matter" / "variations" / "default" / "_folder.json").is_file()
    assert not (root / "front_matter" / "epub").exists()
    front = load_matter_folder(slug, "front_matter")
    assert front.type == "front_matter"
    # Nested Default role folder only (no freeform default scenes yet)
    assert len(front.children) == 1
    default = front.children[0]
    assert default.type == "front_matter_format"  # type: ignore[union-attr]
    assert default.title == "Default"  # type: ignore[union-attr]
    roles = {getattr(c, "epub_role", None) for c in default.children}  # type: ignore[union-attr]
    assert roles == {"title", "copyright", "dedication", "content_note"}


def test_create_and_find_matter_scene(project: dict):
    slug = project["slug"]
    created = create_node(
        slug,
        kind="scene",
        parent_relpath="front_matter/default",
        title="Dedication",
    )
    sid = created["node"]["id"]
    paths = find_scene_paths(slug, sid)
    assert paths is not None
    html, meta = paths
    assert html.is_file()
    assert "Dedication" in html.read_text(encoding="utf-8")
    front = load_matter_folder(slug, "front_matter")
    assert any(getattr(c, "id", None) == sid for c in front.children)


def test_epub_role_scenes_protected(project: dict):
    slug = project["slug"]
    front = load_matter_folder(slug, "front_matter")
    default = next(
        c for c in front.children if getattr(c, "type", None) == "front_matter_format"
    )
    role = default.children[0]  # type: ignore[union-attr]
    assert getattr(role, "epub_role", None)
    loc = find_scene_paths(slug, role.id)
    assert loc is not None
    try:
        create_node(
            slug,
            kind="scene",
            parent_relpath="front_matter/variations/default",
            title="Extra",
        )
        raise AssertionError("expected create under Default to fail")
    except ValueError as exc:
        assert "role" in str(exc).lower() or "format" in str(exc).lower()
    try:
        trash_fs.soft_delete_scene(slug, role.id)
        raise AssertionError("expected delete of role scene to fail")
    except ValueError as exc:
        assert "role" in str(exc).lower()
    # Role scene still findable
    assert find_scene_paths(slug, role.id) is not None


def test_move_chapter_across_sections(project: dict):
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    section_id = section.id
    chapter_id = section.children[0].id  # type: ignore[union-attr]

    other = create_node(
        slug, kind="section", parent_relpath="manuscript", title="Part Two"
    )
    other_id = other["node"]["id"]

    result = move_node(
        slug,
        kind="chapter",
        node_id=chapter_id,
        from_parent_relpath=f"manuscript/{section_id}",
        to_parent_relpath=f"manuscript/{other_id}",
    )
    assert chapter_id in result["to_parent_order"]
    assert chapter_id not in result["from_parent_order"]

    reloaded = load_manuscript_tree(slug)
    assert reloaded.root.children[0].children == []  # type: ignore[union-attr]
    assert reloaded.root.children[1].children[0].id == chapter_id  # type: ignore[union-attr]


def test_trash_scene_restore_and_empty(project: dict, settings: Settings):
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    scene_id = tree.root.children[0].children[0].children[0].id  # type: ignore[union-attr]

    trashed = trash_fs.soft_delete_scene(slug, scene_id)
    assert trashed["trashed"] is True
    assert find_scene_paths(slug, scene_id) is None

    items = trash_fs.list_trash(slug)
    assert any(i["id"] == scene_id and i["trash_type"] == "scene" for i in items)

    restored = trash_fs.restore_scene(slug, scene_id)
    assert restored["id"] == scene_id
    assert find_scene_paths(slug, scene_id) is not None

    trash_fs.soft_delete_scene(slug, scene_id)
    emptied = trash_fs.empty_trash(slug, confirm=True)
    assert emptied["removed"] >= 1
    assert trash_fs.list_trash(slug) == []
    assert not (__import__("app.fs.paths", fromlist=["project_content_dir"]).project_content_dir(slug, settings) / "_trash" / f"{scene_id}.scene.json").exists()


def test_trash_break_restore(project: dict, settings: Settings):
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    chapter = section.children[0]  # type: ignore[union-attr]
    scene = chapter.children[0]  # type: ignore[union-attr]
    chapter_path = f"manuscript/{section.id}/{chapter.id}"  # type: ignore[union-attr]
    br = create_node(
        slug,
        kind="break",
        parent_relpath=chapter_path,
        after_id=scene.id,  # type: ignore[union-attr]
    )
    break_id = br["node"]["id"]

    trashed = trash_fs.soft_delete_break(slug, break_id)
    assert trashed["trash_type"] == "break"
    assert trashed["trashed"] is True
    assert not (
        __import__("app.fs.paths", fromlist=["project_content_dir"]).project_content_dir(slug, settings) / chapter_path / f"{break_id}.json"
    ).exists()

    items = trash_fs.list_trash(slug)
    assert any(i["id"] == break_id and i["trash_type"] == "break" for i in items)

    restored = trash_fs.restore_break(slug, break_id)
    assert restored["id"] == break_id
    assert (
        __import__("app.fs.paths", fromlist=["project_content_dir"]).project_content_dir(slug, settings) / chapter_path / f"{break_id}.json"
    ).is_file()
    reloaded = load_manuscript_tree(slug)
    kids = reloaded.root.children[0].children[0].children  # type: ignore[union-attr]
    assert any(getattr(k, "id", None) == break_id for k in kids)


def test_cascade_delete_section_and_restore_recreates_parents(project: dict):
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section_id = tree.root.children[0].id
    scene_id = tree.root.children[0].children[0].children[0].id  # type: ignore[union-attr]
    chapter_title = tree.root.children[0].children[0].title  # type: ignore[union-attr]
    section_title = tree.root.children[0].title

    trash_fs.soft_delete_section(slug, section_id)
    reloaded = load_manuscript_tree(slug)
    assert reloaded.root.children == []
    assert find_scene_paths(slug, scene_id) is None

    restored = trash_fs.restore_scene(slug, scene_id)
    assert restored["id"] == scene_id
    again = load_manuscript_tree(slug)
    assert len(again.root.children) == 1
    assert again.root.children[0].title == section_title
    assert again.root.children[0].children[0].title == chapter_title  # type: ignore[union-attr]
    assert again.root.children[0].children[0].children[0].id == scene_id  # type: ignore[union-attr]


def test_api_binder_move_trash(settings: Settings, monkeypatch, project: dict):
    import test_api

    test_api._patch_settings(settings, monkeypatch)
    monkeypatch.setattr("app.fs.trash.get_settings", lambda: settings)

    client = TestClient(app)
    slug = project["slug"]

    opened = client.post(f"/api/projects/{slug}/open", json={})
    assert opened.status_code == 200
    body = opened.json()["tree"]
    assert "front_matter" in body
    assert "back_matter" in body
    tree = body["tree"]
    section = tree["children"][0]
    chapter = section["children"][0]
    scene = chapter["children"][0]

    matter = client.post(
        f"/api/projects/{slug}/tree/nodes",
        json={
            "kind": "scene",
            "parent_relpath": "front_matter/default",
            "title": "Epigraph",
        },
    )
    assert matter.status_code == 200

    other = client.post(
        f"/api/projects/{slug}/tree/nodes",
        json={"kind": "section", "parent_relpath": "manuscript", "title": "Part Two"},
    )
    other_id = other.json()["node"]["id"]
    moved = client.post(
        f"/api/projects/{slug}/tree/move",
        json={
            "kind": "chapter",
            "id": chapter["id"],
            "from_parent_relpath": f"manuscript/{section['id']}",
            "to_parent_relpath": f"manuscript/{other_id}",
        },
    )
    assert moved.status_code == 200

    deleted = client.post(
        f"/api/projects/{slug}/tree/delete",
        json={"kind": "scene", "id": scene["id"]},
    )
    assert deleted.status_code == 200

    trash = client.get(f"/api/projects/{slug}/trash")
    assert trash.status_code == 200
    assert any(i["id"] == scene["id"] for i in trash.json()["items"])

    restored = client.post(f"/api/projects/{slug}/trash/{scene['id']}/restore")
    assert restored.status_code == 200
    assert restored.json()["type"] == "scene"

    client.post(
        f"/api/projects/{slug}/tree/delete",
        json={"kind": "scene", "id": scene["id"]},
    )
    empty = client.delete(f"/api/projects/{slug}/trash?confirm=true")
    assert empty.status_code == 200
    assert client.get(f"/api/projects/{slug}/trash").json()["items"] == []
