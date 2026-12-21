import { Button } from "@/components/ui/button";

type Props = {
  label: string;
  value: string | null;
  emptyLabel?: string;
  clearLabel?: string;
  hint?: string;
  onChoose: () => void;
  onClear: () => void;
};

export function AssetPickField({
  label,
  value,
  emptyLabel = "None",
  clearLabel = "Clear",
  hint,
  onChoose,
  onClear,
}: Props) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-ink-700">{label}</span>
      <div className="flex items-center gap-2">
        <Button type="button" size="sm" variant="outline" onClick={onChoose}>
          Choose…
        </Button>
        {value ? (
          <>
            <span className="truncate text-xs text-ink-600">{value}</span>
            <Button type="button" size="sm" variant="ghost" onClick={onClear}>
              {clearLabel}
            </Button>
          </>
        ) : (
          <span className="text-xs text-ink-500">{emptyLabel}</span>
        )}
      </div>
      {hint ? <span className="text-xs text-ink-500">{hint}</span> : null}
    </div>
  );
}
