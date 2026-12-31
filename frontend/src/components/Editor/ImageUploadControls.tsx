import { useState } from "react";
import {
  existingImageName,
  readOptimizePref,
  imageSuffixesCompatible,
  replaceProjectImage,
  uploadProjectImage,
  writeOptimizePref,
  type UploadProgress,
} from "@/lib/imageUpload";
import { cn } from "@/lib/utils";
import { ImageNameCollisionDialog } from "./ImageNameCollisionDialog";

type Props = {
  projectSlug: string;
  disabled?: boolean;
  className?: string;
  /** Compact binder-style layout */
  compact?: boolean;
  existingNames?: string[];
  onUploaded?: () => void;
};

export function ImageUploadControls({
  projectSlug,
  disabled,
  className,
  compact,
  existingNames = [],
  onUploaded,
}: Props) {
  const [optimize, setOptimize] = useState(() => readOptimizePref(true));
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<UploadProgress | null>(null);
  const [pendingFile, setPendingFile] = useState<File | null>(null);
  const [collisionName, setCollisionName] = useState<string | null>(null);

  const runUpload = (file: File, replaceName: string | null) => {
    setBusy(true);
    setProgress({
      jobId: null,
      percent: 0,
      message: "Starting…",
      doneSummary: null,
      error: null,
    });
    const work = replaceName
      ? replaceProjectImage(projectSlug, replaceName, file, optimize, setProgress)
      : uploadProjectImage(projectSlug, file, optimize, setProgress);
    void work
      .then(() => {
        onUploaded?.();
      })
      .catch((err) => {
        setProgress((prev) => ({
          jobId: prev?.jobId ?? null,
          percent: prev?.percent ?? 0,
          message: String(err?.message || err),
          doneSummary: null,
          error: String(err?.message || err),
        }));
      })
      .finally(() => setBusy(false));
  };

  const onFile = (file: File | undefined) => {
    if (!file || disabled || busy) return;
    const hit = existingImageName(file.name, existingNames);
    if (hit) {
      setPendingFile(file);
      setCollisionName(hit);
      return;
    }
    runUpload(file, null);
  };

  const closeCollision = () => {
    setPendingFile(null);
    setCollisionName(null);
  };

  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <div
        className={cn(
          "flex flex-wrap items-center gap-2",
          compact ? "text-xs" : "text-sm"
        )}
      >
        <label
          className={cn(
            "inline-flex cursor-pointer items-center gap-2 text-ink-700",
            (disabled || busy) && "pointer-events-none opacity-60"
          )}
        >
          <span className="rounded-md border border-ink-200 bg-ink-50 px-2 py-1">
            Import
          </span>
          <input
            type="file"
            accept="image/*"
            className="hidden"
            disabled={disabled || busy}
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              onFile(file);
            }}
          />
        </label>
        <label className="inline-flex cursor-pointer items-center gap-1.5 text-ink-700">
          <input
            type="checkbox"
            className="rounded border-ink-300"
            checked={optimize}
            disabled={disabled || busy}
            onChange={(e) => {
              const next = e.target.checked;
              setOptimize(next);
              writeOptimizePref(next);
            }}
          />
          <span>Optimize file size</span>
        </label>
      </div>
      {progress && (busy || progress.error || progress.doneSummary) && (
        <div className={cn("text-ink-600", compact ? "text-[11px]" : "text-xs")}>
          {busy && (
            <>
              <div className="mb-1 h-1.5 w-full overflow-hidden rounded bg-ink-100">
                <div
                  className="h-full bg-ink-700 transition-[width] duration-200"
                  style={{
                    width: `${Math.min(100, Math.max(2, progress.percent))}%`,
                  }}
                />
              </div>
              <p>{progress.message || "Working…"}</p>
            </>
          )}
          {!busy && progress.doneSummary && (
            <p className="text-ink-700">{progress.doneSummary}</p>
          )}
          {progress.error && (
            <p className="text-quill-600">{progress.error}</p>
          )}
        </div>
      )}
      <ImageNameCollisionDialog
        open={Boolean(collisionName && pendingFile)}
        name={collisionName || ""}
        onReplace={() => {
          const file = pendingFile;
          const name = collisionName;
          closeCollision();
          if (file && name) {
            if (!imageSuffixesCompatible(file.name, name)) {
              setProgress({
                jobId: null,
                percent: 0,
                message: `Choose a matching image type to replace ${name}.`,
                doneSummary: null,
                error: `Choose a matching image type to replace ${name}.`,
              });
              return;
            }
            runUpload(file, name);
          }
        }}
        onKeepBoth={() => {
          const file = pendingFile;
          closeCollision();
          if (file) runUpload(file, null);
        }}
        onCancel={closeCollision}
      />
    </div>
  );
}
