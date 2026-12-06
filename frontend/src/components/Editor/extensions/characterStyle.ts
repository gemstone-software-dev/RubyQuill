import { Mark, mergeAttributes } from "@tiptap/core";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    characterStyle: {
      setCharacterStyle: (styleId: string) => ReturnType;
      unsetCharacterStyle: () => ReturnType;
    };
  }
}

export const CharacterStyle = Mark.create({
  name: "characterStyle",
  // Above Bold/Italic (100) so char styles wrap formatting marks in HTML.
  priority: 1000,

  addAttributes() {
    return {
      styleId: {
        default: null,
        parseHTML: (element) =>
          element.getAttribute("data-rq-char-style") || null,
        renderHTML: (attributes) => {
          if (!attributes.styleId) return {};
          return { "data-rq-char-style": attributes.styleId };
        },
      },
    };
  },

  parseHTML() {
    return [{ tag: "span[data-rq-char-style]" }];
  },

  renderHTML({ HTMLAttributes }) {
    return [
      "span",
      mergeAttributes(HTMLAttributes, { class: "rq-char-style" }),
      0,
    ];
  },

  addCommands() {
    return {
      setCharacterStyle:
        (styleId: string) =>
        ({ commands }) =>
          commands.setMark(this.name, { styleId }),
      unsetCharacterStyle:
        () =>
        ({ commands }) =>
          commands.unsetMark(this.name),
    };
  },
});
