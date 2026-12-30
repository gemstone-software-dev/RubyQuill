import { api } from "@/api/client";
import type { OpenProjectResult } from "@/api/types";

/** Open a project, prompting when this machine has no revision history yet. */
export async function openProjectReady(
  slug: string,
  sessionId: string | undefined,
  tabId: string
): Promise<OpenProjectResult> {
  let result = await api.openProject(slug, sessionId, tabId);
  if (!result.history_missing) return result;
  const startNew = window.confirm(
    "Revision history for this project is not on this computer yet. " +
      "Wait for the folder to finish syncing, then open it again.\n\n" +
      "OK starts a new history on this computer. Cancel keeps the project closed."
  );
  if (!startNew) {
    throw new Error("Waiting for revision history to sync.");
  }
  await api.confirmProjectHistory(slug);
  result = await api.openProject(slug, sessionId, tabId);
  return result;
}
