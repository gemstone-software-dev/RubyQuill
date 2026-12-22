import { useEffect, useState } from "react";
import { api } from "@/api/client";
import type { ProjectFont } from "@/api/types";
import { Button } from "@/components/ui/button";

type Props = {
  active: boolean;
  projectSlug: string;
  projectFonts: ProjectFont[];
  onFontsChange: (fonts: ProjectFont[]) => void;
};

function licenseLabel(font: ProjectFont): string {
  const lic = font.license || "unknown";
  if (font.source === "upload") {
    return `${lic} · uploaded`;
  }
  return lic;
}

export function FontsPanel({
  active,
  projectSlug,
  projectFonts,
  onFontsChange,
}: Props) {
  const [fonts, setFonts] = useState<ProjectFont[]>(projectFonts);
  const [fontQuery, setFontQuery] = useState("");
  const [fontHits, setFontHits] = useState<{ family: string }[]>([]);
  const [fontBusy, setFontBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [uploadFamily, setUploadFamily] = useState("");
  const [uploadFiles, setUploadFiles] = useState<FileList | null>(null);
  const [uploadLicenseFile, setUploadLicenseFile] = useState<File | null>(null);
  const [licenseAck, setLicenseAck] = useState(false);

  useEffect(() => {
    if (active) {
      setFonts([...projectFonts]);
      setFontQuery("");
      setFontHits([]);
      setError(null);
    }
  }, [active, projectFonts]);

  const applyFonts = (next: ProjectFont[]) => {
    setFonts(next);
    onFontsChange(next);
  };

  return (
    <div className="flex h-full flex-col text-sm">
      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        <p className="mb-3 text-ink-600">
          Add Google Fonts for use in manuscript styles. Core fonts are always
          available. Google Fonts are identified as OFL, Apache-2.0, or UFL;
          HTML and EPUB exports include each needed license text once.
        </p>
        {error && (
          <p className="mb-3 rounded border border-red-200 bg-red-50 px-2 py-1 text-xs text-red-800">
            {error}
          </p>
        )}
        <p className="mb-2 font-medium text-ink-800">Project fonts</p>
        <ul className="mb-3 space-y-1 text-xs text-ink-600">
          {fonts.map((f) => (
            <li key={f.id} className="flex items-center justify-between gap-2">
              <span>
                {f.family}
                <span className="ml-2 text-ink-400">({licenseLabel(f)})</span>
              </span>
              <button
                type="button"
                className="shrink-0 text-quill-600"
                disabled={fontBusy}
                onClick={() => {
                  setFontBusy(true);
                  setError(null);
                  void api
                    .deleteProjectFont(projectSlug, f.id)
                    .then((res) => applyFonts(res.project_fonts))
                    .catch((err: unknown) =>
                      setError(
                        err instanceof Error ? err.message : String(err)
                      )
                    )
                    .finally(() => setFontBusy(false));
                }}
              >
                Remove
              </button>
            </li>
          ))}
          {fonts.length === 0 && <li>None added yet</li>}
        </ul>
        <div className="flex gap-2">
          <input
            className="flex-1 rounded border border-ink-200 px-2 py-1"
            placeholder="Search Google Fonts…"
            value={fontQuery}
            onChange={(e) => setFontQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                setFontBusy(true);
                setError(null);
                void api
                  .searchGoogleFonts(fontQuery)
                  .then((res) => setFontHits(res.results))
                  .catch((err: unknown) =>
                    setError(err instanceof Error ? err.message : String(err))
                  )
                  .finally(() => setFontBusy(false));
              }
            }}
          />
          <Button
            size="sm"
            variant="secondary"
            disabled={fontBusy}
            onClick={() => {
              setFontBusy(true);
              setError(null);
              void api
                .searchGoogleFonts(fontQuery)
                .then((res) => setFontHits(res.results))
                .catch((err: unknown) =>
                  setError(err instanceof Error ? err.message : String(err))
                )
                .finally(() => setFontBusy(false));
            }}
          >
            Search
          </Button>
        </div>
        <ul className="mt-2 max-h-48 overflow-y-auto text-sm">
          {fontHits.map((h) => (
            <li key={h.family}>
              <button
                type="button"
                className="w-full rounded px-2 py-1 text-left hover:bg-ink-50"
                disabled={fontBusy}
                onClick={() => {
                  setFontBusy(true);
                  setError(null);
                  void api
                    .addGoogleFont(projectSlug, h.family)
                    .then((res) => {
                      applyFonts(res.project_fonts);
                      setFontHits([]);
                      setFontQuery("");
                    })
                    .catch((err: unknown) =>
                      setError(
                        err instanceof Error ? err.message : String(err)
                      )
                    )
                    .finally(() => setFontBusy(false));
                }}
              >
                Add {h.family}
              </button>
            </li>
          ))}
        </ul>

        <div className="mt-6 border-t border-ink-100 pt-4">
          <p className="mb-2 font-medium text-ink-800">Upload font</p>
          <p className="mb-3 text-xs text-ink-600">
            Bring-your-own fonts are an advanced escape hatch. Many commercial
            and system fonts forbid embedding or modification for ebook, print,
            or web distribution. Prefer Google Fonts or other clearly
            redistributable OFL / Apache-2 / UFL faces. You are responsible for
            confirming the license for every target you publish.
          </p>
          <label className="mb-2 block text-xs text-ink-700">
            Family name
            <input
              className="mt-1 w-full rounded border border-ink-200 px-2 py-1 text-sm"
              value={uploadFamily}
              onChange={(e) => setUploadFamily(e.target.value)}
              placeholder="My Custom Face"
            />
          </label>
          <label className="mb-2 block text-xs text-ink-700">
            Font files (ttf, otf, woff, woff2)
            <input
              className="mt-1 block w-full text-sm"
              type="file"
              accept=".ttf,.otf,.woff,.woff2,font/ttf,font/otf,font/woff,font/woff2"
              multiple
              onChange={(e) => setUploadFiles(e.target.files)}
            />
          </label>
          <label className="mb-2 block text-xs text-ink-700">
            License file (optional, used to detect OFL / Apache-2 / UFL)
            <input
              className="mt-1 block w-full text-sm"
              type="file"
              accept=".txt,.md,text/plain"
              onChange={(e) =>
                setUploadLicenseFile(e.target.files?.[0] ?? null)
              }
            />
          </label>
          <label className="mb-3 flex items-start gap-2 text-xs text-ink-700">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={licenseAck}
              onChange={(e) => setLicenseAck(e.target.checked)}
            />
            <span>
              I confirm I have the rights to embed and redistribute this font
              for manuscript, ebook, print, and web exports from this project.
            </span>
          </label>
          <Button
            size="sm"
            disabled={
              fontBusy ||
              !licenseAck ||
              !uploadFamily.trim() ||
              !uploadFiles ||
              uploadFiles.length === 0
            }
            onClick={() => {
              if (!uploadFiles || uploadFiles.length === 0) return;
              setFontBusy(true);
              setError(null);
              void api
                .uploadProjectFont(projectSlug, {
                  family: uploadFamily.trim(),
                  licenseAck,
                  fonts: Array.from(uploadFiles),
                  licenseFile: uploadLicenseFile,
                })
                .then((res) => {
                  applyFonts(res.project_fonts);
                  setUploadFamily("");
                  setUploadFiles(null);
                  setUploadLicenseFile(null);
                  setLicenseAck(false);
                })
                .catch((err: unknown) =>
                  setError(err instanceof Error ? err.message : String(err))
                )
                .finally(() => setFontBusy(false));
            }}
          >
            Upload
          </Button>
        </div>
      </div>
    </div>
  );
}
