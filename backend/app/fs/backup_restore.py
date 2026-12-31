""".zip backup / restore with RubyQuill magic comment + recovery kit."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO

from app.config import Settings, get_settings
from app.fs.paths import (
    CUSTOM_PATH_POINTER,
    PROJECT_CONFIG_NAME,
    project_content_dir,
    project_local_dir,
    project_root,
    projects_root,
    resolve_project,
    title_to_slug,
)

BACKUP_EXCLUDE_NAMES = frozenset(
    {".rq.lock", ".rq.lock.req", CUSTOM_PATH_POINTER}
)
BACKUP_EXCLUDE_DIR_NAMES = frozenset({"_wal"})

BACKUP_ZIP_COMMENT = b"RubyQuill-backup;v1"
BACKUP_ZIP_COMMENT_PREFIX = b"RubyQuill-backup;"

RECOVERY_KIT_FILES = (
    "Recover_my_manuscript.txt",
    "recover_manuscript.py",
    "recover_manuscript.ps1",
)


class RestoreConflictError(Exception):
    """Raised when restore would overwrite without confirmation."""

    def __init__(self, message: str, *, path: str, title: str, slug: str) -> None:
        super().__init__(message)
        self.path = path
        self.title = title
        self.slug = slug
        self.warning = message


class RestoreValidationError(Exception):
    """Archive is not a valid RubyQuill project backup."""


@dataclass
class RestoreResult:
    slug: str
    title: str
    path: str
    overwritten: bool
    config: dict[str, Any]


def recovery_kit_dir() -> Path:
    """App package directory of stdlib scripts shipped in backups."""
    from app.bundle import bundle_root

    root = bundle_root()
    if root is not None:
        bundled = root / "app" / "recovery"
        if bundled.is_dir():
            return bundled
    # backend/app/fs/backup_restore.py -> parents[1] == backend/app
    return Path(__file__).resolve().parents[1] / "recovery"


def download_basename(title: str | None, *, fallback: str = "project") -> str:
    """Human-facing file stem from project title (no slug encoding).

    Leaves sanitizing of OS-illegal characters to the browser / save dialog.
    Collapses whitespace and strips path separators so the name stays a
    single path segment if a client writes it naively.
    """
    raw = (title or "").strip() or fallback
    cleaned = " ".join(raw.replace("\0", " ").replace("/", " ").replace("\\", " ").split())
    return cleaned or fallback


def backup_download_filename(
    title: str | None,
    when: datetime | None = None,
    *,
    fallback: str = "project",
) -> str:
    """Suggested download name: ``{title}-YYYY-MM-DD.zip`` (UTC)."""
    when = when or datetime.now(timezone.utc)
    stem = download_basename(title, fallback=fallback)
    return f"{stem}-{when.strftime('%Y-%m-%d')}.zip"


def backup_project(
    project_slug: str,
    settings: Settings | None = None,
) -> Path:
    """Zip a project directory (excluding `.rq.lock`) into a temp `.zip` backup.

    Sets the archive comment to ``RubyQuill-backup;v1`` and injects the
    recovery kit at the archive root.
    """
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    if not (root / PROJECT_CONFIG_NAME).is_file():
        raise FileNotFoundError(f"Project not found: {project_slug}")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    fd, tmp_name = tempfile.mkstemp(prefix=f"{project_slug}_", suffix=f"_{stamp}.zip")
    os.close(fd)
    out = Path(tmp_name)
    kit_dir = recovery_kit_dir()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.comment = BACKUP_ZIP_COMMENT
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if path.name in BACKUP_EXCLUDE_NAMES:
                continue
            rel = path.relative_to(root)
            if any(part in BACKUP_EXCLUDE_DIR_NAMES for part in rel.parts):
                continue
            arcname = rel.as_posix()
            zf.write(path, arcname)
        for name in RECOVERY_KIT_FILES:
            src = kit_dir / name
            if not src.is_file():
                raise FileNotFoundError(f"Recovery kit file missing: {src}")
            zf.write(src, name)
    return out


def restore_project(
    archive: Path | BinaryIO,
    *,
    confirm_overwrite: bool = False,
    new_title: str | None = None,
    settings: Settings | None = None,
) -> RestoreResult:
    """Restore a RubyQuill ``.zip`` / legacy ``.rquill`` backup into projects_dir.

    Requires ``rq.project_config.json``. Zip comment must match
    ``RubyQuill-backup;`` or be empty/absent (legacy). If the target slug
    exists and ``confirm_overwrite`` is false, raises ``RestoreConflictError``.
    Pass ``new_title`` to restore-as a new project (new slug) without overwrite.
    """
    settings = settings or get_settings()
    projects_root(settings)

    with tempfile.TemporaryDirectory(prefix="rq-restore-") as tmp:
        tmp_path = Path(tmp)
        extract_dir = tmp_path / "extracted"
        extract_dir.mkdir()
        _extract_archive(archive, extract_dir)
        project_src = _find_project_root(extract_dir)
        # Drop injected recovery kit from the restored project tree
        for name in RECOVERY_KIT_FILES:
            kit_file = project_src / name
            if kit_file.is_file():
                kit_file.unlink()
        config = _read_project_config(project_src)

        if new_title and new_title.strip():
            title = new_title.strip()
            slug = title_to_slug(title)
            config["title"] = title
        else:
            title = str(config.get("title") or "Restored Project").strip()
            slug = str(config.get("slug") or title_to_slug(title))
            if config.get("slug"):
                try:
                    from app.fs.paths import validate_slug

                    validate_slug(slug)
                except ValueError:
                    slug = title_to_slug(title)
            else:
                slug = title_to_slug(title)
                config["slug"] = slug

        lock = project_src / ".rq.lock"
        if lock.exists():
            lock.unlink()

        target = project_local_dir(slug, settings)
        overwritten = False
        if target.exists() and (
            (target / PROJECT_CONFIG_NAME).is_file()
            or (target / CUSTOM_PATH_POINTER).is_file()
        ):
            if new_title and new_title.strip():
                raise FileExistsError(
                    f"Project already exists for title '{title}' ({slug})"
                )
            if not confirm_overwrite:
                raise RestoreConflictError(
                    (
                        f"Project already exists at {target}. "
                        "Re-restore with confirm_overwrite=true to delete and replace, "
                        "or pass new_title to restore as a new project."
                    ),
                    path=str(target),
                    title=str(config.get("title", title)),
                    slug=slug,
                )
            # Owner-only overwrite
            from app.auth import require_project_owner
            from app.fs.project import ProjectService

            existing = ProjectService(settings).get(slug)
            require_project_owner(str(existing.get("owner") or ""))
            # Unlink custom content only if it lived under projects_dir; never
            # wipe an external custom path on restore-overwrite.
            try:
                content = resolve_project(slug, settings)
            except FileNotFoundError:
                content = target
            if content.resolve() != target.resolve() and content.is_dir():
                library = settings.manuscripts_dir.resolve()
                try:
                    in_library = content.resolve().is_relative_to(library)
                except (OSError, ValueError):
                    in_library = False
                if in_library:
                    shutil.rmtree(content)
            if target.exists():
                shutil.rmtree(target)
            overwritten = True

        # Restores land in the manuscript library with local WAL and git.
        config["slug"] = slug
        config["title"] = title
        config["shared"] = False
        config.pop("shared_manual", None)
        # Next read-write open migrates leftover in-scene break pills.
        config.pop("scene_breaks_as_scenes", None)
        # Every restore lands on this install, so the current user becomes owner.
        config["owner"] = settings.user_name
        config_path = project_src / PROJECT_CONFIG_NAME
        config_path.write_text(
            json.dumps(config, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        from app.fs.paths import allocate_manuscript_dir, wal_dir, write_custom_path_pointer

        content = allocate_manuscript_dir(title, settings)
        # Stage beside the library under a short name so Windows paths stay
        # within reach of tools that still honor MAX_PATH.
        staging = settings.manuscripts_dir / ".rq-restoring"
        if staging.exists():
            shutil.rmtree(staging)
        shutil.copytree(project_src, staging)
        staging.rename(content)

        target.mkdir(parents=True, exist_ok=True)
        write_custom_path_pointer(slug, content, settings)
        wal_dir(slug, settings)

        bundled_git = content / ".git"
        local_git = target / ".git"
        bundle = content / "_meta" / "rq-git.bundle"
        if bundled_git.is_dir():
            shutil.move(str(bundled_git), str(local_git))
            from dulwich.repo import Repo

            repo = Repo(controldir=str(local_git), worktree=str(content))
            git_config = repo.get_config()
            git_config.set((b"core",), b"worktree", str(content).encode("utf-8"))
            git_config.write_to_path()
        elif bundle.is_file():
            from app.fs.gitops import import_git_bundle

            import_git_bundle(slug, settings, update_worktree=False)
        else:
            from app.fs.gitops import init_project_repo

            init_project_repo(
                slug, author_user_id=settings.user_name, settings=settings
            )

        return RestoreResult(
            slug=slug,
            title=str(config.get("title", title)),
            path=str(content),
            overwritten=overwritten,
            config=config,
        )


def _validate_backup_comment(comment: bytes) -> None:
    """Accept ``RubyQuill-backup;…`` or empty/absent (legacy); reject other comments."""
    if not comment:
        return
    if comment.startswith(BACKUP_ZIP_COMMENT_PREFIX):
        return
    raise RestoreValidationError(
        "Not a RubyQuill backup (unrecognized zip comment). "
        "Expected comment starting with 'RubyQuill-backup;'."
    )


def _extract_archive(archive: Path | BinaryIO, dest: Path) -> None:
    try:
        with zipfile.ZipFile(archive, "r") as zf:
            _validate_backup_comment(zf.comment or b"")
            _safe_extract(zf, dest)
    except zipfile.BadZipFile as exc:
        raise RestoreValidationError("Not a valid zip archive") from exc


def _safe_extract(zf: zipfile.ZipFile, dest: Path) -> None:
    dest = dest.resolve()
    for info in zf.infolist():
        name = info.filename
        if name.startswith("/") or ".." in Path(name).parts:
            raise RestoreValidationError(f"Unsafe path in archive: {name}")
        target = (dest / name).resolve()
        if not str(target).startswith(str(dest)):
            raise RestoreValidationError(f"Unsafe path in archive: {name}")
    zf.extractall(dest)


def _find_project_root(extracted: Path) -> Path:
    direct = extracted / PROJECT_CONFIG_NAME
    if direct.is_file():
        return extracted
    children = [p for p in extracted.iterdir() if not p.name.startswith(".")]
    if len(children) == 1 and children[0].is_dir():
        nested = children[0] / PROJECT_CONFIG_NAME
        if nested.is_file():
            return children[0]
    for path in extracted.rglob(PROJECT_CONFIG_NAME):
        return path.parent
    raise RestoreValidationError(
        f"Archive missing required {PROJECT_CONFIG_NAME}"
    )


def _read_project_config(project_src: Path) -> dict[str, Any]:
    path = project_src / PROJECT_CONFIG_NAME
    if not path.is_file():
        raise RestoreValidationError(f"Archive missing required {PROJECT_CONFIG_NAME}")
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise RestoreValidationError("Invalid project config")
    return data
