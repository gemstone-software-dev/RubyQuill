import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { api } from "@/api/client";
import type { ProjectConfig } from "@/api/types";
import { Button } from "@/components/ui/button";

export type DocxMode = "manuscript" | "book_import";
export type DocxManuscriptFont = "times" | "courier";
export type DocxSceneBreak = "vellum" | "atticus";

export type ManuscriptContact = {
  manuscript_legal_name: string;
  manuscript_address: string;
  manuscript_phone: string;
  manuscript_email: string;
  manuscript_pronouns: string;
  manuscript_affiliations: string;
};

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

export function docxEmbedFontsFromConfig(
  config: ProjectConfig | null | undefined
): boolean {
  return Boolean(config?.docx_embed_fonts);
}

export function manuscriptContactFromConfig(
  config: ProjectConfig | null | undefined
): ManuscriptContact {
  return {
    manuscript_legal_name: String(config?.manuscript_legal_name || ""),
    manuscript_address: String(config?.manuscript_address || ""),
    manuscript_phone: String(config?.manuscript_phone || ""),
    manuscript_email: String(config?.manuscript_email || ""),
    manuscript_pronouns: String(config?.manuscript_pronouns || ""),
    manuscript_affiliations: String(config?.manuscript_affiliations || ""),
  };
}

type FieldsProps = {
  mode: DocxMode;
  manuscriptFont: DocxManuscriptFont;
  sceneBreak: DocxSceneBreak;
  exportFontColors: boolean;
  embedFonts: boolean;
  contact: ManuscriptContact;
  disabled?: boolean;
  fieldClass?: string;
  onMode: (mode: DocxMode) => void;
  onManuscriptFont: (font: DocxManuscriptFont) => void;
  onSceneBreak: (style: DocxSceneBreak) => void;
  onExportFontColors: (value: boolean) => void;
  onEmbedFonts: (value: boolean) => void;
  onContact: (contact: ManuscriptContact) => void;
};

function ManuscriptDetailsDialog({
  open,
  contact,
  fieldClass,
  onOpenChange,
  onSave,
}: {
  open: boolean;
  contact: ManuscriptContact;
  fieldClass: string;
  onOpenChange: (open: boolean) => void;
  onSave: (contact: ManuscriptContact) => void;
}) {
  const [draft, setDraft] = useState<ManuscriptContact>(contact);

  useEffect(() => {
    if (open) setDraft(contact);
  }, [open, contact]);

  const setField = (key: keyof ManuscriptContact, value: string) => {
    setDraft((prev) => ({ ...prev, [key]: value }));
  };

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-[70] bg-ink-900/40" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-[70] flex w-[min(28rem,92vw)] -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-lg border border-ink-200 bg-paper shadow-lg">
          <div className="flex items-center justify-between border-b border-ink-200 px-4 py-3">
            <Dialog.Title className="font-display text-lg text-ink-900">
              Manuscript details
            </Dialog.Title>
            <Dialog.Close asChild>
              <Button type="button" size="sm" variant="ghost">
                Close
              </Button>
            </Dialog.Close>
          </div>
          <Dialog.Description className="border-b border-ink-200 px-4 py-2 text-sm text-ink-600">
            These lines appear in the upper-left of the Manuscript title page.
            Leave a field blank to omit it.
          </Dialog.Description>
          <div className="flex max-h-[min(28rem,70vh)] flex-col gap-3 overflow-y-auto p-4 text-sm">
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Legal name</span>
              <input
                className={fieldClass}
                value={draft.manuscript_legal_name}
                onChange={(e) =>
                  setField("manuscript_legal_name", e.target.value)
                }
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Pronouns</span>
              <input
                className={fieldClass}
                value={draft.manuscript_pronouns}
                onChange={(e) => setField("manuscript_pronouns", e.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Address</span>
              <textarea
                className={`${fieldClass} min-h-[5.5rem] resize-y`}
                value={draft.manuscript_address}
                onChange={(e) => setField("manuscript_address", e.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Phone</span>
              <input
                className={fieldClass}
                value={draft.manuscript_phone}
                onChange={(e) => setField("manuscript_phone", e.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Email</span>
              <input
                className={fieldClass}
                value={draft.manuscript_email}
                onChange={(e) => setField("manuscript_email", e.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Affiliations</span>
              <input
                className={fieldClass}
                value={draft.manuscript_affiliations}
                onChange={(e) =>
                  setField("manuscript_affiliations", e.target.value)
                }
              />
            </label>
          </div>
          <div className="flex justify-end gap-2 border-t border-ink-200 px-4 py-3">
            <Dialog.Close asChild>
              <Button type="button" size="sm" variant="ghost">
                Cancel
              </Button>
            </Dialog.Close>
            <Button
              type="button"
              size="sm"
              onClick={() => {
                onSave(draft);
                onOpenChange(false);
              }}
            >
              OK
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function MsWordFields({
  mode,
  manuscriptFont,
  sceneBreak,
  exportFontColors,
  embedFonts,
  contact,
  disabled = false,
  fieldClass = "rounded border border-ink-200 bg-paper px-2 py-1.5",
  onMode,
  onManuscriptFont,
  onSceneBreak,
  onExportFontColors,
  onEmbedFonts,
  onContact,
}: FieldsProps) {
  const manuscriptOff = disabled || mode !== "manuscript";
  const importOff = disabled || mode !== "book_import";
  const [detailsOpen, setDetailsOpen] = useState(false);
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
      <div
        className={`flex flex-col gap-1 ${manuscriptOff ? "text-ink-400" : ""}`}
      >
        <span className={manuscriptOff ? "text-ink-400" : "text-ink-700"}>
          Manuscript details
        </span>
        <Button
          type="button"
          size="sm"
          variant="outline"
          className="self-start"
          disabled={manuscriptOff}
          onClick={() => setDetailsOpen(true)}
        >
          Manuscript details…
        </Button>
        <span className="text-xs text-ink-500">
          Legal name, address, phone, email, and optional pronouns or
          affiliations for the Manuscript title page.
        </span>
      </div>
      <ManuscriptDetailsDialog
        open={detailsOpen && !manuscriptOff}
        contact={contact}
        fieldClass={fieldClass}
        onOpenChange={setDetailsOpen}
        onSave={onContact}
      />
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
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={embedFonts}
          onChange={(e) => onEmbedFonts(e.target.checked)}
        />
        <span className="text-ink-700">Embed fonts in DOCX</span>
      </label>
      <span className="text-xs text-ink-500">
        Subset and embed named style fonts such as constructed scripts.
        Manuscript Times New Roman and Courier New stay named only.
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
  const [embedFonts, setEmbedFonts] = useState(() =>
    docxEmbedFontsFromConfig(config)
  );
  const [contact, setContact] = useState<ManuscriptContact>(() =>
    manuscriptContactFromConfig(config)
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!active) return;
    setMode(docxModeFromConfig(config));
    setManuscriptFont(docxFontFromConfig(config));
    setSceneBreak(docxSceneBreakFromConfig(config));
    setExportFontColors(Boolean(config.export_font_colors));
    setEmbedFonts(docxEmbedFontsFromConfig(config));
    setContact(manuscriptContactFromConfig(config));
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
        docx_embed_fonts: embedFonts,
        ...contact,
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
            embedFonts={embedFonts}
            contact={contact}
            onMode={setMode}
            onManuscriptFont={setManuscriptFont}
            onSceneBreak={setSceneBreak}
            onExportFontColors={setExportFontColors}
            onEmbedFonts={setEmbedFonts}
            onContact={setContact}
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
