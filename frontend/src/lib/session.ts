const TAB_KEY = "rq.tab_id";

/** UUID when available; falls back on non-secure origins (LAN HTTP). */
export function uuidLike(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `id-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

/** Per-tab id in sessionStorage (survives reload of this tab only). */
export function getTabId(): string {
  let id = sessionStorage.getItem(TAB_KEY);
  if (!id) {
    id = uuidLike();
    sessionStorage.setItem(TAB_KEY, id);
  }
  return id;
}

export type AppSession = {
  session_id: string;
  user_id: string;
  created_at: string;
  last_seen_at: string;
  active_tab_id?: string | null;
  open_project_slug?: string | null;
};

export async function ensureAppSession(): Promise<AppSession> {
  const res = await fetch("/api/session", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
  });
  if (!res.ok) {
    let detail = "";
    try {
      const body = await res.json();
      detail =
        typeof body.detail === "string"
          ? body.detail
          : JSON.stringify(body.detail ?? body);
    } catch {
      try {
        detail = (await res.text()).slice(0, 300);
      } catch {
        /* ignore */
      }
    }
    throw new Error(
      detail
        ? `Session bootstrap failed: ${res.status} — ${detail}`
        : `Session bootstrap failed: ${res.status}`
    );
  }
  const body = (await res.json()) as { session: AppSession };
  const tabId = getTabId();
  await fetch("/api/session", {
    method: "PATCH",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ active_tab_id: tabId }),
  });
  return body.session;
}

export async function patchAppSession(body: {
  open_project_slug?: string | null;
  clear_project?: boolean;
  active_tab_id?: string;
}): Promise<void> {
  await fetch("/api/session", {
    method: "PATCH",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      active_tab_id: body.active_tab_id ?? getTabId(),
      open_project_slug: body.open_project_slug,
      clear_project: body.clear_project ?? false,
    }),
  });
}
