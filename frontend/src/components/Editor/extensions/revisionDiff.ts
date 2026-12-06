import { Extension, type Editor } from "@tiptap/core";
import { Plugin, PluginKey } from "@tiptap/pm/state";
import { Decoration, DecorationSet } from "@tiptap/pm/view";
import type { DiffChange } from "@/lib/revisionDiff";

export type RevisionDiffStorage = {
  changes: DiffChange[];
  hoverId: string | null;
  active: boolean;
};

declare module "@tiptap/core" {
  interface Storage {
    revisionDiff: RevisionDiffStorage;
  }
}

const pluginKey = new PluginKey("revisionDiff");

function buildDecorations(
  doc: Parameters<typeof DecorationSet.create>[0],
  changes: DiffChange[],
  hoverId: string | null
): DecorationSet {
  const decorations: ReturnType<typeof Decoration.inline>[] = [];
  for (const ch of changes) {
    const hover = hoverId === ch.id ? " rq-diff-hover" : "";
    if (
      (ch.type === "delete" || ch.type === "replace") &&
      ch.delText &&
      typeof ch.delPos === "number"
    ) {
      const pos = Math.max(0, Math.min(ch.delPos, doc.content.size));
      decorations.push(
        Decoration.widget(
          pos,
          () => {
            const el = document.createElement("span");
            el.className = `rq-diff-del${hover}`;
            el.dataset.rqChangeId = ch.id;
            el.textContent = ch.delText ?? "";
            el.title = "Click to revert this change";
            return el;
          },
          { side: -1, key: `del-${ch.id}` }
        )
      );
    }
    if (
      (ch.type === "insert" || ch.type === "replace") &&
      typeof ch.insFrom === "number" &&
      typeof ch.insTo === "number" &&
      ch.insFrom < ch.insTo
    ) {
      const from = Math.max(0, Math.min(ch.insFrom, doc.content.size));
      const to = Math.max(from, Math.min(ch.insTo, doc.content.size));
      if (from < to) {
        decorations.push(
          Decoration.inline(from, to, {
            class: `rq-diff-ins${hover}`,
            "data-rq-change-id": ch.id,
            title: "Click to revert this change",
          })
        );
      }
    }
  }
  return DecorationSet.create(doc, decorations);
}

function revertChange(editor: Editor, change: DiffChange): boolean {
  const { state } = editor;
  let tr = state.tr;
  if (change.type === "insert" && change.insFrom != null && change.insTo != null) {
    tr = tr.delete(change.insFrom, change.insTo);
  } else if (
    change.type === "delete" &&
    change.delText &&
    change.delPos != null
  ) {
    tr = tr.insertText(change.delText, change.delPos);
  } else if (change.type === "replace") {
    if (change.insFrom != null && change.insTo != null) {
      tr = tr.delete(change.insFrom, change.insTo);
    }
    const insertAt = change.insFrom ?? change.delPos ?? tr.selection.from;
    if (change.delText) {
      tr = tr.insertText(change.delText, insertAt);
    }
  } else {
    return false;
  }
  editor.view.dispatch(tr.scrollIntoView());
  return true;
}

export const RevisionDiff = Extension.create({
  name: "revisionDiff",

  addStorage() {
    return {
      changes: [] as DiffChange[],
      hoverId: null,
      active: false,
    } satisfies RevisionDiffStorage;
  },

  addProseMirrorPlugins() {
    const extension = this;
    return [
      new Plugin({
        key: pluginKey,
        state: {
          init: () => DecorationSet.empty,
          apply(tr, old, _oldState, newState) {
            const meta = tr.getMeta("revisionDiff") as
              | { refresh?: boolean; hoverId?: string | null }
              | undefined;
            const storage = extension.storage as RevisionDiffStorage;
            if (meta?.hoverId !== undefined) {
              storage.hoverId = meta.hoverId;
            }
            if (!storage.active) return DecorationSet.empty;
            if (meta?.refresh || tr.docChanged || meta?.hoverId !== undefined) {
              return buildDecorations(
                newState.doc,
                storage.changes,
                storage.hoverId
              );
            }
            return old.map(tr.mapping, tr.doc);
          },
        },
        props: {
          decorations(state) {
            return pluginKey.getState(state);
          },
          handleDOMEvents: {
            mouseover(_view, event) {
              const el = (event.target as HTMLElement | null)?.closest?.(
                "[data-rq-change-id]"
              ) as HTMLElement | null;
              const id = el?.dataset?.rqChangeId ?? null;
              const storage = extension.storage as RevisionDiffStorage;
              if (storage.hoverId === id) return false;
              storage.hoverId = id;
              extension.editor.view.dispatch(
                extension.editor.state.tr.setMeta("revisionDiff", {
                  hoverId: id,
                })
              );
              return false;
            },
            mouseout(_view, event) {
              const related = event.relatedTarget as HTMLElement | null;
              if (related?.closest?.("[data-rq-change-id]")) return false;
              const storage = extension.storage as RevisionDiffStorage;
              if (!storage.hoverId) return false;
              storage.hoverId = null;
              extension.editor.view.dispatch(
                extension.editor.state.tr.setMeta("revisionDiff", {
                  hoverId: null,
                })
              );
              return false;
            },
            click(_view, event) {
              const el = (event.target as HTMLElement | null)?.closest?.(
                "[data-rq-change-id]"
              ) as HTMLElement | null;
              const id = el?.dataset?.rqChangeId;
              if (!id) return false;
              const storage = extension.storage as RevisionDiffStorage;
              const change = storage.changes.find((c) => c.id === id);
              if (!change) return false;
              event.preventDefault();
              revertChange(extension.editor, change);
              // Drop reverted change and refresh (caller may recompute fully).
              storage.changes = storage.changes.filter((c) => c.id !== id);
              extension.editor.view.dispatch(
                extension.editor.state.tr.setMeta("revisionDiff", {
                  refresh: true,
                })
              );
              return true;
            },
          },
        },
      }),
    ];
  },
});

export function setRevisionDiff(
  editor: Editor,
  changes: DiffChange[],
  active: boolean
) {
  const storage = editor.storage.revisionDiff as RevisionDiffStorage | undefined;
  if (!storage) return;
  storage.changes = changes;
  storage.active = active;
  storage.hoverId = null;
  editor.view.dispatch(
    editor.state.tr.setMeta("revisionDiff", { refresh: true, hoverId: null })
  );
}

export function clearRevisionDiff(editor: Editor) {
  setRevisionDiff(editor, [], false);
}
