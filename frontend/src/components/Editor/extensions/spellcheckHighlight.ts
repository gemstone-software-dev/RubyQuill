import { Extension, type Editor } from "@tiptap/core";
import { Plugin, PluginKey } from "@tiptap/pm/state";
import { Decoration, DecorationSet } from "@tiptap/pm/view";
import type { Node as PMNode } from "@tiptap/pm/model";
import { api } from "@/api/client";

export type SpellcheckHighlightStorage = {
  projectSlug: string;
  misspelled: Set<string>;
  timer: number | null;
  seq: number;
};

declare module "@tiptap/core" {
  interface Storage {
    spellcheckHighlight: SpellcheckHighlightStorage;
  }
}

const pluginKey = new PluginKey<DecorationSet>("spellcheckHighlight");
const WORD_RE = /[A-Za-z][A-Za-z'\u2019-]*/g;
const CHECK_DELAY_MS = 400;

type WordHit = { stem: string; from: number; to: number };

function stemWord(word: string): string {
  return word.replace(/\u2019/g, "'").replace(/'s$/i, "");
}

function collectWords(doc: PMNode): WordHit[] {
  const hits: WordHit[] = [];
  doc.descendants((node, pos) => {
    if (node.type.name === "codeBlock") return false;
    if (!node.isTextblock) return;
    let offset = 0;
    node.forEach((child) => {
      if (child.isText && child.text) {
        WORD_RE.lastIndex = 0;
        let match: RegExpExecArray | null;
        while ((match = WORD_RE.exec(child.text))) {
          const stem = stemWord(match[0]);
          if (stem.length <= 1) continue;
          hits.push({
            stem,
            from: pos + 1 + offset + match.index,
            to: pos + 1 + offset + match.index + match[0].length,
          });
        }
      }
      offset += child.nodeSize;
    });
    return false;
  });
  return hits;
}

function buildDecorations(doc: PMNode, misspelled: Set<string>): DecorationSet {
  if (!misspelled.size) return DecorationSet.empty;
  const decorations: ReturnType<typeof Decoration.inline>[] = [];
  for (const hit of collectWords(doc)) {
    if (!misspelled.has(hit.stem.toLowerCase())) continue;
    decorations.push(
      Decoration.inline(hit.from, hit.to, {
        class: "rq-spell-miss",
      })
    );
  }
  return DecorationSet.create(doc, decorations);
}

function storageOf(editor: Editor): SpellcheckHighlightStorage | undefined {
  return editor.storage.spellcheckHighlight as
    | SpellcheckHighlightStorage
    | undefined;
}

function scheduleCheck(editor: Editor) {
  const storage = storageOf(editor);
  if (!storage) return;
  if (storage.timer != null) window.clearTimeout(storage.timer);
  storage.timer = window.setTimeout(() => {
    storage.timer = null;
    void runCheck(editor);
  }, CHECK_DELAY_MS);
}

async function runCheck(editor: Editor) {
  const storage = storageOf(editor);
  if (!storage || !storage.projectSlug || editor.isDestroyed) return;
  const seq = ++storage.seq;
  const stems = [
    ...new Set(collectWords(editor.state.doc).map((hit) => hit.stem)),
  ];
  if (!stems.length) {
    storage.misspelled = new Set();
    editor.view.dispatch(editor.state.tr.setMeta(pluginKey, true));
    return;
  }
  try {
    const result = await api.spellcheck(storage.projectSlug, stems);
    if (editor.isDestroyed || storage.seq !== seq) return;
    storage.misspelled = new Set(
      result.misspelled.map((miss) => miss.word.toLowerCase())
    );
    editor.view.dispatch(editor.state.tr.setMeta(pluginKey, true));
  } catch {
    // Keep the last successful marks if a check fails.
  }
}

export const SpellcheckHighlight = Extension.create<{ projectSlug: string }>({
  name: "spellcheckHighlight",

  addOptions() {
    return { projectSlug: "" };
  },

  addStorage() {
    return {
      projectSlug: this.options.projectSlug,
      misspelled: new Set<string>(),
      timer: null,
      seq: 0,
    } satisfies SpellcheckHighlightStorage;
  },

  addProseMirrorPlugins() {
    const extension = this;
    return [
      new Plugin({
        key: pluginKey,
        state: {
          init: (_, state) =>
            buildDecorations(
              state.doc,
              (extension.storage as SpellcheckHighlightStorage).misspelled
            ),
          apply(tr, old) {
            const storage = extension.storage as SpellcheckHighlightStorage;
            if (!tr.docChanged && !tr.getMeta(pluginKey)) {
              return old.map(tr.mapping, tr.doc);
            }
            return buildDecorations(tr.doc, storage.misspelled);
          },
        },
        props: {
          decorations(state) {
            return pluginKey.getState(state);
          },
        },
        view() {
          const editor = extension.editor;
          scheduleCheck(editor);
          return {
            update(next, prev) {
              if (next.state.doc !== prev.doc) scheduleCheck(editor);
            },
            destroy() {
              const storage = extension.storage as SpellcheckHighlightStorage;
              if (storage.timer != null) window.clearTimeout(storage.timer);
            },
          };
        },
      }),
    ];
  },
});

export function refreshSpellcheckHighlight(
  editor: Editor,
  projectSlug?: string
) {
  const storage = storageOf(editor);
  if (!storage) return;
  if (projectSlug != null) storage.projectSlug = projectSlug;
  scheduleCheck(editor);
}
