"""Drop caps: which paragraphs get one, and how each output draws it.

``wrap_drop_caps`` wraps the opening letter in ``span.rq-drop-cap`` at render
time. HTML and EPUB float that span; print hands it to a Typst helper.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from copy import deepcopy
from dataclasses import dataclass
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from app.compile.openings import OPENING_ATTR

DROP_CAP_CLASS = "rq-drop-cap"
# Added when the chosen font has no glyph for the letter.
DROP_CAP_BODY_CLASS = "rq-drop-cap-body"

DEFAULT_DROP_CAPS: dict[str, Any] = {"scope": "none", "lines": 3, "font_family": None}
SCOPE_KINDS: dict[str, frozenset[str]] = {
    "none": frozenset(),
    "chapters": frozenset({"chapter"}),
    "major": frozenset({"chapter", "major"}),
    "all": frozenset({"chapter", "major", "minor"}),
}
DROP_CAP_LINES = (2, 3)
_BODY_FONT = "Source Serif 4"


def normalize_drop_caps(raw: Any, *, strict: bool = False) -> dict[str, Any]:
    """Return a complete ``drop_caps`` object; ``strict`` rejects bad values."""
    if strict and not isinstance(raw, dict):
        raise ValueError("drop_caps must be an object")
    data = raw if isinstance(raw, dict) else {}
    out = dict(DEFAULT_DROP_CAPS)
    scope = data.get("scope", out["scope"])
    if isinstance(scope, str) and scope in SCOPE_KINDS:
        out["scope"] = scope
    elif strict:
        raise ValueError("drop_caps.scope must be one of: " + ", ".join(SCOPE_KINDS))
    lines = data.get("lines", out["lines"])
    if type(lines) is int and lines in DROP_CAP_LINES:
        out["lines"] = lines
    elif strict:
        raise ValueError("drop_caps.lines must be 2 or 3")
    family = data.get("font_family")
    if isinstance(family, str):
        # The name goes into CSS and Typst strings.
        out["font_family"] = re.sub(r'["\\;{}<>\r\n]', "", family).strip() or None
    elif family is not None and strict:
        raise ValueError("drop_caps.font_family must be a string or null")
    return out

_VOID = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}
)
_OPENING_PUNCTUATION = frozenset("\"'“‘„‚«‹¿¡([")
# Text that is small, literal or generated: its first letter is not the story's.
_SKIP_TAGS = frozenset({"code", "sup", "sub"})
_SKIP_CLASSES = frozenset({"rq-url-glue", "rq-fn-marker"})
_ALIGNED_RE = re.compile(r"text-align\s*:\s*(center|right)", re.I)
_SCRIPTS = ("LATIN", "GREEK", "CYRILLIC", "ARMENIAN", "GEORGIAN")


def _is_cap_letter(char: str) -> bool:
    return unicodedata.category(char)[0] == "L" and unicodedata.name(
        char, ""
    ).startswith(_SCRIPTS)


class _CapScanner(HTMLParser):
    """Find the source ranges of the opening letter in each eligible paragraph."""

    def __init__(self, text: str, kinds: frozenset[str]) -> None:
        super().__init__(convert_charrefs=False)
        self.ranges: list[tuple[int, int]] = []
        self._kinds = kinds
        self._open: list[bool] = []  # skip flag per open element inside the <p>
        self._active = False
        self._searching = False
        self._found = False
        self._blocked = False
        self._runs: list[tuple[int, int]] = []
        self._line_starts = [0]
        for index, char in enumerate(text):
            if char == "\n":
                self._line_starts.append(index + 1)
        self.feed(text)
        self.close()

    def _offset(self) -> int:
        line, column = self.getpos()
        return self._line_starts[line - 1] + column

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key.lower(): value or "" for key, value in attrs}
        if not self._active:
            if tag == "p" and values.get(OPENING_ATTR) in self._kinds:
                self._active = self._searching = True
                self._found = False
                self._blocked = bool(_ALIGNED_RE.search(values.get("style", "")))
                self._runs = []
                self._open = []
            return
        if tag in {"img", "figure", "hr", "pre"} or "data-rq-figure" in values:
            # Print splits these paragraphs around the figure.
            self._blocked = True
        if tag == "br" and self._searching:
            self._searching = False
        if tag not in _VOID:
            classes = set(values.get("class", "").split())
            self._open.append(tag in _SKIP_TAGS or bool(classes & _SKIP_CLASSES))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if not self._active or tag in _VOID:
            return
        if self._open:
            self._open.pop()
            return
        if self._found and not self._blocked:
            self.ranges.extend(self._runs)
        self._active = False

    def _take(self, start: int, end: int) -> None:
        if self._runs and self._runs[-1][1] == start:
            self._runs[-1] = (self._runs[-1][0], end)
        else:
            self._runs.append((start, end))

    def _scan(self, chars: str, start: int, end: int, *, literal: bool) -> None:
        """Consume text; ``literal`` means one source character per char."""
        if not self._active or not self._searching:
            return
        for index, char in enumerate(chars):
            here = (start + index, start + index + 1) if literal else (start, end)
            if char.isspace() and not self._runs:
                continue
            if any(self._open):
                self._searching = False
                return
            if char in _OPENING_PUNCTUATION and len(self._runs) < 3:
                self._take(*here)
                continue
            self._searching = False
            if _is_cap_letter(char):
                stop = index + 1
                while stop < len(chars) and unicodedata.combining(chars[stop]):
                    stop += 1
                self._take(here[0], start + stop if literal else end)
                self._found = True
            return

    def handle_data(self, data: str) -> None:
        start = self._offset()
        self._scan(data, start, start + len(data), literal=True)

    def _reference(self, source: str) -> None:
        start = self._offset()
        semicolon = 1 if self.rawdata.startswith(";", start + len(source)) else 0
        self._scan(unescape(source + ";"), start, start + len(source) + semicolon, literal=False)

    def handle_entityref(self, name: str) -> None:
        self._reference(f"&{name}")

    def handle_charref(self, name: str) -> None:
        self._reference(f"&#{name}")


def wrap_drop_caps(
    html_text: str,
    kinds: frozenset[str],
    coverage: frozenset[int] | None = None,
) -> str:
    """Wrap the opening letter of each paragraph whose opening is in ``kinds``.

    An opening quotation mark stays with its letter. When markup separates the
    two, each gets its own span and they sit side by side. ``coverage`` is the
    drop cap font's character set, when there is one.
    """
    text = html_text or ""
    if not kinds or OPENING_ATTR not in text:
        return text
    out: list[str] = []
    cursor = 0
    for start, end in _CapScanner(text, kinds).ranges:
        out.append(text[cursor:start])
        css_class = DROP_CAP_CLASS
        if coverage is not None and _missing_letter(text[start:end], coverage):
            css_class += f" {DROP_CAP_BODY_CLASS}"
        out.append(f'<span class="{css_class}">{text[start:end]}</span>')
        cursor = end
    out.append(text[cursor:])
    return "".join(out)


def _missing_letter(source: str, coverage: frozenset[int]) -> str | None:
    for char in unescape(source):
        if _is_cap_letter(char) and ord(char) not in coverage:
            return char
    return None


@dataclass(frozen=True)
class FontMetrics:
    """Vertical metrics in ems, as browsers read them."""

    cap_height: float = 0.67
    ascent: float = 1.0
    descent: float = 0.3


@dataclass(frozen=True)
class DropCaps:
    """Drop cap settings resolved against the fonts a project really has."""

    kinds: frozenset[str] = frozenset()
    lines: int = 3
    font: str | None = None
    body_font: str = _BODY_FONT
    coverage: frozenset[int] | None = None
    metrics: FontMetrics = FontMetrics()
    body_metrics: FontMetrics = FontMetrics()
    line_height: float = 1.75
    missing_font: str | None = None

    def wrap(self, html_text: str) -> str:
        return wrap_drop_caps(html_text, self.kinds, self.coverage)

    def font_styles(self, custom_styles: dict[str, Any] | None) -> dict[str, Any] | None:
        """``custom_styles`` plus the cap font, for code that bundles used fonts."""
        if not self.kinds or not self.font:
            return custom_styles
        out = deepcopy(custom_styles or {})
        out.setdefault("character", {})["rq_drop_cap"] = {
            "attrs": {"font_family": self.font}
        }
        return out

    def warnings(self, bodies: Iterable[str]) -> list[str]:
        if not self.kinds:
            return []
        if self.missing_font:
            return [
                f"Drop cap font '{self.missing_font}' was not found; "
                "drop caps use the body font."
            ]
        if self.coverage is None:
            return []
        missing: set[str] = set()
        for body in bodies:
            for start, end in _CapScanner(body, self.kinds).ranges:
                char = _missing_letter(body[start:end], self.coverage)
                if char:
                    missing.add(char)
        if not missing:
            return []
        return [
            f"Drop cap font '{self.font}' has no {', '.join(sorted(missing))}; "
            "those drop caps use the body font."
        ]

    def css(self) -> str:
        """Float rules sized so the cap spans ``lines`` lines of body text."""
        if not self.kinds:
            return ""
        rules = [
            _float_rule(
                f".{DROP_CAP_CLASS}",
                self.metrics if self.font else self.body_metrics,
                self,
                family=self.font,
            )
        ]
        if self.font:
            rules.append(
                _float_rule(
                    f".{DROP_CAP_BODY_CLASS}",
                    self.body_metrics,
                    self,
                    family=self.body_font,
                )
            )
        blocks = "hr h1 h2 h3 ul ol dl blockquote pre table figure div section".split()
        clears = [f".rq-chapter-body {tag}" for tag in blocks]
        clears += [
            ".rq-chapter-body .rq-figure",
            ".rq-chapter-body p[data-rq-opening]",
            '.rq-chapter-body p[data-rq-style]:not([data-rq-style="normal"])',
        ]
        rules.append(f"{', '.join(clears)} {{ clear: both; }}")
        rules.append(
            '.rq-chapter-body::after { content: ""; display: block; clear: both; }'
        )
        return "\n".join(rules)


def _float_rule(
    selector: str, face: FontMetrics, caps: DropCaps, *, family: str | None
) -> str:
    body, pitch, lines = caps.body_metrics, caps.line_height, caps.lines
    # All of these are in body ems.
    size = ((lines - 1) * pitch + body.cap_height) / face.cap_height
    baseline = (lines - 1) * pitch + (pitch + body.ascent - body.descent) / 2
    # The line height that puts the cap's baseline on the last line's.
    height = max(2 * baseline - (face.ascent - face.descent) * size, 0)
    # Keep the float taller than the line before and clear of the line after.
    room = min(max(height, (lines - 0.6) * pitch), (lines - 0.05) * pitch) - height
    decls = [
        "float: left",
        f"font-size: {size:.3f}em",
        f"line-height: {height / size:.4f}",
        "padding-right: 0.08em",
        "text-indent: 0",
    ]
    if family:
        decls.insert(0, f'font-family: "{family}", "{caps.body_font}", serif')
    # Always set, so the body-font rule can undo the cap font's margin.
    decls.append(f"margin-bottom: {room / size:.4f}em")
    return f"{selector} {{ {'; '.join(decls)}; }}"


def _font_files(
    family: str,
    project_root: Path | None,
    project_fonts: list[dict[str, Any]] | None,
) -> list[Path]:
    from app.compile.fonts_export import (
        _family_dir_name,
        _safe_project_font_path,
        resolve_core_fonts_root,
    )

    key = family.lower()
    files: list[Path] = []
    for entry in project_fonts or []:
        if not isinstance(entry, dict):
            continue
        if str(entry.get("family") or "").strip().lower() != key:
            continue
        if project_root is not None:
            paths = [
                _safe_project_font_path(project_root, str(rel))
                for rel in entry.get("files") or []
            ]
            files = [path for path in paths if path is not None]
        break
    else:
        core_root = resolve_core_fonts_root()
        if core_root is not None:
            files = sorted((core_root / _family_dir_name(family)).glob("*.woff2"))
    upright = [path for path in files if "italic" not in path.name.lower()]
    return upright or files


def _read_font(files: list[Path]) -> tuple[FontMetrics, frozenset[int]] | None:
    """Metrics and characters of a family, whose files may each hold a slice."""
    from fontTools.ttLib import TTFont

    metrics: FontMetrics | None = None
    chars: set[int] = set()
    for path in files:
        try:
            with TTFont(str(path)) as font:
                cmap = font.getBestCmap() or {}
                chars.update(cmap)
                if metrics is not None and ord("H") not in cmap:
                    continue
                em = font["head"].unitsPerEm
                os2 = font["OS/2"]
                if os2.fsSelection & (1 << 7):
                    ascent, descent = os2.sTypoAscender, os2.sTypoDescender
                else:
                    ascent, descent = font["hhea"].ascent, font["hhea"].descent
                cap = getattr(os2, "sCapHeight", 0) or 0.67 * em
                metrics = FontMetrics(cap / em, ascent / em, abs(descent) / em)
        except Exception:  # A font that can't be read counts as missing.
            continue
    return (metrics, frozenset(chars)) if metrics is not None else None


def resolve_drop_caps(config: dict[str, Any], project_root: Path | None) -> DropCaps:
    """Match a project's drop cap settings to its fonts and Normal style."""
    from app.fs.styles import paragraph_attrs

    settings = normalize_drop_caps(config.get("drop_caps"))
    kinds = SCOPE_KINDS[settings["scope"]]
    styles = config.get("custom_styles")
    normal = paragraph_attrs(styles if isinstance(styles, dict) else None, "normal")
    if not kinds or normal.get("align") in {"center", "right"}:
        return DropCaps()
    fonts = config.get("project_fonts")
    fonts = fonts if isinstance(fonts, list) else None

    body_font = str(normal.get("font_family") or _BODY_FONT)
    body = _read_font(_font_files(body_font, project_root, fonts))
    chosen = settings["font_family"]
    if chosen and chosen.lower() == body_font.lower():
        chosen = None
    face = _read_font(_font_files(chosen, project_root, fonts)) if chosen else None
    line_height = normal.get("line_height")
    return DropCaps(
        kinds=kinds,
        lines=settings["lines"],
        font=chosen if face else None,
        body_font=body_font,
        coverage=face[1] if face else None,
        metrics=face[0] if face else FontMetrics(),
        body_metrics=body[0] if body else FontMetrics(),
        line_height=float(line_height) if isinstance(line_height, (int, float)) else 1.75,
        missing_font=chosen if chosen and not face else None,
    )


