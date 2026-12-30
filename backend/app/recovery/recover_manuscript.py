#!/usr/bin/env python3
"""Assemble a RubyQuill project backup into a single readable HTML file.

Stdlib only — intended to run offline from an extracted backup zip.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path
from typing import Any

PROJECT_CONFIG_NAME = "rq.project_config.json"
SCENE_HEADER_RE = re.compile(
    r"^\s*<!--\s*rq:scene\b[^>]*-->\s*\n?",
    re.IGNORECASE,
)


def find_project_root(start: Path | None = None) -> Path:
    """Locate the directory that contains rq.project_config.json."""
    candidates: list[Path] = []
    if start is not None:
        candidates.append(start.resolve())
    here = Path(__file__).resolve().parent
    candidates.append(here)
    candidates.append(Path.cwd().resolve())

    seen: set[Path] = set()
    for base in candidates:
        if base in seen:
            continue
        seen.add(base)
        if (base / PROJECT_CONFIG_NAME).is_file():
            return base
        for parent in base.parents:
            if parent in seen:
                continue
            seen.add(parent)
            if (parent / PROJECT_CONFIG_NAME).is_file():
                return parent
    raise FileNotFoundError(
        f"Could not find {PROJECT_CONFIG_NAME} near the script or current directory"
    )


def _read_json(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return data


def _folder_json(dir_path: Path) -> dict[str, Any] | None:
    path = dir_path / "_folder.json"
    if not path.is_file():
        return None
    return _read_json(path)


def _scene_body(html_path: Path) -> str:
    raw = html_path.read_text(encoding="utf-8")
    return SCENE_HEADER_RE.sub("", raw, count=1).strip()


def _scene_title(chapter_or_matter_dir: Path, scene_id: str) -> str:
    meta_path = chapter_or_matter_dir / f"{scene_id}.json"
    if meta_path.is_file():
        meta = _read_json(meta_path)
        title = meta.get("title")
        if isinstance(title, str) and title.strip():
            return title.strip()
    html_path = chapter_or_matter_dir / f"{scene_id}.html"
    if html_path.is_file():
        first = html_path.read_text(encoding="utf-8").splitlines()[:1]
        if first:
            m = re.search(r'title="([^"]*)"', first[0])
            if m and m.group(1).strip():
                return m.group(1).strip()
    return scene_id


def _escape(text: str) -> str:
    return html.escape(text, quote=True)


def _append_hr(parts: list[str], class_name: str, *, first: bool) -> bool:
    if not first:
        parts.append(f'<hr class="{class_name}">')
    return False


def _append_matter(
    parts: list[str],
    root: Path,
    matter_kind: str,
    *,
    first_top: bool,
) -> bool:
    matter_dir = root / matter_kind / "default"
    folder = _folder_json(matter_dir)
    if folder is None:
        return first_top
    order = folder.get("order") or []
    if not isinstance(order, list) or not order:
        return first_top

    first_top = _append_hr(parts, "section-break", first=first_top)
    title = str(folder.get("title") or matter_kind.replace("_", " ").title())
    parts.append(f"<h1>{_escape(title)}</h1>")

    first_scene = True
    for scene_id in order:
        sid = str(scene_id)
        html_path = matter_dir / f"{sid}.html"
        if not html_path.is_file():
            print(f"warning: missing scene {html_path}", file=sys.stderr)
            continue
        first_scene = _append_hr(parts, "scene-break", first=first_scene)
        scene_title = _scene_title(matter_dir, sid)
        parts.append(f"<h2>{_escape(scene_title)}</h2>")
        body = _scene_body(html_path)
        if body:
            parts.append(body)
    return first_top


def _append_manuscript(parts: list[str], root: Path, *, first_top: bool) -> bool:
    manuscript = root / "manuscript"
    ms_folder = _folder_json(manuscript)
    if ms_folder is None:
        return first_top
    section_ids = ms_folder.get("order") or []
    if not isinstance(section_ids, list):
        return first_top

    for section_id in section_ids:
        section_dir = manuscript / str(section_id)
        section_folder = _folder_json(section_dir)
        if section_folder is None:
            print(f"warning: missing section {section_dir}", file=sys.stderr)
            continue

        first_top = _append_hr(parts, "section-break", first=first_top)
        section_title = str(section_folder.get("title") or section_id)
        parts.append(f"<h1>{_escape(section_title)}</h1>")

        chapter_ids = section_folder.get("order") or []
        if not isinstance(chapter_ids, list):
            continue

        first_chapter = True
        for chapter_id in chapter_ids:
            chapter_dir = section_dir / str(chapter_id)
            chapter_folder = _folder_json(chapter_dir)
            if chapter_folder is None:
                print(f"warning: missing chapter {chapter_dir}", file=sys.stderr)
                continue

            first_chapter = _append_hr(
                parts, "chapter-break", first=first_chapter
            )
            chapter_title = str(chapter_folder.get("title") or chapter_id)
            parts.append(f"<h2>{_escape(chapter_title)}</h2>")

            scene_ids = chapter_folder.get("order") or []
            if not isinstance(scene_ids, list):
                continue

            first_scene = True
            for scene_id in scene_ids:
                sid = str(scene_id)
                html_path = chapter_dir / f"{sid}.html"
                if not html_path.is_file():
                    print(f"warning: missing scene {html_path}", file=sys.stderr)
                    continue
                first_scene = _append_hr(parts, "scene-break", first=first_scene)
                scene_title = _scene_title(chapter_dir, sid)
                parts.append(f"<h3>{_escape(scene_title)}</h3>")
                body = _scene_body(html_path)
                if body:
                    parts.append(body)

    return first_top


def assemble_manuscript_html(project_root: Path) -> str:
    """Build a full HTML document from a RubyQuill project directory."""
    config = _read_json(project_root / PROJECT_CONFIG_NAME)
    doc_title = str(config.get("title") or "Manuscript")

    parts: list[str] = []
    first_top = True
    first_top = _append_matter(parts, project_root, "front_matter", first_top=first_top)
    first_top = _append_manuscript(parts, project_root, first_top=first_top)
    _append_matter(parts, project_root, "back_matter", first_top=first_top)

    body = "\n".join(parts)
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        f"<title>{_escape(doc_title)}</title>\n"
        "</head>\n"
        "<body>\n"
        f"{body}\n"
        "</body>\n"
        "</html>\n"
    )


def recover_manuscript(
    project_root: Path | None = None,
    output_path: Path | None = None,
) -> Path:
    """Assemble and write Manuscript.html (or a custom output path)."""
    root = find_project_root(project_root) if project_root is None else project_root.resolve()
    if not (root / PROJECT_CONFIG_NAME).is_file():
        raise FileNotFoundError(f"Missing {PROJECT_CONFIG_NAME} in {root}")

    out = output_path
    if out is None:
        out = root / "Manuscript.html"
    else:
        out = out.expanduser().resolve()

    html_doc = assemble_manuscript_html(root)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html_doc, encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Recover a RubyQuill manuscript backup into a single HTML file."
    )
    parser.add_argument(
        "output_positional",
        nargs="?",
        default=None,
        metavar="OUTPUT",
        help="Output HTML filepath (default: Manuscript.html next to the project)",
    )
    parser.add_argument(
        "-o",
        "--output",
        dest="output_flag",
        default=None,
        help="Output HTML filepath (same as positional OUTPUT)",
    )
    parser.add_argument(
        "--project-root",
        default=None,
        help="Project directory containing rq.project_config.json",
    )
    args = parser.parse_args(argv)

    out_arg = args.output_flag or args.output_positional
    try:
        root = Path(args.project_root) if args.project_root else None
        out = Path(out_arg) if out_arg else None
        written = recover_manuscript(project_root=root, output_path=out)
    except Exception as exc:  # noqa: BLE001 — CLI surface
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(written)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
