import { useTheme, type ThemePreference } from "@/lib/theme";
import { Icon, type IconName } from "@/components/ui/Icon";
import { cn } from "@/lib/utils";

type Props = {
  className?: string;
  /** When true, hide the light-page toggle (e.g. non-editor surfaces). */
  hideEditToggle?: boolean;
};

const SCHEME_ICONS: {
  id: ThemePreference;
  icon: IconName;
  title: string;
}[] = [
  { id: "system", icon: "brightness_auto", title: "Match system" },
  { id: "light", icon: "light_mode", title: "Light" },
  { id: "dark", icon: "dark_mode", title: "Dark" },
];

function HeaderSep() {
  return <span className="mx-0.5 h-5 w-px bg-ink-200" aria-hidden />;
}

export function ThemeToggle({ className, hideEditToggle }: Props) {
  const { preference, editPage, darkChrome, setPreference, setEditPage } =
    useTheme();
  const lightPage = editPage === "light";
  const pageIsLight = !darkChrome || lightPage;
  const pageIcon: IconName = pageIsLight ? "light_page" : "dark_page";
  const pageTitle = darkChrome
    ? "Light page"
    : "Light page stays on in light chrome";

  return (
    <div className={cn("flex items-center gap-1", className)}>
      {!hideEditToggle ? (
        <>
          <button
            type="button"
            title={pageTitle}
            aria-label="Light page"
            aria-pressed={pageIsLight}
            disabled={!darkChrome}
            onClick={() => setEditPage(lightPage ? "dark" : "light")}
            className="inline-flex h-7 w-7 items-center justify-center rounded-md text-ink-600 transition-colors hover:text-ink-900 disabled:pointer-events-none disabled:opacity-50"
          >
            <Icon name={pageIcon} className="h-[22px] w-[22px]" />
          </button>
          <HeaderSep />
        </>
      ) : null}

      <div
        role="radiogroup"
        aria-label="Color scheme"
        className="flex items-center gap-0.5"
      >
        {SCHEME_ICONS.map(({ id, icon, title }) => {
          const selected = preference === id;
          return (
            <button
              key={id}
              type="button"
              role="radio"
              title={title}
              aria-label={title}
              aria-checked={selected}
              onClick={() => setPreference(id)}
              className={cn(
                "inline-flex h-7 w-7 items-center justify-center rounded-md transition-colors",
                selected
                  ? "bg-ink-800 text-paper"
                  : "text-ink-600 hover:text-ink-900"
              )}
            >
              <Icon name={icon} className="h-[22px] w-[22px]" />
            </button>
          );
        })}
      </div>
    </div>
  );
}