# Lays out one opening paragraph and up to ``lines - 1`` short ones after it.
#
# ``pars`` holds each paragraph as word-sized ``items`` (``none`` is a forced
# line break) plus an optional ``tail`` too long to ever sit beside the cap. A
# binary search finds how many items fit beside it; the rest runs full width.
TYPST_DROP_CAP = r"""
#let rq-drop-cap(cap, pars, lines: 3, style: it => it, first: (:), next: (:), before: 0em, after: 0em) = {
  let apart = first.at("spacing", default: 1.2em)
  block(width: 100%, above: apart, below: apart, layout(size => {
    let justified = first.at("justify", default: par.justify)
    let sample = [H]
    let strut = par(..first, style(range(lines).map(_ => sample).join(linebreak())))
    let height = measure(strut, width: size.width).height
    let line = measure(par(..first, style(sample)), width: size.width).height
    let leading = (height - line * lines) / (lines - 1)

    // Size the cap so its top meets the first line's capitals and its foot
    // rests on the last line. Shrink letters with a tail, such as Q, to clear
    // the line below.
    let probe(top, bottom) = measure(
      style(text(size: 100pt, top-edge: top, bottom-edge: bottom, cap))
    ).height
    let rise = probe("cap-height", "baseline")
    let tail-depth = probe("baseline", "bounds")
    let cap-size = 100pt * calc.min(
      height / rise,
      (height + leading * 0.6) / (rise + tail-depth),
    )
    let glyph = style(text(size: cap-size, top-edge: "cap-height", bottom-edge: "baseline", cap))
    let inset = measure(glyph).width + cap-size * 0.08
    let side = size.width - inset

    let starts = ()
    let total = 0
    for p in pars { starts.push(total); total += p.items.len() }

    let slice(p, from, to, ending: none) = {
      let items = pars.at(p).items.slice(from, to)
      while items.len() > 0 and items.first() == none { items = items.slice(1) }
      while items.len() > 0 and items.last() == none { items = items.slice(0, -1) }
      style(items.map(it => if it == none { linebreak() } else { it }).join() + ending)
    }
    let is-break(p, i) = i >= 0 and i < pars.at(p).items.len() and pars.at(p).items.at(i) == none

    // Everything that sits beside the cap when it holds the first k items.
    let beside(k, final: false) = {
      for (p, entry) in pars.enumerate() {
        if k <= starts.at(p) { break }
        let n = calc.min(k - starts.at(p), entry.items.len())
        let cut = n < entry.items.len() or entry.tail != none
        // The paragraph goes on below, so its last line here is a full one.
        let stretch = final and justified and cut and not is-break(p, n - 1) and not is-break(p, n)
        if p > 0 { v(after); v(before) }
        par(..if p == 0 { first } else { next }, slice(p, 0, n, ending: if stretch { linebreak(justify: true) }))
      }
    }
    // A line belongs beside the cap when it starts above the cap's foot.
    let fits(k) = measure(beside(k), width: side).height - line < height - 0.1pt
    let lo = calc.min(1, total)
    let hi = total
    while lo < hi {
      let mid = calc.quo(lo + hi + 1, 2)
      if fits(mid) { lo = mid } else { hi = mid - 1 }
    }

    let p = 0
    while p + 1 < pars.len() and starts.at(p + 1) <= lo { p += 1 }
    let n = lo - starts.at(p)
    let entry = pars.at(p)
    if n == 0 and p > 0 { p -= 1; entry = pars.at(p); n = entry.items.len() }
    let rest = if n < entry.items.len() or entry.tail != none {
      par(..first, slice(p, n, entry.items.len(), ending: entry.tail))
    }

    let opening = block(
      width: 100%, breakable: false, above: 0pt, below: if rest != none { leading } else { apart },
      grid(columns: (inset, side), glyph, beside(lo, final: true)),
    )
    if rest == none {
      opening
    } else {
      let rest-block = block(width: 100%, above: leading, below: apart, rest)
      if measure(rest, width: size.width).height < line * 1.5 {
        // One leftover line would be a widow at the top of a page.
        block(width: 100%, breakable: false, above: 0pt, below: apart, opening + rest-block)
      } else {
        opening
        rest-block
      }
    }
    for q in range(p + 1, pars.len()) {
      v(after)
      v(before)
      par(..next, slice(q, 0, pars.at(q).items.len(), ending: pars.at(q).tail))
    }
  }))
}
""".strip()
