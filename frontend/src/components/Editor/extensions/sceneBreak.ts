import { Node, mergeAttributes } from "@tiptap/core";

export type SceneBreakKind = "spacer" | "minor" | "major" | "page";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    sceneBreak: {
      insertSceneBreak: (kind?: SceneBreakKind) => ReturnType;
    };
  }
}

function normalizeBreakKind(raw: string | null): SceneBreakKind {
  if (raw === "none" || raw === "spacer") return "spacer";
  if (raw === "major") return "major";
  if (raw === "minor") return "minor";
  if (raw === "page") return "page";
  return "spacer";
}

export const SceneBreak = Node.create({
  name: "sceneBreak",
  group: "block",
  atom: true,
  selectable: true,

  addAttributes() {
    return {
      kind: {
        default: "spacer",
        parseHTML: (el) => normalizeBreakKind(el.getAttribute("data-rq-break")),
        renderHTML: (attrs) => ({
          "data-rq-break": attrs.kind === "none" ? "spacer" : attrs.kind,
        }),
      },
    };
  },

  parseHTML() {
    // StarterKit's HorizontalRule also matches <hr>. Higher priority keeps
    // data-rq-break (spacer/page) instead of collapsing to a bare rule.
    return [{ tag: "hr[data-rq-break]", priority: 100 }];
  },

  renderHTML({ HTMLAttributes }) {
    const kind = normalizeBreakKind(
      (HTMLAttributes["data-rq-break"] as string) || "spacer"
    );
    return [
      "hr",
      mergeAttributes(HTMLAttributes, { "data-rq-break": kind }),
    ];
  },

  addCommands() {
    return {
      insertSceneBreak:
        (kind: SceneBreakKind = "spacer") =>
        ({ commands }) =>
          commands.insertContent({
            type: this.name,
            attrs: { kind },
          }),
    };
  },
});
