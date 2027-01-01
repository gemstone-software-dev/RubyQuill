export type TrimId =
  | "pocket"
  | "compact"
  | "digest"
  | "trade"
  | "b_format"
  | "a5"
  | "royal"
  | "custom";

export type PrintInterior = "mono" | "color";
export type PrintUnit = "in" | "mm";
export type FrontMatterFolios = "none" | "roman";
export type FolioPlacement = "bottom-center" | "bottom-outer" | "upper-outer";
export type PrintUrlMode = "notes" | "markdown" | "inline";
export type PrintUrlMarkerStyle = "alpha" | "roman";
export type PrintUrlPlacement = "end-of-chapter" | "back-matter";
export type TocTracking = "auto" | "leaders" | "bands" | "none";

export type PrintSettings = {
  trim_id: TrimId;
  custom_width: number;
  custom_height: number;
  custom_unit: PrintUnit;
  bleed: boolean;
  interior: PrintInterior;
  front_matter_folios: FrontMatterFolios;
  folio_placement: FolioPlacement;
  running_headers: boolean;
  chapter_recto: boolean;
  even_page_count: boolean;
  scale_type_for_trim: boolean;
  large_print?: boolean;
  url_mode: PrintUrlMode;
  url_marker_style: PrintUrlMarkerStyle;
  url_placement: PrintUrlPlacement;
  url_qr: boolean;
  toc_tracking: TocTracking;
};

export const DEFAULT_PRINT: PrintSettings = {
  trim_id: "trade",
  custom_width: 6,
  custom_height: 9,
  custom_unit: "in",
  bleed: false,
  interior: "mono",
  front_matter_folios: "none",
  folio_placement: "bottom-center",
  running_headers: true,
  chapter_recto: true,
  even_page_count: true,
  scale_type_for_trim: true,
  url_mode: "notes",
  url_marker_style: "alpha",
  url_placement: "end-of-chapter",
  url_qr: false,
  toc_tracking: "auto",
};

export const TRIM_GROUPS: {
  label: string;
  options: { id: TrimId; label: string }[];
}[] = [
  {
    label: "US Standard",
    options: [
      { id: "pocket", label: '4.25" × 7" — Pocket Paperback' },
      {
        id: "compact",
        label: '5" × 8" — Compact PB / HC (Hardy Boys size)',
      },
      {
        id: "digest",
        label: '5.5" × 8.5" — Classic Book Club HC / Trade',
      },
      { id: "trade", label: '6" × 9" — Modern Trade HC / Large PB' },
    ],
  },
  {
    label: "UK / International",
    options: [
      {
        id: "b_format",
        label: '5.06" × 7.81" — B-Format (129 × 198 mm)',
      },
      { id: "a5", label: '5.83" × 8.27" — A5 (148 × 210 mm)' },
      { id: "royal", label: '6.14" × 9.21" — Royal (156 × 234 mm)' },
    ],
  },
  {
    label: "Custom",
    options: [
      { id: "custom", label: "Custom (width × height in in or mm)" },
    ],
  },
];

export const TRIM_HELP: Record<TrimId, string> = {
  pocket:
    "IngramSpark paperback. KDP standard sizes start at 5×8; 4.25×7 can still go up as a custom KDP paperback. No hardcover.",
  compact: "IngramSpark paperback and hardcover. KDP paperback.",
  digest:
    "Paperback and hardcover on both KDP and IngramSpark.",
  trade:
    "Paperback and hardcover on both KDP and IngramSpark. Default trim.",
  b_format:
    "KDP and IngramSpark paperback. Neither platform offers hardcover at this size.",
  a5: "IngramSpark paperback and case-laminate hardcover. US KDP can take it as a custom paperback.",
  royal:
    "Paperback and hardcover on both platforms. KDP treats this as a large trim, so print cost is higher.",
  custom:
    "Width 4–8.5 in (102–216 mm), height 6–11.69 in (152–297 mm). Confirm the size with both printers before upload.",
};

const TRIM_IDS = new Set<string>(
  TRIM_GROUPS.flatMap((group) => group.options.map((option) => option.id))
);

const TRIM_WIDTH_IN: Record<Exclude<TrimId, "custom">, number> = {
  pocket: 4.25,
  compact: 5,
  digest: 5.5,
  trade: 6,
  b_format: 5.06,
  a5: 5.83,
  royal: 6.14,
};

const TRIM_TYPE_SCALE: Record<
  Exclude<TrimId, "custom">,
  { factor: number; lineHeight: number; label: string }
> = {
  pocket: { factor: 0.8, lineHeight: 1.3, label: "Pocket" },
  compact: { factor: 0.85, lineHeight: 1.35, label: "Compact" },
  digest: { factor: 0.88, lineHeight: 1.38, label: "Digest" },
  trade: { factor: 0.9, lineHeight: 1.4, label: "Trade" },
  b_format: { factor: 0.85, lineHeight: 1.35, label: "B-format" },
  a5: { factor: 0.88, lineHeight: 1.38, label: "A5" },
  royal: { factor: 0.9, lineHeight: 1.4, label: "Royal" },
};

function nearestTrimId(widthIn: number): Exclude<TrimId, "custom"> {
  let best: Exclude<TrimId, "custom"> = "trade";
  let bestDelta = Number.POSITIVE_INFINITY;
  (Object.keys(TRIM_WIDTH_IN) as Exclude<TrimId, "custom">[]).forEach((id) => {
    const delta = Math.abs(TRIM_WIDTH_IN[id] - widthIn);
    if (delta < bestDelta) {
      best = id;
      bestDelta = delta;
    }
  });
  return best;
}

