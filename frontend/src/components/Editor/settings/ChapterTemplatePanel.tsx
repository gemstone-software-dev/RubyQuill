import { useEffect, useMemo, useState } from "react";
import { api } from "@/api/client";
import type {
  CustomStyles,
  DropCaps,
  NamedStyle,
  ProjectConfig,
  ProjectFont,
  StyleAttrs,
} from "@/api/types";
import { CORE_FONTS } from "@/fonts/core";
import { Button } from "@/components/ui/button";
import { FontColorPicker } from "../FontColorPicker";
import { normalizeFontColor } from "@/lib/fontColors";
import { DropCapSettings } from "./DropCapSettings";
import { StylePreview } from "./StylePreview";
import {
  CHAPTER_HEADING_OPTIONS,
  chapterHeadingFromConfig,
  type ChapterHeadingFormat,
} from "@/lib/chapterHeading";
import { dropCapsFromConfig } from "@/lib/dropCaps";

const CHROME_STYLE_IDS = [
  { id: "book_title", label: "Book Title" },
  { id: "book_subtitle", label: "Book Subtitle" },
  { id: "book_author", label: "Book Author" },
  { id: "chapter_title", label: "Chapter Title" },
  { id: "chapter_subtitle", label: "Subtitle" },
  { id: "epigraph", label: "Epigraph" },
  { id: "epigraph_author", label: "Epigraph Author" },
] as const;

type ChromeStyleId = (typeof CHROME_STYLE_IDS)[number]["id"];

type Props = {
  active: boolean;
  projectSlug: string;
  config: ProjectConfig;
  styles: CustomStyles | undefined;
  projectFonts: ProjectFont[];
  onSaved: (config: ProjectConfig) => void;
  onStylesSaved: (styles: CustomStyles) => void;
  onOpenFonts: () => void;
};

