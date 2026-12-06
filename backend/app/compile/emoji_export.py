"""Emoji cluster scan + COLRv1 subset helpers for HTML export."""

from __future__ import annotations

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
