import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { api } from "@/api/client";
import type {
  CompileJob,
  FootnoteMarkerStyle,
  ProjectConfig,
  ProjectFont,
} from "@/api/types";
import { HelpButton } from "@/components/HelpButton";
import { Button } from "@/components/ui/button";
import {
  DEFAULT_EMOJI_EXPORT,
  DEFAULT_EMOJI_FONT_COLOR,
  DEFAULT_EMOJI_FONT_MONO,
  emojiFontOptions,
  type EmojiExportMode,
} from "@/fonts/core";
import { AssetPickField } from "./AssetPickField";
import { AssetPicker } from "./AssetPicker";
import { IsbnListFields } from "./IsbnListFields";
import { PrintUrlFields } from "./PrintUrlFields";
import {
  MsWordFields,
  docxEmbedFontsFromConfig,
  docxFontFromConfig,
  docxModeFromConfig,
  docxSceneBreakFromConfig,
  manuscriptContactFromConfig,
  type DocxManuscriptFont,
  type DocxMode,
  type DocxSceneBreak,
} from "./settings/MsWordPanel";
import {
  cleanedIsbnRows,
  isbnRowsError,
  isbnsFromConfig,
  type IsbnEntry,
} from "@/lib/isbns";
import {
  CHAPTER_HEADING_OPTIONS,
  chapterHeadingFromConfig,
  type ChapterHeadingFormat,
} from "@/lib/chapterHeading";
import { saveCompileBlob } from "@/lib/downloadCompile";
import {
  TRIM_GROUPS,
  TRIM_HELP,
  folioPlacementFromValue,
  largePrintTrimNote,
  printFromConfig,
  printTypeScaleHint,
  tocTrackingFromValue,
  tocTrackingHint,
  upgradeTrimForLargePrint,
  type FolioPlacement,
  type PrintSettings,
  type TrimId,
} from "@/lib/printTrim";
import { cn } from "@/lib/utils";

type CompileTab =
  | "targets"
  | "export"
  | "msword"
  | "print"
  | "footnotes"
  | "emoji"
  | "chapter";

const TABS: { id: CompileTab; label: string }[] = [
  { id: "targets", label: "Targets" },
  { id: "export", label: "Export" },
  { id: "msword", label: "MS Word" },
  { id: "print", label: "Print" },
  { id: "footnotes", label: "Footnotes" },
  { id: "emoji", label: "Emoji" },
  { id: "chapter", label: "Chapter" },
];

type CompileOverrides = {
  book_title: string;
  book_subtitle: string;
  content_note: string;
  dedication: string;
  copyright: string;
  imprint_name: string;
  isbns: IsbnEntry[];
  edition: string;
  printer_line: string;
  imprint_logo: string | null;
  cover_image: string | null;
  html_profile: "book" | "blog";
  export_font_colors: boolean;
  figure_caption_numbers: boolean;
  docx_mode: DocxMode;
  docx_manuscript_font: DocxManuscriptFont;
  docx_scene_break: DocxSceneBreak;
  docx_embed_fonts: boolean;
  manuscript_legal_name: string;
  manuscript_address: string;
  manuscript_phone: string;
  manuscript_email: string;
  manuscript_pronouns: string;
  manuscript_affiliations: string;
  major_break_ornament: string | null;
  default_chapter_header_image: string | null;
  print: PrintSettings;
  footnote_placement: string;
  footnote_marker_style: FootnoteMarkerStyle;
  emoji_export: EmojiExportMode;
  emoji_font_mono: string;
  emoji_font_color: string;
  chapter_heading_format: ChapterHeadingFormat;
};

type AssetPickerKind = "imprint" | "cover" | "ornament" | "default_header";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  projectSlug: string;
  projectConfig?: ProjectConfig | null;
  projectFonts?: ProjectFont[];
  includeIds: string[] | null;
  exportTemplatesPath?: string;
};

function markerFromConfig(
  config: ProjectConfig | null | undefined
): FootnoteMarkerStyle {
  if (
    config?.footnote_marker_style === "symbol" ||
    config?.footnote_marker_style === "id"
  ) {
    return config.footnote_marker_style;
  }
  return "ordinal";
}

function emojiExportFromConfig(
  config: ProjectConfig | null | undefined
): EmojiExportMode {
  if (config?.emoji_export === "color" || config?.emoji_export === "mono") {
    return config.emoji_export;
  }
  return DEFAULT_EMOJI_EXPORT;
}

