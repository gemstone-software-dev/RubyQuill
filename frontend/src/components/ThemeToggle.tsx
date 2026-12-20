import {
  useTheme,
  THEME_PREFERENCES,
  type ThemePreference,
} from "@/lib/theme";
import { Icon } from "@/components/ui/Icon";
import { cn } from "@/lib/utils";

type Props = {
  className?: string;
  /** When true, hide the light-page toggle (e.g. non-editor surfaces). */
  hideEditToggle?: boolean;
};

export function ThemeToggle({ className, hideEditToggle }: Props) {
  const { preference, editPage, darkChrome, setPreference, setEditPage } =
    useTheme();
  const lightPage = editPage === "light";

  return (
    <div className={cn("flex items-center gap-1.5", className)}>
      <label
        className="text-xs font-medium text-ink-600"
        htmlFor="rq-theme-pref"
      >
        Color scheme
      </label>
      <select
        id="rq-theme-pref"
        value={preference}
        title="Color scheme"
        aria-label="Color scheme"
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
        <button
          type="button"
          title="Light page"
          aria-label="Light page"
          aria-pressed={lightPage}
          onClick={() => setEditPage(lightPage ? "dark" : "light")}
          className={cn(
            "inline-flex h-7 w-7 items-center justify-center rounded-md border border-ink-200 text-ink-600 transition-colors hover:text-ink-900",
            lightPage
              ? "bg-paper text-ink-900 shadow-sm"
              : "bg-paper-muted"
          )}
        >
          <Icon name="light_mode" className="h-3.5 w-3.5" />
        </button>
      ) : null}
    </div>
  );
}
