"""Ops WAL intent/confirm and crash recovery."""

from __future__ import annotations

from app.config import Settings
from app.fs.ops_wal import (
    append_intent,
    list_incomplete_intents,
    read_ops_entries,
    recover_ops,
    run_ops_tx,
)
from app.fs.tree import create_node, load_manuscript_tree, move_node
from app.fs import trash as trash_fs
from app.uuid7 import uuid7_str


def test_run_ops_tx_writes_intent_and_confirm(project: dict):
    slug = project["slug"]

    def work() -> str:
        return "ok"

    assert run_ops_tx(slug, "empty_trash", {}, work) == "ok"
    entries = read_ops_entries(slug)
    assert any(e.get("type") == "intent" and e.get("op") == "empty_trash" for e in entries)
    assert any(e.get("type") == "confirm" for e in entries)
    assert list_incomplete_intents(slug) == []


def test_create_node_journals_preallocated_id(project: dict):
    slug = project["slug"]
    before = len(read_ops_entries(slug))
    res = create_node(
        slug, kind="section", parent_relpath="manuscript", title="Part Ops"
    )
    entries = read_ops_entries(slug)[before:]
    intent = next(e for e in entries if e.get("type") == "intent")
    assert intent["op"] == "create_node"
    assert intent["args"]["new_id"] == res["node"]["id"]
    assert any(e.get("type") == "confirm" and e.get("op_id") == intent["op_id"] for e in entries)


def test_recover_incomplete_soft_delete_scene(project: dict, settings: Settings):
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    scene_id = tree.root.children[0].children[0].children[0].id  # type: ignore[union-attr]

    # Simulate crash: intent recorded, work not finished
    op_id = uuid7_str()
    append_intent(
        slug,
        op_id=op_id,
        op="soft_delete_scene",
        args={"scene_id": scene_id},
        user_id="local_admin",
        settings=settings,
    )
    assert list_incomplete_intents(slug, settings=settings)

    results = recover_ops(slug, user_id="local_admin", settings=settings)
    assert results and results[0]["status"] == "confirm"
    assert list_incomplete_intents(slug, settings=settings) == []
    items = trash_fs.list_trash(slug, settings=settings)
    assert any(i["id"] == scene_id for i in items)


def test_recover_incomplete_move(project: dict, settings: Settings):
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section_id = tree.root.children[0].id
    chapter_id = tree.root.children[0].children[0].id  # type: ignore[union-attr]
    other = create_node(
        slug, kind="section", parent_relpath="manuscript", title="Part B", _ops=False
    )
    other_id = other["node"]["id"]

    op_id = uuid7_str()
    append_intent(
        slug,
        op_id=op_id,
        op="move_node",
        args={
            "kind": "chapter",
            "id": chapter_id,
            "from_parent_relpath": f"manuscript/{section_id}",
            "to_parent_relpath": f"manuscript/{other_id}",
            "after_id": None,
        },
        user_id="local_admin",
        settings=settings,
    )
    recover_ops(slug, user_id="local_admin", settings=settings)
    reloaded = load_manuscript_tree(slug)
    assert reloaded.root.children[0].children == []  # type: ignore[union-attr]
    assert reloaded.root.children[1].children[0].id == chapter_id  # type: ignore[union-attr]


def test_recover_create_after_partial(project: dict, settings: Settings):
    slug = project["slug"]
    new_id = uuid7_str()
    op_id = uuid7_str()
    append_intent(
        slug,
        op_id=op_id,
        op="create_node",
        args={
            "kind": "section",
            "parent_relpath": "manuscript",
            "after_id": None,
            "new_id": new_id,
            "title": "Recovered Section",
        },
        user_id="local_admin",
        settings=settings,
    )
    recover_ops(slug, user_id="local_admin", settings=settings)
    tree = load_manuscript_tree(slug)
    assert any(c.id == new_id for c in tree.root.children)


def test_recover_restore_scene(project: dict, settings: Settings):
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    scene_id = tree.root.children[0].children[0].children[0].id  # type: ignore[union-attr]
    trash_fs.soft_delete_scene(slug, scene_id, settings=settings)

    op_id = uuid7_str()
    append_intent(
        slug,
        op_id=op_id,
        op="restore_scene",
        args={"scene_id": scene_id},
        user_id="local_admin",
        settings=settings,
    )
    recover_ops(slug, user_id="local_admin", settings=settings)
    tree2 = load_manuscript_tree(slug)
    assert tree2.root.children[0].children[0].children[0].id == scene_id  # type: ignore[union-attr]


def test_cascade_delete_uses_single_outer_intent(project: dict):
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section_id = tree.root.children[0].id
    before = len(read_ops_entries(slug))
    trash_fs.soft_delete_section(slug, section_id)
    entries = read_ops_entries(slug)[before:]
    intents = [e for e in entries if e.get("type") == "intent"]
    assert len(intents) == 1
    assert intents[0]["op"] == "soft_delete_section"
    assert any(e.get("type") == "confirm" for e in entries)
