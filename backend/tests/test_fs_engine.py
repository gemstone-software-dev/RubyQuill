"""Filesystem engine: project layout, tree, lock, WAL, checkpoint, git, slugs."""

from __future__ import annotations

from pathlib import Path

import json

from app.app_config import DEFAULT_LOCK_STALE_SECONDS, load_app_config
from app.config import Settings
from app.fs.atomic import pretty_print_scene_html
from app.fs.gitops import auto_commit
from app.fs.lock import LockService
from app.fs.metrics import compute_metrics
from app.fs.paths import PROJECT_CONFIG_NAME, title_to_slug
from app.fs.project import create_project_layout
from app.fs.scenes import SceneService
from app.fs.tree import create_node, load_manuscript_tree
from app.fs.wal import WalService


def test_lock_stale_default_is_30_minutes(settings: Settings):
    assert DEFAULT_LOCK_STALE_SECONDS == 1800
    assert settings.lock_stale_seconds == 1800
    cfg = load_app_config(create_if_missing=False)
    assert cfg["lock_stale_seconds"] == 1800


def test_slug_url_encoding_distinguishes_space_and_underscore(settings: Settings, user_id: str):
    a = title_to_slug("My Novel")
    b = title_to_slug("My_Novel")
    assert a == "My%20Novel"
    assert b == "My_Novel"
    assert a != b

    create_project_layout(user_id, title="My Novel", settings=settings)
    create_project_layout(user_id, title="My_Novel", settings=settings)
    assert (settings.projects_dir / a).is_dir()
    assert (settings.projects_dir / b).is_dir()


def test_project_layout_structure(project: dict, settings: Settings):
    from app.fs.paths import project_content_dir, project_local_dir

    slug = project["slug"]
    root = project_content_dir(slug, settings)
    local = project_local_dir(slug, settings)
    assert (root / PROJECT_CONFIG_NAME).is_file()
    assert (root / "manuscript" / "_folder.json").is_file()
    assert (local / "_wal").is_dir()
    assert not (root / "_wal").exists()
    assert (root / "_trash" / "_folder.json").is_file()
    assert (root / "story_bible" / "characters").is_dir()
    assert (local / ".git").is_dir()
    assert not (root / ".git").exists()
    assert not (root / ".rq.lock").exists()
    assert project["slug"] == title_to_slug("Test Manuscript")
    assert root.parent == settings.manuscripts_dir


def test_manuscript_tree_loader(project: dict):
    tree = load_manuscript_tree(project["slug"])
    assert tree.project_slug == project["slug"]
    assert tree.root.type == "manuscript"
    assert len(tree.root.children) == 1
    section = tree.root.children[0]
    assert section.type == "section"  # type: ignore[union-attr]
    chapter = section.children[0]  # type: ignore[union-attr]
    assert chapter.type == "chapter"  # type: ignore[union-attr]
    scene = chapter.children[0]  # type: ignore[union-attr]
    assert scene.id  # type: ignore[union-attr]
    assert scene.title == "Opening"  # type: ignore[union-attr]
    assert scene.word_count == 0  # type: ignore[union-attr]
    assert scene.character_count == 0  # type: ignore[union-attr]
    as_dict = tree.to_dict()["tree"]
    scene_dict = as_dict["children"][0]["children"][0]["children"][0]
    assert scene_dict["word_count"] == 0
    assert scene_dict["character_count"] == 0


def test_compute_metrics_matches_frontend_rules():
    html = (
        '<p>Hello—world</p>'
        '<mark data-rq-comment="1">ignore me</mark>'
        "<p>More&nbsp;words</p>"
    )
    m = compute_metrics(html)
    assert m["words"] == 4  # Hello, world, More, words
    assert m["characters"] > 0
    assert m["tokens"] == (m["characters"] + 3) // 4
    assert m["pages"] == m["characters"] / 6 / 250


