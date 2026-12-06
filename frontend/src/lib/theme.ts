import { useCallback, useEffect, useSyncExternalStore } from "react";

/** User chrome preference (persisted). */
export type ThemePreference = "system" | "light" | "dark";

/** Editor page when chrome resolves to dark (persisted). */
export type EditPage = "light" | "dark";

/** Resolved `data-theme` for CSS (light | dark | sepia). */
export type ResolvedTheme = "light" | "dark" | "sepia";

export const THEME_STORAGE_KEY = "rq_theme";
export const EDIT_PAGE_STORAGE_KEY = "rq_edit_page";

export const THEME_PREFERENCES: {
  id: ThemePreference;
  label: string;
  title: string;
}[] = [
  { id: "system", label: "System", title: "Match OS light/dark" },
  { id: "light", label: "Light", title: "Light UI + parchment page" },
  { id: "dark", label: "Dark", title: "Dark UI" },
];

const listeners = new Set<() => void>();

function notify() {
  listeners.forEach((l) => l());
}

export function isThemePreference(v: unknown): v is ThemePreference {
  return v === "system" || v === "light" || v === "dark";
}

export function isEditPage(v: unknown): v is EditPage {
  return v === "light" || v === "dark";
}

export function isResolvedTheme(v: unknown): v is ResolvedTheme {
  return v === "light" || v === "dark" || v === "sepia";
}

function osPrefersDark(): boolean {
  return (
    typeof window !== "undefined" &&
    !!window.matchMedia &&
    window.matchMedia("(prefers-color-scheme: dark)").matches
  );
}

/**
 * Migrate legacy single-value themes:
 * - sepia → preference dark + edit light
 * - dark / light → that preference + edit dark (for dark)
 * Missing → system
 */
export function migrateThemeStorage(): void {
  try {
    const raw = localStorage.getItem(THEME_STORAGE_KEY);
    if (raw === "sepia") {
      localStorage.setItem(THEME_STORAGE_KEY, "dark");
      if (!localStorage.getItem(EDIT_PAGE_STORAGE_KEY)) {
        localStorage.setItem(EDIT_PAGE_STORAGE_KEY, "light");
      }
      return;
    }
    if (raw === "dark" || raw === "light") {
      // Already a valid preference; leave edit page as-is or default later.
      return;
    }
    if (raw === "system") return;
    // Unknown / null: leave unset so preference reads as system.
  } catch {
    /* ignore */
  }
}

export function getStoredPreference(): ThemePreference | null {
  try {
    const raw = localStorage.getItem(THEME_STORAGE_KEY);
    if (raw === "sepia") return "dark"; // unread migrate edge
    return isThemePreference(raw) ? raw : null;
  } catch {
    return null;
  }
}

export function getStoredEditPage(): EditPage | null {
  try {
    const raw = localStorage.getItem(EDIT_PAGE_STORAGE_KEY);
    return isEditPage(raw) ? raw : null;
  } catch {
    return null;
  }
}

export function getPreference(): ThemePreference {
  return getStoredPreference() ?? "system";
}

export function getEditPage(): EditPage {
  return getStoredEditPage() ?? "dark";
}

export function resolveChrome(preference: ThemePreference): "light" | "dark" {
  if (preference === "light") return "light";
  if (preference === "dark") return "dark";
  return osPrefersDark() ? "dark" : "light";
}

export function resolveTheme(
  preference: ThemePreference = getPreference(),
  editPage: EditPage = getEditPage()
): ResolvedTheme {
  const chrome = resolveChrome(preference);
  if (chrome === "light") return "light";
  return editPage === "light" ? "sepia" : "dark";
}

export function getAppliedTheme(): ResolvedTheme {
  if (typeof document === "undefined") return "light";
  const attr = document.documentElement.dataset.theme;
  return isResolvedTheme(attr) ? attr : resolveTheme();
}

export function applyResolvedTheme(resolved: ResolvedTheme): void {
  document.documentElement.dataset.theme = resolved;
  notify();
}

/** Recompute data-theme from stored prefs (and OS if system). */
export function syncThemeFromStorage(): ResolvedTheme {
  migrateThemeStorage();
  const resolved = resolveTheme(getPreference(), getEditPage());
  applyResolvedTheme(resolved);
  return resolved;
}

export function setThemePreference(preference: ThemePreference): void {
  try {
    localStorage.setItem(THEME_STORAGE_KEY, preference);
  } catch {
    /* ignore */
  }
  syncThemeFromStorage();
}

export function setEditPage(editPage: EditPage): void {
  try {
    localStorage.setItem(EDIT_PAGE_STORAGE_KEY, editPage);
  } catch {
    /* ignore */
  }
  syncThemeFromStorage();
}

export function subscribeTheme(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export type ThemeState = {
  preference: ThemePreference;
  editPage: EditPage;
  resolved: ResolvedTheme;
  /** True when chrome is dark (edit-page toggle should show). */
  darkChrome: boolean;
};

/** Stable snapshot for useSyncExternalStore (Object.is); new object only on change. */
let cachedThemeState: ThemeState | null = null;

function getThemeState(): ThemeState {
  const preference = getPreference();
  const editPage = getEditPage();
  const resolved = getAppliedTheme();
  const darkChrome = resolveChrome(preference) === "dark";
  if (
    cachedThemeState &&
    cachedThemeState.preference === preference &&
    cachedThemeState.editPage === editPage &&
    cachedThemeState.resolved === resolved &&
    cachedThemeState.darkChrome === darkChrome
  ) {
    return cachedThemeState;
  }
  cachedThemeState = { preference, editPage, resolved, darkChrome };
  return cachedThemeState;
}

export function useTheme(): ThemeState & {
  setPreference: (p: ThemePreference) => void;
  setEditPage: (e: EditPage) => void;
} {
  const state = useSyncExternalStore(
    subscribeTheme,
    getThemeState,
    (): ThemeState => ({
      preference: "system",
      editPage: "dark",
      resolved: "light",
      darkChrome: false,
    })
  );

  const setPreference = useCallback((p: ThemePreference) => {
    setThemePreference(p);
  }, []);

  const setEdit = useCallback((e: EditPage) => {
    setEditPage(e);
  }, []);

  return {
    ...state,
    setPreference,
    setEditPage: setEdit,
  };
}

/** Boot: migrate, apply, and follow OS when preference is system. */
export function useThemeBoot(): void {
  useEffect(() => {
    syncThemeFromStorage();

    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => {
      if (getPreference() === "system") syncThemeFromStorage();
    };
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);
}