function overridesFromConfig(
  config: ProjectConfig | null | undefined
): CompileOverrides {
  return {
    book_title: String(config?.book_title || ""),
    book_subtitle: String(config?.book_subtitle || ""),
    content_note: String(config?.content_note || ""),
    dedication: String(config?.dedication || ""),
    copyright: String(config?.copyright || ""),
    imprint_name: String(config?.imprint_name || ""),
    isbns: isbnsFromConfig(config),
    edition: String(config?.edition || ""),
    printer_line: String(config?.printer_line || ""),
    imprint_logo: (config?.imprint_logo as string | null | undefined) ?? null,
    cover_image: (config?.cover_image as string | null | undefined) ?? null,
    html_profile: config?.html_profile === "blog" ? "blog" : "book",
    export_font_colors: Boolean(config?.export_font_colors),
    figure_caption_numbers: Boolean(config?.figure_caption_numbers),
    docx_mode: docxModeFromConfig(config),
    docx_manuscript_font: docxFontFromConfig(config),
    docx_scene_break: docxSceneBreakFromConfig(config),
    docx_embed_fonts: docxEmbedFontsFromConfig(config),
    ...manuscriptContactFromConfig(config),
    major_break_ornament:
      (config?.major_break_ornament as string | null | undefined) ?? null,
    default_chapter_header_image:
      (config?.default_chapter_header_image as string | null | undefined) ??
      null,
    print: printFromConfig(config?.print),
    footnote_placement: String(
      config?.footnote_placement || "bottom-of-page"
    ),
    footnote_marker_style: markerFromConfig(config),
    emoji_export: emojiExportFromConfig(config),
    emoji_font_mono: String(
      config?.emoji_font_mono || DEFAULT_EMOJI_FONT_MONO
    ),
    emoji_font_color: String(
      config?.emoji_font_color || DEFAULT_EMOJI_FONT_COLOR
    ),
    chapter_heading_format: chapterHeadingFromConfig(
      config?.chapter_heading_format
    ),
  };
}

