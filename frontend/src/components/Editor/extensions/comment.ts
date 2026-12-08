import { Mark, mergeAttributes } from "@tiptap/core";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    comment: {
      setComment: (note?: string) => ReturnType;
      unsetComment: () => ReturnType;
    };
  }
}

export const Comment = Mark.create({
  name: "comment",
  // Above Bold/Italic (100) so comments wrap formatting marks in HTML.
  priority: 1000,

  addAttributes() {
    return {
      note: {
        default: "",
        parseHTML: (el) => el.getAttribute("data-rq-comment") || "",
        renderHTML: (attrs) => {
          const note = String(attrs.note || "");
          return {
            "data-rq-comment": note,
            ...(note ? { title: note } : {}),
          };
        },
      },
    };
  },

  parseHTML() {
    return [{ tag: "mark[data-rq-comment]" }];
  },

  renderHTML({ HTMLAttributes }) {
    return [
      "mark",
      mergeAttributes(HTMLAttributes, { class: "rq-comment" }),
      0,
    ];
  },

  addCommands() {
    return {
      setComment:
        (note = "note") =>
        ({ commands }) =>
          commands.setMark(this.name, { note }),
      unsetComment:
        () =>
        ({ chain }) =>
          // Expand to the whole comment mark so caret/partial selections
          // remove the full highlight instead of splitting it.
          chain().extendMarkRange(this.name).unsetMark(this.name).run(),
    };
  },
});
