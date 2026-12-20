"""Chapter Edit stitch, write-back, discard, and crash resume."""

from __future__ import annotations

from app.config import Settings
from app.fs import annotations as ann_fs
from app.fs import lineage as lineage_fs
from app.fs import trash as trash_fs
from app.fs.chapter_edit import (
    checkpoint_chapter_edit,
    commit_chapter_edit,
    discard_chapter_edit,
    enter_chapter_edit,
    resume_chapter_edit,
)
from app.fs.scenes import SceneService
from app.fs.tree import create_node, find_scene_paths, load_manuscript_tree


def _chapter_with_two_scenes(
    project: dict, settings: Settings, user_id: str
) -> tuple[str, str, str, str]:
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
        settings=settings,
    )
    scene_b = created["node"]["id"]
    svc = SceneService(settings)
    svc.checkpoint(
        user_id, slug, scene_a.id, body_html="<p>Alpha text</p>", title="Alpha"  # type: ignore[union-attr]
    )
    svc.checkpoint(
        user_id, slug, scene_b, body_html="<p>Beta text</p>", title="Beta"
    )
    return slug, chapter.id, scene_a.id, scene_b  # type: ignore[union-attr]


def test_enter_stitches_divider_and_discard_leaves_scenes(
    project: dict, settings: Settings, user_id: str
):
    slug, chapter_id, scene_a, scene_b = _chapter_with_two_scenes(
        project, settings, user_id
    )
    before_a = SceneService(settings).load(user_id, slug, scene_a).body_html
    payload = enter_chapter_edit(slug, chapter_id, settings=settings)
    assert "rq-scene-divider" in payload["body_html"]
    assert "Alpha text" in payload["body_html"]
    assert "Beta text" in payload["body_html"]
    assert payload["first_scene_id"] == scene_a
    assert SceneService(settings).load(user_id, slug, scene_a).body_html == before_a

    discard_chapter_edit(slug, chapter_id, settings=settings)
    assert resume_chapter_edit(slug, settings=settings) is None
    assert find_scene_paths(slug, scene_a)
    assert find_scene_paths(slug, scene_b)
    assert "Alpha text" in SceneService(settings).load(user_id, slug, scene_a).body_html


def test_inplace_commit_keeps_ids(
    project: dict, settings: Settings, user_id: str
):
    slug, chapter_id, scene_a, scene_b = _chapter_with_two_scenes(
        project, settings, user_id
    )
    payload = enter_chapter_edit(slug, chapter_id, settings=settings)
    html = payload["body_html"].replace("Alpha text", "Alpha edited")
    result = commit_chapter_edit(
        slug, chapter_id, body_html=html, annotations=[], settings=settings
    )
    assert result["structural"] is False
    assert find_scene_paths(slug, scene_a)
    assert find_scene_paths(slug, scene_b)
    assert "Alpha edited" in SceneService(settings).load(user_id, slug, scene_a).body_html
    assert resume_chapter_edit(slug, settings=settings) is None


def test_commit_split_and_merge(
    project: dict, settings: Settings, user_id: str
):
    slug, chapter_id, scene_a, scene_b = _chapter_with_two_scenes(
        project, settings, user_id
    )
    payload = enter_chapter_edit(slug, chapter_id, settings=settings)
    split_html = payload["body_html"].replace(
        "<p>Alpha text</p>",
        '<p>Alpha one</p><div class="rq-scene-divider" data-rq-prev-scene=""'
        ' data-rq-next-scene="" data-rq-next-title="" data-rq-break-kind="normal"'
        ' data-rq-major-break-id=""><hr data-rq-break="minor" /></div>'
        "<p>Alpha two</p>",
    )
    split = commit_chapter_edit(
        slug, chapter_id, body_html=split_html, annotations=[], settings=settings
    )
    assert split["structural"] is True
    assert find_scene_paths(slug, scene_a) is None
    records = lineage_fs.list_records(slug, settings=settings)
    assert records[-1]["op"] == "rewrite"
    live = [
        c.id
        for c in load_manuscript_tree(slug).root.children[0].children[0].children  # type: ignore[union-attr]
        if getattr(c, "path", "").endswith(".html")
        or hasattr(c, "word_count")
    ]
    assert len(live) == 3

    payload = enter_chapter_edit(slug, chapter_id, settings=settings)
    merged_html = payload["body_html"]
    # Drop the first divider to merge the first two slices.
    start = merged_html.find('<div class="rq-scene-divider"')
    end = merged_html.find("</div>", start) + len("</div>")
    merged_html = merged_html[:start] + merged_html[end:]
    merge = commit_chapter_edit(
        slug, chapter_id, body_html=merged_html, annotations=[], settings=settings
    )
    assert merge["structural"] is True
    remaining = [
        c
        for c in load_manuscript_tree(slug).root.children[0].children[0].children  # type: ignore[union-attr]
        if hasattr(c, "word_count")
    ]
    assert len(remaining) == 2
    trashed_ids = {item["id"] for item in trash_fs.list_trash(slug, settings=settings)}
    assert scene_a not in trashed_ids
    del scene_b


