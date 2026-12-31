import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import type {
  CustomStyles,
  ProjectConfig,
  ProjectFont,
} from "@/api/types";
import { HelpButton } from "@/components/HelpButton";
import { helpTopicForSettingsTab } from "@/lib/help";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { ChapterTemplatePanel } from "./settings/ChapterTemplatePanel";
import { EmojiPanel } from "./settings/EmojiPanel";
import { ExportPanel } from "./settings/ExportPanel";
import { FontsPanel } from "./settings/FontsPanel";
import { FootnotesPanel } from "./settings/FootnotesPanel";
import { GeneralPanel } from "./settings/GeneralPanel";
import { MsWordPanel } from "./settings/MsWordPanel";
import { StylesPanel } from "./settings/StylesPanel";
import { SubstitutionsPanel } from "./settings/SubstitutionsPanel";

export type SettingsTab =
  | "general"
  | "export"
  | "msword"
  | "chapter"
  | "styles"
  | "fonts"
  | "emoji"
  | "footnotes"
  | "substitutions";

const TABS: { id: SettingsTab; label: string }[] = [
  { id: "general", label: "General" },
  { id: "export", label: "Export" },
  { id: "msword", label: "MS Word" },
  { id: "chapter", label: "Chapter Template" },
  { id: "styles", label: "Styles" },
  { id: "fonts", label: "Fonts" },
  { id: "emoji", label: "Emoji" },
  { id: "footnotes", label: "Footnotes" },
  { id: "substitutions", label: "Substitutions" },
];

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  projectSlug: string;
  config: ProjectConfig;
  styles: CustomStyles | undefined;
  projectFonts: ProjectFont[];
  initialTab?: SettingsTab;
  onTabChange?: (tab: SettingsTab) => void;
  onSaved: (config: ProjectConfig) => void;
  onStylesSaved: (styles: CustomStyles) => void;
  onFontsChange: (fonts: ProjectFont[]) => void;
};

export function ProjectSettingsDialog({
  open,
  onOpenChange,
  projectSlug,
  config,
  styles,
  projectFonts,
  initialTab = "general",
  onTabChange,
  onSaved,
  onStylesSaved,
  onFontsChange,
}: Props) {
  const [tab, setTab] = useState<SettingsTab>(initialTab);

  useEffect(() => {
    if (open) setTab(initialTab);
  }, [open, initialTab]);

  const selectTab = (next: SettingsTab) => {
    setTab(next);
    onTabChange?.(next);
  };

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-ink-900/40" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex h-[min(36rem,88vh)] w-[min(48rem,94vw)] -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-lg border border-ink-200 bg-paper shadow-lg">
          <div className="flex items-center justify-between border-b border-ink-200 px-4 py-3">
            <Dialog.Title className="font-display text-lg text-ink-900">
              Project settings
            </Dialog.Title>
            <div className="flex items-center gap-1">
              <HelpButton
                topic={helpTopicForSettingsTab(tab)}
                title={`Help: ${tab}`}
              />
              <Dialog.Close asChild>
                <Button type="button" size="sm" variant="ghost">
                  Close
                </Button>
              </Dialog.Close>
            </div>
          </div>
          <div className="grid min-h-0 flex-1 grid-cols-[10rem_1fr]">
            <nav className="overflow-y-auto border-r border-ink-200 bg-ink-50 p-2">
              <ul className="space-y-0.5">
                {TABS.map((t) => (
                  <li key={t.id}>
                    <button
                      type="button"
                      className={cn(
                        "w-full rounded px-2.5 py-1.5 text-left text-sm",
                        tab === t.id
                          ? "bg-paper font-medium text-ink-900 shadow-sm"
                          : "text-ink-600 hover:bg-ink-100 hover:text-ink-900"
                      )}
                      onClick={() => selectTab(t.id)}
                    >
                      {t.label}
                    </button>
                  </li>
                ))}
              </ul>
            </nav>
            <div className="min-h-0 min-w-0">
              {tab === "general" && (
                <GeneralPanel
                  active={open && tab === "general"}
                  projectSlug={projectSlug}
                  config={config}
                  onSaved={onSaved}
                />
              )}
              {tab === "export" && (
                <ExportPanel
                  active={open && tab === "export"}
                  projectSlug={projectSlug}
                  config={config}
                  onSaved={onSaved}
                />
              )}
              {tab === "msword" && (
                <MsWordPanel
                  active={open && tab === "msword"}
                  projectSlug={projectSlug}
                  config={config}
                  onSaved={onSaved}
                />
              )}
              {tab === "chapter" && (
                <ChapterTemplatePanel
                  active={open && tab === "chapter"}
                  projectSlug={projectSlug}
                  config={config}
                  styles={styles}
                  projectFonts={projectFonts}
                  onSaved={onSaved}
                  onStylesSaved={onStylesSaved}
                  onOpenFonts={() => selectTab("fonts")}
                />
              )}
              {tab === "styles" && styles && (
                <StylesPanel
                  active={open && tab === "styles"}
                  projectSlug={projectSlug}
                  styles={styles}
                  projectFonts={projectFonts}
                  onSaved={onStylesSaved}
                />
              )}
              {tab === "styles" && !styles && (
                <p className="p-4 text-sm text-ink-500">Loading styles…</p>
              )}
              {tab === "fonts" && (
                <FontsPanel
                  active={open && tab === "fonts"}
                  projectSlug={projectSlug}
                  projectFonts={projectFonts}
                  onFontsChange={onFontsChange}
                />
              )}
              {tab === "emoji" && (
                <EmojiPanel
                  active={open && tab === "emoji"}
                  projectSlug={projectSlug}
                  config={config}
                  projectFonts={projectFonts}
                  onSaved={onSaved}
                />
              )}
              {tab === "footnotes" && (
                <FootnotesPanel
                  active={open && tab === "footnotes"}
                  projectSlug={projectSlug}
                  config={config}
                  onSaved={onSaved}
                />
              )}
              {tab === "substitutions" && (
                <SubstitutionsPanel
                  active={open && tab === "substitutions"}
                  projectSlug={projectSlug}
                  config={config}
                  onSaved={onSaved}
                />
              )}
            </div>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
