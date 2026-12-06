import type {
  CustomSubstitutionRule,
  TypographyBuiltinKey,
  TypographyBuiltinToggles,
  TypographyPreferences,
} from "@/api/types";

export const TYPOGRAPHY_BUILTIN_KEYS: TypographyBuiltinKey[] = [
  "emDash",
  "ellipsis",
  "openDoubleQuote",
  "closeDoubleQuote",
  "openSingleQuote",
  "closeSingleQuote",
  "leftArrow",
  "rightArrow",
  "copyright",
  "trademark",
  "servicemark",
  "registeredTrademark",
  "oneHalf",
  "plusMinus",
  "notEqual",
  "laquo",
  "raquo",
  "multiplication",
  "superscriptTwo",
  "superscriptThree",
  "oneQuarter",
  "threeQuarters",
];

export const TYPOGRAPHY_BUILTIN_LABELS: Record<TypographyBuiltinKey, string> = {
  emDash: "-- to em dash",
  ellipsis: "... to ellipsis",
  openDoubleQuote: "Opening double quotes",
  closeDoubleQuote: "Closing double quotes",
  openSingleQuote: "Opening single quotes",
  closeSingleQuote: "Closing single quotes",
  leftArrow: "<- to left arrow",
  rightArrow: "-> to right arrow",
  copyright: "(c) to copyright",
  trademark: "(tm) to trademark",
  servicemark: "(sm) to service mark",
  registeredTrademark: "(r) to registered mark",
  oneHalf: "1/2 to one-half",
  plusMinus: "+/- to plus-minus",
  notEqual: "!= to not-equal",
  laquo: "<< to left guillemet",
  raquo: ">> to right guillemet",
  multiplication: "2x3 to multiplication sign",
  superscriptTwo: "^2 to superscript 2",
  superscriptThree: "^3 to superscript 3",
  oneQuarter: "1/4 to one-quarter",
  threeQuarters: "3/4 to three-quarters",
};

export type EffectiveTypography = {
  builtin: Record<TypographyBuiltinKey, boolean>;
  custom: CustomSubstitutionRule[];
};

function normalizeRule(raw: unknown): CustomSubstitutionRule | null {
  if (!raw || typeof raw !== "object") return null;
  const obj = raw as Record<string, unknown>;
  const trigger = String(obj.trigger ?? "").trim();
  const replacement = String(obj.replacement ?? "");
  if (!trigger) return null;
  return {
    trigger,
    replacement,
    enabled: obj.enabled !== false,
  };
}

export function normalizeTypographyPreferences(
  input: unknown
): TypographyPreferences {
  if (!input || typeof input !== "object") return {};
  const raw = input as Record<string, unknown>;
  const builtinRaw =
    raw.builtin && typeof raw.builtin === "object"
      ? (raw.builtin as Record<string, unknown>)
      : {};
  const builtin: TypographyBuiltinToggles = {};
  for (const key of TYPOGRAPHY_BUILTIN_KEYS) {
    if (typeof builtinRaw[key] === "boolean") builtin[key] = builtinRaw[key] as boolean;
  }
  const customRaw = Array.isArray(raw.custom) ? raw.custom : [];
  const seen = new Set<string>();
  const custom: CustomSubstitutionRule[] = [];
  for (const entry of customRaw) {
    const rule = normalizeRule(entry);
    if (!rule) continue;
    if (seen.has(rule.trigger)) continue;
    seen.add(rule.trigger);
    custom.push(rule);
  }
  return {
    builtin,
    custom,
  };
}

function mergeCustom(
  userRules: CustomSubstitutionRule[],
  projectRules: CustomSubstitutionRule[]
): CustomSubstitutionRule[] {
  const map = new Map<string, CustomSubstitutionRule>();
  for (const row of userRules) map.set(row.trigger, row);
  for (const row of projectRules) map.set(row.trigger, row);
  return [...map.values()];
}

export function resolveTypography(
  user: TypographyPreferences | undefined,
  project: TypographyPreferences | undefined
): EffectiveTypography {
  const userNorm = normalizeTypographyPreferences(user);
  const projectNorm = normalizeTypographyPreferences(project);
  const builtin = {} as Record<TypographyBuiltinKey, boolean>;
  for (const key of TYPOGRAPHY_BUILTIN_KEYS) {
    const v = projectNorm.builtin?.[key];
    if (typeof v === "boolean") {
      builtin[key] = v;
      continue;
    }
    const uv = userNorm.builtin?.[key];
    builtin[key] = typeof uv === "boolean" ? uv : true;
  }
  return {
    builtin,
    custom: mergeCustom(userNorm.custom || [], projectNorm.custom || []),
  };
}

export function rulesToMap(
  rows: CustomSubstitutionRule[]
): Map<string, CustomSubstitutionRule> {
  return new Map(rows.map((row) => [row.trigger, row]));
}
