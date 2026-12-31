import { useEffect, useMemo, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import type {
  CustomStyles,
  DropCapScope,
  DropCaps,
  ProjectFont,
} from "@/api/types";
import { CORE_FONTS } from "@/fonts/core";
import { Button } from "@/components/ui/button";
import { DROP_CAP_SCOPES, dropCapStyle } from "@/lib/dropCaps";
import { cn } from "@/lib/utils";

const BODY_FONT = "Source Serif 4";
const SAMPLE_LETTER = "R";

type Props = {
  value: DropCaps;
  styles: CustomStyles | undefined;
  projectFonts: ProjectFont[];
  busy: boolean;
  onChange: (value: DropCaps) => void;
  /** Saves pending changes, then opens the Fonts tab. */
  onAddFonts: () => void;
};

export function DropCapSettings({
  value,
  styles,
  projectFonts,
  busy,
  onChange,
  onAddFonts,
}: Props) {
  const [pickerOpen, setPickerOpen] = useState(false);
  const enabled = value.scope !== "none";

  return (
    <section className="flex flex-col gap-3 border-t border-ink-200 pt-3">
      <label className="flex flex-col gap-1">
        <span className="text-ink-700">Drop caps</span>
        <select
          className="rounded border border-ink-200 bg-paper px-2 py-1.5"
          value={value.scope}
          onChange={(e) =>
            onChange({ ...value, scope: e.target.value as DropCapScope })
          }
        >
          {DROP_CAP_SCOPES.map((scope) => (
            <option key={scope.id} value={scope.id}>
              {scope.label}
            </option>
          ))}
        </select>
        <span className="text-xs text-ink-500">
          Used in HTML, EPUB, and PDF. Word documents, large print, and front
          and back matter never have drop caps.
        </span>
      </label>

      {enabled && (
        <>
          <div className="grid grid-cols-2 gap-2">
            <label className="block">
              <span className="text-xs text-ink-500">Height</span>
              <select
                className="mt-0.5 w-full rounded border border-ink-200 px-2 py-1"
                value={value.lines}
                onChange={(e) =>
                  onChange({
                    ...value,
                    lines: Number(e.target.value) as DropCaps["lines"],
                  })
                }
              >
                <option value={2}>2 lines</option>
                <option value={3}>3 lines</option>
              </select>
            </label>
            <div>
              <span className="text-xs text-ink-500">Font</span>
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="mt-0.5 w-full"
                onClick={() => setPickerOpen(true)}
              >
                {value.font_family || "Same as body"}
              </Button>
            </div>
          </div>
          <DropCapPreview value={value} styles={styles} />
        </>
      )}

      <DropCapFontDialog
        open={pickerOpen}
        onOpenChange={setPickerOpen}
        selected={value.font_family}
        bodyFont={styles?.paragraph.normal?.attrs.font_family || BODY_FONT}
        projectFonts={projectFonts}
        busy={busy}
        onSelect={(font_family) => {
          onChange({ ...value, font_family });
          setPickerOpen(false);
        }}
        onAddFonts={() => {
          setPickerOpen(false);
          onAddFonts();
        }}
      />
    </section>
  );
}

function DropCapPreview({
  value,
  styles,
}: {
  value: DropCaps;
  styles: CustomStyles | undefined;
}) {
  const normal = styles?.paragraph.normal?.attrs;
  const bodyFamily = normal?.font_family || BODY_FONT;
  const capFamily = value.font_family || bodyFamily;
  const lineHeight = normal?.line_height ?? 1.75;
  // Canvas measures a fallback face until the real one has loaded.
  const [loaded, setLoaded] = useState(0);

  useEffect(() => {
    let live = true;
    void Promise.allSettled(
      [bodyFamily, capFamily].map((family) =>
        document.fonts.load(`100px "${family}"`, SAMPLE_LETTER)
      )
    ).then(() => {
      if (live) setLoaded((n) => n + 1);
    });
    return () => {
      live = false;
    };
  }, [bodyFamily, capFamily]);

  const capCss = useMemo(
    () => dropCapStyle(bodyFamily, capFamily, lineHeight, value.lines),
    // `loaded` re-measures once the fonts arrive.
    [bodyFamily, capFamily, lineHeight, value.lines, loaded]
  );

  return (
    <div className="rounded border border-ink-200 bg-paper px-3 py-3">
      <p className="mb-2 text-[11px] uppercase tracking-wide text-ink-500">
        Preview
      </p>
      <div
        className="flow-root"
        style={{
          fontFamily: `"${bodyFamily}", serif`,
          fontSize: normal?.font_size_pt ? `${normal.font_size_pt}pt` : undefined,
          lineHeight,
        }}
      >
        <p className="m-0">
          <span style={capCss}>{SAMPLE_LETTER}</span>
          ain hissed against the shuttered windows, carrying with it the faint
          tang of distant ash. She sat near the hearth and turned a tarnished
          coin between her fingers while the last of the patrons spoke in
          hushed, uneasy murmurs. Nobody had come up the stair since noon, and
          nobody would now.
        </p>
      </div>
    </div>
  );
}

function DropCapFontDialog({
  open,
  onOpenChange,
  selected,
  bodyFont,
  projectFonts,
  busy,
  onSelect,
  onAddFonts,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  selected: string | null;
  bodyFont: string;
  projectFonts: ProjectFont[];
  busy: boolean;
  onSelect: (family: string | null) => void;
  onAddFonts: () => void;
}) {
  const families = useMemo(() => {
    const set = new Set<string>(projectFonts.map((f) => f.family));
    CORE_FONTS.forEach((f) => set.add(f.family));
    if (selected) set.add(selected);
    return [...set];
  }, [projectFonts, selected]);

  const options: { family: string | null; label: string; face: string }[] = [
    { family: null, label: "Same as body", face: bodyFont },
    ...families.map((family) => ({ family, label: family, face: family })),
  ];

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-[60] bg-ink-900/40" />
        <Dialog.Content
          aria-describedby={undefined}
          className="fixed left-1/2 top-1/2 z-[60] flex max-h-[80vh] w-[min(28rem,92vw)] -translate-x-1/2 -translate-y-1/2 flex-col rounded-lg border border-ink-200 bg-paper shadow-lg"
        >
          <div className="border-b border-ink-200 px-4 py-3">
            <Dialog.Title className="font-display text-lg text-ink-900">
              Drop cap font
            </Dialog.Title>
          </div>
          <ul className="grid min-h-0 flex-1 grid-cols-2 gap-1 overflow-y-auto p-3">
            {options.map((option) => (
              <li key={option.family ?? ""}>
                <button
                  type="button"
                  aria-pressed={selected === option.family}
                  className={cn(
                    "flex w-full items-center gap-3 rounded border px-2 py-1.5 text-left text-sm",
                    selected === option.family
                      ? "border-ink-400 bg-ink-100"
                      : "border-transparent hover:bg-ink-50"
                  )}
                  onClick={() => onSelect(option.family)}
                >
                  <span
                    aria-hidden
                    className="w-8 shrink-0 text-center text-3xl leading-none"
                    style={{ fontFamily: `"${option.face}", serif` }}
                  >
                    {SAMPLE_LETTER}
                  </span>
                  <span className="min-w-0 truncate">{option.label}</span>
                </button>
              </li>
            ))}
          </ul>
          <div className="flex items-center justify-between gap-2 border-t border-ink-200 px-4 py-3">
            <Button
              type="button"
              size="sm"
              variant="secondary"
              disabled={busy}
              title="Saves your changes and opens the Fonts tab"
              onClick={onAddFonts}
            >
              Add fonts…
            </Button>
            <Dialog.Close asChild>
              <Button type="button" size="sm" variant="ghost">
                Cancel
              </Button>
            </Dialog.Close>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
