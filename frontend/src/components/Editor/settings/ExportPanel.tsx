import { useEffect, useState } from "react";
import { api } from "@/api/client";
import type { ProjectConfig } from "@/api/types";
import { Button } from "@/components/ui/button";
import { AssetPicker } from "../AssetPicker";
import {
  TRIM_GROUPS,
  TRIM_HELP,
  printFromConfig,
  printTypeScaleHint,
  type PrintSettings,
  type TrimId,
} from "@/lib/printTrim";

const COMPILE_TARGET_OPTIONS = ["html", "docx", "epub", "pdf"] as const;

type Props = {
  active: boolean;
  projectSlug: string;
  config: ProjectConfig;
  onSaved: (config: ProjectConfig) => void;
};

export function ExportPanel({
  active,
  projectSlug,
  config,
  onSaved,
}: Props) {
  const [bookTitle, setBookTitle] = useState(String(config.book_title || ""));
  const [contentNote, setContentNote] = useState(
    String(config.content_note || "")
  );
  const [dedication, setDedication] = useState(
    String(config.dedication || "")
  );
  const [copyright, setCopyright] = useState(String(config.copyright || ""));
  const [imprintName, setImprintName] = useState(
    String(config.imprint_name || "")
  );
  const [isbn, setIsbn] = useState(String(config.isbn || ""));
  const [edition, setEdition] = useState(String(config.edition || ""));
  const [printerLine, setPrinterLine] = useState(
    String(config.printer_line || "")
  );
  const [imprintLogo, setImprintLogo] = useState<string | null>(
    (config.imprint_logo as string | null | undefined) ?? null
  );
  const [coverImage, setCoverImage] = useState<string | null>(
    (config.cover_image as string | null | undefined) ?? null
  );
  const [majorBreakOrnament, setMajorBreakOrnament] = useState<string | null>(
    (config.major_break_ornament as string | null | undefined) ?? null
  );
  const [defaultChapterHeader, setDefaultChapterHeader] = useState<
    string | null
  >(
    (config.default_chapter_header_image as string | null | undefined) ?? null
  );
  const [htmlProfile, setHtmlProfile] = useState<"book" | "blog">(
    config.html_profile === "blog" ? "blog" : "book"
  );
  const [exportFontColors, setExportFontColors] = useState(
    Boolean(config.export_font_colors)
  );
  const [compileTargets, setCompileTargets] = useState<string[]>(
    config.compile_targets?.length
      ? [...config.compile_targets]
      : ["html", "docx", "epub"]
  );
  const [printSettings, setPrintSettings] = useState<PrintSettings>(() =>
    printFromConfig(config.print)
  );
  const [saving, setSaving] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [pickerKind, setPickerKind] = useState<
    "imprint" | "cover" | "ornament" | "default_header"
  >("imprint");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!active) return;
    setBookTitle(String(config.book_title || ""));
    setContentNote(String(config.content_note || ""));
    setDedication(String(config.dedication || ""));
    setCopyright(String(config.copyright || ""));
    setImprintName(String(config.imprint_name || ""));
    setIsbn(String(config.isbn || ""));
    setEdition(String(config.edition || ""));
    setPrinterLine(String(config.printer_line || ""));
    setImprintLogo((config.imprint_logo as string | null | undefined) ?? null);
    setCoverImage((config.cover_image as string | null | undefined) ?? null);
    setMajorBreakOrnament(
      (config.major_break_ornament as string | null | undefined) ?? null
    );
    setDefaultChapterHeader(
      (config.default_chapter_header_image as string | null | undefined) ?? null
    );
    setHtmlProfile(config.html_profile === "blog" ? "blog" : "book");
    setExportFontColors(Boolean(config.export_font_colors));
    setCompileTargets(
      config.compile_targets?.length
        ? [...config.compile_targets]
        : ["html", "docx", "epub"]
    );
    setPrintSettings(printFromConfig(config.print));
    setError(null);
  }, [active, config]);

  const toggleTarget = (target: string) => {
    setCompileTargets((prev) => {
      if (prev.includes(target)) {
        const next = prev.filter((t) => t !== target);
        return next.length ? next : prev;
      }
      return [...prev, target];
    });
  };

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      const res = await api.patchProjectConfig(projectSlug, {
        book_title: bookTitle,
        content_note: contentNote,
        dedication,
        copyright,
        imprint_name: imprintName,
        isbn,
        edition,
        printer_line: printerLine,
        imprint_logo: imprintLogo,
        cover_image: coverImage,
        major_break_ornament: majorBreakOrnament,
        default_chapter_header_image: defaultChapterHeader,
        html_profile: htmlProfile,
        export_font_colors: exportFontColors,
        compile_targets: compileTargets,
        print: printSettings,
      });
      onSaved(res.project);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <div className="flex h-full flex-col">
        <div className="min-h-0 flex-1 overflow-y-auto p-4">
          <p className="mb-3 text-sm text-ink-600">
            Fields used on HTML and EPUB title pages, dedication, and colophon.
            Trim size, bleed, interior color, and print layout feed the print
            PDF compile.
          </p>
          <div className="flex flex-col gap-3 text-sm">
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Trim size</span>
              <select
                className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                value={printSettings.trim_id}
                onChange={(e) =>
                  setPrintSettings((prev) => ({
                    ...prev,
                    trim_id: e.target.value as TrimId,
                  }))
                }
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
                {TRIM_HELP[printSettings.trim_id]}
              </span>
            </label>
            {printSettings.trim_id === "custom" && (
              <div className="grid grid-cols-[1fr_1fr_auto] gap-2">
                <label className="flex flex-col gap-1">
                  <span className="text-ink-700">Width</span>
                  <input
                    type="number"
                    min={0}
                    step="0.01"
                    className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                    value={printSettings.custom_width}
                    onChange={(e) =>
                      setPrintSettings((prev) => ({
                        ...prev,
                        custom_width: Number(e.target.value),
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
                    className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                    value={printSettings.custom_height}
                    onChange={(e) =>
                      setPrintSettings((prev) => ({
                        ...prev,
                        custom_height: Number(e.target.value),
                      }))
                    }
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-ink-700">Unit</span>
                  <select
                    className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                    value={printSettings.custom_unit}
                    onChange={(e) =>
                      setPrintSettings((prev) => ({
                        ...prev,
                        custom_unit: e.target.value === "mm" ? "mm" : "in",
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
                checked={printSettings.bleed}
                onChange={(e) =>
                  setPrintSettings((prev) => ({
                    ...prev,
                    bleed: e.target.checked,
                  }))
                }
              />
              <span className="text-ink-700">
                Interior bleed (0.125″ on top, bottom, and outside)
              </span>
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Interior color</span>
              <select
                className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                value={printSettings.interior}
                onChange={(e) =>
                  setPrintSettings((prev) => ({
                    ...prev,
                    interior: e.target.value === "color" ? "color" : "mono",
                  }))
                }
              >
                <option value="mono">Black & white</option>
                <option value="color">Color (CMYK)</option>
              </select>
              <span className="text-xs text-ink-500">
                Black & white interiors become 8-bit grey and use Noto Emoji.
                Color interiors convert images with the bundled 240% TAC
                profile and subset Noto Color Emoji. Black & white is the
                default.
              </span>
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Front-matter page numbers</span>
              <select
                className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                value={printSettings.front_matter_folios}
                onChange={(e) =>
                  setPrintSettings((prev) => ({
                    ...prev,
                    front_matter_folios:
                      e.target.value === "roman" ? "roman" : "none",
                  }))
                }
              >
                <option value="none">None</option>
                <option value="roman">Lowercase roman</option>
              </select>
              <span className="text-xs text-ink-500">
                Arabic 1 starts on the first chapter. Title, copyright,
                dedication, and content note stay unnumbered.
              </span>
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Page number placement</span>
              <select
                className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                value={printSettings.folio_placement}
                onChange={(e) =>
                  setPrintSettings((prev) => ({
                    ...prev,
                    folio_placement:
                      e.target.value === "upper-outer"
                        ? "upper-outer"
                        : "bottom-center",
                  }))
                }
              >
                <option value="bottom-center">Bottom center</option>
                <option value="upper-outer">Upper outer corners</option>
              </select>
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={printSettings.running_headers}
                onChange={(e) =>
                  setPrintSettings((prev) => ({
                    ...prev,
                    running_headers: e.target.checked,
                  }))
                }
              />
              <span className="text-ink-700">
                Running headers (title on left pages, author on right)
              </span>
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={printSettings.chapter_recto}
                onChange={(e) =>
                  setPrintSettings((prev) => ({
                    ...prev,
                    chapter_recto: e.target.checked,
                  }))
                }
              />
              <span className="text-ink-700">
                Start chapters, sections, and contents on a right-hand page
              </span>
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={printSettings.even_page_count}
                onChange={(e) =>
                  setPrintSettings((prev) => ({
                    ...prev,
                    even_page_count: e.target.checked,
                  }))
                }
              />
              <span className="text-ink-700">
                Pad to an even page count
              </span>
            </label>
            <label className="flex flex-col gap-1">
              <span className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={printSettings.scale_type_for_trim}
                  onChange={(e) =>
                    setPrintSettings((prev) => ({
                      ...prev,
                      scale_type_for_trim: e.target.checked,
                    }))
                  }
                />
                <span className="text-ink-700">Scale type for trim size</span>
              </span>
              <span className="text-xs text-ink-500">
                {printTypeScaleHint(
                  printSettings,
                  config.custom_styles?.paragraph?.normal?.attrs?.font_size_pt ||
                    12
                )}
              </span>
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Book title</span>
              <input
                className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                value={bookTitle}
                placeholder={config.title || "Project title"}
                onChange={(e) => setBookTitle(e.target.value)}
              />
              <span className="text-xs text-ink-500">
                Leave blank to use the project title ({config.title}).
              </span>
            </label>
            <div className="flex flex-col gap-1">
              <span className="text-ink-700">Cover image</span>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setPickerKind("cover");
                    setPickerOpen(true);
                  }}
                >
                  Choose…
                </Button>
                {coverImage ? (
                  <>
                    <span className="truncate text-xs text-ink-600">
                      {coverImage}
                    </span>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={() => setCoverImage(null)}
                    >
                      Clear
                    </Button>
                  </>
                ) : (
                  <span className="text-xs text-ink-500">None</span>
                )}
              </div>
            </div>
            <div className="flex flex-col gap-1">
              <span className="text-ink-700">Default chapter header image</span>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setPickerKind("default_header");
                    setPickerOpen(true);
                  }}
                >
                  Choose…
                </Button>
                {defaultChapterHeader ? (
                  <>
                    <span className="truncate text-xs text-ink-600">
                      {defaultChapterHeader}
                    </span>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={() => setDefaultChapterHeader(null)}
                    >
                      Clear
                    </Button>
                  </>
                ) : (
                  <span className="text-xs text-ink-500">None</span>
                )}
              </div>
              <span className="text-xs text-ink-500">
                Used when a chapter has no header image of its own.
              </span>
            </div>
            <div className="flex flex-col gap-1">
              <span className="text-ink-700">Major break ornament</span>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setPickerKind("ornament");
                    setPickerOpen(true);
                  }}
                >
                  Choose…
                </Button>
                {majorBreakOrnament ? (
                  <>
                    <span className="truncate text-xs text-ink-600">
                      {majorBreakOrnament}
                    </span>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={() => setMajorBreakOrnament(null)}
                    >
                      Use default
                    </Button>
                  </>
                ) : (
                  <span className="text-xs text-ink-500">
                    Default triple quill (~20px)
                  </span>
                )}
              </div>
              <span className="text-xs text-ink-500">
                Shown at binder major breaks in HTML/EPUB compile. Clear to
                restore the stock ornament.
              </span>
            </div>
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Content note</span>
              <textarea
                className="min-h-[4rem] rounded border border-ink-200 bg-paper px-2 py-1.5"
                value={contentNote}
                onChange={(e) => setContentNote(e.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Dedication</span>
              <textarea
                className="min-h-[3rem] rounded border border-ink-200 bg-paper px-2 py-1.5"
                value={dedication}
                onChange={(e) => setDedication(e.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Copyright holder</span>
              <input
                className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                value={copyright}
                placeholder="Name or entity"
                onChange={(e) => setCopyright(e.target.value)}
              />
              <span className="text-xs text-ink-500">
                Template renders © {"{year}"} {"{holder}"}.
              </span>
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Imprint name</span>
              <input
                className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                value={imprintName}
                onChange={(e) => setImprintName(e.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">ISBN</span>
              <input
                className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                value={isbn}
                placeholder="978-…"
                onChange={(e) => setIsbn(e.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Edition</span>
              <input
                className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                value={edition}
                placeholder="First edition"
                onChange={(e) => setEdition(e.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Printer line</span>
              <input
                className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                value={printerLine}
                placeholder="Printed in the United States of America"
                onChange={(e) => setPrinterLine(e.target.value)}
              />
            </label>
            <div className="flex flex-col gap-1">
              <span className="text-ink-700">Imprint logo</span>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setPickerKind("imprint");
                    setPickerOpen(true);
                  }}
                >
                  Choose…
                </Button>
                {imprintLogo ? (
                  <>
                    <span className="truncate text-xs text-ink-600">
                      {imprintLogo}
                    </span>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={() => setImprintLogo(null)}
                    >
                      Clear
                    </Button>
                  </>
                ) : (
                  <span className="text-xs text-ink-500">None</span>
                )}
              </div>
            </div>
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">HTML profile</span>
              <select
                className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                value={htmlProfile}
                onChange={(e) =>
                  setHtmlProfile(e.target.value === "blog" ? "blog" : "book")
                }
              >
                <option value="book">Book</option>
                <option value="blog">Blog (reserved)</option>
              </select>
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={exportFontColors}
                onChange={(e) => setExportFontColors(e.target.checked)}
              />
              <span className="text-ink-700">
                Include font colors in docx / epub
              </span>
            </label>
            <span className="text-xs text-ink-500">
              HTML compile always includes color CSS.
            </span>
            <fieldset className="flex flex-col gap-1">
              <legend className="text-ink-700">Compile targets</legend>
              <div className="flex flex-wrap gap-3">
                {COMPILE_TARGET_OPTIONS.map((t) => (
                  <label key={t} className="flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={compileTargets.includes(t)}
                      onChange={() => toggleTarget(t)}
                    />
                    <span className="uppercase">{t}</span>
                  </label>
                ))}
              </div>
            </fieldset>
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
      <AssetPicker
        open={pickerOpen}
        onOpenChange={setPickerOpen}
        projectSlug={projectSlug}
        onSelect={(img) => {
          if (pickerKind === "cover") {
            setCoverImage(img.path);
          } else if (pickerKind === "ornament") {
            setMajorBreakOrnament(img.path);
          } else if (pickerKind === "default_header") {
            setDefaultChapterHeader(img.path);
          } else {
            setImprintLogo(img.path);
          }
          setPickerOpen(false);
        }}
      />
    </>
  );
}
