"""Emoji cluster scan, EPUB SVG substitution, and COLRv1 subset helpers."""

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
# Text-default emoji (UTS #51), including the copyright template's ©, count
# only with VS16 so furniture like "© 2026" does not pull in emoji fonts.
_TEXT_DEFAULT_EMOJI = (
    "[\u00A9\u00AE\u203C\u2049\u2122\u2139\u2194-\u2199\u21A9-\u21AA"
    "\u2328\u23CF\u23ED-\u23EF\u23F1-\u23F2\u23F8-\u23FA\u24C2\u25AA-\u25AB"
    "\u25B6\u25C0\u25FB-\u25FC\u2600-\u2604\u260E\u2611\u2618\u261D\u2620"
    "\u2622-\u2623\u2626\u262A\u262E-\u262F\u2638-\u263A\u2640\u2642"
    "\u265F-\u2660\u2663\u2665-\u2666\u2668\u267B\u267E\u2692\u2694-\u2697"
    "\u2699\u269B-\u269C\u26A0\u26A7\u26B0-\u26B1\u26C8\u26CF\u26D1\u26D3"
    "\u26E9\u26F0-\u26F1\u26F4\u26F7-\u26F9\u2702\u2708-\u2709\u270C-\u270D"
    "\u270F\u2712\u2714\u2716\u271D\u2721\u2733-\u2734\u2744\u2747"
    "\u2763-\u2764\u27A1\u2934-\u2935\u2B05-\u2B07\u3030\u303D\u3297\u3299"
    "\U0001F321\U0001F324-\U0001F32C\U0001F336\U0001F37D\U0001F396-\U0001F397"
    "\U0001F399-\U0001F39B\U0001F39E-\U0001F39F\U0001F3CB-\U0001F3CE"
    "\U0001F3D4-\U0001F3DF\U0001F3F3\U0001F3F5\U0001F3F7\U0001F43F\U0001F441"
    "\U0001F4FD\U0001F549-\U0001F54A\U0001F56F-\U0001F570\U0001F573-\U0001F579"
    "\U0001F587\U0001F58A-\U0001F58D\U0001F590\U0001F5A5\U0001F5A8"
    "\U0001F5B1-\U0001F5B2\U0001F5BC\U0001F5C2-\U0001F5C4\U0001F5D1-\U0001F5D3"
    "\U0001F5DC-\U0001F5DE\U0001F5E1\U0001F5E3\U0001F5E8\U0001F5EF\U0001F5F3"
    "\U0001F5FA\U0001F6CB\U0001F6CD-\U0001F6CF\U0001F6E0-\U0001F6E5\U0001F6E9"
    "\U0001F6F0\U0001F6F3]"
)
_PICTOGRAPHIC = (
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
)
_ZWJ_PICTOGRAPHIC = "[\U0001F300-\U0001FAFF\u2600-\u27BF\u00A9\u00AE]"
_SKIN_TONE = "(?:[\U0001F3FB-\U0001F3FF])?"


def _emoji_unit(char_class: str) -> str:
    return (
        "(?:"
        + _TEXT_DEFAULT_EMOJI
        + "\uFE0F"
        + "|"
        + "(?!"
        + _TEXT_DEFAULT_EMOJI
        + ")"
        + char_class
        + "\uFE0F?"
        + ")"
        + _SKIN_TONE
    )


