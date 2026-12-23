"""Atomic file writes via temp + fsync + POSIX rename."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path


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


def atomic_write_text(path: Path, content: str, encoding: str = "utf-8") -> None:
    """Write *content* to *path* atomically.

    Writes to a unique sibling temp (``.<name>.*.tmp``), fsyncs, then
    ``os.replace`` onto *path*. Unique temps avoid races when two writers
    target the same path concurrently (e.g. React Strict Mode double-fetch).
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=str(path.parent),
    )
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="\n") as fh:
            fh.write(content)
            if not content.endswith("\n"):
                fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise

    # Best-effort directory fsync so the rename itself is durable.
    try:
        dir_fd = os.open(str(path.parent), os.O_RDONLY)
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
