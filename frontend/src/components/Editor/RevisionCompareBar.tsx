import type { RestorePoint } from "@/api/types";
import { formatUtcLocal } from "@/lib/formatUtcLocal";
import { Button } from "@/components/ui/button";

type Props = {
  points: RestorePoint[];
  tipId: string | null;
  baseId: string | null;
  busy?: boolean;
  changeCount: number;
  onSelectBase: (id: string) => void;
  onRestoreScene: () => void;
  onDone: () => void;
};

function labelFor(p: RestorePoint): string {
  const when = formatUtcLocal(p.created_at);
  const reason = p.label?.trim() || p.reason;
  return `${when} · ${reason} · ${p.created_by}`;
}

export function RevisionCompareBar({
  points,
  tipId,
  baseId,
  busy,
  changeCount,
  onSelectBase,
  onRestoreScene,
  onDone,
}: Props) {
  const older = points.filter((p) => p.id !== tipId);

  return (
    <div className="flex flex-wrap items-center gap-2 border-b border-ink-200 bg-paper-muted px-3 py-2 text-xs text-ink-700">
      <span className="font-medium text-ink-900">Revision Compare</span>
      <label className="flex items-center gap-1.5">
        <span className="text-ink-500">Base</span>
        <select
          className="max-w-[22rem] rounded border border-ink-200 bg-paper px-1.5 py-1 text-ink-800"
          value={baseId ?? ""}
          disabled={busy || older.length === 0}
          onChange={(e) => onSelectBase(e.target.value)}
        >
          {older.length === 0 ? (
            <option value="">No earlier restore point</option>
          ) : (
            older.map((p) => (
              <option key={p.id} value={p.id}>
                {labelFor(p)}
              </option>
            ))
          )}
        </select>
      </label>
      <span className="text-ink-500">
        {changeCount === 0
          ? "No differences"
          : `${changeCount} change${changeCount === 1 ? "" : "s"} — click to revert`}
      </span>
      <div className="ml-auto flex items-center gap-2">
        <Button
          size="sm"
          variant="secondary"
          disabled={busy || !baseId}
          onClick={onRestoreScene}
        >
          Restore scene to base
        </Button>
        <Button size="sm" disabled={busy} onClick={onDone}>
          Done
        </Button>
      </div>
    </div>
  );
}
