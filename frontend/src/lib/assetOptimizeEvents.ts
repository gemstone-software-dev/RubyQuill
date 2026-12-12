/** In-tab fan-out for `asset_optimize_progress` WS messages. */

export type AssetOptimizeProgressEvent = {
  type: "asset_optimize_progress";
  job_id: string;
  status: string;
  percent: number;
  message?: string;
  name?: string | null;
  bytes_in?: number | null;
  bytes_out?: number | null;
  strategy?: string | null;
  image?: {
    name: string;
    path: string;
    size: number;
    url: string;
  } | null;
  error?: string | null;
};

type Listener = (ev: AssetOptimizeProgressEvent) => void;

const listeners = new Set<Listener>();

export function subscribeAssetOptimizeProgress(listener: Listener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function publishAssetOptimizeProgress(
  data: Record<string, unknown>
): void {
  if (String(data.type ?? "") !== "asset_optimize_progress") return;
  const ev: AssetOptimizeProgressEvent = {
    type: "asset_optimize_progress",
    job_id: String(data.job_id ?? ""),
    status: String(data.status ?? ""),
    percent: Number(data.percent ?? 0),
    message: data.message != null ? String(data.message) : undefined,
    name: (data.name as string | null | undefined) ?? null,
    bytes_in: (data.bytes_in as number | null | undefined) ?? null,
    bytes_out: (data.bytes_out as number | null | undefined) ?? null,
    strategy: (data.strategy as string | null | undefined) ?? null,
    image: (data.image as AssetOptimizeProgressEvent["image"]) ?? null,
    error: data.error != null ? String(data.error) : null,
  };
  for (const listener of listeners) {
    try {
      listener(ev);
    } catch {
      /* ignore listener errors */
    }
  }
}
