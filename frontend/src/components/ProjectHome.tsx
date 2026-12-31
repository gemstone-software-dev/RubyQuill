import { useEffect, useRef, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { api, tryRestoreProject } from "@/api/client";
import type { OpenProjectResult, ProjectSummary } from "@/api/types";
import { AboutDialog } from "@/components/AboutDialog";
import { AppConfigDialog } from "@/components/AppConfigDialog";
import { HelpButton } from "@/components/HelpButton";
import { Button } from "@/components/ui/button";
import { ThemeToggle } from "@/components/ThemeToggle";
import { openHelp } from "@/lib/help";
import { saveBackupBlob } from "@/lib/downloadBackup";
import { chooseFolder, useDesktopDialogs } from "@/lib/desktopDialogs";
import { openProjectReady } from "@/lib/openProject";
import { getTabId, patchAppSession } from "@/lib/session";
import { Icon } from "@/components/ui/Icon";

type Props = {
  onOpened: (args: {
    slug: string;
    title: string;
    result: OpenProjectResult;
  }) => void;
};

type ConflictState = {
  file: File;
  title: string;
  slug: string;
  renameDraft: string;
};

export function ProjectHome({ onOpened }: Props) {
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [title, setTitle] = useState("");
  const [customPath, setCustomPath] = useState("");
  const [linkPath, setLinkPath] = useState("");
  const [appConfigOpen, setAppConfigOpen] = useState(false);
  const [aboutOpen, setAboutOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [conflict, setConflict] = useState<ConflictState | null>(null);
  const desktopDialogs = useDesktopDialogs();
  const restoreInputRef = useRef<HTMLInputElement>(null);
  const renameInputRef = useRef<HTMLInputElement>(null);

  const refresh = async () => {
    const res = await api.listProjects();
    setProjects(res.projects);
  };

  useEffect(() => {
    void refresh().catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    if (!conflict) return;
    const t = window.setTimeout(() => renameInputRef.current?.focus(), 0);
    return () => window.clearTimeout(t);
  }, [conflict]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "F1") return;
      e.preventDefault();
      openHelp("getting_started");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const open = async (slug: string, projectTitle: string) => {
    setBusy(true);
    setError(null);
    try {
      const tabId = getTabId();
      const result = await openProjectReady(slug, undefined, tabId);
      await patchAppSession({ open_project_slug: slug, active_tab_id: tabId });
      onOpened({ slug, title: projectTitle, result });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const create = async () => {
    const cleaned = title.trim();
    if (!cleaned) {
      setError("Enter a project title");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const path = customPath.trim();
      const { project } = await api.createProject(cleaned, {
        custom_path: path || undefined,
        shared: false,
      });
      const tabId = getTabId();
      const result = await openProjectReady(project.slug, undefined, tabId);
      await patchAppSession({
        open_project_slug: project.slug,
        active_tab_id: tabId,
      });
      onOpened({ slug: project.slug, title: project.title, result });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const manuscriptStart = async (shown: string) => {
    if (shown.trim()) return shown.trim();
    try {
      const { config } = await api.getAppConfig();
      return config.manuscripts_dir || "";
    } catch {
      return "";
    }
  };

  const browseNewProject = async () => {
    const cleaned = title.trim();
    if (!cleaned) {
      setError("Enter a project title");
      return;
    }
    setError(null);
    try {
      const parent = await chooseFolder(await manuscriptStart(customPath));
      if (!parent) return;
      const chosen = await api.folderForTitle(parent, cleaned);
      setCustomPath(chosen.path);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const browseLinkFolder = async () => {
    setError(null);
    try {
      const chosen = await chooseFolder(await manuscriptStart(linkPath));
      if (chosen) setLinkPath(chosen);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const linkExisting = async () => {
    const path = linkPath.trim();
    if (!path) {
      setError("Enter a path to an existing project folder");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const { project } = await api.linkProject(path);
      const tabId = getTabId();
      const result = await openProjectReady(project.slug, undefined, tabId);
      await patchAppSession({
        open_project_slug: project.slug,
        active_tab_id: tabId,
      });
      onOpened({ slug: project.slug, title: project.title, result });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const rename = async (slug: string, currentTitle: string) => {
    const next = window.prompt("Rename project", currentTitle);
    if (!next || !next.trim() || next.trim() === currentTitle) return;
    setBusy(true);
    setError(null);
    try {
      await api.renameProject(slug, next.trim(), getTabId());
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (slug: string, projectTitle: string) => {
    if (
      !window.confirm(
        `Permanently delete “${projectTitle}”? This cannot be undone.`
      )
    ) {
      return;
    }
    if (window.confirm("Download a backup first?")) {
      try {
        const { blob, filename } = await api.backupProject(slug);
        await saveBackupBlob(projectTitle, blob, filename);
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
        return;
      }
    }
    setBusy(true);
    setError(null);
    try {
      await api.deleteProject(slug, getTabId());
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const finishRestore = async (result: {
    slug: string;
    title: string;
  }) => {
    setConflict(null);
    await refresh();
    await open(result.slug, result.title);
  };

  const onRestoreFile = async (file: File) => {
    setBusy(true);
    setError(null);
    try {
      const fieldTitle = title.trim();
      const outcome = await tryRestoreProject(
        file,
        fieldTitle ? { newTitle: fieldTitle } : undefined
      );
      if (outcome.ok) {
        await finishRestore(outcome.result);
        return;
      }
      if (outcome.conflict) {
        const base = outcome.conflict.title || "Restored project";
        setConflict({
          file,
          title: outcome.conflict.title,
          slug: outcome.conflict.slug,
          renameDraft: `${base} (restored)`,
        });
        return;
      }
      setError(outcome.error || "Restore failed");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const conflictOverwrite = async () => {
    if (!conflict) return;
    setBusy(true);
    setError(null);
    try {
      const outcome = await tryRestoreProject(conflict.file, {
        confirmOverwrite: true,
      });
      if (outcome.ok) {
        await finishRestore(outcome.result);
        return;
      }
      setError(outcome.error || "Overwrite failed");
      setConflict(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setConflict(null);
    } finally {
      setBusy(false);
    }
  };

  const conflictRename = async () => {
    if (!conflict) return;
    const newTitle = conflict.renameDraft.trim();
    if (!newTitle) {
      setError("Enter a project title");
      renameInputRef.current?.focus();
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const outcome = await tryRestoreProject(conflict.file, { newTitle });
      if (outcome.ok) {
        await finishRestore(outcome.result);
        return;
      }
      if (outcome.conflict) {
        const base = outcome.conflict.title || newTitle;
        setConflict({
          file: conflict.file,
          title: outcome.conflict.title,
          slug: outcome.conflict.slug,
          renameDraft: `${base} (restored)`,
        });
        setError("That title is also taken — choose another.");
        return;
      }
      setError(outcome.error || "Restore failed");
      setConflict(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setConflict(null);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="relative flex min-h-screen items-center justify-center bg-ink-100 px-6 py-12">
      <div className="absolute right-6 top-6 flex items-center gap-2">
        <Button
          size="sm"
          variant="outline"
          onClick={() => setAppConfigOpen(true)}
        >
          App Config
        </Button>
        <ThemeToggle hideEditToggle />
        <Button
          size="icon"
          variant="ghost"
          title="About RubyQuill"
          aria-label="About RubyQuill"
          onClick={() => setAboutOpen(true)}
        >
          <Icon name="info" className="h-[22px] w-[22px]" />
        </Button>
        <HelpButton topic="getting_started" title="Help (F1)" />
      </div>
      <AppConfigDialog open={appConfigOpen} onOpenChange={setAppConfigOpen} />
      <AboutDialog open={aboutOpen} onOpenChange={setAboutOpen} />
      <div className="w-full max-w-lg space-y-8">
        <div className="flex items-center gap-4">
          <button
            type="button"
            className="shrink-0 rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink-300"
            title="About RubyQuill"
            aria-label="About RubyQuill"
            onClick={() => setAboutOpen(true)}
          >
            <img
              src="/logo/RubyQuill_logo.svg"
              alt=""
              className="h-20 w-20 object-contain"
            />
          </button>
          <div>
            <h1 className="font-display text-4xl font-semibold tracking-tight text-ink-900">
              RubyQuill
            </h1>
            <p className="mt-2 text-sm text-ink-500">
              Open a manuscript or start a new one.
            </p>
          </div>
        </div>

        <section className="space-y-3 rounded-lg border border-ink-200 bg-paper p-4">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-ink-500">
            Projects
          </h2>
          {projects.length === 0 ? (
            <p className="text-sm text-ink-500">No projects yet.</p>
          ) : (
            <ul className="divide-y divide-ink-100">
              {projects.map((p) => (
                <li
                  key={p.slug}
                  className="flex items-center justify-between gap-3 py-2"
                >
                  <div className="min-w-0">
                    <p className="truncate font-medium text-ink-900">
                      {p.title}
                    </p>
                    <p className="truncate text-xs text-ink-500">{p.slug}</p>
                  </div>
                  <div className="flex shrink-0 gap-1">
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={busy}
                      onClick={() => void rename(p.slug, p.title)}
                    >
                      Rename
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={busy}
                      onClick={() => void remove(p.slug, p.title)}
                    >
                      Delete
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={busy}
                      onClick={() => void open(p.slug, p.title)}
                    >
                      Open
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="space-y-3 rounded-lg border border-ink-200 bg-paper p-4">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-ink-500">
            New project
          </h2>
          <input
            className="w-full rounded-md border border-ink-200 bg-paper px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-ink-300"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="My Novel"
            disabled={busy}
            onKeyDown={(e) => {
              if (e.key === "Enter") void create();
            }}
          />
          <div className="flex gap-2">
            <input
              className="min-w-0 flex-1 rounded-md border border-ink-200 bg-paper px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-ink-300"
              value={customPath}
              onChange={(e) => setCustomPath(e.target.value)}
              placeholder="Optional: store in custom / cloud folder path"
              disabled={busy}
            />
            {desktopDialogs && (
              <Button
                type="button"
                variant="secondary"
                disabled={busy}
                onClick={() => void browseNewProject()}
              >
                Browse…
              </Button>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            <Button disabled={busy} onClick={() => void create()}>
              Create & open
            </Button>
            <input
              ref={restoreInputRef}
              type="file"
              accept=".zip,.rquill,application/zip"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                e.target.value = "";
                if (f) void onRestoreFile(f);
              }}
            />
            <Button
              variant="secondary"
              disabled={busy}
              onClick={() => restoreInputRef.current?.click()}
            >
              Restore…
            </Button>
          </div>
        </section>

        <section className="space-y-3 rounded-lg border border-ink-200 bg-paper p-4">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-ink-500">
            Link existing folder
          </h2>
          <p className="text-xs text-ink-500">
            Link a project folder from disk or a cloud drive on this machine
            (second computer). Shared lock negotiation is enabled later in
            Project Settings → General.
          </p>
          <div className="flex gap-2">
            <input
              className="min-w-0 flex-1 rounded-md border border-ink-200 bg-paper px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-ink-300"
              value={linkPath}
              onChange={(e) => setLinkPath(e.target.value)}
              placeholder="/path/to/existing/project"
              disabled={busy}
              onKeyDown={(e) => {
                if (e.key === "Enter") void linkExisting();
              }}
            />
            {desktopDialogs && (
              <Button
                type="button"
                variant="secondary"
                disabled={busy}
                onClick={() => void browseLinkFolder()}
              >
                Browse…
              </Button>
            )}
          </div>
          <Button disabled={busy} onClick={() => void linkExisting()}>
            Link & open
          </Button>
        </section>

        {error && (
          <p className="rounded-md bg-quill-600/10 px-3 py-2 text-sm text-quill-600">
            {error}
          </p>
        )}
      </div>

      <Dialog.Root
        open={conflict !== null}
        onOpenChange={(open) => {
          if (!open && !busy) setConflict(null);
        }}
      >
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-ink-900/40" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[min(24rem,92vw)] -translate-x-1/2 -translate-y-1/2 rounded-lg border border-ink-200 bg-paper p-4 shadow-lg">
            <Dialog.Title className="font-display text-lg text-ink-900">
              Project already exists
            </Dialog.Title>
            <Dialog.Description className="mt-2 text-sm text-ink-500">
              {conflict
                ? `“${conflict.title}” (${conflict.slug || "same slug"}) is already on disk. Overwrite it, restore under a new title, or cancel.`
                : null}
            </Dialog.Description>
            <label className="mt-4 block text-xs font-medium text-ink-500">
              New title
              <input
                ref={renameInputRef}
                className="mt-1 w-full rounded-md border border-ink-200 bg-paper px-3 py-2 text-sm text-ink-900 outline-none focus:ring-2 focus:ring-ink-300"
                value={conflict?.renameDraft ?? ""}
                disabled={busy}
                onChange={(e) =>
                  setConflict((prev) =>
                    prev ? { ...prev, renameDraft: e.target.value } : prev
                  )
                }
                onKeyDown={(e) => {
                  if (e.key === "Enter") void conflictRename();
                }}
              />
            </label>
            <div className="mt-4 flex flex-wrap justify-end gap-2">
              <Button
                size="sm"
                variant="ghost"
                disabled={busy}
                onClick={() => setConflict(null)}
              >
                Cancel
              </Button>
              {conflict?.slug ? (
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={busy}
                  onClick={() => void conflictOverwrite()}
                >
                  Yes
                </Button>
              ) : null}
              <Button
                size="sm"
                disabled={busy}
                onClick={() => void conflictRename()}
              >
                Rename
              </Button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
