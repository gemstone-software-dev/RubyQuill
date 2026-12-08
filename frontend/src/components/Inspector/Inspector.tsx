import { useEffect, useState } from "react";
import type {
  LoreCard,
  LoreCategory,
  LoreContextHit,
  SceneMeta,
} from "@/api/types";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { cn } from "@/lib/utils";
import { StoryBiblePanel } from "./StoryBiblePanel";

type Props = {
  meta: SceneMeta | null;
  readOnly: boolean;
  onSaveMeta: (patch: Partial<SceneMeta>) => Promise<void>;
  loreCards: LoreCard[];
  loreTrashed: LoreCard[];
  loreRelated: LoreContextHit[];
  selectedLoreId: string | null;
  onSelectLore: (id: string | null) => void;
  onCreateLore: (category: LoreCategory, name?: string) => Promise<void>;
  onSaveLore: (cardId: string, patch: Partial<LoreCard>) => Promise<void>;
  onDeleteLore: (cardId: string) => Promise<void>;
  onRestoreLore: (cardId: string) => Promise<void>;
  onRefreshRelated: () => void;
};

export function Inspector({
  meta,
  readOnly,
  onSaveMeta,
  loreCards,
  loreTrashed,
  loreRelated,
  selectedLoreId,
  onSelectLore,
  onCreateLore,
  onSaveLore,
  onDeleteLore,
  onRestoreLore,
  onRefreshRelated,
}: Props) {
  const [tab, setTab] = useState<"scene" | "bible">("scene");
  const [sceneSubtab, setSceneSubtab] = useState<"meta" | "summary">("meta");
  const [draft, setDraft] = useState<Partial<SceneMeta>>({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!meta) {
      setDraft({});
      return;
    }
    setDraft({
      title: meta.title,
      status: meta.status,
      pov: meta.pov ?? "",
      setting: meta.setting ?? "",
      notes: meta.notes ?? "",
      summary: meta.summary ?? "",
    });
  }, [meta]);

  const save = async () => {
    if (!meta || readOnly) return;
    setSaving(true);
    try {
      await onSaveMeta({
        title: String(draft.title ?? meta.title),
        status: String(draft.status ?? meta.status),
        pov: (draft.pov as string) || null,
        setting: (draft.setting as string) || null,
        notes: String(draft.notes ?? ""),
        summary: String(draft.summary ?? ""),
      });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="flex h-full flex-col bg-ink-50">
      <div className="flex gap-1 border-b border-ink-200 px-2 py-2">
        {(
          [
            ["scene", "Scene"],
            ["bible", "Story Bible"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id)}
            className={cn(
              "rounded-md px-2.5 py-1 text-xs font-medium",
              tab === id
                ? "bg-ink-800 text-paper"
                : "text-ink-600 hover:bg-ink-100"
            )}
          >
            {label}
          </button>
        ))}
      </div>
      {tab === "scene" ? (
        <div className="flex min-h-0 flex-1 flex-col">
          <div className="flex gap-1 border-b border-ink-200 px-2 py-2">
            {(
              [
                ["meta", "Meta"],
                ["summary", "Summary"],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => setSceneSubtab(id)}
                className={cn(
                  "rounded-md px-2.5 py-1 text-xs font-medium",
                  sceneSubtab === id
                    ? "bg-ink-800 text-paper"
                    : "text-ink-600 hover:bg-ink-100"
                )}
              >
                {label}
              </button>
            ))}
          </div>
          <ScrollArea className="flex-1">
            <div className="space-y-3 p-3">
              {!meta ? (
                <p className="text-sm text-ink-500">Select a scene.</p>
              ) : sceneSubtab === "meta" ? (
                <>
                  <Field
                    label="Title"
                    value={String(draft.title ?? "")}
                    disabled={readOnly}
                    onChange={(v) => setDraft((d) => ({ ...d, title: v }))}
                  />
                  <Field
                    label="Status"
                    value={String(draft.status ?? "")}
                    disabled={readOnly}
                    onChange={(v) => setDraft((d) => ({ ...d, status: v }))}
                  />
                  <Field
                    label="POV"
                    value={String(draft.pov ?? "")}
                    disabled={readOnly}
                    onChange={(v) => setDraft((d) => ({ ...d, pov: v }))}
                  />
                  <Field
                    label="Setting"
                    value={String(draft.setting ?? "")}
                    disabled={readOnly}
                    onChange={(v) => setDraft((d) => ({ ...d, setting: v }))}
                  />
                  <label className="block space-y-1">
                    <span className="text-xs font-medium text-ink-500">
                      Notes
                    </span>
                    <textarea
                      className="min-h-[6rem] w-full rounded-md border border-ink-200 bg-paper px-2 py-1.5 text-sm text-ink-900 outline-none focus:ring-2 focus:ring-ink-300"
                      value={String(draft.notes ?? "")}
                      disabled={readOnly}
                      onChange={(e) =>
                        setDraft((d) => ({ ...d, notes: e.target.value }))
                      }
                    />
                  </label>
                </>
              ) : (
                <label className="block space-y-1">
                  <span className="text-xs font-medium text-ink-500">
                    Summary
                  </span>
                  <textarea
                    className="min-h-[12rem] w-full rounded-md border border-ink-200 bg-paper px-2 py-1.5 text-sm text-ink-900 outline-none focus:ring-2 focus:ring-ink-300"
                    value={String(draft.summary ?? "")}
                    disabled={readOnly}
                    onChange={(e) =>
                      setDraft((d) => ({ ...d, summary: e.target.value }))
                    }
                  />
                </label>
              )}
            </div>
          </ScrollArea>
          {meta ? (
            <div className="border-t border-ink-200 px-3 py-2">
              <Button
                size="sm"
                disabled={readOnly || saving}
                onClick={() => void save()}
              >
                {saving ? "Saving…" : "Save metadata"}
              </Button>
            </div>
          ) : null}
        </div>
      ) : (
        <ScrollArea className="flex-1">
          <StoryBiblePanel
            cards={loreCards}
            trashed={loreTrashed}
            related={loreRelated}
            readOnly={readOnly}
            selectedId={selectedLoreId}
            onSelect={onSelectLore}
            onCreate={onCreateLore}
            onSave={onSaveLore}
            onDelete={onDeleteLore}
            onRestore={onRestoreLore}
            onRefreshRelated={onRefreshRelated}
          />
        </ScrollArea>
      )}
    </div>
  );
}

function Field({
  label,
  value,
  disabled,
  onChange,
}: {
  label: string;
  value: string;
  disabled?: boolean;
  onChange: (v: string) => void;
}) {
  return (
    <label className="block space-y-1">
      <span className="text-xs font-medium text-ink-500">{label}</span>
      <input
        className="w-full rounded-md border border-ink-200 bg-paper px-2 py-1.5 text-sm text-ink-900 outline-none focus:ring-2 focus:ring-ink-300 disabled:opacity-60"
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  );
}
