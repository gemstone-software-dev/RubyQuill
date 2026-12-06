import { Node, mergeAttributes } from "@tiptap/core";

export type SceneBreakKind = "none" | "minor" | "major";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    sceneBreak: {
      insertSceneBreak: (kind?: SceneBreakKind) => ReturnType;
    };
  }
}

export const SceneBreak = Node.create({
  name: "sceneBreak",
  group: "block",
  atom: true,
  selectable: true,

  addAttributes() {
    return {
      kind: {
        default: "minor",
        parseHTML: (el) =>
          (el.getAttribute("data-rq-break") as SceneBreakKind) || "minor",
        renderHTML: (attrs) => ({ "data-rq-break": attrs.kind }),
      },
    };
  },

  parseHTML() {
    return [{ tag: 'hr[data-rq-break]' }];
  },

  renderHTML({ HTMLAttributes }) {
    return ["hr", mergeAttributes(HTMLAttributes, { "data-rq-break": HTMLAttributes["data-rq-break"] || "minor" })];
  },

  addCommands() {
    return {
      insertSceneBreak:
        (kind: SceneBreakKind = "minor") =>
        ({ commands }) =>
          commands.insertContent({
            type: this.name,
            attrs: { kind },
          }),
    };
  },
});