def test_compute_metrics_excludes_footnotes():
    html = (
        '<p>Prose here<sup data-rq-fn-ref="1">'
        '<a href="#fn-1">[1]</a></sup></p>'
        '<div class="rq-footnotes" data-rq-footnotes="true">'
        '<aside id="fn-1" data-rq-fn-id="1"><p>Note body words</p></aside>'
        "</div>"
    )
    m = compute_metrics(html)
    assert m["words"] == 2  # Prose, here


def test_migrate_legacy_footnotes_and_pretty_print():
    from app.fs.footnotes import migrate_legacy_footnotes_html

    legacy = (
        '<p>Text<sup data-rq-footnote-id="id-abc" data-rq-content="A note" '
        'class="rq-footnote" title="A note">*</sup></p>'
    )
    migrated = migrate_legacy_footnotes_html(legacy)
    assert 'data-rq-fn-ref="id-abc"' in migrated
    assert 'data-rq-footnotes="true"' in migrated
    assert 'data-rq-fn-id="id-abc"' in migrated
    assert "A note" in migrated
    assert "data-rq-content" not in migrated

    pretty = pretty_print_scene_html(
        "0195test", "T", "0195test.json", migrated
    )
    assert "\n<aside " in pretty or pretty.count("<aside") == 1
    assert 'data-rq-footnotes="true"' in pretty


def test_create_node_section_chapter_scene_ordering(project: dict, settings: Settings):
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    section_id = section.id  # type: ignore[union-attr]
    chapter = section.children[0]  # type: ignore[union-attr]
    chapter_id = chapter.id  # type: ignore[union-attr]
    scene = chapter.children[0]  # type: ignore[union-attr]
    scene_id = scene.id  # type: ignore[union-attr]

    # New section after the seed section
    sec = create_node(
        slug, kind="section", parent_relpath="manuscript", after_id=section_id
    )
    assert sec["node"]["type"] == "section"
    assert sec["node"]["title"] == "New Section"
    assert sec["parent_order"] == [section_id, sec["node"]["id"]]

    # New chapter after seed chapter
    section_path = f"manuscript/{section_id}"
    ch = create_node(
        slug,
        kind="chapter",
        parent_relpath=section_path,
        after_id=chapter_id,
        title="Chapter Two",
    )
    assert ch["node"]["type"] == "chapter"
    assert ch["node"]["title"] == "Chapter Two"
    assert ch["node"]["children"] == []
    assert ch["parent_order"] == [chapter_id, ch["node"]["id"]]

    # New scene after seed scene
    chapter_path = f"{section_path}/{chapter_id}"
    sc = create_node(
        slug,
        kind="scene",
        parent_relpath=chapter_path,
        after_id=scene_id,
    )
    assert sc["node"]["type"] == "scene"
    assert sc["node"]["title"] == "New Scene"
    assert sc["parent_order"] == [scene_id, sc["node"]["id"]]

    # Append chapter (no after_id) under section
    ch2 = create_node(slug, kind="chapter", parent_relpath=section_path)
    assert ch2["parent_order"][-1] == ch2["node"]["id"]
    assert len(ch2["parent_order"]) == 3

    from app.fs.paths import project_content_dir

    root = project_content_dir(slug, settings)
    assert (root / "manuscript" / sec["node"]["id"] / "_folder.json").is_file()
    assert (root / section_path / ch["node"]["id"] / "_folder.json").is_file()
    assert (root / chapter_path / f"{sc['node']['id']}.html").is_file()
    assert (root / chapter_path / f"{sc['node']['id']}.json").is_file()

    reloaded = load_manuscript_tree(slug)
    assert len(reloaded.root.children) == 2
    first_section = reloaded.root.children[0]
    assert len(first_section.children) == 3  # type: ignore[union-attr]
    first_chapter = first_section.children[0]  # type: ignore[union-attr]
    assert len(first_chapter.children) == 2  # type: ignore[union-attr]


