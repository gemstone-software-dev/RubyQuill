import { Node, mergeAttributes } from "@tiptap/core";

export type SceneDividerAttrs = {
  prevScene: string;
  nextScene: string;
  nextTitle: string;
  breakKind: "normal" | "major";
  majorBreakId: string;
};

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    sceneDivider: {
      insertSceneDivider: (attrs?: Partial<SceneDividerAttrs>) => ReturnType;
      toggleSceneDividerKind: () => ReturnType;
    };
  }
}

export const SceneDivider = Node.create({
  name: "sceneDivider",
  group: "block",
  atom: true,
  selectable: true,
  isolating: true,

  addAttributes() {
    return {
      prevScene: {
        default: "",
        parseHTML: (el) => el.getAttribute("data-rq-prev-scene") || "",
        renderHTML: (attrs) => ({ "data-rq-prev-scene": attrs.prevScene || "" }),
      },
      nextScene: {
        default: "",
        parseHTML: (el) => el.getAttribute("data-rq-next-scene") || "",
        renderHTML: (attrs) => ({ "data-rq-next-scene": attrs.nextScene || "" }),
      },
      nextTitle: {
        default: "",
        parseHTML: (el) => el.getAttribute("data-rq-next-title") || "",
        renderHTML: (attrs) => ({ "data-rq-next-title": attrs.nextTitle || "" }),
      },
      breakKind: {
        default: "normal",
        parseHTML: (el) =>
          el.getAttribute("data-rq-break-kind") === "major" ? "major" : "normal",
        renderHTML: (attrs) => ({
          "data-rq-break-kind": attrs.breakKind === "major" ? "major" : "normal",
        }),
      },
      majorBreakId: {
        default: "",
        parseHTML: (el) => el.getAttribute("data-rq-major-break-id") || "",
        renderHTML: (attrs) => ({
          "data-rq-major-break-id": attrs.majorBreakId || "",
        }),
      },
    };
  },

  parseHTML() {
    return [{ tag: "div.rq-scene-divider" }];
  },

  renderHTML({ HTMLAttributes, node }) {
    const major = node.attrs.breakKind === "major";
    return [
      "div",
      mergeAttributes(HTMLAttributes, { class: "rq-scene-divider" }),
      ["hr", { "data-rq-break": major ? "major" : "minor" }],
    ];
  },

  addCommands() {
    return {
      insertSceneDivider:
        (attrs = {}) =>
        ({ commands }) =>
          commands.insertContent({
            type: this.name,
            attrs: {
              prevScene: "",
              nextScene: "",
              nextTitle: "",
              breakKind: "normal",
              majorBreakId: "",
              ...attrs,
            },
          }),
      toggleSceneDividerKind:
        () =>
        ({ state, commands }) => {
          const { selection } = state;
          const node = state.doc.nodeAt(selection.from);
          if (!node || node.type.name !== this.name) return false;
          const next = node.attrs.breakKind === "major" ? "normal" : "major";
          return commands.updateAttributes(this.name, {
            breakKind: next,
            majorBreakId: next === "major" ? node.attrs.majorBreakId : "",
          });
        },
    };
  },

  addKeyboardShortcuts() {
    return {
      Backspace: ({ editor }) => {
        const { selection } = editor.state;
        if (!selection.empty) return false;
        const $from = selection.$from;
        const before = $from.nodeBefore;
        if (before?.type.name === this.name) {
          return editor.commands.deleteRange({
            from: $from.pos - before.nodeSize,
            to: $from.pos,
          });
        }
        return false;
      },
      Delete: ({ editor }) => {
        const { selection } = editor.state;
        if (!selection.empty) return false;
        const $from = selection.$from;
        const after = $from.nodeAfter;
        if (after?.type.name === this.name) {
          return editor.commands.deleteRange({
            from: $from.pos,
            to: $from.pos + after.nodeSize,
          });
        }
        return false;
      },
    };
  },
});

export function sceneIdAtPos(
  editor: { state: { doc: { descendants: Function; content: { size: number } } } },
  pos: number,
  firstSceneId: string
): string {
  let current = firstSceneId;
  editor.state.doc.descendants((node: { type: { name: string }; attrs: SceneDividerAttrs; nodeSize: number }, offset: number) => {
    if (offset >= pos) return false;
    if (node.type.name === "sceneDivider") {
      current = node.attrs.nextScene || current;
    }
    return true;
  });
  return current;
}
