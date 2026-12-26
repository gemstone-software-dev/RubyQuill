import { useSyncExternalStore } from "react";
import type { AssetImage } from "@/api/types";

type Listener = () => void;

let mtimes: Record<string, number> = {};
const listeners = new Set<Listener>();

function emit(): void {
  for (const listener of listeners) listener();
}

/** Keep display URLs in sync after list/replace without rewriting stored paths. */
export function setImageDisplayMtimes(images: AssetImage[]): void {
  const next: Record<string, number> = {};
  for (const img of images) {
    if (typeof img.mtime === "number" && Number.isFinite(img.mtime)) {
      next[img.name] = img.mtime;
    }
  }
  mtimes = next;
  emit();
}

export function subscribeImageDisplayMtimes(listener: Listener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function getImageDisplayMtimes(): Record<string, number> {
  return mtimes;
}

export function useImageDisplayMtimes(): Record<string, number> {
  return useSyncExternalStore(
    subscribeImageDisplayMtimes,
    getImageDisplayMtimes,
    getImageDisplayMtimes
  );
}

export function imageNameFromRef(ref: string | null | undefined): string {
  const raw = (ref || "").trim();
  if (!raw) return "";
  const noQuery = raw.split("?")[0].split("#")[0];
  const slash = noQuery.lastIndexOf("/");
  const name = slash >= 0 ? noQuery.slice(slash + 1) : noQuery;
  try {
    return decodeURIComponent(name);
  } catch {
    return name;
  }
}

/** Append ``?v=mtime`` for rendering. Stored scene/config paths stay unchanged. */
export function imageDisplayUrl(
  url: string,
  mtime?: number | null,
  name?: string | null
): string {
  if (!url) return url;
  const base = url.split("?")[0].split("#")[0];
  const key = name || imageNameFromRef(base);
  const stamp =
    typeof mtime === "number" && Number.isFinite(mtime)
      ? mtime
      : key
        ? mtimes[key]
        : undefined;
  if (stamp == null) return base;
  return `${base}?v=${stamp}`;
}
