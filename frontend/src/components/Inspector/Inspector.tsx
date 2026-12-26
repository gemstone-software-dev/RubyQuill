import { useEffect, useState } from "react";
import type {
  LoreCard,
  LoreCategory,
  LoreContextHit,
  SceneMeta,
} from "@/api/types";
import { encodeSlug } from "@/api/client";
import type { AssetImage } from "@/api/types";
import { AssetPicker } from "@/components/Editor/AssetPicker";
import { imageDisplayUrl, imageNameFromRef } from "@/lib/imageDisplay";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { cn } from "@/lib/utils";
import { StoryBiblePanel } from "./StoryBiblePanel";

export type FolderMetaDraft = {
  title: string;
  subtitle: string;
  epigraph_quote: string;
  epigraph_attribution: string;
  header_image: string | null;
};

export type FolderFocus = {
  kind: "section" | "chapter";
  id: string;
  folderRelpath: string;
  title: string;
  meta: Record<string, unknown>;
};

type Props = {
  meta: SceneMeta | null;
  folderFocus: FolderFocus | null;
  /** Chapter Edit keeps Scene (caret) and adds a Chapter tab for the open folder. */
  chapterEdit?: boolean;
  projectSlug: string;
  defaultChapterHeaderImage?: string | null;
  assetImages?: AssetImage[];
  readOnly: boolean;
  onSaveMeta: (patch: Partial<SceneMeta>) => Promise<void>;
  onSaveFolderMeta: (
    folderRelpath: string,
    patch: {
      title?: string;
      subtitle?: string | null;
      clear_subtitle?: boolean;
      epigraph_quote?: string | null;
      clear_epigraph_quote?: boolean;
      epigraph_attribution?: string | null;
      clear_epigraph_attribution?: boolean;
      header_image?: string | null;
      clear_header_image?: boolean;
    }
  ) => Promise<void>;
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
  anchors?: { slug: string }[];
  onJumpAnchor?: (slug: string) => void;
};

function metaStr(meta: Record<string, unknown>, key: string): string {
  const v = meta[key];
  return typeof v === "string" ? v : "";
}

function metaImage(meta: Record<string, unknown>, key: string): string | null {
  const v = meta[key];
  if (typeof v === "string" && v.trim()) return v.trim();
  return null;
}

