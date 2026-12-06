import { Extension } from "@tiptap/core";

export type ListStyleId =
  | "disc"
  | "circle"
  | "square"
  | "dash"
  | "none"
  | "decimal"
  | "lower-alpha"
  | "upper-alpha"
  | "lower-roman"
  | "upper-roman";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    listStyle: {
      setListStyle: (style: ListStyleId) => ReturnType;
    };
  }
}

export const UNORDERED_STYLES: ListStyleId[] = [
  "disc",
  "circle",
  "square",
  "dash",
  "none",
];
export const ORDERED_STYLES: ListStyleId[] = [
  "decimal",
  "lower-alpha",
  "upper-alpha",
  "lower-roman",
  "upper-roman",
];

export const ListStyle = Extension.create({
  name: "listStyle",

  addGlobalAttributes() {
    return [
      {
        types: ["bulletList", "orderedList"],
        attributes: {
          listStyle: {
            default: null,
            parseHTML: (element) =>
              element.getAttribute("data-rq-list-style") || null,
            renderHTML: (attributes) => {
              if (!attributes.listStyle) return {};
              return {
                "data-rq-list-style": attributes.listStyle,
                style: `list-style-type: ${
                  attributes.listStyle === "dash" ? "'– '" : attributes.listStyle
                }`,
              };
            },
          },
        },
      },
    ];
  },

  addCommands() {
    return {
      setListStyle:
        (style: ListStyleId) =>
        ({ editor, commands }) => {
          if (UNORDERED_STYLES.includes(style)) {
            if (!editor.isActive("bulletList")) {
              commands.toggleBulletList();
            }
            return commands.updateAttributes("bulletList", {
              listStyle: style,
            });
          }
          if (!editor.isActive("orderedList")) {
            commands.toggleOrderedList();
          }
          return commands.updateAttributes("orderedList", { listStyle: style });
        },
    };
  },
});
