import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { api } from "@/api/client";
import type { AppConfig, CloudBackupConfig } from "@/api/types";
import { CloudBackupCredentialsDialog } from "@/components/CloudBackupCredentialsDialog";
import { Button } from "@/components/ui/button";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Called after non-secret cloud_backup fields are saved. */
  onSaved?: (config: AppConfig) => void;
};

const DEFAULT_CLOUD: CloudBackupConfig = {
  enabled: false,
  endpoint: "",
  region: "us-east-1",
  bucket: "",
  prefix: "rubyquill/",
  frequency: "6h",
  keep: 14,
  path_style: true,
  credentials_configured: false,
};

export function CloudBackupSettingsDialog({
  open,
  onOpenChange,
  onSaved,
}: Props) {
  const [cloud, setCloud] = useState<CloudBackupConfig>({ ...DEFAULT_CLOUD });
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testMsg, setTestMsg] = useState<string | null>(null);
  const [credsOpen, setCredsOpen] = useState(false);
  const [clearing, setClearing] = useState(false);

  const refreshConfigured = async () => {
    const r = await api.getAppConfig();
    const cb = r.config.cloud_backup ?? {};
    setCloud((c) => ({
      ...c,
      ...cb,
      credentials_configured: Boolean(cb.credentials_configured),
    }));
  };

  useEffect(() => {
    if (!open) return;
    setError(null);
    setTestMsg(null);
    void api
      .getAppConfig()
      .then((r) => {
        setCloud({
          ...DEFAULT_CLOUD,
          ...(r.config.cloud_backup ?? {}),
        });
      })
      .catch((e: Error) => setError(e.message));
  }, [open]);

  const patch = (p: Partial<CloudBackupConfig>) =>
    setCloud((c) => ({ ...c, ...p }));

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      const res = await api.putAppConfig({
        cloud_backup: {
          enabled: Boolean(cloud.enabled),
          endpoint: String(cloud.endpoint ?? ""),
          region: String(cloud.region ?? "us-east-1"),
          bucket: String(cloud.bucket ?? ""),
          prefix: String(cloud.prefix ?? "rubyquill/"),
          frequency: String(cloud.frequency ?? "6h"),
          keep: Number(cloud.keep ?? 14),
          path_style: Boolean(cloud.path_style ?? true),
        },
      });
      onSaved?.(res.config);
      onOpenChange(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  const test = async () => {
    setTesting(true);
    setTestMsg(null);
    setError(null);
    try {
      // Persist non-secret fields first so the probe matches the form
      await api.putAppConfig({
        cloud_backup: {
          enabled: Boolean(cloud.enabled),
          endpoint: String(cloud.endpoint ?? ""),
          region: String(cloud.region ?? "us-east-1"),
          bucket: String(cloud.bucket ?? ""),
          prefix: String(cloud.prefix ?? "rubyquill/"),
          frequency: String(cloud.frequency ?? "6h"),
          keep: Number(cloud.keep ?? 14),
          path_style: Boolean(cloud.path_style ?? true),
        },
      });
      const res = await api.testCloudBackup();
      setTestMsg(res.ok ? res.detail || "Connection OK" : res.detail || "Failed");
      if (!res.ok) setError(res.detail || "Cloud backup test failed");
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(msg);
      setTestMsg(msg);
    } finally {
      setTesting(false);
    }
  };

  const clearCreds = async () => {
    if (!window.confirm("Clear stored cloud backup credentials?")) return;
    setClearing(true);
    setError(null);
    try {
      await api.deleteCloudBackupCredentials();
      await refreshConfigured();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setClearing(false);
    }
  };

  const field = (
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
            patch({ [key]: Number.isFinite(n) ? n : raw } as Partial<CloudBackupConfig>);
          } else {
            patch({ [key]: raw } as Partial<CloudBackupConfig>);
          }
        }}
      />
      {hint ? <span className="text-xs text-ink-500">{hint}</span> : null}
    </label>
  );

  return (
    <>
      <Dialog.Root open={open} onOpenChange={onOpenChange}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex max-h-[90vh] w-[min(28rem,92vw)] -translate-x-1/2 -translate-y-1/2 flex-col rounded-lg border border-ink-200 bg-paper shadow-lg">
            <div className="border-b border-ink-200 px-4 py-3">
              <Dialog.Title className="text-base font-semibold text-ink-800">
                Cloud backup settings
              </Dialog.Title>
              <Dialog.Description className="mt-1 text-xs text-ink-500">
                S3-compatible offsite copies of the project backup zip.
              </Dialog.Description>
            </div>
            <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-4">
              {field(
                "endpoint",
                "Endpoint",
                "Empty for AWS; set for MinIO / B2 / custom"
              )}
              {field("region", "Region")}
              {field("bucket", "Bucket")}
              {field("prefix", "Key prefix", "e.g. rubyquill/")}
              {field(
                "frequency",
                "Frequency",
                "e.g. 6h while open as lock holder; 0 or 0s = on-demand only"
              )}
              {field(
                "keep",
                "Keep count",
                "Oldest beyond this are deleted",
                "number"
              )}
              <label className="flex items-center gap-2 text-sm text-ink-700">
                <input
                  type="checkbox"
                  checked={Boolean(cloud.path_style)}
                  onChange={(e) => patch({ path_style: e.target.checked })}
                />
                Path-style preference (informational; SDK picks AWS
                virtual-hosted vs custom path-style)
              </label>

              <div className="rounded border border-ink-200 bg-ink-50 p-2.5">
                <p className="text-sm text-ink-700">
                  Credentials:{" "}
                  <span className="font-medium text-ink-900">
                    {cloud.credentials_configured ? "Set" : "Not set"}
                  </span>
                </p>
                <div className="mt-2 flex flex-wrap gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setCredsOpen(true)}
                  >
                    Set credentials…
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={clearing || !cloud.credentials_configured}
                    onClick={() => void clearCreds()}
                  >
                    {clearing ? "Clearing…" : "Clear"}
                  </Button>
                </div>
              </div>

              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={testing}
                  onClick={() => void test()}
                >
                  {testing ? "Testing…" : "Test connection"}
                </Button>
                {testMsg ? (
                  <span className="text-xs text-ink-600">{testMsg}</span>
                ) : null}
              </div>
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
                disabled={saving}
                onClick={() => void save()}
              >
                {saving ? "Saving…" : "Save"}
              </Button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <CloudBackupCredentialsDialog
        open={credsOpen}
        onOpenChange={setCredsOpen}
        onSaved={() => {
          void refreshConfigured().catch((e: Error) => setError(e.message));
        }}
      />
    </>
  );
}
