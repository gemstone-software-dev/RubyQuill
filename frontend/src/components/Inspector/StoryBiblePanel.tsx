import { useEffect, useMemo, useState } from "react";
import type {
  LoreCard,
  LoreCategory,
  LoreContextHit,
  LoreRelationship,
} from "@/api/types";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

type Filter = LoreCategory | "all" | "trash";

type Props = {
  cards: LoreCard[];
  trashed: LoreCard[];
  related: LoreContextHit[];
  readOnly: boolean;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onCreate: (category: LoreCategory, name?: string) => Promise<void>;
  onSave: (cardId: string, patch: Partial<LoreCard>) => Promise<void>;
  onDelete: (cardId: string) => Promise<void>;
  onRestore: (cardId: string) => Promise<void>;
  onRefreshRelated: () => void;
};

const emptyDraft = (category: LoreCategory = "character"): Partial<LoreCard> => ({
  category,
  name: "",
  aliases: [],
  role: "",
  include_in_glossary: true,
  glossary_blurb: "",
  attributes: {},
  relationships: [],
  description: "",
  backstory: "",
});

export function StoryBiblePanel({
  cards,
  trashed,
  related,
  readOnly,
  selectedId,
  onSelect,
  onCreate,
  onSave,
  onDelete,
  onRestore,
  onRefreshRelated,
}: Props) {
  const [filter, setFilter] = useState<Filter>("all");
  const [draft, setDraft] = useState<Partial<LoreCard>>(emptyDraft());
  const [aliasesText, setAliasesText] = useState("");
  const [attrsText, setAttrsText] = useState("");
  const [saving, setSaving] = useState(false);

  const visible = useMemo(() => {
    if (filter === "trash") return trashed;
    if (filter === "all") return cards;
    return cards.filter((c) => c.category === filter);
  }, [cards, trashed, filter]);

  const selected = useMemo(() => {
    const pool = filter === "trash" ? trashed : cards;
    return pool.find((c) => c.id === selectedId) ?? null;
  }, [cards, trashed, filter, selectedId]);

  useEffect(() => {
    if (!selected) {
      setDraft(emptyDraft(filter === "trash" || filter === "all" ? "character" : filter));
      setAliasesText("");
      setAttrsText("");
      return;
    }
    setDraft({ ...selected });
    setAliasesText((selected.aliases ?? []).join(", "));
    setAttrsText(
      Object.entries(selected.attributes ?? {})
        .map(([k, v]) => `${k}=${v}`)
        .join("\n")
    );
  }, [selected, filter]);

  const parseAttrs = (text: string): Record<string, string> => {
    const out: Record<string, string> = {};
    for (const line of text.split("\n")) {
      const trimmed = line.trim();
      if (!trimmed) continue;
      const eq = trimmed.indexOf("=");
      if (eq <= 0) continue;
      out[trimmed.slice(0, eq).trim()] = trimmed.slice(eq + 1).trim();
    }
    return out;
  };

  const save = async () => {
    if (!selected || readOnly || filter === "trash") return;
    setSaving(true);
    try {
      await onSave(selected.id, {
        category: (draft.category as LoreCategory) ?? selected.category,
        name: String(draft.name ?? selected.name),
        aliases: aliasesText
          .split(",")
          .map((a) => a.trim())
          .filter(Boolean),
        role: String(draft.role ?? ""),
        include_in_glossary: Boolean(draft.include_in_glossary),
        glossary_blurb: String(draft.glossary_blurb ?? ""),
        attributes: parseAttrs(attrsText),
        relationships: (draft.relationships as LoreRelationship[]) ?? [],
        description: String(draft.description ?? ""),
        backstory: String(draft.backstory ?? ""),
      });
    } finally {
      setSaving(false);
    }
  };

  const addRelationship = () => {
    const target = window.prompt("Target card id");
    if (!target?.trim()) return;
    const relation = window.prompt("Relation", "related to") ?? "related to";
    setDraft((d) => ({
      ...d,
      relationships: [
        ...(d.relationships ?? []),
        { target_id: target.trim(), relation },
      ],
    }));
  };

  return (
    <div className="space-y-3 p-3">
      <div className="flex items-center justify-between gap-2">
        <p className="font-display text-lg text-ink-900">Story Bible</p>
        <Button
          size="sm"
          variant="secondary"
          disabled={readOnly}
          onClick={() => {
            const cat =
              filter === "location" || filter === "lore" || filter === "character"
                ? filter
                : "character";
            const name = window.prompt("Card name", "New card");
            if (!name?.trim()) return;
            void onCreate(cat, name.trim());
          }}
        >
          Add card
        </Button>
      </div>

      <div className="flex flex-wrap gap-1">
        {(
          [
            ["all", "All"],
            ["character", "Characters"],
            ["location", "Locations"],
            ["lore", "Lore"],
            ["trash", "Trash"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => {
              setFilter(id);
              onSelect(null);
            }}
            className={cn(
              "rounded-md px-2 py-0.5 text-[11px] font-medium",
              filter === id
                ? "bg-ink-800 text-paper"
                : "text-ink-600 hover:bg-ink-100"
            )}
          >
            {label}
          </button>
        ))}
      </div>

      {related.length > 0 && filter !== "trash" && (
        <div className="space-y-1 rounded-md border border-ink-200 bg-paper p-2">
          <div className="flex items-center justify-between">
            <p className="text-xs font-semibold uppercase tracking-wide text-ink-500">
              Related
            </p>
            <button
              type="button"
              className="text-[11px] text-ink-500 hover:text-ink-800"
              onClick={onRefreshRelated}
            >
              Refresh
            </button>
          </div>
          <ul className="space-y-0.5">
            {related.map((hit) => (
              <li key={`${hit.card.id}-${hit.depth}`}>
                <button
                  type="button"
                  className="flex w-full items-center justify-between rounded px-1.5 py-1 text-left text-xs hover:bg-ink-100"
                  onClick={() => {
                    setFilter(
                      hit.card.category === "character" ||
                        hit.card.category === "location" ||
                        hit.card.category === "lore"
                        ? hit.card.category
                        : "all"
                    );
                    onSelect(hit.card.id);
                  }}
                >
                  <span className="truncate font-medium text-ink-800">
                    {hit.card.name}
                  </span>
                  <span className="shrink-0 text-ink-400">d{hit.depth}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      <ul className="max-h-40 space-y-0.5 overflow-y-auto rounded-md border border-ink-200 bg-paper p-1">
        {visible.length === 0 ? (
          <li className="px-2 py-3 text-center text-xs text-ink-500">
            No cards yet.
          </li>
        ) : (
          visible.map((card) => (
            <li key={card.id}>
              <button
                type="button"
                onClick={() => onSelect(card.id)}
                className={cn(
                  "flex w-full flex-col rounded px-2 py-1.5 text-left text-sm",
                  selectedId === card.id
                    ? "bg-ink-800 text-paper"
                    : "text-ink-800 hover:bg-ink-100"
                )}
              >
                <span className="truncate font-medium">{card.name}</span>
                <span
                  className={cn(
                    "text-[11px]",
                    selectedId === card.id ? "text-paper/70" : "text-ink-500"
                  )}
                >
                  {card.category}
                  {card.role ? ` · ${card.role}` : ""}
                </span>
              </button>
            </li>
          ))
        )}
      </ul>

      {selected && (
        <div className="space-y-2 border-t border-ink-200 pt-3">
          <Field
            label="Name"
            value={String(draft.name ?? "")}
            disabled={readOnly || filter === "trash"}
            onChange={(v) => setDraft((d) => ({ ...d, name: v }))}
          />
          <label className="block space-y-1">
            <span className="text-xs font-medium text-ink-500">Category</span>
            <select
              className="w-full rounded-md border border-ink-200 bg-paper px-2 py-1.5 text-sm disabled:opacity-60"
              value={String(draft.category ?? "character")}
              disabled={readOnly || filter === "trash"}
              onChange={(e) =>
                setDraft((d) => ({
                  ...d,
                  category: e.target.value as LoreCategory,
                }))
              }
            >
              <option value="character">character</option>
              <option value="location">location</option>
              <option value="lore">lore</option>
            </select>
          </label>
          <Field
            label="Aliases (comma-separated)"
            value={aliasesText}
            disabled={readOnly || filter === "trash"}
            onChange={setAliasesText}
          />
          <Field
            label="Role"
            value={String(draft.role ?? "")}
            disabled={readOnly || filter === "trash"}
            onChange={(v) => setDraft((d) => ({ ...d, role: v }))}
          />
          <Field
            label="Glossary blurb"
            value={String(draft.glossary_blurb ?? "")}
            disabled={readOnly || filter === "trash"}
            onChange={(v) => setDraft((d) => ({ ...d, glossary_blurb: v }))}
          />
          <label className="flex items-center gap-2 text-xs text-ink-700">
            <input
              type="checkbox"
              checked={Boolean(draft.include_in_glossary)}
              disabled={readOnly || filter === "trash"}
              onChange={(e) =>
                setDraft((d) => ({
                  ...d,
                  include_in_glossary: e.target.checked,
                }))
              }
            />
            Include in glossary
          </label>
          <label className="block space-y-1">
            <span className="text-xs font-medium text-ink-500">
              Attributes (key=value per line)
            </span>
            <textarea
              className="min-h-[4rem] w-full rounded-md border border-ink-200 bg-paper px-2 py-1.5 text-sm disabled:opacity-60"
              value={attrsText}
              disabled={readOnly || filter === "trash"}
              onChange={(e) => setAttrsText(e.target.value)}
            />
          </label>
          <div className="space-y-1">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-ink-500">
                Relationships
              </span>
              <button
                type="button"
                className="text-[11px] text-ink-600 hover:text-ink-900 disabled:opacity-40"
                disabled={readOnly || filter === "trash"}
                onClick={addRelationship}
              >
                Add
              </button>
            </div>
            <ul className="space-y-1 text-xs text-ink-700">
              {(draft.relationships ?? []).map((rel, idx) => {
                const target =
                  cards.find((c) => c.id === rel.target_id)?.name ??
                  rel.target_id;
                return (
                  <li
                    key={`${rel.target_id}-${idx}`}
                    className="flex items-center justify-between gap-2 rounded bg-paper px-2 py-1"
                  >
                    <span className="truncate">
                      {rel.relation} → {target}
                    </span>
                    <button
                      type="button"
                      className="text-ink-400 hover:text-ink-800 disabled:opacity-40"
                      disabled={readOnly || filter === "trash"}
                      onClick={() =>
                        setDraft((d) => ({
                          ...d,
                          relationships: (d.relationships ?? []).filter(
                            (_, i) => i !== idx
                          ),
                        }))
                      }
                    >
                      ×
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
          <label className="block space-y-1">
            <span className="text-xs font-medium text-ink-500">Description</span>
            <textarea
              className="min-h-[5rem] w-full rounded-md border border-ink-200 bg-paper px-2 py-1.5 text-sm disabled:opacity-60"
              value={String(draft.description ?? "")}
              disabled={readOnly || filter === "trash"}
              onChange={(e) =>
                setDraft((d) => ({ ...d, description: e.target.value }))
              }
            />
          </label>
          <label className="block space-y-1">
            <span className="text-xs font-medium text-ink-500">Backstory</span>
            <textarea
              className="min-h-[5rem] w-full rounded-md border border-ink-200 bg-paper px-2 py-1.5 text-sm disabled:opacity-60"
              value={String(draft.backstory ?? "")}
              disabled={readOnly || filter === "trash"}
              onChange={(e) =>
                setDraft((d) => ({ ...d, backstory: e.target.value }))
              }
            />
          </label>
          <div className="flex flex-wrap gap-2">
            {filter === "trash" ? (
              <Button
                size="sm"
                disabled={readOnly}
                onClick={() => void onRestore(selected.id)}
              >
                Restore
              </Button>
            ) : (
              <>
                <Button
                  size="sm"
                  disabled={readOnly || saving}
                  onClick={() => void save()}
                >
                  {saving ? "Saving…" : "Save card"}
                </Button>
                <Button
                  size="sm"
                  variant="danger"
                  disabled={readOnly}
                  onClick={() => {
                    if (window.confirm(`Delete “${selected.name}”?`)) {
                      void onDelete(selected.id);
                    }
                  }}
                >
                  Delete
                </Button>
              </>
            )}
          </div>
        </div>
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
