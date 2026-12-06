/**
 * Single-pass manuscript metrics per SPEC:
 * strip tags/comments/annotations, unescape entities, treat em-dash as word boundary.
 */

export type TextMetrics = {
  words: number;
  characters: number;
  pages: number;
  tokens: number;
};

export type SceneCounts = {
  words: number;
  characters: number;
};

export type ScopeStats = {
  words: number;
  pages: number;
  delta: number;
};

/** Publishing page estimate from summed character counts. */
export function pagesFromChars(characters: number): number {
  return characters === 0 ? 0 : characters / 6 / 250;
}

export function scopeStats(
  counts: SceneCounts,
  baselineWords: number
): ScopeStats {
  return {
    words: counts.words,
    pages: pagesFromChars(counts.characters),
    delta: counts.words - baselineWords,
  };
}

const COMMENT_MARK_RE = /<mark\b[^>]*data-rq-comment\b[^>]*>[\s\S]*?<\/mark>/gi;
const FOOTNOTES_DIV_RE =
  /<div\b[^>]*data-rq-footnotes\b[^>]*>[\s\S]*?<\/div>/gi;
const FOOTNOTE_REF_RE =
  /<sup\b[^>]*data-rq-fn-ref\b[^>]*>[\s\S]*?<\/sup>/gi;
const LEGACY_FOOTNOTE_RE =
  /<sup\b[^>]*data-rq-footnote-id\b[^>]*>[\s\S]*?<\/sup>/gi;
const TAG_RE = /<[^>]+>/g;
const ENTITY_RE = /&(#x?[0-9a-f]+|[a-z]+);/gi;

const ENTITIES: Record<string, string> = {
  amp: "&",
  lt: "<",
  gt: ">",
  quot: '"',
  apos: "'",
  nbsp: " ",
  mdash: "—",
  ndash: "–",
  hellip: "…",
};

function unescapeEntities(text: string): string {
  return text.replace(ENTITY_RE, (_, name: string) => {
    const lower = name.toLowerCase();
    if (lower.startsWith("#x")) {
      return String.fromCodePoint(parseInt(lower.slice(2), 16));
    }
    if (lower.startsWith("#")) {
      return String.fromCodePoint(parseInt(lower.slice(1), 10));
    }
    return ENTITIES[lower] ?? "";
  });
}

export function computeMetrics(html: string): TextMetrics {
  let text = html.replace(COMMENT_MARK_RE, " ");
  text = text.replace(FOOTNOTES_DIV_RE, " ");
  text = text.replace(FOOTNOTE_REF_RE, " ");
  text = text.replace(LEGACY_FOOTNOTE_RE, " ");
  text = text.replace(TAG_RE, " ");
  text = unescapeEntities(text);
  // Em-dashes are word boundaries
  text = text.replace(/—/g, " ");
  text = text.replace(/\s+/g, " ").trim();

  const characters = text.length;
  const words = text === "" ? 0 : text.split(" ").filter(Boolean).length;
  const pages = characters === 0 ? 0 : characters / 6 / 250;
  const tokens = Math.ceil(characters / 4);

  return { words, characters, pages, tokens };
}

/** Word/character counts for the footnotes container only (optional UI). */
export function computeFootnoteMetrics(html: string): SceneCounts {
  const parts = html.match(
    /<div\b[^>]*data-rq-footnotes\b[^>]*>[\s\S]*?<\/div>/gi
  );
  if (!parts) return { words: 0, characters: 0 };
  let text = parts.join(" ");
  text = text.replace(TAG_RE, " ");
  text = unescapeEntities(text);
  text = text.replace(/—/g, " ");
  text = text.replace(/\s+/g, " ").trim();
  const characters = text.length;
  const words = text === "" ? 0 : text.split(" ").filter(Boolean).length;
  return { words, characters };
}
