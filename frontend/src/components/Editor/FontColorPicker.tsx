import { useRef, useState } from "react";
import * as Popover from "@radix-ui/react-popover";
import { Icon } from "@/components/ui/Icon";
import {
  NAMED_FONT_COLORS,
  NAMED_FONT_COLOR_LABELS,
  fontColorSwatchStyle,
  isCustomHex,
  isNamedFontColor,
  normalizeFontColor,
  type FontColorValue,
} from "@/lib/fontColors";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";

type Props = {
  value: FontColorValue | null;
  disabled?: boolean;
  /** Compact toolbar trigger (A with underline bar). */
  compact?: boolean;
  className?: string;
  onChange: (value: FontColorValue | null) => void;
};

export function FontColorPicker({
  value,
  disabled,
  compact = true,
  className,
  onChange,
}: Props) {
  const [open, setOpen] = useState(false);
  const colorInputRef = useRef<HTMLInputElement>(null);
  const normalized = normalizeFontColor(value);
  const customHex = isCustomHex(normalized) ? normalized : "#6b7585";

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <Button
          type="button"
          size={compact ? "icon" : "sm"}
          variant="ghost"
          title="Font color"
          disabled={disabled}
          className={cn(
            compact ? "h-7 w-7" : "h-8 gap-1.5 px-2",
            normalized && "bg-ink-100",
            className
          )}
        >
          <span className="relative flex flex-col items-center leading-none">
            <Icon name="format_color_text" className="h-[22px] w-[22px]" />
            <span
              className="mt-0.5 h-0.5 w-4 rounded-sm"
              style={fontColorSwatchStyle(normalized)}
              aria-hidden
            />
          </span>
          {!compact ? (
            <span className="text-xs text-ink-700">Color</span>
          ) : null}
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          sideOffset={6}
          align="start"
          className="z-50 w-52 rounded-md border border-ink-200 bg-paper p-2 shadow-md"
          onOpenAutoFocus={(e) => e.preventDefault()}
        >
          <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-wide text-ink-500">
            Font color
          </p>
          <div className="mb-2 grid grid-cols-4 gap-1.5">
            {NAMED_FONT_COLORS.map((token) => {
              const active = normalized === token;
              return (
                <button
                  key={token}
                  type="button"
                  title={NAMED_FONT_COLOR_LABELS[token]}
                  aria-label={NAMED_FONT_COLOR_LABELS[token]}
                  aria-pressed={active}
                  className={cn(
                    "h-7 w-full rounded border border-ink-200",
                    active && "ring-2 ring-ink-700 ring-offset-1 ring-offset-paper"
                  )}
                  style={{ background: `var(--rq-fg-${token})` }}
                  onClick={() => {
                    onChange(token);
                    setOpen(false);
                  }}
                />
              );
            })}
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              className={cn(
                "flex-1 rounded border border-ink-200 px-2 py-1 text-xs text-ink-700 hover:bg-ink-50",
                !normalized && "bg-ink-100 font-medium"
              )}
              onClick={() => {
                onChange(null);
                setOpen(false);
              }}
            >
              Default
            </button>
            <button
              type="button"
              title="Custom color"
              aria-label="Custom color"
              className={cn(
                "relative h-7 w-7 shrink-0 overflow-hidden rounded border border-ink-200",
                isCustomHex(normalized) &&
                  "ring-2 ring-ink-700 ring-offset-1 ring-offset-paper"
              )}
              style={{ background: customHex }}
              onClick={() => colorInputRef.current?.click()}
            >
              <input
                ref={colorInputRef}
                type="color"
                value={customHex}
                className="absolute inset-0 cursor-pointer opacity-0"
                onChange={(e) => {
                  const hex = normalizeFontColor(e.target.value);
                  if (hex) {
                    onChange(hex);
                    setOpen(false);
                  }
                }}
              />
            </button>
          </div>
          {isNamedFontColor(normalized) ? (
            <p className="mt-1.5 text-[10px] text-ink-500">
              {NAMED_FONT_COLOR_LABELS[normalized]} (theme)
            </p>
          ) : isCustomHex(normalized) ? (
            <p className="mt-1.5 font-mono text-[10px] text-ink-500">
              {normalized}
            </p>
          ) : null}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
