import { Button } from "@/components/ui/button";
import { emptyIsbnRow, type IsbnEntry } from "@/lib/isbns";

type Props = {
  rows: IsbnEntry[];
  fieldClass: string;
  onChange: (rows: IsbnEntry[]) => void;
};

export function IsbnListFields({ rows, fieldClass, onChange }: Props) {
  const list = rows.length ? rows : [emptyIsbnRow()];

  const update = (index: number, patch: Partial<IsbnEntry>) => {
    onChange(list.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  };

  return (
    <div className="flex flex-col gap-2">
      <span className="text-ink-700">ISBNs</span>
      {list.map((row, index) => (
        <div key={index} className="grid grid-cols-[1fr_1fr_auto] gap-2">
          <label className="flex flex-col gap-1">
            <span className="text-xs text-ink-500">Description</span>
            <input
              className={fieldClass}
              value={row.description}
              placeholder="Paperback"
              onChange={(e) => update(index, { description: e.target.value })}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-xs text-ink-500">ISBN</span>
            <input
              className={fieldClass}
              value={row.isbn}
              placeholder="978-…"
              onChange={(e) => update(index, { isbn: e.target.value })}
            />
          </label>
          <div className="flex items-end">
            <Button
              type="button"
              size="sm"
              variant="ghost"
              onClick={() => {
                const next = list.filter((_, i) => i !== index);
                onChange(next.length ? next : [emptyIsbnRow()]);
              }}
            >
              Remove
            </Button>
          </div>
        </div>
      ))}
      <div>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => onChange([...list, emptyIsbnRow()])}
        >
          Add ISBN
        </Button>
      </div>
      <span className="text-xs text-ink-500">
        Each filled ISBN prints on the copyright page. Description is optional
        (Paperback, Hardcover, Ebook, Large print, Library edition). Check
        digits are validated on save and compile.
      </span>
    </div>
  );
}
