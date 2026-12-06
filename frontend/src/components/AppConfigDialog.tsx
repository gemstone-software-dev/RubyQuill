import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { api } from "@/api/client";
import type { AppConfig } from "@/api/types";
import { Button } from "@/components/ui/button";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
};

export function AppConfigDialog({ open, onOpenChange }: Props) {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setError(null);
    void api
      .getAppConfig()
      .then((r) => setConfig(r.config))
      .catch((e: Error) => setError(e.message));
  }, [open]);

  const save = async () => {
    if (!config) return;
    setSaving(true);
    setError(null);
    try {
      const res = await api.putAppConfig({
        projects_dir: config.projects_dir,
        user_name: config.user_name,
        machine_name: config.machine_name,
        wal_checkpoint_interval_seconds: Number(
          config.wal_checkpoint_interval_seconds ?? 30
        ),
        wal_idle_flush_seconds: Number(config.wal_idle_flush_seconds ?? 45),
        wal_max_flush_seconds: Number(config.wal_max_flush_seconds ?? 180),
        lock_request_timeout_seconds: Number(
          config.lock_request_timeout_seconds ?? 45
        ),
        lock_sync_wait_seconds: Number(config.lock_sync_wait_seconds ?? 90),
        lock_heartbeat_disk_seconds: Number(
          config.lock_heartbeat_disk_seconds ?? 120
        ),
        lock_stale: config.lock_stale,
      });
      setConfig(res.config);
      onOpenChange(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  const field = (
    key: keyof AppConfig,
    label: string,
    type: "text" | "number" = "text"
  ) => (
    <label className="flex flex-col gap-1 text-sm">
      <span className="text-ink-700">{label}</span>
      <input
        className="rounded border border-ink-200 bg-paper px-2 py-1.5"
        type={type}
        value={String(config?.[key] ?? "")}
        onChange={(e) =>
          setConfig((c) =>
            c
              ? {
                  ...c,
                  [key]:
                    type === "number"
                      ? Number(e.target.value)
                      : e.target.value,
                }
              : c
          )
        }
      />
    </label>
  );

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex max-h-[90vh] w-[min(32rem,92vw)] -translate-x-1/2 -translate-y-1/2 flex-col rounded-lg border border-ink-200 bg-paper shadow-lg">
          <Dialog.Title className="border-b border-ink-200 px-4 py-3 text-base font-semibold text-ink-800">
            App Config
          </Dialog.Title>
          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-4">
            {config ? (
              <>
                {field("user_name", "User name")}
                {field("machine_name", "Machine name")}
                {field("projects_dir", "Projects directory")}
                {field(
                  "wal_checkpoint_interval_seconds",
                  "WAL flush (non-shared, seconds)",
                  "number"
                )}
                {field(
                  "wal_idle_flush_seconds",
                  "Shared idle flush (seconds)",
                  "number"
                )}
                {field(
                  "wal_max_flush_seconds",
                  "Shared max flush (seconds)",
                  "number"
                )}
                {field(
                  "lock_request_timeout_seconds",
                  "Lock request timeout (seconds)",
                  "number"
                )}
                {field(
                  "lock_sync_wait_seconds",
                  "Lock sync wait (seconds)",
                  "number"
                )}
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
  );
}
