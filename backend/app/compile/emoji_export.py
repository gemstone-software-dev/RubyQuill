"""Emoji cluster scan, EPUB outline-font embed, and COLRv1 subset helpers."""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Literal

from app.fs.fonts import (
    DEFAULT_EMOJI_EXPORT,
    DEFAULT_EMOJI_FONT_COLOR,
    DEFAULT_EMOJI_FONT_MONO,
    EMOJI_EXPORT_MODES,
)

EmojiMode = Literal["color", "mono"]

# Flags | keycaps | pictographic (+ ZWJ / VS16 / skin tone) sequences.
_EMOJI_CLUSTER_RE = re.compile(
    "(?:"
    "[\U0001F1E6-\U0001F1FF]{2}"
    "|"
    "[#*0-9]\uFE0F?\u20E3"
    "|"
    "(?:"
    "[\U0001F300-\U0001FAFF\u2600-\u27BF\U0001F000-\U0001F02F"
    "\U0001F0A0-\U0001F0FF\u00A9\u00AE\u203C\u2049\u2122\u2139"
    "\u2194-\u2199\u21A9-\u21AA\u231A-\u231B\u2328\u23CF"
    "\u23E9-\u23F3\u23F8-\u23FA\u24C2\u25AA-\u25AB\u25B6\u25C0"
    "\u25FB-\u25FE\u2614-\u2615\u2648-\u2653\u267F\u2693\u26A1"
    "\u26AA-\u26AB\u26BD-\u26BE\u26C4-\u26C5\u26CE\u26D4\u26EA"
    "\u26F2-\u26F3\u26F5\u26FA\u26FD\u2702\u2708\u2709\u270F\u2712"
    "\u2714\u2716\u271D\u2721\u2733-\u2734\u2744\u2747\u274C\u274E"
    "\u2753-\u2755\u2757\u2763-\u2764\u2795-\u2797\u27A1\u27B0\u27BF"
    "\u2934-\u2935\u2B05-\u2B07\u2B1B-\u2B1C\u2B50\u2B55\u3030\u303D"
    "\u3297\u3299]"
    "\uFE0F?"
    "(?:[\U0001F3FB-\U0001F3FF])?"
    "(?:\u200D"
    "(?:"
    "[\U0001F300-\U0001FAFF\u2600-\u27BF\u00A9\u00AE]"
    "\uFE0F?"
    "(?:[\U0001F3FB-\U0001F3FF])?"
    "|"
    "\u2640|\u2642"
    "\uFE0F?"
    ")"
    ")*"
    ")"
    ")"
)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def html_to_text(chunk: str) -> str:
    parser = _TextExtractor()
    try:
        parser.feed(chunk or "")
        parser.close()
    except Exception:
        return re.sub(r"<[^>]+>", " ", chunk or "")
    return "".join(parser.parts)


def collect_emoji_clusters(html_chunks: list[str]) -> set[str]:
    found: set[str] = set()
    for chunk in html_chunks:
        text = html_to_text(chunk)
        for match in _EMOJI_CLUSTER_RE.finditer(text):
            found.add(match.group(0))
    return found


def resolve_emoji_fonts(config: dict[str, Any] | None) -> tuple[str, str, str]:
    cfg = config or {}
    mono = cfg.get("emoji_font_mono")
    if not isinstance(mono, str) or not mono.strip():
        mono = DEFAULT_EMOJI_FONT_MONO
    color = cfg.get("emoji_font_color")
    if not isinstance(color, str) or not color.strip():
        color = DEFAULT_EMOJI_FONT_COLOR
    mode = cfg.get("emoji_export")
    if mode not in EMOJI_EXPORT_MODES:
        mode = DEFAULT_EMOJI_EXPORT
    return mono.strip(), color.strip(), str(mode)


def resolve_emoji_export_mode(
    emoji_export: str,
    *,
    target: str = "html",
) -> EmojiMode:
    """Map project emoji_export to color|mono for a compile target."""
    if emoji_export == "mono":
        return "mono"
    if emoji_export == "color":
        return "color"
    # auto
    if target == "html":
        return "color"
    return "mono"


def subset_colrv1_to_woff2(
    *,
    master_ttf_or_woff2: Path,
    text: str,
    dest_woff2: Path,
) -> Path:
    """Subset a COLRv1 master to ``text`` and write WOFF2 to ``dest_woff2``."""
    from fontTools.subset import Options, Subsetter
    from fontTools.ttLib import TTFont

    if not master_ttf_or_woff2.is_file():
        raise FileNotFoundError(master_ttf_or_woff2)
    if not text:
        raise ValueError("subset text is empty")

    options = Options()
    options.layout_features = ["*"]
    options.glyph_names = True
    options.notdef_outline = True
    options.retain_gids = False
    options.ignore_missing_glyphs = True
    options.ignore_missing_unicodes = True

    font = TTFont(master_ttf_or_woff2)
    subsetter = Subsetter(options=options)
    subsetter.populate(text=text)
    subsetter.subset(font)
    dest_woff2.parent.mkdir(parents=True, exist_ok=True)
    font.flavor = "woff2"
    font.save(str(dest_woff2))
    font.close()
    return dest_woff2


