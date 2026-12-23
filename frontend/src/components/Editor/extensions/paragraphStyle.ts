import { Extension } from "@tiptap/core";

/** Compile chrome styles — never apply in the manuscript editor. */
export const HIDDEN_COMPILE_PARA_STYLES = new Set([
  "section_title",
  "chapter_title",
  "chapter_subtitle",
  "epigraph",
  "epigraph_author",
  "book_title",
  "book_subtitle",
  "book_author",
]);

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    paragraphStyle: {
      setParagraphStyle: (styleId: string) => ReturnType;
    };
  }
}

export const ParagraphStyle = Extension.create({
  name: "paragraphStyle",

  addGlobalAttributes() {
    return [
      {
        types: ["paragraph", "heading", "blockquote", "codeBlock"],
        attributes: {
          rqStyle: {
            default: null,
            parseHTML: (element) =>
              element.getAttribute("data-rq-style") ||
              (element.tagName.toLowerCase() === "pre" ? "typewriter" : null),
            renderHTML: (attributes) => {
              if (!attributes.rqStyle) return {};
              return { "data-rq-style": attributes.rqStyle };
            },
          },
        },
      },
    ];
  },

  addCommands() {
    return {
      setParagraphStyle:
        (styleId: string) =>
        ({ chain }) => {
          if (HIDDEN_COMPILE_PARA_STYLES.has(styleId)) {
            return false;
          }
          if (styleId === "heading_1") {
            return chain()
              .focus()
              .setHeading({ level: 1 })
              .updateAttributes("heading", { rqStyle: "heading_1" })
              .run();
          }
          if (styleId === "heading_2") {
            return chain()
              .focus()
              .setHeading({ level: 2 })
              .updateAttributes("heading", { rqStyle: "heading_2" })
              .run();
          }
          if (styleId === "heading_3") {
            return chain()
              .focus()
              .setHeading({ level: 3 })
              .updateAttributes("heading", { rqStyle: "heading_3" })
              .run();
          }
          if (styleId === "block_quote") {
            return chain()
              .focus()
              .setBlockquote()
              .updateAttributes("blockquote", { rqStyle: "block_quote" })
              .run();
          }
          if (styleId === "typewriter") {
            return chain()
              .focus()
              .setCodeBlock()
              .updateAttributes("codeBlock", { rqStyle: "typewriter" })
              .run();
          }
          return chain()
            .focus()
            .setParagraph()
            .updateAttributes("paragraph", { rqStyle: styleId })
            .run();
        },
    };
  },
});
