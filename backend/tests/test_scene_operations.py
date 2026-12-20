"""Combine / split scenes."""

from __future__ import annotations

import json

from app.config import Settings
from app.fs import annotations as ann_fs
from app.fs import footnotes as fn_fs
from app.fs import lineage as lineage_fs
from app.fs import trash as trash_fs
from app.fs.scene_operations import combine_scenes, split_scene
from app.fs.scenes import SceneService
from app.fs.tree import BreakNode, SceneNode, create_node, find_scene_paths, load_manuscript_tree


def test_combine_footnote_rename_on_clash():
    a = (
        '<p>One<sup data-rq-fn-ref="1" class="rq-footnote">'
        '<a href="#fn-1" role="doc-noteref">[1]</a></sup></p>'
        '<div class="rq-footnotes" data-rq-footnotes="true">'
        '<aside id="fn-1" data-rq-fn-id="1" role="doc-footnote"><p>A note</p></aside>'
        "</div>"
    )
    b = (
        '<p>Two<sup data-rq-fn-ref="1" class="rq-footnote">'
        '<a href="#fn-1" role="doc-noteref">[1]</a></sup></p>'
        '<div class="rq-footnotes" data-rq-footnotes="true">'
        '<aside id="fn-1" data-rq-fn-id="1" role="doc-footnote"><p>B note</p></aside>'
        "</div>"
    )
    out = fn_fs.combine_footnote_bodies(a, b)
    assert 'data-rq-fn-ref="1"' in out
    assert "A note" in out
    assert "B note" in out
    # B's colliding id renamed away from 1
    assert out.count('data-rq-fn-id="1"') == 1
    assert 'data-rq-fn-id="2"' in out or 'data-rq-fn-ref="2"' in out


def test_partition_footnotes_duplicate_when_both_sides():
    before = (
        '<p>Left<sup data-rq-fn-ref="n1"><a href="#fn-n1">[n1]</a></sup></p>'
    )
    after = (
        '<p>Right<sup data-rq-fn-ref="n1"><a href="#fn-n1">[n1]</a></sup></p>'
    )
    # Simulate original container sitting only on before half from FE
    before_full = (
        before
        + '<div class="rq-footnotes" data-rq-footnotes="true">'
        + '<aside id="fn-n1" data-rq-fn-id="n1" role="doc-footnote"><p>Shared</p></aside>'
        + "</div>"
    )
    b_out, a_out = fn_fs.partition_footnotes_for_split(before_full, after)
    assert "Shared" in b_out and "Shared" in a_out


def test_combine_and_split_roundtrip(project: dict, settings: Settings):
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    chapter = section.children[0]  # type: ignore[union-attr]
    scene_a = chapter.children[0]  # type: ignore[union-attr]
    chapter_path = f"manuscript/{section.id}/{chapter.id}"  # type: ignore[union-attr]

    created_b = create_node(
        slug,
        kind="scene",
        parent_relpath=chapter_path,
        after_id=scene_a.id,  # type: ignore[union-attr]
        title="Scene B",
    )
    scene_b_id = created_b["node"]["id"]
    svc = SceneService(settings)
    user = "local_admin"
    svc.checkpoint(
        user,
        slug,
        scene_a.id,  # type: ignore[union-attr]
        body_html="<p>Alpha</p>",
        title="Alpha",
    )
    svc.checkpoint(
        user, slug, scene_b_id, body_html="<p>Beta</p>", title="Scene B"
    )

    # Annotation on A
    ann_fs.create_annotation(
        slug,
        scene_a.id,  # type: ignore[union-attr]
        body="note on A",
        from_pos=1,
        to_pos=5,
        quote="Alph",
        settings=settings,
    )

    result = combine_scenes(slug, scene_a.id, scene_b_id, settings=settings)  # type: ignore[union-attr]
    new_id = result["created"][0]["id"]
    assert find_scene_paths(slug, new_id)
    assert find_scene_paths(slug, scene_a.id) is None  # type: ignore[union-attr]
    assert find_scene_paths(slug, scene_b_id) is None

    doc = svc.load(user, slug, new_id)
    assert doc.title == "Alpha"
    assert "Alpha" in doc.body_html and "Beta" in doc.body_html
    assert "<hr" not in doc.body_html
    annos = ann_fs.list_for_scene(slug, new_id, settings=settings)
    assert any(a.get("body") == "note on A" for a in annos)

    # Split the combined scene
    before = "<p>Alpha</p>"
    after = "<p>Beta</p>"
    cut = 8
    split = split_scene(
        slug,
        new_id,
        before_html=before,
        after_html=after,
        cut_pos=cut,
        settings=settings,
    )
    id_b = split["created"][0]["id"]
    id_c = split["created"][1]["id"]
    assert split["created"][0]["title"] == "Alpha"
    assert split["created"][1]["title"] == "Alpha (cont)"
    assert find_scene_paths(slug, new_id) is None
    assert find_scene_paths(slug, id_b)
    assert find_scene_paths(slug, id_c)

    left = svc.load(user, slug, id_b)
    right = svc.load(user, slug, id_c)
    assert "Alpha" in left.body_html
    assert "Beta" in right.body_html
    trashed_ids = {item["id"] for item in trash_fs.list_trash(slug, settings=settings)}
    assert new_id not in trashed_ids
    records = lineage_fs.list_records(slug, settings=settings)
    assert records[-1]["op"] == "split"
    assert new_id in records[-1]["inputs"]


