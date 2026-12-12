import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { RefreshCw } from "lucide-react";
import { api } from "@/api/client";
import type { AppConfig, CloudBackupConfig } from "@/api/types";
import { HelpButton } from "@/components/HelpButton";
import { Button } from "@/components/ui/button";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
};

const DEFAULT_CLOUD: CloudBackupConfig = {
  enabled: false,
  endpoint: "",
  region: "us-east-1",
  bucket: "",
  prefix: "rubyquill/",
  frequency: "6h",
  keep: 14,
  credentials_file: "",
  path_style: true,
};

export function AppConfigDialog({ open, onOpenChange }: Props) {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [regenerating, setRegenerating] = useState(false);
  const [testingCloud, setTestingCloud] = useState(false);
  const [cloudTestMsg, setCloudTestMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setCloudTestMsg(null);
    void api
      .getAppConfig()
      .then((r) => setConfig(r.config))
      .catch((e: Error) => setError(e.message));
  }, [open]);

  const cloud: CloudBackupConfig = {
    ...DEFAULT_CLOUD,
    ...(config?.cloud_backup ?? {}),
  };

  const setCloud = (patch: Partial<CloudBackupConfig>) => {
    setConfig((c) =>
      c
        ? {
            ...c,
            cloud_backup: { ...DEFAULT_CLOUD, ...c.cloud_backup, ...patch },
          }
        : c
    );
  };

  const save = async () => {
    if (!config) return;
    setSaving(true);
    setError(null);
    try {
      const res = await api.putAppConfig({
        projects_dir: config.projects_dir,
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
          enabled: Boolean(cloud.enabled),
          endpoint: String(cloud.endpoint ?? ""),
          region: String(cloud.region ?? "us-east-1"),
          bucket: String(cloud.bucket ?? ""),
          prefix: String(cloud.prefix ?? "rubyquill/"),
          frequency: String(cloud.frequency ?? "6h"),
          keep: Number(cloud.keep ?? 14),
          credentials_file: String(cloud.credentials_file ?? ""),
          path_style: Boolean(cloud.path_style ?? true),
        },
      });
      setConfig(res.config);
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

  const testCloud = async () => {
    setTestingCloud(true);
    setCloudTestMsg(null);
    setError(null);
    try {
      // Persist current cloud fields first so the test uses what the user sees
      if (config) {
        await api.putAppConfig({
          cloud_backup: {
            enabled: Boolean(cloud.enabled),
            endpoint: String(cloud.endpoint ?? ""),
            region: String(cloud.region ?? "us-east-1"),
            bucket: String(cloud.bucket ?? ""),
            prefix: String(cloud.prefix ?? "rubyquill/"),
            frequency: String(cloud.frequency ?? "6h"),
            keep: Number(cloud.keep ?? 14),
            credentials_file: String(cloud.credentials_file ?? ""),
            path_style: Boolean(cloud.path_style ?? true),
          },
        });
      }
      const res = await api.testCloudBackup();
      setCloudTestMsg(
        res.ok
          ? res.detail || "Connection OK"
          : res.detail || "Connection failed"
      );
      if (!res.ok) setError(res.detail || "Cloud backup test failed");
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(msg);
      setCloudTestMsg(msg);
    } finally {
      setTestingCloud(false);
    }
  };

  const field = (
    key: keyof AppConfig,
    label: string,
    hint?: string
  ) => (
    <label className="flex flex-col gap-1 text-sm">
      <span className="text-ink-700">{label}</span>
      <input
        className="rounded border border-ink-200 bg-paper px-2 py-1.5"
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
      {hint ? <span className="text-xs text-ink-500">{hint}</span> : null}
    </label>
  );

  const cloudField = (
    key: keyof CloudBackupConfig,
    label: string,
    hint?: string,
    type: "text" | "number" = "text"
  ) => (
    <label className="flex flex-col gap-1 text-sm">
      <span className="text-ink-700">{label}</span>
      <input
        className="rounded border border-ink-200 bg-paper px-2 py-1.5"
        type={type}
        value={String(cloud[key] ?? "")}
        onChange={(e) => {
          const raw = e.target.value;
          if (type === "number") {
            const n = Number(raw);
            setCloud({ [key]: Number.isFinite(n) ? n : raw } as Partial<CloudBackupConfig>);
          } else {
            setCloud({ [key]: raw } as Partial<CloudBackupConfig>);
          }
        }}
      />
      {hint ? <span className="text-xs text-ink-500">{hint}</span> : null}
    </label>
  );

  return (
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
                      <RefreshCw className="h-4 w-4" />
                    </Button>
                  </div>
                </div>
                {field(
                  "projects_dir",
                  "Default project dir",
                  "Where new projects are stored unless you choose a custom path"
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
                  <label className="mb-2 flex items-center gap-2 text-sm text-ink-700">
                    <input
                      type="checkbox"
                      checked={Boolean(cloud.enabled)}
                      onChange={(e) => setCloud({ enabled: e.target.checked })}
                    />
                    Enable automatic offsite backups
                  </label>
                  {cloudField(
                    "endpoint",
                    "Endpoint",
                    "Empty for AWS; set for MinIO / B2 / custom"
                  )}
                  {cloudField("region", "Region")}
                  {cloudField("bucket", "Bucket")}
                  {cloudField("prefix", "Key prefix", "e.g. rubyquill/")}
                  {cloudField(
                    "frequency",
                    "Frequency",
                    "While a project is open as lock holder (e.g. 6h)"
                  )}
                  {cloudField("keep", "Keep count", "Oldest beyond this are deleted", "number")}
                  {cloudField(
                    "credentials_file",
                    "Credentials file",
                    "TOML with access_key_id + secret_access_key (chmod 600)"
                  )}
                  <label className="mt-2 flex items-center gap-2 text-sm text-ink-700">
                    <input
                      type="checkbox"
                      checked={Boolean(cloud.path_style)}
                      onChange={(e) => setCloud({ path_style: e.target.checked })}
                    />
                    Path-style preference (informational; SDK picks AWS
                    virtual-hosted vs custom path-style)
                  </label>
                  <div className="mt-2 flex items-center gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={testingCloud}
                      onClick={() => void testCloud()}
                    >
                      {testingCloud ? "Testing…" : "Test connection"}
                    </Button>
                    {cloudTestMsg ? (
                      <span className="text-xs text-ink-600">{cloudTestMsg}</span>
                    ) : null}
                  </div>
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
  );
}
