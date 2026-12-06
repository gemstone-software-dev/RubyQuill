import {
  useTheme,
  THEME_PREFERENCES,
  type EditPage,
  type ThemePreference,
} from "@/lib/theme";
import { cn } from "@/lib/utils";

type Props = {
  className?: string;
  /** When true, hide the edit-page toggle (e.g. non-editor surfaces). */
  hideEditToggle?: boolean;
};

export function ThemeToggle({ className, hideEditToggle }: Props) {
  const { preference, editPage, darkChrome, setPreference, setEditPage } =
    useTheme();

  return (
    <div className={cn("flex items-center gap-1.5", className)}>
      <label className="sr-only" htmlFor="rq-theme-pref">
        Theme
      </label>
      <select
        id="rq-theme-pref"
        value={preference}
        title="Theme"
        aria-label="Theme"
        className="h-7 rounded-md border border-ink-200 bg-paper px-1.5 text-xs text-ink-800 outline-none focus:border-ink-500"
        onChange={(e) =>
          setPreference(e.target.value as ThemePreference)
        }
      >
        {THEME_PREFERENCES.map(({ id, label, title }) => (
          <option key={id} value={id} title={title}>
            {label}
          </option>
        ))}
      </select>

      {!hideEditToggle && darkChrome ? (
        <div
          role="group"
          aria-label="Editor page"
          className="inline-flex items-center rounded-md border border-ink-200 bg-paper-muted p-0.5"
        >
          <EditSegment
            id="light"
            label="Light edit"
            title="Cream editor page"
            active={editPage === "light"}
            onSelect={setEditPage}
          />
          <EditSegment
            id="dark"
            label="Dark edit"
            title="Dark editor page"
            active={editPage === "dark"}
            onSelect={setEditPage}
          />
        </div>
      ) : null}
    </div>
  );
}

function EditSegment({
  id,
  label,
  title,
  active,
  onSelect,
}: {
  id: EditPage;
  label: string;
  title: string;
  active: boolean;
  onSelect: (page: EditPage) => void;
}) {
  return (
    <button
      type="button"
      title={title}
      aria-label={title}
      aria-pressed={active}
      onClick={() => onSelect(id)}
      className={cn(
        "rounded px-2 py-1 text-xs font-medium transition-colors",
        active
          ? "bg-paper text-ink-900 shadow-sm"
          : "text-ink-500 hover:text-ink-800"
      )}
    >
      {label}
    </button>
  );
}
