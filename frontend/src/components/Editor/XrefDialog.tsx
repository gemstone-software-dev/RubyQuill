import { useMemo, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { Button } from "@/components/ui/button";
import {
  getXrefIndex,
  type XrefFormat,
  type XrefKind,
} from "@/lib/xrefs";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onInsert: (attrs: {
    kind: XrefKind;
    target: string;
    format: XrefFormat;
    label: string;
  }) => void;
};

type Row = {
  key: string;
  kind: XrefKind;
  target: string;
  label: string;
  format: XrefFormat;
};

export function XrefDialog({ open, onOpenChange, onInsert }: Props) {
  const [query, setQuery] = useState("");
  const [picked, setPicked] = useState<Row | null>(null);
  const [format, setFormat] = useState<XrefFormat>("both");
  const index = open ? getXrefIndex() : null;

  const rows = useMemo(() => {
    if (!index) return [];
    const chapters: Row[] = index.chapters.map((chapter) => ({
      key: `chapter:${chapter.id}`,
      kind: "chapter",
      target: chapter.id,
      label: chapter.labelBoth,
      format: "both",
    }));
    const scenes: Row[] = index.scenes.map((scene) => ({
      key: `scene:${scene.id}`,
      kind: "scene",
      target: scene.id,
      label: scene.title,
      format: "title",
    }));
    const anchors: Row[] = index.anchors.map((anchor) => ({
      key: `anchor:${anchor.slug}`,
      kind: "anchor",
      target: anchor.slug,
      label: anchor.slug,
      format: "label",
    }));
    const needle = query.trim().toLowerCase();
    return [...chapters, ...scenes, ...anchors].filter((row) =>
      needle ? row.label.toLowerCase().includes(needle) : true
    );
  }, [index, query]);

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        if (!next) {
          setQuery("");
          setPicked(null);
        }
        onOpenChange(next);
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-ink-900/40" />
        <Dialog.Content className="fixed left-1/2 top-[12vh] z-50 flex max-h-[70vh] w-[min(32rem,92vw)] -translate-x-1/2 flex-col rounded-lg border border-ink-200 bg-paper shadow-xl">
          <div className="border-b border-ink-200 px-4 py-3">
            <Dialog.Title className="text-sm font-semibold text-ink-900">
              Insert cross-reference
            </Dialog.Title>
            <Dialog.Description className="mt-1 text-xs text-ink-500">
              Chapters, scenes, and named anchors. A split scene points at the
              first half.
            </Dialog.Description>
            <input
              className="mt-3 w-full rounded-md border border-ink-200 bg-paper px-2 py-1.5 text-sm"
              placeholder="Search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto px-2 py-2">
            {rows.length === 0 ? (
              <p className="px-2 py-3 text-sm text-ink-500">Nothing matches.</p>
            ) : (
              rows.map((row) => (
                <button
                  key={row.key}
                  type="button"
                  className={
                    picked?.key === row.key
                      ? "block w-full rounded-md bg-ink-800 px-2 py-1.5 text-left text-sm text-paper"
                      : "block w-full rounded-md px-2 py-1.5 text-left text-sm text-ink-800 hover:bg-ink-100"
                  }
                  onClick={() => {
                    setPicked(row);
                    setFormat(row.format);
                  }}
                >
                  <span className="mr-2 text-[10px] uppercase tracking-wide text-ink-400">
                    {row.kind}
                  </span>
                  {row.label}
                </button>
              ))
            )}
          </div>
          <div className="flex items-center justify-between gap-2 border-t border-ink-200 px-4 py-3">
            <label className="flex items-center gap-2 text-xs text-ink-600">
              Format
              <select
                className="h-7 rounded border border-ink-200 bg-paper px-1 text-xs"
                value={format}
                disabled={!picked || picked.kind !== "chapter"}
                onChange={(event) => setFormat(event.target.value as XrefFormat)}
              >
                <option value="number">Number</option>
                <option value="title">Title</option>
                <option value="both">Number and title</option>
                <option value="label">Label</option>
              </select>
            </label>
            <div className="flex gap-2">
              <Button
                size="sm"
                variant="ghost"
                onClick={() => onOpenChange(false)}
              >
                Cancel
              </Button>
              <Button
                size="sm"
                disabled={!picked}
                onClick={() => {
                  if (!picked) return;
                  onInsert({
                    kind: picked.kind,
                    target: picked.target,
                    format: picked.kind === "chapter" ? format : picked.format,
                    label: picked.label,
                  });
                  onOpenChange(false);
                }}
              >
                Insert
              </Button>
            </div>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