# Tags whose text is not chapter content (a span inside <title> is invalid).
_SKIP_TEXT_TAGS = frozenset({"title", "script", "style"})
_VOID_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)
_HTML_TAG_RE = re.compile(
    r"<!--.*?-->|<!\[CDATA\[.*?\]\]>|<(?:[^>\"']|\"[^\"]*\"|'[^']*')*>",
    re.S,
)
_TAG_NAME_RE = re.compile(r"^<\s*(/?)\s*([A-Za-z][A-Za-z0-9]*)")


def wrap_emoji_spans(fragment: str, *, family: str) -> str:
    """Wrap each emoji cluster in a span whose only face is ``family``.

    Kindle applies an embedded font to emoji when that face is named on the
    element itself, and ignores a fallback list. Text inside ``<title>``,
    ``<script>``, ``<style>``, and attributes is left alone.
    """
    if not fragment or not family.strip():
        return fragment or ""
    quoted = html.escape(family.strip(), quote=True)
    style = (
        f"font-family: &quot;{quoted}&quot;; "
        "font-style: normal; font-weight: normal"
    )

    def _repl_text(text: str) -> str:
        def _one(match: re.Match[str]) -> str:
            return f'<span class="rq-emoji" style="{style}">{match.group(0)}</span>'

        return _EMOJI_CLUSTER_RE.sub(_one, text)

    parts: list[str] = []
    skip: list[str] = []
    pos = 0
    for match in _HTML_TAG_RE.finditer(fragment):
        text = fragment[pos : match.start()]
        parts.append(_repl_text(text) if not skip else text)
        tag = match.group(0)
        parts.append(tag)
        pos = match.end()
        name_match = _TAG_NAME_RE.match(tag)
        if not name_match:
            continue
        closing, name = name_match.group(1), name_match.group(2).lower()
        if closing:
            if skip and skip[-1] == name:
                skip.pop()
            continue
        if tag.rstrip().endswith("/>") or name in _VOID_TAGS:
            continue
        is_emoji_span = name == "span" and "rq-emoji" in tag
        if name in _SKIP_TEXT_TAGS or is_emoji_span:
            skip.append(name)
    tail = fragment[pos:]
    parts.append(_repl_text(tail) if not skip else tail)
    return "".join(parts)


def build_emoji_outline_ttf(
    *,
    woff2_paths: list[Path],
    text: str,
    dest_ttf: Path,
    family: str,
) -> Path:
    """Merge outline WOFF2 splits that cover ``text`` and write one TrueType file.

    The bundled Noto Emoji face is unicode-range WOFF2. Kindle Previewer does
    not use WOFF2, so EPUB embeds a subset TrueType (OpenType glyf) font.
    """
    from fontTools.merge import Merger
    from fontTools.subset import Options, Subsetter
    from fontTools.ttLib import TTFont

    if not text:
        raise ValueError("subset text is empty")
    if not woff2_paths:
        raise FileNotFoundError("no emoji outline fonts")

    codepoints = {ord(ch) for ch in text}
    owned: list[Any] = []
    merged: Any = None
    try:
        chosen: list[Any] = []
        for path in woff2_paths:
            font = TTFont(path)
            font.flavor = None
            owned.append(font)
            cmap = font.getBestCmap() or {}
            if codepoints.intersection(cmap):
                chosen.append(font)
        if not chosen:
            raise FileNotFoundError("no emoji outline covers the used clusters")
        merged = chosen[0] if len(chosen) == 1 else Merger().merge(chosen)

        options = Options()
        options.layout_features = ["*"]
        options.glyph_names = True
        options.notdef_outline = True
        options.ignore_missing_glyphs = True
        options.ignore_missing_unicodes = True
        subsetter = Subsetter(options=options)
        subsetter.populate(text=text)
        subsetter.subset(merged)
        _rename_font_family(merged, family)
        merged.flavor = None
        dest_ttf.parent.mkdir(parents=True, exist_ok=True)
        merged.save(str(dest_ttf))
        return dest_ttf
    finally:
        seen: set[int] = set()
        for font in owned:
            font.close()
            seen.add(id(font))
        if merged is not None and id(merged) not in seen:
            merged.close()


def _rename_font_family(font: Any, family: str) -> None:
    """Point name IDs at ``family`` so the reader binds the CSS face."""
    name = font["name"]
    ps = re.sub(r"[^A-Za-z0-9]", "", family)[:63] or "Emoji"
    for name_id, value in ((1, family), (4, family), (6, ps), (16, family)):
        records = [rec for rec in name.names if rec.nameID == name_id]
        if not records:
            name.setName(value, name_id, 3, 1, 0x409)
            continue
        for rec in records:
            name.setName(value, name_id, rec.platformID, rec.platEncID, rec.langID)


def resolve_colrv1_master(core_root: Path | None) -> Path | None:
    """Prefer raw TTF master; fall back to committed WOFF2."""
    if core_root is None:
        return None
    ttf = core_root / "NotoColorEmoji" / "Noto-COLRv1.ttf"
    if ttf.is_file():
        return ttf
    woff2 = core_root / "NotoColorEmoji" / "NotoColorEmoji.woff2"
    if woff2.is_file():
        return woff2
    return None