def test_mixed_rewrite_merge_then_split(
    project: dict, settings: Settings, user_id: str
):
    slug, chapter_id, scene_a, scene_b = _chapter_with_two_scenes(
        project, settings, user_id
    )
    payload = enter_chapter_edit(slug, chapter_id, settings=settings)
    html = payload["body_html"]
    start = html.find('<div class="rq-scene-divider"')
    end = html.find("</div>", start) + len("</div>")
    merged = html[:start] + html[end:]
    mixed = merged.replace(
        "<p>Beta text</p>",
        '<div class="rq-scene-divider" data-rq-prev-scene=""'
        ' data-rq-next-scene="" data-rq-next-title="" data-rq-break-kind="normal"'
        ' data-rq-major-break-id=""><hr data-rq-break="minor" /></div>'
        "<p>Beta text</p>",
    )
    result = commit_chapter_edit(
        slug, chapter_id, body_html=mixed, annotations=[], settings=settings
    )
    assert result["structural"] is True
    assert find_scene_paths(slug, scene_a) is None
    assert find_scene_paths(slug, scene_b) is None
    records = lineage_fs.list_records(slug, settings=settings)
    assert records[-1]["op"] == "rewrite"
    assert set(records[-1]["inputs"]) == {scene_a, scene_b}
    assert len(records[-1]["outputs"]) == 2
    live = [
        c
        for c in load_manuscript_tree(slug).root.children[0].children[0].children  # type: ignore[union-attr]
        if hasattr(c, "word_count")
    ]
    assert len(live) == 2
    trashed_ids = {item["id"] for item in trash_fs.list_trash(slug, settings=settings)}
    assert scene_a not in trashed_ids
    assert scene_b not in trashed_ids


def test_footnote_clash_and_annotation_rehome(
    project: dict, settings: Settings, user_id: str
):
    slug, chapter_id, scene_a, scene_b = _chapter_with_two_scenes(
        project, settings, user_id
    )
    svc = SceneService(settings)
    note = (
        '<p>Alpha<sup data-rq-fn-ref="1" class="rq-footnote">'
        '<a href="#fn-1" role="doc-noteref">[1]</a></sup></p>'
        '<div class="rq-footnotes" data-rq-footnotes="true">'
        '<aside id="fn-1" data-rq-fn-id="1" role="doc-footnote"><p>A note</p></aside>'
        "</div>"
    )
    other = (
        '<p>Beta<sup data-rq-fn-ref="1" class="rq-footnote">'
        '<a href="#fn-1" role="doc-noteref">[1]</a></sup></p>'
        '<div class="rq-footnotes" data-rq-footnotes="true">'
        '<aside id="fn-1" data-rq-fn-id="1" role="doc-footnote"><p>B note</p></aside>'
        "</div>"
    )
    svc.checkpoint(user_id, slug, scene_a, body_html=note, title="Alpha")
    svc.checkpoint(user_id, slug, scene_b, body_html=other, title="Beta")
    ann_fs.create_annotation(
        slug,
        scene_b,
        body="on beta",
        from_pos=1,
        to_pos=5,
        quote="Beta",
        settings=settings,
    )
    payload = enter_chapter_edit(slug, chapter_id, settings=settings)
    assert "A note" in payload["body_html"]
    assert "B note" in payload["body_html"]
    assert payload["footnote_id_map"]
    assert any(a.get("anchor", {}).get("quote") == "Beta" for a in payload["annotations"])

    commit_chapter_edit(
        slug,
        chapter_id,
        body_html=payload["body_html"],
        annotations=payload["annotations"],
        settings=settings,
    )
    beta = svc.load(user_id, slug, scene_b)
    assert "B note" in beta.body_html
    homes = ann_fs.list_for_scene(slug, scene_b, settings=settings)
    assert any(a.get("body") == "on beta" for a in homes)


