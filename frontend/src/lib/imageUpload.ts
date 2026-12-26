import { api } from "@/api/client";
import type { AssetImage, AssetOptimizeJob } from "@/api/types";
import { subscribeAssetOptimizeProgress } from "@/lib/assetOptimizeEvents";

const OPTIMIZE_PREF_KEY = "rq_optimize_image_uploads";

export function readOptimizePref(defaultValue = true): boolean {
  try {
    const raw = sessionStorage.getItem(OPTIMIZE_PREF_KEY);
    if (raw === null) return defaultValue;
    return raw !== "0" && raw !== "false";
  } catch {
    return defaultValue;
  }
}

export function writeOptimizePref(value: boolean): void {
  try {
    sessionStorage.setItem(OPTIMIZE_PREF_KEY, value ? "1" : "0");
  } catch {
    /* ignore quota / private mode */
  }
}

function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

/** Match backend ``sanitize_filename`` for collision checks. */
export function sanitizeUploadFilename(name: string): string {
  const base = name.replace(/^.*[/\\]/, "");
  const cleaned = base.replace(/[^A-Za-z0-9._-]+/g, "_").replace(/^[._]+|[._]+$/g, "");
  return cleaned;
}

export function existingImageName(
  filename: string,
  existingNames: Iterable<string>
): string | null {
  const safe = sanitizeUploadFilename(filename);
  if (!safe) return null;
  for (const name of existingNames) {
    if (name === safe) return name;
  }
  return null;
}

export function imageSuffixesCompatible(incoming: string, stored: string): boolean {
  const a = (incoming.split(".").pop() || "").toLowerCase();
  const b = (stored.split(".").pop() || "").toLowerCase();
  const left = a === "jpeg" ? "jpg" : a;
  const right = b === "jpeg" ? "jpg" : b;
  return Boolean(left) && left === right;
}

export const REPLACE_CONFIRM =
  "Chapter headers and scene figures that use this file will show the new image.";

export type UploadProgress = {
  jobId: string | null;
  percent: number;
  message: string;
  doneSummary: string | null;
  error: string | null;
};

type UploadKindResult =
  | { kind: "image"; image: AssetImage }
  | { kind: "job"; job_id: string; job: AssetOptimizeJob };

async function waitForUploadResult(
  projectSlug: string,
  result: UploadKindResult,
  onProgress: (p: UploadProgress) => void
): Promise<AssetImage | null> {
  if (result.kind === "image") {
    onProgress({
      jobId: null,
      percent: 100,
      message: "Done",
      doneSummary: null,
      error: null,
    });
    return result.image;
  }

  const jobId = result.job_id;
  let unsub: (() => void) | null = null;
  let pollTimer: number | null = null;

  const applyJob = (job: AssetOptimizeJob) => {
    onProgress({
      jobId,
      percent: Number(job.percent ?? 0),
      message: String(job.message || ""),
      doneSummary: null,
      error: job.status === "error" ? job.error || job.message || "Optimize failed" : null,
    });
  };

  applyJob(result.job);

  return await new Promise<AssetImage | null>((resolve, reject) => {
    let settled = false;
    const finish = (image: AssetImage | null, err?: string) => {
      if (settled) return;
      settled = true;
      unsub?.();
      if (pollTimer != null) window.clearInterval(pollTimer);
      if (err) {
        onProgress({
          jobId,
          percent: 0,
          message: err,
          doneSummary: null,
          error: err,
        });
        reject(new Error(err));
        return;
      }
      const bytesIn = result.job.bytes_in;
      const bytesOut = image?.size;
      let doneSummary: string | null = null;
      if (
        typeof bytesIn === "number" &&
        typeof bytesOut === "number" &&
        bytesOut < bytesIn
      ) {
        doneSummary = `${formatBytes(bytesIn)} → ${formatBytes(bytesOut)}`;
      }
      onProgress({
        jobId,
        percent: 100,
        message: "Done",
        doneSummary,
        error: null,
      });
      resolve(image);
    };

    unsub = subscribeAssetOptimizeProgress((ev) => {
      if (ev.job_id !== jobId) return;
      onProgress({
        jobId,
        percent: ev.percent,
        message: ev.message || "",
        doneSummary: null,
        error: ev.status === "error" ? ev.error || ev.message || "Optimize failed" : null,
      });
      if (ev.status === "done") {
        finish(ev.image ?? null);
      } else if (ev.status === "error") {
        finish(null, ev.error || ev.message || "Optimize failed");
      }
    });

    pollTimer = window.setInterval(() => {
      void api
        .getImageOptimizeJob(projectSlug, jobId)
        .then((res) => {
          applyJob(res.job);
          if (res.job.status === "done") {
            finish(res.job.image ?? null);
          } else if (res.job.status === "error") {
            finish(null, res.job.error || res.job.message || "Optimize failed");
          }
        })
        .catch(() => undefined);
    }, 400);
  });
}

export async function uploadProjectImage(
  projectSlug: string,
  file: File,
  optimize: boolean,
  onProgress: (p: UploadProgress) => void
): Promise<AssetImage | null> {
  onProgress({
    jobId: null,
    percent: optimize ? 1 : 100,
    message: optimize ? "Uploading…" : "Saving…",
    doneSummary: null,
    error: null,
  });

  const result = await api.uploadImage(projectSlug, file, { optimize });
  return waitForUploadResult(projectSlug, result, onProgress);
}

export async function replaceProjectImage(
  projectSlug: string,
  name: string,
  file: File,
  optimize: boolean,
  onProgress: (p: UploadProgress) => void
): Promise<AssetImage | null> {
  onProgress({
    jobId: null,
    percent: optimize ? 1 : 100,
    message: optimize ? "Uploading…" : "Saving…",
    doneSummary: null,
    error: null,
  });

  const result = await api.replaceImage(projectSlug, name, file, { optimize });
  return waitForUploadResult(projectSlug, result, onProgress);
}
