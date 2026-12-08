import { Extension, type Editor } from "@tiptap/core";
import { Plugin, PluginKey } from "@tiptap/pm/state";
import { Decoration, DecorationSet } from "@tiptap/pm/view";
import type { Node as PMNode } from "@tiptap/pm/model";
import type { Annotation } from "@/api/types";

export type AnnotationHighlightItem = {
  id: string;
  body: string;
  from: number;
  to: number;
  quote: string;
  orphan?: boolean;
};

export type AnnotationHighlightStorage = {
  items: AnnotationHighlightItem[];
};

declare module "@tiptap/core" {
  interface Storage {
    annotationHighlight: AnnotationHighlightStorage;
  }
}

const pluginKey = new PluginKey<{
  decorations: DecorationSet;
  items: AnnotationHighlightItem[];
}>("annotationHighlight");

function buildDecorations(
  doc: PMNode,
  items: AnnotationHighlightItem[]
): DecorationSet {
  const decorations: ReturnType<typeof Decoration.inline>[] = [];
  const size = doc.content.size;
  for (const item of items) {
    if (item.orphan) continue;
    const from = Math.max(0, Math.min(item.from, size));
    const to = Math.max(from, Math.min(item.to, size));
    if (to <= from) continue;
    decorations.push(
      Decoration.inline(from, to, {
        class: "rq-comment",
        "data-annotation-id": item.id,
        title: item.body,
      })
    );
  }
  return DecorationSet.create(doc, decorations);
}

function findQuoteNear(
  doc: PMNode,
  quote: string,
  hintFrom: number
): { from: number; to: number } | null {
  if (!quote) return null;
  let found: { from: number; to: number } | null = null;
  let bestDist = Infinity;
  doc.descendants((node, pos) => {
    if (!node.isText || !node.text) return;
    let local = 0;
    while (local < node.text.length) {
      const at = node.text.indexOf(quote, local);
      if (at < 0) break;
      const from = pos + at;
      const to = from + quote.length;
      const dist = Math.abs(from - hintFrom);
      if (dist < bestDist) {
        bestDist = dist;
        found = { from, to };
      }
      local = at + 1;
    }
  });
  return found;
}

export function reattachAnnotations(
  doc: PMNode,
  annotations: Annotation[]
): AnnotationHighlightItem[] {
  return annotations.map((ann) => {
    const quote = ann.anchor?.quote || "";
    const from = ann.anchor?.from ?? 0;
    const to = ann.anchor?.to ?? 0;
    const size = doc.content.size;
    if (
      quote &&
      from >= 0 &&
      to > from &&
      to <= size &&
      doc.textBetween(from, to) === quote
    ) {
      return { id: ann.id, body: ann.body, from, to, quote };
    }
    if (quote) {
      const hit = findQuoteNear(doc, quote, from);
      if (hit) {
        return {
          id: ann.id,
          body: ann.body,
          from: hit.from,
          to: hit.to,
          quote,
        };
      }
    }
    return { id: ann.id, body: ann.body, from, to, quote, orphan: true };
  });
}

export const AnnotationHighlight = Extension.create({
  name: "annotationHighlight",

  addStorage() {
    return {
      items: [] as AnnotationHighlightItem[],
    } satisfies AnnotationHighlightStorage;
  },

  addProseMirrorPlugins() {
    const extension = this;
    return [
      new Plugin({
        key: pluginKey,
        state: {
          init: () => ({
            items: [] as AnnotationHighlightItem[],
            decorations: DecorationSet.empty,
          }),
          apply(tr, prev) {
            const force = tr.getMeta("annotationHighlight") as
              | AnnotationHighlightItem[]
              | true
              | undefined;
            let items = prev.items;
            if (Array.isArray(force)) {
              items = force;
              (extension.storage as AnnotationHighlightStorage).items = items;
            } else if (tr.docChanged) {
              items = items.map((item) => {
                if (item.orphan) return item;
                const from = tr.mapping.map(item.from, 1);
                const to = tr.mapping.map(item.to, -1);
                return { ...item, from, to };
              });
              (extension.storage as AnnotationHighlightStorage).items = items;
            } else if (!force) {
              return prev;
            }
            return {
              items,
              decorations: buildDecorations(tr.doc, items),
            };
          },
        },
        props: {
          decorations(state) {
            return pluginKey.getState(state)?.decorations;
          },
        },
      }),
    ];
  },
});

export function setAnnotationHighlights(
  editor: Editor,
  items: AnnotationHighlightItem[]
) {
  const storage = editor.storage
    .annotationHighlight as AnnotationHighlightStorage | undefined;
  if (storage) storage.items = items;
  editor.view.dispatch(
    editor.state.tr.setMeta("annotationHighlight", items)
  );
}

export function getAnnotationHighlights(
  editor: Editor
): AnnotationHighlightItem[] {
  const storage = editor.storage
    .annotationHighlight as AnnotationHighlightStorage | undefined;
  return storage?.items ?? [];
}

export function annotationIdAtPos(
  editor: Editor,
  pos: number
): string | null {
  const items = getAnnotationHighlights(editor);
  for (const item of items) {
    if (item.orphan) continue;
    if (pos >= item.from && pos <= item.to) return item.id;
  }
  return null;
}
