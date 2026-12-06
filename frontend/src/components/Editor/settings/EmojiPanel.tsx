import { useEffect, useMemo, useState } from "react";
import { api } from "@/api/client";
import type { ProjectConfig, ProjectFont } from "@/api/types";
import {
  DEFAULT_EMOJI_EXPORT,
  DEFAULT_EMOJI_FONT_COLOR,
  DEFAULT_EMOJI_FONT_MONO,
  EMOJI_FONTS,
  type EmojiExportMode,
} from "@/fonts/core";
import { Button } from "@/components/ui/button";

type Props = {
  active: boolean;
  projectSlug: string;
  config: ProjectConfig;
  projectFonts: ProjectFont[];
  onSaved: (config: ProjectConfig) => void;
};

export function EmojiPanel({
  active,
  projectSlug,
  config,
  projectFonts,
  onSaved,
}: Props) {
  const [emojiColor, setEmojiColor] = useState(
    String(config.emoji_font_color || DEFAULT_EMOJI_FONT_COLOR)
  );
  const [emojiMono, setEmojiMono] = useState(
    String(config.emoji_font_mono || DEFAULT_EMOJI_FONT_MONO)
  );
  const [emojiExport, setEmojiExport] = useState<EmojiExportMode>(
    config.emoji_export === "color" || config.emoji_export === "mono"
      ? config.emoji_export
      : DEFAULT_EMOJI_EXPORT
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!active) return;
    setEmojiColor(String(config.emoji_font_color || DEFAULT_EMOJI_FONT_COLOR));
    setEmojiMono(String(config.emoji_font_mono || DEFAULT_EMOJI_FONT_MONO));
    setEmojiExport(
      config.emoji_export === "color" || config.emoji_export === "mono"
        ? config.emoji_export
        : DEFAULT_EMOJI_EXPORT
    );
    setError(null);
  }, [active, config]);

  const colorOptions = useMemo(() => {
    const set = new Set<string>(
      EMOJI_FONTS.filter((f) => f.role === "emoji_color").map((f) => f.family)
    );
    projectFonts.forEach((f) => set.add(f.family));
    set.add(emojiColor);
    return [...set].sort((a, b) => a.localeCompare(b));
  }, [projectFonts, emojiColor]);

  const monoOptions = useMemo(() => {
    const set = new Set<string>(
      EMOJI_FONTS.filter((f) => f.role === "emoji_mono").map((f) => f.family)
    );
    projectFonts.forEach((f) => set.add(f.family));
    set.add(emojiMono);
    return [...set].sort((a, b) => a.localeCompare(b));
  }, [projectFonts, emojiMono]);

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      const res = await api.patchProjectConfig(projectSlug, {
        emoji_font_color: emojiColor,
        emoji_font_mono: emojiMono,
        emoji_export: emojiExport,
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
          <p className="text-ink-600">
            Emoji are content glyphs, not manuscript styles. The editor always
            uses the color emoji font as a stack fallback; mono is for B&amp;W /
            print-oriented export.
          </p>
          <label className="flex flex-col gap-1">
            <span className="text-ink-700">Color emoji font</span>
            <select
              className="rounded border border-ink-200 bg-paper px-2 py-1.5"
              value={emojiColor}
              onChange={(e) => setEmojiColor(e.target.value)}
            >
              {colorOptions.map((family) => (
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
              className="rounded border border-ink-200 bg-paper px-2 py-1.5"
              value={emojiMono}
              onChange={(e) => setEmojiMono(e.target.value)}
            >
              {monoOptions.map((family) => (
                <option key={family} value={family}>
                  {family}
                </option>
              ))}
            </select>
            <span className="text-xs text-ink-500">
              Fallback for B&amp;W / print and when color glyphs are unavailable.
            </span>
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-ink-700">Export emoji</span>
            <select
              className="rounded border border-ink-200 bg-paper px-2 py-1.5"
              value={emojiExport}
              onChange={(e) =>
                setEmojiExport(e.target.value as EmojiExportMode)
              }
            >
              <option value="auto">Auto (color for HTML)</option>
              <option value="color">Color</option>
              <option value="mono">Mono</option>
            </select>
            <span className="text-xs text-ink-500">
              HTML embed subsets COLRv1 to emoji used in the book when color is
              selected.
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