export function ChapterTemplatePanel({
  active,
  projectSlug,
  config,
  styles,
  projectFonts,
  onSaved,
  onStylesSaved,
  onOpenFonts,
}: Props) {
  const [format, setFormat] = useState<ChapterHeadingFormat>(
    chapterHeadingFromConfig(config.chapter_heading_format)
  );
  const [dropCaps, setDropCaps] = useState<DropCaps>(
    dropCapsFromConfig(config.drop_caps)
  );
  const [draft, setDraft] = useState<CustomStyles | null>(
    styles ? structuredClone(styles) : null
  );
  const [selected, setSelected] = useState<ChromeStyleId>("book_title");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!active) return;
    setFormat(chapterHeadingFromConfig(config.chapter_heading_format));
    setDropCaps(dropCapsFromConfig(config.drop_caps));
    setDraft(styles ? structuredClone(styles) : null);
    setSelected((prev) =>
      CHROME_STYLE_IDS.some((item) => item.id === prev) ? prev : "book_title"
    );
    setError(null);
  }, [active, config.chapter_heading_format, config.drop_caps, styles]);

  const fontFamilies = useMemo(() => {
    const set = new Set<string>(CORE_FONTS.map((f) => f.family));
    projectFonts.forEach((f) => set.add(f.family));
    return [...set];
  }, [projectFonts]);

  const current = draft?.paragraph[selected];
  const preview =
    CHAPTER_HEADING_OPTIONS.find((option) => option.id === format)?.preview ||
    "";

  const updateCurrent = (patch: Partial<NamedStyle>) => {
    if (!draft || !current) return;
    setDraft({
      ...draft,
      paragraph: {
        ...draft.paragraph,
        [selected]: {
          ...current,
          ...patch,
          attrs: { ...current.attrs, ...(patch.attrs || {}) },
        },
      },
    });
  };

  const setAttr = <K extends keyof StyleAttrs>(key: K, value: StyleAttrs[K]) => {
    updateCurrent({ attrs: { [key]: value } as StyleAttrs });
  };

  const clearAttr = (key: keyof StyleAttrs) => {
    if (!draft || !current) return;
    const attrs = { ...current.attrs };
    delete attrs[key];
    setDraft({
      ...draft,
      paragraph: {
        ...draft.paragraph,
        [selected]: { ...current, attrs },
      },
    });
  };

  /** Returns whether everything was saved. */
  const save = async (): Promise<boolean> => {
    setSaving(true);
    setError(null);
    try {
      const body: {
        chapter_heading_format: ChapterHeadingFormat;
        drop_caps: DropCaps;
        custom_styles?: CustomStyles;
      } = { chapter_heading_format: format, drop_caps: dropCaps };
      if (draft) body.custom_styles = draft;
      const res = await api.patchProjectConfig(projectSlug, body);
      onSaved(res.project);
      if (res.project.custom_styles) onStylesSaved(res.project.custom_styles);
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return false;
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="flex h-full flex-col">
      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        <div className="flex flex-col gap-3 text-sm">
          <label className="flex flex-col gap-1">
            <span className="text-ink-700">Chapter heading</span>
            <select
              className="rounded border border-ink-200 bg-paper px-2 py-1.5"
              value={format}
              onChange={(e) =>
                setFormat(e.target.value as ChapterHeadingFormat)
              }
            >
              {CHAPTER_HEADING_OPTIONS.map((option) => (
                <option key={option.id} value={option.id}>
                  {option.label}
                </option>
              ))}
            </select>
            <span className="text-xs text-ink-500">
              Used for every chapter heading and table of contents entry.
              Preview: {preview}
            </span>
          </label>

          <div>
            <p className="mb-2 text-ink-700">Title page and chapter opener styles</p>
            <div className="mb-3 flex flex-wrap gap-1">
              {CHROME_STYLE_IDS.map((item) => (
                <Button
                  key={item.id}
                  type="button"
                  size="sm"
                  variant={selected === item.id ? "default" : "outline"}
                  onClick={() => setSelected(item.id)}
                >
                  {item.label}
                </Button>
              ))}
            </div>
            {!draft && (
              <p className="text-sm text-ink-500">Loading styles…</p>
            )}
            {draft && !current && (
              <p className="text-sm text-ink-500">
                This compile style is missing from the project.
              </p>
            )}
            {current && draft && (
              <div className="space-y-3">
                <StylePreview
                  styles={draft}
                  kind="paragraph"
                  styleId={selected}
                  style={current}
                />
                <label className="block">
                  <span className="text-xs text-ink-500">Font family</span>
                  <select
                    className="mt-0.5 w-full rounded border border-ink-200 px-2 py-1"
                    value={current.attrs.font_family ?? ""}
                    onChange={(e) => {
                      const v = e.target.value;
                      if (!v) clearAttr("font_family");
                      else setAttr("font_family", v);
                    }}
                  >
                    <option value="">Inherit</option>
                    {fontFamilies.map((family) => (
                      <option key={family} value={family}>
                        {family}
                      </option>
                    ))}
                  </select>
                </label>
                <div className="grid grid-cols-2 gap-2">
                  <label className="block">
                    <span className="text-xs text-ink-500">Size (pt)</span>
                    <input
                      type="number"
                      className="mt-0.5 w-full rounded border border-ink-200 px-2 py-1"
                      value={current.attrs.font_size_pt ?? ""}
                      placeholder="inherit"
                      onChange={(e) => {
                        const raw = e.target.value;
                        if (raw === "") clearAttr("font_size_pt");
                        else setAttr("font_size_pt", Number(raw));
                      }}
                    />
                  </label>
                  <label className="block">
                    <span className="text-xs text-ink-500">Weight</span>
                    <input
                      type="number"
                      className="mt-0.5 w-full rounded border border-ink-200 px-2 py-1"
                      value={current.attrs.font_weight ?? ""}
                      placeholder="inherit"
                      onChange={(e) => {
                        const raw = e.target.value;
                        if (raw === "") clearAttr("font_weight");
                        else setAttr("font_weight", Number(raw));
                      }}
                    />
                  </label>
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
                      checked={current.attrs.small_caps === true}
                      onChange={(e) => {
                        if (e.target.checked) setAttr("small_caps", true);
                        else clearAttr("small_caps");
                      }}
                    />
                    Small Caps
                  </label>
                </div>
                <label className="block">
                  <span className="text-xs text-ink-500">Align</span>
                  <select
                    className="mt-0.5 w-full rounded border border-ink-200 px-2 py-1"
                    value={current.attrs.align ?? ""}
                    onChange={(e) => {
                      const v = e.target.value;
                      if (!v) clearAttr("align");
                      else
                        setAttr(
                          "align",
                          v as NonNullable<StyleAttrs["align"]>
                        );
                    }}
                  >
                    <option value="">Inherit</option>
                    <option value="left">Left</option>
                    <option value="center">Center</option>
                    <option value="right">Right</option>
                    <option value="justify">Justify</option>
                  </select>
                </label>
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
              </div>
            )}
          </div>
          <DropCapSettings
            value={dropCaps}
            styles={draft ?? styles}
            projectFonts={projectFonts}
            busy={saving}
            onChange={setDropCaps}
            onAddFonts={() => {
              // Leaving the tab drops the draft, so save it first.
              void save().then((saved) => {
                if (saved) onOpenFonts();
              });
            }}
          />
          {error && <p className="text-sm text-red-700">{error}</p>}
        </div>
      </div>
      <div className="flex justify-end gap-2 border-t border-ink-200 px-4 py-3">
        <Button
          type="button"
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
