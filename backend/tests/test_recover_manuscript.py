"""Offline recover_manuscript.py assembly tests."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

from app.config import Settings
from app.fs.paths import PROJECT_CONFIG_NAME
from app.fs.project import create_project_layout
from app.fs.tree import create_node, load_manuscript_tree


def _load_recover_module():
    backend = Path(__file__).resolve().parents[1]
    script = backend / "app" / "recovery" / "recover_manuscript.py"
    spec = importlib.util.spec_from_file_location("recover_manuscript", script)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_recover_manuscript_headings_and_breaks(settings: Settings, user_id: str, tmp_path: Path):
    root = create_project_layout(user_id, title="Recover Me", settings=settings)
    slug = json.loads((root / PROJECT_CONFIG_NAME).read_text(encoding="utf-8"))["slug"]

    create_node(
        slug,
        kind="scene",
        parent_relpath="front_matter/default",
        title="Dedication",
        settings=settings,
    )
    create_node(
        slug,
        kind="scene",
        parent_relpath="back_matter/default",
        title="About the Author",
        settings=settings,
    )

    tree = load_manuscript_tree(slug)
    section = tree.root.children[0]
    section_id = section.id  # type: ignore[union-attr]
    chapter = section.children[0]  # type: ignore[union-attr]
    chapter_id = chapter.id  # type: ignore[union-attr]
    create_node(
        slug,
        kind="scene",
        parent_relpath=f"manuscript/{section_id}/{chapter_id}",
        title="Second Beat",
        settings=settings,
    )

    chapter_dir = root / "manuscript" / section_id / chapter_id
    scene_files = sorted(chapter_dir.glob("*.html"))
    assert scene_files
    first_html = scene_files[0]
    raw = first_html.read_text(encoding="utf-8")
    first_html.write_text(
        raw.replace(
            "<p></p>",
            "<p>Rain hissed against the shuttered windows of the Rusty Anvil.</p>",
        ),
        encoding="utf-8",
    )

    recover = _load_recover_module()
    out = tmp_path / "out" / "story.html"
    written = recover.recover_manuscript(project_root=root, output_path=out)
    assert written == out.resolve()
    html = out.read_text(encoding="utf-8")

    assert "<h1>Front Matter</h1>" in html
    assert "<h2>Dedication</h2>" in html
    assert '<hr class="section-break">' in html
    assert "<h1>Part One</h1>" in html
    assert "<h2>Chapter 1</h2>" in html
    assert "<h3>Opening</h3>" in html
    assert "<h3>Second Beat</h3>" in html
    assert '<hr class="chapter-break">' not in html
    assert '<hr class="scene-break">' in html
    assert "<h1>Back Matter</h1>" in html
    assert "<h2>About the Author</h2>" in html
    assert "Rusty Anvil" in html
    assert "<!-- rq:scene" not in html


def test_recover_cli_output_flag(settings: Settings, user_id: str, tmp_path: Path):
    root = create_project_layout(user_id, title="CLI Recover", settings=settings)
    recover = _load_recover_module()
    out = tmp_path / "cli.html"
    rc = recover.main(["--project-root", str(root), "-o", str(out)])
    assert rc == 0
    assert out.is_file()
    assert "<!DOCTYPE html>" in out.read_text(encoding="utf-8")
