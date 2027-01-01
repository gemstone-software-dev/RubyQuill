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
# ReplaceFileW can also make the destination briefly missing (WinError 2).
_WIN_READ_RETRY_ERRORS = frozenset({2, 5, 32})
_WIN_SHARE_ALL = 0x00000001 | 0x00000002 | 0x00000004  # READ | WRITE | DELETE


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


def path_is_file_retry(path: Path | str) -> bool:
    """True if *path* is a file, retrying Windows misses during atomic replace."""
    attempts = 25 if os.name == "nt" else 1
    delay = 0.005
    for attempt in range(attempts):
        if path_is_file(path) or Path(path).is_file():
            return True
        if attempt == attempts - 1:
            return False
        time.sleep(delay)
        delay = min(delay * 1.7, 0.05)
    return False


def path_is_dir(path: Path | str) -> bool:
    return os.path.isdir(fs_path(path))


def path_exists(path: Path | str) -> bool:
    return os.path.exists(fs_path(path))


def path_mkdir(path: Path | str) -> None:
    os.makedirs(fs_path(path), exist_ok=True)


def _win_kernel32():
    import ctypes

    return ctypes.WinDLL("kernel32", use_last_error=True)


def _win_open_read_shared(path: str, encoding: str = "utf-8"):
    """Open *path* for reading with FILE_SHARE_DELETE so ReplaceFile can proceed."""
    import ctypes
    import msvcrt
    from ctypes import wintypes

    kernel32 = _win_kernel32()
    create_file = kernel32.CreateFileW
    create_file.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    create_file.restype = wintypes.HANDLE
    handle = create_file(
        path,
        0x80000000,  # GENERIC_READ
        _WIN_SHARE_ALL,
        None,
        3,  # OPEN_EXISTING
        0x80,  # FILE_ATTRIBUTE_NORMAL
        None,
    )
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY)
    except Exception:
        kernel32.CloseHandle(handle)
        raise
    return os.fdopen(fd, "r", encoding=encoding)


def _win_replace_existing(src: str, dst: str) -> None:
    """Replace an existing *dst* with *src* using ReplaceFileW."""
    import ctypes
    from ctypes import wintypes

    kernel32 = _win_kernel32()
    replace = kernel32.ReplaceFileW
    replace.argtypes = [
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.LPVOID,
    ]
    replace.restype = wintypes.BOOL
    if not replace(dst, src, None, 0, None, None):
        raise ctypes.WinError(ctypes.get_last_error())


def path_open(path: Path | str, mode: str = "r", encoding: str = "utf-8"):
    if os.name == "nt" and mode == "r":
        return _win_open_read_shared(fs_path(path), encoding)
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
            if os.name == "nt" and os.path.exists(dst_s):
                _win_replace_existing(src_s, dst_s)
            else:
                os.replace(src_s, dst_s)
            return
        except OSError as exc:
            winerror = getattr(exc, "winerror", None)
            retryable = os.name == "nt" and (
                isinstance(exc, PermissionError) or winerror in _WIN_REPLACE_RETRY_ERRORS
            )
            # #region agent log
            try:
                import json as _json, time as _time
                _payload = {"sessionId": "e3e12c", "runId": "pre-fix", "hypothesisId": "A,C", "location": "atomic.py:replace_file", "message": "replace failed", "data": {"attempt": attempt + 1, "attempts": attempts, "winerror": winerror, "exc_type": type(exc).__name__, "retryable": retryable, "dst_exists": os.path.exists(dst_s), "src_exists": os.path.exists(src_s), "dst_name": os.path.basename(dst_s)}, "timestamp": int(_time.time() * 1000)}
                with open(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-e3e12c.log", "a", encoding="utf-8") as _fh:
                    _fh.write(_json.dumps(_payload) + "\n")
            except Exception:
                pass
            # #endregion
            if not retryable or attempt == attempts - 1:
                raise
            time.sleep(delay)
            delay = min(delay * 1.7, 0.05)


def read_text_retry(path: Path | str, encoding: str = "utf-8") -> str:
    """Read *path*, retrying Windows sharing violations during atomic replace."""
    attempts = 25 if os.name == "nt" else 1
    delay = 0.005
    last_exc: OSError | None = None
    for attempt in range(attempts):
        try:
            with path_open(path, encoding=encoding) as fh:
                return fh.read()
        except OSError as exc:
            last_exc = exc
            retryable = os.name == "nt" and (
                isinstance(exc, (PermissionError, FileNotFoundError))
                or getattr(exc, "winerror", None) in _WIN_READ_RETRY_ERRORS
            )
            # #region agent log
            try:
                import json as _json, time as _time
                _p = Path(path)
                _payload = {"sessionId": "e3e12c", "runId": "pre-fix", "hypothesisId": "A,E", "location": "atomic.py:read_text_retry", "message": "read failed", "data": {"attempt": attempt + 1, "attempts": attempts, "winerror": getattr(exc, "winerror", None), "exc_type": type(exc).__name__, "retryable": retryable, "final": (not retryable) or attempt == attempts - 1, "path_exists": os.path.exists(str(_p)), "path_name": _p.name}, "timestamp": int(_time.time() * 1000)}
                with open(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-e3e12c.log", "a", encoding="utf-8") as _fh:
                    _fh.write(_json.dumps(_payload) + "\n")
            except Exception:
                pass
            # #endregion
            if not retryable or attempt == attempts - 1:
                raise
            time.sleep(delay)
            delay = min(delay * 1.7, 0.05)
    assert last_exc is not None
    raise last_exc


def atomic_write_text(path: Path, content: str, encoding: str = "utf-8") -> None:
    """Write *content* to *path* atomically.

    Writes to a unique sibling temp (``.<name>.*.tmp``), fsyncs, then
    replaces *path*. Unique temps avoid races when two writers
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
        replace_file(tmp_fs, target_fs)
    except Exception:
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