export function Inspector({
  meta,
  folderFocus,
  chapterEdit = false,
  projectSlug,
  defaultChapterHeaderImage = null,
  assetImages = [],
  readOnly,
  onSaveMeta,
  onSaveFolderMeta,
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
  anchors = [],
  onJumpAnchor,
}: Props) {
  const folderKind = folderFocus?.kind ?? null;
  const dualChapterEdit = Boolean(chapterEdit && folderKind === "chapter");
  const primaryTab = dualChapterEdit ? "scene" : (folderKind ?? "scene");
  const [tab, setTab] = useState<"scene" | "chapter" | "section" | "bible">(
    primaryTab
  );
  const [sceneSubtab, setSceneSubtab] = useState<"meta" | "summary">("meta");
  const [draft, setDraft] = useState<Partial<SceneMeta>>({});
  const [folderDraft, setFolderDraft] = useState<FolderMetaDraft>({
    title: "",
    subtitle: "",
    epigraph_quote: "",
    epigraph_attribution: "",
    header_image: null,
  });
  const [saving, setSaving] = useState(false);
  const [headerPickerOpen, setHeaderPickerOpen] = useState(false);

  useEffect(() => {
    if (dualChapterEdit) {
      setTab("scene");
      return;
    }
    if (folderKind) {
      setTab(folderKind);
      return;
    }
    setTab((prev) => (prev === "chapter" || prev === "section" ? "scene" : prev));
  }, [dualChapterEdit, folderKind]);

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

  useEffect(() => {
    if (!folderFocus) {
      setFolderDraft({
        title: "",
        subtitle: "",
        epigraph_quote: "",
        epigraph_attribution: "",
        header_image: null,
      });
      return;
    }
    setFolderDraft({
      title: folderFocus.title || metaStr(folderFocus.meta, "title"),
      subtitle: metaStr(folderFocus.meta, "subtitle"),
      epigraph_quote: metaStr(folderFocus.meta, "epigraph_quote"),
      epigraph_attribution: metaStr(folderFocus.meta, "epigraph_attribution"),
      header_image: metaImage(folderFocus.meta, "header_image"),
    });
  }, [folderFocus]);

  const saveScene = async () => {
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

  const saveFolder = async () => {
    if (!folderFocus || readOnly) return;
    setSaving(true);
    try {
      const title = folderDraft.title.trim() || folderFocus.title;
      const subtitle = folderDraft.subtitle.trim();
      const quote = folderDraft.epigraph_quote.trim();
      const attribution = folderDraft.epigraph_attribution.trim();
      const patch: Parameters<typeof onSaveFolderMeta>[1] = {
        title,
        subtitle: subtitle || undefined,
        clear_subtitle: !subtitle,
        epigraph_quote: quote || undefined,
        clear_epigraph_quote: !quote,
        epigraph_attribution: attribution || undefined,
        clear_epigraph_attribution: !attribution,
      };
      if (folderFocus.kind === "chapter") {
        if (folderDraft.header_image) {
          patch.header_image = folderDraft.header_image;
        } else {
          patch.clear_header_image = true;
        }
      }
      await onSaveFolderMeta(folderFocus.folderRelpath, patch);
    } finally {
      setSaving(false);
    }
  };

  const assetUrl = (rel: string | null | undefined) => {
    if (!rel) return null;
    const name = imageNameFromRef(rel);
    if (!name) return null;
    const listed = assetImages.find((img) => img.name === name);
    return imageDisplayUrl(
      `/api/projects/${encodeSlug(projectSlug)}/assets/images/${encodeURIComponent(name)}`,
      listed?.mtime,
      name
    );
  };

  const chapterPreview =
    folderDraft.header_image || defaultChapterHeaderImage || null;
  const usingDefault =
    folderFocus?.kind === "chapter" &&
    !folderDraft.header_image &&
    Boolean(defaultChapterHeaderImage);

  const tabs: Array<["scene" | "chapter" | "section" | "bible", string]> =
    dualChapterEdit
      ? [
          ["scene", "Scene"],
          ["chapter", "Chapter"],
          ["bible", "Story Bible"],
        ]
      : [
          folderKind === "chapter"
            ? ["chapter", "Chapter"]
            : folderKind === "section"
              ? ["section", "Section"]
              : ["scene", "Scene"],
          ["bible", "Story Bible"],
        ];

  return (
    <div className="flex h-full flex-col bg-ink-50">
      <div className="flex gap-1 border-b border-ink-200 px-2 py-2">
        {tabs.map(([id, label]) => (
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

      {tab === "bible" ? (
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
      ) : tab === "chapter" || tab === "section" ? (
        <div className="flex min-h-0 flex-1 flex-col">
          <ScrollArea className="flex-1">
            <div className="space-y-3 p-3">
              {!folderFocus ? (
                <p className="text-sm text-ink-500">
                  Select a {tab} in the binder.
                </p>
              ) : (
                <>
                  <Field
                    label="Title"
                    value={folderDraft.title}
                    disabled={readOnly}
                    onChange={(v) =>
                      setFolderDraft((d) => ({ ...d, title: v }))
                    }
                  />
                  <Field
                    label="Subtitle"
                    value={folderDraft.subtitle}
                    disabled={readOnly}
                    onChange={(v) =>
                      setFolderDraft((d) => ({ ...d, subtitle: v }))
                    }
                  />
                  <label className="block space-y-1">
                    <span className="text-xs font-medium text-ink-500">
                      Epigraph
                    </span>
                    <textarea
                      className="min-h-[5rem] w-full rounded-md border border-ink-200 bg-paper px-2 py-1.5 text-sm text-ink-900 outline-none focus:ring-2 focus:ring-ink-300"
                      value={folderDraft.epigraph_quote}
                      disabled={readOnly}
                      onChange={(e) =>
                        setFolderDraft((d) => ({
                          ...d,
                          epigraph_quote: e.target.value,
                        }))
                      }
                    />
                  </label>
                  <Field
                    label="Epigraph attribution"
                    value={folderDraft.epigraph_attribution}
                    disabled={readOnly}
                    onChange={(v) =>
                      setFolderDraft((d) => ({
                        ...d,
                        epigraph_attribution: v,
                      }))
                    }
                  />
                  {folderFocus.kind === "chapter" ? (
                    <div className="space-y-2">
                      <span className="text-xs font-medium text-ink-500">
                        Header image
                      </span>
                      {chapterPreview ? (
                        <img
                          src={assetUrl(chapterPreview) ?? undefined}
                          alt=""
                          className="max-h-36 w-full rounded-md border border-ink-200 object-contain bg-paper"
                        />
                      ) : (
                        <p className="rounded-md border border-dashed border-ink-200 bg-paper px-2 py-6 text-center text-xs text-ink-500">
                          No header image
                        </p>
                      )}
                      {usingDefault ? (
                        <p className="text-xs text-ink-500">
                          Using project default
                        </p>
                      ) : null}
                      <div className="flex flex-wrap gap-2">
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={readOnly}
                          onClick={() => setHeaderPickerOpen(true)}
                        >
                          Set…
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={readOnly || !folderDraft.header_image}
                          onClick={() =>
                            setFolderDraft((d) => ({
                              ...d,
                              header_image: null,
                            }))
                          }
                        >
                          Clear
                        </Button>
                      </div>
                    </div>
                  ) : null}
                </>
              )}
            </div>
          </ScrollArea>
          {folderFocus ? (
            <div className="border-t border-ink-200 px-3 py-2">
              <Button
                size="sm"
                disabled={readOnly || saving}
                onClick={() => void saveFolder()}
              >
                {saving ? "Saving…" : "Save metadata"}
              </Button>
            </div>
          ) : null}
          <AssetPicker
            open={headerPickerOpen}
            onOpenChange={setHeaderPickerOpen}
            projectSlug={projectSlug}
            onSelect={(img) => {
              setFolderDraft((d) => ({ ...d, header_image: img.path }));
              setHeaderPickerOpen(false);
            }}
          />
        </div>
      ) : (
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
                  <div className="space-y-1">
                    <span className="text-xs font-medium text-ink-500">
                      Anchors
                    </span>
                    {anchors.length === 0 ? (
                      <p className="text-xs text-ink-400">None in this scene.</p>
                    ) : (
                      <ul className="space-y-1">
                        {anchors.map((anchor) => (
                          <li key={anchor.slug}>
                            <button
                              type="button"
                              className="text-left text-sm text-ink-800 underline decoration-ink-300 underline-offset-2 hover:text-ink-950"
                              onClick={() => onJumpAnchor?.(anchor.slug)}
                            >
                              {anchor.slug}
                            </button>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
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
                onClick={() => void saveScene()}
              >
                {saving ? "Saving…" : "Save metadata"}
              </Button>
            </div>
          ) : null}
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
