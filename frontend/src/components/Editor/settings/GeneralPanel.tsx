import { useEffect, useState } from "react";
import { api } from "@/api/client";
import type { ProjectConfig } from "@/api/types";
import { Button } from "@/components/ui/button";

type Props = {
  active: boolean;
  projectSlug: string;
  config: ProjectConfig;
  onSaved: (config: ProjectConfig) => void;
};

export function GeneralPanel({
  active,
  projectSlug,
  config,
  onSaved,
}: Props) {
  const [author, setAuthor] = useState(config.author || "");
  const [shared, setShared] = useState(Boolean(config.shared));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const hasCustomPath = Boolean(config.custom_path);

  useEffect(() => {
    if (!active) return;
    setAuthor(config.author || "");
    setShared(Boolean(config.shared));
    setError(null);
  }, [active, config]);

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      const patch: { author: string; shared?: boolean } = { author };
      if (hasCustomPath) patch.shared = shared;
      const res = await api.patchProjectConfig(projectSlug, patch);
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
            <span className="text-ink-700">Project title</span>
            <input
              className="rounded border border-ink-200 bg-ink-50 px-2 py-1.5 text-ink-700"
              value={config.title || ""}
              readOnly
              disabled
            />
            <span className="text-xs text-ink-500">
              Use Rename on the Project ribbon to change the title (moves the
              project folder on disk).
            </span>
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-ink-700">Owner</span>
            <input
              className="rounded border border-ink-200 bg-ink-50 px-2 py-1.5 text-ink-700"
              value={config.owner || ""}
              readOnly
              disabled
            />
            <span className="text-xs text-ink-500">
              Only the owner may rename, delete, or overwrite this project.
              Ownership transfer comes later.
            </span>
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-ink-700">Author</span>
            <input
              className="rounded border border-ink-200 bg-paper px-2 py-1.5"
              value={author}
              onChange={(e) => setAuthor(e.target.value)}
            />
          </label>
          {hasCustomPath && (
            <label className="flex flex-col gap-1">
              <span className="text-ink-700">Custom / cloud path</span>
              <input
                className="rounded border border-ink-200 bg-ink-50 px-2 py-1.5 text-ink-700"
                value={config.custom_target_path || config.path || ""}
                readOnly
                disabled
              />
            </label>
          )}
          <label
            className={`flex items-start gap-2 ${
              hasCustomPath ? "" : "opacity-60"
            }`}
            title={
              hasCustomPath
                ? undefined
                : "Shared mode requires a custom project path (cloud / shared folder)."
            }
          >
            <input
              type="checkbox"
              className="mt-1"
              checked={shared}
              disabled={!hasCustomPath}
              onChange={(e) => setShared(e.target.checked)}
            />
            <span>
              <span className="text-ink-700">
                Shared (between computers or collaborators e.g. through cloud
                drive)
              </span>
              {!hasCustomPath && (
                <span className="mt-1 block text-xs text-ink-500">
                  Enable by creating or linking a project with a custom folder
                  path.
                </span>
              )}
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
