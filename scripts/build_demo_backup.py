#!/usr/bin/env python3
"""Build a restoreable RubyQuill demo backup from the Cinder Crown short story.

Creates a temporary project via the filesystem engine, fills manuscript + Story
Bible content, then writes a ``RubyQuill-backup;v1`` zip (with recovery kit).

Usage (from repo root)::

    backend/.venv/bin/python scripts/build_demo_backup.py
    backend/.venv/bin/python scripts/build_demo_backup.py -o demos/
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = REPO_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from app.app_config import save_app_config  # noqa: E402
from app.config import reload_settings  # noqa: E402
from app.demo.cinder_crown import (  # noqa: E402
    TITLE,
    USER_ID,
    seed_project,
)
from app.fs.backup_restore import (  # noqa: E402
    backup_download_filename,
    backup_project,
)
from app.fs.paths import title_to_slug  # noqa: E402


def build_backup(output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="rq-demo-") as tmp:
        tmp_path = Path(tmp)
        xdg_config = tmp_path / "config"
        xdg_data = tmp_path / "data"
        projects = xdg_data / "RubyQuill"
        projects.mkdir(parents=True)
        xdg_config.mkdir(parents=True)

        os.environ["XDG_CONFIG_HOME"] = str(xdg_config)
        os.environ["XDG_DATA_HOME"] = str(xdg_data)

        save_app_config(
            {
                "projects_dir": str(projects),
                "user_name": USER_ID,
                "machine_name": "demo-builder",
                "lock_stale": "30m",
                "session_cookie_max_age": "30d",
                "session_store_ttl": "5w",
                "git_auto_commit": "10m",
                "wal_checkpoint_interval_seconds": 30,
            }
        )
        settings = reload_settings()
        seed_project(settings=settings, user_id=USER_ID)
        slug = title_to_slug(TITLE)

        zip_path = backup_project(slug, settings=settings)
        dest = output_dir / backup_download_filename(TITLE)
        if dest.exists():
            dest.unlink()
        shutil.copy2(zip_path, dest)
        zip_path.unlink(missing_ok=True)
        return dest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=REPO_ROOT / "demos",
        help="Directory for the backup zip (default: demos/)",
    )
    args = parser.parse_args(argv)
    print(build_backup(args.output_dir.resolve()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
