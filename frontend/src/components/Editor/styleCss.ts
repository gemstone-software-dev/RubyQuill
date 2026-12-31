import type { Editor } from "@tiptap/core";
import type { CustomStyles, NamedStyle, StyleAttrs } from "@/api/types";
import {
  DEFAULT_EMOJI_FONT_COLOR,
  DEFAULT_EMOJI_FONT_MONO,
  manuscriptFontFamilyStack,
} from "@/fonts/core";
import {
  fontColorCssVar,
  isCustomHex,
  isNamedFontColor,
  normalizeFontColor,
} from "@/lib/fontColors";
import { withInheritedSeparation } from "@/lib/paragraphSeparation";

export type EmojiStackOptions = {
  emojiFontColor?: string;
  emojiFontMono?: string;
};

/** Emit CSS only for attrs that are explicitly set (sparse / inherit model). */
function styleRule(
  selector: string,
  style: NamedStyle,
  emoji?: EmojiStackOptions
): string {
  const a: StyleAttrs = style.attrs || {};
  const decls: string[] = [];

  if (Object.prototype.hasOwnProperty.call(a, "font_family") && a.font_family) {
    decls.push(
      `font-family: ${manuscriptFontFamilyStack(
        a.font_family,
        emoji?.emojiFontColor || DEFAULT_EMOJI_FONT_COLOR,
        emoji?.emojiFontMono || DEFAULT_EMOJI_FONT_MONO
      )}`
    );
  }
  if (
    Object.prototype.hasOwnProperty.call(a, "font_size_pt") &&
    a.font_size_pt != null
  ) {
    decls.push(`font-size: ${a.font_size_pt}pt`);
  }
  if (
    Object.prototype.hasOwnProperty.call(a, "font_weight") &&
    a.font_weight != null
  ) {
    decls.push(`font-weight: ${a.font_weight}`);
  }
  // Booleans: only emit when true (never force normal/unweighted)
  if (a.italic === true) decls.push("font-style: italic");
  if (a.underline === true) decls.push("text-decoration: underline");
  if (a.small_caps === true) {
    decls.push("font-variant-caps: small-caps");
  }
  if (Object.prototype.hasOwnProperty.call(a, "color") && a.color) {
    const color = normalizeFontColor(a.color);
    if (color && isNamedFontColor(color)) {
      decls.push(`color: ${fontColorCssVar(color)}`);
    } else if (color && isCustomHex(color)) {
      decls.push(`color: ${color}`);
    }
  }
  if (
    Object.prototype.hasOwnProperty.call(a, "line_height") &&
    a.line_height != null
  ) {
    decls.push(`line-height: ${a.line_height}`);
  }
  if (
    Object.prototype.hasOwnProperty.call(a, "space_before_em") &&
    a.space_before_em != null
  ) {
    decls.push(`margin-top: ${a.space_before_em}em`);
  }
  if (
    Object.prototype.hasOwnProperty.call(a, "space_after_em") &&
    a.space_after_em != null
  ) {
    decls.push(`margin-bottom: ${a.space_after_em}em`);
  }
  if (Object.prototype.hasOwnProperty.call(a, "align") && a.align) {
    decls.push(`text-align: ${a.align}`);
  }
  if (
    Object.prototype.hasOwnProperty.call(a, "indent_em") &&
    a.indent_em != null
  ) {
    decls.push(`margin-left: ${a.indent_em}em`);
  }
  if (
    Object.prototype.hasOwnProperty.call(a, "first_line_indent_em") &&
    a.first_line_indent_em != null
  ) {
    decls.push(`text-indent: ${a.first_line_indent_em}em`);
  }

  if (!decls.length) return "";
  return `${selector} { ${decls.join("; ")}; }`;
}

/** Italic-within-italic → roman (TipTap italic is <em>). */
function romanEmRule(selector: string): string {
  return `${selector} em { font-style: normal; }`;
}

function pushStyleRules(
  rules: string[],
  selector: string,
  style: NamedStyle,
  emoji?: EmojiStackOptions
): void {
  rules.push(styleRule(selector, style, emoji));
  if (style.attrs?.italic === true) {
    rules.push(romanEmRule(selector));
  }
}

