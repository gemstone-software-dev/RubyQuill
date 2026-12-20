import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { Button } from "@/components/ui/button";
import { Icon, type IconName } from "@/components/ui/Icon";
import {
  DEFAULT_FIGURE_ALIGN,
  figureWidthPercent,
  normalizeFigureAlign,
  normalizeFigureWidth,
  type FigureAlign,
  type FigureAttrs,
} from "./extensions/figure";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  attrs: FigureAttrs | null;
  previewSrc: string;
  readOnly?: boolean;
  onApply: (attrs: Pick<FigureAttrs, "alt" | "align" | "width">) => void;
};

const ALIGN_OPTIONS: { id: FigureAlign; label: string; icon: IconName }[] = [
  { id: "left", label: "Left", icon: "format_align_left" },
  { id: "center", label: "Center", icon: "format_align_center" },
  { id: "right", label: "Right", icon: "format_align_right" },
];

export function FigurePropertiesDialog({
  open,
  onOpenChange,
  attrs,
  previewSrc,
  readOnly = false,
  onApply,
}: Props) {
  const [alt, setAlt] = useState("");
  const [align, setAlign] = useState<FigureAlign>(DEFAULT_FIGURE_ALIGN);
  const [widthPct, setWidthPct] = useState(90);

  useEffect(() => {
    if (!open || !attrs) return;
    setAlt(attrs.alt || "");
    setAlign(normalizeFigureAlign(attrs.align));
    setWidthPct(figureWidthPercent(attrs.width));
  }, [open, attrs]);

  const apply = () => {
    if (readOnly) {
      onOpenChange(false);
      return;
    }
    onApply({
      alt: alt.trim(),
      align,
      width: normalizeFigureWidth(widthPct),
    });
    onOpenChange(false);
  };

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-ink-900/40" />
        <Dialog.Content className="fixed left-1/2 top-[12vh] z-50 flex w-[min(28rem,92vw)] -translate-x-1/2 flex-col rounded-lg border border-ink-200 bg-paper shadow-xl">
          <div className="border-b border-ink-200 px-4 py-3">
            <Dialog.Title className="text-sm font-semibold text-ink-900">
              Image properties
            </Dialog.Title>
            <Dialog.Description className="mt-1 text-xs text-ink-500">
              Size is a percent of the text width. Alignment and alt text are
              stored with the figure.
            </Dialog.Description>
          </div>
          <div className="flex flex-col gap-3 px-4 py-3">
            {previewSrc ? (
              <div className="flex max-h-40 items-center justify-center overflow-hidden rounded-md border border-ink-200 bg-ink-50 p-2">
                <img
                  src={previewSrc}
                  alt=""
                  className="max-h-36 max-w-full object-contain"
                />
              </div>
            ) : null}
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-ink-700">Alt text</span>
              <input
                className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                value={alt}
                disabled={readOnly}
                onChange={(event) => setAlt(event.target.value)}
              />
            </label>
            <fieldset className="flex flex-col gap-1 text-sm" disabled={readOnly}>
              <legend className="text-ink-700">Alignment</legend>
              <div className="flex gap-1">
                {ALIGN_OPTIONS.map((option) => (
                  <Button
                    key={option.id}
                    type="button"
                    size="sm"
                    variant={align === option.id ? "default" : "outline"}
                    title={option.label}
                    onClick={() => setAlign(option.id)}
                  >
                    <Icon name={option.icon} className="h-4 w-4" />
                    {option.label}
                  </Button>
                ))}
              </div>
            </fieldset>
            <label className="flex flex-col gap-1 text-sm">
              <span className="flex items-center justify-between text-ink-700">
                Size
                <span className="tabular-nums text-ink-500">{widthPct}%</span>
              </span>
              <input
                type="range"
                min={10}
                max={100}
                step={5}
                value={widthPct}
                disabled={readOnly}
                onChange={(event) => setWidthPct(Number(event.target.value))}
              />
              <input
                type="number"
                min={10}
                max={100}
                className="w-24 rounded border border-ink-200 bg-paper px-2 py-1.5"
                value={widthPct}
                disabled={readOnly}
                onChange={(event) =>
                  setWidthPct(figureWidthPercent(event.target.value))
                }
              />
            </label>
          </div>
          <div className="flex justify-end gap-2 border-t border-ink-200 px-4 py-3">
            <Button
              size="sm"
              variant="ghost"
              onClick={() => onOpenChange(false)}
            >
              {readOnly ? "Close" : "Cancel"}
            </Button>
            {!readOnly && (
              <Button size="sm" onClick={apply}>
                Apply
              </Button>
            )}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
