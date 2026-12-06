import { Extension, type Editor } from "@tiptap/core";
import { Plugin, PluginKey } from "@tiptap/pm/state";
import { Decoration, DecorationSet } from "@tiptap/pm/view";
import type { LoreCard } from "@/api/types";

export type LoreHighlightStorage = {
  cards: LoreCard[];
};

declare module "@tiptap/core" {
  interface Storage {
    loreHighlight: LoreHighlightStorage;
  }
}

const pluginKey = new PluginKey("loreHighlight");

function buildPattern(cards: LoreCard[]): RegExp | null {
  const terms: string[] = [];
  for (const card of cards) {
    if (card.name?.trim()) terms.push(card.name.trim());
    for (const alias of card.aliases ?? []) {
      if (alias.trim()) terms.push(alias.trim());
    }
  }
  const unique = [...new Set(terms)].sort((a, b) => b.length - a.length);
  if (!unique.length) return null;
  const alts = unique.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|");
  return new RegExp(`(?<![A-Za-z0-9_])(?:${alts})(?:['’]s)?(?![A-Za-z0-9_])`, "gi");
}

function termToCardId(cards: LoreCard[], matched: string): string | null {
  const lower = matched.replace(/['’]s$/i, "").toLowerCase();
  for (const card of cards) {
    if (card.name.trim().toLowerCase() === lower) return card.id;
    for (const alias of card.aliases ?? []) {
      if (alias.trim().toLowerCase() === lower) return card.id;
    }
  }
  return null;
}

export const LoreHighlight = Extension.create({
  name: "loreHighlight",

  addStorage() {
    return {
      cards: [] as LoreCard[],
    } satisfies LoreHighlightStorage;
  },

  addProseMirrorPlugins() {
    const extension = this;
    return [
      new Plugin({
        key: pluginKey,
        state: {
          init: () => DecorationSet.empty,
          apply(tr, old) {
            const force = tr.getMeta("loreHighlight");
            if (!force && !tr.docChanged) return old.map(tr.mapping, tr.doc);
            const cards = (extension.storage as LoreHighlightStorage).cards ?? [];
            const pattern = buildPattern(cards);
            if (!pattern) return DecorationSet.empty;
            const decorations: ReturnType<typeof Decoration.inline>[] = [];
            tr.doc.descendants((node, pos) => {
              if (!node.isText || !node.text) return;
              const text = node.text;
              pattern.lastIndex = 0;
              let match: RegExpExecArray | null;
              while ((match = pattern.exec(text))) {
                const from = pos + match.index;
                const to = from + match[0].length;
                const cardId = termToCardId(cards, match[0]);
                if (!cardId) continue;
                decorations.push(
                  Decoration.inline(from, to, {
                    class: "rq-lore-hit",
                    "data-lore-id": cardId,
                  })
                );
              }
            });
            return DecorationSet.create(tr.doc, decorations);
          },
        },
        props: {
          decorations(state) {
            return pluginKey.getState(state);
          },
        },
      }),
    ];
  },
});

export function refreshLoreHighlight(editor: Editor, cards: LoreCard[]) {
  const storage = editor.storage.loreHighlight as LoreHighlightStorage | undefined;
  if (storage) storage.cards = cards;
  editor.view.dispatch(editor.state.tr.setMeta("loreHighlight", true));
}