def test_major_split_inserts_break_and_undo_removes_it(
    project: dict, settings: Settings
):
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    chapter = section.children[0]  # type: ignore[union-attr]
    scene = chapter.children[0]  # type: ignore[union-attr]
    svc = SceneService(settings)
    svc.checkpoint(
        "local_admin",
        slug,
        scene.id,  # type: ignore[union-attr]
        body_html="<p>Left half</p><p>Right half</p>",
        title="Opening",
    )
    split = split_scene(
        slug,
        scene.id,  # type: ignore[union-attr]
        before_html="<p>Left half</p>",
        after_html="<p>Right half</p>",
        cut_pos=8,
        major_break=True,
        settings=settings,
    )
    tree = load_manuscript_tree(slug)
    chapter = tree.root.children[0].children[0]  # type: ignore[union-attr]
    kinds = [type(child).__name__ for child in chapter.children]
    assert kinds[:3] == ["SceneNode", "BreakNode", "SceneNode"]
    assert isinstance(chapter.children[1], BreakNode)
    assert split["breaks"][0] == chapter.children[1].id  # type: ignore[union-attr]
    assert isinstance(chapter.children[0], SceneNode)
    assert isinstance(chapter.children[2], SceneNode)

    undone = lineage_fs.undo_lineage(slug, settings=settings)
    assert undone["focus_id"] == scene.id  # type: ignore[union-attr]
    tree = load_manuscript_tree(slug)
    chapter = tree.root.children[0].children[0]  # type: ignore[union-attr]
    assert [type(child).__name__ for child in chapter.children] == ["SceneNode"]
    assert chapter.children[0].id == scene.id  # type: ignore[union-attr]

    lineage_fs.redo_lineage(slug, settings=settings)
    tree = load_manuscript_tree(slug)
    chapter = tree.root.children[0].children[0]  # type: ignore[union-attr]
    assert [type(child).__name__ for child in chapter.children][:3] == [
        "SceneNode",
        "BreakNode",
        "SceneNode",
    ]


def test_combine_rejects_break_between(project: dict, settings: Settings):
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    chapter = section.children[0]  # type: ignore[union-attr]
    scene_a = chapter.children[0]  # type: ignore[union-attr]
    chapter_path = f"manuscript/{section.id}/{chapter.id}"  # type: ignore[union-attr]

    br = create_node(
        slug, kind="break", parent_relpath=chapter_path, after_id=scene_a.id  # type: ignore[union-attr]
    )
    sc_b = create_node(
        slug,
        kind="scene",
        parent_relpath=chapter_path,
        after_id=br["node"]["id"],
        title="After break",
    )
    try:
        combine_scenes(
            slug, scene_a.id, sc_b["node"]["id"], settings=settings  # type: ignore[union-attr]
        )
        raise AssertionError("expected ValueError")
    except ValueError as exc:
        assert "adjacent" in str(exc).lower()


def test_combine_undo_restores_from_lineage(project: dict, settings: Settings):
    from app.fs import lineage as lineage_fs

    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    chapter = section.children[0]  # type: ignore[union-attr]
    scene_a = chapter.children[0]  # type: ignore[union-attr]
    chapter_path = f"manuscript/{section.id}/{chapter.id}"  # type: ignore[union-attr]
    sc_b = create_node(
        slug,
        kind="scene",
        parent_relpath=chapter_path,
        after_id=scene_a.id,  # type: ignore[union-attr]
        title="B",
    )
    svc = SceneService(settings)
    svc.checkpoint(
        "local_admin",
        slug,
        scene_a.id,  # type: ignore[union-attr]
        body_html="<p>A</p>",
        title="A",
    )
    svc.checkpoint(
        "local_admin",
        slug,
        sc_b["node"]["id"],
        body_html="<p>B</p>",
        title="B",
    )

    result = combine_scenes(
        slug, scene_a.id, sc_b["node"]["id"], settings=settings  # type: ignore[union-attr]
    )
    new_id = result["created"][0]["id"]
    trashed_ids = {item["id"] for item in trash_fs.list_trash(slug, settings=settings)}
    assert scene_a.id not in trashed_ids  # type: ignore[union-attr]
    assert sc_b["node"]["id"] not in trashed_ids
    undone = lineage_fs.undo_lineage(slug, settings=settings)
    assert undone["focus_id"] == scene_a.id  # type: ignore[union-attr]
    assert find_scene_paths(slug, scene_a.id)  # type: ignore[union-attr]
    assert find_scene_paths(slug, sc_b["node"]["id"])
    assert find_scene_paths(slug, new_id) is None
    redone = lineage_fs.redo_lineage(slug, settings=settings)
    assert redone["focus_id"] == new_id
    assert find_scene_paths(slug, new_id)
    assert find_scene_paths(slug, scene_a.id) is None  # type: ignore[union-attr]