_EMOJI_CLUSTER_RE = re.compile(
    "(?:"
    "[\U0001F1E6-\U0001F1FF]{2}"
    "|"
    "[#*0-9]\uFE0F?\u20E3"
    "|"
    "(?:"
    + _emoji_unit(_PICTOGRAPHIC)
    + "(?:\u200D"
    + "(?:"
    + _emoji_unit(_ZWJ_PICTOGRAPHIC)
    + "|"
    + "[\u2640\u2642]\uFE0F"
    + ")"
    + ")*"
    + ")"
    + ")"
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


def _subset_colrv1_to_woff2_uncached(
    *,
    master_ttf_or_woff2: Path,
    text: str,
    dest_woff2: Path,
) -> Path:
    from fontTools.subset import Options, Subsetter
    from fontTools.ttLib import TTFont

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


def subset_colrv1_to_woff2(
    *,
    master_ttf_or_woff2: Path,
    text: str,
    dest_woff2: Path,
) -> Path:
    """Subset a COLRv1 master to ``text`` and write WOFF2 to ``dest_woff2``."""
    from app.compile.font_cache import get_or_build_cached

    if not master_ttf_or_woff2.is_file():
        raise FileNotFoundError(master_ttf_or_woff2)
    if not text:
        raise ValueError("subset text is empty")

    return get_or_build_cached(
        kind="subset",
        sources=[master_ttf_or_woff2],
        dest=dest_woff2,
        suffix="woff2",
        extra={"text": text, "flavor": "woff2"},
        builder=lambda out: _subset_colrv1_to_woff2_uncached(
            master_ttf_or_woff2=master_ttf_or_woff2,
            text=text,
            dest_woff2=out,
        ),
    )


# Tags whose text is metadata, not visible chapter text.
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
_SVG_ROOT_RE = re.compile(r"<svg\b([^>]*)>", re.I)
_SVG_DIM_RE = re.compile(
    r"""\s(?:width|height)\s*=\s*(?:"[^"]*"|'[^']*')""",
    re.I,
)
_XML_DECL_ASCII_RE = re.compile(
    r"""(<\?xml\b[^>]*\bencoding\s*=\s*)(['"])ASCII\2""",
    re.I,
)


def emoji_svg_name(cluster: str) -> str:
    """Stable file name for a cluster (``1f600.svg``, ``1f468-200d-1f469.svg``)."""
    return "-".join(f"{ord(ch):x}" for ch in cluster) + ".svg"


def render_emoji_svgs(
    *,
    master: Path,
    clusters: set[str],
    dest_dir: Path,
) -> dict[str, str]:
    """Paint each cluster to a 1em SVG. Returns cluster → filename.

    Clusters that fail to render are omitted so the caller can leave those
    characters as text.
    """
    if not clusters or not master.is_file():
        return {}
    from blackrenderer.render import renderText

    # blackrenderer raises on the committed COLRv1 WOFF2; a decompressed TTF renders.
    render_font = master
    temp_ttf: Path | None = None
    if master.suffix.lower() == ".woff2":
        import tempfile
        from fontTools.ttLib import TTFont

        temp_dir = Path(tempfile.mkdtemp(prefix="rq-colr-"))
        temp_ttf = temp_dir / "Noto-COLRv1.ttf"
        font = TTFont(master)
        font.flavor = None
        font.save(str(temp_ttf))
        font.close()
        render_font = temp_ttf

    dest_dir.mkdir(parents=True, exist_ok=True)
    rendered: dict[str, str] = {}
    for cluster in sorted(clusters):
        name = emoji_svg_name(cluster)
        dest = dest_dir / name
        try:
            renderText(
                str(render_font),
                cluster,
                str(dest),
                backendName="svg",
                fontSize=128,
                margin=0,
            )
            _force_svg_em_size(dest)
        except Exception:
            dest.unlink(missing_ok=True)
            continue
        if dest.is_file() and dest.stat().st_size > 0:
            rendered[cluster] = name
    if temp_ttf is not None:
        temp_ttf.unlink(missing_ok=True)
        temp_ttf.parent.rmdir()
    return rendered


def _force_svg_em_size(path: Path) -> None:
    """Set the root SVG width and height to 1em and keep viewBox."""
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    # blackrenderer labels ASCII-only SVG as encoding='ASCII'; EPUBCheck RSC-028
    # requires UTF-8 even when every byte is in the ASCII range.
    text = _XML_DECL_ASCII_RE.sub(r"\1\2UTF-8\2", text, count=1)
    if not text.lstrip().startswith("<?xml"):
        text = '<?xml version="1.0" encoding="UTF-8"?>\n' + text

    def _repl(match: re.Match[str]) -> str:
        attrs = _SVG_DIM_RE.sub("", match.group(1))
        return f'<svg{attrs} width="1em" height="1em">'

    updated, count = _SVG_ROOT_RE.subn(_repl, text, count=1)
    path.write_text(updated if count else text, encoding="utf-8")


def replace_emoji_with_images(fragment: str, src_by_cluster: dict[str, str]) -> str:
    """Replace visible emoji clusters with self-closed images.

    ``src_by_cluster`` maps a cluster to its XHTML-relative ``src``. The ``alt``
    is the cluster itself. Text inside ``<title>``, ``<script>``, ``<style>``,
    and attributes is left alone.
    """
    if not fragment or not src_by_cluster:
        return fragment or ""

    def _repl_text(text: str) -> str:
        def _one(match: re.Match[str]) -> str:
            cluster = match.group(0)
            src = src_by_cluster.get(cluster)
            if not src:
                return cluster
            return (
                f'<img class="rq-emoji" src="{html.escape(src, quote=True)}" '
                f'alt="{html.escape(cluster, quote=True)}"/>'
            )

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
        if name in _SKIP_TEXT_TAGS:
            skip.append(name)
    tail = fragment[pos:]
    parts.append(_repl_text(tail) if not skip else tail)
    return "".join(parts)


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
