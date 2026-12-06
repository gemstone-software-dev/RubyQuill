/** Footnote id + marker helpers shared by the editor and metrics. */

export type FootnoteMarkerStyle = "ordinal" | "symbol" | "id";

export const FOOTNOTE_ID_RE = /^[A-Za-z0-9_-]+$/;

const SYMBOLS = ["*", "†", "‡", "§", "‖", "¶"] as const;

export function isValidFootnoteId(id: string): boolean {
  return FOOTNOTE_ID_RE.test(id);
}

/** Next unused integer id ("1", "2", …) among ids already present. */
export function nextIntegerFootnoteId(used: Iterable<string>): string {
  const taken = new Set(used);
  let n = 1;
  while (taken.has(String(n))) n += 1;
  return String(n);
}

/** Ordinal index (1-based) for an id among first-appearance order. */
export function ordinalForId(orderedUniqueIds: string[], id: string): number {
  const idx = orderedUniqueIds.indexOf(id);
  return idx >= 0 ? idx + 1 : orderedUniqueIds.length + 1;
}

export function symbolForOrdinal(ordinal: number): string {
  if (ordinal < 1) return SYMBOLS[0];
  const zero = ordinal - 1;
  const base = SYMBOLS[zero % SYMBOLS.length];
  const reps = Math.floor(zero / SYMBOLS.length) + 1;
  return base.repeat(reps);
}

export function markerLabel(
  style: FootnoteMarkerStyle,
  id: string,
  orderedUniqueIds: string[]
): string {
  if (style === "id") return id;
  const ord = ordinalForId(orderedUniqueIds, id);
  if (style === "symbol") return symbolForOrdinal(ord);
  return String(ord);
}

function decodeAttr(value: string): string {
  return value
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&amp;/g, "&");
}

function escapeText(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function sanitizeMigratedId(raw: string, used: Set<string>): string {
  let id = raw
    .replace(/[^A-Za-z0-9_-]/g, "-")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "");
  if (!id || !isValidFootnoteId(id) || used.has(id)) {
    id = nextIntegerFootnoteId(used);
  }
  used.add(id);
  return id;
}

const LEGACY_SUP_RE =
  /<sup\b([^>]*\bdata-rq-footnote-id\s*=\s*["']([^"']*)["'][^>]*)>([\s\S]*?)<\/sup>/gi;

/**
 * Rewrite legacy atom footnotes (`data-rq-footnote-id` + `data-rq-content`)
 * into ref + scene-end `<div data-rq-footnotes>` asides.
 */
export function migrateLegacyFootnotesHtml(html: string): string {
  if (!html || !/data-rq-footnote-id/i.test(html)) return html;

  const used = new Set<string>();
  // Collect existing new-format ids so we don't collide.
  for (const m of html.matchAll(/\bdata-rq-fn-(?:ref|id)\s*=\s*["']([^"']+)["']/gi)) {
    if (isValidFootnoteId(m[1])) used.add(m[1]);
  }

  const notes = new Map<string, string>(); // id -> plain text body
  const idMap = new Map<string, string>(); // legacy id -> sanitized

  const body = html.replace(LEGACY_SUP_RE, (_full, attrs: string, legacyId: string) => {
    const contentMatch = attrs.match(/\bdata-rq-content\s*=\s*["']([^"']*)["']/i);
    const content = contentMatch ? decodeAttr(contentMatch[1]) : "";

    let id = idMap.get(legacyId);
    if (!id) {
      id = sanitizeMigratedId(legacyId, used);
      idMap.set(legacyId, id);
      if (!notes.has(id)) notes.set(id, content);
    }
    return `<sup data-rq-fn-ref="${id}" class="rq-footnote"><a href="#fn-${id}" role="doc-noteref">[${id}]</a></sup>`;
  });

  if (notes.size === 0) return body;

  const asides = [...notes.entries()]
    .map(
      ([id, text]) =>
        `<aside id="fn-${id}" data-rq-fn-id="${id}" role="doc-footnote"><p>${escapeText(text)}</p></aside>`
    )
    .join("");

  // Merge into existing footnotes container if present.
  const containerRe =
    /<div\b([^>]*\bdata-rq-footnotes\b[^>]*)>([\s\S]*?)<\/div>/i;
  if (containerRe.test(body)) {
    return body.replace(containerRe, (_m, attrs: string, inner: string) => {
      return `<div${attrs}>${inner}${asides}</div>`;
    });
  }

  return `${body}<div class="rq-footnotes" data-rq-footnotes="true">${asides}</div>`;
}
