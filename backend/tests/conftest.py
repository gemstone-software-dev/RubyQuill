"""Pytest fixtures — isolate XDG config + projects_dir under temp paths."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.app_config import save_app_config  # noqa: E402
from app.config import Settings, get_settings  # noqa: E402
from app.demo.cinder_crown import seed_project  # noqa: E402
from app.fs.paths import PROJECT_CONFIG_NAME  # noqa: E402
from app.fs.project import create_project_layout  # noqa: E402


def _import_app_with_temp_dirs() -> None:
    """Import ``app.main`` without loading, or migrating, the developer's library.

    The import reads settings, and most test modules do it before any fixture runs.
    """
    with tempfile.TemporaryDirectory() as tmp, pytest.MonkeyPatch.context() as patch:
        for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
            patch.setenv(name, tmp)
        import app.main  # noqa: F401

        get_settings.cache_clear()


_import_app_with_temp_dirs()


def pytest_configure(config: pytest.Config) -> None:
    """Keep Windows temp trees short enough for nested manuscript paths."""
    if os.name != "nt" or config.option.basetemp:
        return
    # Title folders plus ``*.annotations/<uuid>.json`` sit just over MAX_PATH
    # under the default user Temp tree when LongPathsEnabled is off.
    short_root = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "rq"
    config.option.basetemp = str(short_root)


@pytest.fixture(autouse=True)
def isolate_xdg_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep derived-font cache writes out of the developer cache directory."""
    xdg_cache = tmp_path / "cache"
    xdg_cache.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("XDG_CACHE_HOME", str(xdg_cache))


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    get_settings.cache_clear()

    xdg_config = tmp_path / "config"
    xdg_data = tmp_path / "data"
    xdg_cache = tmp_path / "cache"
    # Keep project roots short: Windows MAX_PATH is easy to exceed once
    # manuscript folders use the project title instead of the URL slug.
    projects = tmp_path / "p"
    manuscripts = tmp_path / "m"
    projects.mkdir(parents=True)
    manuscripts.mkdir(parents=True)
    xdg_config.mkdir(parents=True)
    xdg_cache.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_config))
    monkeypatch.setenv("XDG_DATA_HOME", str(xdg_data))
    monkeypatch.setenv("XDG_CACHE_HOME", str(xdg_cache))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir(exist_ok=True)

    save_app_config(
        {
            "projects_dir": str(projects),
            "manuscripts_dir": str(manuscripts),
            "layout_version": 2,
            "lock_stale": "30m",
            "session_cookie_max_age": "30d",
            "session_store_ttl": "5w",
            "git_auto_commit": "10m",
            "wal_checkpoint_interval_seconds": 30,
        }
    )

    s = Settings(
        projects_dir=projects,
        manuscripts_dir=manuscripts,
        user_name="local_admin",
        default_user_id="local_admin",
        machine_name="test-host",
        lock_stale_seconds=1800,
        wal_checkpoint_interval_seconds=30,
        wal_idle_flush_seconds=45,
        wal_max_flush_seconds=180,
        lock_request_timeout_seconds=45,
        lock_sync_wait_seconds=90,
        lock_heartbeat_disk_seconds=120,
        git_auto_commit_interval_seconds=600,
        session_cookie_max_age_seconds=30 * 24 * 3600,
        session_store_ttl_seconds=5 * 7 * 24 * 3600,
    )

    def _get() -> Settings:
        return s

    modules = [
        "app.config",
        "app.auth",
        "app.fs.paths",
        "app.fs.project",
        "app.fs.lock",
        "app.fs.sessions",
        "app.fs.wal",
        "app.fs.scenes",
        "app.fs.gitops",
        "app.fs.sync_detect",
        "app.fs.backup_restore",
        "app.fs.cloud_backup",
        "app.fs.trash",
        "app.fs.tree",
        "app.fs.annotations",
        "app.api.annotations",
        "app.fs.lore",
        "app.fs.ops_wal",
        "app.fs.lineage",
        "app.fs.ops_recover",
        "app.fs.chapter_edit",
        "app.fs.break_migrate",
        "app.fs.scene_operations",
        "app.fs.backup_restore",
        "app.fs.restore_points",
        "app.fs.epub_matter",
        "app.main",
        "app.api.projects",
        "app.api.scenes",
        "app.api.config_routes",
        "app.api.session_routes",
        "app.api.ws",
    ]
    for mod_name in modules:
        mod = sys.modules.get(mod_name)
        if mod is not None and hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", _get)

    monkeypatch.setattr("app.config.get_settings", _get)
    # auth imports get_settings by name at module load
    import app.auth as auth_mod

    monkeypatch.setattr(auth_mod, "get_settings", _get)
    return s


@pytest.fixture
def user_id() -> str:
    return "local_admin"


@pytest.fixture
def project(settings: Settings, user_id: str) -> dict:
    root = create_project_layout(
        user_id,
        title="Test Manuscript",
        settings=settings,
    )
    with open(root / PROJECT_CONFIG_NAME, encoding="utf-8") as fh:
        return json.load(fh)


@pytest.fixture
def cinder_crown_project(settings: Settings, user_id: str) -> dict:
    """Full Ashes of the Cinder Crown manuscript + lore for compile/integration."""
    return seed_project(settings=settings, user_id=user_id)
