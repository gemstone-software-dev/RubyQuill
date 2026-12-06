import { useCallback, useEffect, useState } from "react";
import { api } from "@/api/client";
import type { OpenProjectResult } from "@/api/types";
import { IdeShell } from "@/components/IdeShell";
import { ProjectHome } from "@/components/ProjectHome";
import { ensureAppSession, getTabId } from "@/lib/session";
import { useThemeBoot } from "@/lib/theme";

type Session = {
  slug: string;
  title: string;
  result: OpenProjectResult;
};

export default function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [booting, setBooting] = useState(true);
  const [bootError, setBootError] = useState<string | null>(null);
  useThemeBoot();

  useEffect(() => {
    let cancelled = false;
    void ensureAppSession()
      .then(() => {
        if (cancelled) return;
        getTabId();
        setBootError(null);
        setBooting(false);
      })
      .catch((e: Error) => {
        if (cancelled) return;
        setBootError(e.message);
        setBooting(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const forceAcquire = useCallback(async () => {
    if (!session) return;
    const tabId = getTabId();
    const forced = await api.forceLock(
      session.slug,
      session.result.caller_session_id,
      tabId,
      true
    );
    try {
      const bc = new BroadcastChannel("rq-lock");
      bc.postMessage({
        type: "lock_stolen",
        slug: session.slug,
        tab_id: forced.lock.tab_id || tabId,
      });
      bc.close();
    } catch {
      /* ignore */
    }
    const result = await api.openProject(
      session.slug,
      forced.lock.session_id,
      forced.lock.tab_id || tabId
    );
    setSession({ ...session, result });
  }, [session]);

  if (booting) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-ink-100 text-sm text-ink-500">
        Starting session…
      </div>
    );
  }

  if (bootError) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-ink-100 px-6">
        <div className="w-full max-w-md space-y-3 rounded-lg border border-ink-200 bg-paper p-4">
          <p className="text-sm font-medium text-ink-900">
            Could not start a session
          </p>
          <p className="text-sm text-quill-600">{bootError}</p>
          <p className="text-xs text-ink-500">
            Try again. If it keeps failing, clear cookies for this site
            (or remove the <code className="text-ink-700">rq_session</code>{" "}
            cookie) and reload.
          </p>
          <button
            type="button"
            className="rounded-md bg-ink-900 px-3 py-1.5 text-sm text-paper"
            onClick={() => {
              setBootError(null);
              setBooting(true);
              void ensureAppSession()
                .then(() => {
                  getTabId();
                  setBootError(null);
                  setBooting(false);
                })
                .catch((e: Error) => {
                  setBootError(e.message);
                  setBooting(false);
                });
            }}
          >
            Retry
          </button>
        </div>
      </div>
    );
  }

  if (!session) {
    return (
      <ProjectHome
        onOpened={({ slug, title, result }) =>
          setSession({ slug, title, result })
        }
      />
    );
  }

  return (
    <IdeShell
      key={
        session.slug +
        ":" +
        session.result.caller_tab_id +
        ":" +
        session.result.mode
      }
      slug={session.slug}
      title={session.title}
      openResult={session.result}
      onClose={() => setSession(null)}
      onForceAcquire={forceAcquire}
      onProjectMeta={({ slug, title }) =>
        setSession((prev) => (prev ? { ...prev, slug, title } : prev))
      }
    />
  );
}