def test_create_node_rejects_wrong_parent(project: dict):
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section_id = tree.root.children[0].id  # type: ignore[union-attr]
    try:
        create_node(
            slug,
            kind="scene",
            parent_relpath=f"manuscript/{section_id}",
        )
        raise AssertionError("expected ValueError")
    except ValueError as exc:
        assert "chapter" in str(exc)


def test_create_break_json_only_and_reload(project: dict, settings: Settings):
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
        title="Act II",
    )
    assert br["node"]["type"] == "break"
    assert br["node"]["title"] == "Act II"
    assert br["parent_order"] == [scene.id, br["node"]["id"]]  # type: ignore[union-attr]

    from app.fs.paths import project_content_dir

    root = project_content_dir(slug, settings)
    meta_path = root / chapter_path / f"{br['node']['id']}.json"
    html_path = root / chapter_path / f"{br['node']['id']}.html"
    assert meta_path.is_file()
    assert not html_path.exists()
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["type"] == "break"

    reloaded = load_manuscript_tree(slug)
    kids = reloaded.root.children[0].children[0].children  # type: ignore[union-attr]
    assert len(kids) == 2
    assert kids[0].id == scene.id  # type: ignore[union-attr]
    assert kids[1].id == br["node"]["id"]
    assert getattr(kids[1], "title", None) == "Act II"


def test_session_lock_readonly_second_session(project: dict, user_id: str):
    locks = LockService()
    slug = project["slug"]
    first = locks.open_project(user_id, slug)
    assert first.mode == "read_write"
    assert first.caller_session_id == first.lock.session_id
    second = locks.open_project(user_id, slug, session_id="other-session")
    assert second.mode == "read_only"
    assert second.owned_by_caller is False
    # Caller keeps a distinct session id; lock payload still describes the holder.
    assert second.caller_session_id == "other-session"
    assert second.lock.session_id == first.lock.session_id

    forced = locks.force_acquire(user_id, slug, session_id="other-session")
    assert forced.lock.session_id == "other-session"
    hb = locks.heartbeat(slug, "other-session")
    assert hb.session_id == "other-session"
    assert locks.release(slug, "other-session") is True


def test_stale_lock_is_reclaimed(project: dict, user_id: str, settings: Settings):
    from datetime import datetime, timedelta, timezone
    from pathlib import Path
    import json

    locks = LockService(settings=settings)
    slug = project["slug"]
    first = locks.open_project(user_id, slug)
    assert first.mode == "read_write"

    # Backdate heartbeat beyond stale window without refreshing via hello.
    path = locks.lock_path(slug)
    stale_at = (
        datetime.now(timezone.utc) - timedelta(seconds=settings.lock_stale_seconds + 5)
    ).replace(microsecond=0).isoformat()
    data = json.loads(path.read_text(encoding="utf-8"))
    data["heartbeat_at"] = stale_at
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    second = locks.open_project(user_id, slug, session_id="fresh-session")
    assert second.mode == "read_write"
    assert second.lock.session_id == "fresh-session"


