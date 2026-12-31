"""Atomic file writes via temp + fsync + POSIX rename."""

from __future__ import annotations

import os
import re
import tempfile
import time
from pathlib import Path

# WinError 5 (access denied) and 32 (sharing violation) occur when another
# handle is open on the destination; POSIX rename does not have this limit.
_WIN_REPLACE_RETRY_ERRORS = frozenset({5, 32})


_BLOCK_TAGS = (
    "p",
    "blockquote",
    "hr",
    "aside",
    "div",
    "h1",
    "h2",
    "h3",
    "h4",
    "ul",
    "ol",
    "li",
    "pre",
)


def _win_long_path(path: Path) -> str:
    """Return a path string that can exceed the legacy Windows MAX_PATH limit."""
    text = os.path.abspath(str(path))
    if os.name != "nt" or text.startswith("\\\\?\\"):
        return text
    if text.startswith("\\\\"):
        return "\\\\?\\UNC\\" + text[2:]
    return "\\\\?\\" + text


def fs_path(path: Path | str) -> str:
    """Filesystem path string, using the Windows long-path prefix when needed."""
    return _win_long_path(Path(path))


def path_is_file(path: Path | str) -> bool:
    return os.path.isfile(fs_path(path))


def path_is_dir(path: Path | str) -> bool:
    return os.path.isdir(fs_path(path))


def path_exists(path: Path | str) -> bool:
    return os.path.exists(fs_path(path))


def path_mkdir(path: Path | str) -> None:
    os.makedirs(fs_path(path), exist_ok=True)


def path_open(path: Path | str, mode: str = "r", encoding: str = "utf-8"):
    return open(fs_path(path), mode, encoding=encoding)


def path_glob(directory: Path, pattern: str) -> list[Path]:
    """List *directory* children matching *pattern*, including long Windows paths."""
    import glob as glob_mod

    root = Path(directory)
    matches = glob_mod.glob(os.path.join(fs_path(root), pattern))
    out: list[Path] = []
    for match in matches:
        name = os.path.basename(match)
        out.append(root / name)
    return out


def path_unlink(path: Path | str, *, missing_ok: bool = False) -> None:
    try:
        os.unlink(fs_path(path))
    except FileNotFoundError:
        if not missing_ok:
            raise


def path_iterdir(directory: Path) -> list[Path]:
    root = Path(directory)
    try:
        names = os.listdir(fs_path(root))
    except FileNotFoundError:
        return []
    return [root / name for name in names]


def path_rmdir(path: Path | str) -> None:
    os.rmdir(fs_path(path))


def path_walk_dirs(root: Path, name_suffix: str) -> list[Path]:
    """Return directories under *root* whose names end with *name_suffix*."""
    found: list[Path] = []
    start = fs_path(root)
    prefix = "\\\\?\\"
    unc_prefix = "\\\\?\\UNC\\"
    for dirpath, dirnames, _filenames in os.walk(start):
        for name in dirnames:
            if not name.endswith(name_suffix):
                continue
            raw = os.path.join(dirpath, name)
            if raw.startswith(unc_prefix):
                raw = "\\\\" + raw[len(unc_prefix) :]
            elif raw.startswith(prefix):
                raw = raw[len(prefix) :]
            found.append(Path(raw))
    return found


