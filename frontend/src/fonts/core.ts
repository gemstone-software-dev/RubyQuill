/** Bundled core manuscript + UI font families (OFL WOFF2 under /fonts/core). */
export const CORE_FONTS = [
  { family: "Source Serif 4", role: "serif" },
  { family: "Libre Baskerville", role: "serif" },
  { family: "EB Garamond", role: "serif" },
  { family: "Crimson Pro", role: "serif" },
  { family: "Source Sans 3", role: "sans" },
  { family: "IBM Plex Sans", role: "sans" },
  { family: "Open Sans", role: "sans" },
  { family: "Source Code Pro", role: "mono" },
  { family: "IBM Plex Mono", role: "mono" },
] as const;

/** Emoji fallback fonts — not selectable as manuscript style faces. */
export const EMOJI_FONTS = [
  { family: "Noto Emoji", role: "emoji_mono" },
  { family: "Noto Color Emoji", role: "emoji_color" },
] as const;

export type CoreFontFamily = (typeof CORE_FONTS)[number]["family"];
export type EmojiFontFamily = (typeof EMOJI_FONTS)[number]["family"];
export type EmojiExportMode = "auto" | "color" | "mono";

export const DEFAULT_EMOJI_FONT_MONO = "Noto Emoji";
export const DEFAULT_EMOJI_FONT_COLOR = "Noto Color Emoji";
export const DEFAULT_EMOJI_EXPORT: EmojiExportMode = "auto";

/** Bundled emoji faces for a role, plus project fonts and the current value. */
export function emojiFontOptions(
  role: "emoji_color" | "emoji_mono",
  projectFonts: { family: string }[],
  current: string
): string[] {
  const set = new Set<string>(
    EMOJI_FONTS.filter((f) => f.role === role).map((f) => f.family)
  );
  projectFonts.forEach((f) => set.add(f.family));
  if (current) set.add(current);
  return [...set].sort((a, b) => a.localeCompare(b));
}

/** System color emoji names before the mono fallback (Chrome/Firefox/Edge). */
export const SYSTEM_COLOR_EMOJI_FALLBACKS = [
  "Apple Color Emoji",
  "Segoe UI Emoji",
] as const;

export function manuscriptFontFamilyStack(
  primary: string,
  emojiColor: string = DEFAULT_EMOJI_FONT_COLOR,
  emojiMono: string = DEFAULT_EMOJI_FONT_MONO
): string {
  const parts = [
    `"${primary}"`,
    `"${emojiColor}"`,
    ...SYSTEM_COLOR_EMOJI_FALLBACKS.map((f) => `"${f}"`),
    `"${emojiMono}"`,
    "serif",
  ];
  return parts.join(", ");
}

export function projectFontFaceCss(
  slugPath: string,
  fonts: { family: string; weights: number[]; files: string[] }[]
): string {
  const rules: string[] = [];
  for (const font of fonts) {
    for (let i = 0; i < font.files.length; i++) {
      const rel = font.files[i]!;
      const weight = font.weights[Math.min(i, font.weights.length - 1)] ?? 400;
      const name = rel.split("/").pop() ?? "";
      const url = `/api/projects/${slugPath}/assets/fonts/${rel
        .replace(/^assets\/fonts\//, "")
        .split("/")
        .map(encodeURIComponent)
        .join("/")}`;
      rules.push(
        [
          "@font-face {",
          `  font-family: '${font.family}';`,
          "  font-style: normal;",
          `  font-weight: ${weight};`,
          "  font-display: swap;",
          `  src: url('${url}') format('woff2');`,
          `  /* ${name} */`,
          "}",
        ].join("\n")
      );
    }
  }
  return rules.join("\n\n");
}
