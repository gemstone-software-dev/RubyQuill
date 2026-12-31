import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { Icon } from "@/components/ui/Icon";
import { api } from "@/api/client";
import type { AppConfig } from "@/api/types";
import { CloudBackupSettingsDialog } from "@/components/CloudBackupSettingsDialog";
import { HelpButton } from "@/components/HelpButton";
import { Button } from "@/components/ui/button";
import { chooseFolder, useDesktopDialogs } from "@/lib/desktopDialogs";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Fired when cloud_backup settings change so IdeShell can refresh timers/toolbar. */
  onCloudBackupConfigChange?: (config: AppConfig) => void;
};

export function AppConfigDialog({
  open,
  onOpenChange,
  onCloudBackupConfigChange,
}: Props) {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [regenerating, setRegenerating] = useState(false);
  const [cloudSettingsOpen, setCloudSettingsOpen] = useState(false);
  const desktopDialogs = useDesktopDialogs();

  useEffect(() => {
    if (!open) return;
    setError(null);
    void api
      .getAppConfig()
      .then((r) => setConfig(r.config))
      .catch((e: Error) => setError(e.message));
  }, [open]);

  const cloudEnabled = Boolean(config?.cloud_backup?.enabled);

  const save = async () => {
    if (!config) return;
    setSaving(true);
    setError(null);
    try {
      const res = await api.putAppConfig({
        projects_dir: config.projects_dir,
        manuscripts_dir: config.manuscripts_dir,
        user_name: config.user_name,
        machine_name: config.machine_name,
        wal_checkpoint_interval: String(
          config.wal_checkpoint_interval ?? "30s"
        ),
        wal_idle_flush: String(config.wal_idle_flush ?? "45s"),
        wal_max_flush: String(config.wal_max_flush ?? "3m"),
        lock_request_timeout: String(config.lock_request_timeout ?? "45s"),
        lock_sync_wait: String(config.lock_sync_wait ?? "90s"),
        lock_heartbeat_disk: String(config.lock_heartbeat_disk ?? "2m"),
        lock_stale: config.lock_stale != null ? String(config.lock_stale) : undefined,
        cloud_backup: {
          enabled: Boolean(config.cloud_backup?.enabled),
        },
      });
      setConfig(res.config);
      onCloudBackupConfigChange?.(res.config);
      onOpenChange(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  const regenerateInstanceId = async () => {
    if (!window.confirm("Regenerate instance id and rotate the session cookie?")) {
      return;
    }
    setRegenerating(true);
    setError(null);
    try {
      const res = await api.regenerateInstanceId();
      setConfig(res.config);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setRegenerating(false);
    }
  };

  const browseFolder = async (key: "manuscripts_dir" | "projects_dir") => {
    const current = String(config?.[key] ?? "");
    try {
      const chosen = await chooseFolder(current);
      if (!chosen) return;
      setConfig((c) => (c ? { ...c, [key]: chosen } : c));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const field = (
    key: keyof AppConfig,
    label: string,
    hint?: string,
    browse?: boolean
  ) => (
    <label className="flex flex-col gap-1 text-sm">
      <span className="text-ink-700">{label}</span>
      <span className="flex gap-2">
        <input
          className="min-w-0 flex-1 rounded border border-ink-200 bg-paper px-2 py-1.5"
          type="text"
          value={String(config?.[key] ?? "")}
          onChange={(e) =>
            setConfig((c) =>
              c
                ? {
                    ...c,
                    [key]: e.target.value,
                  }
                : c
            )
          }
        />
        {browse && desktopDialogs && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void browseFolder(key as "manuscripts_dir" | "projects_dir")}
          >
            Browse…
          </Button>
        )}
      </span>
      {hint ? <span className="text-xs text-ink-500">{hint}</span> : null}
    </label>
  );

  return (
    <>
      <Dialog.Root open={open} onOpenChange={onOpenChange}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex max-h-[90vh] w-[min(32rem,92vw)] -translate-x-1/2 -translate-y-1/2 flex-col rounded-lg border border-ink-200 bg-paper shadow-lg">
            <div className="flex items-center justify-between border-b border-ink-200 px-4 py-3">
              <Dialog.Title className="text-base font-semibold text-ink-800">
                App Config
              </Dialog.Title>
              <HelpButton topic="app_settings" title="Help: App settings" />
            </div>
            <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-4">
              {config ? (
                <>
                  {field("user_name", "User name")}
                  {field("machine_name", "Machine name")}
                  <div className="rounded border border-ink-200 bg-ink-50 p-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <p className="text-sm text-ink-700">Instance ID</p>
                        <p className="text-xs text-ink-900">
                          {config.instance_id ?? "Unavailable"}
                        </p>
                        <p className="text-[11px] text-ink-500">
                          Cookie: {config.session_cookie_name ?? "Unavailable"}
                        </p>
                      </div>
                      <Button
                        type="button"
                        variant="outline"
                        size="icon"
                        title="Regenerate instance id"
                        disabled={regenerating}
                        onClick={() => void regenerateInstanceId()}
                      >
                        <Icon name="refresh" className="h-4 w-4" />
                      </Button>
                    </div>
                  </div>
                  {field(
                    "manuscripts_dir",
                    "Manuscript folder",
                    "Where new manuscripts are stored unless you choose a custom path",
                    true
                  )}
                  {field(
                    "projects_dir",
                    "Local project data",
                    "Machine-local pointers, crash-protection WAL, and git history",
                    true
                  )}
                  {field(
                    "wal_checkpoint_interval",
                    "WAL flush (non-shared)",
                    "e.g. 30s — durations: 45s, 3m, 12h, 7d"
                  )}
                  {field(
                    "wal_idle_flush",
                    "Shared idle flush",
                    "e.g. 45s"
                  )}
                  {field(
                    "wal_max_flush",
                    "Shared max flush",
                    "e.g. 3m"
                  )}
                  {field(
                    "lock_request_timeout",
                    "Lock request timeout",
                    "e.g. 45s"
                  )}
                  {field(
                    "lock_sync_wait",
                    "Lock sync wait",
                    "e.g. 90s"
                  )}

                  <div className="border-t border-ink-200 pt-3">
                    <p className="mb-2 text-sm font-medium text-ink-800">
                      Cloud backup (S3-compatible)
                    </p>
                    <div className="flex flex-wrap items-center gap-3">
                      <label className="flex items-center gap-2 text-sm text-ink-700">
                        <input
                          type="checkbox"
                          checked={cloudEnabled}
                          onChange={(e) =>
                            setConfig((c) =>
                              c
                                ? {
                                    ...c,
                                    cloud_backup: {
                                      ...c.cloud_backup,
                                      enabled: e.target.checked,
                                    },
                                  }
                                : c
                            )
                          }
                        />
                        Enable offsite backups
                      </label>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => setCloudSettingsOpen(true)}
                      >
                        Cloud backup settings…
                      </Button>
                    </div>
                    <p className="mt-1 text-xs text-ink-500">
                      Frequency, bucket, and credentials are in Cloud backup
                      settings. Use frequency 0 for on-demand only.
                    </p>
                  </div>
                </>
              ) : (
                <p className="text-sm text-ink-500">Loading…</p>
              )}
              {error && <p className="text-sm text-red-700">{error}</p>}
            </div>
            <div className="flex justify-end gap-2 border-t border-ink-200 px-4 py-3">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => onOpenChange(false)}
              >
                Cancel
              </Button>
              <Button
                type="button"
                size="sm"
                disabled={saving || !config}
                onClick={() => void save()}
              >
                {saving ? "Saving…" : "Save"}
              </Button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <CloudBackupSettingsDialog
        open={cloudSettingsOpen}
        onOpenChange={setCloudSettingsOpen}
        onSaved={(cfg) => {
          setConfig(cfg);
          onCloudBackupConfigChange?.(cfg);
        }}
      />
    </>
  );
}
