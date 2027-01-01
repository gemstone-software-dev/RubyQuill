"""Path helpers for XDG projects_dir, custom content dirs, and URL-encoded slugs."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote, unquote

from app.config import Settings, get_settings
from app.fs.atomic import path_is_file_retry

PROJECT_CONFIG_NAME = "rq.project_config.json"
CUSTOM_PATH_POINTER = ".rq.custom.path.json"


def title_to_slug(title: str) -> str:
    """URL-encode a project title for use as a directory / API slug.

    Spaces become ``%20`` so ``My Novel`` and ``My_Novel`` remain distinct.
    """
    cleaned = title.strip()
    if not cleaned:
        raise ValueError("Project title must not be empty")
    slug = quote(cleaned, safe="")
    validate_slug(slug)
    return slug


def normalize_api_slug(path_param: str) -> str:
    """Re-quote a Starlette-decoded path segment to the on-disk slug form."""
    # Starlette may decode %20 -> space once; re-encode with the same rules.
    return title_to_slug(unquote(path_param))


def validate_slug(slug: str) -> None:
    if not slug or slug in {".", ".."}:
        raise ValueError("Invalid project slug")
    if "/" in slug or "\\" in slug or "\0" in slug:
        raise ValueError("Invalid project slug")


def projects_root(settings: Settings | None = None) -> Path:
    root = (settings or get_settings()).projects_dir
    root.mkdir(parents=True, exist_ok=True)
    return root


def project_local_dir(slug: str, settings: Settings | None = None) -> Path:
    """Machine-local project directory under ``projects_dir`` (WAL, pointer, local git)."""
    validate_slug(slug)
    return projects_root(settings) / slug


def project_root(slug: str, settings: Settings | None = None) -> Path:
    """Alias for :func:`project_local_dir` (legacy name)."""
    return project_local_dir(slug, settings)


def custom_path_pointer(slug: str, settings: Settings | None = None) -> Path:
    return project_local_dir(slug, settings) / CUSTOM_PATH_POINTER


def read_custom_target(
    slug: str, settings: Settings | None = None
) -> Path | None:
    """Return absolute custom content path if the local pointer exists."""
    ptr = custom_path_pointer(slug, settings)
    if not ptr.is_file():
        return None
    with open(ptr, encoding="utf-8") as fh:
        data = json.load(fh)
    raw = data.get("target_path")
    if not raw or not isinstance(raw, str):
        raise ValueError(f"Invalid custom path pointer for {slug}")
    return Path(raw).expanduser().resolve()


def write_custom_path_pointer(
    slug: str,
    target_path: Path | str,
    settings: Settings | None = None,
) -> Path:
    """Write ``.rq.custom.path.json`` under the local project dir."""
    local = project_local_dir(slug, settings)
    local.mkdir(parents=True, exist_ok=True)
    target = Path(target_path).expanduser().resolve()
    ptr = local / CUSTOM_PATH_POINTER
    ptr.write_text(
        json.dumps({"target_path": str(target)}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return ptr


def has_custom_path(slug: str, settings: Settings | None = None) -> bool:
    return custom_path_pointer(slug, settings).is_file()


def manuscripts_root(settings: Settings | None = None) -> Path:
    root = (settings or get_settings()).manuscripts_dir
    root.mkdir(parents=True, exist_ok=True)
    return root


def manuscript_folder_name(title: str) -> str:
    """Filesystem folder name from a project title."""
    cleaned = "".join(
        " " if (ch in '<>:"/\\|?*' or ord(ch) < 32) else ch for ch in title
    )
    cleaned = " ".join(cleaned.split()).strip(" .")
    reserved = {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
    if not cleaned or cleaned.upper() in reserved:
        cleaned = "Untitled"
    return cleaned


def allocate_unused_dir(parent: Path, title: str) -> Path:
    """Pick an unused folder under *parent* for *title*.

    Same names as the default manuscript folder: the title, then ``Title (2)``.
    """
    base = manuscript_folder_name(title)
    candidate = parent / base
    if not candidate.exists():
        return candidate
    index = 2
    while True:
        candidate = parent / f"{base} ({index})"
        if not candidate.exists():
            return candidate
        index += 1


def allocate_manuscript_dir(title: str, settings: Settings | None = None) -> Path:
    """Pick an unused folder under manuscripts_dir for *title*."""
    return allocate_unused_dir(manuscripts_root(settings), title)


def project_content_dir(
    slug: str,
    settings: Settings | None = None,
    *,
    must_exist: bool = False,
) -> Path:
    """Portable/synced project content (config, manuscript, locks, bundles)."""
    custom = read_custom_target(slug, settings)
    path = custom if custom is not None else project_local_dir(slug, settings)
    if must_exist and not path.is_dir():
        raise FileNotFoundError(f"Project content not found: {slug}")
    return path


def ensure_content_relative(
    slug: str,
    candidate: Path,
    settings: Settings | None = None,
) -> Path:
    """Resolve ``candidate`` and require it stays under the content dir."""
    root = project_content_dir(slug, settings).resolve()
    resolved = candidate.resolve()
    if not resolved.is_relative_to(root):
        raise ValueError(f"Path escapes project content dir: {candidate}")
    return resolved


def wal_dir(slug: str, settings: Settings | None = None) -> Path:
    """Machine-local WAL directory (never inside a cloud-synced content folder)."""
    path = project_local_dir(slug, settings) / "_wal"
    path.mkdir(parents=True, exist_ok=True)
    return path


def git_controldir(slug: str, settings: Settings | None = None) -> Path:
    """Git control directory. Split projects keep ``.git`` in the local folder."""
    if has_custom_path(slug, settings):
        return project_local_dir(slug, settings) / ".git"
    return project_content_dir(slug, settings) / ".git"


def resolve_project(
    slug: str,
    settings: Settings | None = None,
    *,
    must_exist: bool = True,
) -> Path:
    """Resolve to the **content** directory (portable manuscript tree).

    For custom-path projects the content dir may live outside ``projects_dir``.
    Existence checks look for ``rq.project_config.json`` in the content dir;
    the local dir (and pointer) must also exist when a custom path is used.
    """
    validate_slug(slug)
    local = project_local_dir(slug, settings)
    custom = has_custom_path(slug, settings)
    if custom:
        if must_exist and not local.is_dir():
            raise FileNotFoundError(f"Project not found: {slug}")
        content = project_content_dir(slug, settings)
        if must_exist and not content.is_dir():
            raise FileNotFoundError(f"Project content not found: {slug}")
        cfg = content / PROJECT_CONFIG_NAME
        if must_exist and not path_is_file_retry(cfg):
            # #region agent log
            try:
                import json as _json, os as _os, time as _time
                _ptr = custom_path_pointer(slug, settings)
                _time.sleep(0.02)
                _payload = {"sessionId": "e3e12c", "runId": "pre-fix", "hypothesisId": "B,F,G", "location": "paths.py:resolve_project", "message": "custom project config missing", "data": {"slug": slug, "cfg": str(cfg), "cfg_is_file": cfg.is_file(), "cfg_exists": cfg.exists(), "cfg_os_exists": _os.path.exists(str(cfg)), "cfg_is_file_after_20ms": cfg.is_file(), "content_is_dir": content.is_dir(), "ptr_is_file": _ptr.is_file(), "local_cfg_is_file": (local / PROJECT_CONFIG_NAME).is_file(), "content_names": sorted(p.name for p in content.iterdir())[:30] if content.is_dir() else []}, "timestamp": int(_time.time() * 1000)}
                with open(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-e3e12c.log", "a", encoding="utf-8") as _fh:
                    _fh.write(_json.dumps(_payload) + "\n")
            except Exception:
                pass
            # #endregion
            raise FileNotFoundError(f"Project config missing: {slug}")
        return content

    path = local
    if must_exist and not path.is_dir():
        # #region agent log
        try:
            import json as _json, time as _time
            _payload = {"sessionId": "e3e12c", "runId": "pre-fix", "hypothesisId": "B,G", "location": "paths.py:resolve_project", "message": "project dir missing", "data": {"slug": slug, "custom": custom, "path": str(path), "ptr_is_file": custom_path_pointer(slug, settings).is_file()}, "timestamp": int(_time.time() * 1000)}
            with open(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-e3e12c.log", "a", encoding="utf-8") as _fh:
                _fh.write(_json.dumps(_payload) + "\n")
        except Exception:
            pass
        # #endregion
        raise FileNotFoundError(f"Project not found: {slug}")
    if must_exist and not path_is_file_retry(path / PROJECT_CONFIG_NAME):
        # #region agent log
        try:
            import json as _json, os as _os, time as _time
            _cfg = path / PROJECT_CONFIG_NAME
            _ptr = custom_path_pointer(slug, settings)
            _time.sleep(0.02)
            _payload = {"sessionId": "e3e12c", "runId": "pre-fix", "hypothesisId": "B,G", "location": "paths.py:resolve_project", "message": "local project config missing", "data": {"slug": slug, "custom": custom, "cfg": str(_cfg), "cfg_is_file_after_20ms": _cfg.is_file(), "ptr_is_file": _ptr.is_file(), "ptr_is_file_after": _ptr.is_file(), "local_names": sorted(p.name for p in path.iterdir())[:30] if path.is_dir() else []}, "timestamp": int(_time.time() * 1000)}
            with open(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-e3e12c.log", "a", encoding="utf-8") as _fh:
                _fh.write(_json.dumps(_payload) + "\n")
        except Exception:
            pass
        # #endregion
        raise FileNotFoundError(f"Project config missing: {slug}")
    return path


def project_config_path(slug: str, settings: Settings | None = None) -> Path:
    return resolve_project(slug, settings) / PROJECT_CONFIG_NAME


def is_project_shared(slug: str, settings: Settings | None = None) -> bool:
    """True when project config has ``shared: true``."""
    cfg_path = project_config_path(slug, settings)
    if not cfg_path.is_file():
        return False
    with open(cfg_path, encoding="utf-8") as fh:
        data = json.load(fh)
    return bool(data.get("shared"))
