import { Node, mergeAttributes } from "@tiptap/core";
import {
  NodeViewWrapper,
  ReactNodeViewRenderer,
  type NodeViewProps,
} from "@tiptap/react";

export type FigureAttrs = {
  src: string;
  alt: string;
  caption: string;
  align: "left" | "center" | "right";
  width: string | null;
};

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    figure: {
      insertFigure: (attrs: Partial<FigureAttrs>) => ReturnType;
      updateFigure: (attrs: Partial<FigureAttrs>) => ReturnType;
    };
  }
}

function FigureView({ node, updateAttributes, selected }: NodeViewProps) {
  const { src, alt, caption, align, width } = node.attrs as FigureAttrs;
  return (
    <NodeViewWrapper
      as="span"
      className={`rq-figure rq-figure-${align}${selected ? " is-selected" : ""}`}
      style={{ width: width || undefined }}
    >
      <img src={src} alt={alt || ""} draggable={false} />
      <input
        className="rq-figure-caption"
        value={caption || ""}
        placeholder="Caption"
        onChange={(e) => updateAttributes({ caption: e.target.value })}
      />
    </NodeViewWrapper>
  );
}

export const Figure = Node.create({
  name: "figure",
  group: "inline",
  inline: true,
  atom: true,
  draggable: true,

  addAttributes() {
    return {
      src: { default: "" },
      alt: { default: "" },
      caption: { default: "" },
      align: { default: "left" },
      width: { default: null },
    };
  },

  parseHTML() {
    return [
      {
        tag: "span[data-rq-figure]",
        getAttrs: (el) => {
          const node = el as HTMLElement;
          const img = node.querySelector("img");
          return {
            src: img?.getAttribute("src") || node.getAttribute("data-src") || "",
            alt: img?.getAttribute("alt") || "",
            caption:
              node.querySelector("[data-rq-caption]")?.textContent ||
              node.getAttribute("data-caption") ||
              "",
            align: node.getAttribute("data-align") || "left",
            width: node.getAttribute("data-width"),
          };
        },
      },
      {
        tag: "img[src]",
        getAttrs: (el) => {
          const img = el as HTMLImageElement;
          return {
            src: img.getAttribute("src"),
            alt: img.getAttribute("alt") || "",
            caption: img.getAttribute("title") || "",
            align: "left",
            width: img.getAttribute("width"),
          };
        },
      },
    ];
  },

  renderHTML({ HTMLAttributes }) {
    const { src, alt, caption, align, width } = HTMLAttributes as FigureAttrs &
      Record<string, unknown>;
    return [
      "span",
      mergeAttributes({
        "data-rq-figure": "",
        "data-align": align || "left",
        "data-width": width || undefined,
        "data-caption": caption || undefined,
        class: `rq-figure rq-figure-${align || "left"}`,
      }),
      ["img", { src, alt: alt || "" }],
      ["span", { "data-rq-caption": "" }, caption || ""],
    ];
  },

  addNodeView() {
    return ReactNodeViewRenderer(FigureView);
  },

  addCommands() {
    return {
      insertFigure:
        (attrs) =>
        ({ commands }) =>
          commands.insertContent({
            type: this.name,
            attrs: {
              src: attrs.src || "",
              alt: attrs.alt || "",
              caption: attrs.caption || "",
              align: attrs.align || "left",
              width: attrs.width ?? null,
            },
          }),
      updateFigure:
        (attrs) =>
        ({ commands }) =>
          commands.updateAttributes(this.name, attrs),
    };
  },
});
