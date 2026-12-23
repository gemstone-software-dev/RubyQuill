import type { ProjectConfig } from "@/api/types";

export type IsbnEntry = {
  description: string;
  isbn: string;
};

const ISBN_PREFIX_RE = /^ISBN(?:-1[03])?:?\s*/i;

export function emptyIsbnRow(): IsbnEntry {
  return { description: "", isbn: "" };
}

export function isbnsFromConfig(
  config: Pick<ProjectConfig, "isbns" | "isbn"> | null | undefined
): IsbnEntry[] {
  const raw = config?.isbns;
  if (Array.isArray(raw) && raw.length) {
    return raw.map((row) => ({
      description: String(row?.description || ""),
      isbn: String(row?.isbn || ""),
    }));
  }
  const legacy = String(config?.isbn || "").trim();
  if (legacy) return [{ description: "", isbn: legacy }];
  return [emptyIsbnRow()];
}

export function cleanedIsbnRows(rows: IsbnEntry[]): IsbnEntry[] {
  return rows
    .map((row) => ({
      description: row.description.trim(),
      isbn: row.isbn.trim(),
    }))
    .filter((row) => row.isbn);
}

export function compactIsbn(raw: string): string {
  return raw.trim().replace(ISBN_PREFIX_RE, "").replace(/[\s-]+/g, "").toUpperCase();
}

function isbn10ChecksumOk(compact: string): boolean {
  if (compact.length !== 10) return false;
  const body = compact.slice(0, 9);
  const check = compact.slice(9);
  if (!/^\d{9}$/.test(body) || !/^[\dX]$/.test(check)) return false;
  let total = 0;
  for (let i = 0; i < 9; i += 1) {
    total += Number(body[i]) * (10 - i);
  }
  const remainder = (11 - (total % 11)) % 11;
  const expected = remainder === 10 ? "X" : String(remainder);
  return check === expected;
}

function isbn13ChecksumOk(compact: string): boolean {
  if (!/^\d{13}$/.test(compact)) return false;
  let total = 0;
  for (let i = 0; i < 12; i += 1) {
    total += Number(compact[i]) * (i % 2 === 0 ? 1 : 3);
  }
  const expected = String((10 - (total % 10)) % 10);
  return compact[12] === expected;
}

export function isbnChecksumOk(raw: string): boolean {
  const compact = compactIsbn(raw);
  if (compact.length === 10) return isbn10ChecksumOk(compact);
  if (compact.length === 13) return isbn13ChecksumOk(compact);
  return false;
}

export function isbnRowsError(rows: IsbnEntry[]): string | null {
  for (const row of cleanedIsbnRows(rows)) {
    if (!isbnChecksumOk(row.isbn)) {
      return `Invalid ISBN checksum: ${row.isbn}`;
    }
  }
  return null;
}
