"""Lineage park, undo/redo, and scene cross-reference resolution."""

from __future__ import annotations

from app.config import Settings
from app.fs import lineage as lineage_fs
from app.fs.lineage import LineageStale
from app.fs.scene_operations import combine_scenes, split_scene
from app.fs.scenes import SceneService
from app.fs.tree import create_node, find_scene_paths, load_manuscript_tree


def _two_scenes(project: dict, settings: Settings) -> tuple[str, str, str, str]:
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    chapter = section.children[0]  # type: ignore[union-attr]
    scene_a = chapter.children[0]  # type: ignore[union-attr]
    chapter_path = f"manuscript/{section.id}/{chapter.id}"  # type: ignore[union-attr]
    created = create_node(
        slug,
        kind="scene",
        parent_relpath=chapter_path,
        after_id=scene_a.id,  # type: ignore[union-attr]
        title="Beta",
    )
    scene_b = created["node"]["id"]
    svc = SceneService(settings)
    svc.checkpoint(
        "local_admin",
        slug,
        scene_a.id,  # type: ignore[union-attr]
        body_html="<p>Alpha text</p>",
        title="Alpha",
    )
    svc.checkpoint(
        "local_admin", slug, scene_b, body_html="<p>Beta text</p>", title="Beta"
    )
    return slug, scene_a.id, scene_b, chapter.id  # type: ignore[union-attr, return-value]


def test_split_ref_resolves_to_first_scene(project: dict, settings: Settings):
    slug, scene_a, scene_b, _chapter = _two_scenes(project, settings)
    combined = combine_scenes(slug, scene_a, scene_b, settings=settings)
    combined_id = combined["created"][0]["id"]
    split = split_scene(
        slug,
        combined_id,
        before_html="<p>Alpha text</p>",
        after_html="<p>Beta text</p>",
        cut_pos=4,
        settings=settings,
    )
    first_id = split["created"][0]["id"]
    second_id = split["created"][1]["id"]
    assert lineage_fs.resolved_scene_id(slug, scene_a, settings=settings) == first_id
    assert lineage_fs.resolved_scene_id(slug, scene_b, settings=settings) == first_id
    assert lineage_fs.resolved_scene_id(slug, combined_id, settings=settings) == first_id
    assert lineage_fs.resolved_scene_id(slug, second_id, settings=settings) == second_id

    lineage_fs.undo_lineage(slug, settings=settings)
    assert lineage_fs.resolved_scene_id(slug, first_id, settings=settings) == combined_id
    assert lineage_fs.resolved_scene_id(slug, second_id, settings=settings) == combined_id
    assert find_scene_paths(slug, combined_id)
    assert find_scene_paths(slug, first_id) is None


def test_redo_stale_after_edit(project: dict, settings: Settings):
    slug, scene_a, scene_b, _chapter = _two_scenes(project, settings)
    combine_scenes(slug, scene_a, scene_b, settings=settings)
    undone = lineage_fs.undo_lineage(slug, settings=settings)
    assert undone["focus_id"] == scene_a
    SceneService(settings).checkpoint(
        "local_admin",
        slug,
        scene_a,
        body_html="<p>Edited after undo</p>",
        title="Alpha",
    )
    try:
        lineage_fs.redo_lineage(slug, settings=settings)
        raise AssertionError("expected LineageStale")
    except LineageStale:
        pass
    state = lineage_fs.undo_state(slug, settings=settings)
    assert state["can_redo"] is False
    assert find_scene_paths(slug, scene_a)


def test_rewrite_lineage_follows_first_output(project: dict, settings: Settings):
    slug, scene_a, scene_b, chapter_id = _two_scenes(project, settings)
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    chapter_path = f"manuscript/{section.id}/{chapter_id}"  # type: ignore[union-attr]
    out_a = create_node(
        slug,
        kind="scene",
        parent_relpath=chapter_path,
        after_id=scene_b,
        title="Out A",
    )["node"]["id"]
    out_b = create_node(
        slug,
        kind="scene",
        parent_relpath=chapter_path,
        after_id=out_a,
        title="Out B",
    )["node"]["id"]
    SceneService(settings).checkpoint(
        "local_admin", slug, out_a, body_html="<p>Out A</p>", title="Out A"
    )
    SceneService(settings).checkpoint(
        "local_admin", slug, out_b, body_html="<p>Out B</p>", title="Out B"
    )
    lineage_fs.record_operation(
        slug,
        op="rewrite",
        parent_relpath=chapter_path,
        order_index=0,
        input_ids=[scene_a, scene_b],
        output_ids=[out_a, out_b],
        settings=settings,
    )
    assert find_scene_paths(slug, scene_a) is None
    assert lineage_fs.resolved_scene_id(slug, scene_a, settings=settings) == out_a
    assert lineage_fs.resolved_scene_id(slug, scene_b, settings=settings) == out_a
