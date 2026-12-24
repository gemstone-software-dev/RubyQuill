/** Bundled core manuscript + UI font families (OFL WOFF2 under /fonts/core). */
export const CORE_FONTS = [
  { family: "Source Serif 4", role: "serif" },
  { family: "Libre Baskerville", role: "serif" },
  { family: "EB Garamond", role: "serif" },
  { family: "Crimson Pro", role: "serif" },
  { family: "Literata", role: "serif" },
  { family: "Source Sans 3", role: "sans" },
  { family: "IBM Plex Sans", role: "sans" },
  { family: "Open Sans", role: "sans" },
  { family: "Atkinson Hyperlegible Next", role: "sans" },
  { family: "Source Code Pro", role: "mono" },
  { family: "IBM Plex Mono", role: "mono" },
  { family: "Courier Prime", role: "mono" },
  { family: "Atkinson Hyperlegible Mono", role: "mono" },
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
    isMonoFamily(primary) ? "monospace" : "serif",
  ];
  return parts.join(", ");
}

export function isMonoFamily(family: string): boolean {
  const needle = family.trim().toLowerCase();
  return CORE_FONTS.some(
    (font) => font.role === "mono" && font.family.toLowerCase() === needle
  );
}

export function projectFontFaceCss(
  slugPath: string,
  fonts: {
    family: string;
    weights: number[];
    files: string[];
    faces?: { file: string; style?: string; weight?: string | number }[];
  }[]
): string {
  const rules: string[] = [];
  for (const font of fonts) {
    for (let i = 0; i < font.files.length; i++) {
      const rel = font.files[i]!;
      const face = font.faces?.[i];
      const name = rel.split("/").pop() ?? "";
      const italic =
        face?.style === "italic" || name.toLowerCase().includes("italic");
      let weight: string | number =
        face?.weight ?? font.weights[Math.min(i, font.weights.length - 1)] ?? 400;
      if (face?.weight == null && (name === "roman.woff2" || name === "italic.woff2")) {
        const nums = font.weights.filter((n) => n > 0);
        weight = nums.length >= 2 ? `${Math.min(...nums)} ${Math.max(...nums)}` : (nums[0] ?? 400);
      }
      const url = `/api/projects/${slugPath}/assets/fonts/${rel
        .replace(/^assets\/fonts\//, "")
        .split("/")
        .map(encodeURIComponent)
        .join("/")}`;
      rules.push(
        [
          "@font-face {",
          `  font-family: '${font.family}';`,
          `  font-style: ${italic ? "italic" : "normal"};`,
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
