"""Project creation and rq.project_config.json management."""

from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.auth import require_project_owner
from app.config import Settings, get_settings
from app.fs.atomic import atomic_write_text
from app.fs.gitops import init_project_repo
from app.fs.lock import LockService
from app.fs.paths import (
    CUSTOM_PATH_POINTER,
    PROJECT_CONFIG_NAME,
    allocate_manuscript_dir,
    has_custom_path,
    manuscript_folder_name,
    manuscripts_root,
    project_content_dir,
    project_local_dir,
    projects_root,
    read_custom_target,
    resolve_project,
    title_to_slug,
    wal_dir,
    write_custom_path_pointer,
)
from app.fs.fonts import (
    DEFAULT_EMOJI_EXPORT,
    DEFAULT_EMOJI_FONT_COLOR,
    DEFAULT_EMOJI_FONT_MONO,
    EMOJI_EXPORT_MODES,
)
from app.fs.styles import default_custom_styles, migrate_custom_styles
from app.fs.preferences import normalize_preferences
from app.compile.chapter_heading import (
    DEFAULT_CHAPTER_HEADING_FORMAT,
    normalize_chapter_heading_format,
)
from app.compile.drop_caps import DEFAULT_DROP_CAPS, normalize_drop_caps
from app.compile.isbns import apply_isbn_patch, sync_isbn_fields
from app.compile.print_settings import default_print, normalize_print
from app.uuid7 import uuid7_str


DEFAULT_COMPILE_TARGETS = ["html", "docx", "epub"]

