"""Filesystem engine: projects, trees, locks, WAL, git, backup/restore."""

from app.fs.atomic import atomic_write_text, pretty_print_scene_html
from app.fs.backup_restore import backup_project, restore_project
from app.fs.gitops import auto_commit
from app.fs.lock import ForceAcquireResult, LockInfo, LockService
from app.fs.project import ProjectService, create_project_layout
from app.fs.scenes import SceneService
from app.fs.tree import ManuscriptTree, load_manuscript_tree
from app.fs.wal import WalService

__all__ = [
    "ForceAcquireResult",
    "LockInfo",
    "LockService",
    "ManuscriptTree",
    "ProjectService",
    "SceneService",
    "WalService",
    "atomic_write_text",
    "auto_commit",
    "backup_project",
    "create_project_layout",
    "load_manuscript_tree",
    "pretty_print_scene_html",
    "restore_project",
]
