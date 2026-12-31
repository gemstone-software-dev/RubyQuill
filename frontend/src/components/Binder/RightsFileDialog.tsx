import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { api } from "@/api/client";
import type { RightsFile } from "@/api/types";
import { Button } from "@/components/ui/button";
import { downloadRightsFile } from "@/lib/desktopDialogs";

type Props = {
  file: RightsFile | null;
  projectSlug: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  readOnly?: boolean;
  onSaved?: (file: RightsFile) => void;
  onTrash?: () => void;
};

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function RightsFileDialog({
  file,
  projectSlug,
  open,
  onOpenChange,
  readOnly,
  onSaved,
  onTrash,
}: Props) {
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setNote(file?.note ?? "");
    setError(null);
  }, [file?.name, file?.note]);

  const dirty = !!file && note.trim() !== (file.note ?? "");

  const saveNote = async () => {
    if (!file || readOnly) return;
    setSaving(true);
    setError(null);
    try {
      const res = await api.updateRightsNote(projectSlug, file.name, note);
      onSaved?.(res.file);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-ink-900/40" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex max-h-[85vh] w-[min(32rem,92vw)] -translate-x-1/2 -translate-y-1/2 flex-col rounded-lg border border-ink-200 bg-paper shadow-lg">
          <div className="flex items-center justify-between gap-2 border-b border-ink-200 px-3 py-2">
            <Dialog.Title className="truncate font-display text-base text-ink-900">
              {file?.name || "Rights file"}
            </Dialog.Title>
            <Dialog.Close asChild>
              <Button size="sm" variant="ghost">
                Close
              </Button>
            </Dialog.Close>
          </div>
          {file && (
            <div className="flex flex-col gap-3 overflow-auto px-3 py-3 text-sm text-ink-800">
              <p className="text-xs text-ink-500">
                {formatSize(file.size)} · Added{" "}
                {new Date(file.mtime * 1000).toLocaleString()}
              </p>
              <label className="flex flex-col gap-1">
                <span className="text-xs font-medium text-ink-600">Note</span>
                <textarea
                  className="min-h-[6rem] w-full rounded-md border border-ink-200 bg-paper px-2 py-1.5 text-sm text-ink-900 outline-none focus:ring-2 focus:ring-ink-300"
                  value={note}
                  disabled={readOnly}
                  maxLength={4000}
                  placeholder="What this covers, who granted it, and where it applies (print, ebook, audio…)"
                  onChange={(e) => setNote(e.target.value)}
                />
              </label>
              {error && <p className="text-xs text-quill-600">{error}</p>}
              {file.wrapped_from && (
                <p className="text-xs text-ink-600">
                  {file.wrapped_from} was stored as {file.name} so the page is
                  not opened in the browser. Unzip it to read the original file.
                </p>
              )}
              <Dialog.Description className="text-xs text-ink-500">
                Stored with your project for your records. RubyQuill does not
                read or verify these files, and they are never included in
                exports. HTML pages are kept as zip files.
              </Dialog.Description>
            </div>
          )}
          <div className="flex flex-wrap items-center justify-end gap-2 border-t border-ink-200 px-3 py-2">
            {file && (
              <>
                <Button size="sm" variant="ghost" asChild>
                  <a
                    href={api.rightsUrl(projectSlug, file.name)}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    Open
                  </a>
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => {
                    void downloadRightsFile(
                      api.rightsUrl(projectSlug, file.name, true),
                      file.name
                    ).catch((e: Error) => window.alert(e.message));
                  }}
                >
                  Download
                </Button>
              </>
            )}
            {file && !readOnly && (
              <>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => {
                    onTrash?.();
                    onOpenChange(false);
                  }}
                >
                  Move to Trash
                </Button>
                <Button
                  size="sm"
                  disabled={!dirty || saving}
                  onClick={() => void saveNote()}
                >
                  {saving ? "Saving…" : "Save note"}
                </Button>
              </>
            )}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