def test_major_toggle_and_crash_resume(
    project: dict, settings: Settings, user_id: str
):
    slug, chapter_id, _scene_a, _scene_b = _chapter_with_two_scenes(
        project, settings, user_id
    )
    payload = enter_chapter_edit(slug, chapter_id, settings=settings)
    html = payload["body_html"].replace(
        'data-rq-break-kind="normal"', 'data-rq-break-kind="major"'
    ).replace('data-rq-break="minor"', 'data-rq-break="major"', 1)
    checkpoint_chapter_edit(slug, chapter_id, body_html=html, settings=settings)
    resumed = resume_chapter_edit(slug, settings=settings)
    assert resumed is not None
    assert resumed["resumed"] is True
    assert 'data-rq-break-kind="major"' in resumed["body_html"]

    commit_chapter_edit(
        slug,
        chapter_id,
        body_html=resumed["body_html"],
        annotations=[],
        settings=settings,
    )
    chapter = load_manuscript_tree(slug).root.children[0].children[0]  # type: ignore[union-attr]
    assert any(c.__class__.__name__ == "BreakNode" for c in chapter.children)


def test_commit_major_divider_inserts_break(
    project: dict, settings: Settings, user_id: str
):
    slug, chapter_id, scene_a, scene_b = _chapter_with_two_scenes(
        project, settings, user_id
    )
    payload = enter_chapter_edit(slug, chapter_id, settings=settings)
    split_html = payload["body_html"].replace(
        "<p>Alpha text</p>",
        '<p>Alpha one</p><div class="rq-scene-divider" data-rq-prev-scene=""'
        ' data-rq-next-scene="" data-rq-next-title="" data-rq-break-kind="major"'
        ' data-rq-major-break-id=""><hr data-rq-break="major" /></div>'
        "<p>Alpha two</p>",
    )
    result = commit_chapter_edit(
        slug, chapter_id, body_html=split_html, annotations=[], settings=settings
    )
    assert result["structural"] is True
    chapter = load_manuscript_tree(slug).root.children[0].children[0]  # type: ignore[union-attr]
    kinds = [c.__class__.__name__ for c in chapter.children]
    assert kinds == ["SceneNode", "BreakNode", "SceneNode", "SceneNode"]
    records = lineage_fs.list_records(slug, settings=settings)
    assert records[-1]["op"] == "rewrite"
    assert records[-1]["break_ids"]
    assert records[-1]["output_order"][1] == records[-1]["break_ids"][0]
    lineage_fs.undo_lineage(slug, settings=settings)
    restored = load_manuscript_tree(slug).root.children[0].children[0]  # type: ignore[union-attr]
    assert [c.id for c in restored.children] == [scene_a, scene_b]
    lineage_fs.redo_lineage(slug, settings=settings)
    redone = load_manuscript_tree(slug).root.children[0].children[0]  # type: ignore[union-attr]
    assert [c.__class__.__name__ for c in redone.children] == [
        "SceneNode",
        "BreakNode",
        "SceneNode",
        "SceneNode",
    ]


def test_commit_rejects_empty_slice(
    project: dict, settings: Settings, user_id: str
):
    slug, chapter_id, _a, _b = _chapter_with_two_scenes(project, settings, user_id)
    payload = enter_chapter_edit(slug, chapter_id, settings=settings)
    html = payload["body_html"].replace("<p>Alpha text</p>", "<p></p>")
    try:
        commit_chapter_edit(
            slug, chapter_id, body_html=html, annotations=[], settings=settings
        )
        raise AssertionError("expected ValueError")
    except ValueError as exc:
        assert "empty" in str(exc).lower()
