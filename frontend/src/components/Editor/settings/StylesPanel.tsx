import { useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "@/api/client";
import type {
  CustomStyles,
  NamedStyle,
  ProjectFont,
  StyleAttrs,
} from "@/api/types";
import { CORE_FONTS } from "@/fonts/core";
import { Button } from "@/components/ui/button";
import { FontColorPicker } from "../FontColorPicker";
import { normalizeFontColor } from "@/lib/fontColors";
import {
  PARAGRAPH_SEPARATIONS,
  paragraphSeparation,
  type ParagraphSeparation,
} from "@/lib/paragraphSeparation";
import { StylePreview } from "./StylePreview";

type StyleKind = "paragraph" | "character";

type Props = {
  active: boolean;
  projectSlug: string;
  styles: CustomStyles;
  projectFonts: ProjectFont[];
  onSaved: (styles: CustomStyles) => void;
};

/** Core faces known to ship OpenType smcp; others show Small Caps (simulated). */
const NATIVE_SMALL_CAPS_FONTS = new Set([
  "Source Serif 4",
  "EB Garamond",
  "Libre Baskerville",
  "Crimson Pro",
  "Literata",
]);

function blankStyle(name: string, kind: StyleKind): NamedStyle {
  const idSlug = name.toLowerCase().replace(/\s+/g, "_");
  return {
    name,
    builtin: false,
    based_on: kind === "paragraph" ? "normal" : null,
    next_style: kind === "paragraph" ? "normal" : null,
    attrs: {},
    export: {
      docx_style: name,
      css_class:
        kind === "character" ? `rq-char-${idSlug}` : `rq-${idSlug}`,
      html_tag: kind === "character" ? "span" : "p",
    },
  };
}

function smallCapsLabel(fontFamily: string | undefined): string {
  if (fontFamily && NATIVE_SMALL_CAPS_FONTS.has(fontFamily)) {
    return "Small Caps";
  }
  return "Small Caps (simulated)";
}

function InheritNumber({
  label,
  value,
  step,
  onSet,
  onClear,
}: {
  label: string;
  value: number | undefined;
  step?: string;
  onSet: (n: number) => void;
  onClear: () => void;
}) {
  const set = value != null;
  return (
    <label className="block">
      <span className="flex items-center justify-between text-xs text-ink-500">
        {label}
        {set && (
          <button
            type="button"
            className="text-[10px] text-ink-500 underline"
            onClick={onClear}
          >
            Inherit
          </button>
        )}
      </span>
      <input
        type="number"
        step={step}
        className="mt-0.5 w-full rounded border border-ink-200 px-2 py-1"
        placeholder="inherit"
        value={set ? value : ""}
        onChange={(e) => {
          const raw = e.target.value;
          if (raw === "") {
            onClear();
            return;
          }
          onSet(Number(raw));
        }}
      />
    </label>
  );
}

function InheritSelect({
  label,
  value,
  options,
  onSet,
  onClear,
  emptyLabel = "Inherit",
}: {
  label: string;
  value: string | undefined;
  options: { value: string; label: string }[];
  onSet: (v: string) => void;
  onClear: () => void;
  emptyLabel?: string;
}) {
  return (
    <label className="block">
      <span className="text-xs text-ink-500">{label}</span>
      <select
        className="mt-0.5 w-full rounded border border-ink-200 px-2 py-1"
        value={value ?? ""}
        onChange={(e) => {
          const v = e.target.value;
          if (!v) onClear();
          else onSet(v);
        }}
      >
        <option value="">{emptyLabel}</option>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

export function StylesPanel({
  active,
  projectSlug,
  styles,
  projectFonts,
  onSaved,
}: Props) {
  const [draft, setDraft] = useState<CustomStyles>(styles);
  const [kind, setKind] = useState<StyleKind>("paragraph");
  const [selected, setSelected] = useState<string>("normal");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!active) return;
    setDraft(structuredClone(styles));
    setError(null);
    setKind((prevKind) => {
      const bucket =
        prevKind === "character" ? styles.character : styles.paragraph;
      setSelected((prevSelected) =>
        prevSelected && bucket?.[prevSelected]
          ? prevSelected
          : Object.keys(bucket || {})[0] ||
            (prevKind === "character" ? "emphasis" : "normal")
      );
      return prevKind;
    });
  }, [active, styles]);

  const ids = useMemo(() => Object.keys(draft[kind] || {}), [draft, kind]);
  const current = draft[kind]?.[selected];

  const fontFamilies = useMemo(() => {
    const set = new Set<string>(CORE_FONTS.map((f) => f.family));
    projectFonts.forEach((f) => set.add(f.family));
    return [...set];
  }, [projectFonts]);

  const updateCurrent = (patch: Partial<NamedStyle>) => {
    if (!current) return;
    setDraft((d) => ({
      ...d,
      [kind]: {
        ...d[kind],
        [selected]: {
          ...current,
          ...patch,
          attrs: { ...current.attrs, ...(patch.attrs || {}) },
          export: { ...current.export, ...(patch.export || {}) },
        },
      },
    }));
  };

  const setAttr = <K extends keyof StyleAttrs>(key: K, value: StyleAttrs[K]) => {
    updateCurrent({ attrs: { [key]: value } as StyleAttrs });
  };

  const clearAttr = (key: keyof StyleAttrs) => {
    if (!current) return;
    setDraft((d) => {
      const style = d[kind][selected];
      if (!style) return d;
      const attrs = { ...style.attrs };
      delete attrs[key];
      return {
        ...d,
        [kind]: {
          ...d[kind],
          [selected]: { ...style, attrs },
        },
      };
    });
  };

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      const res = await api.patchProjectConfig(projectSlug, {
        custom_styles: draft,
      });
      onSaved(res.project.custom_styles || draft);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  let editorBody: ReactNode = <p className="text-ink-500">Select a style</p>;
  if (current) {
    editorBody = (
      <div className="space-y-3">
        <StylePreview
          styles={draft}
          kind={kind}
          styleId={selected}
          style={current}
        />
        {kind === "paragraph" && selected === "normal" && (
          <label className="block">
            <span className="text-xs text-ink-500">Paragraph separation</span>
            <select
              className="mt-0.5 w-full rounded border border-ink-200 px-2 py-1"
              value={paragraphSeparation(current.attrs)}
              onChange={(e) => {
                const preset = PARAGRAPH_SEPARATIONS.find(
                  (p) => p.id === (e.target.value as ParagraphSeparation)
                );
                if (preset) updateCurrent({ attrs: { ...preset.attrs } });
              }}
            >
              {PARAGRAPH_SEPARATIONS.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
              <option value="custom" disabled>
                Custom
              </option>
            </select>
            <span className="mt-0.5 block text-[11px] text-ink-500">
              Sets the first-line indent and spacing below. The first paragraph
              of a chapter or scene is never indented.
            </span>
          </label>
        )}
        <label className="block">
          <span className="text-xs text-ink-500">Name</span>
          <input
            className="mt-0.5 w-full rounded border border-ink-200 px-2 py-1"
            value={current.name}
            onChange={(e) => updateCurrent({ name: e.target.value })}
          />
        </label>
        <InheritSelect
          label="Font family"
          value={current.attrs.font_family}
          options={fontFamilies.map((f) => ({ value: f, label: f }))}
          onSet={(v) => setAttr("font_family", v)}
          onClear={() => clearAttr("font_family")}
        />
        <div className="grid grid-cols-2 gap-2">
          <InheritNumber
            label="Size (pt)"
            value={current.attrs.font_size_pt}
            onSet={(n) => setAttr("font_size_pt", n)}
            onClear={() => clearAttr("font_size_pt")}
          />
          <InheritNumber
            label="Weight"
            value={current.attrs.font_weight}
            onSet={(n) => setAttr("font_weight", n)}
            onClear={() => clearAttr("font_weight")}
          />
        </div>
        <div className="flex flex-wrap gap-4">
          <label className="flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={current.attrs.italic === true}
              onChange={(e) => {
                if (e.target.checked) setAttr("italic", true);
                else clearAttr("italic");
              }}
            />
            Italic
          </label>
          <label className="flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={current.attrs.underline === true}
              onChange={(e) => {
                if (e.target.checked) setAttr("underline", true);
                else clearAttr("underline");
              }}
            />
            Underline
          </label>
          <label className="flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={current.attrs.small_caps === true}
              onChange={(e) => {
                if (e.target.checked) setAttr("small_caps", true);
                else clearAttr("small_caps");
              }}
            />
            {smallCapsLabel(current.attrs.font_family)}
          </label>
        </div>
        <div>
          <div className="mb-1 flex items-center justify-between">
            <span className="text-xs text-ink-500">Font color</span>
            {current.attrs.color != null && (
              <button
                type="button"
                className="text-[10px] text-ink-500 underline"
                onClick={() => clearAttr("color")}
              >
                Clear
              </button>
            )}
          </div>
          <FontColorPicker
            compact={false}
            value={normalizeFontColor(current.attrs.color)}
            onChange={(v) => {
              if (v) setAttr("color", v);
              else clearAttr("color");
            }}
          />
        </div>
        {kind === "paragraph" && (
          <>
            <InheritSelect
              label="Align"
              value={current.attrs.align}
              options={[
                { value: "left", label: "Left" },
                { value: "center", label: "Center" },
                { value: "right", label: "Right" },
                { value: "justify", label: "Justify" },
              ]}
              onSet={(v) =>
                setAttr("align", v as NonNullable<StyleAttrs["align"]>)
              }
              onClear={() => clearAttr("align")}
            />
            <div className="grid grid-cols-2 gap-2">
              <InheritNumber
                label="Space before (em)"
                step="0.05"
                value={current.attrs.space_before_em}
                onSet={(n) => setAttr("space_before_em", n)}
                onClear={() => clearAttr("space_before_em")}
              />
              <InheritNumber
                label="Space after (em)"
                step="0.05"
                value={current.attrs.space_after_em}
                onSet={(n) => setAttr("space_after_em", n)}
                onClear={() => clearAttr("space_after_em")}
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <InheritNumber
                label="Line height"
                step="0.05"
                value={current.attrs.line_height}
                onSet={(n) => setAttr("line_height", n)}
                onClear={() => clearAttr("line_height")}
              />
              <InheritNumber
                label="Indent (em)"
                step="0.05"
                value={current.attrs.indent_em}
                onSet={(n) => setAttr("indent_em", n)}
                onClear={() => clearAttr("indent_em")}
              />
            </div>
            <InheritNumber
              label="First-line indent (em)"
              step="0.05"
              value={current.attrs.first_line_indent_em}
              onSet={(n) => setAttr("first_line_indent_em", n)}
              onClear={() => clearAttr("first_line_indent_em")}
            />
          </>
        )}
        <details className="rounded border border-ink-200 p-2">
          <summary className="cursor-pointer text-xs font-medium text-ink-600">
            Export map
          </summary>
          <div className="mt-2 grid grid-cols-2 gap-2">
            {(
              ["docx_style", "css_class", "html_tag"] as const
            ).map((key) => (
              <label key={key} className="block">
                <span className="text-[11px] text-ink-500">{key}</span>
                <input
                  className="mt-0.5 w-full rounded border border-ink-200 px-2 py-1"
                  value={current.export[key]}
                  onChange={(e) =>
                    updateCurrent({
                      export: {
                        [key]: e.target.value,
                      } as NamedStyle["export"],
                    })
                  }
                />
              </label>
            ))}
          </div>
        </details>
      </div>
    );
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="grid min-h-0 flex-1 grid-cols-[12rem_1fr] overflow-hidden">
        <aside className="overflow-y-auto border-r border-ink-200 p-2">
          <div className="mb-2 flex gap-1">
            <Button
              size="sm"
              variant={kind === "paragraph" ? "default" : "ghost"}
              onClick={() => {
                setKind("paragraph");
                setSelected(Object.keys(draft.paragraph)[0] || "normal");
              }}
            >
              Para
            </Button>
            <Button
              size="sm"
              variant={kind === "character" ? "default" : "ghost"}
              onClick={() => {
                setKind("character");
                setSelected(Object.keys(draft.character)[0] || "emphasis");
              }}
            >
              Char
            </Button>
          </div>
          <ul className="space-y-0.5">
            {ids.map((id) => (
              <li key={id}>
                <button
                  type="button"
                  className={`w-full rounded px-2 py-1 text-left text-sm ${
                    selected === id
                      ? "bg-ink-100 font-medium"
                      : "hover:bg-ink-50"
                  }`}
                  onClick={() => setSelected(id)}
                >
                  {draft[kind][id]?.name || id}
                  {draft[kind][id]?.builtin ? " *" : ""}
                  {draft[kind][id]?.hidden ? (
                    <span className="ml-1 text-[10px] font-normal text-ink-400">
                      compile
                    </span>
                  ) : null}
                </button>
              </li>
            ))}
          </ul>
          <Button
            size="sm"
            variant="secondary"
            className="mt-2 w-full"
            onClick={() => {
              const name = window.prompt("New style name", "Custom")?.trim();
              if (!name) return;
              const id = name.toLowerCase().replace(/\s+/g, "_");
              setDraft((d) => ({
                ...d,
                [kind]: { ...d[kind], [id]: blankStyle(name, kind) },
              }));
              setSelected(id);
            }}
          >
            New style
          </Button>
          {current && !current.builtin && (
            <Button
              size="sm"
              variant="ghost"
              className="mt-1 w-full text-quill-600"
              onClick={() => {
                setDraft((d) => {
                  const next = { ...d[kind] };
                  delete next[selected];
                  return { ...d, [kind]: next };
                });
                setSelected(
                  Object.keys(draft[kind]).find((k) => k !== selected) ||
                    "normal"
                );
              }}
            >
              Delete
            </Button>
          )}
        </aside>
        <div className="overflow-y-auto p-4 text-sm">{editorBody}</div>
      </div>
      <div className="flex items-center justify-end gap-2 border-t border-ink-200 px-4 py-3">
        {error && <p className="mr-auto text-sm text-red-700">{error}</p>}
        <Button
          size="sm"
          disabled={saving}
          onClick={() => void save()}
        >
          {saving ? "Saving…" : "Save"}
        </Button>
      </div>
    </div>
  );
}
