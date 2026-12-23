import type { ProjectConfig } from "@/api/types";

export type IsbnEntry = {
  description: string;
  isbn: string;
};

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
