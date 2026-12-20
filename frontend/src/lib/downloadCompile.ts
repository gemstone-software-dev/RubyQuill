/** Trigger a browser download for a compile artifact blob. */

export async function saveCompileBlob(
  filename: string,
  blob: Blob
): Promise<void> {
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