def test_wal_and_checkpoint_recovery(project: dict, user_id: str):
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    chapter = section.children[0]  # type: ignore[index]
    scene = chapter.children[0]  # type: ignore[index]
    scene_id = scene.id  # type: ignore[union-attr]

    scenes = SceneService()
    wal = WalService()

    wal.append_steps(
        user_id,
        slug,
        scene_id,
        steps=[{"stepType": "replace", "from": 1, "to": 1, "slice": {}}],
        parent_checkpoint=None,
    )

    body = (
        "<p>Ash drifted over the ridge.</p>"
        "<p>Kaelen raised the cold-iron spear.</p>"
    )
    expected = compute_metrics(body)
    result = scenes.checkpoint(
        user_id,
        slug,
        scene_id,
        body_html=body,
        title="The Burnt Ledger",
        git_commit=True,
        summary="first scene draft",
    )
    assert result["checkpoint_id"]
    assert result["git"]["committed"] is True
    assert result["word_count"] == expected["words"]
    assert result["character_count"] == expected["characters"]
    assert result["token_count"] == expected["tokens"]

    wal.append_steps(
        user_id,
        slug,
        scene_id,
        steps=[{"stepType": "replace", "from": 2, "to": 2}],
        parent_checkpoint=result["checkpoint_id"],
    )
    doc = scenes.load(user_id, slug, scene_id)
    assert doc.title == "The Burnt Ledger"
    assert "<p>Ash drifted over the ridge.</p>" in doc.body_html
    assert len(doc.recovery_steps) == 1
    assert doc.last_checkpoint_id == result["checkpoint_id"]
    assert doc.meta["word_count"] == expected["words"]
    assert doc.meta["character_count"] == expected["characters"]
    assert doc.meta["token_count"] == expected["tokens"]

    html_path = Path(doc.html_path)
    text = html_path.read_text(encoding="utf-8")
    assert text.startswith("<!-- rq:scene")
    lines = [ln for ln in text.splitlines() if ln.startswith("<p>")]
    assert len(lines) == 2

    # Tree exposes persisted counts after checkpoint
    tree2 = load_manuscript_tree(slug)
    scene2 = tree2.root.children[0].children[0].children[0]  # type: ignore[index]
    assert scene2.word_count == expected["words"]  # type: ignore[union-attr]
    assert scene2.character_count == expected["characters"]  # type: ignore[union-attr]


def test_tree_backfills_missing_scene_counts(project: dict, settings: Settings):
    slug = project["slug"]
    tree = load_manuscript_tree(slug)
    scene = tree.root.children[0].children[0].children[0]  # type: ignore[index]
    scene_id = scene.id  # type: ignore[union-attr]
    meta_path = Path(scene.meta_path)  # type: ignore[union-attr]
    html_path = Path(scene.path)  # type: ignore[union-attr]

    body = "<p>One two three four five.</p>"
    html_path.write_text(
        f'<!-- rq:scene id="{scene_id}" title="Opening" meta="{meta_path.name}" -->\n'
        f"{body}\n",
        encoding="utf-8",
    )
    # Sidecar without word/character counts (legacy)
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta.pop("word_count", None)
    meta.pop("character_count", None)
    meta.pop("token_count", None)
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    expected = compute_metrics(body)
    reloaded = load_manuscript_tree(slug)
    scene2 = reloaded.root.children[0].children[0].children[0]  # type: ignore[index]
    assert scene2.word_count == expected["words"]  # type: ignore[union-attr]
    assert scene2.character_count == expected["characters"]  # type: ignore[union-attr]

    saved = json.loads(meta_path.read_text(encoding="utf-8"))
    assert saved["word_count"] == expected["words"]
    assert saved["character_count"] == expected["characters"]
    assert saved["token_count"] == expected["tokens"]
    del settings  # fixture used for projects_dir isolation


def test_pretty_print_scene_html():
    out = pretty_print_scene_html(
        "0195f8a3-0000-7000-8000-000000000099",
        'The "Ambush"',
        "0195f8a3-0000-7000-8000-000000000099.json",
        "<p>One</p><blockquote>Two</blockquote><hr data-rq-break=\"major\" /><p>Three</p>",
    )
    assert 'title="The &quot;Ambush&quot;"' in out
    assert out.count("\n") >= 4


def test_pretty_print_preserves_pre_whitespace():
    body = (
        "<p>Lead</p>"
        '<pre data-rq-style="typewriter"><code>WAIT\n  AT THE GATE</code></pre>'
        "<p>Tail</p>"
    )
    out = pretty_print_scene_html(
        "0195f8a3-0000-7000-8000-000000000099",
        "Gate",
        "0195f8a3-0000-7000-8000-000000000099.json",
        body,
    )
    assert "WAIT\n  AT THE GATE" in out
    assert "<p>Lead</p>" in out
    assert "<p>Tail</p>" in out


def test_git_auto_commit_noop_when_clean(project: dict, user_id: str):
    result = auto_commit(user_id, project["slug"], summary="noop")
    assert result.committed is False
    assert "Nothing to commit" in result.message