DEFAULT_PROJECT = {
    "author": "local_admin",
    "owner": "local_admin",
    "shared": False,
    "footnote_placement": "bottom-of-page",
    "chapter_heading_format": DEFAULT_CHAPTER_HEADING_FORMAT,
    "drop_caps": dict(DEFAULT_DROP_CAPS),
    "footnote_marker_style": "ordinal",
    "compile_targets": list(DEFAULT_COMPILE_TARGETS),
    "export_font_colors": False,
    "docx_mode": "manuscript",
    "docx_manuscript_font": "times",
    "docx_scene_break": "vellum",
    "docx_embed_fonts": False,
    "manuscript_legal_name": "",
    "manuscript_address": "",
    "manuscript_phone": "",
    "manuscript_email": "",
    "manuscript_pronouns": "",
    "manuscript_affiliations": "",
    "html_profile": "book",
    "emoji_font_mono": DEFAULT_EMOJI_FONT_MONO,
    "emoji_font_color": DEFAULT_EMOJI_FONT_COLOR,
    "emoji_export": DEFAULT_EMOJI_EXPORT,
    "book_title": "",
    "book_subtitle": "",
    "content_note": "",
    "dedication": "",
    "copyright": "",
    "imprint_name": "",
    "isbn": "",
    "isbns": [],
    "epub_id": None,
    "edition": "",
    "printer_line": "",
    "imprint_logo": None,
    "cover_image": None,
    # null → stock triple-quill ornament; else project-relative assets/images/…
    "major_break_ornament": None,
    # null chapter header_image inherits this at compile
    "default_chapter_header_image": None,
    "custom_styles": default_custom_styles(),
    "project_fonts": [],
    "typography": normalize_preferences({})["typography"],
    "lore_bfs": {"max_depth": 2, "max_token_budget": 4000},
    "scene_breaks_as_scenes": True,
    "print": default_print(),
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _canonical_uuid(raw: Any) -> str | None:
    """Return a hyphenated UUID string, or None when ``raw`` is not a UUID."""
    text = str(raw or "").strip()
    if not text:
        return None
    if text.lower().startswith("urn:uuid:"):
        text = text[9:].strip()
    try:
        return str(uuid.UUID(text))
    except ValueError:
        return None


def _seed_content_tree(content: Path, title: str) -> tuple[str, str, str]:
    """Create manuscript skeleton under ``content``. Returns section/chapter/scene ids."""
    dirs = [
        content / "_meta",
        content / "_trash",
        content / "manuscript",
        content / "story_bible" / "characters",
        content / "story_bible" / "locations",
        content / "story_bible" / "lore",
        content / "front_matter" / "default",
        content / "front_matter" / "variations",
        content / "back_matter" / "default",
        content / "back_matter" / "variations",
        content / "assets" / "images",
        content / "assets" / "fonts",
        content / "rights",
        content / "_spell",
        content / "_exports" / "jobs",
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
    from app.compile.seed import ensure_export_layout

    ensure_export_layout(content)
    (content / "_spell" / "project.dic").write_text(
        "# RubyQuill project dictionary\n", encoding="utf-8"
    )

    section_id = uuid7_str()
    chapter_id = uuid7_str()
    scene_id = uuid7_str()

    section_dir = content / "manuscript" / section_id
    chapter_dir = section_dir / chapter_id
    chapter_dir.mkdir(parents=True, exist_ok=True)

    _write_json(
        content / "manuscript" / "_folder.json",
        {
            "id": "manuscript-root",
            "type": "manuscript",
            "title": title,
            "order": [section_id],
        },
    )
    _write_json(
        section_dir / "_folder.json",
        {
            "id": section_id,
            "type": "section",
            "title": "Part One",
            "subtitle": None,
            "epigraph_quote": None,
            "epigraph_attribution": None,
            "order": [chapter_id],
        },
    )
    _write_json(
        chapter_dir / "_folder.json",
        {
            "id": chapter_id,
            "type": "chapter",
            "title": "Chapter 1",
            "subtitle": None,
            "number_display": "both",
            "header_image": None,
            "epigraph_quote": None,
            "epigraph_attribution": None,
            "drop_cap": None,
            "order": [scene_id],
        },
    )
    _write_json(
        content / "_trash" / "_folder.json",
        {"id": "trash-root", "type": "trash", "title": "Trash", "order": []},
    )
    _write_json(
        content / "_meta" / "restore_points.json",
        {"version": 1, "points": []},
    )
    _write_json(
        content / "front_matter" / "default" / "_folder.json",
        {
            "id": "front-matter-default",
            "type": "front_matter",
            "title": "Front Matter",
            "order": [],
        },
    )
    _write_json(
        content / "back_matter" / "default" / "_folder.json",
        {
            "id": "back-matter-default",
            "type": "back_matter",
            "title": "Back Matter",
            "order": [],
        },
    )

    meta_name = f"{scene_id}.json"
    scene_html = (
        f'<!-- rq:scene id="{scene_id}" title="Opening" meta="{meta_name}" -->\n'
        f"<p></p>\n"
    )
    atomic_write_text(chapter_dir / f"{scene_id}.html", scene_html)
    _write_json(
        chapter_dir / meta_name,
        {
            "id": scene_id,
            "title": "Opening",
            "status": "draft",
            "pov": None,
            "setting": None,
            "notes": "",
            "summary": "",
            "checkpoint_id": None,
            "word_count": 0,
            "character_count": 0,
            "token_count": 0,
            "created_at": _now_iso(),
            "updated_at": _now_iso(),
        },
    )
    return section_id, chapter_id, scene_id


def create_project_layout(
    user_id: str,
    title: str = "Untitled Manuscript",
    slug: str | None = None,
    settings: Settings | None = None,
    *,
    custom_path: str | Path | None = None,
    shared: bool = False,
) -> Path:
    """Create a full RubyQuill project and initialize git.

    Returns the **content** directory path.
    """
    settings = settings or get_settings()
    project_slug = slug or title_to_slug(title)
    internal_id = uuid7_str()
    local = project_local_dir(project_slug, settings)
    if local.exists() and (
        (local / PROJECT_CONFIG_NAME).is_file()
        or (local / CUSTOM_PATH_POINTER).is_file()
        or any(local.iterdir())
    ):
        raise FileExistsError(f"Project already exists: {local}")

    local.mkdir(parents=True, exist_ok=True)
    wal_dir(project_slug, settings)

    if custom_path is not None:
        content = Path(custom_path).expanduser().resolve()
        if content.exists() and any(content.iterdir()):
            raise FileExistsError(f"Custom path is not empty: {content}")
        content.mkdir(parents=True, exist_ok=True)
    else:
        content = allocate_manuscript_dir(title, settings)
        content.mkdir(parents=True, exist_ok=True)
    write_custom_path_pointer(project_slug, content, settings)

    _seed_content_tree(content, title)

    project_doc = {
        **DEFAULT_PROJECT,
        "id": internal_id,
        "slug": project_slug,
        "title": title,
        "author": user_id,
        "owner": user_id,
        "shared": bool(shared),
        "shared_manual": bool(shared),
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
    }
    _write_json(content / PROJECT_CONFIG_NAME, project_doc)
    from app.fs.epub_matter import ensure_front_matter_formats

    ensure_front_matter_formats(project_slug, settings=settings)

    gitignore = "\n".join(
        [
            ".rq.lock",
            ".rq.lock.req",
            "*.html.tmp",
            "*.json.tmp",
            ".DS_Store",
            "_exports/",
            "",
        ]
    )
    gitignore = gitignore.rstrip() + "\n" + "\n".join(
        [
            "_meta/rq-git.bundle",
            "_meta/rq-git.inc.bundle",
            "_meta/rq-git.json",
            "",
        ]
    )
    atomic_write_text(content / ".gitignore", gitignore)

    init_project_repo(project_slug, author_user_id=user_id, settings=settings)
    from app.fs.sync_detect import maybe_enable_shared

    maybe_enable_shared(project_slug, settings)
    return content


def link_existing_project(
    path: str | Path,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Link an existing project folder via a local custom-path pointer."""
    settings = settings or get_settings()
    content = Path(path).expanduser().resolve()
    cfg_path = content / PROJECT_CONFIG_NAME
    if not cfg_path.is_file():
        raise FileNotFoundError(
            f"Not a RubyQuill project (missing {PROJECT_CONFIG_NAME}): {content}"
        )
    with open(cfg_path, encoding="utf-8") as fh:
        data = json.load(fh)
    title = str(data.get("title") or content.name)
    slug = str(data.get("slug") or title_to_slug(title))
    # Prefer title-derived slug if stored slug is missing/invalid
    try:
        title_to_slug(title)  # validate title
    except ValueError as exc:
        raise ValueError(str(exc)) from exc
    if not data.get("slug"):
        slug = title_to_slug(title)

    local = project_local_dir(slug, settings)
    if local.exists() and (
        (local / CUSTOM_PATH_POINTER).is_file()
        or (local / PROJECT_CONFIG_NAME).is_file()
    ):
        existing = read_custom_target(slug, settings)
        if existing is not None and existing == content:
            # Already linked to this path — ensure WAL and return
            wal_dir(slug, settings)
            return ProjectService(settings).get(slug)
        raise FileExistsError(f"Project slug already linked locally: {slug}")

    local.mkdir(parents=True, exist_ok=True)
    write_custom_path_pointer(slug, content, settings)
    wal_dir(slug, settings)

    bundle = content / "_meta" / "rq-git.bundle"
    control = local / ".git"
    if bundle.is_file() and not control.exists():
        from app.fs.gitops import import_git_bundle

        import_git_bundle(slug, settings)

    from app.fs.sync_detect import maybe_enable_shared

    maybe_enable_shared(slug, settings)

    # Ensure owner/shared keys exist without changing ownership
    svc = ProjectService(settings)
    return svc.get(slug)


def _write_json(path: Path, data: Any) -> None:
    atomic_write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _migrate_owner_shared(data: dict[str, Any], *, user_fallback: str) -> bool:
    """Ensure owner/shared keys exist. Returns True if mutated."""
    dirty = False
    if not data.get("owner") or not isinstance(data.get("owner"), str):
        data["owner"] = str(data.get("author") or user_fallback)
        dirty = True
    if not isinstance(data.get("shared"), bool):
        data["shared"] = False
        dirty = True
    return dirty


class ProjectService:
    """High-level project listing / creation / metadata."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def list_projects(self, user_id: str | None = None) -> list[dict[str, Any]]:
        del user_id
        base = projects_root(self.settings)
        projects: list[dict[str, Any]] = []
        for child in sorted(base.iterdir()):
            if not child.is_dir():
                continue
            slug = child.name
            try:
                content = project_content_dir(slug, self.settings)
            except (ValueError, FileNotFoundError, json.JSONDecodeError):
                continue
            pj = content / PROJECT_CONFIG_NAME
            if not pj.is_file():
                continue
            with open(pj, encoding="utf-8") as fh:
                data = json.load(fh)
            projects.append(
                {
                    "id": data.get("id", slug),
                    "slug": data.get("slug", slug),
                    "title": data.get("title", slug),
                    "path": str(content),
                    "custom_path": has_custom_path(slug, self.settings),
                    "shared": bool(data.get("shared")),
                    "owner": data.get("owner"),
                    "updated_at": data.get("updated_at"),
                }
            )
        return projects

    def create(
        self,
        user_id: str,
        title: str,
        *,
        custom_path: str | None = None,
        shared: bool = False,
    ) -> dict[str, Any]:
        content = create_project_layout(
            user_id,
            title=title,
            settings=self.settings,
            custom_path=custom_path,
            shared=shared,
        )
        with open(content / PROJECT_CONFIG_NAME, encoding="utf-8") as fh:
            data = json.load(fh)
        data["path"] = str(content)
        data["custom_path"] = True
        return data

    def get(self, slug: str) -> dict[str, Any]:
        content = resolve_project(slug, self.settings)
        pj = content / PROJECT_CONFIG_NAME
        with open(pj, encoding="utf-8") as fh:
            data = json.load(fh)
        migrated = migrate_custom_styles(data.get("custom_styles"))
        dirty = migrated != data.get("custom_styles")
        data["custom_styles"] = migrated
        if _migrate_owner_shared(
            data, user_fallback=self.settings.user_name
        ):
            dirty = True
        if "project_fonts" not in data or not isinstance(data["project_fonts"], list):
            data["project_fonts"] = []
            dirty = True
        normalized_typography = normalize_preferences(
            {"typography": data.get("typography")}
        )["typography"]
        if data.get("typography") != normalized_typography:
            data["typography"] = normalized_typography
            dirty = True
        marker = data.get("footnote_marker_style")
        if marker not in ("ordinal", "symbol", "id"):
            data["footnote_marker_style"] = "ordinal"
            dirty = True
        placement = data.get("footnote_placement")
        if placement not in ("end-of-chapter", "bottom-of-page"):
            data["footnote_placement"] = "bottom-of-page"
            dirty = True
        heading_format = normalize_chapter_heading_format(
            data.get("chapter_heading_format")
        )
        if data.get("chapter_heading_format") != heading_format:
            data["chapter_heading_format"] = heading_format
            dirty = True
        drop_caps = normalize_drop_caps(data.get("drop_caps"))
        if data.get("drop_caps") != drop_caps:
            data["drop_caps"] = drop_caps
            dirty = True
        normalized_print = normalize_print(data.get("print"))
        if data.get("print") != normalized_print:
            data["print"] = normalized_print
            dirty = True
        if not isinstance(data.get("export_font_colors"), bool):
            data["export_font_colors"] = False
            dirty = True
        from app.compile.docx_settings import (
            normalize_docx_embed_fonts,
            normalize_docx_manuscript_font,
            normalize_docx_mode,
            normalize_docx_scene_break,
        )

        docx_mode = normalize_docx_mode(data.get("docx_mode"))
        if data.get("docx_mode") != docx_mode:
            data["docx_mode"] = docx_mode
            dirty = True
        docx_font = normalize_docx_manuscript_font(data.get("docx_manuscript_font"))
        if data.get("docx_manuscript_font") != docx_font:
            data["docx_manuscript_font"] = docx_font
            dirty = True
        docx_break = normalize_docx_scene_break(data.get("docx_scene_break"))
        if data.get("docx_scene_break") != docx_break:
            data["docx_scene_break"] = docx_break
            dirty = True
        docx_embed = normalize_docx_embed_fonts(data.get("docx_embed_fonts"))
        if data.get("docx_embed_fonts") != docx_embed:
            data["docx_embed_fonts"] = docx_embed
            dirty = True
        if data.get("html_profile") not in ("book", "blog"):
            data["html_profile"] = "book"
            dirty = True
        mono = data.get("emoji_font_mono")
        if not isinstance(mono, str) or not mono.strip():
            data["emoji_font_mono"] = DEFAULT_EMOJI_FONT_MONO
            dirty = True
        color = data.get("emoji_font_color")
        if not isinstance(color, str) or not color.strip():
            data["emoji_font_color"] = DEFAULT_EMOJI_FONT_COLOR
            dirty = True
        if data.get("emoji_export") not in EMOJI_EXPORT_MODES:
            data["emoji_export"] = DEFAULT_EMOJI_EXPORT
            dirty = True
        for key, default in (
            ("book_title", ""),
            ("book_subtitle", ""),
            ("content_note", ""),
            ("dedication", ""),
            ("copyright", ""),
            ("imprint_name", ""),
            ("isbn", ""),
            ("edition", ""),
            ("printer_line", ""),
            ("manuscript_legal_name", ""),
            ("manuscript_address", ""),
            ("manuscript_phone", ""),
            ("manuscript_email", ""),
            ("manuscript_pronouns", ""),
            ("manuscript_affiliations", ""),
        ):
            if key not in data or data[key] is None:
                data[key] = default
                dirty = True
            elif not isinstance(data[key], str):
                data[key] = str(data[key])
                dirty = True
        if sync_isbn_fields(data):
            dirty = True
        if "epub_id" not in data:
            data["epub_id"] = None
            dirty = True
        if "imprint_logo" not in data:
            data["imprint_logo"] = None
            dirty = True
        if "cover_image" not in data:
            data["cover_image"] = None
            dirty = True
        if "default_chapter_header_image" not in data:
            data["default_chapter_header_image"] = None
            dirty = True
        elif data["default_chapter_header_image"] is not None:
            dchi = data["default_chapter_header_image"]
            if not isinstance(dchi, str) or not dchi.strip():
                data["default_chapter_header_image"] = None
                dirty = True
            else:
                cleaned_dchi = dchi.strip().replace("\\", "/")
                if cleaned_dchi != data["default_chapter_header_image"]:
                    data["default_chapter_header_image"] = cleaned_dchi
                    dirty = True
        if "major_break_ornament" not in data:
            data["major_break_ornament"] = None
            dirty = True
        elif data["major_break_ornament"] is not None:
            orn = data["major_break_ornament"]
            if not isinstance(orn, str) or not orn.strip():
                data["major_break_ornament"] = None
                dirty = True
            else:
                cleaned_orn = orn.strip().replace("\\", "/")
                if cleaned_orn != data["major_break_ornament"]:
                    data["major_break_ornament"] = cleaned_orn
                    dirty = True
        targets = data.get("compile_targets")
        if not isinstance(targets, list):
            data["compile_targets"] = list(DEFAULT_COMPILE_TARGETS)
            dirty = True
        else:
            cleaned = [t for t in targets if t != "odt"]
            if not cleaned:
                cleaned = list(DEFAULT_COMPILE_TARGETS)
            if cleaned != targets:
                data["compile_targets"] = cleaned
                dirty = True
        fonts = content / "assets" / "fonts"
        if not fonts.is_dir():
            fonts.mkdir(parents=True, exist_ok=True)
        from app.compile.seed import ensure_export_layout

        if ensure_export_layout(content):
            dirty = True
        gi = content / ".gitignore"
        if gi.is_file():
            text = gi.read_text(encoding="utf-8")
            changed = False
            if "_exports/" not in text:
                text = text.rstrip() + "\n_exports/\n"
                changed = True
            if ".rq.lock.req" not in text:
                text = text.rstrip() + "\n.rq.lock.req\n"
                changed = True
            if "_meta/rq-git.bundle" not in text:
                text = (
                    text.rstrip()
                    + "\n_meta/rq-git.bundle\n_meta/rq-git.inc.bundle\n_meta/rq-git.json\n"
                )
                changed = True
            if changed:
                gi.write_text(text, encoding="utf-8")
                dirty = True
        # Ensure local WAL exists
        wal_dir(slug, self.settings)
        if dirty:
            data["updated_at"] = _now_iso()
            to_store = {
                k: v
                for k, v in data.items()
                if k not in ("path", "custom_path", "custom_target_path")
            }
            # #region agent log
            try:
                import json as _json, time as _time
                _payload = {"sessionId": "e3e12c", "runId": "pre-fix", "hypothesisId": "F", "location": "project.py:get", "message": "dirty project config write", "data": {"slug": slug, "cfg": str(pj)}, "timestamp": int(_time.time() * 1000)}
                with open(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-e3e12c.log", "a", encoding="utf-8") as _fh:
                    _fh.write(_json.dumps(_payload) + "\n")
            except Exception:
                pass
            # #endregion
            _write_json(pj, to_store)
        data["path"] = str(content)
        data["custom_path"] = has_custom_path(slug, self.settings)
        if data["custom_path"]:
            data["custom_target_path"] = str(content)
        return data

    def update(self, slug: str, patch: dict[str, Any]) -> dict[str, Any]:
        data = self.get(slug)
        data.pop("path", None)
        data.pop("custom_path", None)
        data.pop("custom_target_path", None)
        allowed = {
            "custom_styles",
            "project_fonts",
            "footnote_placement",
            "footnote_marker_style",
            "chapter_heading_format",
            "drop_caps",
            "compile_targets",
            "export_font_colors",
            "docx_mode",
            "docx_manuscript_font",
            "docx_scene_break",
            "docx_embed_fonts",
            "manuscript_legal_name",
            "manuscript_address",
            "manuscript_phone",
            "manuscript_email",
            "manuscript_pronouns",
            "manuscript_affiliations",
            "html_profile",
            "emoji_font_mono",
            "emoji_font_color",
            "emoji_export",
            "book_title",
            "book_subtitle",
            "content_note",
            "dedication",
            "copyright",
            "imprint_name",
            "isbn",
            "isbns",
            "edition",
            "printer_line",
            "imprint_logo",
            "cover_image",
            "major_break_ornament",
            "default_chapter_header_image",
            "lore_bfs",
            "author",
            "title",
            "typography",
            "shared",
            "print",
        }
        for key, value in patch.items():
            if key in allowed:
                data[key] = value
        if "isbns" in patch and patch["isbns"] is not None:
            if not isinstance(patch["isbns"], list):
                raise ValueError("isbns must be a list")
        if "isbns" in patch or "isbn" in patch:
            apply_isbn_patch(data, patch)
        if "print" in patch:
            data["print"] = normalize_print(patch.get("print"), strict=True)
        if "footnote_placement" in patch:
            placement = str(patch.get("footnote_placement") or "").strip()
            if placement not in ("end-of-chapter", "bottom-of-page"):
                raise ValueError(
                    "footnote_placement must be 'bottom-of-page' or 'end-of-chapter'"
                )
            data["footnote_placement"] = placement
        if "chapter_heading_format" in patch:
            data["chapter_heading_format"] = normalize_chapter_heading_format(
                patch.get("chapter_heading_format"), strict=True
            )
        if "drop_caps" in patch:
            data["drop_caps"] = normalize_drop_caps(patch.get("drop_caps"), strict=True)
        if "docx_mode" in patch:
            from app.compile.docx_settings import normalize_docx_mode

            data["docx_mode"] = normalize_docx_mode(patch.get("docx_mode"), strict=True)
        if "docx_manuscript_font" in patch:
            from app.compile.docx_settings import normalize_docx_manuscript_font

            data["docx_manuscript_font"] = normalize_docx_manuscript_font(
                patch.get("docx_manuscript_font"), strict=True
            )
        if "docx_scene_break" in patch:
            from app.compile.docx_settings import normalize_docx_scene_break

            data["docx_scene_break"] = normalize_docx_scene_break(
                patch.get("docx_scene_break"), strict=True
            )
        if "docx_embed_fonts" in patch:
            from app.compile.docx_settings import normalize_docx_embed_fonts

            data["docx_embed_fonts"] = normalize_docx_embed_fonts(
                patch.get("docx_embed_fonts"), strict=True
            )
        if "shared" in patch:
            data["shared"] = bool(data.get("shared"))
            data["shared_manual"] = True
        if "custom_styles" in patch:
            data["custom_styles"] = migrate_custom_styles(data["custom_styles"])
        data["updated_at"] = _now_iso()
        content = resolve_project(slug, self.settings)
        data.pop("path", None)
        data.pop("custom_path", None)
        data.pop("custom_target_path", None)
        _write_json(content / PROJECT_CONFIG_NAME, data)
        return self.get(slug)

    def ensure_epub_id(self, slug: str) -> str:
        """Return the stored EPUB unique identifier, minting one on first use."""
        data = self.get(slug)
        current = _canonical_uuid(data.get("epub_id"))
        if current:
            if data.get("epub_id") != current:
                self._write_epub_id(slug, data, current)
            return current
        minted = str(uuid.uuid4())
        self._write_epub_id(slug, data, minted)
        return minted

    def _write_epub_id(
        self, slug: str, data: dict[str, Any], epub_id: str
    ) -> None:
        data = dict(data)
        data.pop("path", None)
        data.pop("custom_path", None)
        data.pop("custom_target_path", None)
        data["epub_id"] = epub_id
        data["updated_at"] = _now_iso()
        content = resolve_project(slug, self.settings)
        # #region agent log
        try:
            import json as _json, time as _time
            _payload = {"sessionId": "e3e12c", "runId": "pre-fix", "hypothesisId": "F", "location": "project.py:_write_epub_id", "message": "writing project config epub_id", "data": {"slug": slug, "cfg": str(content / PROJECT_CONFIG_NAME)}, "timestamp": int(_time.time() * 1000)}
            with open(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-e3e12c.log", "a", encoding="utf-8") as _fh:
                _fh.write(_json.dumps(_payload) + "\n")
        except Exception:
            pass
        # #endregion
        _write_json(content / PROJECT_CONFIG_NAME, data)

    def rename(
        self,
        slug: str,
        new_title: str,
        *,
        tab_id: str | None = None,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        """Rename project title and on-disk local slug directory."""
        cleaned = new_title.strip()
        if not cleaned:
            raise ValueError("title must not be empty")
        data = self.get(slug)
        owner = str(data.get("owner") or "")
        if user_id is not None:
            require_project_owner(owner)
        elif owner:
            require_project_owner(owner)

        new_slug = title_to_slug(cleaned)
        local = project_local_dir(slug, self.settings)
        if not local.is_dir():
            raise FileNotFoundError(f"Project not found: {slug}")

        lock = LockService(self.settings).read(slug)
        if lock is not None and tab_id and lock.tab_id != tab_id:
            raise PermissionError("Cannot rename: another tab holds the lock")

        target_local = project_local_dir(new_slug, self.settings)
        if new_slug != slug and target_local.exists():
            raise FileExistsError(f"Project already exists: {new_slug}")

        old_title = str(data.get("title") or "")
        data["title"] = cleaned
        data["slug"] = new_slug
        data["updated_at"] = _now_iso()
        content = resolve_project(slug, self.settings)
        to_store = {
            k: v
            for k, v in data.items()
            if k not in ("path", "custom_path", "custom_target_path")
        }
        _write_json(content / PROJECT_CONFIG_NAME, to_store)

        if new_slug != slug:
            local.rename(target_local)

        # Default library folders follow the title. A folder the writer chose
        # keeps its name.
        library = manuscripts_root(self.settings).resolve()
        try:
            in_library = content.resolve().is_relative_to(library)
        except (OSError, ValueError):
            in_library = False
        if in_library and content.name in {
            manuscript_folder_name(old_title),
            old_title,
        }:
            wanted = library / manuscript_folder_name(cleaned)
            if wanted.resolve() != content.resolve():
                dest = (
                    wanted
                    if not wanted.exists()
                    else allocate_manuscript_dir(cleaned, self.settings)
                )
                content.rename(dest)
                write_custom_path_pointer(new_slug, dest, self.settings)
                try:
                    from app.fs.gitops import open_project_repo

                    repo = open_project_repo(new_slug, self.settings)
                    git_config = repo.get_config()
                    git_config.set(
                        (b"core",),
                        b"worktree",
                        str(dest.resolve()).encode("utf-8"),
                    )
                    git_config.write_to_path()
                except FileNotFoundError:
                    pass
        return self.get(new_slug)

    def delete(
        self,
        slug: str,
        *,
        tab_id: str | None = None,
        confirm: bool = False,
        delete_content: bool = False,
    ) -> None:
        if not confirm:
            raise ValueError("confirm=true required to delete project")
        data = self.get(slug)
        require_project_owner(str(data.get("owner") or ""))

        lock = LockService(self.settings).read(slug)
        if lock is not None and tab_id and lock.tab_id != tab_id:
            raise PermissionError("Cannot delete: another tab holds the lock")

        content = resolve_project(slug, self.settings)
        local = project_local_dir(slug, self.settings)

        lock_path = content / ".rq.lock"
        lock_path.unlink(missing_ok=True)
        req_path = content / ".rq.lock.req"
        req_path.unlink(missing_ok=True)

        # Always remove local pointer + WAL + local git.
        if local.is_dir():
            shutil.rmtree(local)
        library = manuscripts_root(self.settings).resolve()
        try:
            in_library = content.resolve().is_relative_to(library)
        except (OSError, ValueError):
            in_library = False
        # Default library manuscripts are removed with the project. A folder
        # the writer linked stays unless the caller asks to delete it.
        if content.is_dir() and content.resolve() != local.resolve():
            if delete_content or in_library:
                shutil.rmtree(content)
        elif content.resolve() == local.resolve() and content.is_dir():
            shutil.rmtree(content)
