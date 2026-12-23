import { Mark, mergeAttributes } from "@tiptap/core";
import { Plugin } from "@tiptap/pm/state";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    characterStyle: {
      setCharacterStyle: (styleId: string) => ReturnType;
      unsetCharacterStyle: () => ReturnType;
    };
  }
}

function inMonoContext(editor: {
  isActive: (name: string) => boolean;
  getAttributes: (name: string) => Record<string, unknown>;
}): boolean {
  if (editor.isActive("code") || editor.isActive("codeBlock")) return true;
  return editor.getAttributes("characterStyle").styleId === "code";
}

export const CharacterStyle = Mark.create({
  name: "characterStyle",
  // Above Bold/Italic (100) so char styles wrap formatting marks in HTML.
  priority: 1000,

  addAttributes() {
    return {
      styleId: {
        default: null,
        parseHTML: (element) => {
          const tagged = element.getAttribute("data-rq-char-style");
          if (tagged) return tagged;
          if (
            element.tagName.toLowerCase() === "code" &&
            element.parentElement?.tagName.toLowerCase() !== "pre"
          ) {
            return "code";
          }
          return null;
        },
        renderHTML: (attributes) => {
          if (!attributes.styleId) return {};
          return { "data-rq-char-style": attributes.styleId };
        },
      },
    };
  },

  parseHTML() {
    return [
      { tag: "span[data-rq-char-style]" },
      {
        tag: "code",
        getAttrs: (element) =>
          element.parentElement?.tagName.toLowerCase() === "pre" ? false : {},
      },
    ];
  },

  renderHTML({ HTMLAttributes }) {
    const tag = HTMLAttributes["data-rq-char-style"] === "code" ? "code" : "span";
    return [
      tag,
      mergeAttributes(HTMLAttributes, {
        class: tag === "code" ? "rq-char-code" : "rq-char-style",
      }),
      0,
    ];
  },

  addProseMirrorPlugins() {
    const editor = this.editor;
    return [
      new Plugin({
        props: {
          handleTextInput: (view, from, to, text) => {
            if (!inMonoContext(editor)) return false;
            view.dispatch(view.state.tr.insertText(text, from, to).scrollIntoView());
            return true;
          },
        },
      }),
    ];
  },

  addCommands() {
    return {
      setCharacterStyle:
        (styleId: string) =>
        ({ chain }) =>
          chain().unsetMark("code").setMark(this.name, { styleId }).run(),
      unsetCharacterStyle:
        () =>
        ({ chain }) =>
          chain().unsetMark(this.name).unsetMark("code").run(),
    };
  },
});
