"""One-time move from combined project folders to the split layout."""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path

from dulwich.repo import Repo

from app.app_config import (
    default_manuscripts_dir,
    default_projects_dir,
    load_app_config,
    update_app_config,
)
from app.config import Settings, settings_from_app_config
from app.fs.paths import CUSTOM_PATH_POINTER, PROJECT_CONFIG_NAME, manuscript_folder_name

logger = logging.getLogger(__name__)

LAYOUT_VERSION = 2


class LayoutMigrationError(RuntimeError):
    """A project could not be moved to the split layout."""


def migrate_library(settings: Settings | None = None) -> Settings:
    """Move combined projects into manuscripts_dir and local state into projects_dir.

    Safe to call repeatedly. Writes ``layout_version`` only after every project
    has moved. A failure leaves that project's old tree in place.
    """
    cfg = load_app_config(create_if_missing=False)
    if int(cfg.get("layout_version") or 1) >= LAYOUT_VERSION:
        if settings is not None:
            return settings
        return settings_from_app_config(create_if_missing=False)

    old_root = Path(str(cfg["projects_dir"])).expanduser()
    local_root = default_projects_dir()
    manuscripts = default_manuscripts_dir()
    manuscripts.mkdir(parents=True, exist_ok=True)
    local_root.mkdir(parents=True, exist_ok=True)

    _finish_incomplete(local_root)

    if old_root.is_dir():
        for child in sorted(old_root.iterdir()):
            if not child.is_dir():
                continue
            if child.name in {"sessions"} or child.name.startswith("."):
                continue
            try:
                _migrate_child(child, local_root, manuscripts)
            except Exception as exc:
                raise LayoutMigrationError(
                    f"Could not migrate project folder {child}: {exc}"
                ) from exc

    update_app_config(
        {
            "projects_dir": str(local_root.resolve()),
            "manuscripts_dir": str(manuscripts.resolve()),
            "layout_version": LAYOUT_VERSION,
        }
    )
    return settings_from_app_config(create_if_missing=False)


def _journal_path(local_root: Path, slug: str) -> Path:
    return local_root / f".migrating-{slug}.json"


def _finish_incomplete(local_root: Path) -> None:
    for journal in sorted(local_root.glob(".migrating-*.json")):
        try:
            data = json.loads(journal.read_text(encoding="utf-8"))
            slug = str(data["slug"])
            manuscript = Path(str(data["manuscript"]))
            staging = local_root / f".migrating-{slug}"
            dest_local = local_root / slug
            if staging.is_dir() and not dest_local.exists():
                staging.rename(dest_local)
            if dest_local.is_dir() and manuscript.is_dir():
                _write_pointer_and_worktree(dest_local, manuscript)
            journal.unlink(missing_ok=True)
            leftover = local_root / f".migrating-{slug}"
            if leftover.is_dir() and dest_local.is_dir():
                shutil.rmtree(leftover)
        except Exception as exc:
            raise LayoutMigrationError(
                f"Could not finish interrupted migration {journal}: {exc}"
            ) from exc


def _migrate_child(child: Path, local_root: Path, manuscripts: Path) -> None:
    pointer = child / CUSTOM_PATH_POINTER
    config_here = child / PROJECT_CONFIG_NAME
    if pointer.is_file():
        _relocate_local(child, local_root)
        return
    if not config_here.is_file():
        return

    with open(config_here, encoding="utf-8") as fh:
        data = json.load(fh)
    title = str(data.get("title") or child.name)
    slug = child.name
    dest_local = local_root / slug
    if dest_local.exists() and dest_local.resolve() != child.resolve():
        raise LayoutMigrationError(f"Local folder already exists: {dest_local}")

    manuscript = _manuscript_destination(title, manuscripts)
    staging_local = local_root / f".migrating-{slug}"
    if staging_local.exists():
        shutil.rmtree(staging_local)
    staging_local.mkdir(parents=True)
    journal = _journal_path(local_root, slug)
    journal.write_text(
        json.dumps(
            {"slug": slug, "manuscript": str(manuscript), "source": str(child)},
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    wal = child / "_wal"
    git_dir = child / ".git"
    if wal.is_dir():
        shutil.move(str(wal), str(staging_local / "_wal"))
    if git_dir.is_dir():
        shutil.move(str(git_dir), str(staging_local / ".git"))

    if manuscript.exists():
        raise LayoutMigrationError(f"Manuscript folder already exists: {manuscript}")
    manuscript.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(child), str(manuscript))

    if dest_local.exists() and dest_local.resolve() != staging_local.resolve():
        raise LayoutMigrationError(f"Local folder already exists: {dest_local}")
    staging_local.rename(dest_local)
    _write_pointer_and_worktree(dest_local, manuscript)
    journal.unlink(missing_ok=True)
    logger.info("Migrated project %s to %s", slug, manuscript)


def _write_pointer_and_worktree(local: Path, manuscript: Path) -> None:
    pointer_path = local / CUSTOM_PATH_POINTER
    pointer_path.write_text(
        json.dumps({"target_path": str(manuscript.resolve())}, indent=2) + "\n",
        encoding="utf-8",
    )
    control = local / ".git"
    if control.is_dir():
        repo = Repo(controldir=str(control), worktree=str(manuscript))
        git_config = repo.get_config()
        git_config.set(
            (b"core",), b"worktree", str(manuscript.resolve()).encode("utf-8")
        )
        git_config.write_to_path()


def _relocate_local(child: Path, local_root: Path) -> None:
    dest = local_root / child.name
    if child.resolve() == dest.resolve():
        return
    if dest.exists():
        raise LayoutMigrationError(f"Local folder already exists: {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(child), str(dest))


def _manuscript_destination(title: str, manuscripts: Path) -> Path:
    base = manuscript_folder_name(title)
    candidate = manuscripts / base
    if not candidate.exists():
        return candidate
    index = 2
    while True:
        candidate = manuscripts / f"{base} ({index})"
        if not candidate.exists():
            return candidate
        index += 1
