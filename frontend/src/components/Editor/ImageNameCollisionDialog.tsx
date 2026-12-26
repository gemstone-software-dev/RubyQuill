import * as Dialog from "@radix-ui/react-dialog";
import { Button } from "@/components/ui/button";
import { REPLACE_CONFIRM } from "@/lib/imageUpload";

type Props = {
  open: boolean;
  name: string;
  onReplace: () => void;
  onKeepBoth: () => void;
  onCancel: () => void;
};

export function ImageNameCollisionDialog({
  open,
  name,
  onReplace,
  onKeepBoth,
  onCancel,
}: Props) {
  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        if (!next) onCancel();
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-ink-900/40" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex w-[min(26rem,92vw)] -translate-x-1/2 -translate-y-1/2 flex-col rounded-lg border border-ink-200 bg-paper shadow-lg">
          <div className="border-b border-ink-200 px-4 py-3">
            <Dialog.Title className="font-display text-base text-ink-900">
              Image already exists
            </Dialog.Title>
            <Dialog.Description className="mt-1 text-sm text-ink-600">
              An image named <span className="font-medium text-ink-800">{name}</span>{" "}
              is already in the library. Replace it, or keep both as a new file.
            </Dialog.Description>
            <p className="mt-2 text-xs text-ink-500">{REPLACE_CONFIRM}</p>
          </div>
          <div className="flex flex-wrap items-center justify-end gap-2 px-4 py-3">
            <Button type="button" size="sm" variant="ghost" onClick={onCancel}>
              Cancel
            </Button>
            <Button type="button" size="sm" variant="outline" onClick={onKeepBoth}>
              Keep both
            </Button>
            <Button type="button" size="sm" onClick={onReplace}>
              Replace
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
