export type ChapterHeadingFormat =
  | "bare-number"
  | "chapter-number"
  | "title"
  | "chapter-number-title";

export const DEFAULT_CHAPTER_HEADING_FORMAT: ChapterHeadingFormat =
  "chapter-number-title";

export const CHAPTER_HEADING_OPTIONS: {
  id: ChapterHeadingFormat;
  label: string;
  preview: string;
}[] = [
  { id: "bare-number", label: "Bare number", preview: "1" },
  { id: "chapter-number", label: "Chapter and number", preview: "Chapter 1" },
  { id: "title", label: "Chapter title", preview: "Smoke on the Ridge" },
  {
    id: "chapter-number-title",
    label: "Chapter number and title",
    preview: "Chapter 1: Smoke on the Ridge",
  },
];

export function chapterHeadingFromConfig(
  raw: unknown
): ChapterHeadingFormat {
  const value = String(raw || "").trim();
  if (
    value === "bare-number" ||
    value === "chapter-number" ||
    value === "title" ||
    value === "chapter-number-title"
  ) {
    return value;
  }
  return DEFAULT_CHAPTER_HEADING_FORMAT;
}
