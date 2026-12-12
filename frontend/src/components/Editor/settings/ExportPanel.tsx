import { useEffect, useState } from "react";
import { api } from "@/api/client";
import type { ProjectConfig } from "@/api/types";
import { Button } from "@/components/ui/button";
import { AssetPicker } from "../AssetPicker";

const COMPILE_TARGET_OPTIONS = ["html", "docx", "epub"] as const;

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
        imprint_logo: imprintLogo,
        cover_image: coverImage,
        major_break_ornament: majorBreakOrnament,
        default_chapter_header_image: defaultChapterHeader,
        html_profile: htmlProfile,
        export_font_colors: exportFontColors,
        compile_targets: compileTargets,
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
          </p>
          <div className="flex flex-col gap-3 text-sm">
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
