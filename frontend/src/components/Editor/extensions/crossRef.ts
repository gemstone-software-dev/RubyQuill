import { Node, mergeAttributes } from "@tiptap/core";
import { resolveXref, type XrefFormat, type XrefKind } from "@/lib/xrefs";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    crossRef: {
      insertCrossRef: (attrs: {
        kind: XrefKind;
        target: string;
        format: XrefFormat;
        label?: string;
      }) => ReturnType;
    };
  }
}

function labelFor(node: {
  attrs: { kind?: string; target?: string; format?: string; label?: string };
}): { text: string; broken: boolean } {
  const stored = String(node.attrs.label || "");
  const resolved = resolveXref(
    String(node.attrs.kind || "scene"),
    String(node.attrs.target || ""),
    String(node.attrs.format || "both"),
    stored
  );
  return {
    text: resolved.known ? resolved.label : stored || resolved.label,
    broken: resolved.known && resolved.broken,
  };
}

export const CrossRef = Node.create({
  name: "crossRef",
  group: "inline",
  inline: true,
  atom: true,
  selectable: true,

  addAttributes() {
    return {
      kind: {
        default: "chapter",
        parseHTML: (el) =>
          (el as HTMLElement).getAttribute("data-rq-xref") || "chapter",
        renderHTML: (attrs) =>
          attrs.kind ? { "data-rq-xref": attrs.kind } : {},
      },
      target: {
        default: "",
        parseHTML: (el) =>
          (el as HTMLElement).getAttribute("data-rq-target") || "",
        renderHTML: (attrs) =>
          attrs.target ? { "data-rq-target": attrs.target } : {},
      },
      format: {
        default: "both",
        parseHTML: (el) =>
          (el as HTMLElement).getAttribute("data-rq-format") || "both",
        renderHTML: (attrs) =>
          attrs.format ? { "data-rq-format": attrs.format } : {},
      },
      label: {
        default: "",
        parseHTML: (el) => ((el as HTMLElement).textContent || "").trim(),
        renderHTML: () => ({}),
      },
    };
  },

  parseHTML() {
    return [{ tag: "a[data-rq-xref]" }];
  },

  renderHTML({ node, HTMLAttributes }) {
    const { text, broken } = labelFor(node);
    return [
      "a",
      mergeAttributes(HTMLAttributes, {
        class: broken ? "rq-xref rq-xref-broken" : "rq-xref",
        contenteditable: "false",
      }),
      text,
    ];
  },

  addNodeView() {
    return ({ node }) => {
      const dom = document.createElement("a");
      dom.className = "rq-xref";
      dom.setAttribute("contenteditable", "false");
      const paint = () => {
        const { text, broken } = labelFor(node);
        dom.textContent = text;
        dom.classList.toggle("rq-xref-broken", broken);
        dom.dataset.rqXref = String(node.attrs.kind || "");
        dom.dataset.rqTarget = String(node.attrs.target || "");
        dom.dataset.rqFormat = String(node.attrs.format || "");
      };
      paint();
      const onIndex = () => paint();
      window.addEventListener("rq-xref-index", onIndex);
      dom.addEventListener("mousedown", (event) => {
        event.preventDefault();
      });
      dom.addEventListener("click", (event) => {
        event.preventDefault();
        event.stopPropagation();
        const resolved = resolveXref(
          String(node.attrs.kind || ""),
          String(node.attrs.target || ""),
          String(node.attrs.format || ""),
          String(node.attrs.label || "")
        );
        window.dispatchEvent(
          new CustomEvent("rq-xref-open", {
            detail: {
              kind: node.attrs.kind,
              target: node.attrs.target,
              chapterId: resolved.chapterId,
              sceneId: resolved.sceneId,
              anchorSlug: resolved.anchorSlug,
              broken: resolved.broken,
            },
          })
        );
      });
      return {
        dom,
        destroy() {
          window.removeEventListener("rq-xref-index", onIndex);
        },
      };
    };
  },

  addCommands() {
    return {
      insertCrossRef:
        (attrs) =>
        ({ commands }) => {
          const resolved = resolveXref(
            attrs.kind,
            attrs.target,
            attrs.format,
            attrs.label || ""
          );
          return commands.insertContent({
            type: this.name,
            attrs: {
              kind: attrs.kind,
              target: attrs.target,
              format: attrs.format,
              label: resolved.known ? resolved.label : attrs.label || "",
            },
          });
        },
    };
  },
});
