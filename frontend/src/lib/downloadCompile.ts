/** Trigger a browser download for a compile artifact blob. */

import { saveBlobOnDesktop } from "@/lib/desktopDialogs";

export async function saveCompileBlob(
  filename: string,
  blob: Blob
): Promise<void> {
  if (await saveBlobOnDesktop(filename || "manuscript-html.zip", blob)) return;
  const url = URL.createObjectURL(blob);
  try {
    const a = document.createElement("a");
    a.href = url;
    a.download = filename || "manuscript-html.zip";
    document.body.appendChild(a);
    a.click();
    a.remove();
  } finally {
    URL.revokeObjectURL(url);
  }
}