def replace_file(src: str | Path, dst: str | Path) -> None:
    """Replace *dst* with *src*, retrying Windows sharing violations."""
    src_s = os.fspath(src)
    dst_s = os.fspath(dst)
    attempts = 25 if os.name == "nt" else 1
    delay = 0.005
    for attempt in range(attempts):
        try:
            os.replace(src_s, dst_s)
            # #region agent log
            if attempt:
                try:
                    import json as _json, time as _time
                    _payload = {"sessionId": "3d4fbc", "runId": "post-fix", "hypothesisId": "A", "location": "atomic.py:replace_file", "message": "os.replace succeeded after retry", "data": {"attempts": attempt + 1, "dst_name": os.path.basename(dst_s)}, "timestamp": int(_time.time() * 1000)}
                    with open(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-3d4fbc.log", "a", encoding="utf-8") as _fh:
                        _fh.write(_json.dumps(_payload) + "\n")
                except Exception:
                    pass
            # #endregion
            return
        except OSError as exc:
            winerror = getattr(exc, "winerror", None)
            retryable = os.name == "nt" and (
                isinstance(exc, PermissionError) or winerror in _WIN_REPLACE_RETRY_ERRORS
            )
            if not retryable or attempt == attempts - 1:
                raise
            # #region agent log
            try:
                import json as _json, time as _time
                _payload = {"sessionId": "3d4fbc", "runId": "post-fix", "hypothesisId": "A", "location": "atomic.py:replace_file", "message": "os.replace retry", "data": {"attempt": attempt + 1, "winerror": winerror, "exc_type": type(exc).__name__, "dst_name": os.path.basename(dst_s)}, "timestamp": int(_time.time() * 1000)}
                with open(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-3d4fbc.log", "a", encoding="utf-8") as _fh:
                    _fh.write(_json.dumps(_payload) + "\n")
            except Exception:
                pass
            # #endregion
            time.sleep(delay)
            delay = min(delay * 1.7, 0.05)


def atomic_write_text(path: Path, content: str, encoding: str = "utf-8") -> None:
    """Write *content* to *path* atomically.

    Writes to a unique sibling temp (``.<name>.*.tmp``), fsyncs, then
    ``os.replace`` onto *path*. Unique temps avoid races when two writers
    target the same path concurrently (e.g. React Strict Mode double-fetch).
    """
    path = Path(path)
    parent = path.parent
    parent_fs = _win_long_path(parent)
    os.makedirs(parent_fs, exist_ok=True)

    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=parent_fs,
    )
    tmp_fs = tmp_name
    target_fs = _win_long_path(path)
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="\n") as fh:
            fh.write(content)
            if not content.endswith("\n"):
                fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        # #region agent log
        if "jobs" in path.parts:
            try:
                import json as _json, time as _time, threading as _threading
                _payload = {"sessionId": "3d4fbc", "runId": "pre-fix", "hypothesisId": "A,B,D,E", "location": "atomic.py:atomic_write_text", "message": "before os.replace", "data": {"os_name": os.name, "target_exists": os.path.exists(target_fs), "tmp_exists": os.path.exists(tmp_fs), "target_has_long_prefix": str(target_fs).startswith("\\\\?\\"), "path_name": path.name, "thread": _threading.current_thread().name, "tid": _threading.get_ident()}, "timestamp": int(_time.time() * 1000)}
                with open(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-3d4fbc.log", "a", encoding="utf-8") as _fh:
                    _fh.write(_json.dumps(_payload) + "\n")
            except Exception:
                pass
        # #endregion
        replace_file(tmp_fs, target_fs)
    except Exception as exc:
        # #region agent log
        try:
            import json as _json, time as _time, threading as _threading
            _winerr = getattr(exc, "winerror", None)
            _probe = {}
            try:
                with open(target_fs, "r", encoding="utf-8") as _rf:
                    _rf.read(1)
                _probe["dest_readable"] = True
            except Exception as _pe:
                _probe["dest_readable"] = False
                _probe["dest_read_err"] = type(_pe).__name__
            _payload = {"sessionId": "3d4fbc", "runId": "pre-fix", "hypothesisId": "A,B,C,D,E", "location": "atomic.py:atomic_write_text", "message": "os.replace failed", "data": {"exc_type": type(exc).__name__, "errno": getattr(exc, "errno", None), "winerror": _winerr, "strerror": str(exc), "tmp_exists": os.path.exists(tmp_fs), "target_exists": os.path.exists(target_fs), "path_name": path.name, "thread": _threading.current_thread().name, "tid": _threading.get_ident(), **_probe}, "timestamp": int(_time.time() * 1000)}
            with open(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-3d4fbc.log", "a", encoding="utf-8") as _fh:
                _fh.write(_json.dumps(_payload) + "\n")
        except Exception:
            pass
        # #endregion
        try:
            os.unlink(tmp_fs)
        except OSError:
            pass
        raise

    # Best-effort directory fsync so the rename itself is durable.
    try:
        dir_fd = os.open(parent_fs, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except OSError:
        pass


def pretty_print_scene_html(
    scene_id: str,
    title: str,
    meta_filename: str,
    body_html: str,
) -> str:
    """Serialize a scene as pretty, one-block-per-line HTML with RQ header."""
    from app.fs.footnotes import migrate_legacy_footnotes_html, pretty_footnotes_block

    header = (
        f'<!-- rq:scene id="{scene_id}" title="{_escape_attr(title)}" '
        f'meta="{meta_filename}" -->'
    )
    migrated = migrate_legacy_footnotes_html(body_html.strip())
    body = pretty_footnotes_block(_normalize_block_lines(migrated))
    if body:
        return f"{header}\n{body}\n"
    return f"{header}\n"


def _escape_attr(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


_PRE_BLOCK_RE = re.compile(r"<pre\b[^>]*>.*?</pre>", re.I | re.S)


def _normalize_block_lines(html: str) -> str:
    """Ensure top-level block elements sit on their own lines for clean diffs."""
    if not html:
        return ""

    stashed: list[str] = []

    def _stash_pre(match: re.Match[str]) -> str:
        stashed.append(match.group(0))
        return f'<pre data-rq-pre-stash="{len(stashed) - 1}"></pre>'

    protected = _PRE_BLOCK_RE.sub(_stash_pre, html.strip())

    # Collapse runs of whitespace between tags, then put each block on its line.
    compacted = re.sub(r">\s+<", "><", protected)
    tag_alt = "|".join(_BLOCK_TAGS)
    # Insert newlines before opening block tags (except at start) and after closing.
    compacted = re.sub(rf"(?<!^)(<(?:{tag_alt})\b)", r"\n\1", compacted, flags=re.I)
    compacted = re.sub(rf"(</(?:{tag_alt})>)(?!$)", r"\1\n", compacted, flags=re.I)
    # Self-closing / void hr
    compacted = re.sub(r"(<hr\b[^>]*/?>)(?!$)", r"\1\n", compacted, flags=re.I)

    lines = [ln.strip() for ln in compacted.splitlines() if ln.strip()]
    result = "\n".join(lines)
    for index, original in enumerate(stashed):
        result = result.replace(
            f'<pre data-rq-pre-stash="{index}"></pre>',
            original,
        )
    return result
