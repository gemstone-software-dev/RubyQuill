import type { CustomStyles, NamedStyle, StyleAttrs } from "@/api/types";

const SEPARATION_KEYS = [
  "first_line_indent_em",
  "space_before_em",
  "space_after_em",
] as const;

type SeparationKey = (typeof SEPARATION_KEYS)[number];

export type ParagraphSeparation = "indented" | "gap" | "custom";

export const PARAGRAPH_SEPARATIONS: {
  id: Exclude<ParagraphSeparation, "custom">;
  label: string;
  attrs: Record<SeparationKey, number>;
}[] = [
  {
    id: "indented",
    label: "Indented, no gap",
    attrs: { first_line_indent_em: 1.5, space_before_em: 0, space_after_em: 0 },
  },
  {
    id: "gap",
    label: "Gap, not indented",
    attrs: {
      first_line_indent_em: 0,
      space_before_em: 0,
      space_after_em: 0.85,
    },
  },
];

/** Which preset the stored values match; there is no separate setting. */
export function paragraphSeparation(attrs: StyleAttrs): ParagraphSeparation {
  const match = PARAGRAPH_SEPARATIONS.find((preset) =>
    SEPARATION_KEYS.every((key) => (attrs[key] ?? 0) === preset.attrs[key])
  );
  return match?.id ?? "custom";
}

/** Fill in the indent and gap a style inherits, as compiled output does. */
export function withInheritedSeparation(
  styles: CustomStyles,
  id: string,
  style: NamedStyle
): NamedStyle {
  const attrs: StyleAttrs = { ...style.attrs };
  const seen = new Set([id]);
  let parentId = style.based_on;
  while (parentId && !seen.has(parentId)) {
    seen.add(parentId);
    const parent: NamedStyle | undefined = styles.paragraph?.[parentId];
    if (!parent) break;
    for (const key of SEPARATION_KEYS) {
      if (attrs[key] == null && parent.attrs?.[key] != null) {
        attrs[key] = parent.attrs[key];
      }
    }
    parentId = parent.based_on;
  }
  return { ...style, attrs };
}
