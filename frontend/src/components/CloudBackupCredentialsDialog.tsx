import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { Icon } from "@/components/ui/Icon";
import { api } from "@/api/client";
import { Button } from "@/components/ui/button";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved?: () => void;
};

export function CloudBackupCredentialsDialog({
  open,
  onOpenChange,
  onSaved,
}: Props) {
  const [accessKeyId, setAccessKeyId] = useState("");
  const [secretAccessKey, setSecretAccessKey] = useState("");
  const [showSecret, setShowSecret] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setAccessKeyId("");
    setSecretAccessKey("");
    setShowSecret(false);
    setError(null);
  }, [open]);

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      await api.putCloudBackupCredentials({
        access_key_id: accessKeyId.trim(),
        secret_access_key: secretAccessKey.trim(),
      });
      onSaved?.();
      onOpenChange(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-[60] bg-black/40" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-[60] w-[min(24rem,92vw)] -translate-x-1/2 -translate-y-1/2 rounded-lg border border-ink-200 bg-paper shadow-lg">
          <div className="border-b border-ink-200 px-4 py-3">
            <Dialog.Title className="text-base font-semibold text-ink-800">
              Cloud backup credentials
            </Dialog.Title>
            <Dialog.Description className="mt-1 text-xs text-ink-500">
              Stored in an app-managed file (not in config.toml). Desktop builds
              may use the system keychain later.
            </Dialog.Description>
          </div>
          <div className="space-y-3 p-4">
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-ink-700">Access key ID</span>
              <input
                className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                type="text"
                autoComplete="off"
                spellCheck={false}
                value={accessKeyId}
                onChange={(e) => setAccessKeyId(e.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-ink-700">Secret access key</span>
              <div className="flex gap-1">
                <input
                  className="min-w-0 flex-1 rounded border border-ink-200 bg-paper px-2 py-1.5"
                  type={showSecret ? "text" : "password"}
                  autoComplete="new-password"
                  spellCheck={false}
                  value={secretAccessKey}
                  onChange={(e) => setSecretAccessKey(e.target.value)}
                />
                <Button
                  type="button"
                  variant="outline"
                  size="icon"
                  title={showSecret ? "Hide secret" : "Show secret"}
                  onClick={() => setShowSecret((v) => !v)}
                >
                  {showSecret ? (
                    <Icon name="visibility_off" className="h-4 w-4" />
                  ) : (
                    <Icon name="visibility" className="h-4 w-4" />
                  )}
                </Button>
              </div>
            </label>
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
              disabled={
                saving || !accessKeyId.trim() || !secretAccessKey.trim()
              }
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
