import { Node, mergeAttributes } from "@tiptap/core";
import { templateVarDisplay } from "@/lib/templateVars";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    templateVar: {
      insertTemplateVar: (name: string) => ReturnType;
    };
  }
}

export const TemplateVar = Node.create({
  name: "templateVar",
  group: "inline",
  inline: true,
  atom: true,
  selectable: true,

  addAttributes() {
    return {
      name: {
        default: "author",
        parseHTML: (el) =>
          (el as HTMLElement).getAttribute("data-rq-var") || "author",
        renderHTML: (attrs) => {
          if (!attrs.name) return {};
          return { "data-rq-var": attrs.name };
        },
      },
    };
  },

  parseHTML() {
    return [
      { tag: "span[data-rq-var]" },
      {
        tag: "span.rq-template-var",
      },
    ];
  },

  renderHTML({ node, HTMLAttributes }) {
    const name = String(node.attrs.name || "author");
    return [
      "span",
      mergeAttributes(HTMLAttributes, {
        class: "rq-template-var",
        "data-rq-var": name,
        contenteditable: "false",
      }),
      templateVarDisplay(name),
    ];
  },

  addCommands() {
    return {
      insertTemplateVar:
        (name: string) =>
        ({ commands }) =>
          commands.insertContent({
            type: this.name,
            attrs: { name },
          }),
    };
  },
});
