"""Open-time promotion of leftover in-scene break pills."""

from __future__ import annotations

import json

from app.config import Settings
from app.fs import lineage as lineage_fs
from app.fs.break_html import rewrite_none_to_spacer, split_on_structural_breaks
from app.fs.break_migrate import FLAG, migrate_scene_breaks
from app.fs.paths import PROJECT_CONFIG_NAME, resolve_project
from app.fs.scenes import SceneService
from app.fs.tree import BreakNode, SceneNode, find_scene_paths, load_manuscript_tree


def _first_scene(project: dict) -> tuple[str, str, str]:
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    chapter = section.children[0]  # type: ignore[union-attr]
    scene = chapter.children[0]  # type: ignore[union-attr]
    return slug, chapter.id, scene.id  # type: ignore[union-attr]


def _clear_flag(slug: str, settings: Settings) -> None:
    root = resolve_project(slug, settings)
    path = root / PROJECT_CONFIG_NAME
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg.pop(FLAG, None)
    path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")


def test_rewrite_none_to_spacer():
    html = '<p>A</p><hr data-rq-break="none" /><p>B</p>'
    assert 'data-rq-break="spacer"' in rewrite_none_to_spacer(html)
    slices = split_on_structural_breaks(html)
    assert len(slices) == 1
    assert 'data-rq-break="spacer"' in slices[0]["html"]


def test_page_break_stays_in_scene(project: dict, settings: Settings, user_id: str):
    html = '<p>Before</p><hr data-rq-break="page" /><p>After</p>'
    slices = split_on_structural_breaks(html)
    assert len(slices) == 1
    assert 'data-rq-break="page"' in slices[0]["html"]
    slug, _chapter_id, scene_id = _first_scene(project)
    SceneService(settings).checkpoint(
        user_id, slug, scene_id, body_html=html, title="Opening"
    )
    _clear_flag(slug, settings)
    migrate_scene_breaks(slug, user_id=user_id, settings=settings)
    tree = load_manuscript_tree(slug)
    chapter = tree.root.children[0].children[0]  # type: ignore[union-attr]
    scenes = [c for c in chapter.children if isinstance(c, SceneNode)]
    assert len(scenes) == 1
    doc = SceneService(settings).load(user_id, slug, scenes[0].id)
    assert 'data-rq-break="page"' in doc.body_html


def test_migrate_minor_split_and_spacer(
    project: dict, settings: Settings, user_id: str
):
    slug, chapter_id, scene_id = _first_scene(project)
    svc = SceneService(settings)
    svc.checkpoint(
        user_id,
        slug,
        scene_id,
        body_html=(
            '<p>Before</p><hr data-rq-break="minor" />'
            '<p>After</p><hr data-rq-break="none" /><p>Tail</p>'
        ),
        title="Opening",
    )
    _clear_flag(slug, settings)
    result = migrate_scene_breaks(slug, user_id=user_id, settings=settings)
    assert result["migrated"] is True
    assert find_scene_paths(slug, scene_id) is None

    tree = load_manuscript_tree(slug)
    chapter = tree.root.children[0].children[0]  # type: ignore[union-attr]
    scenes = [c for c in chapter.children if isinstance(c, SceneNode)]
    assert len(scenes) == 2
    first = svc.load(user_id, slug, scenes[0].id)
    second = svc.load(user_id, slug, scenes[1].id)
    assert "Before" in first.body_html
    assert "After" in second.body_html
    assert 'data-rq-break="spacer"' in second.body_html
    assert 'data-rq-break="none"' not in second.body_html
    assert 'data-rq-break="minor"' not in first.body_html

    records = lineage_fs.list_records(slug, settings=settings)
    assert records
    assert records[-1]["op"] == "split"
    assert records[-1].get("undoable") is False
    assert lineage_fs.resolved_scene_id(slug, scene_id, settings=settings) == scenes[0].id
    state = lineage_fs.undo_state(slug, settings=settings)
    assert state["can_undo"] is False

    again = migrate_scene_breaks(slug, user_id=user_id, settings=settings)
    assert again["migrated"] is False
    cfg = json.loads(
        (resolve_project(slug, settings) / PROJECT_CONFIG_NAME).read_text(
            encoding="utf-8"
        )
    )
    assert cfg[FLAG] is True
    del chapter_id


def test_migrate_legacy_major_inserts_binder_break(
    project: dict, settings: Settings, user_id: str
):
    slug, _chapter_id, scene_id = _first_scene(project)
    SceneService(settings).checkpoint(
        user_id,
        slug,
        scene_id,
        body_html='<p>Left</p><hr data-rq-break="major" /><p>Right</p>',
        title="Opening",
    )
    _clear_flag(slug, settings)
    migrate_scene_breaks(slug, user_id=user_id, settings=settings)
    tree = load_manuscript_tree(slug)
    chapter = tree.root.children[0].children[0]  # type: ignore[union-attr]
    kinds = [type(c).__name__ for c in chapter.children]
    assert kinds[:3] == ["SceneNode", "BreakNode", "SceneNode"]
    assert isinstance(chapter.children[1], BreakNode)


def test_migrate_strips_leading_trailing_breaks(
    project: dict, settings: Settings, user_id: str
):
    slug, _chapter_id, scene_id = _first_scene(project)
    SceneService(settings).checkpoint(
        user_id,
        slug,
        scene_id,
        body_html=(
            '<hr data-rq-break="minor" /><p>Only</p>'
            '<hr data-rq-break="minor" />'
        ),
        title="Opening",
    )
    _clear_flag(slug, settings)
    migrate_scene_breaks(slug, user_id=user_id, settings=settings)
    tree = load_manuscript_tree(slug)
    chapter = tree.root.children[0].children[0]  # type: ignore[union-attr]
    scenes = [c for c in chapter.children if isinstance(c, SceneNode)]
    assert len(scenes) == 1
    doc = SceneService(settings).load(user_id, slug, scenes[0].id)
    assert "Only" in doc.body_html
    assert "<hr" not in doc.body_html
