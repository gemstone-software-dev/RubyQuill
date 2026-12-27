"""Compile-time generator stamp for HTML, EPUB, PDF, and DOCX exports."""

from __future__ import annotations

import html
import re

from app import __version__

_HEAD_OPEN_RE = re.compile(r"<head\b[^>]*>", re.I)
_GENERATOR_META_RE = re.compile(
    r"<meta\b[^>]*\bname\s*=\s*['\"]generator['\"]",
    re.I,
)


def compile_generator() -> str:
    """Return the shared export generator string for this app version."""
    return f"RubyQuill {__version__} by Gemstone Software (rubyquill.org)"


def generator_meta_tag() -> str:
    """HTML/XHTML ``meta name=generator`` tag for the current compile."""
    content = html.escape(compile_generator(), quote=True)
    return f'<meta name="generator" content="{content}" />'


def ensure_html_generator_meta(document: str) -> str:
    """Insert the generator meta tag into ``<head>`` when it is missing."""
    text = document or ""
    if _GENERATOR_META_RE.search(text):
        return text
    match = _HEAD_OPEN_RE.search(text)
    if not match:
        return text
    tag = generator_meta_tag()
    return f"{text[: match.end()]}\n  {tag}{text[match.end() :]}"
