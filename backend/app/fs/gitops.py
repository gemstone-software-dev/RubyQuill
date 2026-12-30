"""Git auto-commit helpers and shared-mode Dulwich bundles."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional

from dulwich import porcelain
from dulwich.bundle import create_bundle_from_repo, write_bundle
from dulwich.objects import Blob, Commit, Tree
from dulwich.repo import Repo

from app.config import Settings, get_settings
from app.fs.atomic import atomic_write_text
from app.fs.paths import (
    git_controldir,
    has_custom_path,
    project_content_dir,
    project_local_dir,
    resolve_project,
)

_AUTHOR_EMAIL = "local@rubyquill.org"

BUNDLE_NAME = "rq-git.bundle"
BUNDLE_INC_NAME = "rq-git.inc.bundle"
BUNDLE_META_NAME = "rq-git.json"


@dataclass
class CommitResult:
    committed: bool
    message: str
    sha: Optional[str] = None


@dataclass
class BundleImportResult:
    status: Literal["noop", "fast_forward", "initialized", "diverged", "missing"]
    local_sha: Optional[str]
    imported_sha: Optional[str]
    conflict_branch: Optional[str] = None


def _identity(user_id: str) -> bytes:
    return f"{user_id} <{_AUTHOR_EMAIL}>".encode("utf-8")


def _is_dirty(status: porcelain.GitStatus) -> bool:
    staged = status.staged
    return bool(staged.get("add") or staged.get("delete") or staged.get("modify"))


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def open_project_repo(
    project_slug: str,
    settings: Settings | None = None,
) -> Repo:
    """Open the project repo with correct controldir / worktree for custom paths."""
    settings = settings or get_settings()
    content = resolve_project(project_slug, settings)
    control = git_controldir(project_slug, settings)
    if not control.exists():
        raise FileNotFoundError(f"Git directory missing: {control}")
    if has_custom_path(project_slug, settings):
        return Repo(controldir=str(control), worktree=str(content))
    return Repo(str(content))


def init_project_repo(
    project_slug: str,
    *,
    author_user_id: str = "local_admin",
    settings: Settings | None = None,
) -> str:
    """Initialize a git repo for the project and create the initial commit.

    For custom-path projects the control dir is machine-local and the work tree
    is the content directory.
    """
    settings = settings or get_settings()
    content = project_content_dir(project_slug, settings)
    identity = _identity(author_user_id)

    local = project_local_dir(project_slug, settings)
    local.mkdir(parents=True, exist_ok=True)
    control = local / ".git"
    if control.exists():
        raise FileExistsError(f"Git repo already exists: {control}")
    Repo.init(str(local))
    # Dulwich init created local/.git with worktree=local; point it at content.
    repo = Repo(controldir=str(control), worktree=str(content))
    config = repo.get_config()
    config.set((b"core",), b"worktree", str(content).encode("utf-8"))
    config.write_to_path()
    porcelain.add(repo)
    sha = porcelain.commit(
        repo,
        message=b"Initial RubyQuill project",
        author=identity,
        committer=identity,
    )
    sha_text = sha.decode("ascii")
    _publish_after_commit(
        project_slug,
        user_name=author_user_id,
        reason="create",
        settings=settings,
    )
    return sha_text


def auto_commit(
    user_id: str,
    project_slug: str,
    summary: str = "periodic save",
    settings: Settings | None = None,
) -> CommitResult:
    """Stage all changes and create an auto-checkpoint commit if dirty."""
    settings = settings or get_settings()
    return commit_project(
        project_slug, summary=summary, author_user_id=user_id, settings=settings
    )


def commit_project(
    project_slug: str,
    summary: str = "periodic save",
    author_user_id: str = "local_admin",
    settings: Settings | None = None,
) -> CommitResult:
    settings = settings or get_settings()
    try:
        repo = open_project_repo(project_slug, settings)
    except FileNotFoundError:
        return CommitResult(committed=False, message="Not a git repository")

    porcelain.add(repo)
    status = porcelain.status(repo)
    if not _is_dirty(status):
        return CommitResult(committed=False, message="Nothing to commit")

    msg = f"Auto-checkpoint: {summary}"
    identity = _identity(author_user_id)
    sha = porcelain.commit(
        repo,
        message=msg.encode("utf-8"),
        author=identity,
        committer=identity,
    )
    sha_text = sha.decode("ascii")
    _publish_after_commit(
        project_slug,
        user_name=author_user_id,
        reason=summary,
        settings=settings,
    )
    return CommitResult(committed=True, message=msg, sha=sha_text)


def head_sha(project_slug: str, settings: Settings | None = None) -> Optional[str]:
    """Return the current HEAD commit SHA, or None if unavailable."""
    settings = settings or get_settings()
    try:
        repo = open_project_repo(project_slug, settings)
        return repo.head().decode("ascii")
    except Exception:
        return None


def head_sha_at_root(root: Path) -> Optional[str]:
    """Legacy helper: HEAD when ``root`` is a normal (non-split) project root."""
    git_dir = root / ".git"
    if not git_dir.exists():
        return None
    try:
        repo = Repo(str(root))
        return repo.head().decode("ascii")
    except Exception:
        return None


def read_blob_at_commit(
    project_slug: str, commit_sha: str, relpath: str, settings: Settings | None = None
) -> Optional[bytes]:
    """Read a blob at ``relpath`` (posix, relative to content root) from ``commit_sha``."""
    settings = settings or get_settings()
    try:
        repo = open_project_repo(project_slug, settings)
    except FileNotFoundError:
        return None
    try:
        obj = repo[commit_sha.encode("ascii")]
    except KeyError:
        return None
    if not isinstance(obj, Commit):
        return None
    tree = repo[obj.tree]
    if not isinstance(tree, Tree):
        return None

    parts = [p for p in relpath.replace("\\", "/").split("/") if p and p != "."]
    current: Tree = tree
    for i, part in enumerate(parts):
        key = part.encode("utf-8")
        try:
            _mode, sha = current[key]
        except KeyError:
            return None
        child = repo[sha]
        if i == len(parts) - 1:
            if isinstance(child, Blob):
                return child.data
            return None
        if not isinstance(child, Tree):
            return None
        current = child
    return None


def find_named_blob_at_commit(
    project_slug: str, commit_sha: str, filename: str, settings: Settings | None = None
) -> Optional[bytes]:
    """Depth-first search the commit tree for a blob whose basename is ``filename``."""
    settings = settings or get_settings()
    try:
        repo = open_project_repo(project_slug, settings)
    except FileNotFoundError:
        return None
    try:
        obj = repo[commit_sha.encode("ascii")]
    except KeyError:
        return None
    if not isinstance(obj, Commit):
        return None
    tree_obj = repo[obj.tree]
    if not isinstance(tree_obj, Tree):
        return None

    target = filename.encode("utf-8")

    def walk(tree: Tree) -> Optional[bytes]:
        for entry in tree.items():
            name = entry.path
            sha = entry.sha
            child = repo[sha]
            if isinstance(child, Blob) and name == target:
                return child.data
            if isinstance(child, Tree):
                found = walk(child)
                if found is not None:
                    return found
        return None

    return walk(tree_obj)


def bundle_paths(
    project_slug: str, settings: Settings | None = None
) -> tuple[Path, Path]:
    content = project_content_dir(project_slug, settings)
    meta = content / "_meta"
    meta.mkdir(parents=True, exist_ok=True)
    return meta / BUNDLE_NAME, meta / BUNDLE_META_NAME


def incremental_bundle_path(
    project_slug: str, settings: Settings | None = None
) -> Path:
    bundle_path, _meta_path = bundle_paths(project_slug, settings)
    return bundle_path.with_name(BUNDLE_INC_NAME)


def history_is_missing(
    project_slug: str, settings: Settings | None = None
) -> bool:
    """True when this machine has neither a local repo nor a synced bundle."""
    settings = settings or get_settings()
    control = git_controldir(project_slug, settings)
    bundle_path, _meta_path = bundle_paths(project_slug, settings)
    return (not control.exists()) and (not bundle_path.is_file())


def _head_refs(repo: Repo) -> list[bytes]:
    existing_refs: list[bytes] = []
    for ref in (b"refs/heads/master", b"refs/heads/main"):
        if ref in repo.refs:
            existing_refs.append(ref)
    if not existing_refs:
        existing_refs = [r for r in repo.refs.keys() if r.startswith(b"refs/heads/")]
    return existing_refs


def _write_bundle_file(path: Path, bundle: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "wb") as fh:
        write_bundle(fh, bundle)
        fh.flush()
    tmp.replace(path)


def publish_git_bundle(
    project_slug: str,
    *,
    user_name: str,
    machine_name: str,
    reason: str,
    settings: Settings | None = None,
    prerequisites: list[bytes] | None = None,
) -> dict[str, Any]:
    """Write the history bundle into the manuscript folder.

    The first publish stores a full ``rq-git.bundle``. Later publishes keep that
    full bundle current and also write an incremental bundle whose prerequisite
    is the previously published tip.
    """
    settings = settings or get_settings()
    repo = open_project_repo(project_slug, settings)
    tip = repo.head().decode("ascii")
    refs = _head_refs(repo)
    previous = read_bundle_meta(project_slug, settings)
    previous_sha = str((previous or {}).get("git_sha") or "")

    bundle_path, meta_path = bundle_paths(project_slug, settings)
    full = create_bundle_from_repo(repo, refs=refs or None, prerequisites=None)
    _write_bundle_file(bundle_path, full)

    incremental = False
    inc_path = incremental_bundle_path(project_slug, settings)
    prereq = prerequisites
    if prereq is None and previous_sha and previous_sha != tip:
        prereq = [previous_sha.encode("ascii")]
    if prereq:
        try:
            inc = create_bundle_from_repo(
                repo, refs=refs or None, prerequisites=prereq
            )
            _write_bundle_file(inc_path, inc)
            incremental = True
        except Exception:
            incremental = False
            inc_path.unlink(missing_ok=True)
    else:
        inc_path.unlink(missing_ok=True)

    meta = {
        "git_sha": tip,
        "base_sha": previous_sha or tip,
        "incremental": incremental,
        "created_at": _now_iso(),
        "machine_name": machine_name,
        "user_name": user_name,
        "reason": reason,
    }
    atomic_write_text(
        meta_path, json.dumps(meta, indent=2, ensure_ascii=False) + "\n"
    )
    return meta


def _publish_after_commit(
    project_slug: str,
    *,
    user_name: str,
    reason: str,
    settings: Settings,
) -> None:
    try:
        publish_git_bundle(
            project_slug,
            user_name=user_name,
            machine_name=settings.machine_name,
            reason=reason,
            settings=settings,
        )
    except Exception:
        # The commit already succeeded. A later commit or restore point retries.
        pass


def read_bundle_meta(
    project_slug: str, settings: Settings | None = None
) -> Optional[dict[str, Any]]:
    _bundle_path, meta_path = bundle_paths(project_slug, settings)
    if not meta_path.is_file():
        return None
    with open(meta_path, encoding="utf-8") as fh:
        return json.load(fh)


def _point_head_without_checkout(repo: Repo, sha: str) -> None:
    """Move HEAD to *sha* and leave the working tree untouched."""
    oid = sha.encode("ascii")
    target = b"refs/heads/master"
    if b"refs/heads/main" in repo.refs and b"refs/heads/master" not in repo.refs:
        target = b"refs/heads/main"
    repo.refs[target] = oid
    repo.refs.set_symbolic_ref(b"HEAD", target)


def import_git_bundle(
    project_slug: str,
    settings: Settings | None = None,
    *,
    update_worktree: bool = True,
) -> BundleImportResult:
    """Fetch shared bundle into local repo; fast-forward or diverge to conflict branch."""
    settings = settings or get_settings()
    bundle_path, meta_path = bundle_paths(project_slug, settings)
    if not bundle_path.is_file() or not meta_path.is_file():
        tip = head_sha(project_slug, settings)
        return BundleImportResult(
            status="missing", local_sha=tip, imported_sha=None
        )

    with open(meta_path, encoding="utf-8") as fh:
        meta = json.load(fh)
    imported_sha = str(meta.get("git_sha") or "")
    if not imported_sha:
        tip = head_sha(project_slug, settings)
        return BundleImportResult(
            status="missing", local_sha=tip, imported_sha=None
        )

    # Ensure local repo exists (e.g. after link on second machine)
    control = git_controldir(project_slug, settings)
    content = resolve_project(project_slug, settings)
    if not control.exists():
        local = project_local_dir(project_slug, settings)
        local.mkdir(parents=True, exist_ok=True)
        if has_custom_path(project_slug, settings):
            Repo.init(str(local))
            repo = Repo(controldir=str(control), worktree=str(content))
            config = repo.get_config()
            config.set((b"core",), b"worktree", str(content).encode("utf-8"))
            config.write_to_path()
        else:
            porcelain.init(str(content))
            repo = open_project_repo(project_slug, settings)

        porcelain.fetch(repo, remote_location=str(bundle_path))
        inc_path = incremental_bundle_path(project_slug, settings)
        if inc_path.is_file():
            try:
                porcelain.fetch(repo, remote_location=str(inc_path))
            except Exception:
                pass
        # Point master/main at imported tip if possible
        try:
            if update_worktree:
                porcelain.reset(repo, "hard", imported_sha)
            else:
                _point_head_without_checkout(repo, imported_sha)
        except Exception:
            pass
        return BundleImportResult(
            status="initialized",
            local_sha=imported_sha,
            imported_sha=imported_sha,
        )

    repo = open_project_repo(project_slug, settings)
    local = head_sha(project_slug, settings)

    if local == imported_sha:
        return BundleImportResult(
            status="noop", local_sha=local, imported_sha=imported_sha
        )

    porcelain.fetch(repo, remote_location=str(bundle_path))
    inc_path = incremental_bundle_path(project_slug, settings)
    if inc_path.is_file():
        try:
            porcelain.fetch(repo, remote_location=str(inc_path))
        except Exception:
            pass

    if local is None:
        try:
            porcelain.reset(repo, "hard", imported_sha)
        except Exception:
            pass
        return BundleImportResult(
            status="initialized",
            local_sha=imported_sha,
            imported_sha=imported_sha,
        )

    # Ancestor checks
    try:
        if porcelain.is_ancestor(
            repo, local.encode("ascii"), imported_sha.encode("ascii")
        ):
            porcelain.reset(repo, "hard", imported_sha)
            return BundleImportResult(
                status="fast_forward",
                local_sha=imported_sha,
                imported_sha=imported_sha,
            )
    except Exception:
        pass

    try:
        if porcelain.is_ancestor(
            repo, imported_sha.encode("ascii"), local.encode("ascii")
        ):
            # Local is ahead of published checkpoint — keep local
            return BundleImportResult(
                status="noop", local_sha=local, imported_sha=imported_sha
            )
    except Exception:
        pass

    # Diverged — keep local HEAD, store import on conflict branch
    branch = f"rq-conflict/{imported_sha[:12]}"
    try:
        porcelain.branch_create(repo, branch, objectish=imported_sha, force=True)
    except Exception:
        # Ref may already exist
        pass
    return BundleImportResult(
        status="diverged",
        local_sha=local,
        imported_sha=imported_sha,
        conflict_branch=branch,
    )
