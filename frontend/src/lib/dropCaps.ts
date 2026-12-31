import type { CSSProperties } from "react";
import type { DropCapScope, DropCaps } from "@/api/types";

export const DEFAULT_DROP_CAPS: DropCaps = {
  scope: "none",
  lines: 3,
  font_family: null,
};

export const DROP_CAP_SCOPES: { id: DropCapScope; label: string }[] = [
  { id: "none", label: "None" },
  { id: "chapters", label: "Chapter openings" },
  { id: "major", label: "Chapters and major scene breaks" },
  { id: "all", label: "Chapters and all scene breaks" },
];

export function dropCapsFromConfig(raw: DropCaps | undefined): DropCaps {
  return { ...DEFAULT_DROP_CAPS, ...raw };
}

type Metrics = { capHeight: number; ascent: number; descent: number };

/** Vertical font metrics in ems. The font should already be loaded. */
function measureFont(family: string): Metrics {
  const context = document.createElement("canvas").getContext("2d");
  if (!context) return { capHeight: 0.67, ascent: 1, descent: 0.3 };
  context.font = `100px "${family}", serif`;
  const measured = context.measureText("H");
  return {
    capHeight: measured.actualBoundingBoxAscent / 100 || 0.67,
    ascent: measured.fontBoundingBoxAscent / 100,
    descent: measured.fontBoundingBoxDescent / 100,
  };
}

/** Preview styles for the cap; keep the maths in step with `drop_caps.py`. */
export function dropCapStyle(
  bodyFamily: string,
  capFamily: string,
  lineHeight: number,
  lines: number
): CSSProperties {
  const body = measureFont(bodyFamily);
  const cap = measureFont(capFamily);
  const size = ((lines - 1) * lineHeight + body.capHeight) / cap.capHeight;
  const baseline =
    (lines - 1) * lineHeight + (lineHeight + body.ascent - body.descent) / 2;
  const height = Math.max(2 * baseline - (cap.ascent - cap.descent) * size, 0);
  const room =
    Math.min(
      Math.max(height, (lines - 0.6) * lineHeight),
      (lines - 0.05) * lineHeight
    ) - height;
  return {
    float: "left",
    fontFamily: `"${capFamily}", "${bodyFamily}", serif`,
    fontSize: `${size}em`,
    lineHeight: height / size,
    paddingRight: "0.08em",
    marginBottom: `${room / size}em`,
    textIndent: 0,
  };
}
