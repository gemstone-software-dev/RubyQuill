import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { api } from "@/api/client";
import { openHelp, openLicenses } from "@/lib/help";
import { Button } from "@/components/ui/button";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
};

export function AboutDialog({ open, onOpenChange }: Props) {
  const [version, setVersion] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    void api
      .health()
      .then((r) => setVersion(r.version))
      .catch((e: Error) => {
        setVersion(null);
        setError(e.message);
      });
  }, [open]);

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[min(24rem,92vw)] -translate-x-1/2 -translate-y-1/2 rounded-lg border border-ink-200 bg-paper p-5 shadow-lg">
          <div className="flex items-start gap-4">
            <img
              src="/logo/RubyQuill_logo.svg"
              alt=""
              className="h-14 w-14 shrink-0 object-contain"
            />
            <div className="min-w-0">
              <Dialog.Title className="font-display text-xl font-semibold text-ink-900">
                RubyQuill
              </Dialog.Title>
              <Dialog.Description className="mt-1 text-sm text-ink-500">
                {version ? `Version ${version}` : "Loading version…"}
              </Dialog.Description>
            </div>
          </div>

          <p className="mt-4 text-sm text-ink-700">
            Local filesystem-first story IDE for drafting, worldbuilding, and
            manuscript export.
          </p>

          <ul className="mt-4 space-y-1.5 text-sm text-ink-600">
            <li>
              Publisher:{" "}
              <a
                className="text-quill-600 underline-offset-2 hover:underline"
                href="https://gemstone.software"
                target="_blank"
                rel="noopener noreferrer"
              >
                Gemstone Software
              </a>
            </li>
            <li>
              Site:{" "}
              <a
                className="text-quill-600 underline-offset-2 hover:underline"
                href="https://rubyquill.org"
                target="_blank"
                rel="noopener noreferrer"
              >
                rubyquill.org
              </a>
            </li>
            <li>License: MPL-2.0</li>
          </ul>

          <div className="mt-4 flex flex-wrap gap-2">
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => openHelp("index")}
            >
              User manual
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => openLicenses()}
            >
              Third-party licenses
            </Button>
          </div>

          {error && (
            <p className="mt-3 text-xs text-red-700">
              Could not load version: {error}
            </p>
          )}

          <div className="mt-5 flex justify-end">
            <Button
              type="button"
              size="sm"
              onClick={() => onOpenChange(false)}
            >
              Close
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
