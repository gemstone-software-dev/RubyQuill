import type {
  PrintSettings,
  PrintUrlMarkerStyle,
  PrintUrlMode,
  PrintUrlPlacement,
} from "@/lib/printTrim";

type Props = {
  print: PrintSettings;
  fieldClass: string;
  onChange: (next: PrintSettings) => void;
};

export function PrintUrlFields({ print, fieldClass, onChange }: Props) {
  return (
    <>
      <label className="flex flex-col gap-1">
        <span className="text-ink-700">Print URL display</span>
        <select
          className={fieldClass}
          value={print.url_mode}
          onChange={(e) => {
            const value = e.target.value;
            const url_mode: PrintUrlMode =
              value === "markdown" || value === "inline" ? value : "notes";
            onChange({ ...print, url_mode });
          }}
        >
          <option value="notes">URL notes</option>
          <option value="markdown">Link text only</option>
          <option value="inline">Replace text with the URL</option>
        </select>
        <span className="text-xs text-ink-500">
          Print PDF only. HTML and EPUB keep clickable links. Default is URL
          notes with letter markers at the end of each chapter.
        </span>
      </label>
      {print.url_mode === "notes" && (
        <>
          <label className="flex flex-col gap-1">
            <span className="text-ink-700">URL note markers</span>
            <select
              className={fieldClass}
              value={print.url_marker_style}
              onChange={(e) => {
                const url_marker_style: PrintUrlMarkerStyle =
                  e.target.value === "roman" ? "roman" : "alpha";
                onChange({ ...print, url_marker_style });
              }}
            >
              <option value="alpha">Letters (a, b, c…)</option>
              <option value="roman">Lowercase roman (i, ii, iii…)</option>
            </select>
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-ink-700">URL note placement</span>
            <select
              className={fieldClass}
              value={print.url_placement}
              onChange={(e) => {
                const url_placement: PrintUrlPlacement =
                  e.target.value === "back-matter"
                    ? "back-matter"
                    : "end-of-chapter";
                onChange({ ...print, url_placement });
              }}
            >
              <option value="end-of-chapter">End of chapter</option>
              <option value="back-matter">Back-matter Links section</option>
            </select>
          </label>
          <label
            className={`flex items-center gap-2 ${
              print.url_placement === "back-matter" ? "" : "opacity-50"
            }`}
          >
            <input
              type="checkbox"
              checked={Boolean(print.url_qr)}
              disabled={print.url_placement !== "back-matter"}
              onChange={(e) =>
                onChange({ ...print, url_qr: e.target.checked })
              }
            />
            <span>QR codes on Links page</span>
          </label>
          <span className="text-xs text-ink-500">
            Print PDF only. Adds a 20 mm code on the outer edge of each
            destination on the back-matter Links page: right on a recto,
            left on a verso. The URL text stays as a fallback.
          </span>
        </>
      )}
    </>
  );
}
