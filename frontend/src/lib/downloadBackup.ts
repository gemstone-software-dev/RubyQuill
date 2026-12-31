/** Save a RubyQuill project backup blob as ``{title}-YYYY-MM-DD.zip``. */

import { saveBlobOnDesktop } from "@/lib/desktopDialogs";

function utcDateStamp(d = new Date()): string {
  const y = d.getUTCFullYear();
  const m = String(d.getUTCMonth() + 1).padStart(2, "0");
  const day = String(d.getUTCDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

/** Human download stem from project title (browser/OS may further sanitize). */
export function downloadBasename(
  title: string | null | undefined,
  fallback = "project"
): string {
  const cleaned = String(title || "")
    .replace(/\0/g, " ")
    .replace(/[/\\]/g, " ")
    .trim()
    .replace(/\s+/g, " ");
  return cleaned || fallback;
}

export function backupSuggestedFilename(
  title: string,
  when = new Date()
): string {
  return `${downloadBasename(title)}-${utcDateStamp(when)}.zip`;
}

type SaveFilePickerWindow = Window & {
  showSaveFilePicker?: (options?: {
    suggestedName?: string;
    types?: Array<{
      description?: string;
      accept: Record<string, string[]>;
    }>;
  }) => Promise<{
    createWritable: () => Promise<{
      write: (data: Blob) => Promise<void>;
      close: () => Promise<void>;
    }>;
  }>;
};

/**
 * Prefer the File System Access save picker when available; otherwise fall
 * back to an ``<a download>`` navigation. User cancel (AbortError) is silent.
 */
export async function saveBackupBlob(
  title: string,
  blob: Blob,
  suggestedName?: string
): Promise<void> {
  const name = suggestedName || backupSuggestedFilename(title);
  if (await saveBlobOnDesktop(name, blob)) return;
  const w = window as SaveFilePickerWindow;

  if (typeof w.showSaveFilePicker === "function") {
    try {
      const handle = await w.showSaveFilePicker({
        suggestedName: name,
        types: [
          {
            description: "RubyQuill backup",
            accept: { "application/zip": [".zip"] },
          },
        ],
      });
      const writable = await handle.createWritable();
      await writable.write(blob);
      await writable.close();
      return;
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      // Fall through to legacy download for unsupported / denied pickers.
    }
  }

  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}