function formatPt(value: number): string {
  const rounded = Math.round(value * 100) / 100;
  return Number.isInteger(rounded) ? String(rounded) : String(rounded);
}

const US_LARGE_PRINT_UPGRADES: ReadonlySet<TrimId> = new Set([
  "pocket",
  "compact",
  "digest",
]);
const UK_LARGE_PRINT_UPGRADES: ReadonlySet<TrimId> = new Set([
  "b_format",
  "a5",
]);
const UK_TRIM_IDS: ReadonlySet<TrimId> = new Set([
  "b_format",
  "a5",
  "royal",
]);

function customTrimInches(print: PrintSettings): { width: number; height: number } {
  if (print.custom_unit === "mm") {
    return {
      width: print.custom_width / 25.4,
      height: print.custom_height / 25.4,
    };
  }
  return { width: print.custom_width, height: print.custom_height };
}

/** Raise a too-small trim for a large-print job. Author can still edit it. */
export function upgradeTrimForLargePrint(print: PrintSettings): PrintSettings {
  if (print.trim_id === "custom") {
    const size = customTrimInches(print);
    if (size.width >= 6 && size.height >= 9) {
      return print;
    }
    const nearest = nearestTrimId(size.width);
    return {
      ...print,
      trim_id: UK_TRIM_IDS.has(nearest) ? "royal" : "trade",
    };
  }
  if (US_LARGE_PRINT_UPGRADES.has(print.trim_id)) {
    return { ...print, trim_id: "trade" };
  }
  if (UK_LARGE_PRINT_UPGRADES.has(print.trim_id)) {
    return { ...print, trim_id: "royal" };
  }
  return print;
}

export function largePrintTrimNote(
  before: PrintSettings,
  after: PrintSettings
): string | null {
  if (
    before.trim_id === after.trim_id &&
    before.custom_width === after.custom_width &&
    before.custom_height === after.custom_height &&
    before.custom_unit === after.custom_unit
  ) {
    return null;
  }
  if (after.trim_id === "royal") {
    return "Trim size has been changed to royal. Adjust if desired.";
  }
  return "Trim size has been changed to 6×9. Adjust if desired.";
}

export function printTypeScaleHint(
  print: PrintSettings,
  bodyPt = 12
): string {
  if (print.large_print) {
    return "Large print uses 18pt Atkinson Hyperlegible Next. Trim type scaling is off for this job.";
  }
  if (!print.scale_type_for_trim) {
    return "Print PDF uses the project type sizes.";
  }
  const widthIn =
    print.trim_id === "custom"
      ? print.custom_unit === "mm"
        ? print.custom_width / 25.4
        : print.custom_width
      : TRIM_WIDTH_IN[print.trim_id];
  const trimId =
    print.trim_id === "custom" ? nearestTrimId(widthIn) : print.trim_id;
  const scale = TRIM_TYPE_SCALE[trimId];
  const size = formatPt(bodyPt * scale.factor);
  return `${scale.label}: ${size}pt body, line height ${scale.lineHeight.toFixed(2)}`;
}

export function printFromConfig(raw: unknown): PrintSettings {
  const data =
    raw && typeof raw === "object" ? (raw as Record<string, unknown>) : {};
  const trim = String(data.trim_id || DEFAULT_PRINT.trim_id);
  const unit = data.custom_unit === "mm" ? "mm" : "in";
  const interior = data.interior === "color" ? "color" : "mono";
  const width = Number(data.custom_width);
  const height = Number(data.custom_height);
  const folios = data.front_matter_folios === "roman" ? "roman" : "none";
  const placement = folioPlacementFromValue(data.folio_placement);
  const urlMode =
    data.url_mode === "markdown" || data.url_mode === "inline"
      ? data.url_mode
      : "notes";
  const urlMarker = data.url_marker_style === "roman" ? "roman" : "alpha";
  const urlPlacement =
    data.url_placement === "back-matter" ? "back-matter" : "end-of-chapter";
  const tocTracking =
    data.toc_tracking === "leaders" ||
    data.toc_tracking === "bands" ||
    data.toc_tracking === "none"
      ? data.toc_tracking
      : "auto";
  return {
    trim_id: TRIM_IDS.has(trim) ? (trim as TrimId) : "trade",
    custom_width: Number.isFinite(width) && width > 0 ? width : DEFAULT_PRINT.custom_width,
    custom_height:
      Number.isFinite(height) && height > 0
        ? height
        : DEFAULT_PRINT.custom_height,
    custom_unit: unit,
    bleed: Boolean(data.bleed),
    interior,
    front_matter_folios: folios,
    folio_placement: placement,
    running_headers: data.running_headers !== false,
    chapter_recto: data.chapter_recto !== false,
    even_page_count: data.even_page_count !== false,
    scale_type_for_trim: data.scale_type_for_trim !== false,
    large_print: false,
    url_mode: urlMode,
    url_marker_style: urlMarker,
    url_placement: urlPlacement,
    url_qr: data.url_qr === true,
    toc_tracking: tocTracking,
  };
}

export function folioPlacementFromValue(value: unknown): FolioPlacement {
  if (value === "upper-outer" || value === "bottom-outer") {
    return value;
  }
  return "bottom-center";
}

export function tocTrackingFromValue(value: string): TocTracking {
  if (value === "leaders" || value === "bands" || value === "none") {
    return value;
  }
  return "auto";
}

export function tocTrackingHint(print: PrintSettings): string {
  if (print.toc_tracking === "bands" && print.interior === "mono") {
    return "Alternate row bands print as a light gray stripe on black & white interiors.";
  }
  return "Auto uses leader dots on black & white and pastel row bands on color.";
}
