import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { Button } from "@/components/ui/button";
import { normalizeManuscriptHref } from "@/lib/manuscriptLinks";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  href: string;
  text: string;
  editing: boolean;
  readOnly?: boolean;
  onApply: (href: string, text: string) => boolean;
  onUnlink?: () => void;
};

export function LinkDialog({
  open,
  onOpenChange,
  href,
  text,
  editing,
  readOnly = false,
  onApply,
  onUnlink,
}: Props) {
  const [url, setUrl] = useState("");
  const [label, setLabel] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setUrl(href);
    setLabel(text);
    setError("");
  }, [open, href, text]);

  const apply = () => {
    if (readOnly) {
      onOpenChange(false);
      return;
    }
    const normalized = normalizeManuscriptHref(url);
    if (!normalized) {
      setError(
        "Enter an http(s), mailto, tel, or sms destination, or a bare host or email."
      );
      return;
    }
    const ok = onApply(normalized, label);
    if (!ok) {
      setError("Could not apply that link at the current selection.");
      return;
    }
    onOpenChange(false);
  };

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-ink-900/40" />
        <Dialog.Content
          className="fixed left-1/2 top-[12vh] z-50 flex w-[min(28rem,92vw)] -translate-x-1/2 flex-col rounded-lg border border-ink-200 bg-paper shadow-xl"
          onOpenAutoFocus={(event) => {
            event.preventDefault();
            const root = event.currentTarget as HTMLElement;
            root.querySelector<HTMLInputElement>("input[name='rq-link-url']")?.focus();
          }}
        >
          <form
            onSubmit={(event) => {
              event.preventDefault();
              apply();
            }}
          >
            <div className="border-b border-ink-200 px-4 py-3">
              <Dialog.Title className="text-sm font-semibold text-ink-900">
                {editing ? "Edit link" : "Insert link"}
              </Dialog.Title>
              <Dialog.Description className="mt-1 text-xs text-ink-500">
                External destinations for HTML, EPUB, and print. Use
                cross-references for chapters, scenes, and anchors.
              </Dialog.Description>
            </div>
            <div className="flex flex-col gap-3 px-4 py-3">
              <label className="flex flex-col gap-1 text-sm">
                <span className="text-ink-700">URL</span>
                <input
                  name="rq-link-url"
                  className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                  value={url}
                  disabled={readOnly}
                  placeholder="https://example.com"
                  autoComplete="off"
                  onChange={(event) => {
                    setUrl(event.target.value);
                    setError("");
                  }}
                />
              </label>
              <label className="flex flex-col gap-1 text-sm">
                <span className="text-ink-700">Display text</span>
                <input
                  name="rq-link-text"
                  className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                  value={label}
                  disabled={readOnly}
                  placeholder="Optional; defaults to the URL or selection"
                  autoComplete="off"
                  onChange={(event) => setLabel(event.target.value)}
                />
              </label>
              {error ? (
                <p className="text-xs text-quill-600" role="alert">
                  {error}
                </p>
              ) : null}
            </div>
            <div className="flex items-center justify-between gap-2 border-t border-ink-200 px-4 py-3">
              <div>
                {editing && !readOnly && onUnlink ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => {
                      onUnlink();
                      onOpenChange(false);
                    }}
                  >
                    Unlink
                  </Button>
                ) : null}
              </div>
              <div className="flex gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => onOpenChange(false)}
                >
                  {readOnly ? "Close" : "Cancel"}
                </Button>
                {!readOnly && (
                  <Button size="sm" type="submit">
                    {editing ? "Apply" : "Insert"}
                  </Button>
                )}
              </div>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
