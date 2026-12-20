import { useEffect, useState } from "react";
import { api } from "@/api/client";
import type { FootnoteMarkerStyle, ProjectConfig } from "@/api/types";
import { Button } from "@/components/ui/button";

type Props = {
  active: boolean;
  projectSlug: string;
  config: ProjectConfig;
  onSaved: (config: ProjectConfig) => void;
};

export function FootnotesPanel({
  active,
  projectSlug,
  config,
  onSaved,
}: Props) {
  const [markerStyle, setMarkerStyle] = useState<FootnoteMarkerStyle>(
    config.footnote_marker_style === "symbol" ||
      config.footnote_marker_style === "id"
      ? config.footnote_marker_style
      : "ordinal"
  );
  const [placement, setPlacement] = useState(
    String(config.footnote_placement || "bottom-of-page")
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!active) return;
    setMarkerStyle(
      config.footnote_marker_style === "symbol" ||
        config.footnote_marker_style === "id"
        ? config.footnote_marker_style
        : "ordinal"
    );
    setPlacement(String(config.footnote_placement || "bottom-of-page"));
    setError(null);
  }, [active, config]);

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      const res = await api.patchProjectConfig(projectSlug, {
        footnote_marker_style: markerStyle,
        footnote_placement: placement,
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
          <label className="flex flex-col gap-1">
            <span className="text-ink-700">Marker style</span>
            <select
              className="rounded border border-ink-200 bg-paper px-2 py-1.5"
              value={markerStyle}
              onChange={(e) =>
                setMarkerStyle(e.target.value as FootnoteMarkerStyle)
              }
            >
              <option value="ordinal">Ordinal (1, 2, 3…)</option>
              <option value="symbol">Symbol (*, †, ‡…)</option>
              <option value="id">Id (as entered)</option>
            </select>
            <span className="text-xs text-ink-500">
              Used in the editor and at compile time.
            </span>
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-ink-700">Placement</span>
            <select
              className="rounded border border-ink-200 bg-paper px-2 py-1.5"
              value={placement}
              onChange={(e) => setPlacement(e.target.value)}
            >
              <option value="bottom-of-page">Bottom of page</option>
              <option value="end-of-chapter">End of chapter</option>
            </select>
            <span className="text-xs text-ink-500">
              Print PDF uses this placement. New projects default to the
              bottom of the page. HTML and EPUB still gather notes with the
              chapter.
            </span>
          </label>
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
