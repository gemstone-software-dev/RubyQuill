import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { api } from "@/api/client";
import type { AssetImage } from "@/api/types";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  projectSlug: string;
  onSelect: (image: AssetImage) => void;
};

export function AssetPicker({
  open,
  onOpenChange,
  projectSlug,
  onSelect,
}: Props) {
  const [images, setImages] = useState<AssetImage[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = () => {
    setLoading(true);
    setError(null);
    api
      .listImages(projectSlug)
      .then((res) => setImages(res.images))
      .catch((e) => setError(String(e.message || e)))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (open) refresh();
  }, [open, projectSlug]);

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-ink-900/40" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex max-h-[80vh] w-[min(36rem,92vw)] -translate-x-1/2 -translate-y-1/2 flex-col rounded-lg border border-ink-200 bg-paper shadow-lg">
          <div className="flex items-center justify-between border-b border-ink-200 px-4 py-3">
            <Dialog.Title className="font-display text-lg text-ink-900">
              Project images
            </Dialog.Title>
            <Dialog.Close asChild>
              <Button size="sm" variant="ghost">
                Close
              </Button>
            </Dialog.Close>
          </div>
          <div className="flex items-center gap-2 border-b border-ink-200 px-4 py-2">
            <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-ink-700">
              <span className="rounded-md border border-ink-200 bg-ink-50 px-2 py-1">
                Upload
              </span>
              <input
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (!file) return;
                  void api
                    .uploadImage(projectSlug, file)
                    .then(() => refresh())
                    .catch((err) => setError(String(err.message || err)));
                  e.target.value = "";
                }}
              />
            </label>
            {loading && <span className="text-xs text-ink-500">Loading…</span>}
            {error && <span className="text-xs text-quill-600">{error}</span>}
          </div>
          <div className="grid flex-1 grid-cols-3 gap-2 overflow-y-auto p-4 sm:grid-cols-4">
            {images.length === 0 && !loading && (
              <p className="col-span-full text-sm text-ink-500">
                No images yet. Upload one to get started.
              </p>
            )}
            {images.map((img) => (
              <button
                key={img.path}
                type="button"
                className={cn(
                  "flex flex-col overflow-hidden rounded-md border border-ink-200 bg-ink-50 text-left hover:border-ink-500"
                )}
                onClick={() => {
                  onSelect(img);
                  onOpenChange(false);
                }}
              >
                <img
                  src={img.url}
                  alt={img.name}
                  className="aspect-square w-full object-cover"
                />
                <span className="truncate px-1.5 py-1 text-[11px] text-ink-700">
                  {img.name}
                </span>
              </button>
            ))}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
