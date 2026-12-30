"""`.zip` backup / restore tests."""

from __future__ import annotations

import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.config import Settings
from app.fs.backup_restore import (
    BACKUP_ZIP_COMMENT,
    RECOVERY_KIT_FILES,
    RestoreConflictError,
    RestoreValidationError,
    backup_download_filename,
    backup_project,
    restore_project,
)
from app.fs.paths import PROJECT_CONFIG_NAME
from app.fs.project import create_project_layout


def test_backup_download_filename_utc_date():
    when = datetime(2025, 11, 30, 15, 0, tzinfo=timezone.utc)
    assert backup_download_filename("My Novel", when) == "My Novel-2025-11-30.zip"
    assert (
        backup_download_filename("  Nested/Name  ", when)
        == "Nested Name-2025-11-30.zip"
    )


def test_backup_and_restore_create(settings: Settings, user_id: str):
    root = create_project_layout(user_id, title="Backup Me", settings=settings)
    slug = json.loads((root / PROJECT_CONFIG_NAME).read_text(encoding="utf-8"))["slug"]
    archive = backup_project(slug, settings=settings)
    assert archive.suffix == ".zip"

    with zipfile.ZipFile(archive, "r") as zf:
        assert zf.comment == BACKUP_ZIP_COMMENT
        names = set(zf.namelist())
        for kit in RECOVERY_KIT_FILES:
            assert kit in names

    import shutil

    shutil.rmtree(root)
    from app.fs.paths import project_local_dir

    shutil.rmtree(project_local_dir(slug, settings), ignore_errors=True)
    result = restore_project(archive, confirm_overwrite=False, settings=settings)
    assert result.slug == slug
    assert result.overwritten is False
    restored = __import__("app.fs.paths", fromlist=["project_content_dir"]).project_content_dir(slug, settings)
    assert (restored / PROJECT_CONFIG_NAME).is_file()
    cfg = json.loads((restored / PROJECT_CONFIG_NAME).read_text(encoding="utf-8"))
    assert "scene_breaks_as_scenes" not in cfg
    for kit in RECOVERY_KIT_FILES:
        assert not (restored / kit).exists()


def test_restore_reassigns_owner_to_current_user(settings: Settings, user_id: str):
    """A restore keeps the byline and gives ownership to this install."""
    root = create_project_layout(user_id, title="Foreign Novel", settings=settings)
    slug = json.loads((root / PROJECT_CONFIG_NAME).read_text(encoding="utf-8"))["slug"]
    cfg_path = root / PROJECT_CONFIG_NAME
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["owner"] = "Other Author"
    cfg["author"] = "Pen Name"
    cfg_path.write_text(
        json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    archive = backup_project(slug, settings=settings)

    import shutil

    shutil.rmtree(root)
    from app.fs.paths import project_local_dir

    shutil.rmtree(project_local_dir(slug, settings), ignore_errors=True)
    result = restore_project(archive, confirm_overwrite=False, settings=settings)
    assert result.overwritten is False
    assert result.config["owner"] == settings.user_name
    assert result.config["author"] == "Pen Name"
    restored_cfg = json.loads(
        (__import__("app.fs.paths", fromlist=["project_content_dir"]).project_content_dir(slug, settings) / PROJECT_CONFIG_NAME).read_text(
            encoding="utf-8"
        )
    )
    assert restored_cfg["owner"] == settings.user_name
    assert restored_cfg["author"] == "Pen Name"


def test_restore_conflict_requires_confirm(settings: Settings, user_id: str):
    root = create_project_layout(user_id, title="Conflict Novel", settings=settings)
    slug = json.loads((root / PROJECT_CONFIG_NAME).read_text(encoding="utf-8"))["slug"]
    archive = backup_project(slug, settings=settings)

    with pytest.raises(RestoreConflictError) as excinfo:
        restore_project(archive, confirm_overwrite=False, settings=settings)
    assert excinfo.value.slug == slug
    assert "confirm_overwrite" in excinfo.value.warning

    result = restore_project(archive, confirm_overwrite=True, settings=settings)
    assert result.overwritten is True
    assert result.slug == slug


def test_restore_rejects_wrong_zip_comment(settings: Settings, user_id: str, tmp_path: Path):
    root = create_project_layout(user_id, title="Comment Guard", settings=settings)
    archive = backup_project(
        json.loads((root / PROJECT_CONFIG_NAME).read_text(encoding="utf-8"))["slug"],
        settings=settings,
    )

    bad = tmp_path / "not-rq.zip"
    with zipfile.ZipFile(archive, "r") as src, zipfile.ZipFile(bad, "w") as dst:
        dst.comment = b"something-else"
        for info in src.infolist():
            dst.writestr(info, src.read(info.filename))

    with pytest.raises(RestoreValidationError, match="zip comment"):
        restore_project(bad, confirm_overwrite=True, settings=settings)


def test_restore_accepts_legacy_empty_comment(
    settings: Settings, user_id: str, tmp_path: Path
):
    root = create_project_layout(user_id, title="Legacy Zip", settings=settings)
    slug = json.loads((root / PROJECT_CONFIG_NAME).read_text(encoding="utf-8"))["slug"]
    archive = backup_project(slug, settings=settings)

    legacy = tmp_path / "legacy.zip"
    with zipfile.ZipFile(archive, "r") as src, zipfile.ZipFile(legacy, "w") as dst:
        dst.comment = b""
        for info in src.infolist():
            if Path(info.filename).name in RECOVERY_KIT_FILES:
                continue
            dst.writestr(info, src.read(info.filename))

    import shutil

    shutil.rmtree(root)
    from app.fs.paths import project_local_dir

    shutil.rmtree(project_local_dir(slug, settings), ignore_errors=True)
    result = restore_project(legacy, confirm_overwrite=False, settings=settings)
    assert result.slug == slug
    assert (__import__("app.fs.paths", fromlist=["project_content_dir"]).project_content_dir(slug, settings) / PROJECT_CONFIG_NAME).is_file()
