import * as Dialog from "@radix-ui/react-dialog";
import type { AssetImage } from "@/api/types";
import { Button } from "@/components/ui/button";
import { imageDisplayUrl } from "@/lib/imageDisplay";

type Props = {
  image: AssetImage | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  readOnly?: boolean;
  canInsert?: boolean;
  onInsert?: () => void;
  onReplace?: () => void;
  onTrash?: () => void;
};

export function ImagePreviewDialog({
  image,
  open,
  onOpenChange,
  readOnly,
  canInsert,
  onInsert,
  onReplace,
  onTrash,
}: Props) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-ink-900/40" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex max-h-[85vh] w-[min(25vw,92vw)] min-w-[16rem] -translate-x-1/2 -translate-y-1/2 flex-col rounded-lg border border-ink-200 bg-paper shadow-lg">
          <div className="flex items-center justify-between gap-2 border-b border-ink-200 px-3 py-2">
            <Dialog.Title className="truncate font-display text-base text-ink-900">
              {image?.name || "Image"}
            </Dialog.Title>
            <Dialog.Close asChild>
              <Button size="sm" variant="ghost">
                Close
              </Button>
            </Dialog.Close>
          </div>
          <div className="flex flex-1 items-center justify-center overflow-auto bg-ink-50 p-3">
            {image && (
              <img
                src={imageDisplayUrl(image.url, image.mtime, image.name)}
                alt={image.name}
                className="max-h-[70vh] max-w-full object-contain"
              />
            )}
          </div>
          <div className="flex flex-wrap items-center justify-end gap-2 border-t border-ink-200 px-3 py-2">
            {!readOnly && (
              <>
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={!canInsert}
                  onClick={() => {
                    onInsert?.();
                    onOpenChange(false);
                  }}
                >
                  Insert into scene
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => {
                    onReplace?.();
                    onOpenChange(false);
                  }}
                >
                  Replace…
                </Button>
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
              </>
            )}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
