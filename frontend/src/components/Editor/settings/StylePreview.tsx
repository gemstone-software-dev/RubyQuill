import type { CSSProperties, ReactNode } from "react";
import type { CustomStyles, NamedStyle, StyleAttrs } from "@/api/types";
import {
  DEFAULT_EMOJI_FONT_COLOR,
  DEFAULT_EMOJI_FONT_MONO,
  manuscriptFontFamilyStack,
} from "@/fonts/core";
import {
  isCustomHex,
  isNamedFontColor,
  normalizeFontColor,
  PRINT_NAMED_FONT_COLORS,
} from "@/lib/fontColors";

const BODY_SAMPLE = "The lamp burned low. Rain ticked the glass.";
const SECOND_SAMPLE = "Nobody had come up the stair since noon.";
const TITLE_SAMPLE = "The Last Harbor";
const MONO_SAMPLE = "WAIT AT THE GATE";

const TITLE_STYLE_IDS = new Set([
  "heading_1",
  "heading_2",
  "heading_3",
  "section_title",
  "chapter_title",
  "chapter_subtitle",
  "epigraph",
  "epigraph_author",
  "book_title",
  "book_subtitle",
  "book_author",
]);

function mergeAttrs(base: StyleAttrs, overlay: StyleAttrs): StyleAttrs {
  return { ...base, ...overlay };
}

function resolveAttrs(
  styles: CustomStyles,
  kind: "paragraph" | "character",
  styleId: string,
  style: NamedStyle
): StyleAttrs {
  const chain: StyleAttrs[] = [];
  const seen = new Set<string>();
  let current: NamedStyle | undefined = style;
  let currentId = styleId;
  while (current && !seen.has(currentId)) {
    seen.add(currentId);
    chain.push(current.attrs || {});
    const basedOn: string | null | undefined = current.based_on;
    if (!basedOn) break;
    currentId = basedOn;
    current = styles.paragraph[basedOn] || styles.character[basedOn];
  }
  let resolved: StyleAttrs = {};
  for (const attrs of chain.reverse()) {
    resolved = mergeAttrs(resolved, attrs);
  }
  const normal = styles.paragraph.normal?.attrs || {};
  if (kind === "character") {
    return mergeAttrs(normal, resolved);
  }
  if (!resolved.font_family && normal.font_family) {
    resolved = mergeAttrs(
      {
        font_family: normal.font_family,
        font_size_pt: normal.font_size_pt,
        line_height: normal.line_height,
      },
      resolved
    );
  }
  return resolved;
}

function previewColor(color: string | undefined): string | undefined {
  const normalized = normalizeFontColor(color);
  if (!normalized) return undefined;
  if (isNamedFontColor(normalized)) return PRINT_NAMED_FONT_COLORS[normalized];
  if (isCustomHex(normalized)) return normalized;
  return undefined;
}

function attrsToCss(attrs: StyleAttrs): CSSProperties {
  const css: CSSProperties = {};
  if (attrs.font_family) {
    css.fontFamily = manuscriptFontFamilyStack(
      attrs.font_family,
      DEFAULT_EMOJI_FONT_COLOR,
      DEFAULT_EMOJI_FONT_MONO
    );
  }
  if (attrs.font_size_pt != null) css.fontSize = `${attrs.font_size_pt}pt`;
  if (attrs.font_weight != null) css.fontWeight = attrs.font_weight;
  if (attrs.italic === true) css.fontStyle = "italic";
  if (attrs.underline === true) css.textDecoration = "underline";
  if (attrs.small_caps === true) css.fontVariantCaps = "small-caps";
  const color = previewColor(attrs.color);
  if (color) css.color = color;
  if (attrs.line_height != null) css.lineHeight = attrs.line_height;
  if (attrs.align) css.textAlign = attrs.align;
  if (attrs.indent_em != null) css.marginLeft = `${attrs.indent_em}em`;
  if (attrs.first_line_indent_em != null) {
    css.textIndent = `${attrs.first_line_indent_em}em`;
  }
  return css;
}

function sampleCopy(
  kind: "paragraph" | "character",
  styleId: string
): string {
  if (styleId === "typewriter" || styleId === "code") return MONO_SAMPLE;
  if (kind === "paragraph" && TITLE_STYLE_IDS.has(styleId)) return TITLE_SAMPLE;
  return BODY_SAMPLE;
}

type Props = {
  styles: CustomStyles;
  kind: "paragraph" | "character";
  styleId: string;
  style: NamedStyle;
};

export function StylePreview({ styles, kind, styleId, style }: Props) {
  const attrs = resolveAttrs(styles, kind, styleId, style);
  const css = attrsToCss(attrs);
  const sample = sampleCopy(kind, styleId);
  const isMono = styleId === "typewriter" || styleId === "code";

  let body: ReactNode;
  if (kind === "character") {
    const word = styleId === "code" ? "GATE" : "lamp";
    const sentence = styleId === "code" ? MONO_SAMPLE : BODY_SAMPLE;
    const parts = sentence.split(word);
    body = (
      <p className="m-0" style={attrsToCss(styles.paragraph.normal?.attrs || {})}>
        {parts[0]}
        <span style={css}>{word}</span>
        {parts.slice(1).join(word)}
      </p>
    );
  } else if (isMono) {
    body = (
      <pre
        className="m-0 overflow-x-auto whitespace-pre-wrap"
        style={css}
      >
        {sample}
      </pre>
    );
  } else if (styleId === "normal") {
    // Two paragraphs, so the indent and the gap between them are visible.
    const gap = Math.max(attrs.space_after_em ?? 0, attrs.space_before_em ?? 0);
    body = (
      <>
        <p className="m-0" style={css}>
          {sample}
        </p>
        <p className="m-0" style={{ ...css, marginTop: `${gap}em` }}>
          {SECOND_SAMPLE}
        </p>
      </>
    );
  } else {
    body = (
      <p className="m-0" style={css}>
        {sample}
      </p>
    );
  }

  return (
    <div className="mb-4 rounded border border-ink-200 bg-paper px-3 py-3">
      <p className="mb-2 text-[11px] uppercase tracking-wide text-ink-500">
        Preview
      </p>
      {body}
    </div>
  );
}
