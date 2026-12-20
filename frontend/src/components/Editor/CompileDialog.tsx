import { useCallback, useEffect, useRef, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { api } from "@/api/client";
import type { CompileJob, ProjectConfig } from "@/api/types";
import { HelpButton } from "@/components/HelpButton";
import { Button } from "@/components/ui/button";
import { saveCompileBlob } from "@/lib/downloadCompile";

type CompileOverrides = {
  book_title: string;
  content_note: string;
  dedication: string;
  copyright: string;
  imprint_name: string;
  imprint_logo: string | null;
  cover_image: string | null;
};

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  projectSlug: string;
  projectConfig?: ProjectConfig | null;
  includeIds: string[] | null;
  exportTemplatesPath?: string;
};

function overridesFromConfig(config: ProjectConfig | null | undefined): CompileOverrides {
  return {
    book_title: String(config?.book_title || ""),
    content_note: String(config?.content_note || ""),
    dedication: String(config?.dedication || ""),
    copyright: String(config?.copyright || ""),
    imprint_name: String(config?.imprint_name || ""),
    imprint_logo: (config?.imprint_logo as string | null | undefined) ?? null,
    cover_image: (config?.cover_image as string | null | undefined) ?? null,
  };
}

export function CompileDialog({
  open,
  onOpenChange,
  projectSlug,
  projectConfig,
  includeIds,
  exportTemplatesPath,
}: Props) {
  const [job, setJob] = useState<CompileJob | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [optionsOpen, setOptionsOpen] = useState(false);
  const [targetHtml, setTargetHtml] = useState(true);
  const [targetEpub, setTargetEpub] = useState(true);
  const [targetPdf, setTargetPdf] = useState(false);
  const [overrides, setOverrides] = useState<CompileOverrides>(() =>
    overridesFromConfig(projectConfig)
  );
  const [resetting, setResetting] = useState(false);
  const pollRef = useRef<number | null>(null);

  const stopPoll = useCallback(() => {
    if (pollRef.current != null) {
      window.clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  useEffect(() => {
    if (!open) {
      stopPoll();
      setJob(null);
      setError(null);
      setBusy(false);
      setOptionsOpen(false);
      return;
    }
    const targets = projectConfig?.compile_targets?.length
      ? projectConfig.compile_targets
      : ["html", "epub"];
    setTargetHtml(targets.includes("html"));
    setTargetEpub(targets.includes("epub"));
    setTargetPdf(targets.includes("pdf"));
    setOverrides(overridesFromConfig(projectConfig));
  }, [open, projectConfig, stopPoll]);

  useEffect(() => () => stopPoll(), [stopPoll]);

  const poll = useCallback(
    (jobId: string) => {
      stopPoll();
      pollRef.current = window.setInterval(() => {
        void api
          .getCompileJob(projectSlug, jobId)
          .then((res) => {
            setJob(res.job);
            if (res.job.status === "done" || res.job.status === "error") {
              stopPoll();
              setBusy(false);
              if (res.job.status === "error") {
                setError(res.job.error || res.job.message || "Compile failed");
              }
            }
          })
          .catch((e) => {
            stopPoll();
            setBusy(false);
            setError(e instanceof Error ? e.message : String(e));
          });
      }, 400);
    },
    [projectSlug, stopPoll]
  );

  const start = async () => {
    const targets: string[] = [];
    if (targetHtml) targets.push("html");
    if (targetEpub) targets.push("epub");
    if (targetPdf) targets.push("pdf");
    if (!targets.length) {
      setError("Select at least one compile target.");
      return;
    }
    setBusy(true);
    setError(null);
    setJob(null);
    try {
      const res = await api.startCompile(projectSlug, {
        targets,
        profile: "book",
        include_ids: includeIds ?? undefined,
        overrides,
      });
      setJob(res.job);
      poll(res.job_id);
    } catch (e) {
      setBusy(false);
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const download = async () => {
    if (!job || job.status !== "done") return;
    try {
      const { blob, filename } = await api.downloadCompile(
        projectSlug,
        job.id
      );
      await saveCompileBlob(filename, blob);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const resetFrontMatter = async () => {
    if (
      !window.confirm(
        "Reset EPUB front matter templates to stock defaults? Binder scenes under Front Matter → EPUB (and the cover template) will be overwritten."
      )
    ) {
      return;
    }
    setResetting(true);
    setError(null);
    try {
      await api.resetEpubFrontMatter(projectSlug);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setResetting(false);
    }
  };

  const downloadLabel = (() => {
    const name = job?.artifact_name || "";
    if (name.endsWith(".epub")) return "Download EPUB";
    if (name.endsWith(".pdf")) return "Download PDF";
    if (name.includes("compile.zip") || (job?.targets?.length ?? 0) > 1) {
      return "Download zip";
    }
    return "Download zip";
  })();

  return (
    <Dialog.Root
      // Non-modal: binder include checkboxes must stay clickable. Modal mode
      // sets disableOutsidePointerEvents and forces overlay pointer-events:auto.
      modal={false}
      open={open}
      onOpenChange={onOpenChange}
    >
      <Dialog.Portal>
        {/* Decorative dim only — not Dialog.Overlay (Radix forces pointer-events:auto). */}
        <div
          aria-hidden
          className="fixed inset-0 z-50 bg-ink-900/40"
          style={{ pointerEvents: "none" }}
        />
        <Dialog.Content
          className="fixed left-1/2 top-1/2 z-50 w-[min(32rem,94vw)] max-h-[90vh] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-lg border border-ink-200 bg-paper p-4 shadow-lg"
          onPointerDownOutside={(e) => {
            // Keep dialog open while using binder / rest of IDE.
            e.preventDefault();
          }}
          onInteractOutside={(e) => {
            e.preventDefault();
          }}
        >
          <div className="flex items-start justify-between gap-2">
            <Dialog.Title className="font-display text-lg text-ink-900">
              Compile
            </Dialog.Title>
            <HelpButton topic="compile" title="Help: Compile" />
          </div>
          <Dialog.Description className="mt-1 text-sm text-ink-600">
            Build HTML site zip, EPUB, and/or print PDF. Use binder checkboxes
            to choose content; Compile options override export fields for this
            run.
          </Dialog.Description>

          <div className="mt-4 space-y-2 text-sm">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={targetHtml}
                onChange={(e) => setTargetHtml(e.target.checked)}
              />
              <span>HTML site zip</span>
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={targetEpub}
                onChange={(e) => setTargetEpub(e.target.checked)}
              />
              <span>EPUB</span>
            </label>
            <label className="flex items-center gap-2 text-ink-400">
              <input type="checkbox" disabled />
              <span>DOCX (soon)</span>
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={targetPdf}
                onChange={(e) => setTargetPdf(e.target.checked)}
              />
              <span>Print PDF</span>
            </label>
          </div>

          <div className="mt-3">
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => setOptionsOpen((v) => !v)}
            >
              {optionsOpen ? "Hide compile options" : "Compile options…"}
            </Button>
          </div>

          {optionsOpen && (
            <div className="mt-3 space-y-2 rounded border border-ink-200 bg-ink-50 p-3 text-sm">
              <p className="text-xs text-ink-500">
                Defaults from project settings. Changes apply to this compile
                only. Content selection uses binder checkboxes (all on by
                default).
              </p>
              {(
                [
                  ["book_title", "Book title"],
                  ["content_note", "Content note"],
                  ["dedication", "Dedication"],
                  ["copyright", "Copyright holder"],
                  ["imprint_name", "Imprint name"],
                ] as const
              ).map(([key, label]) => (
                <label key={key} className="flex flex-col gap-1">
                  <span className="text-ink-700">{label}</span>
                  {key === "content_note" || key === "dedication" ? (
                    <textarea
                      className="min-h-[3rem] rounded border border-ink-200 bg-paper px-2 py-1.5"
                      value={overrides[key]}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          [key]: e.target.value,
                        }))
                      }
                    />
                  ) : (
                    <input
                      className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                      value={overrides[key]}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          [key]: e.target.value,
                        }))
                      }
                    />
                  )}
                </label>
              ))}
              <p className="text-xs text-ink-500">
                Cover / imprint logo paths (optional):
              </p>
              <label className="flex flex-col gap-1">
                <span className="text-ink-700">Cover image path</span>
                <input
                  className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                  value={overrides.cover_image || ""}
                  placeholder="assets/images/…"
                  onChange={(e) =>
                    setOverrides((prev) => ({
                      ...prev,
                      cover_image: e.target.value.trim() || null,
                    }))
                  }
                />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-ink-700">Imprint logo path</span>
                <input
                  className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                  value={overrides.imprint_logo || ""}
                  placeholder="assets/images/…"
                  onChange={(e) =>
                    setOverrides((prev) => ({
                      ...prev,
                      imprint_logo: e.target.value.trim() || null,
                    }))
                  }
                />
              </label>
              <div className="pt-1">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={resetting}
                  onClick={() => void resetFrontMatter()}
                >
                  {resetting
                    ? "Resetting…"
                    : "Reset EPUB front matter templates"}
                </Button>
              </div>
            </div>
          )}

          {exportTemplatesPath && (
            <p className="mt-3 text-xs text-ink-500">
              Editable templates:{" "}
              <code className="text-[11px]">{exportTemplatesPath}</code>
            </p>
          )}

          {job && (
            <div className="mt-4 rounded border border-ink-200 bg-ink-50 px-3 py-2 text-sm">
              <div className="flex justify-between gap-2">
                <span className="capitalize text-ink-800">{job.status}</span>
                <span className="text-ink-600">{job.percent ?? 0}%</span>
              </div>
              <p className="mt-1 text-xs text-ink-600">{job.message}</p>
              <div className="mt-2 h-1.5 overflow-hidden rounded bg-ink-200">
                <div
                  className="h-full bg-ink-700 transition-[width]"
                  style={{ width: `${Math.min(100, job.percent ?? 0)}%` }}
                />
              </div>
            </div>
          )}

          {error && <p className="mt-3 text-sm text-red-700">{error}</p>}

          <div className="mt-4 flex flex-wrap justify-end gap-2">
            <Dialog.Close asChild>
              <Button type="button" variant="ghost" size="sm">
                Close
              </Button>
            </Dialog.Close>
            {job?.status === "done" && (
              <Button type="button" size="sm" onClick={() => void download()}>
                {downloadLabel}
              </Button>
            )}
            <Button
              type="button"
              size="sm"
              disabled={busy}
              onClick={() => void start()}
            >
              {busy ? "Compiling…" : "Compile"}
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
