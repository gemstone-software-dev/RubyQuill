import type { Editor } from "@tiptap/react";
import { Step } from "@tiptap/pm/transform";

/**
 * Replay trailing WAL ProseMirror steps onto the current editor document.
 * Call after setContent(checkpoint HTML). Failures are logged and skipped per-step.
 */
export function replayWalSteps(editor: Editor, steps: unknown[]): number {
  if (!steps.length) return 0;
  const schema = editor.state.schema;
  let applied = 0;
  let { tr } = editor.state;
  for (const raw of steps) {
    try {
      const step = Step.fromJSON(schema, raw);
      const result = tr.maybeStep(step);
      if (result.failed) {
        console.warn("WAL step failed:", result.failed, raw);
        continue;
      }
      applied += 1;
    } catch (err) {
      console.warn("WAL step parse/apply error:", err, raw);
    }
  }
  if (applied > 0) {
    editor.view.dispatch(tr);
  }
  return applied;
}
