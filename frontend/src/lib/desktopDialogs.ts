/** Native save and folder dialogs, present only in the desktop window. */

import { useEffect, useState } from "react";

type DesktopApi = {
  choose_save_path: (suggested_name: string) => Promise<string | null>;
  choose_folder: (start_dir: string) => Promise<string | null>;
};

type PywebviewWindow = Window & {
  pywebview?: { api?: Partial<DesktopApi> };
};

function readApi(): DesktopApi | null {
  const api = (window as PywebviewWindow).pywebview?.api;
  if (
    api &&
    typeof api.choose_save_path === "function" &&
    typeof api.choose_folder === "function"
  ) {
    return api as DesktopApi;
  }
  return null;
}

/** True once the desktop window has exposed its dialog methods. */
export function desktopDialogsReady(): boolean {
  return readApi() !== null;
}

async function desktopApi(): Promise<DesktopApi | null> {
  const ready = readApi();
  if (ready) return ready;
  if (!("pywebview" in window)) return null;
  await new Promise<void>((resolve) => {
    const done = () => resolve();
    window.addEventListener("pywebviewready", done, { once: true });
    window.setTimeout(done, 2000);
  });
  return readApi();
}

/** Show Browse buttons only in the desktop window. */
export function useDesktopDialogs(): boolean {
  const [ready, setReady] = useState(desktopDialogsReady);
  useEffect(() => {
    if (ready) return;
    const update = () => setReady(desktopDialogsReady());
    window.addEventListener("pywebviewready", update);
    const timer = window.setTimeout(update, 500);
    return () => {
      window.removeEventListener("pywebviewready", update);
      window.clearTimeout(timer);
    };
  }, [ready]);
  return ready;
}

async function readError(res: Response): Promise<string> {
  let detail = res.statusText;
  try {
    const body = (await res.json()) as { detail?: unknown };
    if (typeof body.detail === "string") detail = body.detail;
  } catch {
    /* keep status text */
  }
  return detail || `HTTP ${res.status}`;
}

/**
 * Save *blob* with the desktop Save dialog.
 * Returns false when this is not the desktop window, so the caller can use
 * the browser download. Cancel returns true and writes nothing.
 */
export async function saveBlobOnDesktop(
  filename: string,
  blob: Blob
): Promise<boolean> {
  const api = await desktopApi();
  if (!api) return false;
  const path = await api.choose_save_path(filename || "download");
  if (!path) return true;
  const res = await fetch("/api/desktop/save", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/octet-stream" },
    body: blob,
  });
  if (!res.ok) throw new Error(await readError(res));
  return true;
}

/** Pick a folder. Null means cancel, or that this is not the desktop window. */
export async function chooseFolder(startDir: string): Promise<string | null> {
  const api = await desktopApi();
  if (!api) return null;
  const path = await api.choose_folder(startDir || "");
  return path || null;
}

/** Download a Rights file, using the desktop Save dialog when it is available. */
export async function downloadRightsFile(
  url: string,
  filename: string
): Promise<void> {
  if (!(await desktopApi())) {
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    return;
  }
  const res = await fetch(url, { credentials: "include" });
  if (!res.ok) throw new Error(await readError(res));
  await saveBlobOnDesktop(filename, await res.blob());
}
