import { Node, mergeAttributes } from "@tiptap/core";
import { getXrefIndex } from "@/lib/xrefs";
import { isValidFootnoteId } from "@/lib/footnotes";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    rqAnchor: {
      insertAnchor: (slug: string) => ReturnType;
    };
  }
}

export const RqAnchor = Node.create({
  name: "rqAnchor",
  group: "inline",
  inline: true,
  atom: true,
  selectable: true,

  addAttributes() {
    return {
      slug: {
        default: "",
        parseHTML: (el) =>
          (el as HTMLElement).getAttribute("data-rq-anchor") || "",
        renderHTML: (attrs) => {
          const slug = String(attrs.slug || "");
          if (!slug) return {};
          return { "data-rq-anchor": slug, id: `rq-${slug}` };
        },
      },
    };
  },

  parseHTML() {
    return [{ tag: "span[data-rq-anchor]" }];
  },

  renderHTML({ node, HTMLAttributes }) {
    const slug = String(node.attrs.slug || "");
    return [
      "span",
      mergeAttributes(HTMLAttributes, {
        class: "rq-anchor",
        "data-rq-anchor": slug,
        id: slug ? `rq-${slug}` : undefined,
        contenteditable: "false",
      }),
    ];
  },

  addNodeView() {
    return ({ node }) => {
      const dom = document.createElement("span");
      dom.className = "rq-anchor";
      dom.setAttribute("contenteditable", "false");
      dom.textContent = String(node.attrs.slug || "anchor");
      return { dom };
    };
  },

  addCommands() {
    return {
      insertAnchor:
        (slug: string) =>
        ({ commands, state }) => {
          const cleaned = slug.trim();
          if (!isValidFootnoteId(cleaned)) return false;
          let localDup = false;
          state.doc.descendants((child) => {
            if (child.type.name === "rqAnchor" && child.attrs.slug === cleaned) {
              localDup = true;
            }
          });
          if (localDup) return false;
          const taken = getXrefIndex().anchors.some(
            (anchor) => anchor.slug === cleaned
          );
          if (taken) return false;
          return commands.insertContent({
            type: this.name,
            attrs: { slug: cleaned },
          });
        },
    };
  },
});
