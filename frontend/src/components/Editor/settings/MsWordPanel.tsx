import { useEffect, useState } from "react";
import { api } from "@/api/client";
import type { ProjectConfig } from "@/api/types";
import { Button } from "@/components/ui/button";

export type DocxMode = "manuscript" | "book_import";
export type DocxManuscriptFont = "times" | "courier";
export type DocxSceneBreak = "vellum" | "atticus";

export function docxModeFromConfig(
  config: ProjectConfig | null | undefined
): DocxMode {
  return config?.docx_mode === "book_import" ? "book_import" : "manuscript";
}

export function docxFontFromConfig(
  config: ProjectConfig | null | undefined
): DocxManuscriptFont {
  return config?.docx_manuscript_font === "courier" ? "courier" : "times";
}

export function docxSceneBreakFromConfig(
  config: ProjectConfig | null | undefined
): DocxSceneBreak {
  return config?.docx_scene_break === "atticus" ? "atticus" : "vellum";
}

type FieldsProps = {
  mode: DocxMode;
  manuscriptFont: DocxManuscriptFont;
  sceneBreak: DocxSceneBreak;
  exportFontColors: boolean;
  disabled?: boolean;
  fieldClass?: string;
  onMode: (mode: DocxMode) => void;
  onManuscriptFont: (font: DocxManuscriptFont) => void;
  onSceneBreak: (style: DocxSceneBreak) => void;
  onExportFontColors: (value: boolean) => void;
};

export function MsWordFields({
  mode,
  manuscriptFont,
  sceneBreak,
  exportFontColors,
  disabled = false,
  fieldClass = "rounded border border-ink-200 bg-paper px-2 py-1.5",
  onMode,
  onManuscriptFont,
  onSceneBreak,
  onExportFontColors,
}: FieldsProps) {
  const manuscriptOff = disabled || mode !== "manuscript";
  const importOff = disabled || mode !== "book_import";
  return (
    <fieldset disabled={disabled} className="space-y-3 disabled:opacity-60">
      <label className="flex flex-col gap-1">
        <span className="text-ink-700">Mode</span>
        <select
          className={fieldClass}
          value={mode}
          onChange={(e) =>
            onMode(
              e.target.value === "book_import" ? "book_import" : "manuscript"
            )
          }
        >
          <option value="manuscript">Manuscript</option>
          <option value="book_import">Book import</option>
        </select>
        <span className="text-xs text-ink-500">
          Manuscript is for agents, editors, and commenting betas. Book import
          is for Vellum, Atticus, and IngramSpark Book Builder.
        </span>
      </label>
      <label
        className={`flex flex-col gap-1 ${manuscriptOff ? "text-ink-400" : ""}`}
      >
        <span className={manuscriptOff ? "text-ink-400" : "text-ink-700"}>
          Manuscript font
        </span>
        <select
          className={fieldClass}
          value={manuscriptFont}
          disabled={manuscriptOff}
          onChange={(e) =>
            onManuscriptFont(e.target.value === "courier" ? "courier" : "times")
          }
        >
          <option value="times">Times New Roman</option>
          <option value="courier">Courier New</option>
        </select>
      </label>
      <label className={`flex flex-col gap-1 ${importOff ? "text-ink-400" : ""}`}>
        <span className={importOff ? "text-ink-400" : "text-ink-700"}>
          Scene-break import style
        </span>
        <select
          className={fieldClass}
          value={sceneBreak}
          disabled={importOff}
          onChange={(e) =>
            onSceneBreak(e.target.value === "atticus" ? "atticus" : "vellum")
          }
        >
          <option value="vellum">Vellum (centered)</option>
          <option value="atticus">Atticus (left-aligned)</option>
        </select>
      </label>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={exportFontColors}
          onChange={(e) => onExportFontColors(e.target.checked)}
        />
        <span className="text-ink-700">Include font colors in DOCX</span>
      </label>
      <label className="flex items-center gap-2 text-ink-400">
        <input type="checkbox" checked={false} disabled readOnly />
        <span>Embed fonts in DOCX</span>
      </label>
      <span className="text-xs text-ink-500">
        This compile names fonts only. Subset-and-embed is a later option for
        meaning fonts such as constructed scripts.
      </span>
    </fieldset>
  );
}

type Props = {
  active: boolean;
  projectSlug: string;
  config: ProjectConfig;
  onSaved: (config: ProjectConfig) => void;
};

export function MsWordPanel({
  active,
  projectSlug,
  config,
  onSaved,
}: Props) {
  const [mode, setMode] = useState<DocxMode>(() => docxModeFromConfig(config));
  const [manuscriptFont, setManuscriptFont] = useState<DocxManuscriptFont>(() =>
    docxFontFromConfig(config)
  );
  const [sceneBreak, setSceneBreak] = useState<DocxSceneBreak>(() =>
    docxSceneBreakFromConfig(config)
  );
  const [exportFontColors, setExportFontColors] = useState(
    Boolean(config.export_font_colors)
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!active) return;
    setMode(docxModeFromConfig(config));
    setManuscriptFont(docxFontFromConfig(config));
    setSceneBreak(docxSceneBreakFromConfig(config));
    setExportFontColors(Boolean(config.export_font_colors));
    setError(null);
  }, [active, config]);

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      const res = await api.patchProjectConfig(projectSlug, {
        docx_mode: mode,
        docx_manuscript_font: manuscriptFont,
        docx_scene_break: sceneBreak,
        export_font_colors: exportFontColors,
      });
      onSaved(res.project);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="flex h-full flex-col">
      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        <div className="flex flex-col gap-3 text-sm">
          <MsWordFields
            mode={mode}
            manuscriptFont={manuscriptFont}
            sceneBreak={sceneBreak}
            exportFontColors={exportFontColors}
            onMode={setMode}
            onManuscriptFont={setManuscriptFont}
            onSceneBreak={setSceneBreak}
            onExportFontColors={setExportFontColors}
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
