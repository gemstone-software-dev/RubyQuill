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

  useEffect(() => {
    if (active) {
      setFonts([...projectFonts]);
      setFontQuery("");
      setFontHits([]);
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
          available.
        </p>
        <p className="mb-2 font-medium text-ink-800">Project fonts</p>
        <ul className="mb-3 space-y-1 text-xs text-ink-600">
          {fonts.map((f) => (
            <li key={f.id} className="flex items-center justify-between gap-2">
              <span>{f.family}</span>
              <button
                type="button"
                className="shrink-0 text-quill-600"
                disabled={fontBusy}
                onClick={() => {
                  setFontBusy(true);
                  void api
                    .deleteProjectFont(projectSlug, f.id)
                    .then((res) => applyFonts(res.project_fonts))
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
                void api
                  .searchGoogleFonts(fontQuery)
                  .then((res) => setFontHits(res.results))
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
              void api
                .searchGoogleFonts(fontQuery)
                .then((res) => setFontHits(res.results))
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
                  void api
                    .addGoogleFont(projectSlug, h.family)
                    .then((res) => {
                      applyFonts(res.project_fonts);
                      setFontHits([]);
                      setFontQuery("");
                    })
                    .finally(() => setFontBusy(false));
                }}
              >
                Add {h.family}
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