export function CompileDialog({
  open,
  onOpenChange,
  projectSlug,
  projectConfig,
  projectFonts = [],
  includeIds,
  exportTemplatesPath,
}: Props) {
  const [job, setJob] = useState<CompileJob | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<CompileTab>("targets");
  const [targetHtml, setTargetHtml] = useState(true);
  const [targetDocx, setTargetDocx] = useState(false);
  const [targetEpub, setTargetEpub] = useState(true);
  const [targetPdf, setTargetPdf] = useState(false);
  const [overrides, setOverrides] = useState<CompileOverrides>(() =>
    overridesFromConfig(projectConfig)
  );
  const [largePrintTrimNoteText, setLargePrintTrimNoteText] = useState<
    string | null
  >(null);
  const [largePrintPlacementNoteText, setLargePrintPlacementNoteText] =
    useState<string | null>(null);
  const largePrintRestore = useRef<{
    trim_id: TrimId;
    custom_width: number;
    custom_height: number;
    custom_unit: PrintSettings["custom_unit"];
    scale_type_for_trim: boolean;
    url_placement: PrintSettings["url_placement"];
    url_qr: boolean;
    footnote_placement: string;
    folio_placement: FolioPlacement;
    applied_trim_id: TrimId;
    applied_custom_width: number;
    applied_custom_height: number;
    applied_custom_unit: PrintSettings["custom_unit"];
  } | null>(null);
  const [resetting, setResetting] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [pickerKind, setPickerKind] = useState<AssetPickerKind>("imprint");
  const pollRef = useRef<number | null>(null);

  const stopPoll = useCallback(() => {
    if (pollRef.current != null) {
      window.clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  useEffect(() => {
    if (!open) {
      stopPoll();
      setJob(null);
      setError(null);
      setBusy(false);
      setTab("targets");
      setPickerOpen(false);
      return;
    }
    const targets = projectConfig?.compile_targets?.length
      ? projectConfig.compile_targets
      : ["html", "epub"];
    setTargetHtml(targets.includes("html"));
    setTargetDocx(targets.includes("docx"));
    setTargetEpub(targets.includes("epub"));
    setTargetPdf(targets.includes("pdf"));
    setOverrides(overridesFromConfig(projectConfig));
    setLargePrintTrimNoteText(null);
    setLargePrintPlacementNoteText(null);
    largePrintRestore.current = null;
    // Prefill once when the dialog opens. Later projectConfig refreshes
    // must not wipe in-progress compile overrides.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, stopPoll]);

  useEffect(() => () => stopPoll(), [stopPoll]);

  const poll = useCallback(
    (jobId: string) => {
      stopPoll();
      pollRef.current = window.setInterval(() => {
        void api
          .getCompileJob(projectSlug, jobId)
          .then((res) => {
            setJob(res.job);
            if (res.job.status === "done" || res.job.status === "error") {
              stopPoll();
              setBusy(false);
              if (res.job.status === "error") {
                setError(res.job.error || res.job.message || "Compile failed");
              }
            }
          })
          .catch((e) => {
            stopPoll();
            setBusy(false);
            setError(e instanceof Error ? e.message : String(e));
          });
      }, 400);
    },
    [projectSlug, stopPoll]
  );

  const start = async () => {
    const targets: string[] = [];
    if (targetHtml) targets.push("html");
    if (targetDocx) targets.push("docx");
    if (targetEpub) targets.push("epub");
    if (targetPdf) targets.push("pdf");
    if (!targets.length) {
      setError("Select at least one compile target.");
      return;
    }
    const isbnError = isbnRowsError(overrides.isbns);
    if (isbnError) {
      setError(isbnError);
      return;
    }
    setBusy(true);
    setError(null);
    setJob(null);
    try {
      const res = await api.startCompile(projectSlug, {
        targets,
        profile: "book",
        include_ids: includeIds ?? undefined,
        overrides: {
          ...overrides,
          isbns: cleanedIsbnRows(overrides.isbns),
        },
      });
      setJob(res.job);
      poll(res.job_id);
    } catch (e) {
      setBusy(false);
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const download = async () => {
    if (!job || job.status !== "done") return;
    try {
      const { blob, filename } = await api.downloadCompile(
        projectSlug,
        job.id
      );
      await saveCompileBlob(filename, blob);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const resetFrontMatter = async () => {
    if (
      !window.confirm(
        "Reset front matter templates to stock defaults? Binder scenes under Front Matter → Default (and any HTML / EPUB / Print overrides, plus the cover template) will be overwritten."
      )
    ) {
      return;
    }
    setResetting(true);
    setError(null);
    try {
      await api.resetFrontMatter(projectSlug);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setResetting(false);
    }
  };

  const downloadLabel = (() => {
    const name = job?.artifact_name || "";
    if (name.endsWith(".epub")) return "Save EPUB";
    if (name.endsWith(".pdf")) return "Save PDF";
    if (name.endsWith(".docx")) return "Save DOCX";
    if (name.includes("compile.zip") || (job?.targets?.length ?? 0) > 1) {
      return "Save zip";
    }
    return "Save zip";
  })();

  const fieldClass =
    "rounded border border-ink-200 bg-paper px-2 py-1.5";

  const colorEmojiOptions = useMemo(
    () =>
      emojiFontOptions(
        "emoji_color",
        projectFonts,
        overrides.emoji_font_color
      ),
    [projectFonts, overrides.emoji_font_color]
  );
  const monoEmojiOptions = useMemo(
    () =>
      emojiFontOptions("emoji_mono", projectFonts, overrides.emoji_font_mono),
    [projectFonts, overrides.emoji_font_mono]
  );

  const openPicker = (kind: AssetPickerKind) => {
    setPickerKind(kind);
    setPickerOpen(true);
  };

  return (
    <Dialog.Root
      // Non-modal: binder include checkboxes must stay clickable. Modal mode
      // sets disableOutsidePointerEvents and forces overlay pointer-events:auto.
      modal={false}
      open={open}
      onOpenChange={onOpenChange}
    >
      <Dialog.Portal>
        {/* Decorative dim only — not Dialog.Overlay (Radix forces pointer-events:auto). */}
        <div
          aria-hidden
          className="fixed inset-0 z-50 bg-ink-900/40"
          style={{ pointerEvents: "none" }}
        />
        <Dialog.Content
          className="fixed left-1/2 top-1/2 z-50 flex h-[min(36rem,88vh)] w-[min(48rem,94vw)] -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-lg border border-ink-200 bg-paper shadow-lg"
          onPointerDownOutside={(e) => {
            // Keep dialog open while using binder / rest of IDE.
            e.preventDefault();
          }}
          onInteractOutside={(e) => {
            e.preventDefault();
          }}
        >
          <div className="flex items-center justify-between border-b border-ink-200 px-4 py-3">
            <Dialog.Title className="font-display text-lg text-ink-900">
              Compile
            </Dialog.Title>
            <div className="flex items-center gap-1">
              <HelpButton topic="compile" title="Help: Compile" />
              <Dialog.Close asChild>
                <Button type="button" size="sm" variant="ghost">
                  Close
                </Button>
              </Dialog.Close>
            </div>
          </div>
          <Dialog.Description className="border-b border-ink-200 px-4 py-2 text-sm text-ink-600">
            Build HTML site zip, DOCX, EPUB, and/or print PDF. Use binder
            checkboxes to choose content. Tab fields override project settings
            for this run only.
          </Dialog.Description>
          <div className="grid min-h-0 flex-1 grid-cols-[10rem_1fr]">
            <nav className="overflow-y-auto border-r border-ink-200 bg-ink-50 p-2">
              <ul className="space-y-0.5">
                {TABS.map((item) => (
                  <li key={item.id}>
                    <button
                      type="button"
                      className={cn(
                        "w-full rounded px-2.5 py-1.5 text-left text-sm",
                        tab === item.id
                          ? "bg-paper font-medium text-ink-900 shadow-sm"
                          : "text-ink-600 hover:bg-ink-100 hover:text-ink-900"
                      )}
                      onClick={() => setTab(item.id)}
                    >
                      {item.label}
                    </button>
                  </li>
                ))}
              </ul>
            </nav>
            <div className="min-h-0 overflow-y-auto p-4 text-sm">
              {tab === "targets" && (
                <div className="space-y-2">
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={targetHtml}
                      onChange={(e) => setTargetHtml(e.target.checked)}
                    />
                    <span>HTML site zip</span>
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={targetEpub}
                      onChange={(e) => setTargetEpub(e.target.checked)}
                    />
                    <span>EPUB</span>
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={targetDocx}
                      onChange={(e) => setTargetDocx(e.target.checked)}
                    />
                    <span>DOCX</span>
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={targetPdf}
                      onChange={(e) => setTargetPdf(e.target.checked)}
                    />
                    <span>Print PDF</span>
                  </label>
                  <p className="pt-2 text-xs text-ink-500">
                    Binder include checkboxes stay available while this dialog
                    is open. Everything starts selected.
                  </p>
                </div>
              )}

              {tab === "export" && (
                <div className="space-y-2">
                  <p className="text-xs text-ink-500">
                    Defaults from project settings. Changes apply to this
                    compile only.
                  </p>
                  {(
                    [
                      ["book_title", "Book title"],
                      ["book_subtitle", "Book subtitle"],
                      ["content_note", "Content note"],
                      ["dedication", "Dedication"],
                      ["copyright", "Copyright holder"],
                      ["imprint_name", "Imprint name"],
                    ] as const
                  ).map(([key, label]) => (
                    <label key={key} className="flex flex-col gap-1">
                      <span className="text-ink-700">{label}</span>
                      {key === "content_note" || key === "dedication" ? (
                        <textarea
                          className={`min-h-[3rem] ${fieldClass}`}
                          value={overrides[key]}
                          onChange={(e) =>
                            setOverrides((prev) => ({
                              ...prev,
                              [key]: e.target.value,
                            }))
                          }
                        />
                      ) : (
                        <input
                          className={fieldClass}
                          value={overrides[key]}
                          onChange={(e) =>
                            setOverrides((prev) => ({
                              ...prev,
                              [key]: e.target.value,
                            }))
                          }
                        />
                      )}
                    </label>
                  ))}
                  <IsbnListFields
                    rows={overrides.isbns}
                    fieldClass={fieldClass}
                    onChange={(isbns) =>
                      setOverrides((prev) => ({ ...prev, isbns }))
                    }
                  />
                  {(
                    [
                      ["edition", "Edition"],
                      ["printer_line", "Printer line"],
                    ] as const
                  ).map(([key, label]) => (
                    <label key={key} className="flex flex-col gap-1">
                      <span className="text-ink-700">{label}</span>
                      <input
                        className={fieldClass}
                        value={overrides[key]}
                        onChange={(e) =>
                          setOverrides((prev) => ({
                            ...prev,
                            [key]: e.target.value,
                          }))
                        }
                      />
                    </label>
                  ))}
                  <AssetPickField
                    label="Cover image"
                    value={overrides.cover_image}
                    onChoose={() => openPicker("cover")}
                    onClear={() =>
                      setOverrides((prev) => ({ ...prev, cover_image: null }))
                    }
                  />
                  <AssetPickField
                    label="Imprint logo"
                    value={overrides.imprint_logo}
                    onChoose={() => openPicker("imprint")}
                    onClear={() =>
                      setOverrides((prev) => ({ ...prev, imprint_logo: null }))
                    }
                  />
                  <AssetPickField
                    label="Default chapter header image"
                    value={overrides.default_chapter_header_image}
                    hint="Used when a chapter has no header image of its own."
                    onChoose={() => openPicker("default_header")}
                    onClear={() =>
                      setOverrides((prev) => ({
                        ...prev,
                        default_chapter_header_image: null,
                      }))
                    }
                  />
                  <AssetPickField
                    label="Major break ornament"
                    value={overrides.major_break_ornament}
                    emptyLabel="Default triple quill (~20px)"
                    clearLabel="Use default"
                    hint="Shown at binder major breaks in HTML/EPUB compile. Clear to restore the stock ornament."
                    onChoose={() => openPicker("ornament")}
                    onClear={() =>
                      setOverrides((prev) => ({
                        ...prev,
                        major_break_ornament: null,
                      }))
                    }
                  />
                  <label className="flex flex-col gap-1">
                    <span className="text-ink-700">HTML profile</span>
                    <select
                      className={fieldClass}
                      value={overrides.html_profile}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          html_profile:
                            e.target.value === "blog" ? "blog" : "book",
                        }))
                      }
                    >
                      <option value="book">Book</option>
                      <option value="blog">Blog</option>
                    </select>
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={overrides.export_font_colors}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          export_font_colors: e.target.checked,
                        }))
                      }
                    />
                    <span>Include font colors in EPUB</span>
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={overrides.figure_caption_numbers}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          figure_caption_numbers: e.target.checked,
                        }))
                      }
                    />
                    <span>Number figure captions</span>
                  </label>
                  <div className="pt-1">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={resetting}
                      onClick={() => void resetFrontMatter()}
                    >
                      {resetting
                        ? "Resetting…"
                        : "Reset front matter templates"}
                    </Button>
                  </div>
                  {exportTemplatesPath && (
                    <p className="text-xs text-ink-500">
                      Editable templates:{" "}
                      <code className="text-[11px]">{exportTemplatesPath}</code>
                    </p>
                  )}
                </div>
              )}

              {tab === "msword" && (
                <div className="space-y-3">
                  {!targetDocx && (
                    <p className="text-xs text-ink-500">
                      This run is not writing a Word file. Check DOCX on
                      Targets to enable these options.
                    </p>
                  )}
                  <MsWordFields
                    mode={overrides.docx_mode}
                    manuscriptFont={overrides.docx_manuscript_font}
                    sceneBreak={overrides.docx_scene_break}
                    exportFontColors={overrides.export_font_colors}
                    embedFonts={overrides.docx_embed_fonts}
                    contact={{
                      manuscript_legal_name: overrides.manuscript_legal_name,
                      manuscript_address: overrides.manuscript_address,
                      manuscript_phone: overrides.manuscript_phone,
                      manuscript_email: overrides.manuscript_email,
                      manuscript_pronouns: overrides.manuscript_pronouns,
                      manuscript_affiliations: overrides.manuscript_affiliations,
                    }}
                    disabled={!targetDocx}
                    fieldClass={fieldClass}
                    onMode={(docx_mode) =>
                      setOverrides((prev) => ({ ...prev, docx_mode }))
                    }
                    onManuscriptFont={(docx_manuscript_font) =>
                      setOverrides((prev) => ({
                        ...prev,
                        docx_manuscript_font,
                      }))
                    }
                    onSceneBreak={(docx_scene_break) =>
                      setOverrides((prev) => ({ ...prev, docx_scene_break }))
                    }
                    onExportFontColors={(export_font_colors) =>
                      setOverrides((prev) => ({
                        ...prev,
                        export_font_colors,
                      }))
                    }
                    onEmbedFonts={(docx_embed_fonts) =>
                      setOverrides((prev) => ({
                        ...prev,
                        docx_embed_fonts,
                      }))
                    }
                    onContact={(contact) =>
                      setOverrides((prev) => ({ ...prev, ...contact }))
                    }
                  />
                </div>
              )}

              {tab === "print" && (
                <div className="space-y-3">
                  <div className="flex items-center gap-2">
                    <label className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={Boolean(overrides.print.large_print)}
                        onChange={(e) => {
                          const checked = e.target.checked;
                          if (checked) {
                            const upgraded = upgradeTrimForLargePrint(
                              overrides.print
                            );
                            largePrintRestore.current = {
                              trim_id: overrides.print.trim_id,
                              custom_width: overrides.print.custom_width,
                              custom_height: overrides.print.custom_height,
                              custom_unit: overrides.print.custom_unit,
                              scale_type_for_trim:
                                overrides.print.scale_type_for_trim,
                              url_placement: overrides.print.url_placement,
                              url_qr: Boolean(overrides.print.url_qr),
                              footnote_placement: overrides.footnote_placement,
                              folio_placement: overrides.print.folio_placement,
                              applied_trim_id: upgraded.trim_id,
                              applied_custom_width: upgraded.custom_width,
                              applied_custom_height: upgraded.custom_height,
                              applied_custom_unit: upgraded.custom_unit,
                            };
                            setLargePrintTrimNoteText(
                              largePrintTrimNote(overrides.print, upgraded)
                            );
                            const placementNotes: string[] = [];
                            if (
                              overrides.print.url_placement !== "back-matter"
                            ) {
                              placementNotes.push(
                                "URL notes have been moved to a back-matter Links page. Adjust if desired."
                              );
                            }
                            if (
                              overrides.footnote_placement !== "end-of-chapter"
                            ) {
                              placementNotes.push(
                                "Footnotes have been moved to the end of the chapter. Adjust if desired."
                              );
                            }
                            if (
                              overrides.print.folio_placement !== "bottom-outer"
                            ) {
                              placementNotes.push(
                                "Page numbers have been moved to the bottom outer corners. Adjust if desired."
                              );
                            }
                            if (
                              overrides.print.url_mode === "notes" &&
                              !overrides.print.url_qr
                            ) {
                              placementNotes.push(
                                "QR codes have been added to the back-matter Links page. Adjust if desired."
                              );
                            }
                            setLargePrintPlacementNoteText(
                              placementNotes.join(" ") || null
                            );
                            setOverrides({
                              ...overrides,
                              footnote_placement: "end-of-chapter",
                              print: {
                                ...upgraded,
                                large_print: true,
                                scale_type_for_trim: false,
                                url_placement: "back-matter",
                                url_qr:
                                  overrides.print.url_mode === "notes"
                                    ? true
                                    : Boolean(overrides.print.url_qr),
                                folio_placement: "bottom-outer",
                              },
                            });
                            return;
                          }
                          const restore = largePrintRestore.current;
                          largePrintRestore.current = null;
                          setLargePrintTrimNoteText(null);
                          setLargePrintPlacementNoteText(null);
                          setOverrides((prev) => {
                            const trimUnchanged =
                              restore &&
                              prev.print.trim_id === restore.applied_trim_id &&
                              prev.print.custom_width ===
                                restore.applied_custom_width &&
                              prev.print.custom_height ===
                                restore.applied_custom_height &&
                              prev.print.custom_unit ===
                                restore.applied_custom_unit;
                            const scaleUnchanged =
                              restore &&
                              prev.print.scale_type_for_trim === false;
                            const urlUnchanged =
                              restore &&
                              prev.print.url_placement === "back-matter";
                            const qrUnchanged =
                              restore && prev.print.url_qr === true;
                            const footnoteUnchanged =
                              restore &&
                              prev.footnote_placement === "end-of-chapter";
                            const folioUnchanged =
                              restore &&
                              prev.print.folio_placement === "bottom-outer";
                            return {
                              ...prev,
                              footnote_placement: footnoteUnchanged
                                ? restore.footnote_placement
                                : prev.footnote_placement,
                              print: {
                                ...prev.print,
                                large_print: false,
                                folio_placement: folioUnchanged
                                  ? restore.folio_placement
                                  : prev.print.folio_placement,
                                trim_id: trimUnchanged
                                  ? restore.trim_id
                                  : prev.print.trim_id,
                                custom_width: trimUnchanged
                                  ? restore.custom_width
                                  : prev.print.custom_width,
                                custom_height: trimUnchanged
                                  ? restore.custom_height
                                  : prev.print.custom_height,
                                custom_unit: trimUnchanged
                                  ? restore.custom_unit
                                  : prev.print.custom_unit,
                                scale_type_for_trim: scaleUnchanged
                                  ? restore.scale_type_for_trim
                                  : prev.print.scale_type_for_trim,
                                url_placement: urlUnchanged
                                  ? restore.url_placement
                                  : prev.print.url_placement,
                                url_qr: qrUnchanged
                                  ? restore.url_qr
                                  : prev.print.url_qr,
                              },
                            };
                          });
                        }}
                      />
                      <span>Large print</span>
                    </label>
                    <HelpButton
                      topic="compile_large_print"
                      title="Help: Large print"
                    />
                  </div>
                  {largePrintTrimNoteText && (
                    <p className="text-xs text-ink-500">
                      {largePrintTrimNoteText}
                    </p>
                  )}
                  {largePrintPlacementNoteText && (
                    <p className="text-xs text-ink-500">
                      {largePrintPlacementNoteText}
                    </p>
                  )}
                  <label className="flex flex-col gap-1">
                    <span className="text-ink-700">Trim size</span>
                    <select
                      className={fieldClass}
                      value={overrides.print.trim_id}
                      onChange={(e) => {
                        setLargePrintTrimNoteText(null);
                        setOverrides((prev) => ({
                          ...prev,
                          print: {
                            ...prev.print,
                            trim_id: e.target.value as TrimId,
                          },
                        }));
                      }}
                    >
                      {TRIM_GROUPS.map((group) => (
                        <optgroup key={group.label} label={group.label}>
                          {group.options.map((option) => (
                            <option key={option.id} value={option.id}>
                              {option.label}
                            </option>
                          ))}
                        </optgroup>
                      ))}
                    </select>
                    <span className="text-xs text-ink-500">
                      {TRIM_HELP[overrides.print.trim_id]}
                    </span>
                  </label>
                  {overrides.print.trim_id === "custom" && (
                    <div className="grid grid-cols-[1fr_1fr_auto] gap-2">
                      <label className="flex flex-col gap-1">
                        <span className="text-ink-700">Width</span>
                        <input
                          type="number"
                          min={0}
                          step="0.01"
                          className={fieldClass}
                          value={overrides.print.custom_width}
                          onChange={(e) =>
                            setOverrides((prev) => ({
                              ...prev,
                              print: {
                                ...prev.print,
                                custom_width: Number(e.target.value),
                              },
                            }))
                          }
                        />
                      </label>
                      <label className="flex flex-col gap-1">
                        <span className="text-ink-700">Height</span>
                        <input
                          type="number"
                          min={0}
                          step="0.01"
                          className={fieldClass}
                          value={overrides.print.custom_height}
                          onChange={(e) =>
                            setOverrides((prev) => ({
                              ...prev,
                              print: {
                                ...prev.print,
                                custom_height: Number(e.target.value),
                              },
                            }))
                          }
                        />
                      </label>
                      <label className="flex flex-col gap-1">
                        <span className="text-ink-700">Unit</span>
                        <select
                          className={fieldClass}
                          value={overrides.print.custom_unit}
                          onChange={(e) =>
                            setOverrides((prev) => ({
                              ...prev,
                              print: {
                                ...prev.print,
                                custom_unit:
                                  e.target.value === "mm" ? "mm" : "in",
                              },
                            }))
                          }
                        >
                          <option value="in">in</option>
                          <option value="mm">mm</option>
                        </select>
                      </label>
                    </div>
                  )}
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={overrides.print.bleed}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          print: {
                            ...prev.print,
                            bleed: e.target.checked,
                          },
                        }))
                      }
                    />
                    <span>Interior bleed (0.125″ on top, bottom, and outside)</span>
                  </label>
                  <label className="flex flex-col gap-1">
                    <span className="text-ink-700">Interior color</span>
                    <select
                      className={fieldClass}
                      value={overrides.print.interior}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          print: {
                            ...prev.print,
                            interior:
                              e.target.value === "color" ? "color" : "mono",
                          },
                        }))
                      }
                    >
                      <option value="mono">Black & white</option>
                      <option value="color">Color (CMYK)</option>
                    </select>
                  </label>
                  <label className="flex flex-col gap-1">
                    <span className="text-ink-700">Contents tracking</span>
                    <select
                      className={fieldClass}
                      value={overrides.print.toc_tracking}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          print: {
                            ...prev.print,
                            toc_tracking: tocTrackingFromValue(e.target.value),
                          },
                        }))
                      }
                    >
                      <option value="auto">Auto</option>
                      <option value="leaders">Leader dots</option>
                      <option value="bands">Alternate row bands</option>
                      <option value="none">None</option>
                    </select>
                    <span className="text-xs text-ink-500">
                      {tocTrackingHint(overrides.print)}
                    </span>
                  </label>
                  <label className="flex flex-col gap-1">
                    <span className="text-ink-700">Front-matter page numbers</span>
                    <select
                      className={fieldClass}
                      value={overrides.print.front_matter_folios}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          print: {
                            ...prev.print,
                            front_matter_folios:
                              e.target.value === "roman" ? "roman" : "none",
                          },
                        }))
                      }
                    >
                      <option value="none">None</option>
                      <option value="roman">Lowercase roman</option>
                    </select>
                  </label>
                  <label className="flex flex-col gap-1">
                    <span className="text-ink-700">Page number placement</span>
                    <select
                      className={fieldClass}
                      value={overrides.print.folio_placement}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          print: {
                            ...prev.print,
                            folio_placement: folioPlacementFromValue(
                              e.target.value
                            ),
                          },
                        }))
                      }
                    >
                      <option value="bottom-center">Bottom center</option>
                      <option value="bottom-outer">Bottom outer corners</option>
                      <option value="upper-outer">Upper outer corners</option>
                    </select>
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={overrides.print.running_headers}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          print: {
                            ...prev.print,
                            running_headers: e.target.checked,
                          },
                        }))
                      }
                    />
                    <span>Running headers (title on left, author on right)</span>
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={overrides.print.chapter_recto}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          print: {
                            ...prev.print,
                            chapter_recto: e.target.checked,
                          },
                        }))
                      }
                    />
                    <span>
                      Start chapters, sections, and contents on a right-hand page
                    </span>
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={overrides.print.even_page_count}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          print: {
                            ...prev.print,
                            even_page_count: e.target.checked,
                          },
                        }))
                      }
                    />
                    <span>Pad to an even page count</span>
                  </label>
                  <label className="flex flex-col gap-1">
                    <span className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={overrides.print.scale_type_for_trim}
                        onChange={(e) =>
                          setOverrides((prev) => ({
                            ...prev,
                            print: {
                              ...prev.print,
                              scale_type_for_trim: e.target.checked,
                            },
                          }))
                        }
                      />
                      <span>Scale type for trim size</span>
                    </span>
                    <span className="text-xs text-ink-500">
                      {printTypeScaleHint(
                        overrides.print,
                        projectConfig?.custom_styles?.paragraph?.normal?.attrs
                          ?.font_size_pt || 12
                      )}
                    </span>
                  </label>
                  <PrintUrlFields
                    print={overrides.print}
                    fieldClass={fieldClass}
                    onChange={(print) => {
                      if (
                        print.url_placement !== overrides.print.url_placement ||
                        Boolean(print.url_qr) !== Boolean(overrides.print.url_qr)
                      ) {
                        setLargePrintPlacementNoteText(null);
                      }
                      setOverrides((prev) => ({ ...prev, print }));
                    }}
                  />
                </div>
              )}

              {tab === "footnotes" && (
                <div className="space-y-3">
                  <label className="flex flex-col gap-1">
                    <span className="text-ink-700">Marker style</span>
                    <select
                      className={fieldClass}
                      value={overrides.footnote_marker_style}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          footnote_marker_style: e.target
                            .value as FootnoteMarkerStyle,
                        }))
                      }
                    >
                      <option value="ordinal">Ordinal (1, 2, 3…)</option>
                      <option value="symbol">Symbol (*, †, ‡…)</option>
                      <option value="id">Id (as entered)</option>
                    </select>
                  </label>
                  <label className="flex flex-col gap-1">
                    <span className="text-ink-700">Placement</span>
                    <select
                      className={fieldClass}
                      value={overrides.footnote_placement}
                      onChange={(e) => {
                        setLargePrintPlacementNoteText(null);
                        setOverrides((prev) => ({
                          ...prev,
                          footnote_placement: e.target.value,
                        }));
                      }}
                    >
                      <option value="bottom-of-page">Bottom of page</option>
                      <option value="end-of-chapter">End of chapter</option>
                    </select>
                    <span className="text-xs text-ink-500">
                      Print PDF uses this placement. HTML and EPUB still gather
                      notes with the chapter.
                    </span>
                  </label>
                </div>
              )}

              {tab === "emoji" && (
                <div className="space-y-3">
                  <label className="flex flex-col gap-1">
                    <span className="text-ink-700">Color emoji font</span>
                    <select
                      className={fieldClass}
                      value={overrides.emoji_font_color}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          emoji_font_color: e.target.value,
                        }))
                      }
                    >
                      {colorEmojiOptions.map((family) => (
                        <option key={family} value={family}>
                          {family}
                        </option>
                      ))}
                    </select>
                    <span className="text-xs text-ink-500">
                      Used while editing (and for color HTML export).
                    </span>
                  </label>
                  <label className="flex flex-col gap-1">
                    <span className="text-ink-700">Mono emoji font</span>
                    <select
                      className={fieldClass}
                      value={overrides.emoji_font_mono}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          emoji_font_mono: e.target.value,
                        }))
                      }
                    >
                      {monoEmojiOptions.map((family) => (
                        <option key={family} value={family}>
                          {family}
                        </option>
                      ))}
                    </select>
                    <span className="text-xs text-ink-500">
                      Fallback for B&amp;W / print and when color glyphs are
                      unavailable.
                    </span>
                  </label>
                  <label className="flex flex-col gap-1">
                    <span className="text-ink-700">Export emoji</span>
                    <select
                      className={fieldClass}
                      value={overrides.emoji_export}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          emoji_export: e.target.value as EmojiExportMode,
                        }))
                      }
                    >
                      <option value="auto">Auto (color for HTML)</option>
                      <option value="color">Color</option>
                      <option value="mono">Mono</option>
                    </select>
                  </label>
                </div>
              )}

              {tab === "chapter" && (
                <div className="space-y-3">
                  <label className="flex flex-col gap-1">
                    <span className="text-ink-700">Chapter heading</span>
                    <select
                      className={fieldClass}
                      value={overrides.chapter_heading_format}
                      onChange={(e) =>
                        setOverrides((prev) => ({
                          ...prev,
                          chapter_heading_format: e.target
                            .value as ChapterHeadingFormat,
                        }))
                      }
                    >
                      {CHAPTER_HEADING_OPTIONS.map((option) => (
                        <option key={option.id} value={option.id}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                    <span className="text-xs text-ink-500">
                      Preview:{" "}
                      {
                        CHAPTER_HEADING_OPTIONS.find(
                          (option) =>
                            option.id === overrides.chapter_heading_format
                        )?.preview
                      }
                    </span>
                  </label>
                  <p className="text-xs text-ink-500">
                    Chapter opener styles stay in Project settings → Chapter
                    Template.
                  </p>
                </div>
              )}
            </div>
          </div>

          {job && (
            <div className="mx-4 mt-3 rounded border border-ink-200 bg-ink-50 px-3 py-2 text-sm">
              <div className="flex justify-between gap-2">
                <span className="capitalize text-ink-800">{job.status}</span>
                <span className="text-ink-600">{job.percent ?? 0}%</span>
              </div>
              <p className="mt-1 text-xs text-ink-600">{job.message}</p>
              {job.status === "done" && (job.warnings?.length ?? 0) > 0 && (
                <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-ink-700">
                  {job.warnings?.map((warning) => (
                    <li key={warning}>{warning}</li>
                  ))}
                </ul>
              )}
              <div className="mt-2 h-1.5 overflow-hidden rounded bg-ink-200">
                <div
                  className="h-full bg-ink-700 transition-[width]"
                  style={{ width: `${Math.min(100, job.percent ?? 0)}%` }}
                />
              </div>
            </div>
          )}

          {error && <p className="mx-4 mt-3 text-sm text-red-700">{error}</p>}

          <div className="flex flex-wrap justify-end gap-2 border-t border-ink-200 px-4 py-3">
            <Dialog.Close asChild>
              <Button type="button" variant="ghost" size="sm">
                Close
              </Button>
            </Dialog.Close>
            {job?.status === "done" && (
              <Button type="button" size="sm" onClick={() => void download()}>
                {downloadLabel}
              </Button>
            )}
            <Button
              type="button"
              size="sm"
              disabled={busy}
              onClick={() => void start()}
            >
              {busy ? "Compiling…" : "Compile"}
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
      <AssetPicker
        open={pickerOpen}
        onOpenChange={setPickerOpen}
        projectSlug={projectSlug}
        onSelect={(img) => {
          setOverrides((prev) => {
            if (pickerKind === "cover") {
              return { ...prev, cover_image: img.path };
            }
            if (pickerKind === "ornament") {
              return { ...prev, major_break_ornament: img.path };
            }
            if (pickerKind === "default_header") {
              return { ...prev, default_chapter_header_image: img.path };
            }
            return { ...prev, imprint_logo: img.path };
          });
          setPickerOpen(false);
        }}
      />
    </Dialog.Root>
  );
}