export function buildStylesheet(
  styles: CustomStyles | undefined,
  emoji?: EmojiStackOptions
): string {
  if (!styles) return "";
  const rules: string[] = [];
  for (const [id, own] of Object.entries(styles.paragraph || {})) {
    const style = withInheritedSeparation(styles, id, own);
    pushStyleRules(
      rules,
      `.prose-editor [data-rq-style="${id}"]`,
      style,
      emoji
    );
    if (id === "heading_1")
      pushStyleRules(
        rules,
        ".prose-editor h1:not([data-rq-style])",
        style,
        emoji
      );
    if (id === "heading_2")
      pushStyleRules(
        rules,
        ".prose-editor h2:not([data-rq-style])",
        style,
        emoji
      );
    if (id === "heading_3")
      pushStyleRules(
        rules,
        ".prose-editor h3:not([data-rq-style])",
        style,
        emoji
      );
    if (id === "block_quote")
      pushStyleRules(
        rules,
        ".prose-editor blockquote:not([data-rq-style])",
        style,
        emoji
      );
    if (id === "normal")
      pushStyleRules(
        rules,
        ".prose-editor p:not([data-rq-style])",
        style,
        emoji
      );
    if (id === "typewriter") {
      pushStyleRules(
        rules,
        ".prose-editor pre:not([data-rq-style]), .prose-editor pre[data-rq-style=\"typewriter\"]",
        style,
        emoji
      );
      rules.push(
        '.prose-editor pre, .prose-editor pre[data-rq-style="typewriter"], .prose-editor .rq-typewriter { white-space: pre-wrap; }'
      );
      rules.push(
        ".prose-editor pre code { font: inherit; white-space: inherit; }"
      );
    }
    if (id === "book_title") {
      pushStyleRules(rules, ".prose-editor .rq-book-title", style, emoji);
      pushStyleRules(rules, ".prose-editor h1.rq-book-title", style, emoji);
    }
    if (id === "book_subtitle")
      pushStyleRules(rules, ".prose-editor .rq-book-subtitle", style, emoji);
    if (id === "book_author")
      pushStyleRules(rules, ".prose-editor .rq-book-author", style, emoji);
  }
  for (const [id, style] of Object.entries(styles.character || {})) {
    pushStyleRules(
      rules,
      `.prose-editor [data-rq-char-style="${id}"]`,
      style,
      emoji
    );
    if (id === "code") {
      pushStyleRules(rules, ".prose-editor code", style, emoji);
    }
  }
  // List-item paragraphs inherit Normal first-line indent unless overridden
  // with equal-or-higher specificity than the generated style selectors.
  rules.push(
    ".prose-editor li > p[data-rq-style], .prose-editor li > p:not([data-rq-style]) { text-indent: 0; }"
  );
  // Chapter and scene openings are flush left, matching compiled output.
  const normal = ':is(:not([data-rq-style]), [data-rq-style="normal"])';
  rules.push(
    [
      `.prose-editor > p:first-child${normal}`,
      `.prose-editor > .rq-scene-divider + p${normal}`,
      `.prose-editor > hr[data-rq-break="minor"] + p${normal}`,
      `.prose-editor > hr[data-rq-break="major"] + p${normal}`,
    ].join(", ") + " { text-indent: 0; }"
  );
  return rules.filter(Boolean).join("\n");
}

/** Unique custom #rrggbb values from fontColor marks in the editor doc. */
export function collectCustomFontColors(editor: Editor): string[] {
  const hexes = new Set<string>();
  editor.state.doc.descendants((node) => {
    for (const mark of node.marks) {
      if (mark.type.name !== "fontColor") continue;
      const value = normalizeFontColor(mark.attrs.value);
      if (value && isCustomHex(value)) hexes.add(value);
    }
  });
  return [...hexes].sort();
}

/** Color-only rules for ad-hoc custom_color_<hex> classes. */
export function buildCustomFontColorCss(hexes: string[]): string {
  const rules: string[] = [];
  for (const hex of hexes) {
    const color = normalizeFontColor(hex);
    if (!color || !isCustomHex(color)) continue;
    rules.push(
      `.prose-editor .custom_color_${color.slice(1)} { color: ${color}; }`
    );
  }
  return rules.join("\n");
}
